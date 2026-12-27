"""Verify Google Geocoding/Places/Routes and Census adapters against mocked HTTP (respx)."""

import json
from collections.abc import AsyncIterator

import httpx
import pytest
import respx

from src.core.config import PROJECT_ROOT
from src.core.exceptions import NotFoundError, ProviderError, ProviderNotConfiguredError
from src.core.pricing import load_pricing
from src.core.usage_collector import usage_scope
from src.integrations.clients.http_client import HttpClient
from src.integrations.providers.census_demographics_provider import (
    ACS_URL,
    FCC_AREA_URL,
    GEOCODER_URL,
    CensusDemographicsProvider,
)
from src.integrations.providers.google_geocoding_provider import (
    GEOCODE_URL,
    GoogleGeocodingProvider,
)
from src.integrations.providers.google_places_provider import NEARBY_URL, GooglePlacesProvider
from src.integrations.providers.google_routes_provider import MATRIX_URL, GoogleRoutesProvider
from src.models.geo_model import GeoPoint

PRICING = load_pricing(PROJECT_ROOT / "configs" / "visionitforme" / "provider_pricing.yaml")
CENTER = GeoPoint(lat=33.7490, lng=-84.3880)
ACS_VARIABLES = {
    "B01003_001E": "total_population",
    "B19013_001E": "median_household_income",
    "B01002_001E": "median_age",
    "B11001_001E": "households",
    "B19301_001E": "per_capita_income",
}

GEOCODE_OK = {
    "status": "OK",
    "results": [
        {
            "formatted_address": "100 Peachtree St NW, Atlanta, GA 30303, USA",
            "place_id": "ChIJabc",
            "geometry": {"location": {"lat": 33.7490, "lng": -84.3880}},
            "address_components": [
                {
                    "long_name": "Georgia",
                    "short_name": "GA",
                    "types": ["administrative_area_level_1"],
                },
                {
                    "long_name": "Fulton County",
                    "short_name": "Fulton",
                    "types": ["administrative_area_level_2"],
                },
                {"long_name": "30303", "short_name": "30303", "types": ["postal_code"]},
            ],
        }
    ],
}


@pytest.fixture
async def http() -> AsyncIterator[HttpClient]:
    client = HttpClient(httpx.AsyncClient(), max_attempts=2)
    yield client
    await client.aclose()


@pytest.fixture(autouse=True)
def no_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("src.utils.retry.backoff_delay", lambda *a, **k: 0)


@respx.mock
async def test_geocode_parses_and_caches(http: HttpClient) -> None:
    route = respx.get(GEOCODE_URL).mock(return_value=httpx.Response(200, json=GEOCODE_OK))
    provider = GoogleGeocodingProvider(http, api_key="k", cache_ttl_seconds=60, pricing=PRICING)
    with usage_scope() as usage:
        first = await provider.geocode("100 Peachtree St, Atlanta")
        second = await provider.geocode("  100 peachtree st,   atlanta ")
    assert first == second
    assert first.state_code == "GA" and first.county_name == "Fulton County"
    assert route.call_count == 1
    assert route.calls[0].request.url.params["key"] == "k"
    assert [u.status for u in usage] == ["ok", "cached"]
    assert usage[0].est_cost_usd == 0.005 and usage[1].est_cost_usd == 0.0


@respx.mock
async def test_geocode_zero_results_is_not_found(http: HttpClient) -> None:
    respx.get(GEOCODE_URL).mock(
        return_value=httpx.Response(200, json={"status": "ZERO_RESULTS", "results": []})
    )
    provider = GoogleGeocodingProvider(http, api_key="k", cache_ttl_seconds=60, pricing=PRICING)
    with pytest.raises(NotFoundError):
        await provider.geocode("nowhere")


@respx.mock
async def test_geocode_retries_5xx_then_raises(http: HttpClient) -> None:
    route = respx.get(GEOCODE_URL).mock(return_value=httpx.Response(503))
    provider = GoogleGeocodingProvider(
        http, api_key="secret-key", cache_ttl_seconds=60, pricing=PRICING
    )
    with pytest.raises(ProviderError) as info:
        await provider.geocode("x")
    assert route.call_count == 2
    assert "secret-key" not in info.value.message


