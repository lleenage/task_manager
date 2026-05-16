from pydantic import BaseModel, Field


class CreateCommentRequestPayload(BaseModel):
    """Payload для создания комментария."""

    task_id: int = Field(..., gt=0, description="ID привязанной задачи")
    content: str = Field(..., max_length=2000, description="Текст комментария") 
    user_name: str = Field(..., max_length=50, description="Имя пользователя")
    user_id: int = Field(..., description="ID пользователя")