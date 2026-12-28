# Run with: python manage.py test
# The tests never use the internet. Where the code would call an API, patch() swaps in fake data.

import time
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.test import SimpleTestCase

from . import heatmap, planner, risk, routing, weather
from .http import UpstreamError
from .risk import HIGH, LOW, MODERATE, NO_TRAVEL, SEVERE


def make_route(miles=100, hours=2, lat=40.0):
    """A straight road to the east with one point per mile."""
    route = {"points": [], "miles": [], "seconds": []}
    for mile in range(miles + 1):
        route["points"].append((lat, -100 + mile / 53))
        route["miles"].append(mile)
        route["seconds"].append(mile * hours * 3600 / miles)
    return route


def make_forecast(hours, wind):
    """The same wind every hour, no rain and no snow."""
    times = [hour * 3600 for hour in range(hours)]
    return {"time": times, "wind": [wind] * hours, "rain": [0] * hours, "snow": [0] * hours}


class RiskTests(SimpleTestCase):
    def test_wind(self):
        self.assertEqual(risk.wind_level(24.9, 0), LOW)
        self.assertEqual(risk.wind_level(25, 0), MODERATE)
        self.assertEqual(risk.wind_level(34.9, 0), MODERATE)
        self.assertEqual(risk.wind_level(35, 0), HIGH)
        self.assertEqual(risk.wind_level(45, 0), SEVERE)
        self.assertEqual(risk.wind_level(54.9, 0), SEVERE)
        self.assertEqual(risk.wind_level(55, 0), NO_TRAVEL)

    def test_rain(self):
        self.assertEqual(risk.rain_level(0.09), LOW)
        self.assertEqual(risk.rain_level(0.10), MODERATE)
        self.assertEqual(risk.rain_level(0.25), HIGH)
        self.assertEqual(risk.rain_level(0.50), SEVERE)
        self.assertEqual(risk.rain_level(1.00), SEVERE)
        self.assertEqual(risk.rain_level(1.01), NO_TRAVEL)

    def test_snow(self):
        self.assertEqual(risk.snow_level(0.49), LOW)
        self.assertEqual(risk.snow_level(0.5), MODERATE)
        self.assertEqual(risk.snow_level(1), HIGH)
        self.assertEqual(risk.snow_level(2), SEVERE)
        self.assertEqual(risk.snow_level(3), SEVERE)
        self.assertEqual(risk.snow_level(3.01), NO_TRAVEL)

    def test_more_than_30000_lb(self):
        self.assertEqual(risk.wind_level(45, 30000), SEVERE)
        self.assertEqual(risk.wind_level(45, 30001), NO_TRAVEL)
        self.assertEqual(risk.wind_level(44, 30001), HIGH)

    def test_more_than_40000_lb(self):
        self.assertEqual(risk.wind_level(35, 40000), HIGH)
        self.assertEqual(risk.wind_level(35, 40001), SEVERE)
        self.assertEqual(risk.wind_level(34, 40001), MODERATE)
        self.assertEqual(risk.wind_level(45, 40001), NO_TRAVEL)

    def test_worst_condition_decides(self):
        self.assertEqual(risk.assess({"wind": 26, "rain": 0.6, "snow": 0}, 0), (SEVERE, "rain"))
        self.assertEqual(risk.assess({"wind": 26, "rain": 0, "snow": 1.5}, 0), (HIGH, "snow"))
        self.assertEqual(risk.assess({"wind": 0, "rain": 0, "snow": 0}, 0), (LOW, None))

    def test_heatmap_score_matches_the_level(self):
        for load_lb in [0, 35000, 45000]:
            for i in range(700):
                conditions = {"wind": i / 10, "rain": i / 600, "snow": i / 200}
                level, cause = risk.assess(conditions, load_lb)
                self.assertEqual(int(risk.score(conditions, load_lb)), level)

    def test_average_risk_uses_the_miles(self):
        checkpoints = [{"level": LOW, "miles_covered": 75}, {"level": HIGH, "miles_covered": 25}]
        summary = risk.summarize(checkpoints)
        self.assertEqual(summary["miles_by_level"], [75, 0, 25, 0, 0])
        self.assertEqual(summary["average_risk"], 0.5)


