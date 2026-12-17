import asyncio
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
import uuid
from unittest.mock import patch

from app.providers.base import RunContext
from app.providers import codex


def context(**overrides):
    values = dict(run_id=uuid.uuid4(), task_title='Explain project', specification_body={},
                  acceptance_criteria='', api_key='test-secret', files=[{
                      'path': 'src/readme.txt', 'content': 'repository context',
                      'hash': hashlib.sha256(b'repository context').hexdigest(),
                  }], messages=[{'role': 'user', 'content': 'What does this do?'}])
    return RunContext(**(values | overrides))


class SnapshotTests(unittest.TestCase):
    def test_paths_hashes_and_private_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            codex.materialize(root, context().files + [{'path': '.codex/config.toml', 'content': 'untrusted'}])
            self.assertEqual((root / 'src/readme.txt').read_text(), 'repository context')
            self.assertFalse((root / '.codex').exists())
            for name in ('../escape', '/absolute', 'a/../../escape', 'a\\escape'):
                with self.assertRaises(ValueError):
                    codex.materialize(root, [{'path': name, 'content': ''}])
            with self.assertRaises(ValueError):
                codex.materialize(root, [{'path': 'wrong.txt', 'content': 'changed', 'hash': 'wrong'}])

    def test_followup_prompt_retains_messages_but_not_credentials(self):
        prompt = codex.build_prompt(context(messages=[
            {'role': 'user', 'content': 'First question'},
            {'role': 'assistant', 'content': 'First answer'},
            {'role': 'user', 'content': 'Explain more'},
        ]))
        self.assertIn('First answer', prompt)
        self.assertIn('Explain more', prompt)
        self.assertNotIn('test-secret', prompt)

    def test_protocol_does_not_publish_reasoning(self):
        self.assertEqual(codex.parse_event({'type': 'item.completed', 'item': {'type': 'reasoning', 'text': 'private'}}), [])
        event = codex.parse_event({'type': 'item.completed', 'item': {'type': 'agent_message', 'text': 'Answer'}})[0]
        self.assertEqual(event.event_type, 'assistant_message')
        self.assertEqual(event.payload['text'], 'Answer')


class CliProcessTests(unittest.IsolatedAsyncioTestCase):
    async def run_fixture(self, script, ctx):
        original = asyncio.create_subprocess_exec

        async def spawn(*args, **kwargs):
            self.assertIn('--sandbox', args)
            self.assertIn('read-only', args)
            self.assertEqual(kwargs['env']['CODEX_API_KEY'], 'test-secret')
            self.assertNotIn('DATABASE_URL', kwargs['env'])
            self.assertTrue((Path(kwargs['cwd']) / 'src/readme.txt').exists())
            return await original(sys.executable, '-c', script, **kwargs)

        with patch.object(codex.shutil, 'which', return_value='/test/codex'), patch.object(codex.asyncio, 'create_subprocess_exec', side_effect=spawn):
            return [event async for event in codex.start(ctx)]

    async def test_real_subprocess_stream_and_credential_redaction(self):
        script = "import sys,json; sys.stdin.read(); print(json.dumps({'type':'item.completed','item':{'type':'agent_message','text':'Answer test-secret'}}), flush=True)"
        events = await self.run_fixture(script, context())
        self.assertEqual(events[-1].payload['text'], 'Answer [redacted]')
        self.assertFalse(codex._processes)

    async def test_nonzero_exit_does_not_report_success(self):
        with self.assertRaisesRegex(RuntimeError, r'bad key \[redacted\]'):
            await self.run_fixture("import sys; sys.stdin.read(); print('bad key test-secret',file=sys.stderr); sys.exit(1)", context())
        self.assertFalse(codex._processes)

    async def test_silent_process_is_terminated_at_deadline(self):
        with self.assertRaises(TimeoutError):
            await self.run_fixture('import sys,time; sys.stdin.read(); time.sleep(30)', context(timeout_seconds=0.01))
        self.assertFalse(codex._processes)
