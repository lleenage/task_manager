from datetime import datetime
from typing import Type

from sqlalchemy import and_, delete, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from task_service.core.exceptions.tasks import TaskNotFoundException
from task_service.core.logger import get_logger, log
from task_service.infrastructure.postgres.models import Task, TaskHistory
from task_service.schemas.task import CreateTask, TaskFilters, TaskSchema, UpdateTask
from task_service.schemas.task_history import TaskHistorySchema, TaskHistoryFilters, UpdateTaskHistory, ChangeType


logger = get_logger(__name__)

class TaskHistoryRepository:
    """Репозиторий для работы с историей задач."""

    _task_history_collection: Type[TaskHistory] = TaskHistory

    @log(logger)
    async def get_task_history(
        self,
        session: AsyncSession,
        task_id: int,
        filters: TaskHistoryFilters
    ) -> tuple[list[TaskHistorySchema], int]:
        query_filters = self._build_filters(filters, task_id)

        query = (
            select(self._task_history_collection)
            .where(and_(*query_filters))
            .limit(filters.limit)
            .offset(filters.offset)
            .order_by(self._task_history_collection.changed_at.desc())
        )

        db_rows = await session.scalars(query)

        count_query = select(func.count(self._task_history_collection.id.distinct())).where(and_(*query_filters))
        total = await session.scalar(count_query)

        return [TaskHistorySchema.model_validate(obj=obj) for obj in db_rows.all()], total or 0

    @log(logger)
    async def create_task_history(
        self,
        session: AsyncSession,
        task_id: int,
        changed_by: str,
        old_data: dict,
        new_data: dict,
        change_type: ChangeType
    ) -> TaskHistorySchema:
        
        diff = self._calculate_diff(old_data, new_data)

        if not diff:
            logger.info(f"No changes detected for task {task_id}, skipping history log")
            return None
        
        logger.debug(f"Changes before saving (task {task_id}): {diff}")
        
        task_history = UpdateTaskHistory(
                    task_id=task_id,
                    changed_by=changed_by,
                    change_type=change_type,
                    changes=diff,
                    changed_at=datetime.now(),
                )
        
        values = task_history.model_dump()
        query = insert(self._task_history_collection).values(values).returning(self._task_history_collection)
        result = await session.scalar(query)
        await session.flush()

        return TaskHistorySchema.model_validate(result)
    
    def _serialize_for_json(self, obj):
        """Рекурсивно преобразует datetime в ISO‑строки во всех уровнях вложенности."""
        if isinstance(obj, datetime):
            return obj.isoformat()
        elif isinstance(obj, dict):
            return {k: self._serialize_for_json(v) for k, v in obj.items()}
        elif isinstance(obj, list):
            return [self._serialize_for_json(item) for item in obj]
        else:
            return obj

    def _calculate_diff(
            self,
            old_data: dict | None,
            new_data: dict | None
        ) -> dict:
        """Вычисляет разницу между старым и новым состоянием."""
        diff = {}

        # задача создана
        if old_data is None and new_data is not None:
            for key, value in new_data.items():
                diff[key] = {"old": "", "new": self._serialize_for_json(value)}
            return diff
        
        # задача удалена
        elif old_data is not None and new_data is None:
            for key, value in old_data.items():
                diff[key] = {"old": self._serialize_for_json(value), "new": ""}
            return diff

        # задача обновлена
        elif old_data is not None and new_data is not None:    
            all_keys = set(old_data.keys()) | set(new_data.keys())

            for key in all_keys:
                old_val = old_data.get(key)
                new_val = new_data.get(key)

                if old_val != new_val:
                    diff[key] = {
                        "old": self._serialize_for_json(old_val),
                        "new": self._serialize_for_json(new_val)
                    }
            return diff
        
        else:
            return {}
    
    def _build_filters(self, filters: TaskHistoryFilters, task_id: int) -> list:
        """Построить фильтры для запроса."""
        filters_list = [self._task_history_collection.task_id == task_id]

        if filters.change_type:
            filters_list.append(self._task_history_collection.change_type == filters.change_type)

        if filters.from_date:
            filters_list.append(
                self._task_history_collection.changed_at >= filters.from_date
            )

        if filters.to_date:
            filters_list.append(
                self._task_history_collection.changed_at <= filters.to_date
            )
        return filters_list


