# The three API endpoints. They check the input, call the right function and return JSON.

import json
import time
from datetime import datetime

from django.http import JsonResponse

from .geo import distance
from .heatmap import build_heatmap
from .http import UpstreamError, fetch_json
from .planner import plan_trip

MAX_LOAD_LB = 80000
MAX_DAYS_AHEAD = 10  # forecasts go 16 days ahead, but the drive takes time too
NORTH_AMERICA = "-168,14,-52,72"


class InvalidInput(Exception):
    """The user sent something wrong. The message is shown to them."""


def geocode(request):
    """Search for a place by name, e.g. /api/geocode?q=dallas"""
    if request.method != "GET":
        return JsonResponse({"error": "Only GET is allowed here."}, status=405)

    query = request.GET.get("q", "").strip()
    if len(query) < 2:
        return JsonResponse({"places": []})

    params = {"q": query[:200], "limit": 6, "lang": "en", "bbox": NORTH_AMERICA}
    try:
        data = fetch_json("place search", "https://photon.komoot.io/api/", params=params, cache_seconds=86400)
    except UpstreamError as error:
        return JsonResponse({"error": str(error)}, status=502)

    places = []
    used_labels = []
    for feature in data["features"]:
        label = make_label(feature["properties"])
        if label in used_labels:
            continue
        used_labels.append(label)
        lon, lat = feature["geometry"]["coordinates"]
        places.append({"label": label, "lat": lat, "lon": lon})
    return JsonResponse({"places": places})


def plan(request):
    """Compare the routes for a trip and recommend one."""
    if request.method != "POST":
        return JsonResponse({"error": "Only POST is allowed here."}, status=405)

    try:
        data = read_body(request)
        origin = read_point(data.get("origin"))
        destination = read_point(data.get("destination"))
        depart = read_depart(data)
        load_lb = read_load(data)
        interval = data.get("interval")

        if distance(origin, destination) < 1:
            raise InvalidInput("Origin and destination are the same place.")
        if interval not in [10, 25, 50]:
            raise InvalidInput("Checkpoint spacing must be 10, 25 or 50 miles.")

        result = plan_trip(origin, destination, depart, load_lb, interval)
    except InvalidInput as error:
        return JsonResponse({"error": str(error)}, status=400)
    except UpstreamError as error:
        return JsonResponse({"error": str(error)}, status=502)
    return JsonResponse(result)


def heatmap(request):
    """Get the weather around the routes for the next 48 hours."""
    if request.method != "POST":
        return JsonResponse({"error": "Only POST is allowed here."}, status=405)

    try:
        data = read_body(request)
        paths = read_paths(data.get("paths"))
        depart = read_depart(data)
        load_lb = read_load(data)
        result = build_heatmap(paths, depart, load_lb)
    except InvalidInput as error:
        return JsonResponse({"error": str(error)}, status=400)
    except UpstreamError as error:
        return JsonResponse({"error": str(error)}, status=502)
    return JsonResponse(result)


def make_label(info):
    """Build a name like "Dallas, Texas, US" and leave out empty or repeated parts."""
    street = info.get("street")
    if street and info.get("housenumber"):
        street = info["housenumber"] + " " + street

    parts = []
    for part in [info.get("name"), street, info.get("city"), info.get("state"), info.get("countrycode")]:
        if part and part not in parts:
            parts.append(part)
    return ", ".join(parts)


# ---- Checking the input ----


def read_body(request):
    try:
        data = json.loads(request.body)
    except ValueError:
        raise InvalidInput("The request is not valid JSON.")
    if not isinstance(data, dict):
        raise InvalidInput("The request must be a JSON object.")
    return data


def is_number_between(value, low, high):
    # In Python True counts as a number, so it has to be checked separately.
    if isinstance(value, bool):
        return False
    if not isinstance(value, (int, float)):
        return False
    return low <= value <= high


def read_point(value):
    if not isinstance(value, list) or len(value) != 2:
        raise InvalidInput("Choose a valid origin and destination.")
    lat, lon = value
    if not is_number_between(lat, -85, 85) or not is_number_between(lon, -180, 180):
        raise InvalidInput("Choose a valid origin and destination.")
    return lat, lon


def read_paths(value):
    if not isinstance(value, list) or len(value) < 1 or len(value) > 3:
        raise InvalidInput("Send one to three routes.")

    paths = []
    for path in value:
        if not isinstance(path, list) or len(path) < 2 or len(path) > 1000:
            raise InvalidInput("Each route needs 2 to 1000 points.")
        points = []
        for point in path:
            points.append(read_point(point))
        paths.append(points)
    return paths


def read_load(data):
    load_lb = data.get("load_lb")
    if not is_number_between(load_lb, 0, MAX_LOAD_LB):
        raise InvalidInput(f"Load must be between 0 and {MAX_LOAD_LB:,} lb.")
    return load_lb


def read_depart(data):
    """Return the departure time as a unix timestamp (seconds since 1970)."""
    try:
        depart = datetime.fromisoformat(data.get("depart"))
    except (TypeError, ValueError):
        raise InvalidInput("Enter a departure date and time.")
    if depart.tzinfo is None:
        raise InvalidInput("The departure time needs a time zone.")

    timestamp = depart.timestamp()
    hours_ahead = (timestamp - time.time()) / 3600
    if hours_ahead < -1:
        raise InvalidInput("Departure is in the past.")
    if hours_ahead > MAX_DAYS_AHEAD * 24:
        raise InvalidInput(f"Forecasts only support departures within {MAX_DAYS_AHEAD} days.")
    return timestamp
