from arq import cron
from arq.connections import RedisSettings

from task_service.core.config import settings
from task_service.domain.tasks.auto_escalate_tasks import escalate_old_pending_tasks

class WorkerSettings:
    """Настройки ARQ Worker с CRON."""

    redis_settings = RedisSettings(
        host=settings.REDIS_HOST,
        port=settings.REDIS_PORT,
        database=settings.REDIS_DB,
        password=settings.REDIS_PASSWORD,
    )
    allow_abort_jobs = True

    # CRON задача — каждый день в 9:00
    cron_jobs = [
        cron(
            escalate_old_pending_tasks,
            name="escalate_old_pending_tasks",
            second=30
            # hour=9,
            # minute=0,
            # second=0,
        ),
    ]
