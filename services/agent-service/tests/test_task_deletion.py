import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from app.auth.jwt import AuthenticatedUser
from app.shared.errors import PermissionDeniedError, StaleControlError
from app.tasks import router, service


class TaskDeletionTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_task_team_admin_and_lead_can_delete(self):
        task_id, team_id, user_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        user = AuthenticatedUser(user_id, 'session', 'token')
        for role in ('ADMIN', 'TEAM_LEAD', 'SENIOR_DEVELOPER', 'DEVELOPER', 'VIEWER'):
            with (
                self.subTest(role=role),
                patch.object(service, 'get_task', new=AsyncMock(return_value=SimpleNamespace(team_id=team_id))),
                patch.object(router, 'verify_membership', new=AsyncMock(return_value=SimpleNamespace(role=role))) as membership,
                patch.object(service, 'delete_task', new=AsyncMock()) as remove,
            ):
                db = AsyncMock()
                if role in ('ADMIN', 'TEAM_LEAD'):
                    await router.delete_task(task_id, user, db)
                    remove.assert_awaited_once_with(db, task_id)
                else:
                    with self.assertRaises(PermissionDeniedError):
                        await router.delete_task(task_id, user, db)
                    remove.assert_not_awaited()
                membership.assert_awaited_once_with(team_id, user_id)

    async def test_deletion_blocks_active_runs_and_retains_accounting(self):
        for active_run in (None, uuid.uuid4()):
            with self.subTest(active_run=active_run):
                task = SimpleNamespace(deleted_at=None)
                task_result, run_result = MagicMock(), MagicMock()
                task_result.scalar_one_or_none.return_value = task
                run_result.scalar_one_or_none.return_value = active_run
                db = AsyncMock()
                db.execute.side_effect = [task_result, run_result]
                if active_run:
                    with self.assertRaises(StaleControlError):
                        await service.delete_task(db, uuid.uuid4())
                    db.commit.assert_not_awaited()
                    self.assertIsNone(task.deleted_at)
                else:
                    await service.delete_task(db, uuid.uuid4())
                    self.assertIsNotNone(task.deleted_at)
                    db.commit.assert_awaited_once()
                db.delete.assert_not_awaited()

    async def test_deleted_tasks_are_excluded_from_reads(self):
        from app.shared.errors import NotFoundError
        db = AsyncMock()
        result = MagicMock()
        result.scalar_one_or_none.return_value = None
        db.execute.return_value = result
        with self.assertRaises(NotFoundError):
            await service.get_task(db, uuid.uuid4())
        self.assertIn('tasks.deleted_at IS NULL', str(db.execute.call_args.args[0]))
