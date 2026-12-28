# Puts everything together: routes, checkpoints, weather, risk and the recommendation.

from . import risk, weather
from .geo import thin_out, value_between
from .routing import find_routes

ROUTE_NAMES = ["A", "B", "C"]


def plan_trip(origin, destination, depart, load_lb, interval, answers=None):
    """depart is a unix timestamp, interval is the miles between checkpoints, answers is for weather.py."""
    found_routes, engine = find_routes(origin, destination, load_lb)

    routes = []
    all_checkpoints = []
    for i in range(len(found_routes)):
        found = found_routes[i]
        checkpoints = make_checkpoints(found, depart, interval)
        all_checkpoints.extend(checkpoints)
        routes.append(
            {
                "id": ROUTE_NAMES[i],
                "distance_mi": found["miles"][-1],
                "duration_s": found["seconds"][-1],
                "checkpoints": checkpoints,
            }
        )

    # The weather for all routes is requested together, that is much faster.
    add_weather_and_risk(all_checkpoints, depart, load_lb, answers)

    for route in routes:
        summary = risk.summarize(route["checkpoints"])
        route["miles_by_level"] = summary["miles_by_level"]
        route["average_risk"] = summary["average_risk"]

    routes.sort(key=risk.ranking_key)
    best = routes[0]
    return {
        "engine": engine,
        "routes": routes,
        "recommendation": {
            "route_id": best["id"],
            "can_travel": round(best["miles_by_level"][risk.NO_TRAVEL]) == 0,
            "reason": risk.explain(routes),
        },
    }


def add_weather_and_risk(checkpoints, depart, load_lb, answers):
    points = []
    last_eta = depart
    for checkpoint in checkpoints:
        points.append((checkpoint["lat"], checkpoint["lon"]))
        last_eta = max(last_eta, checkpoint["eta"])

    forecasts = weather.get_forecasts(points, depart, last_eta, answers)

    for i in range(len(checkpoints)):
        checkpoint = checkpoints[i]
        # The weather when the truck gets there, not the weather now.
        checkpoint["weather"] = weather.weather_at(forecasts[i], checkpoint["eta"])
        level, cause = risk.assess(checkpoint["weather"], load_lb)
        checkpoint["level"] = level
        checkpoint["cause"] = cause


def make_checkpoints(route, depart, interval):
    """Make a checkpoint every 10, 25 or 50 miles, plus one at the destination.

    Each checkpoint covers the road from halfway to the one before it
    until halfway to the one after it.
    """
    total_miles = route["miles"][-1]

    checkpoint_miles = []
    mile = 0
    while mile < total_miles:
        checkpoint_miles.append(mile)
        mile += interval
    checkpoint_miles.append(total_miles)

    checkpoints = []
    last = len(checkpoint_miles) - 1
    index = 0  # where we are in the list of points, so we never search from the start again
    for i in range(len(checkpoint_miles)):
        mile = checkpoint_miles[i]

        start_mile = 0
        if i > 0:
            start_mile = (checkpoint_miles[i - 1] + mile) / 2
        end_mile = total_miles
        if i < last:
            end_mile = (mile + checkpoint_miles[i + 1]) / 2

        start_index = find_index(route, start_mile, index)
        middle_index = find_index(route, mile, start_index)
        end_index = find_index(route, end_mile, middle_index)
        index = end_index

        start = get_position(route, start_mile, start_index)
        middle = get_position(route, mile, middle_index)
        end = get_position(route, end_mile, end_index)

        # The piece of road that gets this checkpoint's colour on the map.
        line = [(start["lat"], start["lon"])]
        line.extend(route["points"][start_index + 1 : end_index + 1])
        line.append((end["lat"], end["lon"]))

        # Long routes need less detail.
        map_line = []
        for lat, lon in thin_out(line, total_miles / 10000):
            map_line.append([round(lon, 5), round(lat, 5)])

        checkpoints.append(
            {
                "mile": mile,
                "lat": middle["lat"],
                "lon": middle["lon"],
                "eta": depart + middle["seconds"],
                "miles_covered": end_mile - start_mile,
                "line": map_line,
            }
        )
    return checkpoints


def find_index(route, mile, index):
    """Move forward until the mile is between points[index] and points[index + 1]."""
    miles = route["miles"]
    while index < len(miles) - 2 and miles[index + 1] <= mile:
        index += 1
    return index


def get_position(route, mile, index):
    """Where the truck is at this mile, and how many seconds it took to get there."""
    miles_before = route["miles"][index]
    miles_after = route["miles"][index + 1]
    fraction = 0
    if miles_after > miles_before:
        fraction = (mile - miles_before) / (miles_after - miles_before)

    lat1, lon1 = route["points"][index]
    lat2, lon2 = route["points"][index + 1]
    return {
        "lat": value_between(lat1, lat2, fraction),
        "lon": value_between(lon1, lon2, fraction),
        "seconds": value_between(route["seconds"][index], route["seconds"][index + 1], fraction),
    }
