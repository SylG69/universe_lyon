"""Zones du jeu. Les scripts de tools/ign et tools/blender en choisissent une avec « --zone nom » (Lyon par défaut)."""
import sys
from pathlib import Path

DATA = Path(__file__).resolve().parents[1] / "data"
DEFAULT = "lyon"

# extent : emprise en Lambert 93 (xmin, ymin, xmax, ymax), alignée sur la grille de 500 m
# z_offset : altitude soustraite à tous les Z, commune à toutes les tuiles de la zone
# maquettes : façades réelles de la Métropole disponibles ; sinon volumes simples de la BD TOPO
# plans_d_eau : un niveau mesuré par plan d'eau (étangs étagés) au lieu d'un seul pour la zone
ZONES = {
    # Vieux Lyon, Fourvière, Presqu'île nord, 1er, sud du 4e et du 9e (Vaise)
    "lyon": {"extent": (840000, 6519000, 843000, 6522000), "z_offset": 160.0, "data": DATA,
             "maquettes": True, "plans_d_eau": False},
    # Bourg et halte ferroviaire de Fleurieux-sur-l'Arbresle ; à l'ouest de GRID_ORIGIN : tuiles x-4 et x-3
    "fleurieux": {"extent": (828000, 6527000, 829000, 6529000), "z_offset": 240.0,
                  "data": DATA / "zones" / "fleurieux", "maquettes": False, "plans_d_eau": True},
}


def current(argv=None) -> dict:
    """Zone demandée sur la ligne de commande (avec Blender, après « -- »)."""
    argv = sys.argv if argv is None else argv
    name = DEFAULT
    if "--zone" in argv:
        name = (argv[argv.index("--zone") + 1:] or [""])[0]
    if name not in ZONES:
        raise SystemExit(f"Zone inconnue : « {name} ». Zones : {', '.join(ZONES)}.")
    return ZONES[name]
