# VisionItForMe AI Service

The stateless AI microservice behind VisionItForMe (retail commercial real estate). The backend calls it for market analysis, fit scores, concept generation, cost estimates, space plans, visualizations and report narratives. It has no database and no persistent storage. The backend owns users, projects, files, credits and usage logs.

## Quick start

```bash
uv sync --extra dev
copy .env.example .env          # then fill in keys and secrets
uv run uvicorn api.main:app --reload
uv run pytest                   # all providers mocked; no live calls
```

- `GET /health` is unauthenticated. Every other route needs `X-Internal-Secret`.
- `GET /v1/meta` returns `config_version`, `prompt_version` and the supported concepts.
- `POST /v1/property-match` selects backend property listings that fit a tenant's requirements, plus similar near-misses.
- OpenAPI docs are at `/docs` outside production. Click **Authorize** once and paste `AI_SERVICE_INTERNAL_SECRET` (the browser remembers it); every request then opens pre-filled with a runnable example from `api/schemas/example_schema.py`. For `/v1/analysis/run` and `/v1/visualize`, copy the returned `job_id` into `GET /v1/jobs/{job_id}`.
- The backend integration contract (paths, signing, payloads) is in [docs/BACKEND_CONTRACT.md](docs/BACKEND_CONTRACT.md).
- To validate real provider keys, run `uv run python scripts/live_smoke.py --yes`; add `--with-image` to make one billable image-edit call. It costs money and never runs in CI.
- Docker: `docker compose up --build`.

Read [AGENTS.md](AGENTS.md) before changing code. Architecture and conventions live in [docs/](docs/).
