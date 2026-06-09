from task_service.infrastructure.redis.repository import RedisRepository


class CacheInvalidator:
    """Инвалидирует ключи кэша."""

    def __init__(self, cache: RedisRepository):
        self._cache = cache

    async def invalidate_task_statistics(self) -> None:
        """Инвалидирует кэш статистики задач."""
        await self._cache.delete_by_key("task:statistics:all") 