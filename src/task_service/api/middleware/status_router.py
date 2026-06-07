from dishka import FromDishka
from fastapi import APIRouter, Request, HTTPException
from starlette import status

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
    use_case: FromDishka[CheckRateLimitUseCase],
) -> RateLimitStatusResponse: 
    client_ip = request.client.host
    try:
        return await use_case.execute(
            client_ip=client_ip,
            limit=100,
            window_seconds=60
        )
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
