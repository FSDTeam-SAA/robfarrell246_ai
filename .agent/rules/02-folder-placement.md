---
title: Folder placement
purpose: Route every change to its canonical folder.
when_to_read: When choosing a path for new code.
last_updated: 2026-10-01
---
# Placement

Use `api/controllers/search_controller.py` for an endpoint, `api/schemas/search_schema.py` for contracts, and `src/services/search_service.py` for its workflow. Put templates in `src/prompts/`, provider adapters in `src/llm/providers/`, retrieval parts in `src/rag/`, tools in `src/agents/tools/`, and persistence in `src/repositories/`.

The full decision table is in `AGENTS.md`; the annotated inventory is `context/project-map.md`. Ask instead of inventing a new location.
