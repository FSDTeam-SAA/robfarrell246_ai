---
title: Testing rules
purpose: Define verification required for each layer.
when_to_read: Before implementing and before completing a change.
last_updated: 2026-10-01
---
# Testing

Add unit tests for pure components and service behavior in `tests/unit`. Put component combinations in `tests/integration` and public flows in `tests/e2e`.

Test new endpoints with `TestClient`, mock provider boundaries, and never require live secrets for the default test suite. Run `pytest` and `make check-all`.
