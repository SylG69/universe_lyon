"""Récupère métro, funiculaires, tramways (TCL) et trains des gares de Lyon (SNCF) : data/transports/reseau.json.

Lignes, tracés, arrêts et accès TCL : WFS public de la Métropole. Trains : GTFS public SNCF.
Horaires TCL : leur GTFS exige un compte gratuit ; le déposer dans data/sources/gtfs/GTFS_TCL.ZIP,
sinon les lignes TCL sortent avec « horaires » à null.
Lancement : python3 tools/transports/fetch_horaires.py [--date AAAAMMJJ] [--hors-ligne]. Voir docs/TRANSPORTS.md.
"""
import argparse
import csv
import datetime
import difflib
import io
import json
import math
import re
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data"
SOURCES = DATA / "sources" / "gtfs"
OUTPUT = DATA / "transports" / "reseau.json"
GTFS_SNCF = "https://eu.ftp.opendatasoft.com/sncf/plandata/Export_OpenData_SNCF_GTFS_NewTripId.zip"
WFS = "https://data.grandlyon.com/geoserver/sytral/ows"
COUCHES = {"lignes_mf": "tcllignemf_2_0_0", "lignes_tram": "tcllignetram_2_0_0",
           "arrets": "tclarret", "acces": "tclstation"}
DATE = "20270112"  # mardi ; vacances de la zone A : 19/12/2026-03/01/2027 et 13-28/02/2027
FAMILLES = {"MET": "metro", "FUN": "funiculaire", "TRA": "tramway"}
MODES_TCL = {"0": "tramway", "1": "metro", "7": "funiculaire"}  # route_type du GTFS
MODES_TCL.update({str(n): "tramway" for n in range(900, 907)} | {"400": "metro", "401": "metro", "402": "metro",
                                                                "1400": "funiculaire"})
# Codes UIC. Saint-Exupéry est hors de la commune (aéroport).
GARES = {"87723197": "Lyon Part-Dieu", "87722025": "Lyon Perrache", "87721001": "Lyon Vaise",
         "87721159": "Lyon Saint-Paul", "87721175": "Lyon Gorge de Loup", "87282624": "Lyon Jean Macé",
         "87762906": "Lyon Saint-Exupéry TGV"}
ECART_MAX = 100  # m ; au-delà, l'arrêt n'est pas sur le tracé nominal (renforts, déviations)
JOURS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")

# --- Projection : mêmes formules que tools/blender/projection.py, sans numpy ---
A, F = 6378137.0, 1 / 298.257222101  # ellipsoïde GRS80
E = math.sqrt(2 * F - F * F)


def _t(lat):
    s = E * math.sin(lat)
    return math.tan(math.pi / 4 - lat / 2) / ((1 - s) / (1 + s)) ** (E / 2)


def _m(lat):
    return math.cos(lat) / math.sqrt(1 - (E * math.sin(lat)) ** 2)


_LAT1, _LAT2 = math.radians(44), math.radians(49)
_N = math.log(_m(_LAT1) / _m(_LAT2)) / math.log(_t(_LAT1) / _t(_LAT2))
_C = A * _m(_LAT1) / (_N * _t(_LAT1) ** _N)
_R0 = _C * _t(math.radians(46.5)) ** _N


def lambert93(lon: float, lat: float) -> tuple[float, float]:
    """WGS84 (degrés) vers Lambert 93 ; l'écart WGS84/RGF93, inférieur au mètre, est négligé."""
    r, theta = _C * _t(math.radians(lat)) ** _N, _N * math.radians(lon - 3)
    return round(700000 + r * math.sin(theta), 2), round(6600000 + _R0 - r * math.cos(theta), 2)


# --- Téléchargement ---
def telecharger(url: str, cible: Path):
    temporaire = cible.with_name(cible.name + ".part")
    requete = urllib.request.Request(url, headers={"User-Agent": "Python-urllib"})
    with urllib.request.urlopen(requete, timeout=180) as reponse, temporaire.open("wb") as sortie:
        while bloc := reponse.read(1 << 16):
            sortie.write(bloc)
    temporaire.replace(cible)


