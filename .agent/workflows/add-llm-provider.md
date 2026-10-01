---
title: Add LLM provider
purpose: Add a swappable provider behind BaseLLM.
when_to_read: Before integrating an LLM SDK.
last_updated: 2026-10-01
---
# Goal

Implement one `BaseLLM` adapter and select it through configuration.

## Files to create

`src/llm/providers/<name>_provider.py` and `tests/unit/test_<name>_provider.py`; update `src/llm/factory.py`, config, `.env.example`, and docs.

## Code skeleton

```python
class ExampleProvider(BaseLLM):
    def generate(self, prompt: str) -> str: ...
    def stream(self, prompt: str) -> Iterator[str]: ...
```

## Tests, updates, done

Mock the SDK, test factory selection/errors, document settings, record the decision, and run checks. Never expose a provider SDK in `api/`.