class RankingTests(SimpleTestCase):
    def make_result(self, name, miles_by_level, average_risk, hours):
        return {
            "id": name,
            "miles_by_level": miles_by_level,
            "average_risk": average_risk,
            "duration_s": hours * 3600,
        }

    def get_order(self, routes):
        return [route["id"] for route in sorted(routes, key=risk.ranking_key)]

    def test_order(self):
        routes = [
            self.make_result("no travel", [99, 0, 0, 0, 1], 0.04, 1),
            self.make_result("severe", [95, 0, 0, 5, 0], 0.15, 2),
            self.make_result("high", [60, 0, 40, 0, 0], 0.8, 3),
            self.make_result("moderate", [50, 50, 0, 0, 0], 0.5, 4),
            self.make_result("slow", [100, 0, 0, 0, 0], 0, 6),
            self.make_result("fast", [100, 0, 0, 0, 0], 0, 5),
        ]
        self.assertEqual(self.get_order(routes), ["fast", "slow", "moderate", "high", "severe", "no travel"])

    def test_tiny_risk_difference_does_not_beat_time(self):
        slow = self.make_result("slow", [100, 0, 0, 0, 0], 0, 9)
        fast = self.make_result("fast", [98, 2, 0, 0, 0], 0.02, 5)
        self.assertEqual(self.get_order([slow, fast]), ["fast", "slow"])

    def test_no_safe_route(self):
        routes = [
            self.make_result("A", [0, 0, 0, 0, 10], 4, 5),
            self.make_result("B", [0, 0, 0, 0, 20], 4, 5),
        ]
        self.assertIn("Do not depart", risk.explain(routes))


class WeatherTests(SimpleTestCase):
    forecast = {"time": [0, 3600, 7200], "wind": [10, 20, 30], "rain": [1, 2, 3], "snow": [0, 0, 0]}

    def test_half_past(self):
        self.assertEqual(weather.weather_at(self.forecast, 1800), {"wind": 15, "rain": 2, "snow": 0})

    def test_full_hour(self):
        self.assertEqual(weather.weather_at(self.forecast, 3600), {"wind": 20, "rain": 3, "snow": 0})

    def test_time_after_the_forecast(self):
        with self.assertRaises(UpstreamError):
            weather.weather_at(self.forecast, 7200)

    def test_missing_value(self):
        hourly = {"time": [0], "wind_speed_10m": [None], "rain": [0], "showers": [0], "snowfall": [0]}
        with self.assertRaises(UpstreamError):
            weather.read_forecast(hourly)

    def test_rain_and_showers_are_added(self):
        hourly = {"time": [0], "wind_speed_10m": [5], "rain": [1], "showers": [2], "snowfall": [0]}
        self.assertEqual(weather.read_forecast(hourly)["rain"], [3])

    def make_answer(self, wind, times=(0, 3600)):
        zeros = [0] * len(times)
        return {"hourly": {"time": list(times), "wind_speed_10m": [wind] * len(times), "rain": zeros, "showers": zeros, "snowfall": zeros}}

    def test_first_request_asks_for_the_weather(self):
        with self.assertRaises(weather.WeatherNeeded) as caught:
            weather.get_forecasts([(41, -100), (40, -100), (41, -100)], 0, 0, None)
        self.assertEqual(len(caught.exception.urls), 1)
        self.assertIn("latitude=40.0,41.0&longitude=-100.0,-100.0&", caught.exception.urls[0])
        self.assertIn("start_hour=1970-01-01T00:00&end_hour=1970-01-01T01:00", caught.exception.urls[0])

    def test_each_point_gets_its_own_forecast(self):
        # The points are sorted in the URL, so the answer for 40 comes before the one for 41.
        points = [(41, -100), (40, -100), (41, -100)]
        answers = [[self.make_answer(wind=40), self.make_answer(wind=41)]]
        forecasts = weather.get_forecasts(points, 0, 0, answers)
        self.assertEqual([forecast["wind"][0] for forecast in forecasts], [41, 40, 41])

    def test_one_place_is_not_in_a_list(self):
        self.assertEqual(len(weather.get_forecasts([(41, -100)], 0, 0, [self.make_answer(5)])), 1)

    def test_wrong_answers(self):
        wrong_time = self.make_answer(5, times=(3600, 7200))
        for answers in [[], [None], ["x"], [{}], [{"hourly": []}], [wrong_time], [self.make_answer("5")], [self.make_answer(5)] * 2]:
            with self.subTest(answers=answers):
                with self.assertRaises(UpstreamError):
                    weather.get_forecasts([(41, -100)], 0, 0, answers)


