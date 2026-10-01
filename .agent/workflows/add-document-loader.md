---
title: Add document loader
purpose: Add a source-specific reader to RAG ingestion.
when_to_read: Before supporting a new document format or source.
last_updated: 2026-10-01
---
# Goal

Read one source format and return normalized document content for downstream chunking.

## Files to create

`src/rag/loaders/<format>_loader.py`, `tests/unit/test_<format>_loader.py`; update ingestion pipeline/service registration as needed.

## Code skeleton

```python
class ExampleLoader:
    def load(self, source: str) -> list[str]: ...
```

## Tests, updates, done

Test valid, malformed, and empty input; add settings/sample docs if required; preserve metadata safely; run checks. Do not embed or store vectors here.
