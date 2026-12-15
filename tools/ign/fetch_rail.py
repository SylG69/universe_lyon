"""Télécharge la voie ferrée Lyon Saint-Paul – Sain-Bel et en tire data/rail/ligne.json, directement lisible par le jeu.

Tracé, gares, tunnels, ponts et passages à niveau : IGN BD TOPO. Altitude : MNT LiDAR HD de l'IGN (Licence Ouverte).
Blocs « sncf » et « horaires » : open data SNCF (ODbL) ; --sans-sncf les omet.
Lancement : python3 tools/ign/fetch_rail.py (bibliothèque standard seule). Voir docs/FERROVIAIRE.md.
"""
import array
import csv
import datetime
import heapq
import io
import json
import math
import sys
import urllib.parse
import urllib.request
import zipfile
from bisect import bisect_left
from collections import Counter, defaultdict
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "data" / "rail"
WFS = "https://data.geopf.fr/wfs/ows"
WMS = "https://data.geopf.fr/wms-r"
MNT_LAYER = "IGNF_LIDAR-HD_MNT_ELEVATION.ELEVATIONGRIDCOVERAGE.LAMB93"
SNCF = "https://ressources.data.sncf.com/api/explore/v2.1/catalog/datasets"
GTFS = "https://eu.ftp.opendatasoft.com/sncf/plandata/Export_OpenData_SNCF_GTFS_NewTripId.zip"

CORRIDOR = (823500, 6516000, 843000, 6530500)  # Lambert 93
DEPART, ARRIVEE = "Gare Saint-Paul", "Halte Ferroviaire de Sain-Bel"  # toponymes BD TOPO
LIGNE_SNCF = "782000"
LONGUEUR_PUBLIEE = 25480  # m, Saint-Paul – Sain-Bel, Wikipédia (point kilométrique SNCF de Sain-Bel : 25,525)
ZONE_CONSTRUITE = (841500, 6519000, 842500, 6520000)
TILE_SIZE = 500
PAS = 10  # écart maximal entre deux points (m)
MARGE_OUVRAGE = 10  # sol ignoré aux abords des tunnels et ponts (m)
LISSAGE = 60  # demi-fenêtre du lissage vertical (m)
PENTE_MAX = 35  # ‰, seuil d'alerte
PAGE = 1000


def get(url: str, params: dict | None = None) -> bytes:
    if params:
        url += "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=120) as response:
        return response.read()


def fetch_features(layer: str) -> list[dict]:
    features = {}
    start = 0
    while True:
        page = json.loads(get(WFS, {
            "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
            "TYPENAMES": f"BDTOPO_V3:{layer}", "SRSNAME": "EPSG:2154",
            "BBOX": ",".join(map(str, CORRIDOR)) + ",EPSG:2154",
            "OUTPUTFORMAT": "application/json", "SORTBY": "cleabs",
            "COUNT": PAGE, "STARTINDEX": start,
        }))["features"]
        for feat in page:
            features[feat["properties"]["cleabs"]] = feat
        if len(page) < PAGE:
            (OUT / "brut" / f"{layer}.geojson").write_text(json.dumps(
                {"type": "FeatureCollection", "features": list(features.values())}, ensure_ascii=False),
                encoding="utf-8")
            return list(features.values())
        start += PAGE


# --- Géométrie ---

def project(points, x, y) -> tuple[float, float]:
    """(distance au tracé, abscisse) du point ; points = [(s, x, y, ...)]."""
    best = (math.inf, 0.0)
    for a, b in zip(points, points[1:]):
        dx, dy = b[1] - a[1], b[2] - a[2]
        n = dx * dx + dy * dy
        t = max(0.0, min(1.0, ((x - a[1]) * dx + (y - a[2]) * dy) / n)) if n else 0.0
        best = min(best, (math.hypot(a[1] + t * dx - x, a[2] + t * dy - y), a[0] + t * (b[0] - a[0])))
    return best


