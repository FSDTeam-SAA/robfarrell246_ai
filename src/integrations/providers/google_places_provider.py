"""Google Places API (New) Nearby Search adapter; competition scoring does not belong here."""

import time
from collections.abc import Sequence
from typing import Any

from src.core.exceptions import ProviderNotConfiguredError
from src.core.pricing import PricingTable
from src.core.usage_collector import UsageStatus, record_call
from src.integrations.base import POIProvider
from src.integrations.clients.http_client import HttpClient
from src.models.geo_model import GeoPoint, PlaceResult
from src.utils.ttl_cache import TTLCache

NEARBY_URL = "https://places.googleapis.com/v1/places:searchNearby"
FIELD_MASK = "places.id,places.displayName,places.location,places.primaryType,places.types"
MAX_RESULT_COUNT = 20


class GooglePlacesProvider(POIProvider):
    """Nearby search ranked by distance; results live only in a short in-memory TTL cache."""

    name = "google_places"

    def __init__(
        self, http: HttpClient, *, api_key: str, cache_ttl_seconds: int, pricing: PricingTable
    ) -> None:
        self._http = http
        self._api_key = api_key
        self._pricing = pricing
        self._cache: TTLCache[list[PlaceResult]] = TTLCache(cache_ttl_seconds)

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    async def search_nearby(
        self,
        center: GeoPoint,
        place_types: list[str],
        radius_meters: float,
        max_results: int,
        excluded_types: Sequence[str] = (),
    ) -> list[PlaceResult]:
        if not self.is_configured:
            raise ProviderNotConfiguredError("GOOGLE_API_KEY is not set.")
        count = max(1, min(max_results, MAX_RESULT_COUNT))
        key = (
            round(center.lat, 5),
            round(center.lng, 5),
            tuple(sorted(place_types)),
            tuple(sorted(excluded_types)),
            round(radius_meters),
            count,
        )
        started = time.perf_counter()
        cached = self._cache.get(key)
        if cached is not None:
            record_call(self.name, "nearby_search", started, status="cached")
            return cached
        body: dict[str, Any] = {
            "includedTypes": place_types,
            "maxResultCount": count,
            "rankPreference": "DISTANCE",
            "locationRestriction": {
                "circle": {
                    "center": {"latitude": center.lat, "longitude": center.lng},
                    "radius": float(radius_meters),
                }
            },
        }
        if excluded_types:
            body["excludedPrimaryTypes"] = list(excluded_types)
        headers = {"X-Goog-Api-Key": self._api_key, "X-Goog-FieldMask": FIELD_MASK}
        status: UsageStatus = "error"
        try:
            response = await self._http.request(
                "POST", NEARBY_URL, service=self.name, json=body, headers=headers
            )
            places = [self._parse(item) for item in response.json().get("places", [])]
            status = "ok"
        finally:
            record_call(
                self.name,
                "nearby_search",
                started,
                status=status,
                est_cost_usd=self._pricing.unit_cost(self.name, "nearby_search"),
            )
        self._cache.set(key, places)
        return places

    @staticmethod
    def _parse(item: dict[str, Any]) -> PlaceResult:
        location = item.get("location", {})
        return PlaceResult(
            place_id=item["id"],
            name=(item.get("displayName") or {}).get("text"),
            location=GeoPoint(lat=location["latitude"], lng=location["longitude"]),
            primary_type=item.get("primaryType"),
            types=item.get("types", []),
        )
