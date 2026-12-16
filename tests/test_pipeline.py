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
import leveling  # noqa: E402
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


class LevelingTest(unittest.TestCase):
    BOUNDS = {"xmin": 0, "ymin": 0, "xmax": 100, "ymax": 100}

    @staticmethod
    def street(points, width=6.0):
        return roads.Section({
            "properties": {"nature": "Route à 1 chaussée", "largeur_de_chaussee": width, "position_par_rapport_au_sol": "0"},
            "geometry": {"coordinates": [[x, y, 0] for x, y in points]}})

    @staticmethod
    def ground(height, x0=-50.0, x1=150.0):
        """MNT de 50 cm avec 2 cm de bruit, le même partout où deux tuiles se recouvrent."""
        noise = np.random.default_rng(1).normal(0, 0.02, (600, 800))
        x, y = np.meshgrid(np.arange(x0 + 0.25, x1, 0.5), np.arange(-49.75, 150, 0.5))
        rows, cols = np.round((y + 50) * 2).astype(int), np.round((x + 50) * 2).astype(int)
        return terrain.Elevation.from_grid(height(x, y) + noise[rows, cols], x0 + 0.25, -49.75, 0.5, 0.5)

    def level(self, height, streets, bodies=()):
        raw = self.ground(height)
        profiles = leveling.street_profiles(streets, {"t": {"tile_bounds": self.BOUNDS}}, lambda _: raw)
        return leveling.prepare(raw, bodies, profiles)

    def test_bumpy_street_becomes_flat_across_and_keeps_its_slope(self):
        bumps = lambda x, y: 100 + 0.1 * x + 0.3 * np.sin(x * 1.3) * np.cos(y * 1.1)  # noqa: E731
        result = self.level(bumps, [self.street([(0, 50), (100, 50)])])
        along = np.arange(10, 91, 2.0)
        across = np.array([result.sample_mesh(along, np.full(along.size, y)) for y in (47.0, 50.0, 53.0)])
        self.assertLess(np.ptp(across, axis=0).max(), 0.01)
        np.testing.assert_allclose(across[1], 100 + 0.1 * along, atol=0.1)

    def test_wall_beside_the_street_is_kept(self):
        quay = lambda x, y: np.where(y > 55, 105.0, 100.0)  # noqa: E731
        result = self.level(quay, [self.street([(0, 50), (100, 50)])])
        self.assertAlmostEqual(float(result.sample(50, 58)), 105, delta=0.2)
        self.assertAlmostEqual(float(result.sample(50, 52)), 100, delta=0.1)

    def test_river_is_not_filled_by_a_street(self):
        water = [{"geometry": {"type": "Polygon", "coordinates": [square(0, 55, 100, 100)]}}]
        result = self.level(lambda x, y: np.where(y > 54, 100.0, 100.8), [self.street([(0, 50), (100, 50)])],
                            [(water, 100.0, 0)])
        self.assertLess(float(result.sample(50, 58)), 100.1)
        self.assertGreater(float(result.sample(50, 52)), 100.5)

    def test_streets_meet_at_the_same_height(self):
        raw = self.ground(lambda x, y: 100 + np.sin(x / 3) + np.cos(y / 4))
        streets = [self.street([(0, 50), (50, 50)]), self.street([(50, 50), (100, 50)]), self.street([(50, 50), (50, 0)])]
        a, b, c = leveling.street_profiles(streets, {"t": {"tile_bounds": self.BOUNDS}}, lambda _: raw)
        self.assertAlmostEqual(a.z[-1], b.z[0])
        self.assertAlmostEqual(a.z[-1], c.z[0])

    def test_steep_street_has_no_step_at_crossings(self):
        result = self.level(lambda x, y: 100 + 0.15 * x, [
            self.street([(0, 50), (50, 50)]), self.street([(50, 50), (100, 50)]), self.street([(50, 50), (50, 0)])])
        along = np.arange(10, 91, 2.0)
        height = result.sample_mesh(along, np.full(along.size, 50.0))
        self.assertLess(np.abs(np.diff(height, 2)).max(), 0.05)

    def test_neighbouring_tiles_share_their_edge(self):
        height = lambda x, y: 100 + 0.2 * np.sin(x) + 0.2 * np.cos(y)  # noqa: E731
        west, east = self.ground(height), self.ground(height, 50.0, 250.0)
        manifest = {"w": {"tile_bounds": self.BOUNDS}, "e": {"tile_bounds": {**self.BOUNDS, "xmin": 100, "xmax": 200}}}
        profiles = leveling.street_profiles(
            [self.street([(10, 20), (190, 80)])], manifest, {"w": west, "e": east}.get)
        y = np.arange(0, 101, 2.0)
        edge = [leveling.prepare(raw, [], profiles).sample(np.full(y.size, 100.0), y) for raw in (west, east)]
        np.testing.assert_allclose(edge[0], edge[1], atol=1e-4)

    def test_street_profile_continues_into_the_next_zone(self):
        height = lambda x, y: 100 + 0.2 * np.sin(x) + 0.05 * x  # noqa: E731
        raw = {"w": self.ground(height), "e": self.ground(height, 50.0, 250.0)}
        east = {"tile_bounds": {**self.BOUNDS, "xmin": 100, "xmax": 200}}
        manifests = {"w": {"tile_bounds": self.BOUNDS}}, {"w": {"tile_bounds": self.BOUNDS}, "e": east}
        alone, both = (leveling.street_profiles([self.street([(0, 50), (200, 50)])], m, raw.get)[0] for m in manifests)
        near_edge = alone.along <= 100
        np.testing.assert_allclose(alone.z[near_edge], both.z[near_edge], atol=1e-3)


