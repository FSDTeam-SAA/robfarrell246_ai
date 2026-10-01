---
title: Add RAG pipeline
purpose: Compose retrieval and generation in a named pipeline.
when_to_read: Before creating a RAG use case.
last_updated: 2026-10-01
---
# Goal

Compose retriever, optional reranker, prompt template, and LLM behind a service.

## Files to create

`src/rag/pipelines/<name>_pipeline.py`, `src/prompts/rag/<name>.jinja`, tests, and a service update; add endpoint/schema only for new public API.

## Code skeleton

```python
class ExamplePipeline:
    def answer(self, query: str) -> str: ...
```

## Tests, updates, done

Test retrieval boundaries with fakes, cite config, update architecture map, and run checks. Do not place templates in Python or expose pipeline imports from controllers.
