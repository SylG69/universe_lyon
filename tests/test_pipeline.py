"""Contrôles du pipeline sans téléchargement. Lancement : python tests/test_pipeline.py"""
import math
import sys
import unittest
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "blender"))
import import_buildings_geojson as buildings  # noqa: E402
import roads  # noqa: E402
from projection import CC46, LAMBERT_93, cc46_to_lambert93  # noqa: E402

X, Y = 842000.0, 6519000.0


def rotated(points, angle=math.pi / 4):
    c, s = math.cos(angle), math.sin(angle)
    return [[X + x * c - y * s, Y + x * s + y * c] for x, y in points]


def square(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]


def collection_of(rings, crs="urn:ogc:def:crs:EPSG::2154", height=12):
    return {
        "crs": {"type": "name", "properties": {"name": crs}},
        "features": [{"properties": {"hauteur": height}, "geometry": {"type": "Polygon", "coordinates": rings}}],
    }


class PipelineTest(unittest.TestCase):
    def build(self, data):
        return buildings.create_buildings_object(data, "Test", bpy.context.scene.collection, X, Y, None)

    def test_courtyard_stays_open_and_faces_point_outwards(self):
        obj = self.build(collection_of([rotated(square(0, 0, 30, 20)), rotated(square(10, 5, 20, 15))]))
        polygons = obj.data.polygons
        self.assertAlmostEqual(sum(p.area for p in polygons if p.material_index == 1), 500, delta=0.1)
        self.assertAlmostEqual(sum(p.center.dot(p.normal) * p.area / 3 for p in polygons), 6000, delta=2)

    def test_wrong_coordinate_system_is_refused(self):
        with self.assertRaises(ValueError):
            self.build(collection_of([rotated(square(0, 0, 9, 9))], crs="urn:ogc:def:crs:EPSG::3946"))

    def test_bridge_is_a_closed_outward_volume(self):
        section = roads.Section({
            "properties": {"nature": "Route", "largeur_de_chaussee": 6, "position_par_rapport_au_sol": "1"},
            "geometry": {"coordinates": [[0, 0, 0], [60, 0, 0], [100, 30, 0]]},
        })
        section.node_heights, section.is_end = [10, 12], [True, True]
        builder = roads.MeshBuilder({"xmin": -999, "xmax": 999, "ymin": -999, "ymax": 999})
        roads.add_bridge(builder, section)
        v, t = np.concatenate(builder.verts), np.concatenate(builder.faces)
        normals = np.cross(v[t[:, 1]] - v[t[:, 0]], v[t[:, 2]] - v[t[:, 0]])
        volume = np.einsum("ij,ij->i", v[t[:, 0]], normals).sum() / 6
        self.assertAlmostEqual(volume, 110 * (10 * 1 + 2 * 0.25), delta=1)

    def test_projection_round_trip(self):
        x, y = CC46.forward(*LAMBERT_93.inverse(X, Y))
        self.assertLess(abs(x - 1842000), 1000)
        np.testing.assert_allclose(cc46_to_lambert93(x, y), (X, Y), atol=1e-3)


if __name__ == "__main__":
    unittest.main()
