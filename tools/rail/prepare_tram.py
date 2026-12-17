"""Prépare pour le jeu le tramway T1 entre le Rhône et la Part-Dieu à partir de data/transports/reseau.json.

Produit data/transports/tramway.json : axe des deux voies posé sur le relief du jeu, arrêts, quais et passages.
À lancer après fetch_ign_tiles.py --zone tramway et avant de générer les tuiles, qui ouvrent les bâtiments
au-dessus de la voie (tools/blender/passages.py). Sans horaires TCL, les fréquences sont provisoires.
Lancement : python tools/rail/prepare_tram.py (nécessite bpy, voir requirements.txt). Voir docs/TRANSPORTS.md.
"""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "rail"), str(ROOT / "blender")]
import prepare_metro as metro  # noqa: E402
import zones  # noqa: E402

STEP = 2.5  # m entre deux points : des virages de 25 m de rayon
SMOOTHING = 5.0  # m, en plan
CLIMB_SMOOTHING = 8.0  # m, en altitude
HALF_GAP = 1.5, 3.0  # m entre l'axe et chaque voie, au moins et au plus
SIDE = 1.5  # m de plateforme au-delà de l'axe d'une voie
LIFT = 0.05  # m : la plateforme dépasse à peine du sol
TRACK_HALF = 1.4  # m entre l'axe d'une voie et le bord du quai, pour une rame large de 2,65 m
PLATFORM = 22.0  # demi-longueur des quais
WIDTH = 1.6, 3.0  # m : largeur des quais selon la place laissée par les immeubles
ABUTMENT = 7.5  # m : le pont commence un peu avant le bord du vide
FLAT, FLAT_LENGTH = 2.0, 40.0  # une berge est atteinte quand le sol varie de moins de FLAT m sur cette longueur
NAMES = {"Gare Part-Dieu V.Merle": "Part-Dieu Vivier Merle", "Guillotière Gabriel Péri": "Guillotière"}

# Rame de 42 m, comme celle du train ; 40 km/h en ville ; intervalles provisoires
metro.STOCK["T1"] = (4, 9.9, 11.0, 1.0)
metro.INTERVALS["T1"] = [(7, 720), (20, 420), (24.25, 900)]


def smooth(values, sigma: float):
    """Moyenne gaussienne ; les extrémités sont prolongées en ligne droite."""
    n = int(4 * sigma / STEP)
    kernel = np.exp(-0.5 * (np.arange(-n, n + 1) * STEP / sigma) ** 2)
    padded = np.concatenate([2 * values[0] - values[n:0:-1], values, 2 * values[-1] - values[-2:-n - 2:-1]])
    return np.convolve(padded, kernel / kernel.sum(), "valid")


def nearest(line, points):
    """Point de la ligne brisée le plus proche de chacun des points."""
    a, d = line[:-1], np.diff(line, axis=0)
    t = np.clip(((points[:, None] - a) * d).sum(axis=2) / np.maximum((d * d).sum(axis=1), 1e-9), 0, 1)
    candidates = a + t[..., None] * d
    best = np.hypot(*(candidates - points[:, None]).transpose(2, 0, 1)).argmin(axis=1)
    return candidates[np.arange(len(points)), best]


def axis(out, back):
    """Milieu des deux voies (x, y), et demi-écart entre elles, tous les STEP mètres."""
    out, back = np.array(out, dtype=float), np.array(back, dtype=float)
    s = metro.abscissa(out)
    along = np.arange(0, s[-1], STEP)
    points = np.column_stack([np.interp(along, s, out[:, k]) for k in (0, 1)])
    other = nearest(back, points)
    middle = np.column_stack([smooth(v, SMOOTHING) for v in ((points + other) / 2).T])
    s = metro.abscissa(middle)  # le milieu est plus court ou plus long que la voie suivie
    along = np.arange(0, s[-1], STEP)
    gap = np.interp(along, s, np.hypot(*(points - other).T) / 2)
    x, y = (np.interp(along, s, middle[:, k]) for k in (0, 1))
    return x, y, smooth(np.clip(gap, *HALF_GAP), 4 * SMOOTHING)


