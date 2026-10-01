---
title: Architecture layers
purpose: Define legal dependency direction.
when_to_read: Before designing or changing production code.
last_updated: 2026-10-01
---
# Architecture

`api/controllers → src/services → src/{rag,agents,chatbot} → src/{llm,core}`. Dependencies point right/down only. Repositories and models support lower feature layers; never API.

Controllers validate schemas, call one service, and return a schema. Example allowed: `api/controllers/chat_controller.py` importing `src.services.chat_service`. Forbidden: that controller importing `src.rag.retrievers.hybrid_retriever`.

See `docs/ARCHITECTURE.md` for request flows.
