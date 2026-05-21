import asyncio
from datetime import datetime, timedelta
from typing import Any

from task_service.infrastructure.postgres.database import Database
from task_service.infrastructure.postgres.repository import TaskRepository
from task_service.schemas.task import UpdateTask
from task_service.domain.use_cases.update_task import UpdateTaskUseCase
from task_service.core.logger import get_logger
from task_service.core.providers.setup import container

logger = get_logger(__name__)

async def escalate_old_pending_tasks(ctx: Any) -> None:
    """
    ARQ задача: ежедневно в 9:00 находит задачи в статусе pending > 3 дней
    и повышает их приоритет.
    """
    logger.info("Starting priority escalation task")
    start_time = datetime.utcnow()

    try:
        async with container() as nested_container:
            database = await nested_container.get(Database)
            task_repository = await nested_container.get(TaskRepository)
            update_task_use_case = await nested_container.get(UpdateTaskUseCase)

            if not all([database, task_repository, update_task_use_case]):
                raise ValueError("Failed to obtain required dependencies from container")

            three_days_ago = datetime.utcnow() - timedelta(minutes=2) #days=3)
            logger.debug(f"Searching for pending tasks created before: {three_days_ago}")

            async with database.session() as session:
                pending_tasks = await task_repository.get_old_pending_status(
                    session, three_days_ago
                )
                logger.info(f"Found {len(pending_tasks)} pending tasks older than 3 days")

                if len(pending_tasks) == 0:
                    logger.info("No pending tasks older than 3 days found. Task completed.")
                    return

                escalated_count = 0
                total_tasks = len(pending_tasks)

                for i, task in enumerate(pending_tasks, start=1):
                    old_priority = task.priority
                    new_priority = _get_new_priority(old_priority)
                    logger.debug(
                    f"[{i}/{total_tasks}] Task {task.id}: priority {old_priority} → {new_priority}"
                )

                    if old_priority != new_priority:
                        try:
                            # Таймаут для отдельной операции (30 с)
                            await asyncio.wait_for(
                                update_task_use_case.execute(
                                    task=UpdateTask(priority=new_priority),
                                    task_id=task.id,
                                    updated_by="system:auto_escalation"
                                ),
                                timeout=30.0
                            )
                            escalated_count += 1
                            logger.info(
                            f"[{i}/{total_tasks}] Priority escalated for task {task.id}: {old_priority} → {new_priority}"
                        )
                        except asyncio.TimeoutError:
                            logger.error(f"[{i}/{total_tasks}] Timeout updating task {task.id}")
                        except Exception as e:
                            logger.error(
                            f"[{i}/{total_tasks}] Failed to escalate priority for task {task.id}: {e}"
                        )

                    # Пауза каждые 10 задач для снижения нагрузки на БД
                    if i % 10 == 0:
                        await asyncio.sleep(0.1)

                    # Лог прогресса каждые 50 задач
                    if i % 50 == 0:
                        elapsed = (datetime.utcnow() - start_time).total_seconds()
                        logger.info(f"Progress: {i}/{total_tasks} tasks processed in {elapsed:.1f}s")

                logger.info(f"Completed. Escalated {escalated_count} tasks out of {total_tasks}")

        elapsed = (datetime.utcnow() - start_time).total_seconds()
        logger.info(f"Task completed in {elapsed:.2f} seconds")
    except Exception as e:
        logger.error(f"Error in priority escalation task: {e}")
        raise

def _get_new_priority(current_priority: str) -> str:
    priority_mapping = {
        "low": "medium",
        "medium": "high"
    }
    return priority_mapping.get(current_priority, current_priority)
