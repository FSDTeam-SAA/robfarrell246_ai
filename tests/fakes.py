"""In-memory fakes for every provider boundary; no network access belongs here."""

from collections.abc import Callable
from typing import Any

from src.core.usage_collector import UsageRecord, record_usage
from src.integrations.base import (
    DemographicsProvider,
    GeocodingProvider,
    POIProvider,
    RoutingProvider,
)
from src.llm.base import (
    ImageEditRequest,
    ImageEditResult,
    ImageProvider,
    LLMProvider,
    LLMRequest,
    LLMResponse,
)
from src.models.geo_model import (
    DemographicsResult,
    DemographicStats,
    GeocodeResult,
    GeoPoint,
    PlaceResult,
    RouteResult,
)
from src.models.image_model import ImageBlob

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32

Responder = Callable[[LLMRequest], dict[str, Any] | Exception]


class FakeLLM(LLMProvider):
    """Returns queued responses (dicts or exceptions) and records every request."""

    name = "fake_llm"

    def __init__(self, responses: list[dict[str, Any] | Exception] | Responder | None = None):
        self.responses = responses if responses is not None else []
        self.requests: list[LLMRequest] = []

    @property
    def is_configured(self) -> bool:
        return True

    async def generate_json(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        record_usage(
            UsageRecord(
                provider=self.name,
                operation=request.operation,
                model="fake",
                input_tokens=10,
                output_tokens=5,
            )
        )
        item = self.responses(request) if callable(self.responses) else self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return LLMResponse(data=item, model="fake")


class FakeImageProvider(ImageProvider):
    """Returns one PNG per requested variation."""

    name = "fake_image"

    def __init__(self) -> None:
        self.requests: list[ImageEditRequest] = []

    @property
    def is_configured(self) -> bool:
        return True

    async def edit_image(self, request: ImageEditRequest) -> ImageEditResult:
        self.requests.append(request)
        return ImageEditResult(
            images=[ImageBlob(data=PNG_BYTES, mime_type="image/png")] * request.variations,
            model="fake",
        )


class FakeGeocoder(GeocodingProvider):
    name = "fake_geocoder"

    def __init__(self, result: GeocodeResult | None = None) -> None:
        self.result = result or GeocodeResult(
            location=GeoPoint(lat=33.75, lng=-84.39),
            formatted_address="100 Main St, Atlanta, GA 30303, USA",
            state_code="GA",
            county_name="Fulton County",
        )

    @property
    def is_configured(self) -> bool:
        return True

    async def geocode(self, address: str) -> GeocodeResult:
        return self.result

    async def reverse_geocode(self, point: GeoPoint) -> GeocodeResult:
        return self.result


class FakePOI(POIProvider):
    name = "fake_poi"

    def __init__(self, places: list[PlaceResult] | None = None) -> None:
        self.places = places or []
        self.calls: list[tuple[list[str], float]] = []

    @property
    def is_configured(self) -> bool:
        return True

    async def search_nearby(
        self, center: GeoPoint, place_types: list[str], radius_meters: float, max_results: int
    ) -> list[PlaceResult]:
        self.calls.append((place_types, radius_meters))
        return self.places[:max_results]


class FakeRouting(RoutingProvider):
    name = "fake_routing"

    @property
    def is_configured(self) -> bool:
        return True

    async def drive_times(
        self, origin: GeoPoint, destinations: list[GeoPoint]
    ) -> list[RouteResult]:
        return [
            RouteResult(
                destination_index=i, duration_seconds=300 + 60 * i, distance_meters=1000 * (i + 1)
            )
            for i in range(len(destinations))
        ]


class FakeDemographics(DemographicsProvider):
    name = "fake_demographics"

    @property
    def is_configured(self) -> bool:
        return True

    async def demographics(self, point: GeoPoint) -> DemographicsResult:
        stats = DemographicStats(
            total_population=5200,
            median_household_income=72000,
            median_age=34.5,
            households=2100,
            per_capita_income=38000,
        )
        return DemographicsResult(
            state_fips="13",
            county_fips="121",
            tract_fips="001100",
            tract_geoid="13121001100",
            acs_year=2024,
            tract=stats,
            county=stats,
        )


class FakeBackend:
    """Stands in for BackendClient."""

    def __init__(self, projects: dict[str, dict[str, Any]] | None = None) -> None:
        self.projects = projects or {}

    @property
    def is_configured(self) -> bool:
        return True

    async def get_project(self, project_id: str) -> dict[str, Any]:
        from src.core.exceptions import NotFoundError

        if project_id not in self.projects:
            raise NotFoundError("Referenced backend resource was not found.")
        return self.projects[project_id]
