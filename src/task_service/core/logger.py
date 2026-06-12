import logging
import sys
import json
from functools import wraps
from typing import Any, Awaitable, Callable, TypeVar, Union

from task_service.core.config import settings


LOG_COLORS = {
    logging.DEBUG: "\033[36m",  # Cyan
    logging.INFO: "\033[32m",  # Green
    logging.WARNING: "\033[33m",  # Yellow
    logging.ERROR: "\033[31m",  # Red
    logging.CRITICAL: "\033[35m",  # Magenta
}

RESET_COLOR = "\033[0m"

FuncType = TypeVar("FuncType", bound=Callable[..., Union[Any, Awaitable[Any]]])


class ColoredFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        log_color = LOG_COLORS.get(record.levelno, "")
        original_msg = record.msg
        record.msg = f"{log_color}{record.msg}{RESET_COLOR}"
        result = super().format(record)
        record.msg = original_msg
        return result
    

class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        log_entry = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S.%fZ"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "filename": record.filename,
            "lineno": record.lineno,
            "funcName": record.funcName,
        }
        # Автоматически подхватывает extra={...}
        if hasattr(record, "extra_data"):
            log_entry.update(record.extra_data)
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)
            
        return json.dumps(log_entry, ensure_ascii=False)


def is_coroutine_function(func: Callable[..., Any]) -> bool:
    return bool(func.__code__.co_flags & 0x80)


def setup_logging() -> None:
    """Настройка базового логирования."""
    log_level = getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO)
    
    # Настраиваем root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)
    
    # Убираем все существующие handlers
    root_logger.handlers.clear()
    
    # Добавляем наш colored handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(log_level)

    # Выбираем форматтер на основе settings.DOCKER_ENV
    if getattr(settings, "DOCKER_ENV", False):
        formatter = JsonFormatter("%(message)s")
    else:
        formatter = ColoredFormatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
        
    console_handler.setFormatter(formatter)
    root_logger.addHandler(console_handler)


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    logger.propagate = True  # Используем root logger
    return logger


async def _async_log_execution(
    logger: logging.Logger,
    func: Callable[..., Awaitable[Any]],
    *args: Any,
    **kwargs: Any,
) -> Any:
    try:
        result = await func(*args, **kwargs)
        logger.info(f"Successfully executed {func.__name__}")
        return result
    except Exception as error:
        logger.error(f"Error in {func.__name__}: {error}")
        raise error


def _sync_log_execution(
    logger: logging.Logger,
    func: Callable[..., Any],
    *args: Any,
    **kwargs: Any,
) -> Any:
    try:
        result = func(*args, **kwargs)
        logger.info(f"Successfully executed {func.__name__}")
        return result
    except Exception as error:
        logger.error(f"Error in {func.__name__}: {error}")
        raise error


def log(logger: logging.Logger) -> Callable[[FuncType], FuncType]:
    def decorator(func: FuncType) -> FuncType:
        if is_coroutine_function(func):

            @wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                return await _async_log_execution(logger, func, *args, **kwargs)

            return async_wrapper  # type: ignore
        else:

            @wraps(func)
            def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
                return _sync_log_execution(logger, func, *args, **kwargs)

            return sync_wrapper  # type: ignore

    return decorator
