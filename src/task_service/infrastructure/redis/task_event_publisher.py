import json
from typing import Any
from redis.asyncio import Redis

from task_service.core.logger import get_logger, log

logger = get_logger(__name__)


class TaskEventPublisher:
    def __init__(self, redis: Redis) -> None:
        self._redis = redis

    @log(logger)
    async def publish_created(
            self,
            user_id: str,
            task_data: Any
    ):
        channel = f"tasks:user:{user_id}"
        payload = {
            "type": "task.created",
            "data": task_data,
            "user_id": user_id
        }
        try:
            await self._redis.publish(channel, json.dumps(payload))
            logger.debug(f"Published task.created for user {user_id} on channel {channel}")
        except Exception as e:
            logger.critical(f"❌ FATAL: Failed to publish_created Redis event: {e}", exc_info=True)
            raise e
        
    @log(logger)
    async def publish_updated(
        self,
        user_id: str,
        task_data: Any
    ):
        channel = f"tasks:user:{user_id}"
        payload = {
            "type": "task.updated",
            "data": task_data,
            "user_id": user_id
        }
        try:
            await self._redis.publish(channel, json.dumps(payload))
            logger.debug(f"Published task.updated for user {user_id} on channel {channel}")
        except Exception as e:
            logger.critical(f"❌ FATAL: Failed to publish_updated Redis event: {e}", exc_info=True)
            raise e