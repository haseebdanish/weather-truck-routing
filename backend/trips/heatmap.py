# Makes the weather heatmap: a grid of squares around the routes,
# with a risk score for every hour from 0 to 48.

from math import atan, ceil, cos, degrees, floor, log, pi, radians, sinh, tan

from . import risk, weather
from .geo import distance, value_between

HOURS = 48
MILES_AROUND_ROUTE = 25
MAX_SQUARES = 150  # every square needs a forecast, see MAX_LOCATIONS in weather.py
EARTH_AROUND_MILES = 24901


def build_heatmap(paths, depart, load_lb, answers=None):
    """paths has one list of (lat, lon) points for each route, answers is for weather.py."""
    points = []
    for path in paths:
        for point in fill_gaps(path):
            points.append(to_map_xy(point))

    # The map is 1 wide and 1 high, so we need to know how much one mile is on it.
    # That depends on how far north we are.
    middle_lat = paths[0][len(paths[0]) // 2][0]
    one_mile = 1 / (EARTH_AROUND_MILES * cos(radians(middle_lat)))

    # Start with small squares and make them bigger until there are not too many.
    square_miles = 8
    squares = find_squares(points, square_miles * one_mile, one_mile)
    while len(squares) > MAX_SQUARES:
        square_miles = square_miles * 1.15
        squares = find_squares(points, square_miles * one_mile, one_mile)
    size = square_miles * one_mile

    centers = []
    for column, row in squares:
        centers.append(to_lat_lon((column + 0.5) * size, (row + 0.5) * size))
    scores = get_scores(centers, depart, load_lb, answers)

    # One empty square on every side, so the colours can fade out at the edge.
    columns = [column for column, row in squares]
    rows = [row for column, row in squares]
    left = min(columns) - 1
    right = max(columns) + 2
    top = min(rows) - 1
    bottom = max(rows) + 2
    width = right - left

    # The browser wants one number per square, counted from the top left.
    cells = []
    for column, row in squares:
        cells.append((row - top) * width + (column - left))

    north, west = to_lat_lon(left * size, top * size)
    south, east = to_lat_lon(right * size, bottom * size)
    return {
        "bounds": {"north": north, "south": south, "east": east, "west": west},
        "cols": width,
        "rows": bottom - top,
        "cells": cells,
        "scores": scores,
    }


def get_scores(centers, depart, load_lb, answers):
    """One list per square, with a score for each hour after departure."""
    forecasts = weather.get_forecasts(centers, depart, depart + HOURS * weather.HOUR, answers)

    all_scores = []
    for forecast in forecasts:
        square_scores = []
        for hour in range(HOURS + 1):
            weather_now = weather.weather_at(forecast, depart + hour * weather.HOUR)
            square_scores.append(round(risk.score(weather_now, load_lb), 2))
        all_scores.append(square_scores)
    return all_scores


def find_squares(points, size, one_mile):
    """Find all squares whose center is close enough to one of the points."""
    # With very big squares, 25 miles could be too little to reach any center.
    max_distance = max(MILES_AROUND_ROUTE * one_mile, 1.3 * size)
    steps = ceil(max_distance / size)

    squares = set()
    for x, y in points:
        point_column = floor(x / size)
        point_row = floor(y / size)
        for column in range(point_column - steps, point_column + steps + 1):
            for row in range(point_row - steps, point_row + steps + 1):
                x_gap = (column + 0.5) * size - x
                y_gap = (row + 0.5) * size - y
                if x_gap**2 + y_gap**2 <= max_distance**2:
                    squares.add((column, row))
    return sorted(squares)


def fill_gaps(path):
    """Add points in between so there is one at least every 8 miles.

    Without this there would be holes in the heatmap with 50 mile checkpoints.
    """
    points = [path[0]]
    for i in range(1, len(path)):
        start = path[i - 1]
        end = path[i]
        parts = max(1, ceil(distance(start, end) / 8))
        for part in range(1, parts + 1):
            lat = value_between(start[0], end[0], part / parts)
            lon = value_between(start[1], end[1], part / parts)
            points.append((lat, lon))
    return points


# Web maps are flat, so latitude and longitude have to be converted to x and y first.
# These are the standard Web Mercator formulas:
# https://wiki.openstreetmap.org/wiki/Slippy_map_tilenames


def to_map_xy(point):
    lat = radians(point[0])
    x = (point[1] + 180) / 360
    y = (1 - log(tan(lat) + 1 / cos(lat)) / pi) / 2
    return x, y


def to_lat_lon(x, y):
    lat = degrees(atan(sinh(pi * (1 - 2 * y))))
    lon = x * 360 - 180
    return lat, lon