class RoutingTests(SimpleTestCase):
    def test_read_routes(self):
        step1 = {"distance": 1609.344, "duration": 60, "geometry": {"coordinates": [[-100, 40], [-99.99, 40], [-99.98, 40]]}}
        step2 = {"distance": 3218.688, "duration": 100, "geometry": {"coordinates": [[-99.98, 40], [-99.94, 40]]}}
        arrive = {"distance": 0, "duration": 0, "geometry": {"coordinates": [[-99.94, 40], [-99.94, 40]]}}
        data = {"routes": [{"legs": [{"steps": [step1, step2, arrive]}]}]}

        route = routing.read_routes(data)[0]
        self.assertEqual(route["points"], [(40, -100), (40, -99.99), (40, -99.98), (40, -99.94)])
        for result, expected in zip(route["miles"], [0, 0.5, 1, 3]):
            self.assertAlmostEqual(result, expected)
        for result, expected in zip(route["seconds"], [0, 30, 60, 160]):
            self.assertAlmostEqual(result, expected)

    def test_copies_and_bad_routes_are_skipped(self):
        first = make_route(lat=40)
        copy = make_route(lat=40)
        too_slow = make_route(lat=42, hours=4)
        there_and_back = make_route(lat=41)
        there_and_back["points"] = there_and_back["points"][:51] + there_and_back["points"][49::-1]
        different = make_route(lat=41)

        routes = []
        routing.add_different_routes(routes, [first, copy, too_slow, there_and_back, different])
        self.assertEqual(routes, [first, different])

    def test_osrm_is_used_when_valhalla_fails(self):
        osrm_routes = [make_route(lat=40), make_route(lat=41), make_route(lat=42)]
        with patch.object(routing, "get_valhalla_routes", side_effect=UpstreamError("down")):
            with patch.object(routing, "get_osrm_routes", return_value=osrm_routes):
                routes, engine = routing.find_routes((40, -100), (40, -98), 0)
        self.assertEqual(engine, "osrm")
        self.assertEqual(len(routes), 3)


class PlannerTests(SimpleTestCase):
    def test_checkpoints(self):
        checkpoints = planner.make_checkpoints(make_route(miles=100, hours=2), 1000, 25)
        self.assertEqual([c["mile"] for c in checkpoints], [0, 25, 50, 75, 100])
        self.assertEqual([c["eta"] for c in checkpoints], [1000, 2800, 4600, 6400, 8200])
        self.assertEqual([c["miles_covered"] for c in checkpoints], [12.5, 25, 25, 25, 12.5])

        # The coloured lines must touch each other, or there would be gaps on the map.
        for i in range(1, len(checkpoints)):
            self.assertEqual(checkpoints[i - 1]["line"][-1], checkpoints[i]["line"][0])

    def test_destination_gets_a_checkpoint(self):
        checkpoints = planner.make_checkpoints(make_route(miles=110), 0, 25)
        self.assertEqual([c["mile"] for c in checkpoints], [0, 25, 50, 75, 100, 110])

    def plan_windy_trip(self, load_lb):
        """Route A is faster but windy, route B is slower but calm."""
        windy = make_route(hours=2, lat=40)
        calm = make_route(hours=3, lat=41)

        def fake_forecasts(points, start, end, answers):
            forecasts = []
            for lat, lon in points:
                wind = 5
                if lat < 40.5:
                    wind = 36
                forecasts.append(make_forecast(7, wind))
            return forecasts

        with patch.object(planner, "find_routes", return_value=([windy, calm], "valhalla")):
            with patch.object(weather, "get_forecasts", side_effect=fake_forecasts):
                return planner.plan_trip(None, None, 0, load_lb, 25)

    def test_calm_route_wins(self):
        result = self.plan_windy_trip(load_lb=10000)
        self.assertEqual(result["recommendation"]["route_id"], "B")
        self.assertEqual(result["routes"][1]["miles_by_level"][HIGH], 100)

    def test_heavy_load_makes_the_wind_worse(self):
        result = self.plan_windy_trip(load_lb=41000)
        self.assertEqual(result["routes"][1]["miles_by_level"][SEVERE], 100)


