"""Prépare pour le jeu la voie ferrée de Saint-Paul à Fleurieux à partir de data/rail/ligne.json.

Produit data/rail/voie.json : courbe lissée, voie de croisement, quais et trains du jour type.
Le relief des tuiles de la voie (tuiles_mnt) sert aux piles des ponts et à la hauteur des tunnels.
Lancement : python3 tools/rail/prepare_voie.py (nécessite numpy). Voir docs/FERROVIAIRE.md.
"""
import json
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import zones  # noqa: E402

RAIL = zones.DATA / "rail"
STEP = 5.0  # m entre deux points
SMOOTHING = 12.0  # m, écart type du lissage en plan : efface les cassures des aiguillages
NEAR, FAR = 2.8, 16.0  # écart avec la voie voisine pour qu'un train puisse en croiser un autre
PLATFORM = 60.0  # longueur des quais, pour une rame de 42 m
SWITCH = 30.0  # m, écart type du passage d'une voie à l'autre
ISLAND = 8.0  # m entre deux voies à partir desquels le quai est placé entre elles
TRACK_HALF = 1.5  # m entre l'axe de la voie et le bord du quai, pour une rame large de 2,65 m
TERMINUS = "Fleurieux"
PIER_SPACING = 20.0
VAULT = 6.2  # hauteur normale des voûtes au-dessus du rail


def smooth(values, sigma: float):
    """Moyenne gaussienne ; les extrémités sont prolongées en ligne droite."""
    n = int(4 * sigma / STEP)
    kernel = np.exp(-0.5 * (np.arange(-n, n + 1) * STEP / sigma) ** 2)
    padded = np.concatenate([2 * values[0] - values[n:0:-1], values, 2 * values[-1] - values[-2:-n - 2:-1]])
    return np.convolve(padded, kernel / kernel.sum(), "valid")


def sides(x, y):
    """Vecteur unitaire vers la droite, en allant vers Fleurieux."""
    dx, dy = np.gradient(x), np.gradient(y)
    length = np.hypot(dx, dy)
    return dy / length, -dx / length


def other_track(x, y, features):
    """Écart latéral (droite positive) de la voie voisine la plus proche en chaque point ; NaN sans voie."""
    segments = []
    for feature in features:
        p = feature["properties"]
        if p["nature"] not in ("Voie ferrée principale", "Voie de service") or p["etat_de_l_objet"] != "En service":
            continue
        line = np.array([c[:2] for c in feature["geometry"]["coordinates"]])
        segments.append(np.hstack([line[:-1], line[1:]]))
    segments = np.vstack(segments)
    nx, ny = sides(x, y)
    result = np.full(len(x), np.nan)
    for i in range(len(x)):
        # Intersection de chaque tronçon avec la perpendiculaire à la voie
        a = segments[:, :2] - (x[i], y[i])
        b = segments[:, 2:] - (x[i], y[i])
        along_a, along_b = -a[:, 0] * ny[i] + a[:, 1] * nx[i], -b[:, 0] * ny[i] + b[:, 1] * nx[i]
        crossing = along_a * along_b <= 0
        if not crossing.any():
            continue
        a, b, along_a, along_b = a[crossing], b[crossing], along_a[crossing], along_b[crossing]
        t = along_a / np.where(along_a == along_b, 1, along_a - along_b)
        offset = (a + t[:, None] * (b - a)) @ (nx[i], ny[i])
        offset = offset[(abs(offset) > NEAR) & (abs(offset) < FAR)]
        if len(offset):
            result[i] = offset[abs(offset).argmin()]
    return result