def at(points, s) -> list[float]:
    """Point [x, y, z] du tracé à l'abscisse s."""
    i = max(1, min(len(points) - 1, bisect_left(points, s, key=lambda p: p[0])))
    a, b = points[i - 1], points[i]
    t = (s - a[0]) / (b[0] - a[0])
    return [round(p + t * (q - p), 2) for p, q in zip(a[1:4], b[1:4])]


def ring_of(feature) -> list:
    return feature["geometry"]["coordinates"][0][0][:-1]


def center_of(feature) -> tuple[float, float]:
    ring = ring_of(feature)
    return sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)


# --- Tracé ---

def node(point):
    return round(point[0], 1), round(point[1], 1)


def length(coords) -> float:
    return sum(math.dist(a[:2], b[:2]) for a, b in zip(coords, coords[1:]))


def shortest_path(features, start, goal):
    """[(tronçon, à retourner)] du nœud start au nœud goal (Dijkstra), ou None."""
    graph = defaultdict(list)
    for i, feat in enumerate(features):
        coords = feat["geometry"]["coordinates"]
        a, b, size = node(coords[0]), node(coords[-1]), length(coords)
        graph[a].append((b, size, i, False))
        graph[b].append((a, size, i, True))
    done, previous, heap = set(), {}, [(0.0, start, None)]
    while heap:
        dist, current, via = heapq.heappop(heap)
        if current in done:
            continue
        done.add(current)
        previous[current] = via
        if current == goal:
            break
        for other, size, i, reverse in graph[current]:
            if other not in done:
                heapq.heappush(heap, (dist + size, other, (current, i, reverse)))
    if goal not in previous:
        return None
    path = []
    while previous[goal]:
        goal, i, reverse = previous[goal]
        path.append((features[i], reverse))
    return path[::-1]


def route(features, depart, arrivee):
    """Plus court chemin couvrant en entier les tronçons les plus proches des deux gares."""
    def nearest(point):
        return min(features, key=lambda f: project([(0, *p[:2]) for p in f["geometry"]["coordinates"]], *point)[0])
    first, last = (nearest(p)["geometry"]["coordinates"] for p in (depart, arrivee))
    paths = [shortest_path(features, node(a), node(b)) for a in (first[0], first[-1]) for b in (last[0], last[-1])]
    if None in paths:
        raise RuntimeError("Le graphe des voies ne relie pas les deux gares.")
    return max(paths, key=lambda path: sum(length(f["geometry"]["coordinates"]) for f, _ in path))


def chain(path, step=PAS):
    """Points [(s, x, y, z BD TOPO, position au sol)] espacés au plus de step, et portions [(début, fin, propriétés)]."""
    points, sections, s, end = [], [], 0.0, None
    for feat, reverse in path:
        coords = feat["geometry"]["coordinates"]
        coords = coords[::-1] if reverse else coords
        if end and math.dist(end[:2], coords[0][:2]) > 0.2:
            raise RuntimeError(f"Trou dans le tracé à {s:.0f} m")
        end = coords[-1]
        level = int(feat["properties"]["position_par_rapport_au_sol"])
        begin = s
        for a, b in zip(coords, coords[1:]):
            size = math.dist(a[:2], b[:2])
            if not size:
                continue
            count = math.ceil(size / step)
            for k in range(count):
                points.append((s + size * k / count, *(p + (q - p) * k / count for p, q in zip(a, b)), level))
            s += size
        sections.append((begin, s, feat["properties"]))
    points.append((s, *end, level))
    return points, sections


def merge(sections, value):
    """Regroupe les portions contiguës de même valeur : [(début, fin, valeur)]."""
    merged = []
    for begin, end, properties in sections:
        v = value(properties)
        if merged and merged[-1][2] == v:
            merged[-1] = (merged[-1][0], end, v)
        else:
            merged.append((begin, end, v))
    return merged


# --- Altitude ---

