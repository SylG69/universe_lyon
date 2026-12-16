"""Contrôles du pipeline sans téléchargement. Lancement : python tests/test_pipeline.py"""
import tempfile
import struct
import os
import json
import math
import sys
import unittest
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "blender"))
import import_buildings_geojson as buildings  # noqa: E402
import roads  # noqa: E402
import terrain  # noqa: E402
from projection import CC46, LAMBERT_93, cc46_to_lambert93  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import zones  # noqa: E402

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

    def test_zones(self):
        lyon = zones.current(["script.py"])
        self.assertEqual((lyon["extent"], lyon["z_offset"], lyon["data"].name),
                         ((840000, 6519000, 843000, 6522000), 160.0, "data"))
        self.assertIs(zones.current(["blender", "--", "--zone", "fleurieux"]), zones.ZONES["fleurieux"])
        for argv in (["--zone"], ["--zone", "paris"]):
            with self.assertRaises(SystemExit):
                zones.current(argv)
        folders = [zone["data"] for zone in zones.ZONES.values()]
        self.assertEqual(len(set(folders)), len(folders))
        self.assertEqual(len(zones.extent_tiles(lyon["extent"])), 36)
        with self.assertRaises(ValueError):
            zones.extent_tiles((840000, 6519000, 843100, 6522000))

    def test_rail_tiles(self):
        # Voie droite vers l'ouest depuis la zone de Lyon, en tunnel entre 1 000 et 3 000 m
        line = {"points": [[s, 840500.0 - s, 6520250.0, 0.0] for s in range(0, 5001, 10)],
                "tunnels": [{"s_debut": 1000, "s_fin": 3000}]}
        found = zones.rail_tiles(line)
        self.assertEqual(len(set(found)), len(found))
        self.assertFalse(set(found) & set(zones.extent_tiles(zones.ZONES["lyon"]["extent"])))
        self.assertIn((19, 40), found)
        self.assertNotIn((17, 40), found)  # x de 838500 à 839000 : sous terre
        self.assertIn((11, 40), found)

    def test_ford_is_at_ground_level(self):
        properties = {"position_par_rapport_au_sol": "Gué ou radier", "largeur_de_chaussee": 3.0, "nature": "Chemin"}
        section = roads.Section({"properties": properties, "geometry": {
            "type": "LineString", "coordinates": [[X, Y, 10.0], [X + 10, Y, 10.0]]}})
        self.assertEqual(section.level, 0)

    def test_each_pond_keeps_its_own_level(self):
        def pond(x0, persistance="Permanent"):
            return {"properties": {"persistance": persistance},
                    "geometry": {"type": "Polygon", "coordinates": [square(x0, 20, x0 + 20, 40)]}}

        class Steps:  # deux étangs étagés, à 10 et 30 m
            @staticmethod
            def sample(x, y):
                return np.where(x < 50, 10.0, 30.0)

        bounds = {"xmin": 0, "ymin": 0, "xmax": 100, "ymax": 100}
        water = [pond(10), pond(70), pond(40, "Intermittent")]
        bodies = terrain.water_bodies(water, {"t": {"tile_bounds": bounds}}, lambda _: Steps, True)
        self.assertEqual([level for _, level, _ in bodies], [10, 30])
        ground, surface = terrain.create_terrain_and_water(
            "Etangs", Steps, bounds, 0, 0, 0, bodies, bpy.context.scene.collection)
        for vertex in surface.data.vertices:
            self.assertEqual(vertex.co.z, 10 if vertex.co.x < 50 else 30)
        self.assertEqual({round(v.co.z) for v in ground.data.vertices}, {7, 10, 27, 30})


class GlbTest(unittest.TestCase):
    def test_replace_images(self):
        """Les photos changent de taille sans décaler la géométrie rangée après elles."""
        import glb

        geometry = b"GEOMETRIE123"
        gltf = {"asset": {"version": "2.0"}, "images": [{"name": "a", "mimeType": "image/png", "bufferView": 0}],
                "bufferViews": [{"buffer": 0, "byteLength": 4}, {"buffer": 0, "byteOffset": 4, "byteLength": 12}],
                "buffers": [{"byteLength": 16}]}
        header = json.dumps(gltf).encode()
        header += b" " * (-len(header) % 4)
        with tempfile.TemporaryDirectory() as folder:
            path, photo = os.path.join(folder, "t.glb"), os.path.join(folder, "p.jpg")
            with open(photo, "wb") as f:
                f.write(b"\xff\xd8" + b"x" * 99)
            with open(path, "wb") as f:
                f.write(struct.pack("<4sIIII", b"glTF", 2, 44 + len(header), len(header), 0x4E4F534A) + header
                        + struct.pack("<II", 16, 0x004E4942) + b"\x89PNG" + geometry)
            glb.replace_images(path, {"a": photo})
            data = open(path, "rb").read()
        self.assertEqual(struct.unpack("<I", data[8:12])[0], len(data))
        size = struct.unpack("<I", data[12:16])[0]
        result = json.loads(data[20:20 + size])
        binary = data[28 + size:]
        view = result["bufferViews"][1]
        self.assertEqual(binary[view["byteOffset"]:view["byteOffset"] + view["byteLength"]], geometry)
        self.assertEqual(result["images"][0]["mimeType"], "image/jpeg")
        self.assertEqual(result["bufferViews"][0]["byteLength"], 101)


if __name__ == "__main__":
    unittest.main()
