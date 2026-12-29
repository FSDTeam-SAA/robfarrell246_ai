# Backend ↔ AI Service Contract (draft)

Status: draft, built in AI-service step 1. Items marked **ASSUMPTION** need confirmation from the backend team. The live schema is the OpenAPI document at `/openapi.json`; it requires the secret in production.

## Authentication

| Direction | Mechanism |
|---|---|
| Backend → AI | Header `X-Internal-Secret: $AI_SERVICE_INTERNAL_SECRET` on every route except `GET /health`. If it is missing or wrong, the service returns `401` with the error body below. |
| AI → Backend API | `Authorization: Bearer $BACKEND_API_TOKEN` |
| AI → Backend callbacks | HMAC-SHA256 signature (see "Callbacks") |

## Endpoints

| Method | Path | Mode | Status |
|---|---|---|---|
| GET | `/health` | sync | available |
| GET | `/v1/meta` | sync | available |
| POST | `/v1/market/analyze`, `/v1/fit-score`, `/v1/concepts/generate`, `/v1/cost/estimate`, `/v1/space-plan`, `/v1/report/narrative` | sync | upcoming steps |
| POST | `/v1/visualize`, `/v1/analysis/run` | async (`202 {request_id, job_id}`) | upcoming steps |
| GET | `/v1/jobs/{job_id}` | sync | upcoming step |
| POST | `/v1/property-match` | sync | available |

### `POST /v1/property-match`

Selects landlord property analyses from the backend that fit a tenant's requirements (`matches`) and near-misses (`similar`). Send `requirements`, `reference_analysis_id` ("listings similar to this one"), or both; explicit requirements override the values derived from the reference.

```json
{
  "request_id": "pm-123",
  "requirements": {
    "business_category": "fitness", "locations": ["Travis County"],
    "min_sqft": 2500, "max_sqft": 4000, "max_rent_psf_year": 32,
    "property_types": ["vacant_space"], "conditions": ["warm_shell"], "min_ceiling_ft": 12,
    "needs_parking": true, "needs_signage": true, "zoning_uses": ["commercial"],
    "needs_natural_gas": false, "min_electrical_amps": 200, "needs_sprinklers": true,
    "prefer_move_in_ready": true, "lease_types": ["nnn"], "lease_terms": ["5-10_years"],
    "opening_timelines": ["3-6_months"], "min_landlord_contribution_usd": 20000,
    "notes": "free text, used only by the rationale"
  },
  "reference_analysis_id": null,
  "statuses": ["completed"],
  "limit": 10,
  "explain": true,
  "config_overrides": { "property_match": { "match_min_score": 75 } }
}
```

`results` holds `matches[]` and `similar[]` (each: `analysis_id`, `status`, `tier`, `score` 0-100, `subscores`, `strengths`, `gaps`, `unknowns`, `summary`, `rationale`), the effective `requirements`, `evaluated_count`, `excluded_count`, `skipped_invalid_count` and `truncated`. Scoring is deterministic (`property-match.v1`, weights in `configs/visionitforme/property_match.yaml`). A listing whose `excluded_categories` contains the tenant's category is never returned. A `match` scores at least `match_min_score` and has no gap in category, size, budget or location; anything else at or above `similar_min_score` is `similar`. The owner's name and email are never returned. With `explain: true` every returned item carries a `rationale` (if Claude fails the run is `partial` and `rationale` is `null`). An unknown or malformed `reference_analysis_id` gives `status: failed` with error code `not_found`.

## Request fields (every module request)

```json
{
  "request_id": "backend-generated id, [A-Za-z0-9._:-], max 128",
  "run_type": "landlord | tenant",
  "project": { "...inline project, see below" },
  "project_ref": { "project_id": "p_123", "version": "optional" },
  "images": [{ "url": "<presigned GET>", "kind": "space_photo | floor_plan | other", "image_id": "optional" }],
  "config_overrides": {
    "version": "admin-v7",
    "scoring_weights": { "competition": 30 },
    "concept_ids": ["coffee_shop", "nail_salon"],
    "concepts": [{ "id": "coffee_shop", "max_sqft": 3000 }]
  }
}
```

