---
title: Agent session changelog
purpose: Record agent changes and touched areas for future sessions.
when_to_read: At session start and at the end of every task.
last_updated: 2026-12-23
---
# Agent Changelog

## 2026-10-01 — Initial scaffold

Created API/service/core skeleton, RAG-agent-chatbot extension points, architecture checks, documentation, CI, and tool pointers.

## 2026-10-06 — VisionItForMe step 1: foundation

Settings for every spec env var; error model with code/retryable; usage collector and pricing; X-Internal-Secret middleware; LLMProvider/ImageProvider (Anthropic, Vertex), Geocoding/POI/Routing/Demographics (Google, Census) and EmbeddingProvider scaffold; BackendClient, presigned URL client, signed callback client; config registry with overrides; execution envelope with request_id dedupe; `/health`, `/v1/meta`; live smoke script; 85 tests. Removed template chat/rag/agent/ingestion stubs. Touched: api/, src/{core,llm,integrations,analysis,models,services,utils,prompts/analysis,rag/embeddings}, configs/visionitforme, tests/, scripts/, docs, .agent.

## 2026-10-08 — VisionItForMe Phase B: AI feature and readiness completion

Added market, fit, concept, cost, space-plan, report, visualization, pipeline, and in-memory async-job services with their Pydantic routes, schemas, deterministic configuration, prompts, and tests. Added production configuration aggregation, optional base64 Vertex credentials, provider readiness/deep health, 503 missing-provider behavior, live smoke PASS/FAIL hints, model-ID-free pricing defaults, and a final audit/report update. Touched: `api/`, `src/{analysis,core,integrations,llm,models,prompts,rag,services}`, `configs/visionitforme/`, `scripts/`, `tests/`, `.env.example`, `README.md`, `AI_AUDIT_REPORT.md`, `.agent/`. Verification: 104 tests, Ruff, architecture, and structure checks pass.

## 2026-10-09 — Single Google API key

Replaced `GOOGLE_MAPS_SERVER_KEY` and the Vertex service-account settings (`GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`, `GOOGLE_APPLICATION_CREDENTIALS[_JSON]`) with one `GOOGLE_API_KEY` used by Maps providers and the Vertex image/embedding clients. Touched: `src/core/config.py`, `src/llm/`, `src/rag/embeddings/`, `src/integrations/`, `src/services/`, `api/main.py`, `tests/unit/`, `scripts/live_smoke.py`, `Dockerfile`, `.env.example`, docs, `.agent/`. Verification: 104 tests, Ruff, architecture, and structure checks pass.

## 2026-10-27 — Property match

Set `BACKEND_API_URL` to the deployed backend. Added `POST /v1/property-match`: BackendClient list/get for property analyses, `PropertyAnalysis`/`TenantRequirements` models, deterministic `PropertyMatcher`, `property_match.yaml` (overridable via `config_overrides.property_match`), rationale prompt, schema/controller, and tests. Bumped config_version to 2026.10.2-placeholder and prompt_version to 2026.10.2. Touched: `api/`, `src/{analysis,core,integrations,models,prompts,services}`, `configs/visionitforme/`, `tests/`, `.env.example`, `README.md`, `docs/BACKEND_CONTRACT.md`, `.agent/`. Verification: 127 tests, Ruff, architecture and structure checks pass; a live run against the backend returned the expected match/similar tiers.

## 2026-11-12 — total_tokens for credit burn

Added `total_tokens` (computed field on `ModuleOutcome`: sum of input + output tokens over `usage[]`) to every sync response, async callback, job status and the 202 accept body (always 0). `AI_FETCH_ALLOWED_HOSTS` example now includes `res.cloudinary.com`, where the backend stores images. The NestJS backend (`robfarrel_backend`, `src/modules/ai`) consumes it to burn credits. Touched: `src/models/envelope_model.py`, `api/schemas/common_schema.py`, `api/controllers/async_controller.py`, `src/services/job_service.py`, tests, `.env.example`, `docs/BACKEND_CONTRACT.md`. Verification: 127 tests, Ruff, architecture and structure checks pass.

## 2026-11-12 — Docker image

