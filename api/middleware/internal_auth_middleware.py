"""Require X-Internal-Secret on every route except /health (and docs outside production)."""

import hmac

from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

HEADER = "x-internal-secret"
PUBLIC_PATHS = frozenset({"/health"})
DOCS_PATHS = frozenset({"/docs", "/docs/oauth2-redirect", "/redoc", "/openapi.json"})


class InternalAuthMiddleware:
    """Pure ASGI middleware; fails closed when no secret is configured."""

    def __init__(self, app: ASGIApp, *, secret: str, docs_public: bool) -> None:
        self._app = app
        self._secret = secret.encode()
        self._public = PUBLIC_PATHS | DOCS_PATHS if docs_public else PUBLIC_PATHS

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in self._public:
            await self._app(scope, receive, send)
            return
        provided = Headers(scope=scope).get(HEADER, "").encode()
        if not self._secret or not hmac.compare_digest(provided, self._secret):
            response = JSONResponse(
                status_code=401,
                content={
                    "status": "failed",
                    "errors": [
                        {
                            "module": "auth",
                            "code": "unauthorized",
                            "message": "Missing or invalid X-Internal-Secret.",
                            "retryable": False,
                        }
                    ],
                },
            )
            await response(scope, receive, send)
            return
        await self._app(scope, receive, send)
