import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.auth.jwt import AuthenticatedUser
from app.runs import router, service
from app.runs.models import RunStatus
from app.shared.errors import NotFoundError, PermissionDeniedError, StaleControlError


class RunDeletionTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_run_team_admin_and_lead_can_delete(self):
        run_id, task_id, team_id, user_id = [uuid.uuid4() for _ in range(4)]
        user = AuthenticatedUser(user_id, 'session', 'token')
        for role in ('ADMIN', 'TEAM_LEAD', 'SENIOR_DEVELOPER', 'DEVELOPER', 'VIEWER'):
            with (
                self.subTest(role=role),
                patch.object(service, 'get_run', new=AsyncMock(return_value=SimpleNamespace(task_id=task_id))),
                patch.object(router, 'get_task', new=AsyncMock(return_value=SimpleNamespace(team_id=team_id))),
                patch.object(router, 'verify_membership', new=AsyncMock(return_value=SimpleNamespace(role=role))) as membership,
                patch.object(service, 'delete_run', new=AsyncMock()) as remove,
            ):
                db = AsyncMock()
                if role in ('ADMIN', 'TEAM_LEAD'):
                    await router.delete_run(run_id, user, db)
                    remove.assert_awaited_once_with(db, run_id)
                else:
                    with self.assertRaises(PermissionDeniedError):
                        await router.delete_run(run_id, user, db)
                    remove.assert_not_awaited()
                membership.assert_awaited_once_with(team_id, user_id)

    async def test_only_finished_run_is_hidden_without_deleting_accounting(self):
        for status in RunStatus:
            with self.subTest(status=status):
                run = SimpleNamespace(status=status, deleted_at=None)
                result = MagicMock()
                result.scalar_one_or_none.return_value = run
                db = AsyncMock()
                db.execute.return_value = result
                run_id = uuid.uuid4()
                if status in (RunStatus.QUEUED, RunStatus.RUNNING, RunStatus.WAITING_FOR_INPUT):
                    with self.assertRaises(StaleControlError):
                        await service.delete_run(db, run_id)
                    db.commit.assert_not_awaited()
                    self.assertIsNone(run.deleted_at)
                else:
                    await service.delete_run(db, run_id)
                    self.assertIsNotNone(run.deleted_at)
                    db.commit.assert_awaited_once()
                query = db.execute.call_args.args[0]
                self.assertIn(run_id, query.compile().params.values())
                self.assertIn('FOR UPDATE', str(query))
                db.delete.assert_not_awaited()

    async def test_deleted_runs_are_excluded_from_reads_and_history(self):
        db = AsyncMock()
        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        result.scalars.return_value.all.return_value = []
        db.execute.return_value = result
        with self.assertRaises(NotFoundError):
            await service.get_run(db, uuid.uuid4())
        self.assertIn('runs.deleted_at IS NULL', str(db.execute.call_args.args[0]))
        await service.list_runs(db, uuid.uuid4())
        self.assertIn('runs.deleted_at IS NULL', str(db.execute.call_args.args[0]))
