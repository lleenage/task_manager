from task_service.core.logger import get_logger, log
from task_service.infrastructure.postgres.database import Database
from task_service.infrastructure.postgres.repository import TaskRepository, TaskHistoryRepository
from task_service.infrastructure.rabbitmq.publisher import RabbitMQPublisher
from task_service.infrastructure.redis.repository import RedisRepository
from task_service.infrastructure.kafka.publisher import KafkaPublisher
from task_service.schemas.task import (
    CreateTask,
    TaskEventType,
    TaskNotificationMessage,
    TaskSchema,
)
from task_service.schemas.task_history import ChangeType

logger = get_logger(__name__)


class CreateTaskUseCase:
    """Use case для создания задачи."""

    def __init__(
        self,
        database: Database,
        repository: TaskRepository,
        history_repository: TaskHistoryRepository, 
        publisher: RabbitMQPublisher,
        cache: RedisRepository,
        kafka_publisher: KafkaPublisher,
    ):
        self._database = database
        self._repository = repository
        self._history_repo = history_repository
        self._publisher = publisher
        self._cache = cache
        self._kafka_publisher = kafka_publisher

    @log(logger)
    async def execute(self, task: CreateTask) -> TaskSchema:
        """Создать задачу и отправить уведомление."""
        async with self._database.session() as session:
            created_task = await self._repository.create_task(session, task)

            await self._history_repo.create_task_history(
                session,
                task_id=created_task.id,
                changed_by=created_task.created_by,
                old_data=None,
                new_data=created_task.model_dump(),
                change_type=ChangeType.CREATED
            )

        # Сохраняем в кэш
        await self._cache.set_task(created_task)
 
        # Отправляем уведомление в RabbitMQ (для нотификаций)
        notification = TaskNotificationMessage(
            task_id=created_task.id,
            event_type=TaskEventType.CREATED,
            task_title=created_task.title,
            task_description=created_task.description,
            assignee=created_task.assignee,
            status=created_task.status,
            priority=created_task.priority,
            created_by=created_task.created_by,
        )
        await self._publisher.publish_task_notification(notification)

        # Отправляем событие в Kafka (для аналитики)
        await self._kafka_publisher.publish_task_event(created_task, TaskEventType.CREATED)

        logger.info(f"Task created: id={created_task.id}, title={created_task.title}")
        return created_task
