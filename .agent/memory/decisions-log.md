---
title: Agent decisions log
purpose: Preserve non-obvious architecture decisions between sessions.
when_to_read: At session start and after making a design choice.
last_updated: 2026-10-06
---
# Decisions

## 2026-10-01 — Initial scaffold

Use FastAPI, Pydantic settings, and explicit interfaces without a heavy AI framework. Reason: preserve provider and pipeline flexibility.

## 2026-10-06 — VisionItForMe AI microservice (step 1, approved plan)

- New layers `src/integrations/` (non-LLM providers + backend/presigned/callback clients) and `src/analysis/` (deterministic domain logic). `src/llm`, `src/integrations` and `src/analysis` never import each other; services compose them. Enforced by `allowed_src_imports` in `structure.json`.
- API schemas mirror domain models (the `api/` → `src/models` ban stays). Controllers convert with `Schema.model_validate(domain.model_dump())`; contract tests catch drift.
- Template stub endpoints (chat/rag/agent/ingestion) removed; routes are `/health` and `/v1/*` per spec.
- Claude structured output uses `output_config.format` (json_schema via `anthropic.transform_schema`), not forced tool_choice (400 on current models). The SDK has no `temperature`; low variance comes from `output_config.effort` (`ANTHROPIC_EFFORT`, default `low`). The last static system block carries `cache_control`.
- Images go to Claude as base64 after download through `PresignedUrlClient` (host allowlist, size cap, magic-byte type sniffing), never as URLs.
- M6 uses a Gemini-family image model via `generate_content(response_modalities=["IMAGE"])`, one call per variation, 3 attempts each.
- Callback signature: `X-Signature: sha256=<hex HMAC of "{timestamp}.{body}">` plus `X-Signature-Timestamp`; 5 attempts, 4xx not retried. Callback hosts default to the BACKEND_API_URL host.
- Idempotency: `InflightRegistry` keyed `module:request_id` coalesces concurrent duplicates.
- `config_version` = override `version` label if sent, else `<base>+ovr.<sha8>` of the overrides.
- Places results include `displayName`; only place_id may be stored indefinitely by the backend.
- `/docs` and `/openapi.json` are public only when ENVIRONMENT != production.