def telecharger_tout():
    SOURCES.mkdir(parents=True, exist_ok=True)
    for nom, couche in COUCHES.items():
        telecharger(WFS + "?" + urllib.parse.urlencode({
            "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature", "SRSNAME": "EPSG:4171",
            "TYPENAMES": f"sytral:tcl_sytral.{couche}", "OUTPUTFORMAT": "application/json", "SORTBY": "gid",
        }), SOURCES / f"tcl_{nom}.geojson")
    telecharger(GTFS_SNCF, SOURCES / "GTFS_SNCF.zip")


# --- Lecture GTFS ---
def lire(archive: zipfile.ZipFile, nom: str):
    """Lignes d'une table en flux ; rien si la table, facultative, est absente."""
    if nom in archive.namelist():
        with archive.open(nom) as brut:
            yield from csv.DictReader(io.TextIOWrapper(brut, "utf-8-sig", newline=""))


def secondes(heure: str):
    """« 25:10:00 » donne 90600 : les heures au-delà de 24 h restent rattachées au jour de service."""
    if not heure.strip():
        return None
    h, m, s = map(int, heure.split(":"))
    return h * 3600 + m * 60 + s


def services_actifs(archive, date: str) -> set:
    jour = JOURS[datetime.datetime.strptime(date, "%Y%m%d").weekday()]
    actifs = {r["service_id"] for r in lire(archive, "calendar.txt")
              if r[jour] == "1" and r["start_date"] <= date <= r["end_date"]}
    for r in lire(archive, "calendar_dates.txt"):
        if r["date"] == date:
            (actifs.add if r["exception_type"] == "1" else actifs.discard)(r["service_id"])
    return actifs


def validite(archive) -> list:
    """Première et dernière date couvertes par les calendriers."""
    bornes = None
    for table, cles in (("calendar.txt", ("start_date", "end_date")), ("calendar_dates.txt", ("date",))):
        for r in lire(archive, table):
            for cle in cles:
                bornes = (min(bornes[0], r[cle]), max(bornes[1], r[cle])) if bornes else (r[cle], r[cle])
    return list(bornes or ())


def combler(temps: list) -> list:
    """Interpole les heures absentes entre deux heures connues."""
    connus = [i for i, t in enumerate(temps) if t is not None]
    for a, b in zip(connus, connus[1:]):
        for i in range(a + 1, b):
            temps[i] = round(temps[a] + (temps[b] - temps[a]) * (i - a) / (b - a))
    return temps


def courses(archive, trips: dict) -> dict:
    """trip_id -> [(arrivée, départ, stop_id)] dans l'ordre, pour les seules courses demandées."""
    brut = {}
    for r in lire(archive, "stop_times.txt"):
        if r["trip_id"] in trips:
            brut.setdefault(r["trip_id"], []).append(
                (int(r["stop_sequence"]), secondes(r["arrival_time"]), secondes(r["departure_time"]), r["stop_id"]))
    resultat = {}
    for trip_id, lignes in brut.items():
        lignes.sort()
        arr = combler([a if a is not None else d for _, a, d, _ in lignes])
        dep = combler([d if d is not None else a for _, a, d, _ in lignes])
        if None not in arr + dep:
            resultat[trip_id] = list(zip(arr, dep, [x[3] for x in lignes]))
    return resultat


