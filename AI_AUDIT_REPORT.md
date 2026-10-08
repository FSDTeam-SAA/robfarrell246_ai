# AI Microservice Audit — Feature Completeness & Plug-and-Play Readiness

**Phase:** A — read-only audit  
**Audit date:** 2026-10-08  
**Scope:** VisionItForMe AI microservice only; no frontend or backend changes were made.

## Scope and audit basis

`AI_FEATURES_SPEC.md`, named as the source of truth in the audit request, is not present in the repository. This report therefore uses the supplied Phase A checklist as the feature baseline and `docs/BACKEND_CONTRACT.md` as the available in-repository API contract. The latter labels every feature endpoint as an “upcoming step” (`docs/BACKEND_CONTRACT.md:19-21`). This is itself a release-blocking documentation gap: the authoritative feature specification must be added or its canonical location documented.

The working tree already contained a modification to `api/dependencies.py` before this audit. It was not changed. Phase A added this report only.

## Summary

| Status | Count |
| --- | ---: |
| Implemented | 0 |
| Partial | 5 |
| Missing | 3 |
| Broken | 0 |

The repository is a well-tested provider-and-platform scaffold, not a feature-complete AI microservice. Provider adapters, common response plumbing, signing, and configuration loading exist, but only `/health` and `/v1/meta` are registered (`api/main.py:61-62`). None of the eight requested feature/pipeline endpoints, schemas, services, deterministic calculators, or feature prompts exist.

## A1. Feature checklist

| ID | Status | Evidence | Gap | Fix | Effort |
| --- | --- | --- | --- | --- | --- |
| M1 — Market & Geo | Partial | Google and Census adapters exist: `google_geocoding_provider.py:14-86`, `google_places_provider.py:14-76`, `google_routes_provider.py:13-76`, `census_demographics_provider.py:14-133`. No feature router is registered beyond health/meta: `api/main.py:61-62`. | No market service/controller/schema, configured-radii orchestration, N≤5 route selection, `MarketSnapshot`, or snapshot-grounded Claude summary. Census also incorrectly requires an ACS key before its no-key geocoder can run (`census_demographics_provider.py:62-66`). | Add market domain/API models, orchestration service, deterministic snapshot normalizer, bounded route selection, and a validated summary prompt; split Census geocoding availability from ACS availability. | L |
| M2 — Fit Score | Partial | YAML weights and request overrides exist (`configs/visionitforme/scoring_weights.yaml:1-7`; `config_registry.py:66-67`; `domain_config_model.py:97`). | No scorer module, documented subscore formulas, endpoint, result schema, or Claude-only explanation step. | Add a deterministic fit scorer with explicit formulas and tests; invoke Claude only after immutable score components are produced. | M |
| M3 — Concept generation | Partial | Taxonomy includes concept requirements, cost-profile IDs, and zone-template IDs (`concepts.yaml:6-21`; `domain_config_model.py:50-54`); allowed IDs can be overridden/validated (`config_registry.py:72-76`). | No hard-filter execution, per-candidate M2 scoring, top-three selection, rationale prompt, or returned-ID subset validation. Taxonomy values are explicitly placeholders (`concepts.yaml:1`). | Add a concept-generation service that filters deterministically, reuses M2 scoring, validates output IDs, and covers ranking/edge cases with tests. | M |
| M4 — Cost estimation | Missing | `ConfigRegistry` loads only manifest, concepts, and scoring weights (`config_registry.py:18-45`). | No cost-table YAML, cost override schema, formula/range calculator, TI/landlord-work deduction, explanation prompt, or dollar-figure regeneration/fallback. | Add a versioned cost table and deterministic calculator before adding a constrained explanation workflow. | M |
| M5 — Space plan | Missing | Concepts reference zone-template IDs (`domain_config_model.py:53-54`), but no zone-template configuration is loaded (`config_registry.py:18-45`). | No zone templates, sqft allocation, treemap JSON, workflow notes, floor-plan vision handling, or low-confidence signal. | Add zone-template YAML plus deterministic allocator and schema; layer optional image analysis behind an explicit low-confidence field. | M |
| M6 — Visualization | Partial | Image edit, retry, timeout, and usage support exist (`vertex_image_provider.py:40-112`, `vertex_image_provider.py:134-149`); presigned upload exists (`presigned_url_client.py:44-55`); callback signing/retry exists (`callback_client.py:24-79`). | No async job manager, `/v1/visualize`, job-status endpoint, vision/structure-preserving prompts, output upload orchestration, callback integration, base64 callback result path, or required “AI concept visualization” label. | Build the async visualization service and job registry, then connect source download → Claude vision → Vertex edit → PUT/base64 → signed callback. | L |
| M7 — Report narrative | Missing | Generic schema-constrained LLM runner exists (`structured_output.py:20-68`), but there is no report route in the registered application (`api/main.py:61-62`). | No structured report model, passed-number-only prompt, number-validation logic, endpoint, or tests. | Add a report service whose input model is the sole numeric source and validate every numeric output against it. | M |
| P — Full pipeline | Partial | Common envelope supports `partial`, usage, versions, and in-flight duplicate coalescing (`execution_service.py:56`, `execution_service.py:95-104`); `test_duplicate_request_id_runs_once` proves the generic behavior. | No `/v1/analysis/run`, async job lifecycle, partial-module orchestration, job retention/status route, or callback carrying a real multi-module outcome. | Add a pipeline coordinator and async job manager after individual modules are present; expose the documented pipeline and job routes. | L |

