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
- Async endpoints also take `callback_url` and `output_upload_urls[]`.
- `config_overrides.version` is echoed as `config_version`. If it is omitted, the service echoes `<base>+ovr.<hash>`.

### Project payload (ASSUMPTION)

The same shape applies whether the project is sent inline or returned by the project fetch. All fields are optional unless a module needs them.

`project_id, address, lat, lng, state_code, sqft, ceiling_ft, condition (shell|vanilla_box|second_gen), infrastructure {has_grease_trap, has_hood, has_heavy_plumbing, electrical_amps, restroom_count, has_sprinkler}, parking_spaces, frontage_ft, corner_lot, signage, drive_thru, asking_rent_psf (annual), nnn_psf (annual), ti_allowance_psf, landlord_work [{description, amount_usd}], tenant_budget_usd, concept_id, excluded_concept_ids[]`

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
  "config_version": "2026.10.0-placeholder",
  "prompt_version": "2026.10.0"
}
```

- `usage[]` has one item per provider call. Cache hits are reported as `status: cached` with a cost of 0.
- `est_cost_usd` is an estimate from a PLACEHOLDER pricing table. Credits are the backend's responsibility.
- Errors that are not tied to a module (auth, a validation error before the request runs) return a non-2xx status with `{"status": "failed", "errors": [...]}`.

## Backend endpoints the AI service calls (ASSUMPTION)

| Purpose | Request | Configured by |
|---|---|---|
| Fetch a referenced project | `GET {BACKEND_API_URL}/internal/ai/projects/{project_id}` → project JSON | `BACKEND_PROJECT_PATH` |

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

## Idempotency

If two requests with the same `request_id` arrive for the same endpoint while the first is still running, they share one execution and both receive the same result. ASSUMPTION for async jobs: a repeat request within `AI_JOB_RETENTION_SECONDS` returns the existing `job_id` without running the job again. State is held in memory and lost on restart, so the backend remains the source of truth.

## Google Places data

Competitor results include `place_id`, the location, the type, and `name`. Under Google's terms, only `place_id` may be stored indefinitely. Lat/lng may be cached for up to 30 days. Do not persist names or other Places content.
