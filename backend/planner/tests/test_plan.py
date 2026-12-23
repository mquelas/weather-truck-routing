import json
from datetime import datetime, timedelta, timezone
from unittest import mock

from django.core.cache import cache
from django.test import SimpleTestCase

from planner import routing, service, weather
from planner.geo import decode_polyline, haversine, simplify
from planner.http import UpstreamError
from planner.risk import Weather

from . import fakes

A, B = (41.0, -90.0), (41.0, -100.0)


def route(bend=0.0, mph=60, road="I 80"):
    return routing.parse_trip(fakes.trip(fakes.line(A, B, bend), road, mph))


def summary(duration=100, **miles):
    levels = {"low": 0, "moderate": 0, "high": 0, "severe": 0, "no_travel": 0} | miles
    return {"id": 0, "name": "I 80", "duration_s": duration, "average_risk": 0.0, "miles_by_level": levels}


class GeometryTests(SimpleTestCase):
    def test_polyline_round_trip(self):
        points = [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]
        self.assertEqual(decode_polyline(fakes.encode_polyline(points)), points)

    def test_simplify_keeps_shape(self):
        self.assertEqual(simplify([(0, 0), (0, 1), (0, 2), (1, 2)]), [(0, 0), (0, 2), (1, 2)])

    def test_checkpoints_cover_the_whole_trip(self):
        self.assertEqual(service.checkpoint_miles(102, 25), [0, 25, 50, 75, 102])
        self.assertEqual(service.checkpoint_miles(110, 25), [0, 25, 50, 75, 100, 110])
        self.assertEqual(service.checkpoint_miles(8, 50), [0, 8])
        self.assertEqual(service.spans([0, 25, 50, 60]), [12.5, 25, 17.5, 5])


class EtaTests(SimpleTestCase):
    def test_eta_uses_each_maneuver_speed(self):
        points = fakes.line(A, B, count=100)
        trip = fakes.trip(points)
        whole = trip["legs"][0]["maneuvers"][0]
        half = whole["length"] / 2
        trip["legs"][0]["maneuvers"] = [
            whole | {"end_shape_index": 50, "length": half, "time": half / 30 * 3600},
            whole | {"begin_shape_index": 50, "length": half, "time": half / 60 * 3600},
        ]
        parsed = routing.parse_trip(trip)
        self.assertAlmostEqual(parsed.at_mile(half)[1], half / 30 * 3600, delta=1)
        self.assertAlmostEqual(parsed.duration, half / 30 * 3600 + half / 60 * 3600, delta=1)
        self.assertLess(haversine(parsed.at_mile(parsed.distance)[0], B), 0.01)


class FindRoutesTests(SimpleTestCase):
    def test_uses_provider_alternatives_when_there_are_enough(self):
        with (
            mock.patch.object(routing, "_base_routes", return_value=[route(), route(1), route(-1)]),
            mock.patch.object(routing, "_sketch") as sketch,
        ):
            self.assertEqual(len(routing.find_routes(A, B, 0)), 3)
        sketch.assert_not_called()

    def test_fills_the_gap_with_distinct_detours(self):
        # In DETOUR_OFFSETS order: fine, near duplicate of the main route, no road, fine.
        outcomes = [route(1), route(0.001), UpstreamError("no road"), route(-1.5)]
        answers = dict(zip(routing.DETOUR_OFFSETS, outcomes))
        vias = {routing.offset_point(A, B, route().at_mile(route().distance / 2)[0], o): o for o in answers}

        def sketch(points, alternatives=0):
            result = answers[vias[points[1]]]
            if isinstance(result, Exception):
                raise result
            return [result]

        with (
            mock.patch.object(routing, "_base_routes", return_value=[route()]),
            mock.patch.object(routing, "_sketch", side_effect=sketch),
            mock.patch.object(routing, "_follow", side_effect=lambda s, *args: s),
        ):
            found = routing.find_routes(A, B, 0)
        self.assertEqual(len(found), 3)
        self.assertNotIn(outcomes[1], found)

    def test_long_trips_are_split_below_the_request_limit(self):
        stops = [{"lat": 40, "lon": lon} for lon in range(-74, -119, -9)]
        chunks = routing.split_stops(stops)
        self.assertGreater(len(chunks), 1)
        for a, b in zip(chunks, chunks[1:]):
            self.assertEqual(a[-1], b[0])
        for chunk in chunks:
            length = sum(haversine((p["lat"], p["lon"]), (q["lat"], q["lon"])) for p, q in zip(chunk, chunk[1:]))
            self.assertLessEqual(length, routing.MAX_REQUEST_MILES)

    def test_anchors_avoid_the_via_point_and_stay_close_together(self):
        self.assertEqual(routing.anchor_miles(300), [])
        self.assertEqual(routing.anchor_miles(300, via_mile=150), [141, 159])
        edges = [0, *routing.anchor_miles(2800, via_mile=1400), 2800]
        self.assertTrue(all(0 < b - a <= routing.MAX_ANCHOR_GAP_MILES for a, b in zip(edges, edges[1:])))