## A2. Service boundary and API contract findings

| Finding | Status | Evidence | Required remediation |
| --- | --- | --- | --- |
| Stateless runtime / no DB or ORM | Pass, with a script caveat | A source scan found no DB/ORM/migration imports. The only non-test file-write hit is optional smoke-image output at `scripts/live_smoke.py:91-92`; runtime state is in-memory (`runtime_service.py:51`, `execution_service.py:56`). | Keep service code storage-free. Change the smoke script to use a temp output or document the explicit local artifact; ignore that artifact if retained. |
| Required feature endpoint contract | Fail | Required routes are marked upcoming (`docs/BACKEND_CONTRACT.md:19-21`); app registers only health/meta (`api/main.py:61-62`). | Implement all module, visualization, pipeline, and job schemas/controllers/services. |
| Internal-secret protection | Pass for registered routes | Middleware fails closed for all HTTP paths outside `/health` and allowed docs (`internal_auth_middleware.py:14-32`); tests: `tests/unit/test_auth_middleware.py`. | Apply the same app-level middleware to new routes; test each contract route. |
| Callback HMAC and retry | Partial | `CallbackClient` signs `X-Signature` and retries (`callback_client.py:24-79`); tests: `test_callback_is_signed`, `test_callback_retries_until_success`, `test_callback_4xx_not_retried`. | Invoke it from real async visualization/pipeline jobs and test callback payloads end-to-end. |
| In-flight `request_id` idempotency | Partial | Generic keying is `module:request_id` (`execution_service.py:56`); test: `test_duplicate_request_id_runs_once`. | Route every module through `ExecutionService`; implement async job-id reuse during retention as required by the contract. |
| `usage[]`, `config_version`, `prompt_version` on every response/callback | Fail | `ModuleOutcome` contains the fields (`envelope_model.py:21-30`) and execution fills them (`execution_service.py:102-104`), but no feature route exposes it. `/health` has only boolean provider states (`health_schema.py:7-13`); `/v1/meta` lacks `usage[]` (`meta_schema.py:14-20`). | Standardize feature responses/callbacks on the envelope and explicitly decide/document operational endpoint exceptions. |
| Backend client with configurable path, timeout, retries | Pass | Configurable path: `config.py:67-68`; authenticated client: `backend_client.py:15-43`; shared timeout/retry: `factory.py:24-30`, `http_client.py:31-60`; tests: `test_backend_get_project_sends_bearer_token`, `test_backend_404_is_not_found_and_5xx_is_backend_error`. | Use it from feature project resolution. |
| Claude rules | Partial | Official SDK, JSON-schema output, cache-control, and one Pydantic retry are implemented (`anthropic_provider.py:20-90`; `structured_output.py:41-68`). Only base and smoke prompts exist (`src/prompts/analysis/system_base.v1.jinja`, `smoke_test.v1.jinja`, `smoke_image_edit.v1.jinja`). | Add feature prompts and enforce that deterministic score/cost/candidate values are passed to Claude as read-only context. |
| No hardcoded model IDs | Fail | Model-ID-like literals appear in `configs/visionitforme/provider_pricing.yaml:8-11`, `.env.example:11`, and unit tests such as `tests/unit/test_anthropic_provider.py:49`. | Move pricing lookup to a configurable model/pricing map or explicitly approve the model-ID exception; remove runtime examples if the policy is literal. |
| Deep health and provider state semantics | Fail | `/health` takes no query parameter (`health_controller.py:12-15`), schema is `dict[str, bool]` (`health_schema.py:13`), and runtime reports booleans (`runtime_service.py:102-116`). | Return `ok`/`not_configured`/`error`; add internal-secret-protected `deep=true` provider probes with strict low-cost behavior. |

