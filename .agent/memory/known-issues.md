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