class ForecastTests(SimpleTestCase):
    def test_wind_is_interpolated_and_rain_covers_the_preceding_hour(self):
        def at(seconds):
            return datetime.fromtimestamp(seconds, timezone.utc)

        series = weather.HourlySeries(
            [0, 3600],
            {
                "wind_speed_10m": [10, 30],
                "wind_gusts_10m": [10, 30],
                "rain": [0, 0.4],
                "showers": [0, 0.1],
                "snowfall": [0, None],
            }
        )
        self.assertEqual(series.at(at(1800)), Weather(20, 20, 0.5, 0))
        with self.assertRaises(weather.ForecastError):
            series.at(at(3601))

    def test_incomplete_forecasts_are_rejected(self):
        for hourly in (None, {}, {f: [] for f in weather.FIELDS}):
            with self.assertRaises(weather.ForecastError):
                weather.HourlySeries([0], hourly)


class RankingTests(SimpleTestCase):
    def best(self, *routes):
        return min(routes, key=service.rank_key)

    def test_priority_order(self):
        severe, high = summary(severe=10), summary(high=300)
        self.assertIs(self.best(severe, high), high)
        self.assertIs(self.best(summary(no_travel=1), severe), severe)
        few, many = summary(500, high=5), summary(100, high=6)
        self.assertIs(self.best(few, many), few)

    def test_time_breaks_ties_between_nearly_equal_risk(self):
        slow = summary(500) | {"average_risk": 0.01}
        fast = summary(100) | {"average_risk": 0.03}
        self.assertIs(self.best(slow, fast), fast)

    def test_no_travel_everywhere_is_not_recommended(self):
        result = service.recommend([summary(no_travel=20), summary(no_travel=5) | {"id": 1}])
        self.assertFalse(result["drivable"])
        self.assertEqual(result["route_id"], 1)


class NameTests(SimpleTestCase):
    def test_same_highways_get_a_position(self):
        routes = [route(-1), route(1), route(0, road="I 70")]
        service.distinguish_names(routes)
        self.assertEqual([r.name for r in routes], ["I 80 (south)", "I 80 (north)", "I 70"])


