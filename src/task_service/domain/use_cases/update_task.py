from task_service.core.logger import get_logger, log
from task_service.infrastructure.postgres.database import Database
from task_service.infrastructure.postgres.repository import TaskRepository, TaskHistoryRepository
from task_service.infrastructure.rabbitmq.publisher import RabbitMQPublisher
from task_service.infrastructure.redis.repository import RedisRepository
from task_service.infrastructure.kafka.publisher import KafkaPublisher
from task_service.schemas.task import (
    TaskEventType,
    TaskNotificationMessage,
    TaskSchema,
    UpdateTask,
)
from task_service.schemas.task_history import UpdateTaskHistory, ChangeType
from task_service.infrastructure.redis.task_event_publisher import TaskEventPublisher

logger = get_logger(__name__)


class UpdateTaskUseCase:
    """Use case для обновления задачи."""

    def __init__(
        self,
        database: Database,
        repository: TaskRepository,
        history_repository: TaskHistoryRepository, 
        publisher: RabbitMQPublisher,
        cache: RedisRepository,
        kafka_publisher: KafkaPublisher,
        task_event_publisher: TaskEventPublisher,

    ) -> None:
        self._database = database
        self._repository = repository
        self._history_repo = history_repository
        self._publisher = publisher
        self._cache = cache
        self._kafka_publisher = kafka_publisher
        self._task_event_publisher = task_event_publisher

    @log(logger)
    async def execute(
        self,
        task: UpdateTask, 
        task_id: int,
        updated_by: str,
    ) -> TaskSchema:
        """Обновить задачу и отправить уведомление."""
        async with self._database.session() as session:
            # Получаем старую задачу для сравнения
            old_task = await self._repository.get_one_task(session, task_id)

            updated_task = await self._repository.update_task(session, task_id, task)

            await self._history_repo.create_task_history(
                session,
                task_id=task_id,
                changed_by=updated_by,
                old_data=old_task.model_dump(),
                new_data=updated_task.model_dump(),
                change_type=ChangeType.UPDATED
            )
            
        # Обновляем кэш
        await self._cache.delete_task(task_id)
        await self._cache.set_task(updated_task)

        # Определяем тип события
        event_type = TaskEventType.UPDATED
        if task.status and old_task.status != task.status:
            event_type = TaskEventType.STATUS_CHANGED
        elif task.assignees and old_task.assignees != task.assignees:
            event_type = TaskEventType.ASSIGNED
        elif task.updated_by == "system:auto_escalation":
            event_type = TaskEventType.PRIORITY_ESCALATED

        # Отправляем уведомление в RabbitMQ (для нотификаций)
        notification = TaskNotificationMessage(
            task_id=updated_task.id,
            event_type=event_type,
            task_title=updated_task.title,
            task_description=updated_task.description,
            assignees=updated_task.assignees,
            status=updated_task.status,
            priority=updated_task.priority,
            created_by=updated_by,
        )
        await self._publisher.publish_task_notification(notification)

        # Отправляем событие в Kafka (для аналитики)
        await self._kafka_publisher.publish_task_event(updated_task, event_type)

        await self._task_event_publisher.publish_updated(
            updated_task.created_by,
            updated_task.model_dump(mode="json")
        )

        logger.info(f"Task updated: id={updated_task.id}, event={event_type}")
        return updated_task