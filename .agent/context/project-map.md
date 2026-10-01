---
title: Project map
purpose: Describe every scaffold folder and a representative file.
when_to_read: At session start and after structure changes.
last_updated: 2026-10-01
---
# Annotated Tree

`api/` HTTP (`controllers/chat_controller.py`, `schemas/chat_schema.py`, `middleware/`); `src/core/` shared platform (`config.py`); `src/services/` use cases (`rag_service.py`); `src/llm/` interfaces/providers (`base.py`); `src/prompts/` templates; `src/rag/{loaders,chunkers,embeddings,vectorstores,retrievers,rerankers,pipelines}` retrieval pieces; `src/agents/{tools,graphs,planners}` agent behavior; `src/chatbot/{memory,guardrails}` conversations; `src/{repositories,models,evaluation,utils}` support.

`tests/{unit,integration,e2e}` verifies scope; `configs/` holds non-secret assets; ignored `data/{raw,processed,vector_db}` holds runtime material; `scripts/` validates repository rules; `docs/` guides humans; `.agent/` guides coding agents. Each folder README specifies exclusions.