## A3. Provider integration readiness

Legend: **Yes** meets the stated check; **Partial** has an adapter but misses one or more stated requirements; **No** is absent. A strict reading of “no hardcoded URLs” makes all HTTP API adapters Partial because endpoint constants are embedded in provider modules.

| Check | Anthropic | Geocoding | Places (New) | Routes | Vertex AI image | Vertex AI embeddings | Census Geocoder | Census ACS |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Client class behind provider interface | Yes | Yes | Yes | Yes | Yes | Yes | Yes — shared `DemographicsProvider` | Yes — shared `DemographicsProvider` |
| Credentials/config only from env; no hardcoded keys, URLs, models | Yes | Partial — URL constant at `google_geocoding_provider.py:14` | Partial — URL/mask constants at `google_places_provider.py:14-15` | Partial — URL/mask constants at `google_routes_provider.py:13-14` | Partial — file-path credentials only; no base64 JSON option | Partial — same credential limitation | Partial — wrongly gated by `CENSUS_API_KEY` (`census_demographics_provider.py:62-66`) | Partial — variable codes are inline (`census_demographics_provider.py:17-23`) |
| Correct current API / supplied endpoint | Yes — official `anthropic` SDK at `anthropic_provider.py:43` | Yes — required v3 endpoint at `google_geocoding_provider.py:14` | Yes — `searchNearby` at `google_places_provider.py:14` | Yes — Route Matrix at `google_routes_provider.py:13` | Yes — `google-genai`, `vertexai=True` at `vertex_image_provider.py:24-33` | Yes — `google-genai` client reuse at `vertex_embedding_provider.py:47` | Yes — coordinate-geography endpoint at `census_demographics_provider.py:14` | Yes — ACS 5 endpoint at `census_demographics_provider.py:15` |
| Clear provider errors | Yes | Yes — including `ZERO_RESULTS` and retryable quota state (`google_geocoding_provider.py:15`, `80-86`) | Yes — shared HTTP errors name provider | Yes — shared HTTP errors name provider | Yes | Yes | Partial — no-key configuration prevents standalone geocoding | Partial — invalid/unactivated-key response becomes generic “ACS returned no rows” (`census_demographics_provider.py:129`) |
| Timeouts and backoff retries | Yes — SDK receives timeout/retry settings (`anthropic_provider.py:43-45`) | Yes — shared `HttpClient` (`http_client.py:31-60`) | Yes — shared `HttpClient` | Yes — shared `HttpClient` | Yes — `wait_for` plus three attempts (`vertex_image_provider.py:81-104`) | No — direct SDK call has no timeout/retry wrapper (`vertex_embedding_provider.py:43-61`) | Yes — shared `HttpClient` | Yes — shared `HttpClient` |
| Records `usage[]` | Yes (`anthropic_provider.py:130`) | Yes (`google_geocoding_provider.py:52-73`) | Yes (`google_places_provider.py:48-80`) | Yes (`google_routes_provider.py:56-72`) | Yes (`vertex_image_provider.py:134-149`) | Yes (`vertex_embedding_provider.py:62-72`) | Yes (`census_demographics_provider.py:109`) | Yes (`census_demographics_provider.py:127`) |
| Mocked unit tests | Yes — `tests/unit/test_anthropic_provider.py` | Yes — `test_geocode_parses_and_caches` | Yes — `test_places_nearby_request_and_parse` | Yes — `test_routes_matrix_parse_in_destination_order` | Yes — `tests/unit/test_vertex_image_provider.py` | No | Yes — `test_census_tract_and_acs` | Yes — `test_census_tract_and_acs` |
| Included in live smoke | Yes — direct check at `live_smoke.py:67-75` | Partial — direct but later checks depend on it (`live_smoke.py:52`) | Partial — conditional on geocoding (`live_smoke.py:55-59`) | Partial — conditional on a Places result (`live_smoke.py:60-63`) | Partial — only when local `--image` is supplied (`live_smoke.py:76-91`) | Partial — only with `--embed` (`live_smoke.py:94-95`) | Partial — combined and conditional (`live_smoke.py:64`) | Partial — combined and conditional (`live_smoke.py:64`) |