def crossings(wet, ground) -> list:
    """[premier, dernier] rang de chaque pont : l'eau, élargie jusqu'au sol redevenu régulier des deux côtés."""
    count = int(FLAT_LENGTH / STEP)
    spans = []
    i = 0
    while i < len(wet):
        if not wet[i]:
            i += 1
            continue
        first = last = i
        while last + 1 < len(wet) and wet[last + 1:last + 1 + count].any():
            last += 1
        while first > count and np.ptp(ground[first - count:first + 1]) > FLAT:
            first -= 1
        while last < len(wet) - count - 1 and np.ptp(ground[last:last + count + 1]) > FLAT:
            last += 1
        margin = int(ABUTMENT / STEP)
        first, last = max(first - margin, 0), min(last + margin, len(wet) - 1)
        spans.append([first, last])
        i = last + 1
    return spans


def deck(ground):
    """Tablier tendu au-dessus du sol d'un bout à l'autre : il passe sur les murs de quai sans jamais se creuser."""
    hull = []
    for point in enumerate(ground):
        while len(hull) > 1 and ((hull[-1][1] - hull[-2][1]) * (point[0] - hull[-2][0])
                                 <= (point[1] - hull[-2][1]) * (hull[-1][0] - hull[-2][0])):
            hull.pop()
        hull.append(point)
    return np.interp(np.arange(len(ground)), *zip(*hull))


def profile(ground, bridges):
    """Altitude du dessus de la plateforme : régulière, jamais sous le sol, tendue sur les ponts."""
    known = np.isfinite(ground)
    floor = np.interp(np.arange(len(ground)), np.flatnonzero(known), ground[known])
    for first, last in bridges:
        floor[first:last + 1] = deck(floor[first:last + 1])
    z = smooth(floor, CLIMB_SMOOTHING)
    for _ in range(40):
        missing = np.maximum(floor - z, 0)
        if missing.max() < 0.01:
            break
        z = z + smooth(missing, CLIMB_SMOOTHING / 2) * 1.3
    return np.maximum(z, floor) + LIFT


def stops(network, x, y) -> list:
    """Arrêts desservis entre les deux bouts construits : nom, abscisse, écart entre les quais des deux sens."""
    found = {}
    for way in ("Aller", "Retour"):
        for identifier in network["lignes"][zones.TRAM_LINE]["sens"][way]["arrets"]:
            stop = network["arrets"][str(identifier)]
            distance = np.hypot(x - stop["x"], y - stop["y"])
            if distance.min() < 15:
                found.setdefault(stop["nom"], []).append(distance.argmin() * STEP)
    return sorted(({"nom": NAMES.get(name, name), "s": round(float(np.mean(s)), 1), "ecart": float(np.ptp(s))}
                   for name, s in found.items()), key=lambda stop: stop["s"])


def platform_width(station, side, x, y, half, obstacles) -> float:
    """Largeur du quai de ce côté (1 : à droite), réduite si un immeuble est proche."""
    nx, ny = metro.sides(x, y)
    free = WIDTH[1]
    for u in np.arange(-PLATFORM, PLATFORM + 1, STEP):
        i = int(round((station["s"] + u) / STEP))
        edge = np.array([x[i], y[i]]) + side * (half[i] + TRACK_HALF) * np.array([nx[i], ny[i]])
        buildings, _ = obstacles.near(edge, 8)
        free = min(free, obstacles.free(edge, buildings, []))
    return round(float(np.clip(free - 0.1, *WIDTH)), 2)