class HeatmapTests(SimpleTestCase):
    def test_heatmap(self):
        # Los Angeles, Denver, Chicago, New York
        path = [(34.0, -118.0), (39.7, -105.0), (41.9, -87.6), (40.7, -74.0)]

        def fake_forecasts(points, start, end, answers):
            return [make_forecast(51, 30) for point in points]

        with patch.object(weather, "get_forecasts", side_effect=fake_forecasts):
            result = heatmap.build_heatmap([path], 0, 0)

        self.assertLessEqual(len(result["cells"]), heatmap.MAX_SQUARES)
        self.assertEqual(len(result["scores"]), len(result["cells"]))
        self.assertEqual(result["scores"][0], [1.5] * 49)
        for cell in result["cells"]:
            self.assertTrue(0 <= cell < result["cols"] * result["rows"])

        bounds = result["bounds"]
        for lat, lon in path:
            self.assertTrue(bounds["south"] < lat < bounds["north"])
            self.assertTrue(bounds["west"] < lon < bounds["east"])


class ViewTests(SimpleTestCase):
    def send(self, **changes):
        """Send a correct request, with some values changed."""
        depart = datetime.now(timezone.utc) + timedelta(hours=1)
        body = {
            "origin": [40, -100],
            "destination": [41, -98],
            "depart": depart.isoformat(),
            "load_lb": 20000,
            "interval": 25,
        }
        body.update(changes)
        return self.client.post("/api/plan", body, content_type="application/json")

    def test_correct_request(self):
        with patch("trips.views.plan_trip", return_value={"routes": []}):
            response = self.send()
        self.assertEqual(response.status_code, 200)

    def test_wrong_input(self):
        yesterday = datetime.fromtimestamp(time.time() - 86400, timezone.utc).isoformat()
        wrong_values = [
            {"origin": None},
            {"origin": ["a", 1]},
            {"destination": [40, -100]},
            {"interval": 30},
            {"load_lb": -1},
            {"load_lb": "40000"},
            {"load_lb": True},
            {"load_lb": float("nan")},
            {"depart": "soon"},
            {"depart": "2026-01-01T00:00:00"},
            {"depart": yesterday},
            {"depart": "2099-01-01T00:00:00Z"},
            {"weather": "sunny"},
        ]
        for change in wrong_values:
            with self.subTest(change=change):
                self.assertEqual(self.send(**change).status_code, 400)

    def test_wrong_method(self):
        self.assertEqual(self.client.get("/api/plan").status_code, 405)
        self.assertEqual(self.client.get("/api/heatmap").status_code, 405)

    def test_api_failure(self):
        with patch("trips.views.plan_trip", side_effect=UpstreamError("Try later.")):
            response = self.send()
        self.assertEqual(response.status_code, 502)
        self.assertEqual(response.json(), {"error": "Try later."})

    def test_weather_needed(self):
        with patch("trips.views.plan_trip", side_effect=weather.WeatherNeeded(["https://example.com"])):
            response = self.send()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"weather_urls": ["https://example.com"]})