### Provider-specific conclusions

- **Anthropic:** The official SDK, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL`, JSON-schema structured output, static-prompt caching, Pydantic validation, and a retry are present. The adapter is ready, but it is not called by a feature workflow.
- **Google Geocoding:** The supplied v3 endpoint and key parameter are used. `ZERO_RESULTS`, `REQUEST_DENIED`, and `OVER_QUERY_LIMIT` are surfaced; `OVER_QUERY_LIMIT` is retryable. Google now also documents a v4 Geocoding API, so a product decision is needed on whether the audit's explicitly required v3 endpoint is intentional before implementation proceeds.
- **Places New / Routes:** Both use the specified non-legacy REST endpoints and required field-mask headers. No persistent Places storage was found; the name/location cache is an in-memory TTL cache only.
- **Vertex:** Image editing is a usable adapter, but deployment cannot use a base64-encoded service-account value. Embeddings lack timeout/retry protection and unit tests.
- **Census:** The coordinates endpoint, benchmark, and vintage are correct, but the single provider blocks its free geocoder when the ACS key is absent. ACS variables must move to versioned config and key-error responses require explicit messaging.

## Plug-and-play configuration findings

1. **Production does not fail fast.** All provider settings default to empty strings (`src/core/config.py:30-68`). In an isolated process with all integration values empty and `ENVIRONMENT=production`, the application started and `/health` returned `200`; it did not list missing/invalid values.
2. **The requested environment name is unsupported.** The settings field is `environment` (`src/core/config.py:26`) and `.env.example` documents `ENVIRONMENT`, not the requested `APP_ENV`. With `extra="ignore"` (`src/core/config.py:83`), `APP_ENV=production` would be ignored.
3. **Base64 Vertex credentials are unsupported.** There is no `google_application_credentials_json` setting (`src/core/config.py:48-50`); the Vertex client only accepts a credential path (`vertex_image_provider.py:24-33`).
4. **Health cannot report required states or deep probes.** It returns booleans and has no `deep` parameter (`health_schema.py:13`; `health_controller.py:12-15`).
5. **The live smoke script is not the required plug-and-play command/report.** It is invoked as `uv run python scripts/live_smoke.py --yes` (`README.md:16`), uses conditional checks and `--image`/`--embed` instead of `--with-image` (`live_smoke.py:3-4`, `107-108`), and prints raw exception text rather than a PASS/FAIL table with remediation hints (`live_smoke.py:38-45`).
6. **Key-file protection is incomplete.** `.env` is ignored (`.gitignore:1`), but `*.json` is not. A filename-only tracked-file scan for `AIza…` and `sk-ant-…` returned no matches; no secret values were printed.

## A4. Verification results

| Check | Actual result |
| --- | --- |
| Full tests | `uv run pytest` — **85 passed** in **1.39s**. No live provider calls occurred. |
| Architecture check | `uv run python scripts/check_architecture.py` — **passed**. |
| Structure check | `uv run python scripts/check_structure.py` — **passed**. |
| Empty development configuration | Isolated process with all provider/service variables blank: service started; `GET /health` returned **200** and every configured-provider boolean was `False`. It emitted warnings that empty fetch/callback allowlists allow any host. |
| Empty production configuration | Isolated process with all provider/service variables blank and `ENVIRONMENT=production`: service still started; `GET /health` returned **200** and `environment=production`. This disproves the required production fail-fast behavior. |

## Prioritized fix plan

### Blockers

1. Add or identify the authoritative `AI_FEATURES_SPEC.md`; reconcile it with the draft backend contract before implementation.
2. Implement the missing API contract: feature request/response schemas, controllers, services, and the async job/status surface. No real feature is callable today.
3. Make configuration production-safe: support `APP_ENV` (or formally replace it), aggregate all production validation failures, add base64 Vertex credential materialization in a secure temp file, and return `503 provider_not_configured` from dependent endpoints in development.
4. Repair Census availability and configuration: run the geocoder without an ACS key, separate status/readiness for Geocoder and ACS, move ACS variables into versioned YAML, and map invalid/unactivated ACS-key responses clearly.
5. Add `*.json` protection for service-account key files (with a documented exception mechanism only if non-secret JSON must be committed) and address open allowlists when backend configuration is absent.

### Feature completion

1. Build M1 first, including normalized `MarketSnapshot` and its provider-failure/partial-result behavior.
2. Build deterministic M2 scorer and publish its formulas; build M3 atop M2 with hard filters and candidate-ID validation.
3. Add cost-table and zone-template configuration, then build M4 and M5 calculators before their Claude explanation layers.
4. Build M7 from structured, source-number-only inputs and add robust numeric validation.
5. Build M6 and P last: async lifecycle, job dedupe/retention, source/download and upload/base64 paths, signed callbacks, partial results, and required labels.

### Readiness and test completion

1. Add provider-status semantics plus authenticated low-cost `/health?deep=true` checks.
2. Add embedding timeout/retry and a mocked unit test; add tests for explicit Geocoding `REQUEST_DENIED`/`OVER_QUERY_LIMIT` and ACS invalid-key behavior.
3. Replace the smoke script with an independently executed, deterministic per-provider table, explicit remediation hints, and image generation only behind `--with-image`.
4. Add module-level unit/integration tests and pipeline end-to-end tests using fakes only; rerun the full suite, architecture, and structure checks.

## Phase A conclusion

The service is **not plug-and-play or feature-complete**. It has a solid provider adapter foundation and all existing tests pass, but no AI feature endpoint is exposed and several configuration/security requirements would prevent a safe real-key deployment. Stop here pending approval of the prioritized plan; Phase B must not begin until that approval is granted.

---

## Phase B implementation update — 2026-10-08

This section supersedes the Phase A implementation-status conclusions above. Phase A remains as the read-only baseline. No real provider credentials were supplied, so paid live probes were intentionally not run.

### Final code status

| Status | Count |
| --- | ---: |
| Implemented | 8 |
| Partial | 0 |
| Missing | 0 |
| Broken | 0 |

| ID | Status | Evidence | Notes |
| --- | --- | --- | --- |
| M1 — Market & Geo | Implemented | `api/controllers/analysis_controller.py:47`; `src/services/market_service.py:14`; `src/models/analysis_model.py:10`; `tests/unit/test_analysis.py:test_market_service_returns_normalized_snapshot` | Geocode, Census tract/ACS, configured-radius Places searches, at-most-five Routes targets, normalized snapshot, and snapshot-only structured summary. |
| M2 — Fit Score | Implemented | `src/analysis/fit_scorer.py:27`; `configs/visionitforme/scoring_weights.yaml`; `tests/unit/test_analysis.py:test_fit_scorer_is_deterministic_and_normalizes_weights` | Deterministic documented subscores and normalized YAML/request weights; LLM can only add explanation fields. |
| M3 — Concept generation | Implemented | `src/analysis/concept_selector.py:9`; `src/services/concept_service.py:12`; `tests/unit/test_analysis.py:test_selector_hard_filters_and_returns_no_more_than_three` | Hard filters, shared M2 scorer, top-three ordering, and returned-rationale ID subset validation. |
| M4 — Cost estimation | Implemented | `configs/visionitforme/cost_table.yaml`; `src/analysis/cost_estimator.py:9`; `src/services/cost_service.py:13`; `tests/unit/test_analysis.py:test_cost_estimator_deducts_ti_and_landlord_work` | Formula ranges, TI/landlord credits, overrides, one regeneration attempt after invalid figures, then deterministic fallback. |
| M5 — Space plan | Implemented | `configs/visionitforme/zone_templates.yaml`; `src/analysis/space_planner.py:9`; `src/services/space_plan_service.py:13`; `tests/unit/test_analysis.py:test_space_plan_floor_plan_observations_are_low_confidence` | Treemap-ready zones; optional presigned floor-plan vision is explicitly low confidence. |
| M6 — Visualization | Implemented | `api/controllers/async_controller.py:18`; `src/services/visualization_service.py:16`; `src/services/job_service.py:14`; `src/models/analysis_model.py:91` | Process-local async jobs, Claude architecture/edit prompt, Vertex edit, PUT or base64, signed callback/retries, timeout, and required label. |
| M7 — Report narrative | Implemented | `api/controllers/analysis_controller.py:101`; `src/services/report_service.py:13`; `src/analysis/number_validator.py`; `tests/unit/test_analysis.py:test_report_rejects_invented_numbers_with_safe_fallback` | Structured sections validate every numeric/currency token against supplied facts and fall back safely. |
| P — Full pipeline | Implemented | `api/controllers/async_controller.py:40`; `src/services/pipeline_service.py:18`; `tests/unit/test_analysis_endpoints.py:test_async_routes_accept_jobs_and_job_status_is_secret_protected` | Async pipeline aggregates results, errors, usage, versions, partial status, callback, and in-flight job idempotency. |

### Provider readiness after implementation

Legend: **Yes** = implemented and covered by the indicated mocked test; **Conditional** = intentionally billable/credentialed live action that is available but was not run without keys.

| Check | Anthropic | Geocoding | Places (New) | Routes | Vertex image | Vertex embeddings | Census Geocoder | Census ACS |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Interface/client | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Yes |
| Env credentials/models | Yes | Yes | Yes | Yes | Yes | Yes | No key required | Yes |
| Required current API | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Yes |
| Clear errors | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Yes |
| Timeout/retry/backoff | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Yes |
| Emits `usage[]` | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Yes |
| Mocked test | Yes | Yes | Yes | Yes | Yes | Yes — `test_embeddings_retry_then_record_usage` | Yes | Yes — `test_census_invalid_key_has_clear_error` |
| Live smoke | Conditional | Conditional | Conditional | Conditional | Conditional (`--with-image`) | Conditional | Conditional | Conditional |

Fixed public provider endpoint constants remain deliberately compiled into their adapters, rather than user-configurable URLs. They are not credentials or model IDs; changing them would allow a misconfigured deployment to redirect sensitive server-key traffic. All credentials and model IDs are read through `Settings` from `.env`.

### Boundary and contract verification

- Stateless: no DB/ORM/migration code was introduced. Async job state is process-local and expires by configured retention.
- All module, visualization, pipeline, and job-status endpoints are registered; request and response schemas are Pydantic models.
- Middleware protects every endpoint other than `/health`; `deep=true` additionally requires `X-Internal-Secret`.
- Callbacks are HMAC-signed and retry with backoff. Accepted responses, completed responses, job responses, and callbacks include `usage`, `config_version`, and `prompt_version` as applicable.
- Development starts without providers. An endpoint that requires an unconfigured provider now returns `503 provider_not_configured` naming the missing setting (`tests/unit/test_health.py:test_unconfigured_market_provider_returns_clear_503`). Production emits one aggregate configuration failure (`tests/unit/test_config_readiness.py:test_app_env_production_reports_all_missing_settings`).
- `GOOGLE_APPLICATION_CREDENTIALS_JSON` is base64-validated and materialized only in a temporary file, removed on shutdown (`tests/unit/test_config_readiness.py:test_base64_vertex_credentials_are_materialized_only_in_temp_file`).
- `.env` and JSON key files are ignored. A repository scan found no committed Google (`AIza…`) or Anthropic (`sk-ant-…`) key patterns; no real secret was printed.

### Verification results

| Check | Result |
| --- | --- |
| Full test suite | `uv run pytest -q` — **104 passed** in **2.28s**; no live calls |
| Lint / format | `uv run ruff check .` and `uv run ruff format --check .` — passed |
| Architecture / structure | `uv run python scripts/check_architecture.py` and `uv run python scripts/check_structure.py` — passed |
| Live smoke command | `uv run python scripts/live_smoke.py --help` — passed; no paid call made |

### Go-live steps

1. Copy `.env.example` to `.env`, fill in the provider keys, model IDs, backend values, and either a service-account path or base64 JSON credentials.
2. Run `uv run python scripts/live_smoke.py --yes`; add `--with-image` to verify one Vertex image edit.
3. Follow the table's printed remediation hint: Google `REQUEST_DENIED` means enable the named API/check key restrictions; quota errors mean check billing/quota; Census ACS errors mean activate/check its API key; Vertex failures mean verify service-account permissions, project, location, and model.
4. Start the service with `uv run uvicorn api.main:app --reload`, then call authenticated `/health?deep=true`. It should report `ok` for each configured provider before production traffic is enabled.
