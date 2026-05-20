from dishka import FromDishka
from dishka.integrations.fastapi import inject
from fastapi import APIRouter, Depends, HTTPException
from starlette import status

from task_service.core.logger import get_logger, log
from task_service.domain.use_cases.get_task_statistics import GetTaskStatisticsUseCase
from task_service.schemas.auth import AccessTokenData
from task_service.schemas.statistics import TaskStatistics

logger = get_logger(__name__)

task_statistics_router = APIRouter(prefix="/tasks")


@task_statistics_router.get(
    "/statistics",
    response_model=TaskStatistics,
    summary="Получить статистику по задачам",
    description="Возвращает общую статистику по всем задачам: общее количество, распределение по статусам, приоритетам и исполнителям. Данные кэшируются на 1 минуту."
)
@inject
@log(logger)
async def get_task_statistics(
    use_case: FromDishka[GetTaskStatisticsUseCase]
) -> TaskStatistics:
    """Получить статистику по задачам."""
    try:
        return await use_case.execute()
    except Exception as e:
        logger.error(f"Error fetching task statistics: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Не удалось получить статистику задач"
        )