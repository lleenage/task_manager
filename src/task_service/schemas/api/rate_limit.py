from pydantic import BaseModel
from typing import Optional

class RateLimitStatusResponse(BaseModel):
    """
    Схема ответа для endpoint статуса лимитов.
    Описывает текущее состояние лимитов для IP‑адреса.
    """
    ip: str
    requests_remaining: int
    limit: int
    reset_in_seconds: int
    is_limited: bool


class RateLimitErrorResponse(BaseModel):
    """
    Схема ошибки при превышении лимита.
    Возвращается с кодом 429 Too Many Requests.
    """
    detail: str = "Too Many Requests"
    retry_after: Optional[int] = None
