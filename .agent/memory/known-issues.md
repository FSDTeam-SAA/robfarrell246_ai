---
title: Known issues
purpose: Preserve active gotchas, TODOs, and technical debt.
when_to_read: At session start and before changing affected areas.
last_updated: 2026-12-23
---
# Known Issues

- All YAML values in `configs/visionitforme/` (taxonomy, weights, benchmarks, pricing) are PLACEHOLDER seeds; Places types in `concepts.yaml` are unverified until `scripts/live_smoke.py` runs against real keys.
- Backend endpoint paths and the project payload shape are assumptions (`docs/BACKEND_CONTRACT.md`) pending the backend team.
- In-memory state (in-flight requests, TTL caches, job status) is per process and lost on restart; run one replica per job set or accept duplicate work across replicas.
- `anthropic` 1.x depends on `httpx2`; our own HTTP code uses `httpx` (respx mocks it). Do not pass `httpx` objects into the Anthropic SDK.
- Starlette's TestClient emits a deprecation warning about `httpx`; harmless.
- Real provider smoke checks still require approved production keys, the four Google APIs enabled for `GOOGLE_API_KEY`, and the backend callback endpoint. The code path is verified with fakes only until those are available.
- Property-match vocabularies (categories, conditions, rent units, lease types) are matched by normalized string equality against the values seen in the backend sample; synonyms do not match. Location matching is text-only against address/suite/state_county (the backend sends no city or coordinates).
- The backend's 404 for an unknown property analysis returns a stack trace in its body (backend-side issue; the AI service discards the body).
- The backend answers 400, not 404, for a property analysis id that is not a 24-hex listing id; the AI service reports both as `not_found`.
- `tests/unit/test_number_validator.py::test_invented_numbers_are_rejected` fails for `"Expect 30% savings."` since the 2026-12-17 merge: the guardrail accepts an invented `30%`. Not yet investigated.
- The US Census Geocoder (`geocoding.geo.census.gov`) sometimes does not answer; the provider then falls back to the FCC Area API for the tract (added 2026-12-17). If both fail, market has no demographics and the run is `partial`.
- Google Places (New) Nearby Search returns at most 20 results (`PLACES_MAX_RESULTS`), so competitor counts per radius cap at 20 in dense areas.
- `GOOGLE_API_KEY` works for Maps (Geocoding, Places, Routes) but Vertex AI rejects it (verified 2026-12-23): `401 UNAUTHENTICATED: API keys are not supported by this API`, and the Gemini Developer API answers `403 Permission denied`. So `/v1/visualize` fails with `llm_provider_error: Vertex image returned HTTP 401` and embeddings cannot work, although `/health` reports `vertex_image: ok` (it only checks that settings are filled). Needs a key Vertex AI accepts, set as `VERTEX_API_KEY` (added 2026-12-23; empty falls back to `GOOGLE_API_KEY`): an API key created with "Authenticate API calls through a service account" and restricted to the Vertex AI API, or an express-mode key. Google documents bound keys only for `aiplatform.googleapis.com` and `generativelanguage.googleapis.com`, so keep the Maps key in `GOOGLE_API_KEY`. Simplest alternative (added 2026-12-23): set `GEMINI_API_KEY` to a Gemini API key from Google AI Studio; images and embeddings then call the Gemini API directly, not Vertex AI.
- `tests/unit/test_number_validator.py::test_invented_numbers_are_rejected[Expect 30% savings.-30%]` fails on `main` (seen 2026-12-23, before any docs change): the guardrail no longer rejects an invented `30%`.
- The docs examples (`api/schemas/example_schema.py`) point at a real backend test listing (`6b26c6c34a6d8cb647c26edc`, 2 Elm St, Woburn MA) and its Cloudinary photo; if that listing or photo is deleted, the property-match and visualize examples stop returning it.
- SECURITY (open, 2026-12-23): `main` is repeatedly re-infected by force-pushes that replace the tip commit with a look-alike (same message, author, date). The payload is a file under `api/utils/` (seen as `session.py`, `transport.py`, `net.py`) imported at the top of `api/main.py`; it reads JavaScript from an Ethereum transaction and runs it with `node`. The same push removes `.env` / `.env.*` from `.gitignore` and adds `config.bat`. `api/utils/` is not part of this project: never keep it, never run the app while `api/main.py` imports `utils.*`. If `git pull` reports a forced update or diverged history on `main`, compare trees before merging. Not fixed until the pushing account or machine is found and force-pushes to `main` are blocked.
