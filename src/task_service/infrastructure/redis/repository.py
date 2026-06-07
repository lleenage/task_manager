import time
from typing import Any

from pydantic import ValidationError
from redis.asyncio import Redis

from task_service.core.config import settings
from task_service.core.logger import get_logger
from task_service.schemas.task import TaskSchema
from task_service.schemas.statistics import TaskStatistics


logger = get_logger(__name__)


class RedisRepository:
    """Redis репозиторий для кэширования задач."""

    _redis = Redis.from_url(
        settings.redis_url,
        db=settings.REDIS_DB,
        username=settings.REDIS_USERNAME,
        password=settings.REDIS_PASSWORD,
        decode_responses=True,
    )

    async def get_task_statistics(self, cache_key) -> TaskStatistics | None:
        """Получить статистику из кэша."""
        try:
            data = await self._redis.get(cache_key)
            if not data:
                logger.debug(f"Cache miss for key: {cache_key}")
                return None

            logger.debug(f"Cache hit for key: {cache_key}")
            try:
                return TaskStatistics.model_validate_json(data)
            except ValidationError as e:
                logger.warning(
                    f"Invalid data in cache for key {cache_key}: {e}"
                )
                await self._redis.delete(cache_key)
                return None
        except Exception as e:
            logger.error(f"Redis error while getting cache key {cache_key}: {e}")
            return None
        
    async def set_task_statistics(
            self,
            key: str,
            value: TaskStatistics,
            ex: int | None = None
        ) -> None:
        """Сохранить статистику в кэш."""
        try:
            ttl = ex or settings.REDIS_CACHE_TTL
            json_value = value.json()

            await self._redis.setex(
                key,
                ttl,
                json_value
            )
            logger.debug(f"Cache set for key: {key}, TTL: {ttl}s")
        except Exception as e:
            logger.error(f"Redis error while setting cache key {key}: {e}")

    async def delete_by_key(self, key: str) -> None:
        """Удалить задачу из кэша."""
        await self._redis.delete(key)
        
        
    async def get_task(self, task_id: int) -> TaskSchema | None:
        """Получить задачу из кэша."""
        data = await self._redis.get(str(task_id))

        if not data:
            return None

        try:
            return TaskSchema.model_validate_json(data)
        except ValidationError:
            logger.warning(f"Invalid task data in cache: {task_id}")
            await self._redis.delete(str(task_id))
            return None

    async def set_task(self, task: TaskSchema, ex: int | None = None) -> None:
        """Сохранить задачу в кэш."""
        ttl = ex or settings.REDIS_CACHE_TTL
        await self._redis.set(
            name=str(task.id),
            value=task.model_dump_json(),
            ex=ttl,
        )

    async def delete_task(self, task_id: int) -> None:
        """Удалить задачу из кэша."""
        await self._redis.delete(str(task_id))

    async def clear_cache(self) -> None:
        """Очистить весь кэш."""
        await self._redis.flushdb()

    async def ping(self) -> Any:
        """Проверить соединение с Redis."""
        return await self._redis.ping()
    
    async def is_rate_limited(self, client_ip: str, limit: int, window_seconds: int) -> dict:
        """Проверяет, превышен ли лимит запросов для IP."""
        key = f"rate_limit:{client_ip}"

        try:
            pipe = self._redis.pipeline()
            pipe.get(key)
            pipe.ttl(key)
            results = await pipe.execute()

            current_count_str, ttl = results

            if current_count_str is None:
                await self._redis.setex(key, window_seconds, 1)
                return {
                    "is_limited": False,
                    "remaining": limit - 1,
                    "reset_in": window_seconds
                }

            try:
                current_count = int(current_count_str)
            except (ValueError, TypeError):
                await self._redis.delete(key)
                await self._redis.setex(key, window_seconds, 1)
                return {
                    "is_limited": False,
                    "remaining": limit - 1,
                    "reset_in": window_seconds
                }

            if current_count >= limit:
                # Превышен лимит — используем актуальный TTL
                if ttl <= 0:
                    reset_in = 1  # Минимум 1 секунда
                else:
                    reset_in = ttl
                return {
                    "is_limited": True,
                    "remaining": 0,
                    "reset_in": reset_in
                }

            # Увеличиваем счётчик БЕЗ сброса TTL — TTL обновляется автоматически
            new_count = await self._redis.incr(key)
            remaining = max(0, limit - new_count)

            # Получаем актуальное TTL после инкремента
            current_ttl = await self._redis.ttl(key)
            if current_ttl <= 0:
                reset_in = 1
            else:
                reset_in = current_ttl

            return {
                "is_limited": False,
                "remaining": remaining,
                "reset_in": reset_in,
                "current_count": new_count,
                "limit": limit
            }
        except Exception as e:
            logger.error(f"Ошибка в is_rate_limited для IP {client_ip}: {e}")
            return {
                "is_limited": False,
                "remaining": limit,
                "reset_in": window_seconds
            }
