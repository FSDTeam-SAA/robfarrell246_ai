"""Validate outbound URLs against scheme and host allowlists; fetching does not belong here."""

from urllib.parse import urlsplit

from src.core.exceptions import UnsafeUrlError


def host_matches(host: str, allowed: str) -> bool:
    """Match an exact host, or any subdomain when the pattern starts with a dot."""
    host, allowed = host.lower(), allowed.lower()
    if allowed.startswith("."):
        return host.endswith(allowed) or host == allowed[1:]
    return host == allowed


def ensure_safe_url(url: str, allowed_hosts: list[str], *, allow_http: bool = False) -> str:
    """Return `url` if its scheme and host are allowed, else raise UnsafeUrlError.

    An empty allowlist accepts any host; production deployments should always set one.
    """
    parts = urlsplit(url)
    schemes = {"https", "http"} if allow_http else {"https"}
    if parts.scheme not in schemes or not parts.hostname:
        raise UnsafeUrlError("URL must be an absolute https URL.")
    if allowed_hosts and not any(host_matches(parts.hostname, a) for a in allowed_hosts):
        raise UnsafeUrlError(f"URL host '{parts.hostname}' is not in the allowlist.")
    return url