def horaires_urbains(archive, date: str) -> dict:
    """Nom de ligne -> {type, directions} ; une « mission » regroupe les courses de mêmes arrêts et mêmes temps."""
    actifs = services_actifs(archive, date)
    routes = {r["route_id"]: (r["route_short_name"].strip(), MODES_TCL[r["route_type"]])
              for r in lire(archive, "routes.txt") if r["route_type"] in MODES_TCL}
    trips = {r["trip_id"]: (r["route_id"], r.get("direction_id") or "0", r.get("trip_headsign") or "")
             for r in lire(archive, "trips.txt") if r["route_id"] in routes and r["service_id"] in actifs}
    frequences = {}
    for r in lire(archive, "frequencies.txt"):
        if r["trip_id"] in trips:
            frequences.setdefault(r["trip_id"], []).extend(
                range(secondes(r["start_time"]), secondes(r["end_time"]), int(r["headway_secs"])))
    missions = {}
    for trip_id, passages in courses(archive, trips).items():
        route_id, direction, destination = trips[trip_id]
        debut = passages[0][1]
        cle = (route_id, direction, destination, tuple(p[2] for p in passages),
               tuple(p[0] - debut for p in passages), tuple(p[1] - debut for p in passages))
        missions.setdefault(cle, []).extend(frequences.get(trip_id, [debut]))
    lignes = {}
    for (route_id, direction, destination, arrets, arr, dep), departs in missions.items():
        nom, mode = routes[route_id]
        ligne = lignes.setdefault(nom, {"type": mode, "directions": {}})
        ligne["directions"].setdefault(direction, []).append(
            {"destination": destination, "arrets": arrets, "arrivees": arr, "departs": dep,
             "courses": sorted(departs)})
    return lignes


def departs_arret(missions: list, arret: str) -> list:
    """Départs (secondes) d'un arrêt dans une direction ; le terminus d'arrivée n'en a pas."""
    return sorted(t0 + m["departs"][i] for m in missions for i, a in enumerate(m["arrets"][:-1]) if a == arret
                  for t0 in m["courses"])


# --- Trains ---
def horaires_gares(archive, date: str) -> dict:
    """Passages dans les gares de Lyon ; autocars et navettes exclus."""
    actifs = services_actifs(archive, date)
    routes = {r["route_id"]: r for r in lire(archive, "routes.txt") if r["route_type"] in ("0", "1", "2")}
    trips = {r["trip_id"]: (r["route_id"], r["trip_headsign"]) for r in lire(archive, "trips.txt")
             if r["service_id"] in actifs and r["route_id"] in routes}
    noms, positions = {}, {}
    for r in lire(archive, "stops.txt"):
        noms[r["stop_id"]] = r["stop_name"]
        uic = r["stop_id"][-8:]
        if uic in GARES and r["stop_id"].startswith("StopArea:"):
            positions[uic] = lambert93(float(r["stop_lon"]), float(r["stop_lat"]))
    gares = {uic: [] for uic in GARES}
    for trip_id, passages in courses(archive, trips).items():
        route_id, numero = trips[trip_id]
        ligne = routes[route_id]
        for i, (arr, dep, stop_id) in enumerate(passages):
            service = re.sub(r"^StopPoint:OCE|-\d+$", "", stop_id)
            if stop_id[-8:] not in gares or service.startswith(("Car", "Navette")):
                continue
            passage = [arr if i else None, dep if i < len(passages) - 1 else None, service, numero,
                       ligne["route_short_name"], noms[passages[0][2]], noms[passages[-1][2]]]
            if passage not in gares[stop_id[-8:]]:
                gares[stop_id[-8:]].append(passage)
    return {uic: {"nom": GARES[uic], "x": positions[uic][0], "y": positions[uic][1],
                  "passages": sorted(p, key=lambda v: v[1] if v[1] is not None else v[0])}
            for uic, p in gares.items() if uic in positions}


# --- Réseau TCL (WFS) ---
def abscisse(trace: list, x: float, y: float) -> tuple[float, float]:
    """(distance au tracé, abscisse curviligne du point le plus proche), en mètres."""
    meilleur, cumul = (math.inf, 0.0), 0.0
    for (x0, y0), (x1, y1) in zip(trace, trace[1:]):
        longueur = math.hypot(x1 - x0, y1 - y0)
        if longueur:
            t = min(1, max(0, ((x - x0) * (x1 - x0) + (y - y0) * (y1 - y0)) / longueur ** 2))
            distance = math.hypot(x - x0 - t * (x1 - x0), y - y0 - t * (y1 - y0))
            meilleur = min(meilleur, (distance, cumul + t * longueur))
            cumul += longueur
    return meilleur