class TaskRepository:
    """Репозиторий для работы с задачами."""

    _tasks_collection: Type[Task] = Task

    @log(logger)
    async def get_one_task(
        self,
        session: AsyncSession,
        task_id: int,
    ) -> TaskSchema:
        query = select(self._tasks_collection).where(self._tasks_collection.id == task_id)
        db_row = await session.scalar(query)
        if not db_row:
            raise TaskNotFoundException(task_id)
        return TaskSchema.model_validate(db_row)

    @log(logger)
    async def get_all_tasks(
        self,
        session: AsyncSession,
        filters: TaskFilters,
    ) -> tuple[list[TaskSchema], int]:
        query_filters = self._build_filters(filters)

        query = (
            select(self._tasks_collection)
            .where(and_(*query_filters))
            .limit(filters.limit)
            .offset(filters.offset)
            .order_by(self._tasks_collection.created_at.desc())
        )

        db_rows = await session.scalars(query)

        count_query = select(func.count(self._tasks_collection.id.distinct())).where(and_(*query_filters))
        total = await session.scalar(count_query)

        #list comprehension
        return [TaskSchema.model_validate(obj=obj) for obj in db_rows.all()], total or 0

    @log(logger)
    async def create_task(
        self,
        session: AsyncSession,
        task: CreateTask,
    ) -> TaskSchema:
        values = task.model_dump()
        query = insert(self._tasks_collection).values(values).returning(self._tasks_collection)
        result = await session.scalar(query)
        await session.flush()
        return TaskSchema.model_validate(result)

    @log(logger)
    async def update_task(
        self,
        session: AsyncSession,
        task_id: int,
        task: UpdateTask,
    ) -> TaskSchema:
        values = task.model_dump(exclude_unset=True, exclude_none=True)
        values["updated_at"] = datetime.utcnow()

        query = (
            update(self._tasks_collection)
            .where(self._tasks_collection.id == task_id)
            .values(values)
            .returning(self._tasks_collection)
        )

        result = await session.scalar(query)

        if result is None:
            raise TaskNotFoundException(task_id)

        await session.flush()

        return TaskSchema.model_validate(result)

    @log(logger)
    async def delete_task(
        self,
        session: AsyncSession,
        task_id: int,
    ) -> None:
        query = delete(self._tasks_collection).where(self._tasks_collection.id == task_id)

        result = await session.execute(query)

        if result.rowcount == 0:
            raise TaskNotFoundException(task_id)

        await session.flush()

    def _build_filters(self, filters: TaskFilters) -> list:
        """Построить фильтры для запроса."""
        filters_list = []

        if filters.search:
            search_pattern = f"%{filters.search}%"
            filters_list.append(
                or_(
                    self._tasks_collection.title.ilike(search_pattern),
                    self._tasks_collection.description.ilike(search_pattern),
                )
            )

        if filters.status:
            filters_list.append(self._tasks_collection.status == filters.status)

        if filters.priority:
            filters_list.append(self._tasks_collection.priority == filters.priority)

        if filters.assignee:
            filters_list.append(self._tasks_collection.assignee == filters.assignee)

        if filters.created_by:
            filters_list.append(self._tasks_collection.created_by == filters.created_by)

        if filters.created_at_gte:
            filters_list.append(self._tasks_collection.created_at >= filters.created_at_gte)

        if filters.created_at_lte:
            filters_list.append(self._tasks_collection.created_at <= filters.created_at_lte)

        return filters_list

    @log(logger)
    async def get_total_tasks_count(self, session: AsyncSession) -> int:
        query = select(func.count()).select_from(self._tasks_collection)
        result = await session.scalar(query)
        return result or 0

    @log(logger)
    async def get_tasks_count_by_status(self, session: AsyncSession) -> dict[str, int]:
        query = (
            select(self._tasks_collection.status, func.count(self._tasks_collection.id))
            .group_by(self._tasks_collection.status)
        )
        result = await session.execute(query)
        return {row[0]: row[1] for row in result.fetchall()}

    @log(logger)
    async def get_tasks_count_by_priority(self, session: AsyncSession) -> dict[str, int]:
        query = (
            select(self._tasks_collection.priority, func.count(self._tasks_collection.id))
            .group_by(self._tasks_collection.priority)
        )
        result = await session.execute(query)
        return {row[0]: row[1] for row in result.fetchall()}
