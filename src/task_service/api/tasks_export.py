from fastapi import APIRouter, Query, HTTPException
from fastapi.responses import StreamingResponse

from dishka import FromDishka
from dishka.integrations.fastapi import inject
from datetime import datetime
from typing import Optional

from task_service.domain.use_cases.export_tasks_to_csv import ExportTasksToCSVUseCase
from task_service.schemas.task import TaskFilters
from task_service.core.logger import get_logger, log

logger = get_logger(__name__)

tasks_export_router = APIRouter(prefix="/tasks")

@tasks_export_router.get("/export", response_model=None)
@inject
@log(logger)
async def export_tasks_to_csv(
    use_case: FromDishka[ExportTasksToCSVUseCase],
    status: Optional[str] = Query(None),
    priority: Optional[str] = Query(None),
    assignee: Optional[str] = Query(None),
    created_from: Optional[datetime] = Query(None),
    created_to: Optional[datetime] = Query(None),
    format: str = Query("csv"),
    # use_case: ExportTasksToCSVUseCase = FromDishka(ExportTasksToCSVUseCase)
):
    """
    Экспортировать задачи в CSV с фильтрами.
    """

    if format != "csv":
        raise HTTPException(
            status_code=400,
            detail="Only CSV format is supported"
        )

    filters = TaskFilters(
        status=status,
        priority=priority,
        assignee=assignee,
        created_at_gte=created_from,
        created_at_lte=created_to,
        limit=None,
        offset=0
    )

    try:
        logger.info(f"Starting CSV export with filters: {filters}")
        csv_bytes = await use_case.execute(filters=filters)

        return StreamingResponse(
            content=iter([csv_bytes]),
            media_type="text/csv",
            headers={
                "Content-Disposition": 'attachment; filename="tasks_export.csv"',
                "Content-Type": "text/csv; charset=utf-8"
            }
        )
    except Exception as e:
        logger.error(f"Error during CSV export: {e}")
        raise HTTPException(status_code=500, detail="Failed to generate CSV export")