from datetime import datetime
from enum import Enum
from typing import Optional, Dict, Any
from task_service.schemas.api.pagination import PaginationAwareRequest

from pydantic import BaseModel, ConfigDict


class ChangeType(str, Enum):
    """Типы изменений задачи."""

    CREATED = "created"
    UPDATED = "updated"
    DELETED = "deleted"


class BaseTaskHistory(BaseModel):
    """Базовая схема истории."""

    model_config = ConfigDict(from_attributes=True)

    task_id: int
    changed_by: str
    change_type: ChangeType
    changes: Dict[str, Any]
    changed_at: datetime


class UpdateTaskHistory(BaseTaskHistory):
    """Схема для обновления истории."""

    pass


class TaskHistorySchema(BaseTaskHistory):

    id: int


class TaskHistoryResponse(BaseModel):
    """Ответ с данными задачи."""

    id: int
    task_id: int
    changed_by: str
    change_type: ChangeType
    changes: dict
    changed_at: datetime

    model_config = ConfigDict(from_attributes=True)


class TaskHistoryRequest(PaginationAwareRequest):
    """Запрос списка задач с фильтрацией."""

    change_type: Optional[ChangeType] = None
    from_date: Optional[datetime] = None
    to_date: Optional[datetime] = None

    
class TaskHistoryFilters(BaseModel):
    """Фильтры для получения истории изменения задач."""

    limit: int = 10
    offset: int
    change_type: Optional[ChangeType] = None
    from_date: Optional[datetime] = None
    to_date: Optional[datetime] = None