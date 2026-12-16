"""Télécharge bâtiments, rues et cours d'eau (BD TOPO) et MNT (LiDAR HD) de l'IGN et les range en tuiles, sans QGIS.

Produit les mêmes fichiers que tools/qgis/ : tuiles GeoJSON, tuiles MNT .npz, tiles_offsets.json,
plus rues.geojson et eau.geojson pour toute la zone.
Lancement : python3 tools/ign/fetch_ign_tiles.py [--zone fleurieux] [--manquantes] (nécessite numpy). Voir docs/PIPELINE.md.
--manquantes : garde les reliefs et photos déjà téléchargés, pour reprendre après une coupure.
"""
import http.client
import json
import math
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import zones  # noqa: E402

ZONE = zones.current()
TILE_SIZE = zones.TILE_SIZE
GRID_ORIGIN = zones.GRID_ORIGIN  # identique à tools/qgis/
PIXEL, ORTHO_PIXELS = ZONE.get("finesse", (0.5, 4096))  # 4096 : 12 cm par pixel pour 500 m
MARGIN = 100  # débord du MNT autour de chaque tuile (m)

DATA = ZONE["data"]
WFS = "https://data.geopf.fr/wfs/ows"
WMS = "https://data.geopf.fr/wms-r"
MNT_LAYER = "IGNF_LIDAR-HD_MNT_ELEVATION.ELEVATIONGRIDCOVERAGE.LAMB93"
ORTHO_LAYER = "HR.ORTHOIMAGERY.ORTHOPHOTOS"
PAGE = 1000


def get(url: str, params: dict) -> bytes:
    for attempt in range(4):
        try:
            with urllib.request.urlopen(f"{url}?{urllib.parse.urlencode(params)}", timeout=120) as response:
                return response.read()
        except (OSError, http.client.HTTPException):  # coupure passagère ou réponse tronquée, fréquentes
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))


def bounds(tile) -> tuple:
    xmin, ymin = GRID_ORIGIN[0] + tile[0] * TILE_SIZE, GRID_ORIGIN[1] + tile[1] * TILE_SIZE
    return xmin, ymin, xmin + TILE_SIZE, ymin + TILE_SIZE


def fetch_features(layer: str) -> list[dict]:
    """Objets de la zone : en une fois pour un rectangle, tuile par tuile pour un couloir."""
    areas = [ZONE["extent"]] if ZONE["extent"] else [bounds(tile) for tile in zones.tiles(ZONE)]
    features = {}
    for area in areas:
        features |= fetch_area(layer, area)
    return list(features.values())


def fetch_area(layer: str, area) -> dict:
    features = {}
    start = 0
    while True:
        page = json.loads(get(WFS, {
            "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
            "TYPENAMES": f"BDTOPO_V3:{layer}", "SRSNAME": "EPSG:2154",
            "BBOX": ",".join(map(str, area)) + ",EPSG:2154",
            "OUTPUTFORMAT": "application/json", "SORTBY": "cleabs",
            "COUNT": PAGE, "STARTINDEX": start,
        }))["features"]
        for feat in page:
            features[feat["properties"]["cleabs"]] = feat
        if len(page) < PAGE:
            return features
        start += PAGE


def anchor(feature: dict):
    """Centre du premier contour : décide de la tuile, le bâtiment restant entier."""
    geom = feature["geometry"]
    ring = geom["coordinates"][0][0] if geom["type"] == "MultiPolygon" else geom["coordinates"][0]
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2


def fetch_mnt(xmin, ymin, xmax, ymax) -> np.ndarray:
    width, height = round((xmax - xmin) / PIXEL), round((ymax - ymin) / PIXEL)
    raw = get(WMS, {
        "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap", "LAYERS": MNT_LAYER,
        "STYLES": "", "CRS": "EPSG:2154", "BBOX": f"{xmin},{ymin},{xmax},{ymax}",
        "WIDTH": width, "HEIGHT": height, "FORMAT": "image/x-bil;bits=32",
    })
    if len(raw) != width * height * 4:
        raise RuntimeError(f"Réponse MNT inattendue : {raw[:300]!r}")
    z = np.frombuffer(raw, "<f4").reshape(height, width).copy()
    z[(z < -100) | (z > 5000)] = np.nan  # valeurs « sans donnée »
    return z


