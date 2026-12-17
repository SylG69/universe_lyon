"""Prépare pour le jeu le métro et les funiculaires de la zone de Lyon à partir de data/transports/reseau.json.

Produit data/transports/metro.json : courbe de chaque ligne, stations, accès en surface et passages.
Les profondeurs ne sont pas publiées : elles sont choisies ici. Sans horaires TCL, les fréquences sont provisoires.
Lancement : python3 tools/rail/prepare_metro.py (nécessite numpy). Voir docs/TRANSPORTS.md.
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import zones  # noqa: E402
from prepare_voie import STEP, ground, sides, smooth  # noqa: E402

TRANSPORTS = zones.DATA / "transports"
EXTENT = zones.ZONES["lyon"]["extent"]
DWELL = 25  # s d'arrêt
DEPTH = 12.0  # m entre le sol le plus bas et le rail : la station fait 8 m de haut
DEPTHS = {("D", "Bellecour"): 21.0, ("D", "Vieux Lyon"): 22.0, ("A", "Hôtel de Ville"): 21.0}  # sous une autre station
COVER = 6.0  # m au moins entre le sol et le rail du tunnel, haut de 4,3 m
SLOPE = 0.4  # pente la plus raide, atteinte seulement par les funiculaires
TAIL = 250.0  # m de tunnel après la dernière station construite
TAILS = {("C", "Hôtel de Ville"): 75.0, ("D", "Gare de Vaise"): 120.0}
FUNICULAR_TAIL = 24.0
CENTRAL = {("D", "Valmy"), ("D", "Bellecour"), ("D", "Grange Blanche")}  # un quai entre les deux voies
F2_SHIFT = (10.0, 50.0)  # m : à Vieux Lyon, F1 et F2 partent du même point ; on écarte leurs stations
# caisses, longueur d'une caisse, m/s, m/s² ; longueurs arrondies des rames réelles, sauf funiculaires (choisie)
STOCK = {"A": (3, 17.4, 20.0, 1.0), "C": (2, 17.4, 14.0, 1.0), "D": (2, 17.4, 20.0, 1.0),
         "F1": (2, 11.0, 9.0, 0.7), "F2": (2, 11.0, 9.0, 0.7)}
# Intervalles provisoires en secondes, jusqu'à l'heure indiquée
INTERVALS = {"A": [(7, 300), (20, 210), (24.25, 420)], "D": [(7, 300), (20, 180), (24.25, 420)],
             "C": [(7, 600), (20, 360), (24.25, 660)]}
FUNICULAR_INTERVAL = 360  # constant : chaque cabine repart d'où elle est arrivée
OPENING = 5 * 3600
MAX_EXITS = 4
# Pris dans les murs de la maquette 3D, qui diffère de la BD TOPO : trouvés par l'essai du jeu (-- --essai --metro --acces)
BLOCKED = [(842662, 6520374), (840282, 6520169), (841950, 6519462), (841927, 6519458),
           (840176, 6521618), (840280, 6520175), (841944, 6519464)]
KIOSK = 2.6  # m libres autour d'un accès


def short(name: str) -> str:
    return {"Vieux Lyon Cat. St-Jean": "Vieux Lyon", "Hôtel de Ville L. Pradel": "Hôtel de Ville",
            "Gare de Vaise-G.Collomb": "Gare de Vaise", "Minimes Théatres Romains": "Minimes"}.get(name, name)


def inside(x, y) -> bool:
    return EXTENT[0] < x < EXTENT[2] and EXTENT[1] < y < EXTENT[3]


def shortest(distance: float, speed: float, acceleration: float) -> float:
    if distance > speed * speed / acceleration:
        return distance / speed + speed / acceleration
    return 2 * math.sqrt(distance / acceleration)


def abscissa(trace):
    return np.concatenate([[0], np.cumsum(np.hypot(*np.diff(trace, axis=0).T))])


def built_stations(network, way) -> list:
    """Stations de la zone : {nom, x, y, acces} dans l'ordre du parcours, sans les quais doublés."""
    found = []
    for identifier in way["arrets"]:
        stop = network["arrets"][str(identifier)]
        name = short(stop["nom"])
        if inside(stop["x"], stop["y"]) and not any(s["nom"] == name for s in found):
            found.append({"nom": name, "x": stop["x"], "y": stop["y"], "acces": stop["acces"]})
    return found


