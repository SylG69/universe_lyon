"""Contrôles du paquet téléchargeable, sans Godot ni données. Lancement : python -m unittest discover tests."""
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "paquet"))
import paquet  # noqa: E402


class PaquetTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name) / "data"
        self.write("tiles_offsets.json", json.dumps({"tile_x20_y38.geojson": {}}))
        for name in ("rues.geojson", "export_texture/Tile_X20_Y38.glb", "personnages/alix.glb", "sources/gros.zip", "rail/brut/b.json"):
            self.write(name)
        glb = self.data / "export_texture/Tile_X20_Y38.glb"
        os.utime(glb, (1000, 1000))
        version = paquet.re.search(r"VERSION := (\d+)", (paquet.ROOT / "jeu/tile_cache.gd").read_text(encoding="utf-8"))[1]
        self.cache = f"cache_godot/Tile_X20_Y38_1000_v{version}"
        self.write(self.cache + "/pret.json")
        self.write(self.cache + "/0_2.res")

    def write(self, name, text="{}"):
        path = self.data / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def names(self):
        return {name for _, name in paquet.collect(self.data)}

    def test_only_what_the_game_reads(self):
        self.assertEqual(self.names(), {"tiles_offsets.json", "rues.geojson", "personnages/alix.glb",
                                        "tuiles_pretes/Tile_X20_Y38/pret.json", "tuiles_pretes/Tile_X20_Y38/0_2.res"})

    def test_outdated_preparation_is_refused(self):
        os.utime(self.data / "export_texture/Tile_X20_Y38.glb", (2000, 2000))
        with self.assertRaisesRegex(SystemExit, "Tile_X20_Y38"):
            self.names()

    def test_data_archive_gives_the_same_files(self):
        before, target = self.names(), self.data.parent / "donnees.zip"
        paquet.pack(target, [(file, name, False) for file, name in paquet.collect(self.data)])
        with zipfile.ZipFile(target) as archive:
            archive.extractall(self.data.parent / "copie")
        self.assertEqual({name for _, name in paquet.collect(self.data.parent / "copie")}, before)

    def test_missing_tile_is_refused(self):
        self.write("tiles_offsets.json", json.dumps({"tile_x20_y38.geojson": {}, "tile_x-4_y22.geojson": {}}))
        with self.assertRaisesRegex(SystemExit, "Tile_X-4_Y22"):
            self.names()

    def test_nan_is_refused(self):
        self.write("rail/voie.json", '{"voutes": [NaN]}')
        with self.assertRaisesRegex(SystemExit, "voie.json"):
            self.names()

    def test_executable_keeps_its_rights(self):
        target = self.data.parent / "jeu.zip"
        paquet.pack(target, [(self.data / "rues.geojson", "jeu/programme", True), (self.data / "rues.geojson", "jeu/texte", False)])
        with zipfile.ZipFile(target) as archive:
            self.assertEqual([oct(i.external_attr >> 16) for i in archive.infolist()], ["0o100755", "0o100644"])


if __name__ == "__main__":
    unittest.main()
