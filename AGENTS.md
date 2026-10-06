# AI Application Template Agent Guide

## Session start protocol

Before writing code: (1) read this file and [.agent/README.md](.agent/README.md); (2) read [.agent/context/project-map.md](.agent/context/project-map.md) and the matching workflow; (3) check the decisions log and known issues; (4) state the folder and exact filename you will change and why. Ask if placement is unclear.

## Project Overview

This is the **VisionItForMe AI microservice**: a stateless FastAPI service (no DB, no persistent storage, no credits) that the VisionItForMe backend calls for market analysis, fit scoring, concept generation, cost estimates, space plans, visualizations and report narratives. The backend owns users, auth, projects, storage, credits and usage logs. It is built on the reusable template structure below.

## Folder Map

`api/` HTTP contracts/controllers; `src/core/` settings/errors/logging/usage/pricing; `src/services/` use-case orchestration; `src/llm/` LLM + image provider interfaces/factory; `src/integrations/` geo/census providers and backend/presigned/callback clients; `src/analysis/` deterministic domain logic (scoring, costing, config); `src/prompts/` templates; `src/rag/` retrieval parts; `src/agents/` tools/graphs; `src/chatbot/` conversation concerns; `src/repositories/` persistence; `src/models/` domain data; `src/evaluation/` quality measurement; `tests/` verification; `configs/` committed non-secrets; `data/` ignored runtime data; `scripts/` checks; `docs/` human documentation; `.agent/` agent operating context. See the annotated [project map](.agent/context/project-map.md).

```text
api/            HTTP only: controllers/, schemas/, middleware/
src/core/       settings, logging, and shared errors
src/services/   use-case orchestration boundary
src/llm/        base interfaces (LLMProvider, ImageProvider), factory, providers/
src/integrations/ base interfaces, factory, providers/ (geo, census), clients/ (backend, presigned, callback, http)
src/analysis/   deterministic domain logic: config registry, scorers, calculators, filters
src/prompts/    system/, rag/, agent/, analysis/ (versioned *.vN.jinja + manifest.yaml)
src/rag/        loaders/, chunkers/, embeddings/, vectorstores/, retrievers/, rerankers/, pipelines/
src/agents/     tools/, graphs/, planners/, base_agent.py
src/chatbot/    conversation manager, memory/, guardrails/
src/repositories/ persistence access (unused: service is stateless); src/models/ domain models
src/evaluation/ quality measurements; src/utils/ small helpers
tests/          unit/, integration/, e2e/, fakes.py; configs/visionitforme/ versioned YAML defaults
data/           raw/, processed/, vector_db/ (ignored); scripts/ checks and maintenance
docs/           human guides; .agent/ rules, workflows, context, checklists, memory
```

## Where does this code go?

| If you are adding... | Put it in | File name pattern | Example |
| --- | --- | --- | --- |
| endpoint | `api/controllers/` | `*_controller.py` | `search_controller.py` |
| request/response model | `api/schemas/` | `*_schema.py` | `search_schema.py` |
| business workflow | `src/services/` | `*_service.py` | `search_service.py` |
| LLM / image provider | `src/llm/providers/` | `*_provider.py` | `anthropic_provider.py` |
| geo/POI/routing/demographics provider | `src/integrations/providers/` | `*_provider.py` | `google_places_provider.py` |
| backend/presigned/callback HTTP client | `src/integrations/clients/` | `*_client.py` | `backend_client.py` |
| deterministic domain logic | `src/analysis/` | role suffix | `fit_scorer.py` |
| domain default (taxonomy, weights, costs) | `configs/visionitforme/` | `*.yaml` | `cost_table.yaml` |
| prompt | `src/prompts/{area}/` | `.vN.jinja` | `analysis/market_summary.v1.jinja` |
| document loader | `src/rag/loaders/` | `*_loader.py` | `pdf_loader.py` |
| chunking strategy | `src/rag/chunkers/` | `*_chunker.py` | `token_chunker.py` |
| embedding model | `src/rag/embeddings/` | `*_provider.py` | `openai_embedding_provider.py` |
| vector store | `src/rag/vectorstores/` | `*_provider.py` | `qdrant_provider.py` |
| retriever/reranker | `src/rag/retrievers/` / `rerankers/` | `*_retriever.py` / `*_reranker.py` | `hybrid_retriever.py` |
| agent tool/graph | `src/agents/tools/` / `graphs/` | `*_tool.py` / `*_graph.py` | `web_search_tool.py` |
| memory/guardrail | `src/chatbot/memory/` / `guardrails/` | `*_memory.py` / `*_guardrail.py` | `window_memory.py` |
| DB access/domain model | `src/repositories/` / `src/models/` | `*_repository.py` / `*_model.py` | `document_model.py` |
| config/helper/evaluation/script/test | `src/core/` / `src/utils/` / `src/evaluation/` / `scripts/` / `tests/` | role suffix | `retrieval_evaluator.py` |

## Layering & Import Rules

`api/controllers → src/services → src/(analysis | integrations | llm | rag) → src/(models | utils | core)`. Lower layers never import higher layers; `src/analysis`, `src/integrations` and `src/llm` never import each other. `api/` may import only `api/*`, `src/services`, and `src/core`. The per-folder allowlist lives in `.agent/context/structure.json`. See [.agent/rules/01-architecture.md](.agent/rules/01-architecture.md) and [04-imports.md](.agent/rules/04-imports.md).

## Naming Conventions

Use `snake_case` role suffixes, PascalCase matching classes, one tool/provider per file, API contracts only in `api/schemas`, and domain/DB models only in `src/models`. Details: [.agent/rules/03-naming.md](.agent/rules/03-naming.md).

## Prompts, Config, Errors, Logging

Templates live only in `src/prompts`; configuration only in `src/core/config.py`; raise `AppError` subclasses; use the central logger. Details: [rules](.agent/rules/).

## Common recipes

Follow the exact checklisted workflows: [endpoint](.agent/workflows/add-endpoint.md), [LLM provider](.agent/workflows/add-llm-provider.md), [agent tool](.agent/workflows/add-agent-tool.md), [document loader](.agent/workflows/add-document-loader.md), and [RAG pipeline](.agent/workflows/add-rag-pipeline.md).

## Do / Don't

Do: keep controllers thin; type every API; use factories; test behavior; update `.env.example`; load prompts; log safely; validate inputs; preserve layer direction; update agent memory. Don't: inline prompts; call SDKs in APIs; use `os.getenv` outside config; commit secrets; mix API/domain models; skip tests; import upward; put two tools in a file; guess placement; bypass checks.

## Definition of Done

Use [.agent/checklists/definition-of-done.md](.agent/checklists/definition-of-done.md): tests, docstrings, layer check, config sample, and documentation must all be complete.

## Before you start coding

Always read this file and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md), then ask for clarification rather than guessing placement.

## Session end protocol

Run tests and the architecture check; append the session changelog; record non-obvious decisions; update the map/structure if changed; and update `.env.example` when settings change.
