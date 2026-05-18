from task_service.core.logger import get_logger, log
from task_service.infrastructure.postgres.database import Database
from task_service.infrastructure.postgres.repository import CommentRepository
from task_service.infrastructure.rabbitmq.publisher import RabbitMQPublisher
from task_service.infrastructure.redis.repository import RedisRepository
from task_service.infrastructure.kafka.publisher import KafkaPublisher
from task_service.schemas.comment import CommentResponse, CommentCreate, CommentNotificationMessage, CommentEventType

logger = get_logger(__name__)


class CreateCommentUseCase:
    """Use case для создания задачи."""

    def __init__(
        self,
        database: Database,
        repository: CommentRepository,
        publisher: RabbitMQPublisher,
        cache: RedisRepository,
        kafka_publisher: KafkaPublisher,
    ):
        self._database = database
        self._repository = repository
        self._publisher = publisher
        self._cache = cache
        self._kafka_publisher = kafka_publisher

    @log(logger)
    async def execute(self, comment: CommentCreate) -> CommentResponse:
        """Создать комментарий и отправить уведомление."""
        async with self._database.session() as session:
            created_comment = await self._repository.create_comment(session, comment)

        # Сохраняем в кэш
        await self._cache.set_task(created_comment)

        # Отправляем уведомление в RabbitMQ (для нотификаций)
        notification = CommentNotificationMessage(
            comment_id=created_comment.id,
            task_id=created_comment.task_id,
            event_type=CommentEventType.CREATED,
            content=created_comment.content,
            user_name=created_comment.user_name
        )
        await self._publisher.publish_task_notification(notification)

        # Отправляем событие в Kafka (для аналитики)
        await self._kafka_publisher.publish_task_event(created_comment, CommentEventType.CREATED)

        logger.info(f"Comment created: id={created_comment.id}, content={created_comment.content}")
        return created_comment