def course(name, trace, stations):
    """Courbe lissée (x, y) tous les STEP mètres et abscisses des stations, droites à quai."""
    trace = np.array(trace, dtype=float)
    if name == "F2":
        s = abscissa(trace)
        trace = trace + np.array(F2_SHIFT) * (1 - s / s[-1])[:, None]
    half = half_platform(name)

    def tail(station):
        return half + FUNICULAR_TAIL if name[0] == "F" else half + TAILS.get((name, station["nom"]), TAIL)

    # Prolongement en ligne droite, puis découpe autour des stations construites
    ends = [trace[0] + (trace[0] - trace[1]) / np.linalg.norm(trace[0] - trace[1]) * 400,
            trace[-1] + (trace[-1] - trace[-2]) / np.linalg.norm(trace[-1] - trace[-2]) * 400]
    trace = np.vstack([ends[0], trace, ends[1]])
    s = abscissa(trace)
    fine = np.arange(0, s[-1], 1.0)
    x, y = np.interp(fine, s, trace[:, 0]), np.interp(fine, s, trace[:, 1])
    shift = F2_SHIFT if name == "F2" else (0, 0)
    places = []
    for rank, station in enumerate(stations):
        moved = shift if rank == 0 else (0, 0)
        places.append(float(fine[np.hypot(x - station["x"] - moved[0], y - station["y"] - moved[1]).argmin()]))
    first, last = places[0] - tail(stations[0]), places[-1] + tail(stations[-1])
    along = np.arange(first, last, STEP)
    x, y = smooth(np.interp(along, fine, x), 20.0), smooth(np.interp(along, fine, y), 20.0)
    places = [p - first for p in places]
    s = along - first
    for place in places:
        window = abs(s - place) <= half + 8
        i = np.flatnonzero(window)
        line = np.polyfit(s[i], np.column_stack([x[i], y[i]]), 1)
        # Raccord progressif sur 60 m de part et d'autre
        weight = np.clip((half + 68 - abs(s - place)) / 60, 0, 1)
        weight = weight * weight * (3 - 2 * weight)
        x = x + weight * (line[0][0] * s + line[1][0] - x)
        y = y + weight * (line[0][1] * s + line[1][1] - y)
    return smooth(x, 10.0), smooth(y, 10.0), s, places


def half_platform(name: str) -> float:
    count, length, _, _ = STOCK[name]
    return max(18.0, count * (length + 0.6) / 2 + 2)


def altitudes(name, x, y, s, places, stations):
    """Rail horizontal à quai, en pente régulière entre deux stations, plus bas là où il sortirait du sol."""
    half = half_platform(name) + 14  # plus que la portée du lissage : le quai reste horizontal
    nx, ny = sides(x, y)
    surface = np.array([ground(*p) for p in zip(x, y)])
    ceiling = np.where(np.isnan(surface), np.inf, surface) - COVER
    ceiling = np.array([ceiling[max(i - 4, 0):i + 5].min() for i in range(len(s))])
    rails = []
    for place, station in zip(places, stations):
        box = [ground(np.interp(place + u, s, x) + v * np.interp(place, s, nx), np.interp(place + u, s, y) + v * np.interp(place, s, ny))
               for u in range(-16, 17, 4) for v in (-7, 0, 7)]
        rails.append(float(np.nanmin(box)) - DEPTHS.get((name, station["nom"]), DEPTH))
    knots = [place + side for place in places for side in (-half, half)]
    while True:
        z = np.minimum(np.interp(s, knots, np.repeat(rails, 2)), ceiling)
        # Jamais plus raide que la limite : on plonge plus tôt
        for i in range(1, len(z)):
            z[i] = min(z[i], z[i - 1] + SLOPE * STEP)
        for i in range(len(z) - 2, -1, -1):
            z[i] = min(z[i], z[i + 1] + SLOPE * STEP)
        # Une station entraînée vers le bas doit rester horizontale : on la creuse davantage
        low = [float(z[abs(s - place) <= half].min()) for place in places]
        if all(abs(a - b) < 0.05 for a, b in zip(low, rails)):
            break
        rails = low
    z = smooth(z, 3.0)
    print(f"{name} : {s[-1]:.0f} m, sol au moins {np.nanmin(surface - z):.1f} m au-dessus du rail, "
          f"pente {100 * abs(np.gradient(z) / STEP).max():.0f} %")
    return z