Dockerfile is now multi-stage on python:3.13-slim (matches .python-version) and installs from uv.lock with `uv sync --frozen --no-dev` (uv 0.9.5); adds a /health HEALTHCHECK and proxy headers, runs as uid 10001. New .dockerignore keeps .env, .venv, tests and docs out of the image. docker-compose.yml builds/pushes `tauhidhasansaa/robfarrell246-ai:${IMAGE_TAG:-latest}` and maps host.docker.internal for a backend on the host. Verified: image builds, container /health 200 and Docker health status healthy.

## 2026-12-17 — Full pipeline without a concept

The async analysis never sends a `concept_id`, so the market module always failed. `PipelineService` now picks the best concept from the property facts first and uses it for the market search. When no concept fits the space the run fails with a plain reason instead of returning an empty partial result. Touched: `src/services/pipeline_service.py`, `src/analysis/concept_selector.py`, `tests/unit/test_pipeline_service.py`. The shortlist is scored with one Places search per concept, and the market search is repeated when the final concept differs, so `MarketSnapshot.competitor_concept_id` always names the concept shown. The narrative number guard compares amounts, so "$250,000" matches 250000.0. Concept rationales are a list, because structured output keeps a free-key dict empty (`PropertyMatchNarrativeOutput` in `property_model.py` still has that problem), and the lead concept carries the explained fit. Also touched: `src/services/concept_service.py`, `src/services/market_service.py`, `src/analysis/{fit_scorer,number_validator}.py`, `src/models/analysis_model.py`. Verification: 131 tests, Ruff, architecture, and structure checks pass.

## 2026-12-17 — Full analysis: market and narrative fixes

`analysis_run` now runs market for the top-ranked concept when neither the request nor the project names one (before, market always failed with `concept_id is required`). The narrative number guardrail compares values instead of spellings: `allowed_numbers()` canonicalizes (122500.0 == $122,500), allows 0–2 dp roundings and `N%` for supplied ratios; cost and report used to reject every Claude answer because floats dumped as `122500.0`. Their final error now carries the last rejection reason. Touched: `src/analysis/number_validator.py`, `src/services/{pipeline,cost,report}_service.py`, `tests/unit/test_number_validator.py`, `tests/unit/test_pipeline_service.py`. Verification: 137 tests, Ruff, architecture and structure checks pass; a live run on a project without a concept returned market and a real report narrative.

## 2026-12-17 — Census tract fallback

`CensusDemographicsProvider` asks the Census Geocoder once with an 8 s timeout; on a timeout, connection error or HTTP error it reads the 2020 block FIPS from the FCC Area API (`geo.fcc.gov/api/census/area`) and uses its first 11 digits as state/county/tract for ACS. "No tract" (non-US) still raises NotFound without the fallback. Touched: `src/integrations/providers/census_demographics_provider.py`, `tests/unit/test_geo_providers.py`. Verification: 138 tests, Ruff, architecture and structure checks pass; live run during a Census Geocoder outage returned tract and county ACS data and the full analysis completed.

## 2026-12-23 — Malware removed from `main` again

`origin/main` was force-pushed: the clean tip `391b382` was replaced by `b51714f`, a copy with the same message, author and timestamp that restored the dropper as `api/utils/session.py`, re-added `import utils.session` to `api/main.py`, and removed the `.env` rules from `.gitignore` (adding `config.bat`). Removed all four changes with a normal commit on top of `b51714f`; the tree is again identical to `391b382`. No application code changed. See `known-issues.md` for how to recognise the next re-injection.

## 2026-12-23 — Runnable API docs

`/docs` now has an **Authorize** button for `X-Internal-Secret` (`internal_secret_header` in `api/dependencies.py`, attached to every router except health in `api/main.py`), remembers the secret across reloads and opens each operation ready to execute (`SWAGGER_UI_PARAMETERS`). Every POST request schema carries one runnable example from the new `api/schemas/example_schema.py` (real test listing: 2 Elm St, Woburn MA). `callback_url` is now optional on `/v1/analysis/run` and `/v1/visualize`: without it the job sends no callback and is read from `GET /v1/jobs/{job_id}` (`pipeline_service.py`, `visualization_service.py`, `common_schema.py`). Docs: README, `docs/BACKEND_CONTRACT.md` (also corrected the backend host, the token requirement and the callback route). Tests: new `tests/unit/test_api_docs.py`, two poll-only tests in `test_pipeline_service.py`. Verification: every example run against live providers from the generated OpenAPI spec: market, fit-score, concepts, cost, space-plan, report, property-match and analysis/run completed; visualize failed with the Vertex 401 recorded in known issues. 155 tests pass, 1 fails on `main` already (number validator, see known issues); Ruff, architecture and structure checks pass.

