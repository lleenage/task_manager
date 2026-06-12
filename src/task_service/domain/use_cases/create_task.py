from sqlalchemy.exc import IntegrityError
from fastapi import HTTPException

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
from task_service.infrastructure.redis.task_event_publisher import TaskEventPublisher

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
        task_event_publisher: TaskEventPublisher,
    ):
        self._database = database
        self._repository = repository
        self._history_repo = history_repository
        self._publisher = publisher
        self._cache = cache
        self._kafka_publisher = kafka_publisher
        self._task_event_publisher = task_event_publisher

    @log(logger)
    async def execute(self, task: CreateTask) -> TaskSchema:
        """Создать задачу и отправить уведомление."""
        try:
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
                assignees=created_task.assignees,
                status=created_task.status,
                priority=created_task.priority,
                created_by=created_task.created_by,
            )
            await self._publisher.publish_task_notification(notification)

            # Отправляем событие в Kafka (для аналитики)
            await self._kafka_publisher.publish_task_event(created_task, TaskEventType.CREATED)


            await self._task_event_publisher.publish_created(
                task.created_by,
                created_task.model_dump(mode="json")
            )

            logger.info(f"Task created: id={created_task.id}, title={created_task.title}")
            return created_task
        except IntegrityError as e:
            logger.error(f"Integrity error creating task: {e}")
            raise HTTPException(status_code=400, detail="Duplicate assignees or invalid data")
        except Exception as e:
            logger.error(f"Unexpected error creating task: {e}")
            raise HTTPException(status_code=500, detail="Internal server error")