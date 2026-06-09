import asyncio
from datetime import datetime
from typing import Dict, List, Tuple, Type

from sqlalchemy import and_, delete, func, insert, or_, select, update, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from task_service.core.exceptions.tasks import TaskNotFoundException
from task_service.core.logger import get_logger, log
from task_service.infrastructure.postgres.models import Task, TaskAssignee, Comment, TaskHistory
from task_service.schemas.task import CreateTask, TaskFilters, TaskSchema, UpdateTask
from task_service.schemas.comment import CommentCreate, CommentResponse
from task_service.core.exceptions.comments import CommentsNotFoundException
from task_service.schemas.statistics import TaskStatistics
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


class CommentRepository:
    """Репозиторий для работы с комментариями."""

    _comments_collection: Type[Comment] = Comment

    @log(logger)
    async def create_comment(
        self,
        session: AsyncSession,
        comment: CommentCreate,
    ) -> CommentResponse:
        
        task_exists = await session.scalar(
        select(Task).where(Task.id == comment.task_id)
        )
        if not task_exists:
            raise ValueError(f"Task with ID {comment.task_id} does not exist")

        values = comment.model_dump()
        query = insert(self._comments_collection).values(values).returning(self._comments_collection)

        try:
            result = await session.scalar(query)
            await session.flush()
            # await session.commit()
        except Exception as e:
            await session.rollback()
            raise RuntimeError(f"Database error when creating comment: {e}")

        return CommentResponse.model_validate(result)

    @log(logger)
    async def get_task_comments(
        self,
        session: AsyncSession,
        task_id: int
    ) -> list[CommentResponse]:
        try:
            query = (
                select(self._comments_collection)
                .where(self._comments_collection.task_id == task_id)
                .order_by(self._comments_collection.created_at.desc())
            )
            result = await session.scalars(query)
            db_comments = result.all()
            return [CommentResponse.model_validate(obj=obj) for obj in db_comments]
        
        except Exception as e:
            raise CommentsNotFoundException("Комментариев нет или они не найдены.")
        
        
