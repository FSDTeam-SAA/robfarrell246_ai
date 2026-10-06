"""Normalized geocoding, POI, routing and demographics data; HTTP contracts do not belong here."""

from pydantic import BaseModel, Field


class GeoPoint(BaseModel):
    """A WGS84 coordinate."""

    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)


class GeocodeResult(BaseModel):
    """A resolved address."""

    location: GeoPoint
    formatted_address: str
    place_id: str | None = None
    state_code: str | None = None
    county_name: str | None = None
    postal_code: str | None = None


class PlaceResult(BaseModel):
    """One nearby place. Only place_id may be persisted indefinitely under Google terms."""

    place_id: str
    name: str | None = None
    location: GeoPoint
    primary_type: str | None = None
    types: list[str] = []


class RouteResult(BaseModel):
    """Drive time and distance from one origin to one destination."""

    destination_index: int
    duration_seconds: int | None = None
    distance_meters: int | None = None
    ok: bool = True


class DemographicStats(BaseModel):
    """ACS 5-year estimates for one geography; None means suppressed or unavailable."""

    total_population: int | None = None
    median_household_income: float | None = None
    median_age: float | None = None
    households: int | None = None
    per_capita_income: float | None = None


class DemographicsResult(BaseModel):
    """Tract and county demographics for a coordinate."""

    state_fips: str
    county_fips: str
    tract_fips: str
    tract_geoid: str
    acs_year: int
    tract: DemographicStats
    county: DemographicStats
