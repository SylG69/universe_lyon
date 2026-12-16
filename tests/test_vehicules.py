"""Contrôles des véhicules générés. Lancement : python tests/test_vehicules.py"""
import sys
import unittest
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "blender"))
import vehicules  # noqa: E402

RECIPE = vehicules.VEHICULES["metro_d"]


def triangles(name):
    """Points (triangle, sommet, axe) dans le repère de la voiture, et teinte de chaque triangle."""
    obj = bpy.data.objects[name]
    points = np.array([v.co[:] for v in obj.data.vertices]) + np.array(obj.location)
    faces = np.array([p.vertices[:] for p in obj.data.polygons])
    return points[faces], np.array([c.color[:3] for c in obj.data.color_attributes["Teinte"].data])[::3]


def facing(corners):
    """Sens des faces par rapport au centre de la section : positif vers l'extérieur."""
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    middle = corners.mean(axis=1) - [0, 0, 2.0]
    middle[:, 1] = np.where(abs(middle[:, 1]) > 7.5, middle[:, 1] - np.sign(middle[:, 1]) * 7.5, 0)
    return (normals * middle).sum(axis=1) / np.linalg.norm(normals, axis=1)


class VehiclesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        vehicules.build("metro_d", RECIPE)

    def test_dimensions(self):
        bpy.context.view_layer.update()
        corners = np.array([o.matrix_world @ v.co for o in bpy.data.objects if o.type == "MESH" for v in o.data.vertices])
        size = corners.max(axis=0) - corners.min(axis=0)
        for found, expected in zip(size, (2.89, 36.17, 3.45)):
            self.assertAlmostEqual(found, expected, delta=0.02)
        self.assertAlmostEqual(corners[:, 2].min(), 0, delta=0.01)  # les pneus touchent la piste

    def test_names_and_origins(self):
        for name in ("Voiture_1", "Voiture_2", "Attelage_1", "Phares_Av", "Feux_Av", "Phares_Ar", "Feux_Ar"):
            self.assertIn(name, bpy.data.objects)
        self.assertEqual(sum(o.name.startswith("Porte_") for o in bpy.data.objects), 24)
        self.assertGreater(bpy.data.objects["Voiture_1"].location.y, 0)  # la voiture 1 est devant
        door = bpy.data.objects["Porte_1_1_D_Av"]
        np.testing.assert_allclose(door.location, (1.435, 5.05 + 0.375, 1.10), atol=1e-3)
        wheels = bpy.data.objects["Essieu_1_2_1"]
        self.assertEqual(wheels.parent.name, "Bogie_1_2")
        points = np.array([v.co[:] for v in wheels.data.vertices])
        np.testing.assert_allclose(points.max(axis=0) + points.min(axis=0), 0, atol=1e-3)  # l'axe passe par l'origine
        self.assertAlmostEqual(points[:, 2].max(), RECIPE["bogies"]["rayon"], places=3)

    def test_faces_point_the_right_way(self):
        paint = [vehicules.TEINTES[k][1] for k in ("ivoire", "petrole", "safran", "vitre", "vitre_loin")]
        for name in ("Caisse_1_N0", "Caisse_1_N1", "Caisse_2_N2"):
            corners, colors = triangles(name)
            shell = np.any([np.isclose(colors, c, atol=1e-4).all(axis=1) for c in paint], axis=0)
            self.assertGreater(facing(corners[shell]).min(), 0, name)
        corners, colors = triangles("Interieur_1_N0")
        for key in ("caisson", "plafond"):
            self.assertLess(facing(corners[np.isclose(colors, vehicules.TEINTES[key][1], atol=1e-4).all(axis=1)]).max(), 0, key)

    def test_doorways_and_aisle_are_clear(self):
        doors, floor = RECIPE["portes"], RECIPE["plancher"]
        corners, _ = triangles("Interieur_1_N0")
        low, high = corners.min(axis=1), corners.max(axis=1)

        def obstacles(x0, x1, y0, y1):
            return int((np.all(low < [x1, y1, floor + 1.85], axis=1) & np.all(high > [x0, y0, floor + 0.05], axis=1)).sum())
        for center in (-5.05, 0.0, 5.05):
            half = doors["largeur"] / 2 - 0.02
            self.assertEqual(obstacles(0.80, 1.60, center - half, center + half), 0)
            self.assertEqual(obstacles(-1.60, -0.80, center - half, center + half), 0)
        self.assertEqual(obstacles(0.10, 0.70, -7.9, 7.9), 0)  # couloir, à droite des barres centrales

    def test_budget_and_valid_meshes(self):
        levels = vehicules.statistics()
        for level, most in enumerate((60000, 8000, 2000)):
            self.assertLess(levels[level][0], most)
        self.assertLessEqual(len(set().union(*(names for *_, names in levels.values()))), 6)
        for mesh in bpy.data.meshes:
            self.assertFalse(mesh.validate(), mesh.name)


if __name__ == "__main__":
    unittest.main()