class TaskStatisticsRepository:
    """Репозиторий для работы со статиcтикой задач."""

    _tasks_collection: Type[Task] = Task
    _assignee_collection: Type[TaskAssignee] = TaskAssignee

    @log(logger)
    async def get_total_tasks(
        self,
        session: AsyncSession,
    ) -> int:
        try:
            query = select(func.count(self._tasks_collection.id))
            total = await session.scalar(query)

            return total or 0
        except Exception as e:
            logger.error(f"Error fetching 'total_tasks' from database: {e}")
            raise

    
    @log(logger)
    async def get_by_status(
        self,
        session: AsyncSession,
    ) -> Dict[str, int]:
        try:
            query = (
                select(
                    self._tasks_collection.status,
                    func.count(self._tasks_collection.id)
                )
                .group_by(self._tasks_collection.status)
            )

            result = await session.execute(query)

            rows: List[Tuple[str, int]] = result.all()
            return dict(rows)
        except Exception as e:
            logger.error(f"Error fetching 'by_status' from database: {e}")
            raise
    
    @log(logger)
    async def get_by_priority(
        self,
        session: AsyncSession,
    ) -> Dict[str, int]:
        try:
            query = (
                select(
                    self._tasks_collection.priority,
                    func.count(self._tasks_collection.id)
                )
                .group_by(self._tasks_collection.priority)
            )

            result = await session.execute(query)

            rows: List[Tuple[str, int]] = result.all()
            return dict(rows)
        except Exception as e:
            logger.error(f"Error fetching 'by_priority' from database: {e}")
            raise
    
    @log(logger)
    async def get_by_assignee(
        self,
        session: AsyncSession,
    ) -> Dict[str, int]:
        try:
            query = (
                select(
                    self._assignee_collection.assignee_email,
                    func.count(self._tasks_collection.id).label("count")
                ).join(
                    self._tasks_collection,
                    self._assignee_collection.task_id == self._tasks_collection.id
                )
                .group_by(self._assignee_collection.assignee_email)
            )

            result = await session.execute(query)

            rows: List[Tuple[str, int]] = result.all()
            return dict(rows)
        except Exception as e:
            logger.error(f"Error fetching 'by_assignee' from database: {e}")
            raise
    
    @log(logger)
    async def get_tasks_statistics(
        self,
        session: AsyncSession,
    ) -> TaskStatistics:
        try:
            total_tasks = await self.get_total_tasks(session)
            by_status = await self.get_by_status(session)
            by_priority = await self.get_by_priority(session)
            by_assignees = await self.get_by_assignee(session)
            
            return TaskStatistics(
                total_tasks=total_tasks,
                by_status=by_status,
                by_priority=by_priority,
                by_assignee=by_assignees
            )
        except Exception as e:
            logger.error(f"Error fetching statistics from database: {e}")
            raise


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

        assignees_list = [
            assignee.assignee_email 
            for assignee in getattr(db_row, 'assignees_rel', [])
        ]

        task_schema = TaskSchema.model_validate(db_row)
        task_schema.assignees = assignees_list
        
        return task_schema    
    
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

        base_query = select(self._tasks_collection).where(and_(*query_filters))

        if filters.search:
            ts_query = func.plainto_tsquery('russian', filters.search)
            ts_vector = func.to_tsvector(
                'russian',
                self._tasks_collection.title + ' ' + self._tasks_collection.description
            )

            # Добавляем вычисляемые колонки и сортировку
            query = base_query.add_columns(
                func.ts_rank(ts_vector, ts_query).label('relevance_score'),
                func.ts_headline(
                    'russian',
                    self._tasks_collection.title + ' ' + self._tasks_collection.description,
                    ts_query,
                    options='MaxWords=10, MinWords=3, ShortWord=3, HighlightAll=FALSE, MaxFragments=3'
                ).label('search_highlight')
            ).order_by(func.ts_rank(ts_vector, ts_query).desc())

            query = query.options(selectinload(self._tasks_collection.assignees_rel))
        else:
            query = base_query.order_by(self._tasks_collection.created_at.desc())
            query = query.options(selectinload(self._tasks_collection.assignees_rel))

        query = query.limit(filters.limit).offset(filters.offset)

        result = await session.execute(query)
        rows = result.fetchall()

        task_list = []
        for row in rows:
            if filters.search and len(row) > 1:
                task_obj = row[0]
                relevance_score = row[1]
                search_highlight = row[2] if len(row) > 2 else None
            else:
                task_obj = row[0]
                relevance_score = None
                search_highlight = None

            task_schema = TaskSchema.model_validate(task_obj)

            assignees_list = [
                assignee.assignee_email 
                for assignee in getattr(task_obj, 'assignees_rel', [])
            ]
            
            task_schema.assignees = assignees_list

            # Добавляем поля поиска, если они были
            if relevance_score is not None:
                task_schema.relevance_score = relevance_score
            if search_highlight is not None:
                task_schema.search_highlight = search_highlight

            task_list.append(task_schema)

        return task_list, total or 0
    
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

            db_old_data = (
                select(self._tasks_collection.status, self._tasks_collection.priority)
                .where(self._tasks_collection.id == task_id)
            )
            
            result = await session.execute(db_old_data)
            old_status, old_priority = result.first() or (None, None)

            should_update_status_timestamp = False

            if "status" in values and old_status is not None and old_status != values["status"]:
                should_update_status_timestamp = True

            if "priority" in values and old_priority is not None and old_priority != values["priority"]:
                should_update_status_timestamp = True

            if should_update_status_timestamp:
                values["status_updated_at"] = datetime.utcnow()
                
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
    async def get_old_pending_status(
        self,
        session: AsyncSession,
        max_day: datetime,
    ) -> list[TaskSchema] | None:
        query = select(self._tasks_collection).where(
            (self._tasks_collection.status == "pending") &
            (self._tasks_collection.status_updated_at < max_day)
        )

        result = await session.scalars(query)
        return [TaskSchema.model_validate(obj=obj) for obj in result.all()]
    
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