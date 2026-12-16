import uuid
from dataclasses import dataclass, field
from typing import AsyncIterator, Protocol


@dataclass(frozen=True)
class RunContext:
    run_id: uuid.UUID
    task_title: str
    specification_body: dict
    acceptance_criteria: str
    files: list[dict]  # [{path, content, hash}]
    provider: str = "openai"
    api_key: str = field(default="", repr=False)
    model: str | None = None
    messages: list[dict] = field(default_factory=list)
    timeout_seconds: float = 180


@dataclass(frozen=True)
class ProviderEvent:
    event_type: str  # status, progress, tool_result, input_request, usage
    payload: dict = field(default_factory=dict)


@dataclass(frozen=True)
class FileChange:
    path: str
    before: str
    after: str


@dataclass(frozen=True)
class ProviderResult:
    summary: str
    changes: list[FileChange]
    usage_micro_usd: int = 0
    provider: str = ""


class ProviderAdapter(Protocol):
    async def start(self, context: RunContext) -> AsyncIterator[ProviderEvent]:
        """Start a run, yielding progress events."""
        ...

    async def cancel(self, run_ref: str) -> None:
        """Cancel an active run."""
        ...

    async def collect(self, run_ref: str) -> ProviderResult | None:
        """Collect final result after completion."""
        ...
