---
title: Add evaluation
purpose: Add a reproducible quality measurement.
when_to_read: Before adding an offline metric, dataset, or evaluation runner.
last_updated: 2026-10-01
---
# Goal

Implement a focused evaluator under `src/evaluation`.

## Files to create

`src/evaluation/<name>_evaluator.py`, `tests/unit/test_<name>_evaluator.py`, and a documented non-secret sample configuration if required.

## Code skeleton

```python
class ExampleEvaluator:
    def evaluate(self, cases: list[str]) -> float: ...
```

## Tests, updates, done

Use deterministic fixtures, document metric meaning, avoid production PII, update docs, and run checks.
