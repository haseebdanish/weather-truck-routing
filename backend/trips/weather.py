# Gets hourly forecasts from Open-Meteo.

from datetime import datetime, timezone

from django.conf import settings

from .geo import value_between
from .http import UpstreamError, fetch_json

HOUR = 3600  # seconds
POINTS_PER_REQUEST = 100

# The free plan allows about 600 locations per minute. A trip uses up to 350 and the
# heatmap up to 150, so one search stays under it.
MAX_LOCATIONS = 350

# Points in the same grid square share one forecast. Sizes are in degrees.
# The first size is used unless the trip has too many points.
GRID_SIZES = [0.01, 0.1, 0.2, 0.3, 0.4]


def get_forecasts(points, start, end):
    """Return one forecast for each point. start and end are unix timestamps."""
    for grid_size in GRID_SIZES:
        rounded_points = []
        for lat, lon in points:
            rounded_points.append((round_to_grid(lat, grid_size), round_to_grid(lon, grid_size)))

        unique_points = sorted(set(rounded_points))
        if len(unique_points) <= MAX_LOCATIONS:
            break

    forecasts = {}
    for i in range(0, len(unique_points), POINTS_PER_REQUEST):
        group = unique_points[i : i + POINTS_PER_REQUEST]
        results = request_forecasts(group, start, end)
        for j in range(len(group)):
            forecasts[group[j]] = results[j]

    return [forecasts[point] for point in rounded_points]


def round_to_grid(value, grid_size):
    return round(round(value / grid_size) * grid_size, 4)


def request_forecasts(points, start, end):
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
    url = "https://api.open-meteo.com/v1/forecast"
    if settings.OPEN_METEO_API_KEY:
        url = "https://customer-api.open-meteo.com/v1/forecast"
        params["apikey"] = settings.OPEN_METEO_API_KEY

    data = fetch_json("weather", url, params=params)
    if isinstance(data, dict):
        data = [data]  # for a single point we get a dict and not a list

    forecasts = []
    for item in data:
        forecasts.append(read_forecast(item["hourly"]))
    return forecasts


def format_hour(timestamp):
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%dT%H:00")


def read_forecast(hourly):
    # If a value is missing we stop. Otherwise it could look like good weather.
    for name in ["wind_speed_10m", "rain", "showers", "snowfall"]:
        if None in hourly[name]:
            raise UpstreamError("The forecast does not cover this whole trip. Try an earlier departure.")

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