class TexturedTest(unittest.TestCase):
    WALL = np.array([[0, 0, 0], [10, 0, 0], [10, 0, 5], [0, 0, 5]], dtype=float)

    def test_surface_type_survives_the_geometry_element(self):
        import xml.etree.ElementTree as ET

        import citygml
        xml = "<m>" + "".join(
            f"<{k}><lod2MultiSurface><MultiSurface><Polygon/></MultiSurface></lod2MultiSurface></{k}>"
            for k in ("WallSurface", "RoofSurface", "GroundSurface")) + "</m>"
        self.assertEqual([kind for _, kind in citygml._polygons(ET.fromstring(xml))], ["WallSurface", "RoofSurface"])

    def test_streaked_photo_is_detected(self):
        import batch_textured_to_glb as textured
        good = np.array([[0, 0], [1, 0], [1, 1], [0, 1]], dtype=float)
        self.assertFalse(textured.is_streaked(self.WALL, good, (200, 100)))
        self.assertTrue(textured.is_streaked(self.WALL, good * (1, 0.01), (200, 100)))
        self.assertFalse(textured.is_streaked(self.WALL / 10, good * (1, 0.01), (200, 100)))

    def test_surface_without_type_uses_its_slope(self):
        import batch_textured_to_glb as textured
        floor = self.WALL[:, [0, 2, 1]]
        self.assertFalse(textured.is_roof(self.WALL, ""))
        self.assertTrue(textured.is_roof(floor, ""))
        self.assertFalse(textured.is_roof(floor, "WallSurface"))

    def test_only_ordinary_buildings_get_calculated_facades(self):
        from types import SimpleNamespace

        import batch_textured_to_glb as textured

        def ordinary(source, height, is_bridge=False):
            return textured.is_ordinary(SimpleNamespace(
                source=source, is_bridge=is_bridge, min=np.zeros(3), max=np.array([20.0, 20.0, height])))

        self.assertTrue(ordinary("LYON_5EME_BATI_2018.gml", 25))
        self.assertFalse(ordinary("LYON_5EME_BATI_2018.gml", 101))
        self.assertFalse(ordinary("LYON_5EME_BATI_REMARQUABLE_2018.gml", 25))
        self.assertFalse(ordinary("LYON_5EME_PONT_2018.gml", 5, is_bridge=True))

    def test_small_parts_are_not_drawn_as_stone(self):
        from types import SimpleNamespace

        import batch_textured_to_glb as textured
        parts = SimpleNamespace(polygons=[(None, [self.WALL / 10], [None], ""), (None, [self.WALL], [None], "")])
        obj = textured.create_city_object(
            "Pont", [parts], SimpleNamespace(place=lambda name, objects: {}), np.zeros(3), bpy.context.scene.collection)
        names = [obj.data.materials[p.material_index].name for p in obj.data.polygons]
        self.assertEqual(names, ["Mat_Detail"] * 2 + ["Mat_Building_Wall"] * 2)

    def oblique_photo(self, ring):
        """Photo prise d'avion depuis le sud, à 45 degrés, sans redressement : 20 pixels par mètre."""
        right, up = np.array([1, 0, 0]), np.array([0, 1, 1]) / np.sqrt(2)
        pixels = np.column_stack([ring @ right, ring @ up]) * 20
        return (pixels - pixels.min(axis=0) + 10) / (400, 400)

    def test_camera_direction_is_read_from_the_photo(self):
        import masking
        uv = self.oblique_photo(self.WALL)
        np.testing.assert_allclose(
            masking.camera_direction(self.WALL, uv, (400, 400)), np.array([0, -1, 1]) / np.sqrt(2), atol=1e-6)
        flat = self.WALL[:, [0, 2]] / 10  # photo redressée, prise du sol
        self.assertIsNone(masking.camera_direction(self.WALL, flat, (400, 400)))

    def test_neighbour_is_erased_from_the_photo(self):
        from types import SimpleNamespace

        import masking
        # Toit plat à 4 m de haut, 2 m devant la moitié gauche du mur : il cache jusqu'à 2 m de haut
        roof = np.array([[-5, -9, 4], [5, -9, 4], [5, -2, 4], [-5, -2, 4]], dtype=float)
        around = masking.Surroundings([SimpleNamespace(
            center=roof.mean(axis=0), polygons=[(None, [roof], None, "RoofSurface"), (None, [self.WALL], None, "WallSurface")])])
        uv = self.oblique_photo(self.WALL)
        visible, patch = around.inspect(self.WALL, uv, (400, 400))
        self.assertAlmostEqual(visible, 0.8, delta=0.08)

        pixels = np.full((400, 400, 4), (0.8, 0.8, 0.7, 1.0), dtype=np.float32)
        row, left, right = int((uv[0, 1] + 0.02) * 400), int((uv[0, 0] + 0.1) * 400), int((uv[1, 0] - 0.1) * 400)
        pixels[row, [left, right]] = (0.7, 0.2, 0.1, 1.0)  # tuile à gauche, porte à droite
        patch.erase(pixels)
        np.testing.assert_allclose(pixels[row, left], (0.8, 0.8, 0.7, 1.0), atol=1e-5)
        np.testing.assert_allclose(pixels[row, right], (0.7, 0.2, 0.1, 1.0), atol=1e-5)

        hidden = masking.Surroundings([SimpleNamespace(
            center=roof.mean(axis=0), polygons=[(None, [roof * (9, 1, 2)], None, "RoofSurface")])])
        self.assertEqual(hidden.inspect(self.WALL, uv, (400, 400))[0], 0.0)


