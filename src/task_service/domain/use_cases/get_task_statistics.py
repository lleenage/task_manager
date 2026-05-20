import json
from task_service.core.logger import get_logger, log
from task_service.infrastructure.postgres.repository import TaskStatisticsRepository
from task_service.infrastructure.redis.repository import RedisRepository
from task_service.schemas.statistics import TaskStatistics
from task_service.infrastructure.postgres.database import Database


logger = get_logger(__name__)


class GetTaskStatisticsUseCase:
    """Use case для получения статистики по задачам."""

    def __init__(
            self,
            database: Database,
            repository: TaskStatisticsRepository,
            cache: RedisRepository,
            ttl: int = 60,
    ) -> None:
        self.cache_key = "task:statistics:all"
        self.ttl = ttl

        self._database = database
        self._repository = repository
        self._cache = cache


    @log(logger)
    async def execute(
        self,
    ) -> TaskStatistics:
        # Пытаемся получить из кэша
        cached = await self._cache.get_task_statistics(self.cache_key) 
        if cached:
            return cached
        
        try:
            async with self._database.session() as session:
                statistics = await self._repository.get_tasks_statistics(session)

            await self._cache.set_task_statistics(
                key=self.cache_key,
                value=statistics,
                ex=self.ttl
            )

            return statistics
        except Exception as e:
            logger.error(f"Error fetching statistics: {e}")
            raise