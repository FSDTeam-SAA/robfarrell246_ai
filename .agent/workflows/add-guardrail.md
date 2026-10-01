---
title: Add guardrail
purpose: Add a focused input or output policy control.
when_to_read: Before adding model safety controls.
last_updated: 2026-10-01
---
# Goal

Place a deterministic safety policy in `src/chatbot/guardrails`.

## Files to create

`src/chatbot/guardrails/<name>_guardrail.py` and `tests/unit/test_<name>_guardrail.py`; update the appropriate service/pipeline integration.

## Code skeleton

```python
class ExampleGuardrail:
    def validate(self, content: str) -> None: ...
```

## Tests, updates, done

Test allowed and rejected content, use safe errors/logs, document false-positive tradeoffs, and run checks.
