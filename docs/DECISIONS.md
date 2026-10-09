# Architecture Decision Records

## Template

- Date:
- Status: proposed | accepted | superseded
- Decision:
- Context:
- Consequences:

## ADR-001: Stateless AI microservice layout

- Date: 2026-10-06
- Status: accepted
- Decision: Add the `src/integrations/` layer (Google Maps, Census, backend, presigned URL and callback I/O) and the `src/analysis/` layer (deterministic domain logic and config). Keep the `api` → `src.models` import ban, with API schemas mirroring domain models. Remove the template's chat/rag/agent/ingestion stubs. Serve routes at `/health` and `/v1/*`.
- Context: The VisionItForMe spec needs non-LLM providers and deterministic scoring/costing. The template had no home for either. The backend owns all persistence.
- Consequences: Two new folder policies in `structure.json`. Some contract duplication between `api/schemas` and `src/models`, guarded by contract tests. No DB, Redis or Celery: in-memory state is lost on restart.

## ADR-002: Provider SDKs

- Date: 2026-10-06
- Status: accepted
- Decision:
  - Use the `anthropic` SDK for all text and vision work, with `output_config.format` JSON schemas and `effort` in place of temperature.
  - Use `google-genai` (`vertexai=True`, authenticated by the shared `GOOGLE_API_KEY`) for image editing and embeddings.
  - Use plain `httpx` for the Google REST APIs and the Census APIs.
- Context: The allowed-provider list is in the spec. Current Claude models reject forced `tool_choice` and sampling parameters.
- Consequences: Model names come only from env. `anthropic` brings `httpx2`, while our own clients use `httpx`.
