"""Contrôles du tramway, sans données. Lancement : python -m unittest discover tests (nécessite bpy et numpy)."""
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1] / "tools"
sys.path[:0] = [str(ROOT), str(ROOT / "rail"), str(ROOT / "blender")]
import passages  # noqa: E402
import prepare_tram as tram  # noqa: E402
import roads  # noqa: E402
import zones  # noqa: E402


def area(polygons) -> float:
    ring_area = lambda r: sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(r, r[1:] + r[:1])) / 2
    return sum(ring_area(ring) for polygon in polygons for ring in polygon)


class TramwayTest(unittest.TestCase):
    def network(self):
        names = ["Dehors", zones.TRAM_ENDS[0][0], zones.TRAM_ENDS[1][0], "Loin"]
        way = {"trace": [[0, 0], [4000, 0]], "arrets": [0, 1, 2, 3], "abscisses": [0, 1000, 2000, 4000]}
        back = {"trace": [[4000, 3], [0, 3]], "arrets": [3, 2, 1, 0], "abscisses": [0, 2000, 3000, 4000]}
        return {"arrets": {str(i): {"nom": n} for i, n in enumerate(names)},
                "lignes": {zones.TRAM_LINE: {"sens": {"Aller": way, "Retour": back}}}}

    def test_both_ways_cover_the_same_stretch(self):
        (_, before), (_, after) = zones.TRAM_ENDS
        for way in ("Aller", "Retour"):
            x = [p[0] for p in zones.tram_trace(self.network(), way)]
            self.assertAlmostEqual(min(x), 1000 - before, delta=11)
            self.assertAlmostEqual(max(x), 2000 + after, delta=11)

    def test_axis_is_between_the_tracks(self):
        x, y, half = tram.axis([(0, 0), (500, 0)], [(500, 4), (0, 4)])
        self.assertTrue(np.allclose(y, 2, atol=0.01) and np.allclose(half, 2, atol=0.01))
        self.assertTrue(np.allclose(np.diff(x), tram.STEP, atol=0.01))

    def test_bridge_goes_over_river_and_quay_walls(self):
        ground = np.full(300, 168.0)
        ground[100:200] = 162.0
        ground[90:100] = 164.0  # voie sur berge
        ground[98:100] = 170.0  # mur de quai
        wet = np.zeros(300, dtype=bool)
        wet[101:199] = True
        bridges = tram.crossings(wet, ground)
        self.assertEqual(len(bridges), 1)
        self.assertLess(bridges[0][0], 90)
        z = tram.profile(ground, bridges)
        self.assertTrue((z >= ground).all())
        self.assertGreater(z[100:200].min(), 167.9)
        self.assertLess(np.abs(np.diff(z)).max() / tram.STEP, 0.12)

    def test_building_is_split_around_the_track(self):
        x = np.arange(-50, 151, 2.5)
        track = np.column_stack([x, np.full(len(x), 50.0), np.full(len(x), 163.0), np.full(len(x), 1.5)])
        yard = [[70, 10], [70, 20], [80, 20], [80, 10], [70, 10]]
        building = {"properties": {"cleabs": "B", "altitude_minimale_toit": 190.0}, "geometry": {
            "type": "Polygon", "coordinates": [[[0, 0], [100, 0], [100, 100], [0, 100], [0, 0]], yard]}}
        other = {"properties": {"cleabs": "C"}, "geometry": {
            "type": "Polygon", "coordinates": [[[0, 200], [9, 200], [9, 209], [0, 200]]]}}
        low = {**building, "properties": {"cleabs": "D", "altitude_minimale_toit": 166.0}}
        beside, above, untouched = passages.open_above([building, other], track)
        wide = 2 * (1.5 + passages.MARGIN)
        self.assertIs(untouched, other)
        self.assertEqual(len(beside["geometry"]["coordinates"]), 2)
        self.assertAlmostEqual(area(beside["geometry"]["coordinates"]), 100 * 100 - 100 - 100 * wide, delta=1)
        self.assertAlmostEqual(area([above["geometry"]["coordinates"]]), 100 * wide, delta=1)
        self.assertEqual(above["properties"]["altitude_dessous"], 163 + passages.CLEARANCE)
        self.assertEqual(len(passages.open_above([low], track)), 1)  # rien au-dessus d'un bâtiment trop bas

    def test_footbridge_may_end_in_the_air(self):
        def section(nature, z):
            return roads.Section({"properties": {"nature": nature, "largeur_de_chaussee": None, "position_par_rapport_au_sol": "1"},
                                  "geometry": {"coordinates": [[0, 0, z], [30, 0, z]]}})
        for nature, z, expected in (("Sentier", 175.0, 175.0), ("Route à 1 chaussée", 175.0, 168 + roads.ROAD_LIFT), ("Sentier", 169.0, 168 + roads.ROAD_LIFT)):
            bridge = section(nature, z)
            roads.set_bridge_heights([bridge], lambda x, y: 168.0)
            self.assertAlmostEqual(bridge.node_heights[0], expected)


if __name__ == "__main__":
    unittest.main()