- Send `project` or `project_ref`, never both.
- Async endpoints also take `callback_url` and `output_upload_urls[]`. `callback_url` is optional: without it no callback is sent and the result is read from `GET /v1/jobs/{job_id}` while the job is retained (`AI_JOB_RETENTION_SECONDS`). The backend should always send it, because job state is lost when the service restarts.
- `config_overrides.version` is echoed as `config_version`. If it is omitted, the service echoes `<base>+ovr.<hash>`.

### Project payload (ASSUMPTION)

The same shape applies whether the project is sent inline or returned by the project fetch. All fields are optional unless a module needs them.

`project_id, address, lat, lng, state_code, sqft, ceiling_ft, condition (shell|vanilla_box|second_gen), infrastructure {has_grease_trap, has_hood, has_heavy_plumbing, electrical_amps, restroom_count, has_sprinkler}, parking_spaces, frontage_ft, corner_lot, signage, drive_thru, asking_rent_psf (annual), nnn_psf (annual), ti_allowance_psf, landlord_work [{description, amount_usd}], tenant_budget_usd, concept_id, excluded_concept_ids[], priority_concept_ids[], preferred_concept_ids[], owner_notes`

The payload rejects unknown fields, so deploy the AI service before a backend that sends a new one (`priority_concept_ids`, `preferred_concept_ids` and `owner_notes` since 2026.12.0).

- **Ranking:** concepts in `priority_concept_ids` (named by the owner) come first, then `preferred_concept_ids` (preferred categories), then all others, each group by score. `excluded_concept_ids` always wins. A preferred concept that cannot go in the space is not forced in: `analysis_run` returns `results.preferences {requested[], not_fitting[{concept_id, name, reason}]}` when anything was requested.
- **Hard filters:** size, ceiling height, electrical amps and drive-thru. A missing grease trap, hood or heavy plumbing only lowers `physical_fit`.
- **`owner_notes`** (up to 2000 characters) never affects scores and reaches no text that can be shared. `analysis_run` answers it in `results.owner_notes_reply` (text or null), which only the owner may see: remove it from shared reports.
- **`/v1/fit-score`:** send the `market_snapshot` of the property's last analysis. The service then looks up the competitors of the requested concept itself; without a snapshot, demographics and competition count as a neutral 50.
- **Concepts** carry `preferred`, their own `cost` range, and one strength and one risk in `fit`.
- **Competition** (`formula_version` `fit-score.v2`): `100 / (1 + weighted / competition_saturation)`, where a competitor within 0.5 mi counts 1.0, within 1 mi 0.6 and within 3 mi 0.25. `market.competitor_count_limit` is the most results one search returns; a count equal to it means "at least".

## Response / callback envelope

```json
{
  "request_id": "...",
  "status": "completed | partial | failed",
  "results": {},
  "errors": [{ "module": "market", "code": "provider_error", "message": "...", "retryable": true }],
  "usage": [{ "provider": "anthropic", "operation": "market_summary", "model": "...", "input_tokens": 0,
              "output_tokens": 0, "image_count": 0, "latency_ms": 0, "est_cost_usd": 0.0,
              "status": "ok | error | cached" }],
  "total_tokens": 2500,
  "config_version": "2026.10.0-placeholder",
  "prompt_version": "2026.10.0"
}
```

- `usage[]` has one item per provider call. Cache hits are reported as `status: cached` with a cost of 0.
- `total_tokens` is the sum of `input_tokens + output_tokens` over `usage[]` (all statuses). It is the backend's credit-burn basis: credits = ceil(total_tokens / AI_TOKENS_PER_CREDIT), charged for `completed` and `partial` runs only. The 202 accept body always reports 0; async totals arrive in the callback.
- `est_cost_usd` is an estimate from a PLACEHOLDER pricing table. Credits are the backend's responsibility.
- Errors that are not tied to a module (auth, a validation error before the request runs) return a non-2xx status with `{"status": "failed", "errors": [...]}`.