class PlanApiTests(SimpleTestCase):
    """The whole request, with only the HTTP calls replaced."""

    def setUp(self):
        cache.clear()
        self.departure = (datetime.now(timezone.utc) + timedelta(hours=2)).replace(second=0, microsecond=0)
        # A storm sits on the direct route during the middle of the trip.
        self.storm = lambda lat, lon: 48.0 if abs(lat - 41) < 0.5 and -96 < lon < -94 else 8.0
        self.snow = 0.0

    def get_json(self, url, params, service_name, timeout=30):
        trips = [fakes.trip(fakes.line(A, B, bend), road) for bend, road in ((0, "I 80"), (2, "I 90"), (-2, "I 70"))]
        return {"trip": trips[0], "alternates": [{"trip": t} for t in trips[1:]]}

    def send(self, path, body):
        response = self.client.post(path, json.dumps(body), content_type="application/json")
        return response.status_code, response.json()

    def find_trip(self, **changes):
        body = {
            "origin": {"label": "A", "lat": A[0], "lon": A[1]},
            "destination": {"label": "B", "lat": B[0], "lon": B[1]},
            "departure": self.departure.strftime("%Y-%m-%dT%H:%M"),
            "timezone": "UTC",
            "load_lb": 20_000,
            "interval_mi": 25,
        } | changes
        with mock.patch("planner.routing.get_json", self.get_json):
            return self.send("/api/trip", body)

    def forecast(self, trip):
        """What the browser downloads between the two requests."""
        return [
            fakes.hourly(
                trip["start_date"], trip["end_date"], lambda t, w=self.storm(*p): w, snow=lambda t: self.snow
            )
            for p in trip["points"]
        ]

    def send_forecast(self, trip, hourly):
        return self.send("/api/plan", {"trip_id": trip["trip_id"], "time": hourly[0]["time"], "hourly": hourly})

    def post(self, **changes):
        status, trip = self.find_trip(**changes)
        if status != 200:
            return status, trip
        return self.send_forecast(trip, self.forecast(trip))

    def test_avoids_the_storm(self):
        status, plan = self.post()
        self.assertEqual(status, 200)
        self.assertEqual(len(plan["routes"]), 3)
        direct = plan["routes"][0]
        self.assertGreater(direct["miles_by_level"]["severe"], 50)
        self.assertEqual(direct["rank"], 3)
        self.assertNotEqual(plan["recommendation"]["route_id"], direct["id"])
        self.assertAlmostEqual(sum(direct["miles_by_level"].values()), direct["distance_mi"], delta=0.5)
        self.assertEqual(len(plan["heatmap"]["cells"][0]["severity"]), 49)

    def test_load_turns_the_storm_into_no_travel(self):
        _, plan = self.post(load_lb=35_000)
        self.assertGreater(plan["routes"][0]["miles_by_level"]["no_travel"], 50)

    def test_etas_advance_with_distance(self):
        _, plan = self.post()
        etas = [datetime.fromisoformat(c["eta"]) for c in plan["routes"][0]["checkpoints"]]
        self.assertEqual(etas[0], self.departure)
        self.assertEqual(etas[1] - etas[0], timedelta(minutes=25))

    def test_snow_keeps_enough_precision_to_match_its_level(self):
        # Open-Meteo reported 0.496 in/hr near Iowa City. Rounded to 0.5 it looked Moderate while being Low.
        self.storm = lambda lat, lon: 8.0
        self.snow = 0.496
        _, plan = self.post()
        checkpoint = plan["routes"][0]["checkpoints"][3]
        self.assertEqual((checkpoint["snow_in_hr"], checkpoint["level"]), (0.496, 0))

    def test_errors_are_readable(self):
        status, body = self.post(interval_mi=30)
        self.assertEqual(status, 400)
        self.assertIn("Interval mi", body["error"])
        past = (self.departure - timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")
        self.assertEqual(self.post(departure=past)[0], 422)
        self.assertEqual(self.post(timezone="Mars/Base")[0], 400)

    def test_the_forecast_must_match_the_trip(self):
        _, trip = self.find_trip()
        self.assertEqual(self.send_forecast(trip, self.forecast(trip)[1:])[0], 400)
        status, body = self.send("/api/plan", {"trip_id": "gone", "time": [], "hourly": []})
        self.assertEqual((status, body["error"]), (422, "This search has expired. Compare the routes again."))

    def test_lookups_stay_within_the_free_tier(self):
        _, trip = self.find_trip(interval_mi=10)
        self.assertLessEqual(len(trip["points"]), 600)

    def test_pages_tell_openstreetmap_where_they_come_from(self):
        response = self.client.get("/api/health")
        self.assertEqual(response["Referrer-Policy"], "strict-origin-when-cross-origin")
