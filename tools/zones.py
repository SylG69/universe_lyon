"""Zones du jeu. Les scripts de tools/ign et tools/blender en choisissent une avec « --zone nom » (Lyon par défaut)."""
import json
import math
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
DEFAULT = "lyon"
GRID_ORIGIN = (830000, 6500000)  # ne change jamais : les numéros de tuiles en dépendent
TILE_SIZE = 500

# extent : emprise en Lambert 93 (xmin, ymin, xmax, ymax), alignée sur la grille de 500 m
# z_offset : altitude soustraite à tous les Z, commune à toutes les tuiles de la zone
# maquettes : façades réelles de la Métropole disponibles ; sinon volumes simples de la BD TOPO
# finesse : mètres par pixel du relief et pixels par côté de la photo, plus légers pour un décor vu du train
# plans_d_eau : un niveau mesuré par plan d'eau (étangs étagés) au lieu d'un seul pour la zone
ZONES = {
    # Vieux Lyon, Fourvière, Presqu'île nord, 1er, sud du 4e et du 9e (Vaise)
    "lyon": {"extent": (840000, 6519000, 843000, 6522000), "z_offset": 160.0, "data": DATA,
             "maquettes": True, "plans_d_eau": False},
    # Bourg et halte ferroviaire de Fleurieux-sur-l'Arbresle ; à l'ouest de GRID_ORIGIN : tuiles x-4 et x-3
    "fleurieux": {"extent": (828000, 6527000, 829000, 6529000), "z_offset": 240.0,
                  "data": DATA / "zones" / "fleurieux", "maquettes": False, "plans_d_eau": True},
    # Décor le long de la voie ferrée, entre les deux zones précédentes (voir rail_tiles)
    "ligne": {"extent": None, "z_offset": 160.0, "data": DATA / "zones" / "ligne",
              "maquettes": False, "plans_d_eau": True, "finesse": (1.0, 2048)},
}
RAIL_MARGIN = 150  # m de décor au moins de chaque côté de la voie
RAIL_END = 19100  # m depuis Saint-Paul : juste après la halte de Fleurieux


def extent_tiles(extent) -> list:
    """Numéros (x, y) des tuiles d'une emprise alignée sur la grille."""
    for low, origin in zip(extent, GRID_ORIGIN * 2):
        if (low - origin) % TILE_SIZE:
            raise ValueError("L'emprise doit être alignée sur la grille de tuiles.")
    x0, y0, x1, y1 = [(v - o) // TILE_SIZE for v, o in zip(extent, GRID_ORIGIN * 2)]
    return [(x, y) for x in range(x0, x1) for y in range(y0, y1)]


def rail_tiles(line: dict) -> list:
    """Tuiles bordant la voie à l'air libre et absentes des autres zones."""
    found = set()
    for s, x, y, _ in line["points"]:
        hidden = any(t["s_debut"] + RAIL_MARGIN < s < t["s_fin"] - RAIL_MARGIN for t in line["tunnels"])
        if s > RAIL_END or hidden:
            continue
        for dx in (-RAIL_MARGIN, 0, RAIL_MARGIN):
            for dy in (-RAIL_MARGIN, 0, RAIL_MARGIN):
                found.add((math.floor((x + dx - GRID_ORIGIN[0]) / TILE_SIZE),
                           math.floor((y + dy - GRID_ORIGIN[1]) / TILE_SIZE)))
    for zone in ZONES.values():
        if zone["extent"]:
            found -= set(extent_tiles(zone["extent"]))
    return sorted(found)


def tiles(zone: dict) -> list:
    if zone["extent"]:
        return extent_tiles(zone["extent"])
    with open(DATA / "rail" / "ligne.json", encoding="utf-8") as f:
        return rail_tiles(json.load(f))


def current(argv=None) -> dict:
    """Zone demandée sur la ligne de commande (avec Blender, après « -- »)."""
    argv = sys.argv if argv is None else argv
    name = DEFAULT
    if "--zone" in argv:
        name = (argv[argv.index("--zone") + 1:] or [""])[0]
    if name not in ZONES:
        raise SystemExit(f"Zone inconnue : « {name} ». Zones : {', '.join(ZONES)}.")
    return ZONES[name]
