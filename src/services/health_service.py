"""Liveness plus optional, authenticated, low-volume provider readiness probes."""

import asyncio
from typing import Any

from src.llm.base import ImageEditRequest, LLMRequest
from src.models.geo_model import GeoPoint
from src.models.image_model import ImageBlob
from src.services.runtime_service import RuntimeService

PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\x0dIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01"
    b"\x0d\x0a-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
)


class HealthService:
    """Report process liveness and which providers have credentials configured."""

    def __init__(self, runtime: RuntimeService) -> None:
        self._runtime = runtime

    async def status(self, *, deep: bool = False) -> dict[str, Any]:
        """Return shallow configuration state, with paid probes only on explicit deep checks."""
        settings = self._runtime.settings
        providers = self._runtime.provider_status()
        if deep:
            providers = await self._deep_status(providers)
        return {
            "status": "ok",
            "service": settings.app_name,
            "version": settings.app_version,
            "environment": settings.environment,
            "providers": providers,
        }

    async def _deep_status(self, providers: dict[str, str]) -> dict[str, str]:
        """Probe configured providers concurrently with one minimal real request each."""
        point = GeoPoint(lat=33.749, lng=-84.388)

        async def probe(name: str, call: Any) -> None:
            if providers.get(name) != "ok":
                return
            try:
                await call()
            except Exception:  # noqa: BLE001 - provider SDKs use diverse exception types
                providers[name] = "error"

        await asyncio.gather(
            probe(
                "anthropic",
                lambda: self._runtime.llm.generate_json(
                    LLMRequest(
                        operation="health_deep",
                        system_prompts=["Return the required JSON."],
                        user_prompt="Return ok true.",
                        json_schema={
                            "type": "object",
                            "properties": {"ok": {"type": "boolean"}},
                            "required": ["ok"],
                        },
                        max_tokens=16,
                    )
                ),
            ),
            probe("google_geocoding", lambda: self._runtime.geocoder.geocode("Atlanta, GA")),
            probe(
                "google_places",
                lambda: self._runtime.poi.search_nearby(point, ["coffee_shop"], 50.0, 1),
            ),
            probe("google_routes", lambda: self._runtime.routing.drive_times(point, [point])),
            probe("census_geocoder", lambda: self._runtime.demographics.demographics(point)),
            probe("census_acs", lambda: self._runtime.demographics.demographics(point)),
            probe("vertex_embedding", lambda: self._runtime.embedding.embed(["health"])),
            probe(
                "vertex_image",
                lambda: self._runtime.image.edit_image(
                    ImageEditRequest(
                        operation="health_deep",
                        source=ImageBlob(data=PNG_1X1, mime_type="image/png"),
                        prompt="Preserve this one-pixel image.",
                        variations=1,
                    )
                ),
            ),
        )
        return providers
