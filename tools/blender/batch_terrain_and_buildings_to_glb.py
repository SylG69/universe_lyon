"""Génère un .glb par tuile (terrain, eau, rues, ponts, bâtiments) à partir des fichiers produits par tools/ign/ ou tools/qgis/.

Lancement : blender --background --python tools/blender/batch_terrain_and_buildings_to_glb.py [-- --zone fleurieux]
Voir docs/PIPELINE.md.
"""
import json
import os
import sys
from functools import lru_cache

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import import_buildings_geojson as buildings  # noqa: E402
import leveling  # noqa: E402
import roads  # noqa: E402
import terrain  # noqa: E402

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import zones  # noqa: E402

# ==============================================================================
# CONFIGURATION TERRAIN MNT + BÂTIMENTS PAR TUILE
# ==============================================================================
ZONE = zones.current()
DATA_DIR = str(ZONE["data"])
INPUT_GEOJSON_DIR = os.path.join(DATA_DIR, "tuiles_geojson")
INPUT_MNT_DIR = os.path.join(DATA_DIR, "tuiles_mnt")
OUTPUT_GLB_DIR = os.path.join(DATA_DIR, "export_glb")
TILES_OFFSETS_JSON = os.path.join(DATA_DIR, "tiles_offsets.json")
ROADS_GEOJSON = os.path.join(DATA_DIR, "rues.geojson")
WATER_GEOJSON = os.path.join(DATA_DIR, "eau.geojson")

# Altitude soustraite à tous les Z. Identique pour toute la zone ; réglée dans tools/zones.py.
Z_OFFSET = ZONE["z_offset"]

# Les réglages des bâtiments (hauteur, UV, fondations) sont dans import_buildings_geojson.py,
# ceux du terrain et de l'eau dans terrain.py, du lissage et des chaussées dans leveling.py,
# des rues et des ponts dans roads.py


def load_features(path: str) -> list:
    """Couche facultative couvrant toute la zone."""
    if not os.path.isfile(path):
        print(f"Couche absente, ignorée : {path}")
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)["features"]


def raw_elevation_of(filename: str):
    """MNT de l'IGN, sans retouche."""
    return terrain.load_elevation(os.path.join(INPUT_MNT_DIR, f"{os.path.splitext(filename)[0]}_mnt.npz"))


def ground_at(manifest: dict, elevation_of, x: float, y: float) -> float:
    """Altitude en un point quelconque de la zone (extrémités de ponts) ; NaN hors zone."""
    for filename, info in manifest.items():
        b = info["tile_bounds"]
        if b["xmin"] <= x < b["xmax"] and b["ymin"] <= y < b["ymax"]:
            elevation = elevation_of(filename)
            return float(elevation.sample_mesh(x, y)) if elevation else float("nan")
    return float("nan")


def load_ground(manifest: dict):
    """Retourne (plans d'eau, rues, ponts, relief préparé de chaque tuile : voir leveling.py)."""
    bodies = terrain.water_bodies(load_features(WATER_GEOJSON), manifest, raw_elevation_of, ZONE["plans_d_eau"])
    streets, bridges = roads.load_sections(load_features(ROADS_GEOJSON))
    profiles = leveling.street_profiles(streets, manifest, raw_elevation_of)

    @lru_cache(maxsize=64)
    def elevation_of(filename: str):
        raw = raw_elevation_of(filename)
        return leveling.prepare(raw, bodies, profiles) if raw else None

    roads.set_bridge_heights(bridges, lambda x, y: ground_at(manifest, elevation_of, x, y))
    return bodies, streets, bridges, elevation_of


def create_buildings(filename: str, info: dict, tile_name: str, elevation, collection, select=None):
    """Volumes simples de la BD TOPO, posés sur le terrain. select filtre la liste des bâtiments."""
    offset_x, offset_y = float(info["offset_x"]), float(info["offset_y"])

    def sample_ground(x: float, y: float):
        z = float(elevation.sample(x + offset_x, y + offset_y))
        return None if np.isnan(z) else z - Z_OFFSET

    with open(os.path.join(INPUT_GEOJSON_DIR, filename), encoding="utf-8") as f:
        data = json.load(f)
    if select:
        data["features"] = select(data["features"])
        if not data["features"]:
            return None
    return buildings.create_buildings_object(
        data, f"{tile_name}_Buildings", collection, offset_x, offset_y, sample_ground, Z_OFFSET, ZONE["data"].name
    )


def process_tile(filename: str, info: dict, bodies, streets, bridges, elevation_of) -> bool:
    """Génère une tuile. Retourne False si elle n'a ni terrain ni bâtiment."""
    stem = os.path.splitext(filename)[0]
    tile_name = "_".join(part.capitalize() for part in stem.split("_"))  # Tile_X24_Y38
    offset_x, offset_y = float(info["offset_x"]), float(info["offset_y"])

    elevation = elevation_of(filename)
    if elevation is None:
        if info["building_count"]:
            raise FileNotFoundError("MNT absent")
        return False

    collection = buildings.get_or_create_collection(tile_name)
    try:
        objects = terrain.create_terrain_and_water(
            tile_name, elevation, info["tile_bounds"], offset_x, offset_y, Z_OFFSET, bodies, collection
        )
        objects += roads.create_road_objects(
            tile_name, streets, bridges, elevation.sample_mesh, info["tile_bounds"],
            offset_x, offset_y, Z_OFFSET, collection
        )
        if info["building_count"]:
            objects.append(create_buildings(filename, info, tile_name, elevation, collection))
        bpy.context.view_layer.update()
        buildings.export_objects_glb(objects, os.path.join(OUTPUT_GLB_DIR, f"{tile_name}.glb"))
    finally:
        for obj in list(collection.objects):
            buildings.remove_previous_object(obj.name)
        bpy.data.collections.remove(collection)
    return True


def run_batch():
    with open(TILES_OFFSETS_JSON, encoding="utf-8") as f:
        manifest = json.load(f)

    bodies, streets, bridges, elevation_of = load_ground(manifest)
    print(f"Niveau de l'eau : {[level for _, level, _ in bodies]}, {len(streets)} tronçons de rue, {len(bridges)} de pont.")

    done, empty, failures = 0, 0, []
    for filename, info in manifest.items():
        try:
            if process_tile(filename, info, bodies, streets, bridges, elevation_of):
                done += 1
            else:
                empty += 1
        except Exception as exc:  # une tuile en échec ne doit pas arrêter la ville entière
            failures.append(filename)
            print(f"ÉCHEC : [{filename}] {exc}")

    print(f"Batch terminé : {done} tuile(s) exportée(s), {empty} vide(s), {len(failures)} en échec.")
    if failures:
        raise RuntimeError("Tuiles en échec : " + ", ".join(failures))


if __name__ == "__main__":
    run_batch()
