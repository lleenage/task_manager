from typing import Final

from task_service.core.exceptions.base import EntityNotFoundException

class CommentsNotFoundException(EntityNotFoundException):
    """Комментарией нет или не найдены."""

    def __init__(self, task_id: int) -> None:
        super().__init__(entity="Comment", entity_id=task_id)