from typing import Dict, Any
from task_service.infrastructure.redis.repository import RedisRepository

class CheckRateLimitUseCase:
    def __init__(self, redis_repo: RedisRepository):
        self.redis_repo = redis_repo

    async def execute(self, client_ip: str, limit: int, window_seconds: int) -> Dict[str, Any]:
        """
        Основная логика проверки лимитов.
        Возвращает словарь с данными для ответа.
        """
        limit_info = await self.redis_repo.is_rate_limited(client_ip, limit, window_seconds)
        
        return {
            "ip": client_ip,
            "requests_remaining": limit_info["remaining"],
            "limit": limit,
            "reset_in_seconds": limit_info["reset_in"],
            "is_limited": limit_info["is_limited"],
        }
