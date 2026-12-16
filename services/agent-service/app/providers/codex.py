"""Real Codex CLI turns over isolated repository snapshots.

Each turn is ephemeral; task-scoped conversation events supply follow-up context.
No desktop login or personal CLI history is used by shared tasks.
"""
import asyncio
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import signal
import tempfile
import time

from app.providers.base import ProviderEvent, RunContext

_processes: dict[str, asyncio.subprocess.Process] = {}
_MAX_OUTPUT = 2 * 1024 * 1024


def materialize(root: Path, files: list[dict]) -> None:
    total = 0
    seen = set()
    for file in files:
        name, content = file.get("path"), file.get("content")
        if not isinstance(name, str) or not isinstance(content, str):
            raise ValueError("Repository files must include a path and text content.")
        path = PurePosixPath(name)
        if (not name or path.is_absolute() or "\\" in name or ":" in name
                or any(part in ("", ".", "..") for part in name.split("/"))
                or any(ord(char) < 32 for char in name)):
            raise ValueError("Invalid repository file path.")
        # Do not allow a snapshot to install CLI configuration, hooks, or credentials.
        if any(part.lower() in (".git", ".codex", ".claude", ".gemini", ".ssh", ".aws", ".env", "credentials")
               or part.lower().startswith(".env.") or part.lower().endswith((".pem", ".key"))
               for part in path.parts):
            continue
        if path.name in (".mcp.json",):
            continue
        data = content.encode("utf-8")
        total += len(data)
        if name in seen or len(data) > 2 * 1024 * 1024 or total > 20 * 1024 * 1024 or "\0" in content:
            raise ValueError("Repository snapshot is invalid or exceeds the context limit.")
        if file.get("hash") != hashlib.sha256(data).hexdigest():
            raise ValueError("Repository file hash does not match its content.")
        seen.add(name)
        target = root.joinpath(*path.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def build_prompt(context: RunContext) -> str:
    messages = context.messages[-40:]
    # Keep the most recent context within a bounded prompt size.
    conversation = []
    remaining = 64000
    for message in reversed(messages):
        text = str(message.get("content", ""))[:16000]
        if len(text) > remaining:
            break
        remaining -= len(text)
        conversation.append({"role": message.get("role"), "content": text})
    conversation.reverse()
    return (
        "You are the shared coding assistant for this Conflux task. Answer the latest user message "
        "using the repository snapshot in the current directory. Earlier messages below are conversation "
        "context for this same task. Inspect repository files as needed. This is a read-only task chat; "
        "explain code and propose changes, but do not claim to have applied edits. Do not read outside "
        "the repository or attempt to access credentials.\n\n"
        + json.dumps({"task": context.task_title, "specification": context.specification_body,
                      "acceptance_criteria": context.acceptance_criteria,
                      "conversation": conversation or [{"role": "user", "content": context.task_title}]})
    )


def parse_event(data: dict) -> list[ProviderEvent]:
    kind = data.get("type")
    if kind in ("turn.failed", "error"):
        detail = data.get("error", data.get("message", "The CLI request failed."))
        if isinstance(detail, dict):
            detail = detail.get("message", "The CLI request failed.")
        raise RuntimeError(str(detail))
    item = data.get("item") or {}
    if kind == "item.completed" and item.get("type") == "agent_message":
        text = item.get("text", "")
        return [ProviderEvent("assistant_message", {"text": text})] if text else []
    if item.get("type") == "command_execution":
        if kind == "item.started":
            return [ProviderEvent("tool_result", {"text": "$ " + str(item.get("command", ""))})]
        if kind == "item.completed" and item.get("aggregated_output"):
            return [ProviderEvent("tool_result", {"output": str(item["aggregated_output"])[:32000]})]
    if kind == "turn.completed" and isinstance(data.get("usage"), dict):
        return [ProviderEvent("usage", data["usage"])]
    # Never expose reasoning items, configuration, or internal session records.
    return []


async def _terminate(process: asyncio.subprocess.Process) -> None:
    if process.returncode is not None:
        return
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        await asyncio.wait_for(process.wait(), timeout=3)
    except TimeoutError:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await process.wait()


async def cancel(run_ref: str) -> None:
    process = _processes.get(run_ref)
    if process:
        await _terminate(process)


async def start(context: RunContext):
    if context.provider not in ("openai", "codex"):
        raise RuntimeError("Shared CLI chat currently requires OpenAI/Codex. Update the shared provider to use it.")
    if not context.api_key:
        raise RuntimeError("Configure a team API key for the shared agent.")
    executable = shutil.which("codex")
    if not executable:
        raise RuntimeError("Codex CLI is not installed on the agent service. Rebuild the agent service image.")

    run_ref = str(context.run_id)
    with tempfile.TemporaryDirectory(prefix="conflux-agent-") as directory:
        base = Path(directory)
        root = base / "repository"
        root.mkdir()
        materialize(root, context.files)
        cli_state = base / "cli-state"
        cli_state.mkdir()
        # Inherit only runtime essentials, never database/service credentials or personal auth.
        environment = {key: os.environ[key] for key in ("PATH", "TMPDIR", "LANG", "SSL_CERT_FILE") if key in os.environ}
        environment.update({"CODEX_API_KEY": context.api_key, "CODEX_HOME": str(cli_state)})
        args = [executable, "exec", "--json", "--color", "never", "--ephemeral",
                "--ignore-user-config", "--ignore-rules", "--skip-git-repo-check",
                "--sandbox", "read-only", "-c", 'shell_environment_policy.inherit="none"',
                "-C", str(root)]
        if context.model:
            args.extend(["--model", context.model])
        args.append("-")
        process = await asyncio.create_subprocess_exec(
            *args, cwd=root, env=environment,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE, start_new_session=True, limit=_MAX_OUTPUT,
        )
        _processes[run_ref] = process
        stderr_tail = bytearray()

        async def drain_errors():
            while chunk := await process.stderr.read(4096):
                stderr_tail.extend(chunk)
                if len(stderr_tail) > 16000:
                    del stderr_tail[:-16000]

        stderr_task = asyncio.create_task(drain_errors())
        reader = None
        deadline = time.monotonic() + context.timeout_seconds
        output_bytes = 0
        answered = False
        try:
            process.stdin.write(build_prompt(context).encode())
            await process.stdin.drain()
            process.stdin.close()
            yield ProviderEvent("progress", {"message": "Reading repository…"})
            reader = asyncio.create_task(process.stdout.readline())
            while True:
                if time.monotonic() >= deadline:
                    raise TimeoutError("Agent turn timed out. Try a more focused question.")
                done, _ = await asyncio.wait({reader}, timeout=1)
                if not done:
                    yield ProviderEvent("heartbeat")
                    continue
                line = reader.result()
                if not line:
                    break
                output_bytes += len(line)
                if output_bytes > _MAX_OUTPUT:
                    raise RuntimeError("Agent output exceeded the turn limit.")
                try:
                    data = json.loads(line)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    raise RuntimeError("The CLI returned an invalid response.") from None
                if not isinstance(data, dict):
                    raise RuntimeError("The CLI returned an invalid response.")
                for event in parse_event(data):
                    # Defense in depth: never persist the configured credential in output.
                    payload = json.loads(json.dumps(event.payload).replace(context.api_key, "[redacted]"))
                    if event.event_type == "assistant_message":
                        answered = True
                    yield ProviderEvent(event.event_type, payload)
                reader = asyncio.create_task(process.stdout.readline())
            await asyncio.wait_for(process.wait(), timeout=max(1, deadline - time.monotonic()))
            await stderr_task
            if process.returncode:
                detail = stderr_tail.decode(errors="replace").replace(context.api_key, "[redacted]").strip()
                raise RuntimeError(detail[-2000:] or f"Codex exited with code {process.returncode}.")
            if not answered:
                raise RuntimeError("The agent exited without a response. Check the shared API key and model access.")
        except Exception as error:
            # Provider errors can echo request details. Redact before recording the failure.
            message = str(error).replace(context.api_key, "[redacted]")
            if isinstance(error, TimeoutError):
                raise TimeoutError(message) from None
            raise RuntimeError(message) from None
        finally:
            await _terminate(process)
            if reader and not reader.done():
                reader.cancel()
                await asyncio.gather(reader, return_exceptions=True)
            await asyncio.gather(stderr_task, return_exceptions=True)
            _processes.pop(run_ref, None)
