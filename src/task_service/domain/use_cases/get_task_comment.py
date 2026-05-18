from task_service.core.logger import get_logger, log
from task_service.infrastructure.postgres.database import Database
from task_service.infrastructure.postgres.repository import CommentRepository
from task_service.infrastructure.redis.repository import RedisRepository
from task_service.schemas.comment import CommentResponse

logger = get_logger(__name__)


class GetCommentByTaskUseCase:
    """Use case для получения комментариев для задач."""

    def __init__(
        self,
        database: Database,
        repository: CommentRepository,
        cache: RedisRepository,
    ) -> None:
        self._database = database
        self._repository = repository
        self._cache = cache

    @log(logger)
    async def execute(
        self,
        task_id: int,
    ) -> list[CommentResponse]:
        """Получить список комментариев."""
        async with self._database.session() as session:
            return await self._repository.get_task_comments(session=session, task_id=task_id)