## 2026-12-23 — Separate image keys (Vertex or Gemini API)

New optional `VERTEX_API_KEY` and `GEMINI_API_KEY`, read through `Settings.genai_auth`, which returns `(key, use_vertex)`: `GEMINI_API_KEY` selects the Gemini API (`genai.Client(vertexai=False)`), otherwise Vertex AI with `VERTEX_API_KEY`, falling back to `GOOGLE_API_KEY`. `build_genai_client` and both providers (`vertex_image_provider.py`, `vertex_embedding_provider.py`) take `use_vertex`; wiring is in `src/llm/factory.py` and `src/services/runtime_service.py`. Maps providers still use `GOOGLE_API_KEY`. Reason: Vertex AI answers `401 API keys are not supported by this API` to the standard Maps key, and the MVP needs images without a service account. Both values are added to log redaction in `api/main.py`. Touched also: `src/core/config.py`, `.env.example`, `tests/unit/test_config_readiness.py`. Not verified against a working key yet: none exists.

## 2026-12-23 — Property match: rationales and reference id

`rationale` was always `null`: `PropertyMatchNarrativeOutput.rationales` was a free-key dict, which structured output keeps empty. It is now a list of `PropertyRationale` (`analysis_id`, `rationale`), as concepts already do. A `reference_analysis_id` that is not a listing id (for example Swagger's `"string"`) made the backend answer 400 and the caller saw `backend returned HTTP 400.`; `BackendClient.get_property_analysis` now maps 400 and 404 to `not_found` with a message naming the id. Projects still treat 400 as a backend error. Touched: `src/models/property_model.py`, `src/services/property_match_service.py`, `src/integrations/clients/backend_client.py`, `api/schemas/property_match_schema.py`, `tests/unit/test_property_match.py`, `tests/unit/test_backend_clients.py`. Verification: 159 tests pass, 1 fails (`test_number_validator` `30%` case, failing since the 2026-12-17 merge); Ruff, architecture and structure checks pass; a local run against the real backend and Claude returned a rationale for every match.

## 2026-12-27 — QA fixes: renderings, preferences, competition, costs

Renderings: `/v1/visualize` renders every photo (up to 3 in parallel) and returns `image_sources`; a job that times out or crashes is delivered through its callback too (`JobService.start(deliver=...)`); a rejected image key shows as `vertex_image: error` in `/health`; startup warns when the fetch allowlist lacks `res.cloudinary.com` or no image key is set. Number guard: a ratio is rounded to two places only, so an invented 30% is rejected again.

Ranking: new project fields `priority_concept_ids`, `preferred_concept_ids` and `owner_notes`; `results.preferences` explains requested concepts that do not fit; grease trap, hood and heavy plumbing are no longer hard filters. Competition is distance-weighted (`fit-score.v2`, `src/utils/geo_math.py`). Every recommended concept has a cost range, a strength and a risk. New prompts `concept_rationale.v2`, `report_narrative.v2`; prompt_version 2026.12.0, config_version 2026.12.0-placeholder. Deploy before the backend: the project payload rejects unknown fields. Verification: 175 tests, Ruff, architecture and structure checks pass; not run against live providers.

## 2027-01-01 — Better concept renderings

`visualization_architecture.v2` makes Claude look at the photo and return `view`, `fixed_elements` and a placed `edit_prompt`; the new `visualization_edit.v1` wraps that plan with fixed rules (camera, structure, no text, no people) before it goes to the image model. Claude now gets zones and visible space facts only, no address or deal terms. New setting `VERTEX_IMAGE_SIZE` (empty = not sent, because `gemini-2.5-flash-image` rejects it); `.env.example` recommends `gemini-nano-banana-3` at 2K, as Google ends the old model on 2027-03-15. prompt_version 2027.01.0. Verification: 192 tests, Ruff, architecture and structure checks pass; 5 live renderings of a synthetic photo kept columns, doors, windows and camera.
