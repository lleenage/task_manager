from typing import AsyncIterator

from dishka import Provider, Scope, make_async_container, provide
from faststream.rabbit import RabbitBroker
from redis.asyncio import Redis

from task_service.core.config import settings
from task_service.domain.metrics.use_case import GetTasksMetricsUseCase
from task_service.domain.use_cases.create_task import CreateTaskUseCase
from task_service.domain.use_cases.delete_task import DeleteTaskUseCase
from task_service.domain.use_cases.get_tasks import GetTasksUseCase
from task_service.domain.use_cases.update_task import UpdateTaskUseCase
from task_service.domain.use_cases.create_comment import CreateCommentUseCase
from task_service.domain.use_cases.get_task_comment import GetCommentByTaskUseCase
from task_service.domain.use_cases.export_tasks_to_csv import ExportTasksToCSVUseCase
from task_service.domain.use_cases.check_rate_limit import CheckRateLimitUseCase
from task_service.infrastructure.postgres.database import Database
from task_service.infrastructure.postgres.repository import TaskRepository, TaskAssigneeRepository, TaskHistoryRepository, CommentRepository, TaskStatisticsRepository
from task_service.domain.use_cases.get_task_statistics import GetTaskStatisticsUseCase
from task_service.domain.use_cases.get_task_history import GetTaskHistoryUseCase
from task_service.infrastructure.rabbitmq.broker import broker
from task_service.infrastructure.rabbitmq.publisher import RabbitMQPublisher
from task_service.infrastructure.redis.repository import RedisRepository
from task_service.infrastructure.redis.cache_invalidator import CacheInvalidator
from task_service.infrastructure.redis.task_event_publisher import TaskEventPublisher
from task_service.infrastructure.kafka.publisher import KafkaPublisher


class InfrastructureProvider(Provider):
    scope = Scope.APP

    @provide
    def get_database(self) -> Database:
        return Database(settings.postgres_url)

    @provide
    def get_rabbit_broker(self) -> RabbitBroker:
        return broker

    @provide
    async def get_redis(self) -> AsyncIterator[Redis]:
        redis = Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            db=settings.REDIS_DB,
            username=settings.REDIS_USERNAME,
            password=settings.REDIS_PASSWORD,
            decode_responses=True,
        )
        yield redis
        await redis.aclose()

    @provide
    async def get_redis_repository(self) -> RedisRepository:
        return RedisRepository()

    @provide
    def get_cache_invalidator(self, cache: RedisRepository) -> CacheInvalidator:
        return CacheInvalidator(cache)

    @provide
    async def get_kafka_publisher(self) -> AsyncIterator[KafkaPublisher]:
        publisher = KafkaPublisher(
            bootstrap_servers=settings.KAFKA_BOOTSTRAP_SERVERS,
            topic=settings.KAFKA_TOPIC_TASK_EVENTS,
            enabled=settings.KAFKA_ENABLED,
        )
        await publisher.start()
        yield publisher
        await publisher.stop()


class RepositoryProvider(Provider):
    scope = Scope.REQUEST

    @provide
    def get_comment_repository(self) -> CommentRepository:
        return CommentRepository()
    
    @provide
    def get_task_history_repository(self) -> TaskHistoryRepository:
        return TaskHistoryRepository()
    
    @provide
    def get_task_assignee_repository(self) -> TaskAssigneeRepository:
        return TaskAssigneeRepository()

    @provide
    def get_task_repository(self) -> TaskRepository:
        return TaskRepository()

    @provide
    def get_redis_repository(self) -> RedisRepository:
        return RedisRepository()
    
    @provide
    def get_task_statistics_repository(self) -> TaskStatisticsRepository:
        return TaskStatisticsRepository()


class ServiceProvider(Provider):
    scope = Scope.REQUEST

    @provide
    def get_task_event_publisher(self, redis: Redis) -> TaskEventPublisher:
        return TaskEventPublisher(redis)

    @provide
    def get_rabbitmq_publisher(self, broker: RabbitBroker) -> RabbitMQPublisher:
        return RabbitMQPublisher(broker)


class UseCaseProvider(Provider):
    scope = Scope.REQUEST

    @provide
    def get_create_comment(
        self,
        database: Database,
        repository: CommentRepository,
        publisher: RabbitMQPublisher,
        cache: RedisRepository,
        kafka_publisher: KafkaPublisher,
    ) -> CreateCommentUseCase:
        return CreateCommentUseCase(database, repository, publisher, cache, kafka_publisher)
    
    @provide
    def get_get_comments(
        self,
        database: Database,
        repository: CommentRepository,
        cache: RedisRepository,
    ) -> GetCommentByTaskUseCase:
        return GetCommentByTaskUseCase(database, repository, cache)
    
    @provide
    def get_export_tasks(
        self,
        database: Database,
        repository: TaskRepository,
    ) -> ExportTasksToCSVUseCase:
        return ExportTasksToCSVUseCase(database, repository)
    
    @provide
    def get_get_task_history(
        self,
        database: Database,
        repository: TaskHistoryRepository,
    ) -> GetTaskHistoryUseCase:
        return GetTaskHistoryUseCase(database, repository)
    
    @provide
    def get_check_rate_limit(
        self,
        redis_repository: RedisRepository
    ) -> CheckRateLimitUseCase:
        return CheckRateLimitUseCase(redis_repository)

    @provide
    def get_create_task(
        self,
        database: Database,
        repository: TaskRepository,
        history_repository: TaskHistoryRepository,
        publisher: RabbitMQPublisher,
        cache: RedisRepository,
        kafka_publisher: KafkaPublisher,
        task_event_publisher: TaskEventPublisher
    ) -> CreateTaskUseCase:
        return CreateTaskUseCase(database, repository, history_repository, publisher, cache, kafka_publisher, task_event_publisher)

    @provide
    def get_get_tasks(
        self,
        database: Database,
        repository: TaskRepository,
        cache: RedisRepository,
    ) -> GetTasksUseCase:
        return GetTasksUseCase(database, repository, cache)

    @provide
    def get_update_task(
        self,
        database: Database,
        repository: TaskRepository,
        history_repository: TaskHistoryRepository,
        publisher: RabbitMQPublisher,
        cache: RedisRepository,
        kafka_publisher: KafkaPublisher,
        task_event_publisher: TaskEventPublisher
    ) -> UpdateTaskUseCase:
        return UpdateTaskUseCase(database, repository, history_repository, publisher, cache, kafka_publisher, task_event_publisher)

    @provide
    def get_delete_task(
        self,
        database: Database,
        repository: TaskRepository,
        history_repository: TaskHistoryRepository,
        cache: RedisRepository,
        kafka_publisher: KafkaPublisher,
    ) -> DeleteTaskUseCase:
        return DeleteTaskUseCase(database, repository, history_repository, cache, kafka_publisher)


class MetricsProvider(Provider):
    scope = Scope.REQUEST

    @provide
    def get_tasks_metrics(
        self,
        database: Database,
        repository: TaskRepository,
    ) -> GetTasksMetricsUseCase:
        return GetTasksMetricsUseCase(database, repository)
    
    @provide
    def get_get_task_statistics(
        self,
        database: Database,
        repository: TaskStatisticsRepository,
        cache: RedisRepository,
    ) -> GetTaskStatisticsUseCase:
        return GetTaskStatisticsUseCase(database, repository, cache)


container = make_async_container(
    InfrastructureProvider(),
    RepositoryProvider(),
    ServiceProvider(),
    UseCaseProvider(),
    MetricsProvider(),
)
