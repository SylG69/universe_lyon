"""Contrôles du paquet téléchargeable, sans Godot ni données. Lancement : python -m unittest discover tests."""
import json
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
        for name in ("rues.geojson", "export_texture/Tile_X20_Y38.glb", "personnages/alix.glb", "sources/gros.zip",
                     "cache_godot/a.res", "rail/brut/b.json"):
            self.write(name)

    def write(self, name, text="{}"):
        path = self.data / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def names(self):
        return {file.as_posix() for file in paquet.collect(self.data)}

    def test_only_what_the_game_reads(self):
        self.assertEqual(self.names(), {"tiles_offsets.json", "rues.geojson", "export_texture/Tile_X20_Y38.glb", "personnages/alix.glb"})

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