async def test_geocode_requires_key(http: HttpClient) -> None:
    provider = GoogleGeocodingProvider(http, api_key="", cache_ttl_seconds=60, pricing=PRICING)
    with pytest.raises(ProviderNotConfiguredError):
        await provider.geocode("x")


@respx.mock
async def test_places_nearby_request_and_parse(http: HttpClient) -> None:
    body = {
        "places": [
            {
                "id": "p1",
                "displayName": {"text": "Bean There"},
                "location": {"latitude": 33.75, "longitude": -84.39},
                "primaryType": "coffee_shop",
                "types": ["coffee_shop", "cafe"],
            }
        ]
    }
    route = respx.post(NEARBY_URL).mock(return_value=httpx.Response(200, json=body))
    provider = GooglePlacesProvider(http, api_key="k", cache_ttl_seconds=60, pricing=PRICING)
    places = await provider.search_nearby(CENTER, ["coffee_shop", "cafe"], 804.672, max_results=50)
    assert places[0].place_id == "p1" and places[0].name == "Bean There"
    sent = json.loads(route.calls[0].request.content)
    assert sent["maxResultCount"] == 20 and sent["rankPreference"] == "DISTANCE"
    assert sent["locationRestriction"]["circle"]["radius"] == pytest.approx(804.672)
    headers = route.calls[0].request.headers
    assert headers["X-Goog-Api-Key"] == "k" and "places.id" in headers["X-Goog-FieldMask"]
    await provider.search_nearby(CENTER, ["cafe", "coffee_shop"], 804.672, max_results=50)
    assert route.call_count == 1  # cached, type order irrelevant


@respx.mock
async def test_places_empty_response(http: HttpClient) -> None:
    respx.post(NEARBY_URL).mock(return_value=httpx.Response(200, json={}))
    provider = GooglePlacesProvider(http, api_key="k", cache_ttl_seconds=0, pricing=PRICING)
    assert await provider.search_nearby(CENTER, ["laundry"], 1000, 5) == []


@respx.mock
async def test_routes_matrix_parse_in_destination_order(http: HttpClient) -> None:
    elements = [
        {"originIndex": 0, "destinationIndex": 1, "status": {}, "condition": "ROUTE_NOT_FOUND"},
        {
            "originIndex": 0,
            "destinationIndex": 0,
            "status": {},
            "condition": "ROUTE_EXISTS",
            "duration": "412s",
            "distanceMeters": 2210,
        },
    ]
    route = respx.post(MATRIX_URL).mock(return_value=httpx.Response(200, json=elements))
    provider = GoogleRoutesProvider(http, api_key="k", pricing=PRICING)
    with usage_scope() as usage:
        results = await provider.drive_times(
            CENTER, [GeoPoint(lat=33.76, lng=-84.39), GeoPoint(lat=33.8, lng=-84.4)]
        )
    assert results[0].duration_seconds == 412 and results[0].distance_meters == 2210
    assert results[1].ok is False
    assert json.loads(route.calls[0].request.content)["travelMode"] == "DRIVE"
    assert usage[0].est_cost_usd == pytest.approx(0.01)


async def test_routes_no_destinations_makes_no_call(http: HttpClient) -> None:
    provider = GoogleRoutesProvider(http, api_key="", pricing=PRICING)
    assert await provider.drive_times(CENTER, []) == []


@respx.mock
async def test_census_tract_and_acs(http: HttpClient) -> None:
    respx.get(GEOCODER_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "result": {
                    "geographies": {
                        "Census Tracts": [
                            {
                                "STATE": "13",
                                "COUNTY": "121",
                                "TRACT": "001100",
                                "GEOID": "13121001100",
                            }
                        ]
                    }
                }
            },
        )
    )
    header = ["NAME", "B01003_001E", "B19013_001E", "B01002_001E", "B11001_001E", "B19301_001E"]
    tract_row = ["Tract 11", "4210", "-666666666", "31.2", "1980", "41000"]
    county_row = ["Fulton County", "1070000", "86000", "35.5", "440000", "57000"]

    def acs(request: httpx.Request) -> httpx.Response:
        is_tract = request.url.params["for"].startswith("tract:")
        return httpx.Response(200, json=[header, tract_row if is_tract else county_row])

    acs_route = respx.get(ACS_URL.format(year=2024)).mock(side_effect=acs)
    provider = CensusDemographicsProvider(
        http,
        api_key="ck",
        acs_year=2024,
        benchmark="Public_AR_Current",
        vintage="Current_Current",
        acs_variables=ACS_VARIABLES,
    )
    result = await provider.demographics(CENTER)
    assert result.tract_geoid == "13121001100"
    assert result.tract.total_population == 4210
    assert result.tract.median_household_income is None  # Census sentinel
    assert result.county.median_household_income == 86000
    tract_call = next(c for c in acs_route.calls if c.request.url.params["for"].startswith("tract"))
    assert tract_call.request.url.params.get_list("in") == ["state:13", "county:121"]
    assert tract_call.request.url.params["key"] == "ck"


