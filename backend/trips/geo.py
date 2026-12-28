# Helper functions for distances and positions.
# A point is always (latitude, longitude) and distances are in miles.

from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_MILES = 3958.8


def distance(point_a, point_b):
    """Straight-line distance between two points, using the haversine formula."""
    lat1 = radians(point_a[0])
    lon1 = radians(point_a[1])
    lat2 = radians(point_b[0])
    lon2 = radians(point_b[1])

    a = sin((lat2 - lat1) / 2) ** 2
    b = cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(a + b))


def value_between(start, end, fraction):
    """fraction 0 gives start, 1 gives end, 0.5 gives the middle."""
    return start + (end - start) * fraction


def thin_out(points, min_gap):
    """Drop points that are too close together, so we send less data to the browser."""
    kept = [points[0]]
    for point in points[1:-1]:
        if distance(kept[-1], point) >= min_gap:
            kept.append(point)
    kept.append(points[-1])
    return kept
