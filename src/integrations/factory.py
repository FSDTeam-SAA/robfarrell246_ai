"""Build configured integration providers and clients; HTTP parsing does not belong here."""

from urllib.parse import urlsplit

import httpx

from src.core.config import Settings
from src.core.pricing import PricingTable
from src.integrations.base import (
    DemographicsProvider,
    GeocodingProvider,
    POIProvider,
    RoutingProvider,
)
from src.integrations.clients.backend_client import BackendClient
from src.integrations.clients.callback_client import CallbackClient
from src.integrations.clients.http_client import HttpClient
from src.integrations.clients.presigned_url_client import PresignedUrlClient
from src.integrations.providers.census_demographics_provider import CensusDemographicsProvider
from src.integrations.providers.google_geocoding_provider import GoogleGeocodingProvider
from src.integrations.providers.google_places_provider import GooglePlacesProvider
from src.integrations.providers.google_routes_provider import GoogleRoutesProvider


def build_http_client(settings: Settings) -> HttpClient:
    """Create the shared outbound HTTP client (redirects disabled to keep URL allowlists honest)."""
    client = httpx.AsyncClient(
        timeout=httpx.Timeout(settings.http_timeout_seconds),
        follow_redirects=False,
        headers={"User-Agent": f"{settings.app_name}/{settings.app_version}"},
    )
    return HttpClient(client, max_attempts=settings.http_max_attempts)


def build_geocoding_provider(
    settings: Settings, http: HttpClient, pricing: PricingTable
) -> GeocodingProvider:
    return GoogleGeocodingProvider(
        http,
        api_key=settings.google_api_key.get_secret_value(),
        cache_ttl_seconds=settings.geocode_cache_ttl_seconds,
        pricing=pricing,
    )


def build_poi_provider(settings: Settings, http: HttpClient, pricing: PricingTable) -> POIProvider:
    return GooglePlacesProvider(
        http,
        api_key=settings.google_api_key.get_secret_value(),
        cache_ttl_seconds=settings.places_cache_ttl_seconds,
        pricing=pricing,
    )


def build_routing_provider(
    settings: Settings, http: HttpClient, pricing: PricingTable
) -> RoutingProvider:
    return GoogleRoutesProvider(
        http, api_key=settings.google_api_key.get_secret_value(), pricing=pricing
    )


def build_demographics_provider(settings: Settings, http: HttpClient) -> DemographicsProvider:
    return CensusDemographicsProvider(
        http,
        api_key=settings.census_api_key.get_secret_value(),
        acs_year=settings.census_acs_year,
        benchmark=settings.census_geocoder_benchmark,
        vintage=settings.census_geocoder_vintage,
        acs_variables=settings.census_acs_variables(),
    )


def build_backend_client(settings: Settings, http: HttpClient) -> BackendClient:
    return BackendClient(
        http,
        base_url=settings.backend_api_url,
        token=settings.backend_api_token.get_secret_value(),
        project_path=settings.backend_project_path,
        property_analyses_path=settings.backend_property_analyses_path,
        property_analysis_path=settings.backend_property_analysis_path,
    )


def build_presigned_url_client(settings: Settings, http: HttpClient) -> PresignedUrlClient:
    return PresignedUrlClient(
        http,
        allowed_hosts=settings.ai_fetch_allowed_hosts,
        allow_http=settings.allow_insecure_urls,
        max_bytes=settings.image_max_bytes,
    )


def callback_allowed_hosts(settings: Settings) -> list[str]:
    """Explicit allowlist, else only the backend's own host."""
    if settings.ai_callback_allowed_hosts:
        return settings.ai_callback_allowed_hosts
    host = urlsplit(settings.backend_api_url).hostname
    return [host] if host else []


def build_callback_client(settings: Settings, http: HttpClient) -> CallbackClient:
    return CallbackClient(
        http,
        secret=settings.ai_callback_signing_secret.get_secret_value(),
        allowed_hosts=callback_allowed_hosts(settings),
        allow_http=settings.allow_insecure_urls,
        max_attempts=settings.callback_max_attempts,
    )
