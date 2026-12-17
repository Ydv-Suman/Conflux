import unittest
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from app.providers.base import ProviderEvent
from app.runs.models import Run, RunStatus
from app.worker import executor


class WorkerSessionTests(unittest.IsolatedAsyncioTestCase):
    async def test_execution_refreshes_session_owned_run_not_detached_claim(self):
        run_id = uuid.uuid4()
        detached = Run(id=run_id, lease_generation=1)
        attached = Run(id=run_id, lease_generation=1, claimed_by='worker',
                       status=RunStatus.RUNNING, cancellation_intent=False)
        db = AsyncMock()
        db.__aenter__.return_value = db
        db.get.return_value = attached
        db.execute.return_value = MagicMock()
        db.execute.return_value.scalar_one.return_value = 1

        async def refresh(instance):
            self.assertIs(instance, attached)

        db.refresh.side_effect = refresh

        async def events(context):
            yield ProviderEvent('progress', {'message': 'working'})

        async def append(db, run_id, sequence, event_type, payload):
            return sequence + 1

        with (patch.object(executor, 'async_session', return_value=db),
              patch.object(executor, '_build_context', new=AsyncMock()),
              patch.object(executor, '_append_event', new=AsyncMock(side_effect=append)),
              patch.object(executor, '_check_fencing', new=AsyncMock(return_value=True)),
              patch.object(executor, '_renew_lease', new=AsyncMock(return_value=True)),
              patch.object(executor.codex_provider, 'start', side_effect=events),
              patch.object(executor.codex_provider, 'cancel', new=AsyncMock())):
            await executor.execute_run(detached, 'worker')

        db.refresh.assert_awaited_once_with(attached)
        self.assertEqual(attached.status, RunStatus.COMPLETED)
        db.rollback.assert_not_awaited()
