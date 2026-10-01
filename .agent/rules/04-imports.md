---
title: Import rules
purpose: Prevent inverted dependencies.
when_to_read: Before adding an import or reviewing a diff.
last_updated: 2026-10-01
---
# Imports

Allowed: `from src.services.chat_service import ChatService` in `api/controllers/chat_controller.py`. Allowed: `from src.llm.base import BaseLLM` in `src/rag/pipelines/answer_pipeline.py`.

Forbidden: `api` importing `src.rag`, `src.agents`, `src.llm`, or `src.chatbot`; `src/rag` importing `src/services` or `api`; any `src` package importing `api`. Run `make check-arch`.
