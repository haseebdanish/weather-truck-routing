# Finds three different routes between two places.
#
# Valhalla knows about trucks, so it is tried first. Its free server does not accept
# very long trips, so those use OSRM, which only knows car routes.

from math import cos, radians

from .geo import distance
from .http import UpstreamError, fetch_json

VALHALLA_URL = "https://valhalla1.openstreetmap.de"
OSRM_URL = "https://router.project-osrm.org/route/v1/driving"

VALHALLA_MAX_MILES = 870
NUMBER_OF_ROUTES = 3
METERS_PER_MILE = 1609.344
POUNDS_PER_TONNE = 2204.6
EMPTY_TRUCK_LB = 35000  # truck and trailer without the load

# A route is skipped if it is more than 1.5 times slower than the fastest one,
# more than 80% the same as another one, or drives back over itself for over 6 miles.
MAX_TIMES_SLOWER = 1.5
MAX_SAME_ROAD = 0.8
MAX_REPEATED_MILES = 6

# How far to the side of the trip to look for other roads. 0.12 is 12% of the trip length,
# and a minus means the other side.
SIDE_OFFSETS = [0.12, -0.12, 0.22, -0.22, 0.06, -0.06, 0.32, -0.32]


def find_routes(origin, destination, load_lb):
    """Return up to three routes (fastest first) and the name of the service used."""
    engine = "osrm"
    found = []
    if distance(origin, destination) <= VALHALLA_MAX_MILES:
        try:
            found = get_valhalla_routes(origin, destination, load_lb)
            engine = "valhalla"
        except UpstreamError:
            pass  # try OSRM instead

    if engine == "osrm":
        found = get_osrm_routes(origin, destination)

    routes = []
    add_different_routes(routes, found)

    # We often get fewer than three, so make more by going through a point on either side.
    for offset in SIDE_OFFSETS:
        if len(routes) >= NUMBER_OF_ROUTES:
            break
        try:
            via = find_major_road(get_side_point(origin, destination, offset))
            if via is None:
                continue
            if engine == "valhalla":
                found = get_valhalla_routes(origin, destination, load_lb, via)
            else:
                found = get_osrm_routes(origin, destination, via)
            add_different_routes(routes, found)
        except UpstreamError:
            continue  # this point did not work, try the next one

    routes = routes[:NUMBER_OF_ROUTES]
    routes.sort(key=get_duration)
    return routes, engine


def get_duration(route):
    return route["seconds"][-1]


# ---- Calling the two services ----


def get_valhalla_routes(origin, destination, load_lb, via=None):
    locations = [{"lat": origin[0], "lon": origin[1]}]
    if via:
        locations.append({"lat": via[0], "lon": via[1], "type": "through"})
    locations.append({"lat": destination[0], "lon": destination[1]})

    # Valhalla wants the weight of the whole truck in tonnes.
    weight = round((load_lb + EMPTY_TRUCK_LB) / POUNDS_PER_TONNE, 1)
    body = {
        "locations": locations,
        "costing": "truck",
        "costing_options": {"truck": {"weight": weight}},
        "format": "osrm",  # same answer format as OSRM, so read_routes works for both
        "shape_format": "geojson",
    }
    if not via:
        body["alternates"] = NUMBER_OF_ROUTES - 1

    data = fetch_json("routing", VALHALLA_URL + "/route", body=body, cache_seconds=3600)
    return read_routes(data)


def get_osrm_routes(origin, destination, via=None):
    stops = [origin, destination]
    if via:
        stops = [origin, via, destination]

    # OSRM wants longitude first: lon,lat;lon,lat
    coordinates = []
    for lat, lon in stops:
        coordinates.append(f"{lon:.6f},{lat:.6f}")

    params = {"overview": "false", "steps": "true", "geometries": "geojson"}
    if not via:
        params["alternatives"] = NUMBER_OF_ROUTES

    url = OSRM_URL + "/" + ";".join(coordinates)
    data = fetch_json("routing", url, params=params, cache_seconds=3600)
    return read_routes(data)


