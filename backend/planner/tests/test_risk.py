from django.test import SimpleTestCase

from planner.risk import Level, Weather, assess, loaded_wind_level, rain_level, severity, snow_level, wind_level

L, M, H, S, N = Level


class ThresholdTests(SimpleTestCase):
    def check(self, function, cases):
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(function(value), expected)

    def test_wind(self):
        self.check(wind_level, [(24.9, L), (25, M), (34.6, M), (35, H), (45, S), (54.9, S), (55, N)])

    def test_rain(self):
        self.check(rain_level, [(0.09, L), (0.10, M), (0.25, H), (0.50, S), (1.00, S), (1.01, N)])

    def test_snow(self):
        self.check(snow_level, [(0.4, L), (0.5, M), (1.0, H), (2.0, S), (3.0, S), (3.1, N)])


class LoadRuleTests(SimpleTestCase):
    def test_boundaries(self):
        cases = [
            (55, 0, N),
            (50, 30_000, S),
            (50, 30_001, N),
            (40, 40_000, H),
            (40, 40_001, S),
            (30, 80_000, M),
        ]
        for mph, load, expected in cases:
            with self.subTest(mph=mph, load=load):
                self.assertEqual(loaded_wind_level(mph, load), expected)


class AssessTests(SimpleTestCase):
    def test_worst_condition_wins(self):
        level, reasons = assess(Weather(30, 40, 0.6, 0), 0)
        self.assertEqual(level, S)
        self.assertEqual(reasons, ["Rain 0.60 in/hr"])

    def test_reason_mentions_load_only_when_it_raises_the_level(self):
        self.assertEqual(assess(Weather(40, 50, 0, 0), 42_000)[1], ["Wind 40 mph with 42,000 lb load"])
        self.assertEqual(assess(Weather(40, 50, 0, 0), 10_000)[1], ["Wind 40 mph"])

    def test_reason_text_never_rounds_up_into_the_next_band(self):
        cases = [
            (Weather(34.6, 40, 0, 0), M, "Wind 34 mph"),
            (Weather(5, 5, 0.249, 0), M, "Rain 0.24 in/hr"),
            (Weather(5, 5, 0, 0.996), M, "Snow 0.99 in/hr"),
            (Weather(5, 5, 0.29, 0), H, "Rain 0.29 in/hr"),
        ]
        for weather, level, reason in cases:
            with self.subTest(weather=weather):
                self.assertEqual(assess(weather, 0), (level, [reason]))

    def test_severity_agrees_with_level(self):
        for wind in range(0, 70):
            for load in (0, 35_000, 45_000):
                weather = Weather(wind, wind, 0, 0)
                level, score = assess(weather, load)[0], severity(weather, load)
                self.assertGreaterEqual(score, level)
                self.assertLessEqual(score, 4)
