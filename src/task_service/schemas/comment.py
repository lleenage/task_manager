from pydantic import BaseModel
from datetime import datetime
from enum import Enum


class CommentCreate(BaseModel):
    """Схема для создания комментария."""

    user_name: str
    content: str
    task_id: int

class CommentResponse(BaseModel):
    """Схема ответа на получение комментариев."""

    id: int
    task_id: int
    user_name: str
    content: str
    created_at: datetime

    class Config:
        from_attributes = True
        orm_mode = True

class CommentEventType(str, Enum):
    """Типы событий комментария."""

    CREATED = "created"


# ======== RabbitMQ Messages ========

class CommentNotificationMessage(BaseModel):
    """Сообщение для RabbitMQ о событии задачи."""

    task_id: int
    comment_id: int
    content: str
    user_name: str
    event_type: CommentEventType

