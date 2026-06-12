from dishka import FromDishka
from dishka.integrations.fastapi import inject
from fastapi import APIRouter, Depends, HTTPException
from starlette import status

from task_service.core.exceptions.tasks import TaskNotFoundException
from task_service.core.logger import get_logger, log
from task_service.domain.use_cases.get_tasks import GetTasksUseCase
from task_service.domain.use_cases.get_task_history import GetTaskHistoryUseCase
from task_service.schemas.task_history import TaskHistoryResponse, TaskHistoryFilters, TaskHistoryRequest
from task_service.schemas.api.pagination import Pagination


logger = get_logger(__name__)

task_history_router = APIRouter(prefix="/tasks")


@task_history_router.get(
    "/{task_id}/history",
    response_model=Pagination[TaskHistoryResponse]
)
@inject
@log(logger)
async def get_task_history(
    task_id: int,
    history_use_case: FromDishka[GetTaskHistoryUseCase],
    get_task_use_case: FromDishka[GetTasksUseCase],
    request: TaskHistoryRequest = Depends()
) -> Pagination[TaskHistoryResponse]:
    """Получить истрию изменений по ID задачи с фильтрацией и пагинацией."""
    try:
        await get_task_use_case.get_by_id(task_id)
    except TaskNotFoundException as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    try:
        records, total = await history_use_case.execute(
            task_id=task_id,
            filters=TaskHistoryFilters.model_validate(request.model_dump())
        )
        return Pagination(limit=request.limit, offset=request.offset, items=records, total=total)
    except Exception as e:
        logger.error(f"Error getting task history: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e)) 