def sample_mnt(points) -> list[float | None]:
    """Altitude du sol (MNT LiDAR HD, 1 m) sous chaque point, une tuile à la fois."""
    tiles = defaultdict(list)
    for i, p in enumerate(points):
        tiles[int(p[1] // TILE_SIZE), int(p[2] // TILE_SIZE)].append(i)
    ground = [None] * len(points)
    for (ix, iy), indices in tiles.items():
        xmin, ymin = ix * TILE_SIZE, iy * TILE_SIZE
        raw = get(WMS, {
            "SERVICE": "WMS", "VERSION": "1.3.0", "REQUEST": "GetMap", "LAYERS": MNT_LAYER,
            "STYLES": "", "CRS": "EPSG:2154", "BBOX": f"{xmin},{ymin},{xmin + TILE_SIZE},{ymin + TILE_SIZE}",
            "WIDTH": TILE_SIZE, "HEIGHT": TILE_SIZE, "FORMAT": "image/x-bil;bits=32",
        })
        if len(raw) != TILE_SIZE ** 2 * 4:
            raise RuntimeError(f"Réponse MNT inattendue : {raw[:300]!r}")
        z = array.array("f", raw)
        if sys.byteorder == "big":
            z.byteswap()
        for i in indices:
            col = int(points[i][1] - xmin)
            row = min(TILE_SIZE - 1, int(ymin + TILE_SIZE - points[i][2]))
            value = z[row * TILE_SIZE + col]
            ground[i] = value if -100 < value < 5000 else None
    return ground


def fit(samples, s, window) -> float:
    """Altitude en s de la droite ajustée sur les échantillons (s, z) voisins, pondérés par la distance."""
    near = [(q - s, z, (1 - (abs(q - s) / window) ** 3) ** 3) for q, z in samples if abs(q - s) < window]
    w = sum(n[2] for n in near)
    ms, mz = sum(n[0] * n[2] for n in near) / w, sum(n[1] * n[2] for n in near) / w
    var = sum(n[2] * (n[0] - ms) ** 2 for n in near)
    slope = sum(n[2] * (n[0] - ms) * (n[1] - mz) for n in near) / var if var > 1 else 0.0
    return mz - slope * ms


def rail_profile(points, sections, ground, window=LISSAGE) -> list[float]:
    """Altitude de la voie : sol lissé à l'air libre, droite d'une tête à l'autre dans les tunnels et sur les ponts."""
    works = [(a, b) for a, b, p in sections if p["position_par_rapport_au_sol"] != "0"]
    samples = [(p[0], z) for p, z in zip(points, ground) if z is not None
               and not any(a - MARGE_OUVRAGE <= p[0] <= b + MARGE_OUVRAGE for a, b in works)]
    if not samples:
        raise RuntimeError("Aucune altitude exploitable.")
    for limit in (2.0, 0.75):  # écarte les points qui sortent nettement du profil local
        samples = [q for i, q in enumerate(samples)
                   if abs(fit(samples[max(0, i - 80):i + 81], q[0], window) - q[1]) < limit] or samples
    keys = [q[0] for q in samples]
    smooth = [(q[0], fit(samples[max(0, i - 80):i + 81], q[0], window)) for i, q in enumerate(samples)]
    profile = []
    for s, *_ in points:
        i = bisect_left(keys, s)
        if i == 0 or i == len(keys):
            profile.append(smooth[min(i, len(keys) - 1)][1])
        else:
            (a, za), (b, zb) = smooth[i - 1], smooth[i]
            profile.append(za + (zb - za) * (s - a) / (b - a))
    return profile


# --- SNCF (ODbL) ---

def sncf_records(dataset: str) -> list[dict]:
    return json.loads(get(f"{SNCF}/{dataset}/exports/json", {"where": f'code_ligne="{LIGNE_SNCF}"'}))


def pk(text: str) -> int:
    """« 018+721 » -> 18721 m."""
    km, m = text.split("+")
    return int(km) * 1000 + int(m)


def sncf_block(points, stations, stops) -> dict:
    platforms = []
    for q in sncf_records("liste-des-quais"):
        ends = sorted((project(points, q[f"x_{e}_l93"], q[f"y_{e}_l93"]) for e in "df"), key=lambda v: v[1])
        (d0, s0), (d1, s1) = ends
        if max(d0, d1) > 30:
            continue
        # Dans la source, quelques quais ont des coordonnées sans rapport avec leur longueur ou leur point kilométrique
        coherent = abs(s1 - s0 - q["longueur"]) < 0.15 * q["longueur"] and abs(s0 - pk(q["pkd"])) < 60
        station = min(stations, key=lambda g: abs(g["s"] - (s0 + s1) / 2))
        platforms.append({"gare": station["nom"], "quai": q["libelle"], "voie": q["code_voie"].split("-")[-1],
                          "longueur": q["longueur"], "s_debut": round(s0, 1), "s_fin": round(s1, 1),
                          "position_fiable": coherent})
    crossings = []
    for c in sncf_records("liste-des-passages-a-niveau"):
        distance, s = project(points, c["x_l93"], c["y_l93"])
        if distance < 30:
            crossings.append({"nom": c["libelle"], "pk": pk(c["pk"]), "s": round(s, 1),
                              "classe": c["mnemo"], "voie_traversee": c["obstacle"]})
    return {
        "licence": "ODbL 1.0, SNCF Réseau (ressources.data.sncf.com)",
        "code_ligne": LIGNE_SNCF,
        "points_kilometriques": {name: pk(g["pk"]) for g, name in stops},
        "vitesses": [{"pk_debut": pk(v["pkd"]), "pk_fin": pk(v["pkf"]), "km_h": int(v["v_max"])}
                     for v in sorted(sncf_records("vitesse-maximale-nominale-sur-ligne"), key=lambda v: v["pkd"])],
        "exploitation": [{"pk_debut": pk(r["pkd"]), "pk_fin": pk(r["pkf"]), "regime": r["exploitati"]}
                         for r in sorted(sncf_records("regime-dexploitation-des-lignes"), key=lambda r: r["pkd"])],
        "quais": sorted(platforms, key=lambda q: q["s_debut"]),
        "passages_a_niveau": sorted(crossings, key=lambda c: c["s"]),
    }


def typical_weekday(trips_per_day: Counter) -> str:
    """Premier mardi ou jeudi ayant le nombre de trains le plus courant en semaine (donc hors vacances et fêtes)."""
    weekdays = {d: n for d, n in trips_per_day.items() if datetime.datetime.strptime(d, "%Y%m%d").weekday() in (1, 3)}
    mode = Counter(weekdays.values()).most_common(1)[0][0]
    return min(d for d, n in weekdays.items() if n == mode)


def timetable(archive, stops_by_uic: dict[str, str]) -> dict:
    """Trains d'un jour type s'arrêtant à au moins deux gares de la ligne. Les cars sont ignorés."""
    def rows(name):
        return csv.DictReader(io.TextIOWrapper(archive.open(name), "utf-8-sig"))

    prefix = "StopPoint:OCETrain TER-"
    calls = defaultdict(list)
    for r in rows("stop_times.txt"):
        if r["stop_id"].startswith(prefix):
            name = stops_by_uic.get(r["stop_id"][len(prefix):])
            if name:
                calls[r["trip_id"]].append((int(r["stop_sequence"]), name, r["arrival_time"][:5], r["departure_time"][:5]))
    trips = {r["trip_id"]: r for r in rows("trips.txt") if len(calls.get(r["trip_id"], ())) > 1}
    routes = {r["route_id"]: r for r in rows("routes.txt")}
    per_service = Counter(t["service_id"] for t in trips.values())
    per_day, running = Counter(), defaultdict(set)
    for r in rows("calendar_dates.txt"):
        if r["service_id"] in per_service and r["exception_type"] == "1":
            per_day[r["date"]] += per_service[r["service_id"]]
            running[r["date"]].add(r["service_id"])
    day = typical_weekday(per_day)
    trains = []
    for trip_id, trip in trips.items():
        if trip["service_id"] in running[day]:
            info = routes[trip["route_id"]]
            trains.append({
                "numero": trip["trip_headsign"], "ligne": info["route_short_name"],
                "relation": info["route_long_name"],
                "arrets": [{"gare": c[1], "arrivee": c[2], "depart": c[3]} for c in sorted(calls[trip_id])],
            })
    trains.sort(key=lambda t: t["arrets"][0]["depart"])
    return {"licence": "ODbL 1.0, SNCF Voyageurs (GTFS « Réseau SNCF TGV, Intercités et TER »)",
            "jour": f"{day[:4]}-{day[4:6]}-{day[6:]}", "trains": trains}


# --- Assemblage ---

def checks(points, stations) -> dict:
    """Contrôles consignés dans le fichier ; affichés par main()."""
    slopes = []
    for p in points:  # pente moyenne sur 100 m
        if p[0] + 100 <= points[-1][0]:
            slopes.append(((at(points, p[0] + 100)[2] - p[3]) * 10, p[0]))
    steepest = max(slopes, key=lambda v: abs(v[0]))
    turns = []
    for a, b, c in zip(points, points[1:], points[2:]):
        angle = math.atan2(c[2] - b[2], c[1] - b[1]) - math.atan2(b[2] - a[2], b[1] - a[1])
        turns.append((abs(math.degrees(math.remainder(angle, math.tau))), b[0]))
    xmin, ymin, xmax, ymax = ZONE_CONSTRUITE
    inside = [b[0] - a[0] for a, b in zip(points, points[1:]) if xmin <= a[1] <= xmax and ymin <= a[2] <= ymax]
    fleurieux = next((g["s"] for g in stations if "Fleurieux" in g["nom"]), points[-1][0])

    def tiles(limit):
        return len({(p[1] // TILE_SIZE, p[2] // TILE_SIZE) for p in points if p[0] <= limit})
    return {
        "longueur_publiee": LONGUEUR_PUBLIEE,
        "longueur_entre_gares": round(stations[-1]["s"] - stations[0]["s"], 1),
        "ecart_max_entre_points": round(max(b[0] - a[0] for a, b in zip(points, points[1:])), 2),
        "pente_max_pour_mille": round(steepest[0], 1), "pente_max_s": round(steepest[1]),
        "pentes_suspectes_s": [round(s) for v, s in slopes if abs(v) > PENTE_MAX],
        "angle_max_degres": round(max(turns)[0], 1), "angle_max_s": round(max(turns)[1]),
        "gares_a_plus_de_20_m": [g["nom"] for g in stations if g["distance_trace"] > 20],
        "longueur_dans_zone_construite": round(sum(inside), 1),
        "tuiles_500_m_jusqu_a_fleurieux": tiles(fleurieux), "tuiles_500_m_total": tiles(points[-1][0]),
    }


def main():
    (OUT / "brut").mkdir(parents=True, exist_ok=True)
    tracks = [f for f in fetch_features("troncon_de_voie_ferree")
              if f["properties"]["nature"] == "Voie ferrée principale" and f["properties"]["etat_de_l_objet"] == "En service"]
    equipment = [f for f in fetch_features("equipement_de_transport")
                 if f["properties"]["nature"].startswith(("Gare voyageurs", "Arrêt voyageurs"))
                 and not f["properties"]["nature_detaillee"]]
    by_name = {f["properties"]["toponyme"]: f for f in equipment}
    path = route(tracks, center_of(by_name[DEPART]), center_of(by_name[ARRIVEE]))
    raw, sections = chain(path)
    print(f"tracé : {len(path)} tronçons, {raw[-1][0] / 1000:.2f} km ; altitude du sol en cours")
    ground = sample_mnt(raw)
    points = [(p[0], p[1], p[2], z) for p, z in zip(raw, rail_profile(raw, sections, ground))]

    stations = []
    for feat in equipment:
        ring = [(0, *p[:2]) for p in ring_of(feat)]
        distance = min(project(points, *p[1:])[0] for p in ring)
        if distance < 60:
            s = project(points, *center_of(feat))[1]
            x, y, z = at(points, s)
            stations.append({"nom": feat["properties"]["toponyme"], "s": round(s, 1), "x": x, "y": y, "z": z,
                             "distance_trace": round(distance, 1),
                             "emprise": [[round(p[1], 1), round(p[2], 1)] for p in ring]})
    stations.sort(key=lambda g: g["s"])

    crossings = []
    for feat in fetch_features("point_du_reseau"):
        if feat["properties"]["nature"] == "Passage à niveau":
            distance, s = project(points, *feat["geometry"]["coordinates"][:2])
            if distance < 5:
                x, y, z = at(points, s)
                crossings.append({"nom": feat["properties"]["toponyme"], "s": round(s, 1), "x": x, "y": y, "z": z})

    def spans(wanted):
        return [{"s_debut": round(a, 1), "s_fin": round(b, 1)}
                for a, b, v in merge(sections, lambda p: (int(p["position_par_rapport_au_sol"]) > 0)
                                     - (int(p["position_par_rapport_au_sol"]) < 0)) if v == wanted]

    result = {
        "description": "Voie ferrée Lyon Saint-Paul – Sain-Bel. s : abscisse en mètres depuis le heurtoir de Saint-Paul.",
        "crs": "EPSG:2154 (Lambert 93), altitude NGF-IGN69",
        "licence": "Licence Ouverte 2.0, IGN (BD TOPO, LiDAR HD), sauf blocs « sncf » et « horaires » : ODbL 1.0",
        "telecharge_le": datetime.date.today().isoformat(),
        "longueur": round(points[-1][0], 1),
        "colonnes_points": ["s", "x", "y", "z"],
        "points": [[round(p[0], 2), round(p[1], 2), round(p[2], 2), round(p[3], 2)] for p in points],
        "tunnels": spans(-1),
        "ponts": spans(1),
        "voies": [{"s_debut": round(a, 1), "s_fin": round(b, 1), "nombre": n}
                  for a, b, n in merge(sections, lambda p: p["nombre_de_voies"])],
        "gares": stations,
        "passages_a_niveau": sorted(crossings, key=lambda c: c["s"]),
        "controles": checks(points, stations),
    }
    # Altitudes BD TOPO aberrantes : à l'air libre, loin du profil retenu
    result["controles"]["altitudes_bdtopo_ecartees_s"] = [
        round(r[0]) for r, p in zip(raw, points) if r[4] == 0 and abs(r[3] - p[3]) > 2.5]
    result["controles"]["sol_a_plus_de_1_m_s"] = [
        round(r[0]) for r, p, z in zip(raw, points, ground) if r[4] == 0 and z is not None and abs(z - p[3]) > 1]

    if "--sans-sncf" not in sys.argv:
        stops = []
        for g in sncf_records("liste-des-gares"):
            distance, s = project(points, g["x_l93"], g["y_l93"])
            if distance < 200 and g["voyageurs"] == "O":
                stops.append((g, min(stations, key=lambda station: abs(station["s"] - s))["nom"]))
        stops.sort(key=lambda v: v[0]["pk"])
        result["sncf"] = sncf_block(points, stations, stops)
        gtfs = OUT / "brut" / "sncf_gtfs.zip"
        gtfs.write_bytes(get(GTFS))
        with zipfile.ZipFile(gtfs) as archive:
            result["horaires"] = timetable(archive, {g["code_uic"]: name for g, name in stops})
        print(f"horaires du {result['horaires']['jour']} : {len(result['horaires']['trains'])} trains")

    # Un point par ligne : lisible et comparable
    text = json.dumps({**result, "points": "@"}, ensure_ascii=False, indent=1)
    rows = ",\n".join(json.dumps(p) for p in result["points"])
    (OUT / "ligne.json").write_text(text.replace('"@"', f"[\n{rows}\n ]"), encoding="utf-8")
    for g in stations:
        print(f"{g['s']:8.0f} m  z {g['z']:6.1f}  à {g['distance_trace']:4.1f} m  {g['nom']}")
    print(json.dumps(result["controles"], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
