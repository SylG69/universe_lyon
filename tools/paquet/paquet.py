"""Fabrique le jeu à télécharger : un .zip à décompresser, avec l'exécutable et ses données.

  python tools/paquet/paquet.py donnees                     archive des données générées (dist/donnees-jeu.zip)
  python tools/paquet/paquet.py jeu --systeme windows       jeu complet (dist/universe-lyon-windows.zip)

Sans dépendance. « jeu » demande Godot et ses modèles d'export. Voir docs/PAQUET.md.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NAME = "Universe Lyon"
SYSTEMS = {"windows": ("Windows", "UniverseLyon.exe"), "linux": ("Linux", "UniverseLyon.x86_64")}
ZONES = ["", "zones/fleurieux", "zones/ligne", "zones/tramway"]
# Ce que lit le jeu ; tout le reste de data/ (sources, relief brut, cache) reste en dehors du paquet
ZONE_FILES = ["tiles_offsets.json", "rues.geojson", "eau.geojson"]
SHARED_FILES = ["horizon/*", "personnages/*.glb", "rail/voie.json", "transports/metro.json", "transports/tramway.json",
                "vehicules/*.glb"]
REQUIRED = ["tiles_offsets.json", "rues.geojson", "personnages/*.glb"]
READY = "tuiles_pretes"  # tuiles préparées par le jeu dans l'éditeur, le seul à savoir compresser les photos
LIMIT = 2 * 1024 ** 3  # taille maximale d'un fichier de release GitHub


def reject(constant: str):
    raise ValueError(f"valeur {constant}, refusée par Godot")


def ready_tile(data: Path, zone: str, name: str) -> Path | None:
    """Dossier de la tuile préparée : déjà rangé dans une archive de données, ou cache à jour de ce PC."""
    if (data / READY).is_dir():
        folder = data / READY / name
    else:
        glb = data / zone / "export_texture" / f"{name}.glb"
        if not glb.is_file():
            return None
        version = re.search(r"const VERSION := (\d+)", (ROOT / "jeu" / "tile_cache.gd").read_text(encoding="utf-8"))[1]
        folder = data / "cache_godot" / f"{name}_{int(glb.stat().st_mtime)}_v{version}"
    return folder if (folder / "pret.json").is_file() else None


def collect(data: Path) -> list:
    """Fichiers du paquet : (chemin, nom sous data/). S'arrête si les données sont incomplètes ou illisibles."""
    files, problems = [], []
    for pattern in [f"{zone}/{name}".lstrip("/") for zone in ZONES for name in ZONE_FILES] + SHARED_FILES:
        found = sorted(p.relative_to(data) for p in data.glob(pattern) if p.is_file())
        if not found:
            print(f"Absent : {pattern}")
            if pattern in REQUIRED:
                problems.append(f"manquant : {pattern}")
        files += [(data / file, file.as_posix()) for file in found]
    for zone in ZONES:
        manifest = data / zone / "tiles_offsets.json"
        if manifest.is_file():
            for name in json.loads(manifest.read_text(encoding="utf-8")):
                tile = Path(name).stem.upper().replace("TILE", "Tile")
                folder = ready_tile(data, zone, tile)
                if folder is None:
                    problems.append(f"{tile} : générer la tuile, puis lancer une fois le jeu dans Godot pour la préparer")
                else:
                    files += [(file, f"{READY}/{tile}/{file.name}") for file in sorted(folder.iterdir())]
    for file, name in files:
        if file.suffix == ".json":
            try:
                json.loads(file.read_text(encoding="utf-8"), parse_constant=reject)
            except ValueError as error:
                problems.append(f"{name} : {error}")
    if problems:
        raise SystemExit("Données à corriger avant de faire le paquet :\n  " + "\n  ".join(problems))
    return files


def pack(target: Path, entries: list) -> None:
    """entries : (fichier, nom dans l'archive, exécutable)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".part")
    with zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for source, name, executable in entries:
            info = zipfile.ZipInfo.from_file(source, name, strict_timestamps=False)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3  # droits Unix, pour que l'exécutable Linux le reste
            info.external_attr = (0o100755 if executable else 0o100644) << 16
            with open(source, "rb") as reading, archive.open(info, "w", force_zip64=True) as writing:
                shutil.copyfileobj(reading, writing, 1 << 20)
    partial.replace(target)
    size = target.stat().st_size
    print(f"{target} : {size / 1e6:.0f} Mo, {len(entries)} fichiers")
    if size >= LIMIT:
        raise SystemExit("Archive de plus de 2 Gio : GitHub la refusera.")


def find_godot(given: str | None) -> str:
    for candidate in (given, os.environ.get("GODOT"), "godot4", "godot"):
        if candidate and shutil.which(candidate):
            return shutil.which(candidate)
    raise SystemExit("Godot introuvable : donner son chemin avec --godot ou la variable GODOT.")


def export(godot: str, system: str, folder: Path) -> Path:
    """Exporte le projet. Godot peut échouer en retournant 0 : on lit aussi son journal."""
    preset, executable = SYSTEMS[system]
    project = ["--headless", "--path", str(ROOT / "jeu")]
    log = ""
    for arguments in (["--import"], ["--export-release", preset, str(folder / executable)]):
        result = subprocess.run([godot, *project, *arguments], capture_output=True, text=True, encoding="utf-8", errors="replace")
        log += result.stdout + result.stderr
        if result.returncode:
            break
    if result.returncode or "SCRIPT ERROR" in log or "SHADER ERROR" in log or not (folder / executable).is_file():
        raise SystemExit(f"Échec de l'export.\n{log[-4000:]}")
    return folder / executable


def build_data(arguments) -> None:
    pack(arguments.sortie / "donnees-jeu.zip", [(file, name, False) for file, name in collect(arguments.data)])


def build_game(arguments) -> None:
    files = collect(arguments.data)
    with tempfile.TemporaryDirectory() as folder:
        executable = export(find_godot(arguments.godot), arguments.systeme, Path(folder))
        entries = [(executable, f"{NAME}/{executable.name}", True)]
        for text in sorted((ROOT / "tools" / "paquet").glob("*.txt")):
            entries.append((text, f"{NAME}/{text.name}", False))
        entries += [(file, f"{NAME}/data/{name}", False) for file, name in files]
        pack(arguments.sortie / f"universe-lyon-{arguments.systeme}.zip", entries)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=["donnees", "jeu"])
    parser.add_argument("--systeme", choices=list(SYSTEMS), default="windows" if sys.platform == "win32" else "linux")
    parser.add_argument("--godot", help="chemin de Godot")
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--sortie", type=Path, default=ROOT / "dist")
    arguments = parser.parse_args()
    (build_data if arguments.action == "donnees" else build_game)(arguments)


if __name__ == "__main__":
    main()