class Obstacles:
    """Bâtiments et chaussées autour d'un point, pour poser les accès sur un trottoir ou une place."""

    def __init__(self, data=zones.DATA):
        self.buildings, self.roads = [], []
        for path in sorted((data / "tuiles_geojson").glob("*.geojson")):
            for feature in json.loads(path.read_text(encoding="utf-8"))["features"]:
                shape = feature["geometry"]
                for polygon in shape["coordinates"] if shape["type"] == "MultiPolygon" else [shape["coordinates"]]:
                    ring = np.array([p[:2] for p in polygon[0]], dtype=np.float64)
                    self.buildings.append((ring.min(axis=0), ring.max(axis=0), ring))
        for feature in json.loads((data / "rues.geojson").read_text(encoding="utf-8"))["features"]:
            width = feature["properties"].get("largeur_de_chaussee")
            if width and feature["geometry"]["type"] == "LineString":
                line = np.array([p[:2] for p in feature["geometry"]["coordinates"]], dtype=np.float64)
                self.roads.append((line.min(axis=0), line.max(axis=0), line, width / 2))

    @staticmethod
    def distance(line, point) -> float:
        a, d = line[:-1], np.diff(line, axis=0)
        t = np.clip(((point - a) * d).sum(axis=1) / np.maximum((d * d).sum(axis=1), 1e-9), 0, 1)
        return float(np.hypot(*(a + t[:, None] * d - point).T).min())

    @staticmethod
    def contains(ring, point) -> bool:
        x, y = point
        a, b = ring, np.roll(ring, -1, axis=0)
        crossing = (a[:, 1] > y) != (b[:, 1] > y)
        a, b = a[crossing], b[crossing]
        return int((x < a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])).sum()) % 2 == 1

    def near(self, point, radius):
        touches = lambda item: (item[0] - radius < point).all() and (item[1] + radius > point).all()
        return [b for b in self.buildings if touches(b)], [r for r in self.roads if touches(r)]

    def free(self, point, buildings, roads) -> float:
        """Distance au premier bâtiment ou bord de chaussée ; négative à l'intérieur."""
        best = 30.0
        for _, _, ring in buildings:
            if self.contains(ring, point):
                return -1.0
            best = min(best, self.distance(ring, point))
        for _, _, line, half in roads:
            best = min(best, self.distance(line, point) - half)
        return best


def accesses(station, obstacles) -> list:
    """[x, y, altitude, dx, dy] : accès déplacé au besoin vers un endroit libre, et direction de sa porte."""
    found = []
    for raw in station["acces"]:
        origin = np.array(raw[:2], dtype=float)
        if not inside(*origin):
            continue
        buildings, roads = obstacles.near(origin, 60)
        best = None
        for radius in np.arange(0, 33, 1.5):
            for angle in np.arange(0, 2 * math.pi, math.pi / 8)[:1 if radius == 0 else None]:
                point = origin + radius * np.array([math.cos(angle), math.sin(angle)])
                if not inside(*point) or any(math.dist(point, f[:2]) < 12 for f in found) or any(math.dist(point, b) < 9 for b in BLOCKED):
                    continue
                if obstacles.free(point, buildings, roads) < KIOSK:
                    continue
                # Terrain plat, et de la place devant la porte
                heights = [ground(point[0] + dx, point[1] + dy) for dx in (-1.5, 1.5) for dy in (-1.5, 1.5)]
                if max(heights) - min(heights) > 0.8:
                    continue
                options = []
                for turn in np.arange(0, 2 * math.pi, math.pi / 8):
                    way = np.array([math.cos(turn), math.sin(turn)])
                    front = point + 3.5 * way
                    if inside(*front) and abs(ground(*front) - max(heights)) < 0.7:
                        options.append((min(obstacles.free(front, buildings, roads), 8.0), turn))
                if options and max(options)[0] > 1.0:
                    best = (point, max(heights), max(options)[1])
                    break
            if best:
                break
        if best:
            point, height, turn = best
            found.append([round(float(v), 2) for v in (*point, height, math.cos(turn), math.sin(turn))])
        else:
            print(f"  accès écarté, aucune place libre : {station['nom']} {raw}")
    return found


def spread(items: list, count: int) -> list:
    """Garde les accès les plus éloignés les uns des autres."""
    kept = items[:1]
    while len(kept) < min(count, len(items)):
        kept.append(max((i for i in items if i not in kept), key=lambda i: min(math.dist(i[:2], k[:2]) for k in kept)))
    return kept


def frequencies(name: str) -> list:
    departures, time = [], float(OPENING)
    for until, interval in INTERVALS[name]:
        while time < until * 3600:
            departures.append(round(time))
            time += interval
    return departures


