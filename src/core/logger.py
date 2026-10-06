"""Application logging setup; feature decisions and request formatting do not belong here."""

import logging
from collections.abc import Iterable
from contextvars import ContextVar

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
_REDACTED = "***"
QUIET_LOGGERS = ("httpx", "httpx2", "httpcore", "anthropic", "google_genai", "urllib3")


class _ContextFilter(logging.Filter):
    """Attach the current request_id and redact configured secret values."""

    def __init__(self, secrets: Iterable[str]) -> None:
        super().__init__()
        self._secrets = [secret for secret in secrets if len(secret) >= 6]

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        if self._secrets:
            message = record.getMessage()
            for secret in self._secrets:
                message = message.replace(secret, _REDACTED)
            record.msg, record.args = message, None
        return True


def configure_logging(level: str, secrets: Iterable[str] = ()) -> None:
    """Configure root logging once with request context and secret redaction."""
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s [req=%(request_id)s] %(message)s")
    )
    handler.addFilter(_ContextFilter(secrets))
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level.upper())
    # HTTP client libraries log full URLs (API keys in query strings, presigned signatures).
    for noisy in QUIET_LOGGERS:
        logging.getLogger(noisy).setLevel(logging.WARNING)


def bind_request_id(request_id: str) -> None:
    """Bind the backend request_id to log lines emitted in the current context."""
    request_id_var.set(request_id)


def get_logger(name: str) -> logging.Logger:
    """Return a named standard-library logger."""
    return logging.getLogger(name)
