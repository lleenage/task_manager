from task_service.core.logger import get_logger, log
from task_service.infrastructure.redis.repository import RedisRepository
from task_service.schemas.api.rate_limit import RateLimitStatusResponse

logger = get_logger(__name__)


class CheckRateLimitUseCase:
    """Use case для проверки rate limit."""

    def __init__(
            self,
            redis_repository: RedisRepository
    ) -> None:
        self._redis_repository = redis_repository

    @log(logger)
    async def execute(
        self,
        client_ip,
        limit,
        window_seconds
    ) -> RateLimitStatusResponse:
        limit_info = await self._redis_repository.is_rate_limited(client_ip, limit, window_seconds)

        return RateLimitStatusResponse(
            ip=client_ip,
            requests_remaining=limit_info["remaining"],
            limit=100,
            reset_in_seconds=limit_info["reset_in"],
            is_limited=limit_info["is_limited"]
        )