"""Google Routes API route-matrix adapter; competitor selection does not belong here."""

import time
from typing import Any

from src.core.exceptions import ProviderNotConfiguredError
from src.core.pricing import PricingTable
from src.core.usage_collector import UsageStatus, record_call
from src.integrations.base import RoutingProvider
from src.integrations.clients.http_client import HttpClient
from src.models.geo_model import GeoPoint, RouteResult

MATRIX_URL = "https://routes.googleapis.com/distanceMatrix/v2:computeRouteMatrix"
FIELD_MASK = "originIndex,destinationIndex,duration,distanceMeters,status,condition"


def _waypoint(point: GeoPoint) -> dict[str, Any]:
    return {"waypoint": {"location": {"latLng": {"latitude": point.lat, "longitude": point.lng}}}}


def _seconds(duration: str | None) -> int | None:
    if not duration or not duration.endswith("s"):
        return None
    return round(float(duration[:-1]))


class GoogleRoutesProvider(RoutingProvider):
    """One origin x N destinations drive-time matrix in a single call."""

    name = "google_routes"

    def __init__(self, http: HttpClient, *, api_key: str, pricing: PricingTable) -> None:
        self._http = http
        self._api_key = api_key
        self._pricing = pricing

    @property
    def is_configured(self) -> bool:
        return bool(self._api_key)

    async def drive_times(
        self, origin: GeoPoint, destinations: list[GeoPoint]
    ) -> list[RouteResult]:
        if not destinations:
            return []
        if not self.is_configured:
            raise ProviderNotConfiguredError("GOOGLE_MAPS_SERVER_KEY is not set.")
        body = {
            "origins": [_waypoint(origin)],
            "destinations": [_waypoint(point) for point in destinations],
            "travelMode": "DRIVE",
            "routingPreference": "TRAFFIC_UNAWARE",
        }
        headers = {"X-Goog-Api-Key": self._api_key, "X-Goog-FieldMask": FIELD_MASK}
        started = time.perf_counter()
        status: UsageStatus = "error"
        try:
            response = await self._http.request(
                "POST", MATRIX_URL, service=self.name, json=body, headers=headers
            )
            elements = response.json()
            status = "ok"
        finally:
            record_call(
                self.name,
                "route_matrix",
                started,
                status=status,
                est_cost_usd=self._pricing.unit_cost(
                    self.name, "route_matrix_element", len(destinations)
                ),
            )
        by_index = {
            int(item.get("destinationIndex", 0)): item
            for item in (elements if isinstance(elements, list) else [])
        }
        return [self._parse(index, by_index.get(index)) for index in range(len(destinations))]

    @staticmethod
    def _parse(index: int, item: dict[str, Any] | None) -> RouteResult:
        if (
            not item
            or item.get("status", {}).get("code")
            or item.get("condition") != "ROUTE_EXISTS"
        ):
            return RouteResult(destination_index=index, ok=False)
        return RouteResult(
            destination_index=index,
            duration_seconds=_seconds(item.get("duration")),
            distance_meters=item.get("distanceMeters"),
        )
