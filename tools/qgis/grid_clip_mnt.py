"""Découpe le MNT sur la grille de tiles_offsets.json, à lancer dans la console Python de QGIS.

À lancer après grid_clip_buildings_geojson.py. Écrit un .npz par tuile plutôt qu'un GeoTIFF :
le Python de Blender n'a pas GDAL et perdrait le géoréférencement. Voir docs/PIPELINE.md.
"""
import json
import math
import os

import numpy as np
from osgeo import gdal, osr

# ==============================================================================
# CONFIGURATION DU DÉCOUPAGE MNT
# ==============================================================================
# Chemin du MNT (.tif, .asc, ou .vrt regroupant plusieurs dalles), en Lambert 93
SOURCE_MNT = "/chemin/vers/mnt_lyon_lidar.vrt"

OUTPUT_MNT_DIR = "/chemin/vers/tuiles_mnt"
OFFSETS_MANIFEST_JSON = "/chemin/vers/export_glb/tiles_offsets.json"

EXPECTED_EPSG = "2154"

# Débord autour de chaque tuile (m) : sol sous les bâtiments qui dépassent, et raccord des bords
MARGIN = 100.0


def pixel_window(gt, width: int, height: int, bounds: dict, margin: float):
    """Fenêtre (colonne, ligne, largeur, hauteur) en pixels entiers, donc sans rééchantillonnage."""
    col0 = max(0, math.floor((bounds["xmin"] - margin - gt[0]) / gt[1]))
    col1 = min(width, math.ceil((bounds["xmax"] + margin - gt[0]) / gt[1]))
    row0 = max(0, math.floor((bounds["ymax"] + margin - gt[3]) / gt[5]))
    row1 = min(height, math.ceil((bounds["ymin"] - margin - gt[3]) / gt[5]))
    if col1 - col0 < 2 or row1 - row0 < 2:
        return None
    return col0, row0, col1 - col0, row1 - row0


def open_mnt(path: str):
    ds = gdal.Open(path, gdal.GA_ReadOnly) if os.path.isfile(path) else None
    if ds is None:
        raise ValueError(f"MNT introuvable ou illisible : '{path}'")
    gt = ds.GetGeoTransform()
    if gt[2] or gt[4] or gt[1] <= 0 or gt[5] >= 0:
        raise ValueError("MNT pivoté ou non orienté au nord : le reprojeter.")

    srs = osr.SpatialReference(wkt=ds.GetProjection()) if ds.GetProjection() else None
    if srs is None:
        print(f"ATTENTION : MNT sans système déclaré, supposé en EPSG:{EXPECTED_EPSG}.")
    else:
        srs.AutoIdentifyEPSG()
        # Certains fichiers IGN décrivent le Lambert 93 sans code EPSG : ne refuser qu'un code différent
        code = srs.GetAuthorityCode(None)
        if code is None:
            print(f"ATTENTION : système sans code EPSG ({srs.GetName()}), à vérifier.")
        elif code != EXPECTED_EPSG:
            raise ValueError(f"MNT en EPSG:{code} : le reprojeter en EPSG:{EXPECTED_EPSG}.")
    return ds, gt


def run_mnt_grid_clip():
    with open(OFFSETS_MANIFEST_JSON, encoding="utf-8") as f:
        manifest = json.load(f)
    ds, gt = open_mnt(SOURCE_MNT)
    band = ds.GetRasterBand(1)
    nodata = band.GetNoDataValue()
    os.makedirs(OUTPUT_MNT_DIR, exist_ok=True)

    written = 0
    for filename, info in manifest.items():
        stem = os.path.splitext(filename)[0]
        window = pixel_window(gt, ds.RasterXSize, ds.RasterYSize, info["tile_bounds"], MARGIN)
        if window is None:
            print(f"ATTENTION : [{stem}] hors du MNT, ignorée.")
            continue

        values = band.ReadAsArray(*window)
        if values is None:
            raise RuntimeError(f"[{stem}] lecture du MNT impossible.")
        z = values.astype(np.float32)
        if nodata is not None:
            z[values == nodata] = np.nan

        col0, row0 = window[:2]
        np.savez_compressed(
            os.path.join(OUTPUT_MNT_DIR, f"{stem}_mnt.npz"),
            z=z,  # ligne 0 au nord, NaN = sans donnée
            # Centre du premier pixel : c'est là que l'altitude est mesurée
            x0=gt[0] + (col0 + 0.5) * gt[1],
            y0=gt[3] + (row0 + 0.5) * gt[5],
            dx=gt[1],
            dy=gt[5],  # négatif
        )
        written += 1
        print(f"[{stem}] {window[2]} x {window[3]} pixels")

    print(f"Découpage MNT terminé : {written} tuile(s) sur {len(manifest)}.")


if __name__ == "__main__":
    run_mnt_grid_clip()