def game_ground(x, y, half):
    """(sol le plus haut sous la plateforme, au-dessus de l'eau) : relief maillé du jeu, retouches comprises."""
    sys.argv = [sys.argv[0], "--zone", "tramway"]
    import batch_terrain_and_buildings_to_glb as base
    import terrain
    manifest = json.loads(Path(base.TILES_OFFSETS_JSON).read_text(encoding="utf-8"))
    bodies, _, _, elevation_of = base.load_ground(manifest)
    nx, ny = metro.sides(x, y)
    across = np.linspace(-1, 1, 9)[:, None] * (half + SIDE)
    px, py = x + across * nx, y + across * ny
    height = np.full(px.shape, np.nan)
    for filename, info in manifest.items():
        b = info["tile_bounds"]
        inside = (px >= b["xmin"]) & (px < b["xmax"]) & (py >= b["ymin"]) & (py < b["ymax"])
        if inside.any():
            height[inside] = elevation_of(filename).sample_mesh(px[inside], py[inside])
    wet = np.zeros(len(x), dtype=bool)
    for water, _, _ in bodies:
        wet |= terrain.inside_polygons(water, x[None], y[None])[0]
    return np.nanmax(np.where(np.isfinite(height), height, -np.inf), axis=0), wet


def main():
    network = json.loads((metro.TRANSPORTS / "reseau.json").read_text(encoding="utf-8"))
    line = network["lignes"][zones.TRAM_LINE]
    x, y, half = axis(zones.tram_trace(network), zones.tram_trace(network, "Retour"))
    ground, wet = game_ground(x, y, half)
    if not np.isfinite(ground).all():
        raise SystemExit("La voie sort des tuiles : lancer tools/ign/fetch_ign_tiles.py --zone tramway.")
    bridges = crossings(wet, ground)
    z = profile(ground, bridges)
    stations = stops(network, x, y)
    obstacles = metro.Obstacles(zones.ZONES["tramway"]["data"])
    for station in stations:
        station["quais"] = [platform_width(station, side, x, y, half, obstacles) for side in (1, -1)]
        print(station)
        del station["ecart"]
    places = [station["s"] for station in stations]
    ends = line["sens"]["Aller"]["arrets"]
    towards = {1: network["arrets"][str(ends[-1])]["nom"], -1: network["arrets"][str(ends[0])]["nom"]}
    name = zones.TRAM_LINE
    if line["horaires"]:
        # published compare les noms publiés, pas ceux affichés
        shown = {v: k for k, v in NAMES.items()}
        real = [{"nom": metro.short(shown.get(s["nom"], s["nom"]))} for s in stations]
        missions = metro.published(line, network, real, places, name, towards)
    else:
        missions = metro.provisional(name, places, towards)
    count, length, speed, acceleration = metro.STOCK[name]
    (metro.TRANSPORTS / "tramway.json").write_text(json.dumps({
        "licence": "Tracé et arrêts : SYTRAL Mobilités, Licence Ouverte 2.0 ; relief : IGN, Licence Ouverte 2.0",
        "lignes": {name: {
            "type": line["type"], "couleur": line["couleur"], "provisoire": not line["horaires"],
            "caisses": count, "caisse": length, "vitesse": speed, "acceleration": acceleration,
            "quai": PLATFORM, "pas": STEP,
            "points": [[round(float(v), 3) for v in p] for p in zip(x, y, z, half)],
            "ponts": [[first * STEP, last * STEP] for first, last in bridges],
            "stations": stations, "missions": missions,
        }},
    }, ensure_ascii=False), encoding="utf-8")
    slope = np.abs(np.gradient(z) / STEP)
    print(f"{len(x) * STEP:.0f} m, pente {100 * slope.max():.0f} % à s = {slope.argmax() * STEP:.0f}, "
          f"voie à {np.max(np.where(wet, 0, z - ground)):.1f} m du sol au plus, ponts {[[a * STEP, b * STEP] for a, b in bridges]}")


if __name__ == "__main__":
    main()
