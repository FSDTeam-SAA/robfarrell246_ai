---
title: Technology stack
purpose: Record selected libraries and intentional omissions.
when_to_read: Before adding dependencies or integrations.
last_updated: 2026-10-06
---
# Stack

Python 3.11+; FastAPI; Pydantic v2 and pydantic-settings; Uvicorn; uv for dependency management; pytest, pytest-asyncio, respx and httpx for tests; Ruff.

Providers (the only allowed ones): `anthropic` SDK (Claude: text, JSON, vision), `google-genai` with `vertexai=True` and `GOOGLE_API_KEY` (Vertex image model, embeddings), plain `httpx` REST for Google Geocoding / Places (New) / Routes and the US Census Geocoder + ACS. `pyyaml` for domain config, `jinja2` for prompt templates.

Never add: a database/ORM, Redis, Celery, OpenAI, Mapbox, Replicate, Stability, LangChain, LangGraph or self-hosted models. Model names always come from env (`ANTHROPIC_MODEL`, `VERTEX_IMAGE_MODEL`, `VERTEX_EMBEDDING_MODEL`).
