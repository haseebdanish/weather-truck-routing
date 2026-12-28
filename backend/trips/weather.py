# Hourly forecasts from Open-Meteo.
#
# The browser downloads them, not this server. Open-Meteo limits free use per IP address,
# and on shared hosting many other apps use the same address as we do.
# So the first request gets back a list of URLs, and the second one brings the answers.

from datetime import datetime, timezone
from urllib.parse import urlencode

from .geo import value_between
from .http import UpstreamError

HOUR = 3600  # seconds
POINTS_PER_REQUEST = 100

# The free plan allows about 600 locations per minute. A trip uses up to 350 and the
# heatmap up to 150, so one search stays under it.
MAX_LOCATIONS = 350

# Points in the same grid square share one forecast. Sizes are in degrees.
# The first size is used unless the trip has too many points.
GRID_SIZES = [0.01, 0.1, 0.2, 0.3, 0.4]


class WeatherNeeded(Exception):
    """The browser has to download these URLs first and send us the answers."""

    def __init__(self, urls):
        super().__init__("Weather needed")
        self.urls = urls


def get_forecasts(points, start, end, answers):
    """Return one forecast for each point. start and end are unix timestamps.

    answers has what Open-Meteo sent for each URL, or is None if we still need it.
    """
    for grid_size in GRID_SIZES:
        rounded_points = []
        for lat, lon in points:
            rounded_points.append((round_to_grid(lat, grid_size), round_to_grid(lon, grid_size)))

        unique_points = sorted(set(rounded_points))
        if len(unique_points) <= MAX_LOCATIONS:
            break

    groups = []
    for i in range(0, len(unique_points), POINTS_PER_REQUEST):
        groups.append(unique_points[i : i + POINTS_PER_REQUEST])

    if answers is None:
        raise WeatherNeeded([make_url(group, start, end) for group in groups])

    results = read_answers(answers, start, end)
    if len(results) != len(unique_points):
        raise UpstreamError("The weather does not match this trip. Try again.")
    forecasts = dict(zip(unique_points, results))

    return [forecasts[point] for point in rounded_points]


def round_to_grid(value, grid_size):
    return round(round(value / grid_size) * grid_size, 4)


def make_url(points, start, end):
    latitudes = []
    longitudes = []
    for lat, lon in points:
        latitudes.append(str(lat))
        longitudes.append(str(lon))

    params = {
        "latitude": ",".join(latitudes),
        "longitude": ",".join(longitudes),
        "hourly": "wind_speed_10m,rain,showers,snowfall",
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timeformat": "unixtime",
        "start_hour": format_hour(start),
        "end_hour": format_hour(end + HOUR),
    }
    return "https://api.open-meteo.com/v1/forecast?" + urlencode(params, safe=",:")


def read_answers(answers, start, end):
    """Check what the browser sent and return one forecast per place, in the same order."""
    first_hour = int(start // HOUR) * HOUR
    last_hour = int(end // HOUR + 1) * HOUR
    expected_times = list(range(first_hour, last_hour + 1, HOUR))

    forecasts = []
    try:
        for answer in answers:
            if isinstance(answer, dict):
                answer = [answer]  # for a single point we get a dict and not a list
            for item in answer:
                forecast = read_forecast(item["hourly"])
                if forecast["time"] != expected_times:
                    raise UpstreamError("The weather does not match this trip. Try again.")
                forecasts.append(forecast)
    except (KeyError, IndexError, TypeError):
        raise UpstreamError("The weather service sent back something we could not read.")
    return forecasts


def format_hour(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%dT%H:00")


def read_forecast(hourly):
    # If a value is missing we stop. Otherwise it could look like good weather.
    for name in ["wind_speed_10m", "rain", "showers", "snowfall"]:
        if None in hourly[name]:
            raise UpstreamError("The forecast does not cover this whole trip. Try an earlier departure.")
        if len(hourly[name]) != len(hourly["time"]) or not all(isinstance(v, (int, float)) for v in hourly[name]):
            raise TypeError(name)

    # Open-Meteo splits rain into "rain" and "showers", we need both.
    total_rain = []
    for i in range(len(hourly["time"])):
        total_rain.append(hourly["rain"][i] + hourly["showers"][i])

    return {
        "time": hourly["time"],
        "wind": hourly["wind_speed_10m"],
        "rain": total_rain,
        "snow": hourly["snowfall"],
    }


def weather_at(forecast, timestamp):
    """Get the weather at an exact time from an hourly forecast."""
    times = forecast["time"]
    index = int((timestamp - times[0]) // HOUR)
    if index < 0 or index + 1 >= len(times):
        raise UpstreamError("The forecast does not reach far enough for this trip.")

    # Wind is measured at the full hour, so at 3:30 we take the middle of 3:00 and 4:00.
    fraction = (timestamp - times[index]) / HOUR
    wind = value_between(forecast["wind"][index], forecast["wind"][index + 1], fraction)

    # Rain and snow are the total of the hour before. What falls between 3:00 and 4:00
    # is saved under 4:00, so we need the next value.
    return {
        "wind": wind,
        "rain": forecast["rain"][index + 1],
        "snow": forecast["snow"][index + 1],
    }