def read_routes(data):
    """Turn the answer into our own format: three lists that belong together.

    points[5] is a place on the road, miles[5] is how far the truck has driven
    when it gets there, and seconds[5] is how long that took.
    """
    routes = []
    for route in data["routes"]:
        points = []
        miles = []
        seconds = []
        total_miles = 0
        total_seconds = 0

        for leg in route["legs"]:
            for step in leg["steps"]:
                # A step is one instruction, like "stay on I-5 for 40 miles".
                step_points = []
                for lon, lat in step["geometry"]["coordinates"]:
                    step_points.append((lat, lon))

                if not points:
                    points.append(step_points[0])
                    miles.append(0)
                    seconds.append(0)

                gaps = []
                for i in range(1, len(step_points)):
                    gaps.append(distance(step_points[i - 1], step_points[i]))
                step_length = sum(gaps)
                if step_length == 0:
                    continue  # the last step is just "you have arrived"

                # We only know the time for the whole step, so share it out by distance.
                for i in range(len(gaps)):
                    share = gaps[i] / step_length
                    total_miles += step["distance"] / METERS_PER_MILE * share
                    total_seconds += step["duration"] * share
                    points.append(step_points[i + 1])
                    miles.append(total_miles)
                    seconds.append(total_seconds)

        routes.append({"points": points, "miles": miles, "seconds": seconds})
    return routes


# ---- Making extra routes ----


def get_side_point(origin, destination, offset):
    """Start in the middle of the trip and move sideways."""
    middle_lat = (origin[0] + destination[0]) / 2
    middle_lon = (origin[1] + destination[1]) / 2

    # One degree of longitude gets shorter further north, cos() corrects for that.
    shrink = cos(radians(middle_lat))
    north = destination[0] - origin[0]
    east = (destination[1] - origin[1]) * shrink

    # Swapping north and east (and one minus) turns the direction by 90 degrees.
    return middle_lat + east * offset, middle_lon - north * offset / shrink


def find_major_road(point):
    """Return the closest point on a main road, or None."""
    location = {
        "lat": point[0],
        "lon": point[1],
        "search_filter": {"min_road_class": "primary"},
    }
    body = {"locations": [location], "costing": "truck"}
    data = fetch_json("routing", VALHALLA_URL + "/locate", body=body)

    if not data or not data[0].get("edges"):
        return None
    road = data[0]["edges"][0]
    return road["correlated_lat"], road["correlated_lon"]


# ---- Checking that the routes are really different ----


def add_different_routes(routes, new_routes):
    """Add the new routes to the list, but skip the bad ones and the near copies."""
    for new_route in new_routes:
        if is_good_option(new_route, routes):
            routes.append(new_route)


def is_good_option(new_route, routes):
    if not routes:
        return True

    fastest = min(get_duration(route) for route in routes)
    if get_duration(new_route) > fastest * MAX_TIMES_SLOWER:
        return False
    if count_repeated_miles(new_route) > MAX_REPEATED_MILES:
        return False
    for route in routes:
        if get_same_road_share(new_route, route) > MAX_SAME_ROAD:
            return False
    return True


def get_squares(route):
    """Split the map into squares of about one mile and list the ones the route drives through.

    Two routes on the same road never have exactly the same points, but they do
    go through the same squares. One square is saved per mile.
    """
    squares = []
    next_mile = 0
    for i in range(len(route["points"])):
        if route["miles"][i] >= next_mile:
            lat, lon = route["points"][i]
            squares.append((round(lat * 60), round(lon * 60)))
            next_mile = route["miles"][i] + 1
    return squares


def get_same_road_share(new_route, old_route):
    """How much of the new route follows the old one, from 0 to 1."""
    # The squares around the old route count too, in case a point is just over the edge.
    old_squares = set()
    for row, column in get_squares(old_route):
        for r in [row - 1, row, row + 1]:
            for c in [column - 1, column, column + 1]:
                old_squares.add((r, c))

    new_squares = get_squares(new_route)
    same = 0
    for square in new_squares:
        if square in old_squares:
            same += 1
    return same / len(new_squares)


def count_repeated_miles(route):
    """Count the miles where the truck is back on a road it already drove."""
    first_visit = {}
    repeated = 0
    squares = get_squares(route)
    for i in range(len(squares)):
        square = squares[i]
        if square not in first_visit:
            first_visit[square] = i
        elif i - first_visit[square] > 3:
            # 3 or less is just a slow curve inside the same square
            repeated += 1
    return repeated