def crossing_offsets(s, raw, double_sections):
    """Écart régulier de la voie de croisement : un côté et une valeur par portion, raccordés en douceur."""
    present = ~np.isnan(raw)
    for start, end in double_sections:  # deux voies déclarées, souvent dessinées comme une seule
        present |= (s >= start) & (s <= end)
    target = np.zeros(len(s))
    portions = []
    i = 0
    while i < len(s):
        if not present[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(s) and present[j + 1:j + 13].any():  # trous de 60 m au plus
            j += 1
        if s[j] - s[i] > 150:
            values = raw[i:j + 1][~np.isnan(raw[i:j + 1])]
            side = -1.0 if len(values) and np.median(np.sign(values)) < 0 else 1.0
            values = abs(values[np.sign(values) == side])
            # Sur une longue double voie, les écarts plus grands viennent d'autres lignes voisines
            widest = 4.0 if s[j] - s[i] > 1000 else 14.0
            target[i:j + 1] = side * np.clip(np.median(values) if len(values) else 3.6, 3.6, widest)
            portions.append((float(s[i]), float(s[j]), float(target[i])))
        i = j + 1
    return smooth(target, SWITCH), portions


@lru_cache(maxsize=8)
def relief(path: Path) -> tuple:
    with np.load(path) as data:
        return data["z"], float(data["x0"]), float(data["y0"]), float(data["dx"]), float(data["dy"])


def ground(x: float, y: float) -> float:
    """Altitude du sol dans les tuiles téléchargées ; NaN si la tuile manque."""
    column, row = (int((v - o) // zones.TILE_SIZE) for v, o in zip((x, y), zones.GRID_ORIGIN))
    for zone in zones.ZONES.values():
        path = zone["data"] / "tuiles_mnt" / f"tile_x{column:02d}_y{row:02d}_mnt.npz"
        if path.is_file():
            z, x0, y0, dx, dy = relief(path)
            return float(z[round((y - y0) / dy), round((x - x0) / dx)])
    return float("nan")


def piers(s, x, y, z, bridges) -> list:
    """[abscisse, altitude du sol] des piles, là où le vide dépasse 3 m."""
    found = []
    for start, end in bridges:
        count = int((end - start) // PIER_SPACING)
        for k in range(1, count):
            i = int(round((start + (end - start) * k / count) / STEP))
            low = ground(x[i], y[i])
            if z[i] - low > 3:
                found.append([float(s[i]), round(low, 2)])
    return found


def vaults(x, y, z, tunnels) -> list:
    """Hauteur de voûte de chaque tunnel : réduite si le terrain au-dessus est trop proche."""
    heights = []
    for start, end in tunnels:
        inner = range(int((start + 10) / STEP), int((end - 10) / STEP) + 1, 2)
        cover = [ground(x[i], y[i]) - z[i] for i in inner]
        print(f"Tunnel à s = {start:.0f} : terrain au moins {np.nanmin(cover):.1f} m au-dessus de la voie")
        heights.append(round(float(np.clip(np.nanmin(cover) - 0.9, 4.4, VAULT)), 2))
    return heights


def minutes(text: str) -> int:
    hours, mins = text.split(":")
    return int(hours) * 60 + int(mins)


def main():
    line = json.loads((RAIL / "ligne.json").read_text(encoding="utf-8"))
    tracks = json.loads((RAIL / "brut" / "troncon_de_voie_ferree.geojson").read_text(encoding="utf-8"))["features"]
    points = np.array(line["points"])
    points = points[points[:, 0] <= zones.RAIL_END]
    s = np.arange(0, points[-1, 0], STEP)
    x, y, z = (np.interp(s, points[:, 0], points[:, k]) for k in (1, 2, 3))
    x, y, z = smooth(x, SMOOTHING), smooth(y, SMOOTHING), smooth(z, 2 * SMOOTHING)
    moved = np.hypot(x - np.interp(s, points[:, 0], points[:, 1]), y - np.interp(s, points[:, 0], points[:, 2]))

    double = [(v["s_debut"], v["s_fin"]) for v in line["voies"] if v["nombre"] > 1]
    raw = other_track(x, y, tracks)
    offsets, portions = crossing_offsets(s, raw, double)

    # Là où l'IGN dessine les deux voies d'un seul trait, ce trait est au milieu
    nx, ny = sides(x, y)
    shared = np.zeros(len(s))
    for start, end in double:
        shared[(s >= start) & (s <= end)] = 1.0
    shift = -smooth(shared, SWITCH) * offsets / 2
    x, y = x + nx * shift, y + ny * shift

    nx, ny = sides(x, y)
    stations = []
    for station in line["gares"]:
        if station["s"] > zones.RAIL_END:
            continue
        quays = [q for q in line["sncf"]["quais"] if q["gare"] == station["nom"] and q["position_fiable"]]
        low = min((q["s_debut"] for q in quays), default=station["s"] - PLATFORM / 2)
        high = max((q["s_fin"] for q in quays), default=station["s"] + PLATFORM / 2)
        center = float(np.clip(station["s"], low + PLATFORM / 2 + 5, max(high - PLATFORM / 2 - 5, low + PLATFORM / 2 + 5)))
        i = int(round(center / STEP))
        ring = np.array(station["emprise"]).mean(axis=0) if station.get("emprise") else (station["x"], station["y"])
        building_side = 1 if (ring[0] - x[i]) * nx[i] + (ring[1] - y[i]) * ny[i] >= 0 else -1
        # Deux voies : un quai entre elles si la place suffit, sinon un de chaque côté. Une voie : côté gare
        offset = float(offsets[i])
        crossing, island = abs(offset) > 3, abs(offset) > ISLAND
        side = int(np.sign(offset)) * (1 if island else -1) if crossing else building_side
        stations.append({
            "nom": station["nom"], "s": round(center, 1), "cote": side, "croisement": crossing, "central": island,
            "largeur": round(abs(offset) - 2 * TRACK_HALF, 2) if island else 3.0,
        })

    names = {station["nom"] for station in stations}
    trains = []
    for train in line["horaires"]["trains"]:
        stops = [[a["gare"], minutes(a["arrivee"]), minutes(a["depart"])] for a in train["arrets"] if a["gare"] in names]
        if train["ligne"] == "C19" and len(stops) > 1 and any(TERMINUS in stop[0] for stop in stops):
            trains.append({"numero": train["numero"], "arrets": stops})

    clip = lambda items: [[i["s_debut"], i["s_fin"]] for i in items if i["s_debut"] < s[-1]]
    (RAIL / "voie.json").write_text(json.dumps({
        "licence": "IGN, Licence Ouverte 2.0 ; trains : SNCF, ODbL 1.0",
        "pas": STEP,
        "points": [[round(float(v), 3) for v in p] for p in zip(x, y, z, offsets)],
        "tunnels": clip(line["tunnels"]), "ponts": clip(line["ponts"]),
        "piles": piers(s, x, y, z, clip(line["ponts"])), "voutes": vaults(x, y, z, clip(line["tunnels"])),
        "gares": stations, "trains": trains,
    }, ensure_ascii=False), encoding="utf-8")
    heading = np.unwrap(np.arctan2(np.gradient(y), np.gradient(x)))
    curve = abs(np.gradient(heading)) / STEP
    print(f"{len(s)} points, déplacement par lissage {moved.max():.1f} m au plus, rayon minimal {1 / curve.max():.0f} m "
          f"à s = {s[curve.argmax()]:.0f}")
    print("Croisements :", [tuple(round(v, 1) for v in p) for p in portions])
    for station in stations:
        print(station)
    print(len(trains), "trains")


if __name__ == "__main__":
    main()