def a_l_envers(origine: str, premier: str, dernier: str) -> bool:
    """Vrai si l'origine annoncée du sens ressemble plus au dernier arrêt du tracé qu'au premier."""
    def proche(nom):
        return difflib.SequenceMatcher(None, origine.lower(), nom.lower()).ratio()
    return proche(dernier) > proche(premier)


def reseau_tcl(lignes_wfs: list, arrets_wfs: list, acces_wfs: list) -> tuple[dict, dict]:
    """(lignes, arrêts) : arrêts ordonnés le long du tracé officiel de chaque sens."""
    lignes = {}
    for feat in lignes_wfs:
        p, geometrie = feat["properties"], feat["geometry"]["coordinates"]
        if p["type_trace"] != "NOM":  # « TVX » : itinéraires de travaux
            continue
        if len(geometrie) != 1:
            raise ValueError(f"Tracé {p['code_trace']} en {len(geometrie)} morceaux : cas non prévu.")
        ligne = lignes.setdefault(p["ligne"], {
            "type": FAMILLES[p["famille_transport"]], "couleur": p["couleur_hex"], "sens": {}, "horaires": None})
        ligne["sens"][p["sens"]] = {"nom": p["nom_trace"], "trace": [lambert93(*c[:2]) for c in geometrie[0]],
                                    "arrets": [], "origine": p["nom_origine"]}
    arrets = {}
    for feat in arrets_wfs:
        p = feat["properties"]
        for desserte in (p["desserte"] or "").split(","):
            code, _, sens = desserte.partition(":")
            sens = {"A": "Aller", "R": "Retour"}.get(sens)
            if code not in lignes or sens not in lignes[code]["sens"]:
                continue
            x, y = lambert93(*feat["geometry"]["coordinates"][:2])
            arrets.setdefault(str(p["id"]), {"nom": p["nom"], "x": x, "y": y, "acces": []})
            distance, position = abscisse(lignes[code]["sens"][sens]["trace"], x, y)
            if distance > ECART_MAX:
                lignes[code]["sens"][sens].setdefault("arrets_hors_trace", []).append(str(p["id"]))
            else:
                lignes[code]["sens"][sens]["arrets"].append((position, distance, str(p["id"])))
    for ligne in lignes.values():
        for sens in ligne["sens"].values():
            sens["arrets"].sort()
            origine = sens.pop("origine")
            if sens["arrets"] and a_l_envers(origine, *(arrets[sens["arrets"][i][2]]["nom"] for i in (0, -1))):
                sens["trace"].reverse()  # funiculaires : même dessin publié pour les deux sens
                sens["arrets"] = sorted((*reversed(abscisse(sens["trace"], arrets[a]["x"], arrets[a]["y"])), a)
                                        for _, _, a in sens["arrets"])
            sens["abscisses"] = [round(a[0], 1) for a in sens["arrets"]]
            sens["ecart_max_trace"] = round(max((a[1] for a in sens["arrets"]), default=0), 1)
            sens["arrets"] = [a[2] for a in sens["arrets"]]
    for feat in acces_wfs:
        for arret in (feat["properties"]["desserte"] or "").split(","):
            if arret.strip() in arrets:
                arrets[arret.strip()]["acces"].append(lambert93(*feat["geometry"]["coordinates"][:2]))
    return lignes, arrets


# --- Contrôle ---
def hhmm(t) -> str:
    return f"{t // 3600:02d}:{t % 3600 // 60:02d}"


def intervalle(departs: list, debut: int, fin: int) -> str:
    """Intervalle moyen entre deux heures, en minutes."""
    n = sum(debut * 3600 <= t < fin * 3600 for t in departs)
    return f"{(fin - debut) * 60 / n:.1f} min" if n else "aucun"


