"""US Census Geocoder + ACS 5-year adapter; demographic scoring does not belong here."""

import asyncio
import time
from typing import Any

from src.core.exceptions import NotFoundError, ProviderError, ProviderNotConfiguredError
from src.core.usage_collector import UsageStatus, record_call
from src.integrations.base import DemographicsProvider
from src.integrations.clients.http_client import HttpClient
from src.models.geo_model import DemographicsResult, DemographicStats, GeoPoint
from src.utils.ttl_cache import TTLCache

GEOCODER_URL = "https://geocoding.geo.census.gov/geocoder/geographies/coordinates"
ACS_URL = "https://api.census.gov/data/{year}/acs/acs5"
TRACT_LAYER = "Census Tracts"
INTEGER_FIELDS = {"total_population", "households"}
CACHE_TTL_SECONDS = 24 * 3600


def _number(raw: Any, field: str) -> float | int | None:
    """Convert an ACS string value; negative values are Census annotation sentinels."""
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    if value < 0:
        return None
    return int(value) if field in INTEGER_FIELDS else value


class CensusDemographicsProvider(DemographicsProvider):
    """Coordinate -> tract FIPS (Census Geocoder, no key) -> ACS tract + county estimates."""

    name = "census"

    def __init__(
        self,
        http: HttpClient,
        *,
        api_key: str,
        acs_year: int,
        benchmark: str,
        vintage: str,
        acs_variables: dict[str, str],
    ) -> None:
        self._http = http
        self._api_key = api_key
        self._acs_year = acs_year
        self._benchmark = benchmark
        self._vintage = vintage
        self._acs_variables = acs_variables
        self._cache: TTLCache[DemographicsResult] = TTLCache(CACHE_TTL_SECONDS)

    @property
    def is_configured(self) -> bool:
        """The public Census Geocoder is always available; ACS is checked per query."""
        return True

    @property
    def acs_is_configured(self) -> bool:
        """Return whether protected ACS data calls can be made."""
        return bool(self._api_key)

    async def demographics(self, point: GeoPoint) -> DemographicsResult:
        if not self.is_configured:
            raise ProviderNotConfiguredError("CENSUS_API_KEY is not set.")
        key = (round(point.lat, 5), round(point.lng, 5), self._acs_year)
        cached = self._cache.get(key)
        if cached is not None:
            record_call(self.name, "acs", time.perf_counter(), status="cached")
            return cached
        state, county, tract, geoid = await self._tract(point)
        tract_stats, county_stats = await asyncio.gather(
            self._acs(
                [("for", f"tract:{tract}"), ("in", f"state:{state}"), ("in", f"county:{county}")]
            ),
            self._acs([("for", f"county:{county}"), ("in", f"state:{state}")]),
        )
        result = DemographicsResult(
            state_fips=state,
            county_fips=county,
            tract_fips=tract,
            tract_geoid=geoid,
            acs_year=self._acs_year,
            tract=tract_stats,
            county=county_stats,
        )
        self._cache.set(key, result)
        return result

    async def _tract(self, point: GeoPoint) -> tuple[str, str, str, str]:
        params = {
            "x": str(point.lng),
            "y": str(point.lat),
            "benchmark": self._benchmark,
            "vintage": self._vintage,
            "layers": TRACT_LAYER,
            "format": "json",
        }
        started = time.perf_counter()
        status: UsageStatus = "error"
        try:
            response = await self._http.request(
                "GET", GEOCODER_URL, service=self.name, params=params
            )
            body = response.json()
            status = "ok"
        finally:
            record_call(self.name, "geocode", started, status=status)
        tracts = body.get("result", {}).get("geographies", {}).get(TRACT_LAYER, [])
        if not tracts:
            raise NotFoundError("No census tract found for this location (US addresses only).")
        first = tracts[0]
        return first["STATE"], first["COUNTY"], first["TRACT"], first["GEOID"]

    async def _acs(self, geography: list[tuple[str, str]]) -> DemographicStats:
        if not self.acs_is_configured:
            raise ProviderNotConfiguredError("CENSUS_API_KEY is not set for Census ACS.")
        params = [("get", ",".join(self._acs_variables)), *geography, ("key", self._api_key)]
        started = time.perf_counter()
        status: UsageStatus = "error"
        try:
            response = await self._http.request(
                "GET", ACS_URL.format(year=self._acs_year), service=self.name, params=params
            )
            rows = response.json()
            status = "ok"
        finally:
            record_call(self.name, "acs", started, status=status)
        if isinstance(rows, dict) and rows.get("error"):
            raise ProviderError(
                f"Census ACS rejected the request: {rows['error']}",
                provider=self.name,
                retryable=False,
            )
        if not isinstance(rows, list) or len(rows) < 2:
            raise ProviderError("ACS returned no rows.", provider=self.name, retryable=False)
        header, values = rows[0], rows[1]
        raw = dict(zip(header, values, strict=False))
        return DemographicStats.model_validate(
            {field: _number(raw.get(var), field) for var, field in self._acs_variables.items()}
        )
