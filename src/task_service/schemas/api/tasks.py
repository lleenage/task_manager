from datetime import datetime
from typing import Optional

from fastapi import Query
from pydantic import BaseModel, Field, EmailStr

from task_service.schemas.api.pagination import PaginationAwareRequest
from task_service.schemas.task import TaskPriority, TaskStatus


class TasksRequest(PaginationAwareRequest):
    """Запрос списка задач с фильтрацией."""

    search: Optional[str] = None
    status: Optional[TaskStatus] = None
    priority: Optional[TaskPriority] = None
    created_by: Optional[str] = None
    created_at_gte: Optional[datetime] = None
    created_at_lte: Optional[datetime] = None


class TaskIDs(BaseModel):
    """Список ID задач."""

    ids: list[int] = []


class CreateTaskRequestPayload(BaseModel):
    """Payload для создания задачи."""

    title: str = Field(..., min_length=1, max_length=255, description="Название задачи")
    description: Optional[str] = Field(None, max_length=2000, description="Описание задачи")
    status: TaskStatus = Field(default=TaskStatus.TODO, description="Статус задачи")
    priority: TaskPriority = Field(default=TaskPriority.MEDIUM, description="Приоритет задачи")
    assignees: Optional[list[str]] = Field(
        None,
        min_items=0,
        max_items=100,
        description="Исполнители (email‑адреса)"
    )
    due_date: Optional[datetime] = Field(None, description="Срок выполнения")


class UpdateTaskRequestPayload(BaseModel):
    """Payload для обновления задачи."""

    title: Optional[str] = Field(None, min_length=1, max_length=255)
    description: Optional[str] = Field(None, max_length=2000)
    status: Optional[TaskStatus] = None
    priority: Optional[TaskPriority] = None
    assignees: Optional[list[str]] = Field(
        None,
        min_items=0,
        max_items=100
    )
    due_date: Optional[datetime] = None


class TaskResponse(BaseModel):
    """Ответ с данными при поиске одной задачи."""

    id: int
    title: str
    description: Optional[str] 
    status: TaskStatus
    status_updated_at: datetime
    priority: TaskPriority
    assignees: Optional[list[str]]
    due_date: Optional[datetime]
    created_by: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class TasksResponse(TaskResponse):
    """Ответ с данными при поиске множества задач с фильтрацией."""

    relevance_score: Optional[float] = None  # балл релевантности
    search_highlight: Optional[str] = None  # текст с выделением
