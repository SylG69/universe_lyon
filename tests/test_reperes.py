"""Contrôles de la géométrie des repères (église de Fleurieux), sans Blender. Lancement : python3 tests/test_reperes.py"""
import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "blender"))
import reperes as r  # noqa: E402

# Contour BD TOPO de l'église (BATIMENT0000000236044657), Lambert 93
CONTOUR = [(828200.6, 6527629.7), (828209.9, 6527628.2), (828210.5, 6527628.1), (828210.2, 6527625.2),
           (828214.5, 6527624.5), (828217.7, 6527627.3), (828222.0, 6527626.9), (828222.8, 6527634.3),
           (828219.8, 6527638.2), (828209.2, 6527639.4), (828208.8, 6527636.1), (828198.0, 6527637.1),
           (828197.3, 6527630.2)]


def to_local(x: float, y: float) -> tuple:
    """Inverse de reperes.to_world pour le plan."""
    t = math.radians(r.EGLISE["angle"])
    dx, dy = x - r.EGLISE["origine"][0], y - r.EGLISE["origine"][1]
    return math.cos(t) * dx + math.sin(t) * dy, -math.sin(t) * dx + math.cos(t) * dy


def inside(point, contour, margin) -> bool:
    """Point dans un polygone convexe, avec une marge (m)."""
    sign = 0
    for (ua, va), (ub, vb) in zip(contour, contour[1:] + contour[:1]):
        cross = (ub - ua) * (point[1] - va) - (vb - va) * (point[0] - ua)
        length = math.hypot(ub - ua, vb - va)
        if length and cross / length < -margin:
            return False
        sign += 1
    return True


def area_vector(faces) -> list:
    """Somme des vecteurs d'aire : nulle pour un solide fermé."""
    total = [0.0, 0.0, 0.0]
    for _, poly in faces:
        for a, b in zip(poly, poly[1:] + poly[:1]):
            total[0] += (a[1] - b[1]) * (a[2] + b[2]) / 2
            total[1] += (a[2] - b[2]) * (a[0] + b[0]) / 2
            total[2] += (a[0] - b[0]) * (a[1] + b[1]) / 2
    return total


def volume(faces) -> float:
    """Volume par la divergence : positif seulement si toutes les faces sont tournées vers l'extérieur."""
    total = 0.0
    for _, poly in faces:
        a = poly[0]
        for b, c in zip(poly[1:], poly[2:]):
            total += (a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0]) + a[2] * (b[0] * c[1] - b[1] * c[0])) / 6
    return total


class ReperesTest(unittest.TestCase):
    def test_box_is_closed_and_faces_outward(self):
        solid = r.box((0, 2), (0, 3), (0, 4), "Repere_Enduit")
        self.assertEqual(len(solid), 6)
        self.assertAlmostEqual(volume(solid), 24.0)
        self.assertTrue(all(abs(c) < 1e-9 for c in area_vector(solid)))

    def test_gable_volume(self):
        solid = r.gable((0, 10), (0, 6), 5.0, 8.0, "Repere_Enduit", "Repere_Tuile")
        self.assertAlmostEqual(volume(solid), 10 * 6 * 3 / 2)
        self.assertEqual({m for m, _ in solid}, {"Repere_Enduit", "Repere_Tuile"})

    def test_pointed_arch_and_portal(self):
        arch = r.pointed_arch(3.2, 2.3)
        self.assertAlmostEqual(max(z for _, z in arch), 2.3 + 3.2 * math.sqrt(3) / 2)  # arc équilatéral
        self.assertAlmostEqual(max(v for v, _ in arch), 1.6)
        solid = r.portal(0.0)
        self.assertGreater(volume(solid), 0.0)
        self.assertEqual({m for m, _ in solid}, {"Repere_PierreDoree", "Repere_Porte"})

    def test_church_uses_known_materials_with_distinct_walls_and_roofs(self):
        faces = r.church(17.0)
        used = {m for m, _ in faces}
        self.assertLessEqual(used, set(r.TEINTES))
        self.assertTrue({"Repere_Enduit", "Repere_Tuile", "Repere_Ardoise", "Repere_PierreDoree"} <= used)
        self.assertEqual(max(p[2] for _, poly in faces for p in poly), 17.0)  # pointe du clocher
        self.assertTrue(all(len(poly) >= 3 for _, poly in faces))

    def test_tower_apex_follows_bdtopo_altitude(self):
        # Sol à 350,2 m, pointe à 369,2 m : clocher de 19 m au-dessus du sol
        self.assertAlmostEqual(r.EGLISE["sommet_clocher"] - 350.2, 19.0)

    def test_model_footprint_follows_bdtopo_contour(self):
        zones = [[(u, v) for u, v in ((0, -3.6), (10.9, -3.6), (10.9, 3.6), (0, 3.6))], r.CHOEUR["contour"],
                 [(13.4, -7.4), (20.7, -7.4), (20.7, -4.2), (13.4, -4.2)]]
        for x, y in CONTOUR:
            point = to_local(x, y)
            self.assertTrue(any(inside(point, zone, 0.8) for zone in zones), f"{point} hors du modèle")

    def test_to_world(self):
        origin = r.EGLISE["origine"]
        self.assertEqual(r.to_world((0, 0, 5.0), origin, -6.0), (*origin, 5.0))
        x, y, _ = r.to_world((10.0, 0, 0), origin, -6.0)
        self.assertAlmostEqual(math.degrees(math.atan2(y - origin[1], x - origin[0])), -6.0)
        self.assertAlmostEqual(math.dist((x, y), origin), 10.0)
        u, v = to_local(*r.to_world((7.0, -2.0, 0), origin, -6.0)[:2])
        self.assertAlmostEqual(u, 7.0)
        self.assertAlmostEqual(v, -2.0)

    def test_church_replaces_only_its_building(self):
        features = [{"properties": {"cleabs": r.EGLISE["cleabs"]}}, {"properties": {"cleabs": "AUTRE"}}]
        self.assertEqual(r.without_replaced(features), [features[1]])

    def test_srgb_to_linear(self):
        self.assertEqual(r.srgb_to_linear("#000000"), (0.0, 0.0, 0.0))
        self.assertAlmostEqual(r.srgb_to_linear("#FFFFFF")[1], 1.0)
        self.assertAlmostEqual(r.srgb_to_linear("#808080")[0], 0.2158, places=3)

    def test_palette_is_valid_hex(self):
        for name, color in r.TEINTES.items():
            self.assertRegex(color, r"^#[0-9A-F]{6}$", name)


if __name__ == "__main__":
    unittest.main()
