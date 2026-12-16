"""Relief lointain du trajet en train : une grille de 25 m et une photo aérienne grossière.

Il évite de voir le vide au-delà des tuiles ; le jeu le dessine sous elles (jeu/horizon.gd).
Produit data/horizon/ : relief.bin (altitudes float32, ligne nord d'abord), photo.jpg et horizon.json.
Lancement : python3 tools/ign/fetch_horizon.py (nécessite numpy).
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fetch_ign_tiles as ign  # noqa: E402
import zones  # noqa: E402

EXTENT = (825000, 6516000, 846000, 6532000)  # les deux zones et la voie, avec 3 km autour
STEP = 25  # m entre deux points du relief
PHOTO_STEP = 5  # m par pixel
MNT_LAYER = "ELEVATION.ELEVATIONGRIDCOVERAGE.HIGHRES"  # RGE ALTI, sans trou à cette échelle


def main():
    folder = zones.DATA / "horizon"
    folder.mkdir(parents=True, exist_ok=True)
    xmin, ymin, xmax, ymax = EXTENT
    columns, rows = (xmax - xmin) // STEP, (ymax - ymin) // STEP
    raw = ign.get(ign.WMS, {
        "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap", "LAYERS": MNT_LAYER,
        "STYLES": "", "CRS": "EPSG:2154", "BBOX": ",".join(map(str, EXTENT)),
        "WIDTH": columns, "HEIGHT": rows, "FORMAT": "image/x-bil;bits=32",
    })
    if len(raw) != columns * rows * 4:
        raise RuntimeError(f"Réponse MNT inattendue : {raw[:300]!r}")
    z = np.frombuffer(raw, "<f4")
    if z.min() < 50 or z.max() > 1500:
        raise RuntimeError(f"Altitudes inattendues : {z.min()} à {z.max()} m")
    photo = ign.get(ign.WMS, {
        "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap", "LAYERS": ign.ORTHO_LAYER,
        "STYLES": "", "CRS": "EPSG:2154", "BBOX": ",".join(map(str, EXTENT)),
        "WIDTH": (xmax - xmin) // PHOTO_STEP, "HEIGHT": (ymax - ymin) // PHOTO_STEP, "FORMAT": "image/jpeg",
    })
    if photo[:2] != b"\xff\xd8":
        raise RuntimeError(f"Réponse orthophoto inattendue : {photo[:300]!r}")
    (folder / "relief.bin").write_bytes(raw)
    (folder / "photo.jpg").write_bytes(photo)
    (folder / "horizon.json").write_text(json.dumps({
        "extent": EXTENT, "pas": STEP, "colonnes": columns, "lignes": rows}), encoding="utf-8")
    print(f"Relief {columns} × {rows}, de {z.min():.0f} à {z.max():.0f} m ; photo de {len(photo) / 1e6:.1f} Mo")


if __name__ == "__main__":
    main()
