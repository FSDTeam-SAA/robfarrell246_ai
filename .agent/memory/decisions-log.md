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

## 2026-10-08 — AI feature completion and deployment readiness

- Domain math is always deterministic in `src/analysis/`; Claude receives only immutable result context for explanation, rationales, narratives, and visualization architecture.
- Async visualization and full-analysis jobs are retained in process memory only. `JobService` deduplicates `module:request_id`; the backend callback remains the durable result record.
- Development is deliberately startable without provider credentials. Endpoint-required missing providers raise `provider_not_configured` with the setting name and map to HTTP 503; production aggregates all invalid/missing settings at startup.
- 2026-10-09: One `GOOGLE_API_KEY` authenticates Maps (Geocoding, Places New, Routes) and Vertex AI (`genai.Client(vertexai=True, api_key=...)`, global endpoint). Service-account files, `GOOGLE_CLOUD_PROJECT/LOCATION` and base64 credential materialization were removed at the user's request; `GOOGLE_MAPS_SERVER_KEY` is still accepted as an alias. Trade-off: a leaked key exposes both Maps and Vertex spend, so restrict it by API and server IP.
- Provider endpoint URLs remain fixed public adapter constants to avoid redirecting server-key traffic through arbitrary configuration. Credentials and models remain environment-only.

## 2026-10-27 — Tenant-to-property matching

- `POST /v1/property-match` reads listings from the backend (`/property-analyses`, paged up to `BACKEND_MAX_PAGES`) on every call; no caching, so results always reflect the backend.
- Scoring is deterministic in `src/analysis/property_matcher.py`; Claude only writes rationales for returned ids (failure → `partial`). Component weights are renormalized over the components a request specifies, so unset requirements never lower a score.
- Two tiers: `match` (>= `match_min_score`, no gap in category/size/budget/location) and `similar` (>= `similar_min_score`). An excluded category drops the listing. Unreported facts earn `unknown_credit`.
- A null `rent_calculation_unit` is assumed to be $/SF/year and reported in `unknowns`.
- `PropertyAnalysis` keeps only the owner's id; the backend's populated name and email are dropped at parse time.
- The property routes are public on the backend, so they need only `BACKEND_API_URL`; the bearer token is sent when set.

## 2026-11-12 — Token-based credits

- The AI service reports `total_tokens` but never computes credits; the backend owns the credit formula (`AI_TOKENS_PER_CREDIT`) so pricing changes need no AI deploy.
- `total_tokens` counts every usage record including `error` ones, because the provider billed those tokens; the backend decides not to charge failed runs.

## 2026-12-17 — Pipeline order and number guardrail

- Without a caller or project concept, the pipeline ranks concepts without market data, then runs market for the top concept and scores fit with it. Ranking therefore ignores demographics and competition in that case (as it effectively did before, when market failed).
- The number guardrail allows a supplied value in any spelling, rounded to 0–2 decimals, or a supplied ratio as a percentage. Rounding the input is not a new fact; anything else is still rejected.

## 2026-12-23 — Runnable docs and poll-only jobs

- The `X-Internal-Secret` OpenAPI security scheme is documentation only (`auto_error=False`); `InternalAuthMiddleware` stays the single enforcement point. The secret is never embedded in the docs page: `/docs` is public outside production, so the user pastes it once and Swagger keeps it in the browser (`persistAuthorization`).
- `callback_url` is optional on async routes so a job can be run and read back by hand. The backend rejects a signed callback for a `request_id` it did not create (`404 Unknown request_id`), which turned every hand-run job into `partial`. Trade-off: a backend request that forgets `callback_url` is now accepted instead of failing with 422, and its result is lost on restart; the backend must keep sending it.
- Example bodies live in one module (`api/schemas/example_schema.py`) and a test validates each against its request model, so an example cannot drift from the contract.
