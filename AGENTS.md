# AI Application Template Agent Guide

## Session start protocol

Before writing code: (1) read this file and [.agent/README.md](.agent/README.md); (2) read [.agent/context/project-map.md](.agent/context/project-map.md) and the matching workflow; (3) check the decisions log and known issues; (4) state the folder and exact filename you will change and why. Ask if placement is unclear.

## Project Overview

This is a reusable Python/FastAPI foundation for RAG, agent, and chatbot applications. It supplies boundaries and stubs, not business features.

## Folder Map

`api/` HTTP contracts/controllers; `src/core/` settings/errors/logging; `src/services/` use-case orchestration; `src/llm/` provider interface/factory; `src/prompts/` templates; `src/rag/` retrieval parts; `src/agents/` tools/graphs; `src/chatbot/` conversation concerns; `src/repositories/` persistence; `src/models/` domain data; `src/evaluation/` quality measurement; `tests/` verification; `configs/` committed non-secrets; `data/` ignored runtime data; `scripts/` checks; `docs/` human documentation; `.agent/` agent operating context. See the annotated [project map](.agent/context/project-map.md).

```text
api/            HTTP only: controllers/, schemas/, middleware/
src/core/       settings, logging, and shared errors
src/services/   use-case orchestration boundary
src/llm/        base interface, factory, providers/
src/prompts/    system/, rag/, agent/ template files
src/rag/        loaders/, chunkers/, embeddings/, vectorstores/, retrievers/, rerankers/, pipelines/
src/agents/     tools/, graphs/, planners/, base_agent.py
src/chatbot/    conversation manager, memory/, guardrails/
src/repositories/ persistence access; src/models/ domain/DB models
src/evaluation/ quality measurements; src/utils/ small helpers
tests/          unit/, integration/, e2e/; configs/ committed non-secret configuration
data/           raw/, processed/, vector_db/ (ignored); scripts/ checks and maintenance
docs/           human guides; .agent/ rules, workflows, context, checklists, memory
```

## Where does this code go?

| If you are adding... | Put it in | File name pattern | Example |
| --- | --- | --- | --- |
| endpoint | `api/controllers/` | `*_controller.py` | `search_controller.py` |
| request/response model | `api/schemas/` | `*_schema.py` | `search_schema.py` |
| business workflow | `src/services/` | `*_service.py` | `search_service.py` |
| LLM provider | `src/llm/providers/` | `*_provider.py` | `openai_provider.py` |
| prompt | `src/prompts/{area}/` | `.jinja` | `rag/answer.jinja` |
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

`api/controllers → src/services → src/(rag | agents | chatbot) → src/(llm | core)`. Lower layers never import higher layers. `api/` may import only `api/*`, `src/services`, and `src/core`; `from src.rag...` in a controller is forbidden. See [.agent/rules/01-architecture.md](.agent/rules/01-architecture.md) and [04-imports.md](.agent/rules/04-imports.md).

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
