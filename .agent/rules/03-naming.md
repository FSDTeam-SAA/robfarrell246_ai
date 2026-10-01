---
title: Naming conventions
purpose: Keep source discovery mechanical and consistent.
when_to_read: Before creating or renaming files and classes.
last_updated: 2026-10-01
---
# Naming

Use `snake_case` and role suffixes: `_controller`, `_schema`, `_service`, `_repository`, `_tool`, `_loader`, `_retriever`, `_provider`. Match each main class in PascalCase: `PdfLoader`, `ChatService`.

One tool per `src/agents/tools/*_tool.py`; one provider per `src/llm/providers/*_provider.py`. API schemas remain in `api/schemas`; domain/DB models remain in `src/models`.