@respx.mock
async def test_census_outside_us_is_not_found(http: HttpClient) -> None:
    respx.get(GEOCODER_URL).mock(
        return_value=httpx.Response(200, json={"result": {"geographies": {"Census Tracts": []}}})
    )
    provider = CensusDemographicsProvider(
        http, api_key="ck", acs_year=2024, benchmark="b", vintage="v", acs_variables=ACS_VARIABLES
    )
    with pytest.raises(NotFoundError):
        await provider.demographics(GeoPoint(lat=51.5, lng=-0.12))


@respx.mock
async def test_census_invalid_key_has_clear_error(http: HttpClient) -> None:
    """Census returns its invalid/unactivated-key message rather than a generic empty response."""
    respx.get(GEOCODER_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "result": {
                    "geographies": {
                        "Census Tracts": [
                            {
                                "STATE": "13",
                                "COUNTY": "121",
                                "TRACT": "001100",
                                "GEOID": "13121001100",
                            }
                        ]
                    }
                }
            },
        )
    )
    respx.get(ACS_URL.format(year=2024)).mock(
        return_value=httpx.Response(200, json={"error": "invalid key"})
    )
    provider = CensusDemographicsProvider(
        http,
        api_key="bad-key",
        acs_year=2024,
        benchmark="Public_AR_Current",
        vintage="Current_Current",
        acs_variables=ACS_VARIABLES,
    )
    with pytest.raises(ProviderError, match="Census ACS rejected the request: invalid key"):
        await provider.demographics(CENTER)


@respx.mock
async def test_census_falls_back_to_fcc_tract_when_geocoder_times_out(http: HttpClient) -> None:
    geocoder = respx.get(GEOCODER_URL).mock(side_effect=httpx.ReadTimeout("slow"))
    respx.get(FCC_AREA_URL).mock(
        return_value=httpx.Response(200, json={"results": [{"block_fips": "484530014013001"}]})
    )
    header = ["NAME", "B01003_001E", "B19013_001E", "B01002_001E", "B11001_001E", "B19301_001E"]
    acs_route = respx.get(ACS_URL.format(year=2024)).mock(
        return_value=httpx.Response(
            200, json=[header, ["x", "5000", "90000", "33", "2500", "50000"]]
        )
    )
    provider = CensusDemographicsProvider(
        http, api_key="ck", acs_year=2024, benchmark="b", vintage="v", acs_variables=ACS_VARIABLES
    )
    result = await provider.demographics(CENTER)
    assert geocoder.call_count == 1  # one short try, no retries, before the fallback
    assert (result.state_fips, result.county_fips, result.tract_fips) == ("48", "453", "001401")
    assert result.tract_geoid == "48453001401"
    assert result.tract.total_population == 5000
    tract_call = next(c for c in acs_route.calls if c.request.url.params["for"].startswith("tract"))
    assert tract_call.request.url.params.get_list("in") == ["state:48", "county:453"]


@respx.mock
async def test_places_leaves_out_excluded_primary_types(http: HttpClient) -> None:
    route = respx.post(NEARBY_URL).mock(return_value=httpx.Response(200, json={}))
    provider = GooglePlacesProvider(http, api_key="k", cache_ttl_seconds=60, pricing=PRICING)
    await provider.search_nearby(CENTER, ["convenience_store"], 1000, 5)
    await provider.search_nearby(CENTER, ["convenience_store"], 1000, 5, ["drugstore"])
    bodies = [json.loads(call.request.content) for call in route.calls]
    assert "excludedPrimaryTypes" not in bodies[0]
    assert bodies[1]["excludedPrimaryTypes"] == ["drugstore"]  # and not served from the cache
