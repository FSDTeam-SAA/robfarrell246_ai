"""Read referenced data from the VisionItForMe backend API; persistence does not belong here."""

from typing import Any
from urllib.parse import quote

from src.core.exceptions import BackendError, NotFoundError, ProviderNotConfiguredError
from src.integrations.clients.http_client import HttpClient, HttpStatusError

SERVICE = "backend"


class BackendClient:
    """Authenticated GETs against BACKEND_API_URL. Endpoint paths are configurable."""

    def __init__(self, http: HttpClient, *, base_url: str, token: str, project_path: str) -> None:
        self._http = http
        self._base_url = base_url.rstrip("/")
        self._token = token
        self._project_path = project_path

    @property
    def is_configured(self) -> bool:
        return bool(self._base_url and self._token)

    async def get_project(self, project_id: str) -> dict[str, Any]:
        """Fetch one project's AI input payload (same shape as an inline `project`)."""
        path = self._project_path.format(project_id=quote(project_id, safe=""))
        return await self._get_json(path)

    async def _get_json(self, path: str) -> dict[str, Any]:
        if not self.is_configured:
            raise ProviderNotConfiguredError("BACKEND_API_URL / BACKEND_API_TOKEN are not set.")
        try:
            response = await self._http.request(
                "GET",
                f"{self._base_url}{path}",
                service=SERVICE,
                headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"},
            )
        except HttpStatusError as exc:
            if exc.status_code == 404:
                raise NotFoundError("Referenced backend resource was not found.") from exc
            raise BackendError(exc.message, provider=SERVICE, retryable=exc.retryable) from exc
        body = response.json()
        if not isinstance(body, dict):
            raise BackendError(
                "Backend returned a non-object JSON body.", provider=SERVICE, retryable=False
            )
        return body
