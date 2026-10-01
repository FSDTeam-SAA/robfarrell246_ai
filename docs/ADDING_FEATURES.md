# Adding Features

Use the canonical workflows in `.agent/workflows/`; they include paths, skeletons, tests, docs, and checklists.

```python
# api/controllers/search_controller.py
@router.post("/search", response_model=SearchResponse)
async def search(
    request: SearchRequest, service: SearchService = Depends(get_search_service)
) -> SearchResponse:
    return SearchResponse(result=service.search(request.query))
```

Create the matching service at `src/services/search_service.py`, test the HTTP contract under `tests/`, and run `make check-all`.
