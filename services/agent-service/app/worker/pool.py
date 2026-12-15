"""Bounded worker pool using asyncio tasks and DB-based run claiming."""
import asyncio
import logging
import uuid

from app.config import get_settings
from app.database import async_session
from app.worker.executor import claim_run, execute_run

logger = logging.getLogger(__name__)

_running = False
_tasks: set[asyncio.Task] = set()


async def _worker_loop(worker_id: str) -> None:
    """Single worker: poll for queued runs, execute them."""
    while _running:
        try:
            async with async_session() as db:
                run = await claim_run(db, worker_id)

            if run:
                logger.info("Worker %s claimed run %s", worker_id, run.id)
                await execute_run(run, worker_id)
            else:
                await asyncio.sleep(1)

        except Exception:
            logger.exception("Worker %s error", worker_id)
            await asyncio.sleep(2)


def start_pool() -> None:
    """Start the bounded worker pool as background tasks."""
    global _running
    settings = get_settings()
    _running = True

    for i in range(settings.worker_pool_size):
        worker_id = f"worker-{i}-{uuid.uuid4().hex[:8]}"
        task = asyncio.create_task(_worker_loop(worker_id))
        _tasks.add(task)
        task.add_done_callback(_tasks.discard)

    logger.info("Started %d workers", settings.worker_pool_size)


async def stop_pool() -> None:
    """Signal workers to stop and wait for completion."""
    global _running
    _running = False
    if _tasks:
        await asyncio.gather(*_tasks, return_exceptions=True)
        _tasks.clear()
    logger.info("Worker pool stopped")