def provisional(name, places, towards) -> list:
    """Passages réguliers. Heures des arrêts relatives au départ de la première station construite."""
    _, _, speed, acceleration = STOCK[name]
    missions = []
    for direction in (1, -1):
        order = range(len(places)) if direction > 0 else range(len(places) - 1, -1, -1)
        stops, time, previous = [], 0.0, None
        for rank in order:
            if previous is not None:
                time += math.ceil(shortest(abs(places[rank] - places[previous]), speed, acceleration) + 3)
            stops.append([rank, time - DWELL if previous is None else time, time if previous is None else time + DWELL])
            time = stops[-1][2]
            previous = rank
        mission = {"sens": direction, "vers": towards[direction], "arrets": stops}
        if name[0] == "F":  # deux cabines qui se croisent et gardent chacune leur voie
            travel = stops[-1][1]
            if travel + 2 * DWELL > FUNICULAR_INTERVAL:
                raise SystemExit(f"{name} : intervalle trop court pour {travel:.0f} s de trajet.")
            stops[0][1] = travel - FUNICULAR_INTERVAL
            stops[-1][2] = travel
            times = list(range(OPENING, 24 * 3600, FUNICULAR_INTERVAL))
            for way in (0, 1):
                first = way if direction > 0 else 1 - way
                missions.append({**mission, "voie": way, "departs": times[first::2]})
        else:
            shift = 0 if direction > 0 else 70
            missions.append({**mission, "voie": 0 if direction > 0 else 1, "departs": [t + shift for t in frequencies(name)]})
    return missions


def published(line, network, stations, places, name, towards) -> list:
    """Missions tirées des horaires TCL de reseau.json, limitées aux stations construites."""
    ranks = {station["nom"]: rank for rank, station in enumerate(stations)}
    _, _, speed, acceleration = STOCK[name]
    missions = []
    for trips in line["horaires"].values():
        for trip in trips:
            stops = []
            for identifier, arrival, departure in zip(trip["arrets"], trip["arrivees"], trip["departs"]):
                stop = network["arrets"].get(str(identifier))
                rank = ranks.get(short(stop["nom"])) if stop else None
                if rank is None or (stops and stops[-1][0] == rank):
                    continue
                if stops:
                    arrival = max(arrival, stops[-1][2] + shortest(abs(places[rank] - places[stops[-1][0]]), speed, acceleration))
                stops.append([rank, arrival if stops else departure - DWELL, max(departure, arrival + DWELL) if stops else departure])
            if len(stops) < 2:
                continue
            origin = stops[0][2]
            direction = 1 if stops[-1][0] > stops[0][0] else -1
            missions.append({"sens": direction, "vers": towards[direction], "voie": 0 if direction > 0 else 1,
                             "arrets": [[r, a - origin, d - origin] for r, a, d in stops],
                             "departs": [c + origin for c in trip["courses"]]})
    return missions


def main():
    network = json.loads((TRANSPORTS / "reseau.json").read_text(encoding="utf-8"))
    obstacles = Obstacles()
    lines = {}
    for name in STOCK:
        line = network["lignes"][name]
        way = line["sens"]["Aller"]
        stations = built_stations(network, way)
        x, y, s, places = course(name, way["trace"], stations)
        z = altitudes(name, x, y, s, places, stations)
        towards = {1: short(network["arrets"][str(way["arrets"][-1])]["nom"]), -1: short(network["arrets"][str(way["arrets"][0])]["nom"])}
        # Les funiculaires gardent leurs fréquences régulières : les cabines doivent se répondre
        real = line["horaires"] if name[0] != "F" else None
        missions = published(line, network, stations, places, name, towards) if real else provisional(name, places, towards)
        count, length, speed, acceleration = STOCK[name]
        lines[name] = {
            "type": line["type"], "couleur": line["couleur"], "provisoire": not real,
            "caisses": count, "caisse": length, "vitesse": speed, "acceleration": acceleration,
            "quai": half_platform(name), "pas": STEP,
            "points": [[round(float(v), 3) for v in p] for p in zip(x, y, z)],
            "stations": [{"nom": st["nom"], "s": round(p, 1), "central": (name, st["nom"]) in CENTRAL, "brut": st["acces"]} for st, p in zip(stations, places)],
            "missions": missions,
        }
    # Les accès d'une même station sont partagés entre ses lignes
    names = {}
    for name, line in lines.items():
        for station in line["stations"]:
            names.setdefault(station["nom"], []).append((name, station))
    for title, members in names.items():
        raw = []
        for _, station in members:
            raw += [a for a in station.pop("brut") if a not in raw]
        usable = accesses({"nom": title, "acces": raw}, obstacles)
        print(f"{title} ({', '.join(n for n, _ in members)}) : {len(usable)} accès sur {len(raw)}")
        usable = spread(usable, MAX_EXITS * len(members))
        for i, (_, station) in enumerate(members):
            station["acces"] = usable[i::len(members)]
            if not usable:
                raise SystemExit(f"{title} : aucun accès possible.")
    TRANSPORTS.mkdir(parents=True, exist_ok=True)
    (TRANSPORTS / "metro.json").write_text(json.dumps({
        "licence": "Lignes, stations et accès : SYTRAL Mobilités, Licence Ouverte 2.0", "lignes": lines,
    }, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
