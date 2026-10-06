"""Google Geocoding API adapter; market analysis logic does not belong here."""

import time
from typing import Any

from src.core.exceptions import NotFoundError, ProviderError, ProviderNotConfiguredError
from src.core.pricing import PricingTable
from src.core.usage_collector import UsageStatus, record_call
from src.integrations.base import GeocodingProvider
from src.integrations.clients.http_client import HttpClient
from src.models.geo_model import GeocodeResult, GeoPoint
from src.utils.ttl_cache import TTLCache

GEOCODE_URL = "https://maps.googleapis.com/maps/api/geocode/json"
RETRYABLE_STATUSES = {"OVER_QUERY_LIMIT", "UNKNOWN_ERROR"}


def _component(result: dict[str, Any], kind: str, field: str = "long_name") -> str | None:
    for component in result.get("address_components", []):
        if kind in component.get("types", []):
            return component.get(field)
    return None


class GoogleGeocodingProvider(GeocodingProvider):
    """Forward and reverse geocoding with a lat/lng TTL cache (max 30 days by Google terms)."""

    name = "google_geocoding"

    def __init__(
        self, http: HttpClient, *, api_key: str, cache_ttl_seconds: int, pricing: PricingTable
    ) -> None:
        self._http = http
        self._api_key = api_key
        self._pricing = pricing
        self._cache: TTLCache[GeocodeResult] = TTLCache(cache_ttl_seconds)

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    async def geocode(self, address: str) -> GeocodeResult:
        key = ("fwd", " ".join(address.lower().split()))
        return await self._lookup(key, {"address": address}, "geocode")

    async def reverse_geocode(self, point: GeoPoint) -> GeocodeResult:
        key = ("rev", round(point.lat, 6), round(point.lng, 6))
        return await self._lookup(key, {"latlng": f"{point.lat},{point.lng}"}, "reverse_geocode")

    async def _lookup(
        self, key: tuple[Any, ...], params: dict[str, str], operation: str
    ) -> GeocodeResult:
        if not self.is_configured:
            raise ProviderNotConfiguredError("GOOGLE_MAPS_SERVER_KEY is not set.")
        started = time.perf_counter()
        cached = self._cache.get(key)
        if cached is not None:
            record_call(self.name, operation, started, status="cached")
            return cached
        status: UsageStatus = "error"
        try:
            response = await self._http.request(
                "GET", GEOCODE_URL, service=self.name, params={**params, "key": self._api_key}
            )
            result = self._parse(response.json())
            status = "ok"
        finally:
            record_call(
                self.name,
                operation,
                started,
                status=status,
                est_cost_usd=self._pricing.unit_cost(self.name, "geocode"),
            )
        self._cache.set(key, result)
        return result

    def _parse(self, body: dict[str, Any]) -> GeocodeResult:
        api_status = body.get("status")
        if api_status == "ZERO_RESULTS":
            raise NotFoundError("The address could not be geocoded.")
        if api_status != "OK" or not body.get("results"):
            raise ProviderError(
                f"Geocoding returned status {api_status}.",
                provider=self.name,
                retryable=api_status in RETRYABLE_STATUSES,
            )
        first = body["results"][0]
        location = first["geometry"]["location"]
        return GeocodeResult(
            location=GeoPoint(lat=location["lat"], lng=location["lng"]),
            formatted_address=first.get("formatted_address", ""),
            place_id=first.get("place_id"),
            state_code=_component(first, "administrative_area_level_1", "short_name"),
            county_name=_component(first, "administrative_area_level_2"),
            postal_code=_component(first, "postal_code"),
        )
