from pydantic import BaseModel

from typing import Dict


class TaskStatistics(BaseModel):
    
    total_tasks: int
    by_status: Dict[str, int]   # {"pending": 5, "in_progress": 3, ...}
    by_priority: Dict[str, int]
    by_assignee: Dict[str, int]