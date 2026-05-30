from datetime import datetime, timezone
from typing import Type

from sqlalchemy import and_, delete, func, insert, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from task_service.core.exceptions.tasks import TaskNotFoundException
from task_service.core.logger import get_logger, log
from task_service.infrastructure.postgres.models import Task, TaskAssignee
from task_service.schemas.task import CreateTask, TaskFilters, TaskSchema, UpdateTask

logger = get_logger(__name__)


class TaskAssigneeRepository:
    """Репозиторий для работы с исполнителями задач."""

    _task_assignee_collection: Type[TaskAssignee] = TaskAssignee

    @log(logger)
    async def bulk_create(
        self,
        session: AsyncSession,
        assignees: list[TaskAssignee]
    ) -> None:
        """Массовое создание записей об исполнителях."""
        session.add_all(assignees)
        await session.flush()

    @log(logger)
    async def delete_by_task_id(
        self,
        session: AsyncSession,
        task_id: int
    ) -> None:
        """Удалить всех исполнителей для задачи."""
        stmt = delete(self._task_assignee_collection).where(
            self._task_assignee_collection.task_id == task_id
            )
        await session.execute(stmt)
        await session.flush()

    @log(logger)
    async def get_assignees_by_task_id(
        self,
        session: AsyncSession,
        task_id: int
    ) -> list[str]:
        """Получить список email исполнителей для задачи."""
        stmt = select(self._task_assignee_collection.assignee_email).where(
            self._task_assignee_collection.task_id == task_id
        )
        result = await session.execute(stmt)
        return [row for row in result.scalars().all()]


class TaskRepository:
    """Репозиторий для работы с задачами."""

    _tasks_collection: Type[Task] = Task

    def __init__(self):
        self._assignee_repository = TaskAssigneeRepository()

    @log(logger)
    async def get_one_task(
        self,
        session: AsyncSession,
        task_id: int,
    ) -> TaskSchema:
        query = (
            select(self._tasks_collection)
            .where(self._tasks_collection.id == task_id)
            .options(selectinload(self._tasks_collection.assignees_rel))
        )
        db_row = await session.scalar(query)
        if not db_row:
            raise TaskNotFoundException(task_id)
        
        assignees_list = await self._assignee_repository.get_assignees_by_task_id(session, task_id)

        task_data = db_row.__dict__.copy()
        task_data["assignees"] = assignees_list
        
        return TaskSchema.model_validate(task_data)    

    @log(logger)
    async def get_all_tasks(
        self,
        session: AsyncSession,
        filters: TaskFilters,
    ) -> tuple[list[TaskSchema], int]:
        query_filters = self._build_filters(filters)

        count_query = (
            select(func.count(self._tasks_collection.id.distinct()))
            .where(and_(*query_filters))
        )
        total = await session.scalar(count_query)

        query = (
            select(self._tasks_collection)
            .where(and_(*query_filters))
            .limit(filters.limit)
            .offset(filters.offset)
            .order_by(self._tasks_collection.created_at.desc())
            .options(selectinload(self._tasks_collection.assignees_rel))
        )

        db_rows = await session.scalars(query)

        tasks = []
        for db_task in db_rows:
            assignees_list = await self._assignee_repository.get_assignees_by_task_id(session, db_task.id)

            task_data = db_task.__dict__.copy()
            task_data["assignees"] = assignees_list

            tasks.append(TaskSchema.model_validate(task_data))
            
        return tasks, total or 0
    
    @log(logger)
    async def create_task(
        self,
        session: AsyncSession,
        task: CreateTask,
    ) -> TaskSchema:
        try:
            values = task.model_dump(exclude={"assignees"})
            query = insert(self._tasks_collection).values(values).returning(self._tasks_collection)
            result = await session.scalar(query)
            await session.flush()

            task_id = result.id

            if task.assignees:
                new_assignees = [
                    TaskAssignee(task_id=task_id, assignee_email=email)
                    for email in task.assignees
                ]
                await self._assignee_repository.bulk_create(session, new_assignees)

            await session.commit()
            
            # Загружаем assignees после коммита
            assignees_list = await self._assignee_repository.get_assignees_by_task_id(session, task_id)

            task_data = result.__dict__.copy()
            task_data["assignees"] = assignees_list

            return TaskSchema.model_validate(task_data)
        except Exception as e:
            await session.rollback()  # Откатываем транзакцию при ошибке
            logger.error(f"Error creating task: {e}")
            raise

    @log(logger)
    async def update_task(
        self,
        session: AsyncSession,
        task_id: int,
        task: UpdateTask,
    ) -> TaskSchema:
        try:
            values = task.model_dump(exclude_unset=True, exclude_none=True)
            values["updated_at"] = datetime.now()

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

            assignees_list = await self._assignee_repository.get_assignees_by_task_id(session, task_id)

            task_schema_dict = result.__dict__.copy()
            task_schema_dict["assignees"] = assignees_list

            return TaskSchema.model_validate(task_schema_dict)
        except Exception as e:
            await session.rollback()
            logger.error(f"Error updating task {task_id}: {e}")
    
    @log(logger)
    async def delete_task(
        self,
        session: AsyncSession,
        task_id: int,
    ) -> None:
        # Удаляем всех исполнителей задачи через репозиторий
        await self._assignee_repository.delete_by_task_id(session, task_id)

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