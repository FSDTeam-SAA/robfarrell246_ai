"""Distance between coordinates; provider calls do not belong here."""

from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_MILES = 3958.8


def miles_between(lat_a: float, lng_a: float, lat_b: float, lng_b: float) -> float:
    """Return the straight-line distance between two points in miles."""
    half_chord = (
        sin(radians(lat_b - lat_a) / 2) ** 2
        + cos(radians(lat_a)) * cos(radians(lat_b)) * sin(radians(lng_b - lng_a) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(half_chord))
