from starlette.types import ASGIApp
from fastapi import Request, Response
from task_service.infrastructure.redis.repository import RedisRepository
from task_service.schemas.api.rate_limit import RateLimitErrorResponse
from task_service.core.logger import get_logger

logger = get_logger(__name__)

class RateLimitMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        redis_repo: RedisRepository,
        requests_per_minute: int = 100,
        window_seconds: int = 60
    ):
        self.app = app
        self.redis_repo = redis_repo
        self.requests_per_minute = requests_per_minute
        self.window_seconds = window_seconds

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # получаем IP‑адрес клиента
        client_info = scope.get("client")
        if client_info and len(client_info) > 0:
            client_ip = client_info[0]
        else:
            client_ip = "unknown"

        try:
            # Проверяем лимит через Redis
            limit_info = await self.redis_repo.is_rate_limited(
                client_ip,
                self.requests_per_minute,
                self.window_seconds
            )

            if limit_info["is_limited"]:
                # Формируем ответ 429 Too Many Requests
                response_body = RateLimitErrorResponse(
                    retry_after=limit_info["reset_in"]
                ).model_dump_json()

                reset_in = max(1, limit_info.get("reset_in", self.window_seconds))
                remaining = max(0, limit_info.get("remaining", 0))

                await send({
                    "type": "http.response.start",
                    "status": 429,
                    "headers": [
                        (b"content-length", str(len(response_body)).encode()),
                        (b"content-type", b"application/json; charset=utf-8"),
                        (b"X-RateLimit-Limit", str(self.requests_per_minute).encode()),
                        (b"X-RateLimit-Remaining", str(remaining).encode()),
                        (b"Retry-After", str(reset_in).encode()),
                    ]
                })
                await send({
                    "type": "http.response.body",
                    "body": response_body.encode(),
                })
            else:
                # Добавляем заголовки к ответу для разрешённых запросов
                async def custom_send(message):
                    if message["type"] == "http.response.start":
                        headers = message.get("headers", [])
                        headers.extend([
                            (b"X-RateLimit-Limit", str(self.requests_per_minute).encode()),
                            (b"X-RateLimit-Remaining", str(limit_info.get("remaining", self.requests_per_minute)).encode()),
                            (b"X-RateLimit-Window", str(self.window_seconds).encode()),
                        ])
                        message["headers"] = headers
                    await send(message)

                # Гарантируем, что ответ будет отправлен
                await self.app(scope, receive, custom_send)
        except Exception as e:
            logger.error(f"Критическая ошибка в RateLimitMiddleware для IP {client_ip}: {e}")
            response_body = b"Internal Server Error"
            await send({
                "type": "http.response.start",
                "status": 500,
                "headers": [
                    (b"content-length", str(len(response_body)).encode()),
                    (b"content-type", b"text/plain; charset=utf-8"),
                ]
            })
            await send({
                "type": "http.response.body",
                "body": response_body,
            })