class FacadesTest(unittest.TestCase):
    WALL = TexturedTest.WALL  # 10 m de long, 5 m de haut

    def test_windows_fit_the_real_wall(self):
        import facades
        for length, height in ((10, 5), (23.7, 18.2), (3, 3), (7.3, 60)):
            floors, bay, storey = facades.wall_grid(length, height)
            self.assertAlmostEqual(length / bay, round(length / bay))
            self.assertAlmostEqual((floors - 1 + facades.GROUND_STOREY) * storey, height)
            self.assertTrue(2 < bay < 4.4 and 2 < storey < 4.2, (bay, storey))
        self.assertEqual(facades.wall_grid(1.0, 12)[:2], (0, 0.0))

    def test_wall_is_measured_in_metres_from_the_ground(self):
        import facades
        gable = np.vstack([self.WALL, [[0, 0, 5]]])
        gable[2:] = [10, 0, 5], [5, 0, 9], [0, 0, 5]
        uv, (bay, eave) = facades.wall_layout(gable, gable, -1.0)
        np.testing.assert_allclose(sorted(uv[:, 0]), [0, 0, 5, 10, 10])
        self.assertEqual((uv[:, 1].min(), uv[:, 1].max()), (1, 10))
        self.assertEqual(eave, 6)  # bas du toit, pas pointe du pignon
        self.assertAlmostEqual(bay, 10 / 3)
        self.assertEqual(facades.wall_layout(gable, gable, 0.0, blind=True)[1], (0.0, 5))

    def test_roof_rows_follow_the_slope(self):
        import facades
        roof = np.array([[0, 0, 5], [10, 0, 5], [10, 4, 8], [0, 4, 8]], dtype=float)
        uv = facades.roof_layout(roof, roof)
        self.assertAlmostEqual(np.ptp(uv[:, 0]), 10)
        self.assertAlmostEqual(np.ptp(uv[:, 1]), 5)
        self.assertGreater(uv[2, 1], uv[1, 1])
        style = facades.style_of("immeuble")
        self.assertEqual(style, facades.style_of("immeuble"))
        self.assertNotEqual(style, facades.style_of("immeuble", "fleurieux"))  # teintes du village
        self.assertEqual(facades.roof_kind(style, 0), facades.TERRACE)
        self.assertEqual(facades.roof_kind(style, facades.slope_of(roof)), style.tile_kind)

    def test_wall_never_gets_the_roof_material(self):
        import facades
        mesh = facades.FacadeMesh()
        style = facades.style_of("a")
        mesh.add_wall([self.WALL], style, 0.0)
        mesh.add_roof([self.WALL[:, [0, 2, 1]] + (0, 0, 5)], style)
        obj = mesh.create("Immeuble", bpy.context.scene.collection)
        for polygon in obj.data.polygons:
            expected = facades.WALL_MATERIAL if abs(polygon.normal.z) < 0.5 else facades.ROOF_MATERIAL
            self.assertEqual(obj.data.materials[polygon.material_index].name, expected)

    def test_measures_survive_the_export(self):
        import facades
        mesh = facades.FacadeMesh()
        mesh.add_wall([self.WALL], facades.style_of("a"), 0.0)
        obj = mesh.create("Export", bpy.context.scene.collection)
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.glb")
            buildings.export_objects_glb([obj], path)
            with open(path, "rb") as f:
                f.seek(12)
                primitive = json.loads(f.read(struct.unpack("<II", f.read(8))[0]))["meshes"][0]["primitives"][0]
        self.assertTrue({"TEXCOORD_0", "TEXCOORD_1", "COLOR_0"} <= set(primitive["attributes"]))

    def test_a_block_is_split_into_buildings(self):
        import facades

        def house(x, z):
            roof = np.array([[x, 0, z], [x + 10, 0, z], [x + 10, 10, z], [x, 10, z]], dtype=float)
            wall = np.array([[x, 0, 0], [x + 10, 0, 0], [x + 10, 0, z], [x, 0, z]], dtype=float)
            return [(roof, True), (wall, False)]

        self.assertEqual(facades.split_buildings(house(0, 12) + house(10, 15)), [0, 0, 1, 1])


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
