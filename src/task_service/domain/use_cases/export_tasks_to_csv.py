from io import BytesIO, TextIOWrapper
import csv

from task_service.core.logger import get_logger, log
from task_service.infrastructure.postgres.database import Database
from task_service.infrastructure.postgres.repository import TaskRepository
from task_service.schemas.task import TaskFilters


logger = get_logger(__name__)


class ExportTasksToCSVUseCase:
    """Use case для экспорта задач в csv."""

    def __init__(
            self,
            database: Database,
            repository: TaskRepository,
    ) -> None:
        self._database = database
        self._repository = repository

    @log(logger)
    async def execute(
        self,
        filters: TaskFilters,
    ):
        """Экспортировать задачи в CSV с фильтрами."""
        async with self._database.session() as session:
            tasks, total = await self._repository.get_all_tasks(
                session=session,
                filters=filters
            )
            
            # Генерация CSV в памяти
            output = BytesIO()
            try:
                text_wrapper = TextIOWrapper(output, encoding="utf-8", write_through=True)
                writer = csv.writer(text_wrapper)

                # Заголовки CSV
                writer.writerow([
                    "id", "title", "status", "priority",
                    "assignee", "created_at", "updated_at"
                ])

                for task in tasks:
                    writer.writerow([
                        task.id,
                        task.title,
                        task.status,
                        task.priority,
                        task.assignees or [],
                        task.created_at.isoformat() if task.created_at else "",
                        task.updated_at.isoformat() if task.updated_at else ""
                    ])

                text_wrapper.flush()
                output.seek(0)

                # Возвращаем байты CSV‑данных
                return output.getvalue()
            except Exception as e:
                logger.error(f"Error generating CSV: {e}")
                raise