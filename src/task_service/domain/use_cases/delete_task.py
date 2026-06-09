from task_service.core.logger import get_logger, log
from task_service.infrastructure.postgres.database import Database
from task_service.infrastructure.postgres.repository import TaskRepository, TaskHistoryRepository
from task_service.infrastructure.redis.repository import RedisRepository
from task_service.infrastructure.kafka.publisher import KafkaPublisher
from task_service.schemas.task import TaskEventType
from task_service.schemas.task_history import ChangeType

logger = get_logger(__name__)


class DeleteTaskUseCase:
    """Use case для удаления задач."""

    def __init__(
        self,
        database: Database,
        repository: TaskRepository,
        history_repository: TaskHistoryRepository, 
        cache: RedisRepository,
        kafka_publisher: KafkaPublisher,
    ) -> None:
        self._database = database
        self._repository = repository
        self._history_repo = history_repository
        self._cache = cache
        self._kafka_publisher = kafka_publisher

    @log(logger)
    async def execute(self, task_id: int) -> None:
        """Удалить задачу по ID."""
        async with self._database.session() as session:
            # Получаем задачу перед удалением для события в Kafka
            task = await self._repository.get_one_task(session, task_id)

            await self._history_repo.create_task_history(
                session,
                task_id=task_id,
                changed_by=task.created_by,
                old_data=task.model_dump(),
                new_data=None,
                change_type=ChangeType.DELETED
            )

            # await self._assignee_repository.delete_by_task_id(session, task_id)
            
            # await self._repository.delete_task(session, task_id)

        # Удаляем из кэша
        await self._cache.delete_task(task_id)

        # Отправляем событие в Kafka (для аналитики)
        await self._kafka_publisher.publish_task_event(task, TaskEventType.DELETED)

        logger.info(f"Task deleted: id={task_id}") 
