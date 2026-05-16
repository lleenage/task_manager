from dishka import FromDishka
from dishka.integrations.fastapi import inject
from fastapi import APIRouter, Depends, HTTPException
from starlette import status

from task_service.api.depends import get_current_user
from task_service.core.exceptions.tasks import TaskNotFoundException
from task_service.core.logger import get_logger, log
from task_service.domain.use_cases.get_task_comment import GetCommentByTaskUseCase
from task_service.domain.use_cases.create_comment import CreateCommentUseCase
from task_service.schemas.api.comments import CreateCommentRequestPayload

from task_service.schemas.auth import AccessTokenData 
from task_service.schemas.comment import CommentResponse, CommentCreate

logger = get_logger(__name__)

comments_router = APIRouter(prefix="/tasks")


@comments_router.post(
    "/{task_id}/comment",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
@inject
@log(logger)
async def create_comment(
    task_id: int,
    content: str,
    use_case: FromDishka[CreateCommentUseCase],
    payload: CreateCommentRequestPayload,
    current_user: AccessTokenData = Depends(get_current_user),
) -> CommentResponse:
    """Создать новый комментарий."""
    try:
        comment_data = CommentCreate(
            user_name=current_user.username,
            user_id=current_user.user_id,
            content=content,
            task_id=task_id,
            **payload.model_dump(exclude={"task_id"})
        )
        result = await use_case.execute(comment=comment_data)
        return CommentResponse.model_validate(result)
    except TaskNotFoundException:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Task not found"
        )
    
    except ValueError as ve:
        logger.error(f"Validation error: {ve}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(ve)
        )
    except Exception as e:
        logger.error(f"Error creating comment: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        ) 


@comments_router.get(
    "/{task_id}/comments",
    response_model=list[CommentResponse],
)
@inject
@log(logger)
async def get_comments_for_task(
    task_id: int,
    use_case: FromDishka[GetCommentByTaskUseCase],
) -> list[CommentResponse]:
    """Получить список комментариев к задаче."""
    try:
        comments = await use_case.execute(task_id=task_id)
        return [CommentResponse.model_validate(comment) for comment in comments]
    except TaskNotFoundException:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail='Task not found'
        )
    except Exception as e:
        logger.error(f"Error getting comments for task {task_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(e)
        )