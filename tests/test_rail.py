"""Contrôles de la voie ferrée sans téléchargement. Lancement : python3 tests/test_rail.py"""
import io
import json
import sys
import unittest
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools" / "ign"))
import fetch_rail as rail  # noqa: E402

LIGNE = ROOT / "data" / "rail" / "ligne.json"


def track(*coords, level="0"):
    return {"properties": {"position_par_rapport_au_sol": level, "nombre_de_voies": 1},
            "geometry": {"coordinates": [list(c) for c in coords]}}


class RailTest(unittest.TestCase):
    def test_route_is_shortest_continuous_and_covers_both_ends(self):
        features = [
            track((100, 0, 5), (0, 0, 5)),  # numérisé à l'envers
            track((100, 0, 5), (150, 80, 5), (200, 0, 5)),  # détour
            track((100, 0, 5), (200, 0, 5), level="-1"),
            track((200, 0, 5), (300, 0, 5)),
            track((200, 0, 5), (200, 500, 5)),  # autre branche
        ]
        points, sections = rail.chain(rail.route(features, (10, 3), (290, 3)))
        self.assertAlmostEqual(points[-1][0], 300)
        self.assertEqual({points[0][1], points[-1][1]}, {0, 300})
        self.assertLessEqual(max(b[0] - a[0] for a, b in zip(points, points[1:])), rail.PAS + 1e-6)
        self.assertEqual([s[:2] for s in sections], [(0, 100), (100, 200), (200, 300)])

    def test_disconnected_tracks_are_refused(self):
        with self.assertRaises(RuntimeError):
            rail.route([track((0, 0, 0), (9, 0, 0)), track((50, 0, 0), (90, 0, 0))], (0, 0), (90, 0))

    def test_profile_goes_straight_through_the_hill(self):
        path = [(track((0, 0, 0), (300, 0, 0)), False), (track((300, 0, 0), (500, 0, 0), level="-1"), False),
                (track((500, 0, 0), (800, 0, 0)), False)]
        points, sections = rail.chain(path)
        ground = [100 + p[0] * 0.01 + (60 if 300 <= p[0] < 500 else 0) for p in points]
        ground[5] += 5  # valeur isolée aberrante
        for p, z in zip(points, rail.rail_profile(points, sections, ground)):
            self.assertAlmostEqual(z, 100 + p[0] * 0.01, delta=0.3)

    def test_timetable_keeps_trains_of_a_typical_weekday(self):
        files = {
            "stop_times.txt": "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n"
                              "T,08:05:00,08:06:00,StopPoint:OCETrain TER-2,10\n"
                              "T,08:00:00,08:00:00,StopPoint:OCETrain TER-1,9\n"
                              "C,08:00:00,08:00:00,StopPoint:OCECar TER-1,0\n"
                              "C,08:30:00,08:30:00,StopPoint:OCECar TER-2,1\n",
            "trips.txt": "route_id,service_id,trip_id,trip_headsign\nR,S,T,42\nR,S,C,43\n",
            "routes.txt": "route_id,route_short_name,route_long_name\nR,C19,A - B\n",
            "calendar_dates.txt": "service_id,date,exception_type\nS,20270105,1\nS,20270109,1\n",
        }
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            for name, text in files.items():
                archive.writestr(name, text)
        with zipfile.ZipFile(buffer) as archive:
            result = rail.timetable(archive, {"1": "A", "2": "B"})
        self.assertEqual(result["jour"], "2027-01-05")
        self.assertEqual([(t["numero"], [a["gare"] for a in t["arrets"]]) for t in result["trains"]], [("42", ["A", "B"])])
        self.assertEqual(rail.typical_weekday(Counter({"20261222": 65, "20270105": 87, "20270107": 87})), "20270105")

    @unittest.skipUnless(LIGNE.exists(), "data/rail/ligne.json absent : lancer tools/ign/fetch_rail.py")
    def test_generated_line_is_plausible(self):
        data = json.loads(LIGNE.read_text(encoding="utf-8"))
        points = data["points"]
        for a, b in zip(points, points[1:]):
            self.assertGreater(b[0], a[0])
            self.assertLess(b[0] - a[0], rail.PAS + 0.1)
            self.assertAlmostEqual(((b[1] - a[1]) ** 2 + (b[2] - a[2]) ** 2) ** 0.5, b[0] - a[0], delta=0.05)
        controls = data["controles"]
        self.assertAlmostEqual(controls["longueur_entre_gares"], rail.LONGUEUR_PUBLIEE, delta=0.01 * rail.LONGUEUR_PUBLIEE)
        self.assertLess(abs(controls["pente_max_pour_mille"]), rail.PENTE_MAX)
        self.assertEqual(controls["gares_a_plus_de_20_m"], [])
        self.assertEqual(len(data["gares"]), 13)


if __name__ == "__main__":
    unittest.main()