def controler(reseau: dict):
    for nom, ligne in sorted(reseau["lignes"].items()):
        sens = " ; ".join(f"{s} {len(v['arrets'])} arrêts, écart max au tracé {v['ecart_max_trace']} m"
                          + (f", {len(v['arrets_hors_trace'])} hors tracé" if "arrets_hors_trace" in v else "")
                          for s, v in ligne["sens"].items())
        print(f"{ligne['type']} {nom} : {sens}")
        for direction, missions in (ligne["horaires"] or {}).items():
            premier = max(missions, key=lambda m: len(m["courses"]))["arrets"][0]
            departs = departs_arret(missions, premier)
            print(f"  direction {direction}, arrêt {premier} : {hhmm(departs[0])}-{hhmm(departs[-1])}, "
                  f"pointe 7-9 h {intervalle(departs, 7, 9)}, creux 10-15 h {intervalle(departs, 10, 15)}")
    for gare in reseau["gares"].values():
        departs = [p[1] for p in gare["passages"] if p[1] is not None]
        resume = (f"départs {hhmm(min(departs))}-{hhmm(max(departs))}, pointe 7-9 h {intervalle(departs, 7, 9)}, "
                  f"creux 10-15 h {intervalle(departs, 10, 15)}") if departs else "aucun départ"
        print(f"{gare['nom']} : {len(gare['passages'])} passages, {len(departs)} départs, {resume}")


def main():
    options = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    options.add_argument("--date", default=DATE, help="jour de service, AAAAMMJJ")
    options.add_argument("--hors-ligne", action="store_true", help="réutilise les fichiers déjà téléchargés")
    args = options.parse_args()
    if not args.hors_ligne:
        telecharger_tout()

    couche = {n: json.loads((SOURCES / f"tcl_{n}.geojson").read_text(encoding="utf-8"))["features"] for n in COUCHES}
    lignes, arrets = reseau_tcl(couche["lignes_mf"] + couche["lignes_tram"], couche["arrets"], couche["acces"])
    with zipfile.ZipFile(SOURCES / "GTFS_SNCF.zip") as archive:
        gares, validite_sncf = horaires_gares(archive, args.date), validite(archive)
    if not any(g["passages"] for g in gares.values()):
        raise SystemExit(f"Aucun train le {args.date} ; le GTFS SNCF couvre {validite_sncf}.")

    validite_tcl, chemin = None, SOURCES / "GTFS_TCL.ZIP"
    if chemin.exists():
        with zipfile.ZipFile(chemin) as archive:
            horaires, validite_tcl = horaires_urbains(archive, args.date), validite(archive)
        if not horaires:
            print(f"ATTENTION : aucune course TCL le {args.date} ; le GTFS couvre {validite_tcl}.")
        for nom, donnees in horaires.items():
            if nom not in lignes:
                print(f"ATTENTION : ligne {nom} du GTFS absente des tracés, ignorée.")
                continue
            lignes[nom]["horaires"] = donnees["directions"]
            inconnus = {a for ms in donnees["directions"].values() for m in ms for a in m["arrets"]} - set(arrets)
            if inconnus:
                print(f"ATTENTION : ligne {nom}, arrêts du GTFS absents du WFS : {sorted(inconnus)}")
    else:
        print(f"Pas d'horaires TCL : déposer leur GTFS dans {chemin} (voir docs/TRANSPORTS.md).")

    reseau = {
        "projection": "EPSG:2154", "date_service": args.date,
        "validite": {"sncf": validite_sncf, "tcl": validite_tcl},
        "sources": {"reseau_tcl": "SYTRAL Mobilités, data.grandlyon.com, Licence Ouverte 2.0",
                    "trains": "SNCF, transport.data.gouv.fr, ODbL",
                    "horaires_tcl": "SYTRAL Mobilités, Licence Mobilités" if validite_tcl else None},
        "lignes": lignes, "arrets": arrets,
        "colonnes_passages": ["arrivee", "depart", "service", "numero", "ligne", "origine", "destination"],
        "gares": gares,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(reseau, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    controler(reseau)
    print(f"{OUTPUT} : {OUTPUT.stat().st_size / 1e6:.1f} Mo")


if __name__ == "__main__":
    main()
