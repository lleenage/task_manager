from dishka import FromDishka
from dishka.integrations.fastapi import inject
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy.exc import SQLAlchemyError
from starlette import status
from pydantic import ValidationError
from redis.asyncio import Redis
from redis.client import PubSub  
from task_service.api.depends import get_current_user
from task_service.core.exceptions.tasks import TaskNotFoundException
from task_service.core.logger import get_logger, log
from task_service.domain.use_cases.create_task import CreateTaskUseCase
from task_service.domain.use_cases.delete_task import DeleteTaskUseCase
from task_service.domain.use_cases.get_tasks import GetTasksUseCase
from task_service.domain.use_cases.update_task import UpdateTaskUseCase
from task_service.schemas.api.pagination import Pagination
from task_service.schemas.api.tasks import (
    CreateTaskRequestPayload,
    TaskResponse,
    TasksResponse,
    TasksRequest,
    UpdateTaskRequestPayload,
)
from task_service.schemas.auth import AccessTokenData
from task_service.schemas.task import CreateTask, TaskFilters, UpdateTask
from task_service.infrastructure.redis.cache_invalidator import CacheInvalidator
from task_service.infrastructure.redis.task_event_publisher import TaskEventPublisher


logger = get_logger(__name__)

tasks_router = APIRouter(prefix="/tasks")


@tasks_router.websocket("/ws/{user_id}")
@inject
@log(logger)
async def websocket_tasks(
    websocket: WebSocket,
    user_id: str,
    redis: FromDishka[Redis]
):
    await websocket.accept()
    logger.info(f"Client connected: {user_id}")

    pubsub: PubSub = redis.pubsub()
    channel = f"tasks:user:{user_id}"

    try:
        await pubsub.subscribe(channel)
        logger.info(f"Subscribed to channel: {channel}")

        while True:
            # get_message возвращает None, если таймаут (1 сек) и сообщений нет
            message = await pubsub.get_message(timeout=1.0)

            if message and message["type"] == "message":
                raw_data = message["data"]
                data = raw_data.decode("utf-8") if isinstance(raw_data, bytes) else raw_data
                
                await websocket.send_text(data)

    except WebSocketDisconnect:
        logger.info(f"Client disconnected: {user_id}")
    finally:
        # Критически важно: отписываемся и закрываем pubsub
        await pubsub.unsubscribe(channel)
        await pubsub.close()
        logger.info(f"Cleanup done for user {user_id}")
        

@tasks_router.get(
    "",
    response_model=Pagination[TasksResponse],
)
@inject
@log(logger)
async def get_all_tasks(
    use_case: FromDishka[GetTasksUseCase],
    request: TasksRequest = Depends()
) -> Pagination[TaskResponse]:
    """Получить список задач с фильтрацией и пагинацией."""
    try:
        records, total = await use_case.execute(
            filters=TaskFilters.model_validate(request.model_dump()),
        )
        return Pagination(limit=request.limit, offset=request.offset, items=records, total=total)
    except Exception as e:
        logger.error(f"Error getting tasks: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@tasks_router.get(
    "/{task_id}",
    response_model=TaskResponse,
)
@inject
@log(logger)
async def get_task(
    task_id: int,
    use_case: FromDishka[GetTasksUseCase],
) -> TaskResponse:
    """Получить задачу по ID."""
    try:
        task_schema = await use_case.get_by_id(task_id)
        return TaskResponse(**task_schema.model_dump())
    except TaskNotFoundException as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))


@tasks_router.post(
    "",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
@inject
@log(logger)
async def create_task(
    cache_invalidator: FromDishka[CacheInvalidator],
    use_case: FromDishka[CreateTaskUseCase],
    payload: CreateTaskRequestPayload,
    current_user: AccessTokenData = Depends(get_current_user),
) -> TaskResponse:
    """Создать новую задачу."""
    try:
        create_task = await use_case.execute(
            task=CreateTask(created_by=current_user.username, **payload.model_dump()),
        )        
        await cache_invalidator.invalidate_task_statistics()

        return TaskResponse.model_validate(create_task)
    
    except Exception as e:
        logger.error(f"Error creating task: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@tasks_router.put(
    "/{task_id}",
    response_model=TaskResponse,
)
@inject
@log(logger)
async def update_task(
    cache_invalidator: FromDishka[CacheInvalidator],
    payload: UpdateTaskRequestPayload,
    task_id: int,
    use_case: FromDishka[UpdateTaskUseCase],
    current_user: AccessTokenData = Depends(get_current_user),
) -> TaskResponse:
    """Обновить задачу."""
    try:
        update_task = await use_case.execute(
            task=UpdateTask.model_validate(payload.model_dump(exclude_unset=True)),
            task_id=task_id,
            updated_by=current_user.username,
        )        
        await cache_invalidator.invalidate_task_statistics()

        return TaskResponse.model_validate(update_task)
    
    except TaskNotFoundException as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        logger.error(f"Error updating task {task_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )


@tasks_router.delete(
    "/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
@inject
@log(logger)
async def delete_task(
    cache_invalidator: FromDishka[CacheInvalidator],
    task_id: int,
    use_case: FromDishka[DeleteTaskUseCase],
) -> None:
    """Удалить задачу по ID."""
    try:
        await use_case.execute(task_id=task_id)

        await cache_invalidator.invalidate_task_statistics()
        
    except TaskNotFoundException as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
