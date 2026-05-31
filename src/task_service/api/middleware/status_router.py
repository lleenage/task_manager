from fastapi import APIRouter, Request, Depends
from task_service.infrastructure.redis.repository import RedisRepository
from task_service.schemas.api.rate_limit import RateLimitStatusResponse


status_router = APIRouter(prefix="/rate-limit")

@status_router.get(
    "/status",
    response_model=RateLimitStatusResponse,
    summary="Проверить статус rate limiting",
    description="Возвращает информацию о текущем состоянии лимитов запросов для IP‑адреса клиента"
)
async def rate_limit_status(
    request: Request,
    redis_repo: RedisRepository = Depends()
) -> RateLimitStatusResponse:
    client_ip = request.client.host
    limit_info = await redis_repo.is_rate_limited(client_ip, 100, 60)

    return RateLimitStatusResponse(
        ip=client_ip,
        requests_remaining=limit_info["remaining"],
        limit=100,
        reset_in_seconds=limit_info["reset_in"],
        is_limited=limit_info["is_limited"]
    )
