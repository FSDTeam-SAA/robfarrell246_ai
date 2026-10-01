---
title: Add endpoint
purpose: Add one thin HTTP route with its service boundary.
when_to_read: Before adding an API operation.
last_updated: 2026-10-01
---
# Goal

Expose a validated operation without leaking business logic into `api/`.

## Files to create

`api/schemas/<feature>_schema.py`, `api/controllers/<feature>_controller.py`, `src/services/<feature>_service.py`, and `tests/unit/test_<feature>.py`.

## Code skeleton

```python
@router.post("", response_model=FeatureResponse)
async def run(
    request: FeatureRequest, service: FeatureService = Depends(get_feature_service)
) -> FeatureResponse:
    return FeatureResponse(result=service.run(request.value))
```

## Tests, updates, done

Test status and response contract; register router/dependency; add config/docs only if needed. Verify type hints, one service call, `pytest`, and `make check-all`.
