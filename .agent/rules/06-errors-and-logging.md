---
title: Errors and logging
purpose: Make failures safe and consistently observable.
when_to_read: When adding failure handling or log events.
last_updated: 2026-10-01
---
# Errors and Logging

Raise an appropriate `src.core.exceptions.AppError` subclass (`NotFoundError`, `ValidationError`, `LLMProviderError`, `RetrievalError`). HTTP translation belongs only in `api/exception_handlers.py`.

Obtain loggers from `src.core.logger`; include safe identifiers and outcomes, never API keys, secrets, raw documents, or sensitive prompts.
