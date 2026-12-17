---
title: Known issues
purpose: Preserve active gotchas, TODOs, and technical debt.
when_to_read: At session start and before changing affected areas.
last_updated: 2026-10-06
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
- The US Census Geocoder (`geocoding.geo.census.gov`) sometimes does not answer; the provider then falls back to the FCC Area API for the tract (added 2026-12-17). If both fail, market has no demographics and the run is `partial`.
- Google Places (New) Nearby Search returns at most 20 results (`PLACES_MAX_RESULTS`), so competitor counts per radius cap at 20 in dense areas.
