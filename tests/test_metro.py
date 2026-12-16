"""Contrôles de la préparation du métro, sans données. Lancement : python -m unittest discover tests (nécessite numpy)."""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "rail"))
import prepare_metro as metro  # noqa: E402

TOWARDS = {1: "Est", -1: "Ouest"}


class MetroTest(unittest.TestCase):
    def test_provisional_trips_follow_each_other(self):
        missions = metro.provisional("A", [100.0, 900.0, 1500.0], TOWARDS)
        self.assertEqual([(m["sens"], m["voie"]) for m in missions], [(1, 0), (-1, 1)])
        for mission in missions:
            self.assertEqual(mission["arrets"][0][2], 0)
            self.assertTrue((np.diff(mission["departs"]) >= 180).all())
            for before, after in zip(mission["arrets"], mission["arrets"][1:]):
                self.assertGreaterEqual(after[1] - before[2], metro.shortest(600.0, *metro.STOCK["A"][2:]))

    def test_funicular_cabins_stay_on_their_track(self):
        missions = metro.provisional("F2", [42.0, 490.0], TOWARDS)
        for way in (0, 1):
            trips = sorted((t, m) for m in range(len(missions)) if missions[m]["voie"] == way for t in missions[m]["departs"])
            directions = [missions[m]["sens"] for _, m in trips]
            self.assertTrue(all(a == -b for a, b in zip(directions, directions[1:])))
            # La cabine attend au terminus exactement jusqu'à son départ suivant
            (t0, a), (t1, b) = trips[:2]
            self.assertEqual(t0 + missions[a]["arrets"][-1][2], t1 + missions[b]["arrets"][0][1])

    def test_published_timetable_is_cut_to_built_stations(self):
        network = {"arrets": {str(i): {"nom": n} for i, n in enumerate(["Dehors", "Un", "Deux", "Loin"])}}
        line = {"horaires": {"0": [{"arrets": [0, 1, 2, 3], "arrivees": [0, 100, 200, 300], "departs": [0, 120, 220, 320],
                                    "courses": [18000, 18600]}]}}
        missions = metro.published(line, network, [{"nom": "Un"}, {"nom": "Deux"}], [100.0, 700.0], "A", TOWARDS)
        self.assertEqual(len(missions), 1)
        self.assertEqual(missions[0]["departs"], [18120, 18720])
        self.assertEqual([stop[0] for stop in missions[0]["arrets"]], [0, 1])
        self.assertEqual(missions[0]["arrets"][1][1], 80)

    def test_station_is_straight(self):
        trace = [(840500 + 400 * np.cos(a), 6520000 + 400 * np.sin(a)) for a in np.linspace(0, 2.5, 60)]
        stations = [{"nom": "Un", "x": trace[20][0], "y": trace[20][1]}, {"nom": "Deux", "x": trace[45][0], "y": trace[45][1]}]
        x, y, s, places = metro.course("D", trace, stations)
        for place in places:
            at = np.flatnonzero(abs(s - place) < metro.half_platform("D") - 5)
            line = np.polyfit(s[at], np.column_stack([x[at], y[at]]), 1)
            gap = np.hypot(x[at] - np.polyval(line[:, 0], s[at]), y[at] - np.polyval(line[:, 1], s[at]))
            self.assertLess(gap.max(), 0.15)

    def test_platforms_are_level_under_a_steep_hill(self):
        s = np.arange(0, 531, metro.STEP)
        x, y = 841900.0 - s, np.full(len(s), 6519500.0)
        hill = lambda px, py: 168.0 + 120.0 * float(np.clip((841800 - px) / 250, 0, 1))
        original, metro.ground = metro.ground, hill
        try:
            z = metro.altitudes("F2", x, y, s, [42.0, 490.0], [{"nom": "Bas"}, {"nom": "Haut"}])
        finally:
            metro.ground = original
        for place in (42.0, 490.0):
            level = z[abs(s - place) <= metro.half_platform("F2") + 2]
            self.assertLess(np.ptp(level), 0.02)
        self.assertLess(abs(np.diff(z)).max() / metro.STEP, metro.SLOPE + 0.01)
        self.assertGreater(min(hill(*p) - v for p, v in zip(zip(x, y), z)), 5.0)

    def test_point_in_building(self):
        ring = np.array([(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)], dtype=float)
        self.assertTrue(metro.Obstacles.contains(ring, (5, 5)))
        self.assertFalse(metro.Obstacles.contains(ring, (12, 5)))
        self.assertAlmostEqual(metro.Obstacles.distance(ring, np.array([12.0, 5.0])), 2.0)


if __name__ == "__main__":
    unittest.main()
