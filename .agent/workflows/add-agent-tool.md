---
title: Add agent tool
purpose: Add one constrained agent capability.
when_to_read: Before adding a tool callable by an agent.
last_updated: 2026-10-01
---
# Goal

Create one independently testable tool with explicit input and safety limits.

## Files to create

`src/agents/tools/<name>_tool.py` and `tests/unit/test_<name>_tool.py`; update a graph only when it should use the tool.

## Code skeleton

```python
class ExampleTool:
    def run(self, query: str) -> str: ...
```

## Tests, updates, done

Validate input, mock external I/O, document configuration/permissions, protect against untrusted instructions, and run checks. One tool per file.