## Backend endpoints the AI service calls (ASSUMPTION)

| Purpose | Request | Configured by |
|---|---|---|
| Fetch a referenced project | `GET {BACKEND_API_URL}/internal/ai/projects/{project_id}` → project JSON | `BACKEND_PROJECT_PATH` |
| List property analyses (confirmed) | `GET {BACKEND_API_URL}/property-analyses?page=&limit=` → `{meta: {totalPages}, data: [...]}` | `BACKEND_PROPERTY_ANALYSES_PATH`, `BACKEND_PAGE_SIZE`, `BACKEND_MAX_PAGES` |
| Fetch one property analysis (confirmed) | `GET {BACKEND_API_URL}/property-analyses/{analysis_id}` → `{data: {...}}` | `BACKEND_PROPERTY_ANALYSIS_PATH` |

`BACKEND_API_URL` is `https://robfarrel-backend-ckm6.onrender.com/api/v1` (the host in the backend's `BACKEND_PUBLIC_URL`). Verified 2026-12-23: the property routes answer `401 No token provided` without `Authorization: Bearer $BACKEND_API_TOKEN`, and they accept only a user login JWT (an ADMIN token sees every listing, a LANDLORD token only its own; it expires after `ACCESS_TOKEN_EXPIRES`, 7 days). `GET /internal/ai/projects/{project_id}` does not exist on the backend yet (404). The backend's callback route is `POST /ai/callback`; it answers `404 Unknown request_id` for a job it did not start.

The service retries `408`, `425`, `429` and `5xx` responses, plus network errors, up to `HTTP_MAX_ATTEMPTS` with backoff. A `404` becomes a `not_found` error.

## Callbacks

- **Request:** `POST callback_url` with the envelope above plus `job_id`, sent with these headers:
  - `Content-Type: application/json`
  - `X-Signature-Timestamp: <unix seconds>`
  - `X-Signature: sha256=<hex HMAC-SHA256(AI_CALLBACK_SIGNING_SECRET, "{timestamp}.{raw_body}")>`
- **Verification (ASSUMPTION about the backend side):** recompute the signature over the raw body bytes and compare in constant time. Reject requests whose timestamp is more than 5 minutes old.
- **Delivery:** any `2xx` counts as delivered. `5xx`, `429` and network errors are retried up to 5 attempts with exponential backoff. Other `4xx` responses are not retried.
- **Allowed hosts:** callback hosts must be in `AI_CALLBACK_ALLOWED_HOSTS`. When that list is empty, only the host of `BACKEND_API_URL` is allowed.

## Images

- **Inputs:** presigned GET URLs. The URL must use https and its host must match `AI_FETCH_ALLOWED_HOSTS` (for example `.amazonaws.com`). The file must be JPEG, PNG, WebP or GIF, and no larger than `IMAGE_MAX_BYTES` (20 MB by default).
- **Outputs:** the service PUTs each output to `output_upload_urls[i]` with its `Content-Type`. If no upload URLs are provided, the images are returned base64-encoded in the callback.

- **Renderings:** `/v1/visualize` renders every image whose `kind` is not `floor_plan`. One photo gives `AI_RENDER_VARIATIONS` pictures, several photos give one each. `results.image_sources[i]` is the position in the request's `images[]` of the photo behind picture `i`. If some photos fail the job is `partial`.
- **Timeouts:** a job that times out or crashes also sends its callback, with `status: failed`.

## Idempotency

If two requests with the same `request_id` arrive for the same endpoint while the first is still running, they share one execution and both receive the same result. ASSUMPTION for async jobs: a repeat request within `AI_JOB_RETENTION_SECONDS` returns the existing `job_id` without running the job again. State is held in memory and lost on restart, so the backend remains the source of truth.

## Google Places data

Competitor results include `place_id`, the location, the type, and `name`. Under Google's terms, only `place_id` may be stored indefinitely. Lat/lng may be cached for up to 30 days. Do not persist names or other Places content.
