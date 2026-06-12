from task_service.core.logger import get_logger, log
from task_service.infrastructure.postgres.database import Database
from task_service.infrastructure.postgres.repository import TaskHistoryRepository
from task_service.schemas.task_history import TaskHistoryFilters, TaskHistorySchema

logger = get_logger(__name__)


class GetTaskHistoryUseCase:
    """Use case для получения истории изменений задач."""

    def __init__(
    self,
    database: Database,
    repository: TaskHistoryRepository,
    ) -> None:
        self._database = database
        self._repository = repository

    @log(logger)
    async def execute(
        self,
        task_id: int,
        filters: TaskHistoryFilters,
    ) -> tuple[list[TaskHistorySchema], int]:
        async with self._database.session() as session:
            return await self._repository.get_task_history(
                session=session,
                task_id=task_id,
                filters=filters
            )