def fetch_ortho(xmin, ymin, xmax, ymax) -> bytes:
    """Photo aérienne JPEG couvrant exactement la tuile."""
    raw = get(WMS, {
        "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap", "LAYERS": ORTHO_LAYER,
        "STYLES": "", "CRS": "EPSG:2154", "BBOX": f"{xmin},{ymin},{xmax},{ymax}",
        "WIDTH": ORTHO_PIXELS, "HEIGHT": ORTHO_PIXELS, "FORMAT": "image/jpeg",
    })
    if raw[:2] != b"\xff\xd8":
        raise RuntimeError(f"Réponse orthophoto inattendue : {raw[:300]!r}")
    return raw


def main():
    wanted = zones.tiles(ZONE)
    geojson_dir, mnt_dir = DATA / "tuiles_geojson", DATA / "tuiles_mnt"
    geojson_dir.mkdir(parents=True, exist_ok=True)
    mnt_dir.mkdir(parents=True, exist_ok=True)
    ortho_dir = DATA / "tuiles_ortho"
    ortho_dir.mkdir(parents=True, exist_ok=True)

    for layer, filename in (("troncon_de_route", "rues"), ("surface_hydrographique", "eau")):
        features = fetch_features(layer)
        (DATA / f"{filename}.geojson").write_text(
            json.dumps({"type": "FeatureCollection", "features": features}, ensure_ascii=False), encoding="utf-8")
        print(f"{filename} : {len(features)} objets")

    tiles = {}
    for feat in fetch_features("batiment"):
        x, y = anchor(feat)
        key = (math.floor((x - GRID_ORIGIN[0]) / TILE_SIZE), math.floor((y - GRID_ORIGIN[1]) / TILE_SIZE))
        tiles.setdefault(key, []).append(feat)

    manifest = {}
    for ix, iy in wanted:
        xmin, ymin, _, _ = bounds((ix, iy))
        stem = f"tile_x{ix:02d}_y{iy:02d}"
        features = tiles.get((ix, iy), [])
        if features:
            (geojson_dir / f"{stem}.geojson").write_text(json.dumps({
                "type": "FeatureCollection",
                "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::2154"}},
                "features": features,
            }, ensure_ascii=False), encoding="utf-8")

        mnt_path, ortho_path = mnt_dir / f"{stem}_mnt.npz", ortho_dir / f"{stem}.jpg"
        partial = DATA / "partiel.npz"  # renommé une fois complet : une coupure ne laisse pas de fichier tronqué
        if not ("--manquantes" in sys.argv and mnt_path.exists()):
            x0, y1 = xmin - MARGIN, ymin + TILE_SIZE + MARGIN
            z = fetch_mnt(x0, ymin - MARGIN, xmin + TILE_SIZE + MARGIN, y1)
            np.savez_compressed(partial, z=z, x0=x0 + PIXEL / 2, y0=y1 - PIXEL / 2, dx=PIXEL, dy=-PIXEL)
            os.replace(partial, mnt_path)
        if not ("--manquantes" in sys.argv and ortho_path.exists()):
            partial.write_bytes(fetch_ortho(xmin, ymin, xmin + TILE_SIZE, ymin + TILE_SIZE))
            os.replace(partial, ortho_path)
        manifest[f"{stem}.geojson"] = {
            "offset_x": xmin + TILE_SIZE / 2,
            "offset_y": ymin + TILE_SIZE / 2,
            "building_count": len(features),
            "tile_bounds": {"xmin": xmin, "ymin": ymin, "xmax": xmin + TILE_SIZE, "ymax": ymin + TILE_SIZE},
        }
        with np.load(mnt_path) as saved:
            z = saved["z"]
        print(f"[{stem}] {len(features)} bâtiments, sol de {np.nanmin(z):.1f} à {np.nanmax(z):.1f} m, "
              f"{np.isnan(z).mean():.1%} sans donnée")
    (DATA / "tiles_offsets.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
