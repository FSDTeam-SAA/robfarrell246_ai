"""Read referenced data from the VisionItForMe backend API; persistence does not belong here."""

from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

from src.core.exceptions import BackendError, NotFoundError, ProviderNotConfiguredError
from src.integrations.clients.http_client import HttpClient, HttpStatusError

SERVICE = "backend"


@dataclass(frozen=True)
class BackendPage:
    """One page of a backend list response (`data` items plus `meta.totalPages`)."""

    items: list[dict[str, Any]]
    page: int
    total_pages: int
    total: int | None


class BackendClient:
    """GETs against BACKEND_API_URL; the bearer token is sent whenever it is configured."""

    def __init__(
        self,
        http: HttpClient,
        *,
        base_url: str,
        token: str,
        project_path: str,
        property_analyses_path: str = "/property-analyses",
        property_analysis_path: str = "/property-analyses/{analysis_id}",
    ) -> None:
        self._http = http
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._project_path = project_path
        self._property_analyses_path = property_analyses_path
        self._property_analysis_path = property_analysis_path

    @property
    def is_configured(self) -> bool:
        return bool(self._base_url and self._token)

    @property
    def has_base_url(self) -> bool:
        """Public backend routes (property analyses) need only the base URL."""
        return bool(self._base_url)

    async def get_project(self, project_id: str) -> dict[str, Any]:
        """Fetch one project's AI input payload (same shape as an inline `project`)."""
        path = self._project_path.format(project_id=quote(project_id, safe=""))
        return await self._get_json(path)

    async def list_property_analyses(self, *, page: int, limit: int) -> BackendPage:
        """Fetch one page of landlord property analyses."""
        body = await self._get_json(
            self._property_analyses_path,
            params={"page": page, "limit": limit},
            require_token=False,
        )
        items = body.get("data")
        if not isinstance(items, list):
            raise BackendError(
                "Backend property list has no 'data' array.", provider=SERVICE, retryable=False
            )
        meta = body.get("meta") if isinstance(body.get("meta"), dict) else {}
        total_pages = meta.get("totalPages")
        total = meta.get("total")
        return BackendPage(
            items=[item for item in items if isinstance(item, dict)],
            page=page,
            total_pages=total_pages if isinstance(total_pages, int) else page,
            total=total if isinstance(total, int) else None,
        )

    async def get_property_analysis(self, analysis_id: str) -> dict[str, Any]:
        """Fetch one property analysis by id (the `data` object of the backend response)."""
        path = self._property_analysis_path.format(analysis_id=quote(analysis_id, safe=""))
        missing = (
            f"Property analysis '{analysis_id}' was not found on the backend; "
            "use the _id of a listing from the backend property list."
        )
        # The backend answers 400 (not 404) when the id is not a valid listing id.
        body = await self._get_json(
            path, require_token=False, missing_statuses=(400, 404), missing_message=missing
        )
        data = body.get("data")
        if not isinstance(data, dict):
            raise BackendError(
                "Backend property analysis has no 'data' object.", provider=SERVICE, retryable=False
            )
        return data

    async def _get_json(
        self,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        require_token: bool = True,
        missing_statuses: tuple[int, ...] = (404,),
        missing_message: str = "Referenced backend resource was not found.",
    ) -> dict[str, Any]:
        if not self._base_url:
            raise ProviderNotConfiguredError("PROVIDER_NOT_CONFIGURED: set BACKEND_API_URL.")
        if require_token and not self._token:
            raise ProviderNotConfiguredError("BACKEND_API_URL / BACKEND_API_TOKEN are not set.")
        headers = {"Accept": "application/json"}
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        try:
            response = await self._http.request(
                "GET",
                f"{self._base_url}{path}",
                service=SERVICE,
                headers=headers,
                params=params,
            )
        except HttpStatusError as exc:
            if exc.status_code in missing_statuses:
                raise NotFoundError(missing_message) from exc
            raise BackendError(exc.message, provider=SERVICE, retryable=exc.retryable) from exc
        try:
            body = response.json()
        except ValueError as exc:
            raise BackendError(
                "Backend returned a non-JSON body.", provider=SERVICE, retryable=True
            ) from exc
        if not isinstance(body, dict):
            raise BackendError(
                "Backend returned a non-object JSON body.", provider=SERVICE, retryable=False
            )
        return body
