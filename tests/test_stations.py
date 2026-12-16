"""Contrôles des stations de métro, sans téléchargement ni Blender. Lancement : python tests/test_stations.py"""
import math
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "blender"))
import stations  # noqa: E402

# Extrait de reseau.json (SYTRAL Mobilités, Licence Ouverte 2.0)
ACCES = [[841949.54, 6519461.6], [841915.28, 6519489.17], [841894.23, 6519450.17], [841918.05, 6519437.14]]
NETWORK = {
    "arrets": {"33264": {"x": 841964.54, "y": 6519478.54, "acces": ACCES}, "33265": {"x": 841961.0, "y": 6519470.27, "acces": ACCES}},
    "lignes": {"D": {"sens": {"Aller": {"trace": [
        [841813.24, 6519516.42], [841863.23, 6519507.25], [841912.74, 6519498.17], [841983.44, 6519485.2], [842021.35, 6519477.19]]}}}},
}
RECIPE = stations.STATIONS["vieux_lyon"]
STEP_MAX = 0.21  # contremarche d'escalier mécanique, la plus haute admise
HEADROOM = 2.2
SHOULDERS = 0.3  # rayon du personnage


class Ground:
    """Hauteurs des surfaces à la verticale d'un point, par lancer de rayon."""

    def __init__(self, model):
        self.triangles = np.array(model.triangles())
        a, b, c = self.triangles.transpose(1, 0, 2)
        self.normals = np.cross(b - a, c - a)
        flat = np.abs(self.normals[:, 2]) > 1e-9
        self.triangles, self.normals = self.triangles[flat], self.normals[flat]
        self.low, self.high = self.triangles[:, :, :2].min(1), self.triangles[:, :, :2].max(1)

    def along(self, start, end):
        """Les seules surfaces proches d'un segment, pour aller vite."""
        near = object.__new__(Ground)
        keep = ((self.low <= np.maximum(start, end) + 1) & (self.high >= np.minimum(start, end) - 1)).all(1)
        near.triangles, near.normals, near.low, near.high = (v[keep] for v in (self.triangles, self.normals, self.low, self.high))
        return near

    def at(self, x, y):
        """Retourne (sols, plafonds) : faces tournées vers le haut, vers le bas."""
        near = ((self.low <= (x, y)) & (self.high >= (x, y))).all(1)
        (a, b, c), normals = self.triangles[near].transpose(1, 0, 2), self.normals[near]

        def side(p, q):
            return (q[:, 0] - p[:, 0]) * (y - p[:, 1]) - (q[:, 1] - p[:, 1]) * (x - p[:, 0])
        inside = np.stack([side(a, b), side(b, c), side(c, a)]) * np.sign(normals[:, 2])
        hit = (inside >= -1e-9).all(0)
        a, normals = a[hit], normals[hit]
        z = a[:, 2] - ((x - a[:, 0]) * normals[:, 0] + (y - a[:, 1]) * normals[:, 1]) / normals[:, 2]
        return z[normals[:, 2] > 0], z[normals[:, 2] < 0]


class StationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model, cls.origin, cls.direction = stations.build(RECIPE, NETWORK)
        cls.markers = {name: np.array(m[0]) for name, m in cls.model.markers.items()}
        cls.ground = Ground(cls.model)

    def walk(self, *points):
        """Suit le chemin tous les 5 cm, à trois largeurs d'épaule ; retourne la hauteur d'arrivée."""
        arrivals = []
        for shoulder in (-SHOULDERS, 0, SHOULDERS):
            height = points[0][2]
            for start, end in zip(points, points[1:]):
                (x0, y0), (x1, y1) = start[:2], end[:2]
                length = math.dist((x0, y0), (x1, y1))
                count = math.ceil(length / 0.05)
                ground = self.ground.along((x0, y0), (x1, y1))
                for i in range(count + 1):
                    t = i / count
                    x = x0 + (x1 - x0) * t - (y1 - y0) / length * shoulder + 1e-4
                    y = y0 + (y1 - y0) * t + (x1 - x0) / length * shoulder + 1e-4
                    floors, ceilings = ground.at(x, y)
                    reachable = floors[floors <= height + 0.6]
                    self.assertTrue(len(reachable), f"pas de sol en {x:.2f}, {y:.2f}")
                    floor = reachable.max()
                    self.assertLessEqual(abs(floor - height), STEP_MAX, f"marche trop haute en {x:.2f}, {y:.2f} ({height:.2f} -> {floor:.2f})")
                    height = floor
                    above = ceilings[ceilings > height + 0.05]
                    self.assertTrue(len(above), f"pas de plafond en {x:.2f}, {y:.2f}")
                    self.assertGreaterEqual(above.min() - height, HEADROOM, f"trop bas en {x:.2f}, {y:.2f}")
            arrivals.append(height)
        return arrivals

    def test_every_platform_is_reachable_from_the_street(self):
        m = self.markers
        start = m["ACCES_DOYENNE"] - (0.5, 0, 0)
        gate = -18.95  # milieu du premier passage
        for i in (1, 2, 3):
            top, bottom = m[f"GRAND_ESCALATOR_{i}_HAUT"], m[f"GRAND_ESCALATOR_{i}_BAS"]
            arrival = self.walk(start, (-22, gate), (-26, gate), (-46, gate + 1), (-46, top[1]), top, bottom, (14, bottom[1]))
            self.assertAlmostEqual(max(arrival), min(arrival))
        mezzanine = m["APPARITION_MEZZANINE"]
        for ident in ("33264", "33265"):
            side = np.sign(m[f"QUAI_{ident}_EST"][1])
            end = m[f"APPARITION_QUAI_{ident}"]
            stairs = self.walk(mezzanine, (14.5, side * 4.7), (10.6, side * 4.7), (-1, side * 4.7), (-2, side * 5.5), end)
            top, bottom = m[f"ESCALATOR_{ident}_HAUT"], m[f"ESCALATOR_{ident}_BAS"]
            escalator = self.walk(mezzanine, (14.5, top[1]), top, bottom, (-2, side * 5.5), end)
            for height in stairs + escalator:
                self.assertAlmostEqual(height, end[2])
            for x in (m[f"QUAI_{ident}_OUEST"][0] + 1, -1):  # tout le quai, bande d'éveil comprise
                self.walk(end, (x, end[1]))

    def test_every_entrance_reaches_the_hall(self):
        m = self.markers
        hall = m["ASCENSEUR_1_RUE"]
        carries, tramassac, mourguet = (m[f"ACCES_{n}"] for n in ("CARRIES", "TRAMASSAC", "MOURGUET"))
        passage = carries[0] - 0.675
        self.walk(hall, (passage, -12), (passage, carries[1] - 0.2))
        gate = -54  # milieu du passage central
        self.walk((-54, -22, hall[2]), (gate, -27), (gate, tramassac[1]), (tramassac[0] + 0.2, tramassac[1]))
        self.walk((-54, -22, hall[2]), (gate, -27), (gate, mourguet[1] + 8.6), (mourguet[0], mourguet[1] + 8.6), (mourguet[0], mourguet[1] + 0.2))

    def test_markers_match_official_positions(self):
        dx, dy = self.direction
        self.assertAlmostEqual(math.degrees(math.atan2(dy, dx)), -10.4, delta=0.1)
        for name, expected, altitude in zip(RECIPE["acces"], ACCES, RECIPE["altitude_acces"]):
            x, y, z = self.markers[f"ACCES_{name}"]
            found = (self.origin[0] + x * dx - y * dy, self.origin[1] + x * dy + y * dx)
            self.assertLess(math.dist(found, expected), 0.01)
            self.assertAlmostEqual(z + stations.ALTITUDE, altitude)

    def test_train_fits_between_platforms(self):
        train = stations.RAME
        positions = [self.markers[f"RAME_{ident}"] for ident, _ in RECIPE["quais"]]
        self.assertGreater(abs(positions[0][1] - positions[1][1]), train["largeur"] + 0.5)  # croisement
        for (ident, _), position in zip(RECIPE["quais"], positions):
            west, east = self.markers[f"QUAI_{ident}_OUEST"], self.markers[f"QUAI_{ident}_EST"]
            self.assertAlmostEqual(abs(west[1] - position[1]), train["largeur"] / 2 + stations.JEU_QUAI)
            self.assertAlmostEqual(west[2] - position[2], train["plancher"])
            self.assertLess(west[0], position[0] - train["longueur"] / 2)
            self.assertGreater(east[0], position[0] + train["longueur"] / 2)
            for x in np.arange(self.markers["TUNNEL_OUEST"][0] + 0.5, self.markers["TUNNEL_EST"][0] - 0.5, 1.0):
                _, ceilings = self.ground.at(x + 0.013, position[1])
                above = ceilings[ceilings > position[2]]
                self.assertGreater(above.min() - position[2], train["hauteur"] + 0.3)
        self.assertEqual(self.model.markers["RAME_33265"][1], (-1, 0))  # circulation à gauche
        self.assertEqual(self.model.markers["RAME_33264"][1], (1, 0))

    def test_envelope_is_closed_and_faces_the_player(self):
        model = stations.Model()
        model.carve([(0, 4, 0, 3, 0, 3, "A", "s", "m", "p"), (4, 6, 1, 2, 0, 2, "A", "s", "m", "p")],
                    openings=[(0, 6, 1, 2, 0, 2)])
        center = np.array([2, 1.5, 1.5])
        area = 0
        for face in (f for faces in model.faces.values() for f in faces):
            a, b, c = np.array(face[:3])
            normal = np.cross(b - a, c - a)
            area += np.linalg.norm(normal)
            if max(p[0] for p in face) <= 4:
                self.assertGreater(normal.dot(center - a), 0)
        self.assertAlmostEqual(area, 2 * (12 + 12 + 9) - 2 + 2 * (2 + 4))  # le bout ouvert n'est pas compté

    def test_without_openstreetmap(self):
        model, _, _ = stations.build(RECIPE, NETWORK, use_osm=False)
        self.assertAlmostEqual(model.markers["QUAI_33264_OUEST"][0][0], -RECIPE["repli"]["longueur_quai"])
        names, reference = ({n for n in m.markers if not n.startswith("LUMIERE")} for m in (model, self.model))
        self.assertEqual(names, reference)

    def test_budget(self):
        self.assertLess(len(self.model.triangles()), 30000)
        self.assertLessEqual({material for _, material in self.model.faces}, set(stations.MATERIALS))


if __name__ == "__main__":
    unittest.main()
