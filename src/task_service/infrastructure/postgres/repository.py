from datetime import datetime
from typing import Type

from sqlalchemy import and_, delete, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from task_service.core.exceptions.tasks import TaskNotFoundException
from task_service.core.logger import get_logger, log
from task_service.infrastructure.postgres.models import Task
from task_service.schemas.task import CreateTask, TaskFilters, TaskSchema, UpdateTask

logger = get_logger(__name__)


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

        base_query = select(self._tasks_collection).where(and_(*query_filters))

        # Если есть поиск, добавляем сортировку по релевантности и выделение
        if filters.search:
            ts_query = func.plainto_tsquery('russian', filters.search)
            ts_vector = func.to_tsvector(
                'russian',
                self._tasks_collection.title + ' ' + self._tasks_collection.description
            )

            # Добавляем вычисляемые поля
            query = base_query.add_columns(
                func.ts_rank(ts_vector, ts_query).label('relevance_score'),
                func.ts_headline(
                    'russian',
                    self._tasks_collection.title + ' ' + self._tasks_collection.description,
                    ts_query,
                    options='MaxWords=10, MinWords=3, ShortWord=3, HighlightAll=FALSE, MaxFragments=3'
                ).label('search_highlight')
            ).order_by(func.ts_rank(ts_vector, ts_query).desc())
        else:
            # Без поиска просто выбираем поля и сортируем по created_at
            query = base_query.order_by(self._tasks_collection.created_at.desc())

        query = query.limit(filters.limit).offset(filters.offset)
        result = await session.execute(query)
        rows = result.fetchall()

        count_query = select(func.count(self._tasks_collection.id.distinct())).where(and_(*query_filters))
        total = await session.scalar(count_query)

        task_list = []
        for row in rows:
            task_obj = row[0]
            task_data = task_obj.__dict__

            task = TaskSchema.model_validate(task_data)

            # Заполняем поля релевантности и выделения, если они есть
            if filters.search and len(row) > 1:
                task.relevance_score = row[1]  # relevance_score
                if len(row) > 2:
                    task.search_highlight = row[2]  # search_highlight
            
            task_list.append(task)

        return task_list, total or 0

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

    def _build_fulltext_filter(self, search_query: str):
        """Построить фильтр полнотекстового поиска."""
        ts_query = func.plainto_tsquery('russian', search_query)
        ts_vector = func.to_tsvector(
            'russian',
            self._tasks_collection.title + ' ' + self._tasks_collection.description
        )
        return ts_vector.op('@@')(ts_query)

    def _build_filters(self, filters: TaskFilters) -> list:
        """Построить фильтры для запроса."""
        filters_list = []

        if filters.search:
            filters_list.append(self._build_fulltext_filter(filters.search))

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
