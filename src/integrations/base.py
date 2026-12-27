"""Provider-neutral geo and demographics contracts; concrete HTTP calls belong in providers/."""

from abc import ABC, abstractmethod
from collections.abc import Sequence

from src.models.geo_model import (
    DemographicsResult,
    GeocodeResult,
    GeoPoint,
    PlaceResult,
    RouteResult,
)


class _Configurable(ABC):
    name: str

    @property
    @abstractmethod
    def is_configured(self) -> bool:
        """Return whether required credentials are present."""


class GeocodingProvider(_Configurable):
    """Address <-> coordinate resolution."""

    @abstractmethod
    async def geocode(self, address: str) -> GeocodeResult:
        """Resolve a street address."""

    @abstractmethod
    async def reverse_geocode(self, point: GeoPoint) -> GeocodeResult:
        """Resolve a coordinate to an address (used to find the state)."""


class POIProvider(_Configurable):
    """Nearby points of interest (competitors)."""

    @abstractmethod
    async def search_nearby(
        self,
        center: GeoPoint,
        place_types: list[str],
        radius_meters: float,
        max_results: int,
        excluded_types: Sequence[str] = (),
    ) -> list[PlaceResult]:
        """Return up to `max_results` places of the given types, nearest first."""


class RoutingProvider(_Configurable):
    """Drive time and distance."""

    @abstractmethod
    async def drive_times(
        self, origin: GeoPoint, destinations: list[GeoPoint]
    ) -> list[RouteResult]:
        """Return one result per destination, in destination order."""


class DemographicsProvider(_Configurable):
    """Census demographics for a coordinate."""

    @abstractmethod
    async def demographics(self, point: GeoPoint) -> DemographicsResult:
        """Return tract and county ACS estimates for the tract containing `point`."""
