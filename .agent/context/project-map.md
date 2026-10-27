---
title: Project map
purpose: Describe every scaffold folder and a representative file.
when_to_read: At session start and after structure changes.
last_updated: 2026-10-06
---
# Annotated Tree

`api/` HTTP only: `controllers/` (`health_controller.py`, `meta_controller.py`), `schemas/` (`common_schema.py` envelope, `project_schema.py`), `middleware/internal_auth_middleware.py` (X-Internal-Secret), `exception_handlers.py` (AppError → HTTP), `dependencies.py` (services from `app.state.runtime`).

`src/core/` settings (`config.py`, the only env reader), errors (`exceptions.py`, each with `code`/`retryable`), logging with request_id and secret redaction (`logger.py`), per-request usage records (`usage_collector.py`), cost estimates from `configs/visionitforme/provider_pricing.yaml` (`pricing.py`).

`src/services/` use cases: `runtime_service.py` (process-wide providers/clients/config), `execution_service.py` (common envelope, in-flight dedupe by request_id), `project_service.py` (inline project or backend fetch), `health_service.py`, `meta_service.py`.

`src/llm/` `base.py` (LLMProvider, ImageProvider), `providers/anthropic_provider.py` (Claude, `output_config.format` JSON schema, prompt caching), `providers/vertex_image_provider.py` (google-genai, vertexai=True, API key), `prompt_loader.py`, `structured_output.py` (Pydantic validation + one retry), `factory.py`.

`src/integrations/` `base.py` (Geocoding/POI/Routing/Demographics providers), `providers/` (Google Geocoding, Places New, Routes, Census), `clients/` (`http_client.py`, `backend_client.py`, `presigned_url_client.py`, `callback_client.py`), `factory.py`.

`src/analysis/` deterministic domain logic; `config_registry.py` loads YAML defaults and applies `config_overrides`. `src/models/` domain models (`project_model.py`, `geo_model.py`, `domain_config_model.py`, `envelope_model.py`). `src/utils/` TTL cache, in-flight registry, retry, HMAC signing, URL guard, dict merge. `src/rag/embeddings/` EmbeddingProvider scaffold (Vertex). `src/prompts/analysis/` versioned templates + `manifest.yaml` (prompt_version).

`configs/visionitforme/` PLACEHOLDER YAML: `manifest.yaml` (config_version), `concepts.yaml`, `scoring_weights.yaml`, `provider_pricing.yaml`. `tests/` uses `tests/fakes.py` and `respx`; no live calls. `scripts/live_smoke.py` is manual only. `src/{agents,chatbot,repositories,evaluation}` are unused template folders kept for the structure check.

## Property match (2026-10-27)

`api/controllers/property_match_controller.py` → `src/services/property_match_service.py` (pages the backend property list, optional reference listing, Claude rationale) → `src/analysis/property_matcher.py` (deterministic weighted score, tiers, reference-derived requirements). Models in `src/models/property_model.py`; weights in `configs/visionitforme/property_match.yaml`; prompt `src/prompts/analysis/property_match_rationale.v1.jinja`.

## Phase B additions (2026-10-08)

`api/controllers/analysis_controller.py` exposes market, fit, concepts, cost, space, and report modules. `api/controllers/async_controller.py` exposes visualization, pipeline, and job-status endpoints. `src/services/` now includes each analysis use case, `pipeline_service.py`, `visualization_service.py`, and process-local `job_service.py`. `src/analysis/` includes deterministic scoring, selection, costing, space allocation, and narrative-number validation. `src/models/analysis_model.py` and `job_model.py` carry typed feature outputs. The versioned config directory now includes cost, zone, and Census variable YAML; `src/prompts/analysis/` has one versioned prompt per feature.
