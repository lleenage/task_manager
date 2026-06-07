from dishka import FromDishka
from fastapi import APIRouter, Request, Depends

from task_service.schemas.api.rate_limit import RateLimitStatusResponse
from task_service.domain.use_cases.check_rate_limit import CheckRateLimitUseCase

status_router = APIRouter(prefix="/rate-limit")

@status_router.get(
    "/status",
    response_model=RateLimitStatusResponse,
    summary="Проверить статус rate limiting",
    description="Возвращает информацию о текущем состоянии лимитов запросов для IP‑адреса клиента"
)
async def rate_limit_status(
    request: Request,
    use_case: CheckRateLimitUseCase = Depends(FromDishka[CheckRateLimitUseCase])
) -> RateLimitStatusResponse: 
    client_ip = request.client.host

    LIMIT = 100
    WINDOW = 60

    result = await use_case.execute(client_ip, LIMIT, WINDOW)

    return RateLimitStatusResponse(**result)