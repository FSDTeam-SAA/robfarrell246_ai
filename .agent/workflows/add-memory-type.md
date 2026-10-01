---
title: Add memory type
purpose: Add one conversation-memory strategy.
when_to_read: Before changing conversation context retention.
last_updated: 2026-10-01
---
# Goal

Implement a focused memory strategy under `src/chatbot/memory`.

## Files to create

`src/chatbot/memory/<name>_memory.py` and `tests/unit/test_<name>_memory.py`; update `conversation_manager.py` only as integration needs.

## Code skeleton

```python
class ExampleMemory:
    def get_context(self, conversation_id: str) -> list[str]: ...
```

## Tests, updates, done

Test retention and isolation, document persistence/privacy behavior, add config if required, and run checks.
