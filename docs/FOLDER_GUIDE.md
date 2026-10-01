# Folder Guide

| Folder | Purpose and example | Belongs | Does not belong |
| --- | --- | --- | --- |
| `api/controllers` | HTTP routes, `chat_controller.py` | validation/delegation | prompts/SDK calls |
| `api/schemas` | API contracts, `chat_schema.py` | Pydantic transport models | DB/domain state |
| `src/services` | use cases, `rag_service.py` | orchestration | HTTP routing |
| `src/llm/providers` | SDK adapters, `openai_provider.py` | one provider | factory policy |
| `src/prompts` | templates, `rag/answer.jinja` | prompt text | Python workflows |
| `src/rag` | retrieval parts, `loaders/pdf_loader.py` | RAG components | endpoints |
| `src/agents` | tools/graphs, `tools/web_search_tool.py` | agent behavior | API schemas |
| `src/chatbot` | memory/guardrails | conversation concerns | persistence API |
| `src/repositories` | data access | queries/storage | transport models |
| `src/models` | domain/DB models | internal data | request schemas |
| `tests` | verification | tests by scope | production code |

For the complete map, see [.agent/context/project-map.md](../.agent/context/project-map.md).
