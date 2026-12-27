"""In-memory fakes for every provider boundary; no network access belongs here."""

from collections.abc import Callable, Sequence
from typing import Any

from src.core.usage_collector import UsageRecord, record_usage
from src.integrations.base import (
    DemographicsProvider,
    GeocodingProvider,
    POIProvider,
    RoutingProvider,
)
from src.integrations.clients.backend_client import BackendPage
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
        self,
        center: GeoPoint,
        place_types: list[str],
        radius_meters: float,
        max_results: int,
        excluded_types: Sequence[str] = (),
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
    """Stands in for BackendClient; property analyses are served in pages of `page_size`."""

    def __init__(
        self,
        projects: dict[str, dict[str, Any]] | None = None,
        property_analyses: list[dict[str, Any]] | None = None,
        page_size: int = 100,
    ) -> None:
        self.projects = projects or {}
        self.property_analyses = property_analyses or []
        self.page_size = page_size
        self.pages_requested: list[int] = []

    @property
    def is_configured(self) -> bool:
        return True

    @property
    def has_base_url(self) -> bool:
        return True

    async def list_property_analyses(self, *, page: int, limit: int) -> BackendPage:
        self.pages_requested.append(page)
        size = min(limit, self.page_size)
        start = (page - 1) * size
        total = len(self.property_analyses)
        return BackendPage(
            items=self.property_analyses[start : start + size],
            page=page,
            total_pages=max(1, -(-total // size)),
            total=total,
        )

    async def get_property_analysis(self, analysis_id: str) -> dict[str, Any]:
        from src.core.exceptions import NotFoundError

        for item in self.property_analyses:
            if item["_id"] == analysis_id:
                return item
        raise NotFoundError("Referenced backend resource was not found.")

    async def get_project(self, project_id: str) -> dict[str, Any]:
        from src.core.exceptions import NotFoundError

        if project_id not in self.projects:
            raise NotFoundError("Referenced backend resource was not found.")
        return self.projects[project_id]


def property_analysis(
    analysis_id: str = "6adae5831332136ef3506aac", **changes: Any
) -> dict[str, Any]:
    """A backend property analysis shaped like `GET /property-analyses/{id}` `data`.

    `changes` deep-merges into the sample, e.g. ``lease_terms={"asking_base_rent": 40}``.
    """
    from src.utils.dict_utils import deep_merge

    sample: dict[str, Any] = {
        "_id": analysis_id,
        "user": {
            "_id": "6ab76004a655e3bb8a976184",
            "name": "LANDLORD",
            "email": "landlord@example.com",
            "role": "LANDLORD",
        },
        "status": "completed",
        "property": {
            "address": "1015 S Congress Ave",
            "suite_name": "South Congress Retail Gallery",
            "state_county": "Texas / Travis County",
            "property_type": "vacant_space",
            "square_footage_sf": 3430,
            "previous_tenant": None,
            "previous_use": "Retail",
        },
        "space_condition": {
            "current_condition": "warm_shell",
            "ceiling_height_ft": 14,
            "parking_availability": "adequate",
            "signage_availability": "pole_sign",
            "zoning_permitted_use": "commercial",
        },
        "systems": {
            "plumbing": {
                "condition": "repairs_needed",
                "work_needed": ["repair_fixtures", "add_sinks"],
                "requires_additional_plumbing": "no",
            },
            "hvac": {
                "responsibility": "landlord",
                "condition": "functional_additional_capacity",
                "existing_units": 2,
                "additional_capacity_required": "yes",
                "work_needed": ["increase_hvac_capacity"],
            },
            "electrical": {
                "responsibility": "landlord",
                "existing_service": "200_amp",
                "condition": "functional_additional_capacity",
                "work_needed": ["add_outlets_circuits"],
                "preferred_upgrade": "400_amp",
            },
            "fire_protection": {
                "responsibility": "landlord",
                "condition": "functional_additional_capacity",
                "sprinkler_status": "fully_sprinklered",
                "work_needed": ["upgrade_fire_alarms"],
            },
            "gas": {
                "condition": "available_repairs_inspection",
                "work_needed": ["repair_existing_gas_service"],
                "requires_natural_gas": "no",
            },
        },
        "lease_terms": {
            "asking_base_rent": 30,
            "rent_calculation_unit": "per_sf_year",
            "lease_type": "nnn",
            "tenant_improvement_level": "allowance",
            "landlord_work_contribution": 25000,
            "rentable_square_footage": 3430,
            "desired_lease_term": "5-10_years",
            "preferred_categories": ["restaurants", "fitness", "medical_wellness"],
            "excluded_categories": ["nightlife"],
            "landlord_notes": "Prefer established tenants.",
        },
        "analysis_preferences": {
            "opening_timeline": "3-6_months",
            "preferred_tenant_quality": "institutional_corporate_tenants",
            "business_categories": "High-quality service businesses",
            "ai_instructions": "Prioritize low renovation requirements.",
        },
        "createdAt": "2026-10-23T04:41:39.437Z",
        "updatedAt": "2026-10-23T04:41:39.437Z",
        "__v": 0,
    }
    return deep_merge(sample, changes)
