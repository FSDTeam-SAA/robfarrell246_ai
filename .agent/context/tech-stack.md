---
title: Technology stack
purpose: Record selected libraries and intentional omissions.
when_to_read: Before adding dependencies or integrations.
last_updated: 2026-10-01
---
# Stack

Python 3.11+; FastAPI for HTTP; Pydantic v2 and pydantic-settings for typed configuration; Uvicorn runtime; pytest/httpx for tests; Ruff for lint/format; Docker Compose for local service startup.

Heavy AI libraries are intentionally absent. Add a provider library only through an interface, factory, documented config, tests, and an ADR.
