"""Génère un .glb par tuile avec les volumes, ponts et monuments réels (maquettes 3D 2018).

Immeubles : façades et toitures calculées (facades.py). Monuments et ponts : leurs photos.

Nécessite data/ rempli par tools/ign/ et les archives LYON_*_2018.zip dans data/sources/.
Zone sans maquettes (tools/zones.py) : volumes simples et ponts de la BD TOPO, sous la même photo aérienne.
Lancement : blender --background --python tools/blender/batch_textured_to_glb.py [-- --zone fleurieux] [--manquantes]
--photos : photos d'avion aussi sur les immeubles, retouchées là où un voisin les cachait (masking.py).
--manquantes : ne génère que les tuiles absentes, pour reprendre un lot interrompu.
Voir docs/PIPELINE.md.
"""
import gc
import glob
import json
import os
import sys
import tempfile
import zipfile
from collections import Counter

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import batch_terrain_and_buildings_to_glb as base  # noqa: E402
import citygml  # noqa: E402
import facades  # noqa: E402
import glb  # noqa: E402
import import_buildings_geojson as buildings  # noqa: E402
import masking  # noqa: E402
import passages  # noqa: E402
import reperes  # noqa: E402
import roads  # noqa: E402
import terrain  # noqa: E402

SOURCES = os.path.join(base.DATA_DIR, "sources", "LYON_*_2018.zip")
ORTHO_DIR = os.path.join(base.DATA_DIR, "tuiles_ortho")
OUTPUT_GLB_DIR = os.path.join(base.DATA_DIR, "export_texture")
MAX_TEXTURE = 2048  # côté maximal des photos de façade, en pixels
SHEET = 4096  # côté des planches regroupant les photos
PADDING = 8
PHOTOS = {}  # {nom de l'image provisoire: fichier}, voir photo_material
MIN_PHOTO_DENSITY = 1.0  # pixels par mètre : en dessous, la photo ne donne que des traînées
MIN_PHOTO_AREA = 4.0  # m² : les petits détails gardent toujours leur photo
ROOF_LIMIT = 75.0  # degrés : une surface de toit plus raide est traitée en mur
MAX_BUILDING_HEIGHT = 80.0  # m : seule la tour métallique de Fourvière dépasse
REPLACED_OVERLAP = 0.5  # part d'emprise au-delà de laquelle un modèle détaillé remplace le simple


def overlap(obj, other) -> float:
    """Part de l'emprise rectangulaire de obj couverte par other."""
    size = np.minimum(obj.max, other.max)[:2] - np.maximum(obj.min, other.min)[:2]
    area = np.prod((obj.max - obj.min)[:2])
    return float(size.prod() / area) if (size > 0).all() and area > 0 else 0.0


def unique(objects):
    """Les ouvrages entre deux arrondissements figurent dans les deux archives."""
    seen, kept = set(), []
    for obj in objects:
        key = (*np.round(obj.center).astype(int), len(obj.polygons))
        if key not in seen:
            seen.add(key)
            kept.append(obj)
    return kept


def is_ordinary(obj) -> bool:
    """Immeuble courant, aux façades calculées ; monuments, ponts et tour métallique gardent leurs photos."""
    special = obj.is_bridge or "REMARQUABLE" in obj.source.upper()
    return not special and obj.max[2] - obj.min[2] <= MAX_BUILDING_HEIGHT


def load_city():
    """Retourne [(archive, objet, est un pont)], les modèles détaillés remplaçant les simples."""
    plain, detailed = [], []
    for path in sorted(glob.glob(SOURCES)):
        houses, monuments, bridges = citygml.load_archive(path, base.ZONE["extent"])
        for obj in houses + monuments + bridges:
            obj.archive = path
            obj.is_bridge = "PONT" in obj.source.upper()
            obj.ordinary = is_ordinary(obj)
            (detailed if "REMARQUABLE" in obj.source.upper() else plain).append(obj)
        print(f"{os.path.basename(path)} : {len(houses)} bâtiments, "
              f"{len(monuments)} éléments de monuments, {len(bridges)} ponts")

    # Un monument peut être découpé en plusieurs objets : raisonner par fichier
    footprints = {}
    for obj in detailed:
        footprints.setdefault((obj.archive, obj.source), []).append(obj)
    boxes = []
    for parts in footprints.values():
        whole = citygml.CityObject.__new__(citygml.CityObject)
        whole.min = np.min([p.min for p in parts], axis=0)
        whole.max = np.max([p.max for p in parts], axis=0)
        whole.is_bridge = parts[0].is_bridge
        boxes.append(whole)
    kept = []
    for obj in plain:
        # L'emprise d'un monument est un rectangle : ne remplacer que ce qu'il couvre largement
        if any(b.is_bridge == obj.is_bridge and overlap(obj, b) > REPLACED_OVERLAP
               and (obj.is_bridge or overlap(b, obj) > 0.25) for b in boxes):
            continue
        kept.append(obj)
    print(f"{len(plain) - len(kept)} modèles simples remplacés par une version détaillée")
    return unique(detailed + kept)


def uncovered(features: list, city) -> list:
    """Bâtiments de la BD TOPO absents des maquettes : arrondissement non téléchargé, oubli ou construction récente."""
    if not city:
        return features
    low = np.array([o.min[:2] for o in city]) + 1.0  # 1 m de tolérance entre les deux sources
    high = np.array([o.max[:2] for o in city]) - 1.0
    kept = []
    for feature in features:
        geometry = feature["geometry"]
        polygon = geometry["coordinates"][0] if geometry["type"] == "MultiPolygon" else geometry["coordinates"]
        ring = np.array([p[:2] for p in polygon[0]])
        # Les maquettes regroupent parfois tout un pâté de maisons : tester l'emprise, pas le contour
        if not ((low < ring.max(axis=0)) & (high > ring.min(axis=0))).all(axis=1).any():
            kept.append(feature)
    return kept


def is_streaked(ring, uv, size) -> bool:
    """Vrai si la photo est presque sans pixels dans une direction de la surface (mur vu par la tranche)."""
    if np.linalg.norm(masking.area_vector(ring)) < MIN_PHOTO_AREA:
        return False
    _, gradient = masking.plane_gradient(ring, uv, size)
    return np.linalg.svd(gradient, compute_uv=False)[-1] < MIN_PHOTO_DENSITY


def is_roof(ring, kind: str) -> bool:
    """Type donné par la maquette ; à défaut (ponts, monuments), selon l'inclinaison."""
    if kind:
        return kind == "RoofSurface"
    normal = masking.area_vector(ring)
    return normal[2] > 0.7 * np.linalg.norm(normal)


def check_photos(objects, textures, surroundings) -> Counter:
    """Retire les photos inutilisables et note les parties à effacer sur les autres (voir masking.py)."""
    counts = Counter()
    for obj in objects:
        checked = []
        for image, rings, ring_uvs, kind in obj.polygons:
            if image:
                counts["photos"] += 1
                size = textures.size(obj.archive, image)
                if is_streaked(rings[0], ring_uvs[0], size):
                    counts["étirées"] += 1
                    image = None
                elif obj.ordinary and kind == "WallSurface":
                    visible, patch = surroundings.inspect(rings[0], ring_uvs[0], size)
                    if visible < masking.MIN_VISIBLE:
                        counts["masquées"] += 1
                        image = None
                    elif patch:
                        counts["retouchées"] += 1
                        textures.patches.setdefault((obj.archive, image), []).append(patch)
            checked.append((image, rings, ring_uvs if image else None, kind))
        obj.polygons = checked
    return counts


class Textures:
    """
    Extrait les photos des archives et les regroupe en planches : avec un matériau par immeuble,
    Godot dépasse sa limite de 256 surfaces par objet et s'effondre à quelques images par seconde.
    """

    def __init__(self, folder: str):
        self.folder = folder
        self.archives = {}
        self.sizes = {}  # {(archive, image): dimensions d'origine}
        self.patches = {}  # {(archive, image): [parties à effacer]}

    def load(self, archive: str, image_name: str):
        if archive not in self.archives:
            self.archives[archive] = zipfile.ZipFile(archive)
        path = os.path.join(self.folder, os.path.basename(image_name))
        with open(path, "wb") as f:
            f.write(self.archives[archive].read(image_name))
        return bpy.data.images.load(path)

    def size(self, archive: str, image_name: str) -> tuple:
        key = archive, image_name
        if key not in self.sizes:
            image = self.load(*key)
            self.sizes[key] = tuple(image.size)
            bpy.data.images.remove(image)
        return self.sizes[key]

    def place(self, name: str, objects):
        """Retourne {(archive, image): (matériau, échelle uv, décalage uv)} pour les objets donnés."""
        tiling = {}  # une photo répétée (uv hors de 0..1) ne peut pas aller dans une planche
        for obj in objects:
            for image, _, ring_uvs, _ in obj.polygons:
                if image:
                    uv = np.concatenate(ring_uvs)
                    key = (obj.archive, image)
                    tiling[key] = tiling.get(key, False) or uv.min() < -0.01 or uv.max() > 1.01

        placements, sizes = {}, {}
        for index, (key, repeated) in enumerate(tiling.items()):
            width, height = self.size(*key)
            factor = min(1.0, MAX_TEXTURE / max(width, height))
            sizes[key] = max(1, round(width * factor)), max(1, round(height * factor))
            if repeated:
                image = self.load(*key)
                # Deux archives peuvent contenir des photos différentes du même nom : fichier distinct
                path = os.path.join(self.folder, f"{name}_{index}_{os.path.basename(key[1])}")
                os.replace(image.filepath, path)
                placements[key] = photo_material(f"Photo_{name}_{index}", path), np.ones(2), np.zeros(2)
                bpy.data.images.remove(image)

        sheets = pack({key: size for key, size in sizes.items() if key not in placements})
        for number, sheet in enumerate(sheets):
            material = photo_material(f"Photo_{name}_planche{number}", self.draw_sheet(number, sheet, sizes, name))
            for key, (x, y) in sheet.items():
                placements[key] = material, np.array(sizes[key]) / SHEET, np.array([x, y]) / SHEET
        return placements

    def draw_sheet(self, number: int, sheet: dict, sizes: dict, name: str):
        canvas = np.full((SHEET, SHEET, 4), (0.6, 0.55, 0.48, 1.0), dtype=np.float32)
        for key, (x, y) in sheet.items():
            image = self.load(*key)
            width, height = sizes[key]
            if tuple(image.size) != (width, height):
                image.scale(width, height)
            pixels = np.empty(width * height * 4, dtype=np.float32)
            image.pixels.foreach_get(pixels)
            bpy.data.images.remove(image)
            pixels = pixels.reshape(height, width, 4)
            for patch in self.patches.get(key, []):
                patch.erase(pixels)
            # Bords prolongés dans la marge, pour que la photo voisine ne déborde pas de loin
            canvas[y - PADDING:y + height + PADDING, x - PADDING:x + width + PADDING] = np.pad(
                pixels, ((PADDING, PADDING), (PADDING, PADDING), (0, 0)), "edge")
        result = bpy.data.images.new(f"{name}_planche{number}", SHEET, SHEET, alpha=False)
        result.pixels.foreach_set(canvas.ravel())
        path = os.path.join(self.folder, f"{name}_planche{number}.jpg")
        result.filepath_raw, result.file_format = path, "JPEG"
        result.save()
        bpy.data.images.remove(result)
        return path


def pack(sizes: dict):
    """Range les photos par étagères dans des planches carrées. Retourne [{clé: (x, y)}]."""
    sheets, shelves = [], []  # étagère : [planche, y, hauteur, x libre]
    tops = []
    for key, (width, height) in sorted(sizes.items(), key=lambda item: -item[1][1]):
        w, h = width + 2 * PADDING, height + 2 * PADDING
        shelf = next((s for s in shelves if s[2] >= h and s[3] + w <= SHEET), None)
        if shelf is None:
            number = next((n for n, top in enumerate(tops) if top + h <= SHEET), None)
            if number is None:
                number = len(sheets)
                sheets.append({})
                tops.append(0)
            shelf = [number, tops[number], h, 0]
            shelves.append(shelf)
            tops[number] += h
        sheets[shelf[0]][key] = shelf[3] + PADDING, shelf[1] + PADDING
        shelf[3] += w
    return sheets


def photo_material(name: str, path: str):
    """L'image est provisoire : glb.replace_images met la vraie photo dans le fichier exporté."""
    image = bpy.data.images.new(f"Image_{name}", 4, 4)
    PHOTOS[image.name] = path
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    bsdf = nodes.get("Principled BSDF")
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = image
    links.new(texture.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.9
    return mat


def create_city_object(name, objects, textures, offset, collection):
    verts, faces, uvs, slots, materials = [], [], [], [], {}
    count = 0
    placements = textures.place(name, objects)
    for obj in objects:
        for image, rings, ring_uvs, kind in obj.polygons:
            triangles = facades.triangulate([ring - offset for ring in rings])
            if not triangles:
                continue
            if image:
                mat, uv_scale, uv_shift = placements[obj.archive, image]
            elif is_roof(rings[0], kind):
                mat = terrain.get_material("Mat_Building_Roof", (0.35, 0.22, 0.18))
            elif np.linalg.norm(masking.area_vector(rings[0])) < MIN_PHOTO_AREA:
                mat = terrain.get_material("Mat_Detail", (0.72, 0.64, 0.50))  # lampadaire, rambarde : pas de pierres
            else:
                mat = terrain.get_material("Mat_Building_Wall", (0.72, 0.64, 0.50))
            slot = materials.setdefault(mat.name, len(materials))
            points = np.concatenate(rings) - offset
            uv = np.concatenate(ring_uvs) * uv_scale + uv_shift if image else np.zeros((len(points), 2))
            for tri in triangles:
                faces.append([i + count for i in tri])
                uvs.extend(uv[list(tri)])
                slots.append(slot)
            verts.append(points)
            count += len(points)
    if not faces:
        return None
    result = terrain.create_mesh_object(
        name, np.concatenate(verts), faces, [bpy.data.materials[m] for m in materials], collection, slots
    )
    result.data.uv_layers[0].data.foreach_set("uv", np.array(uvs, dtype=np.float32).ravel())
    return result


def create_facades(name, objects, surroundings, elevation, offset, collection):
    """Immeubles aux façades et toitures calculées ; offset : origine de la tuile."""
    mesh = facades.FacadeMesh()
    for obj in objects:
        surfaces = [(rings, is_roof(rings[0], kind) and facades.slope_of(rings[0]) < ROOF_LIMIT)
                    for _, rings, _, kind in obj.polygons]
        labels = facades.split_buildings([(rings[0], roof) for rings, roof in surfaces])
        for (rings, roof), label in zip(surfaces, labels):
            style = facades.style_of(f"{obj.center[0]:.0f}_{obj.center[1]:.0f}_{label}")
            local = [ring - offset for ring in rings]
            if roof:
                mesh.add_roof(local, style)
                continue
            foot = elevation.sample(rings[0][:, 0], rings[0][:, 1])
            ground = np.nanmin(foot) if np.isfinite(foot).any() else obj.min[2]
            mesh.add_wall(local, style, ground - offset[2], surroundings.touches(rings[0]))
    return mesh.create(name, collection)


def drape_photo(terrain_object, path: str, tile_size: float):
    """Plaque la photo aérienne, qui couvre exactement la tuile centrée sur l'origine."""
    mat = photo_material(f"Ortho_{terrain_object.name}", path)
    mesh = terrain_object.data
    mesh.materials.clear()
    mesh.materials.append(mat)
    coords = np.empty(len(mesh.vertices) * 3)
    mesh.vertices.foreach_get("co", coords)
    loops = np.empty(len(mesh.loops), dtype=int)
    mesh.loops.foreach_get("vertex_index", loops)
    mesh.uv_layers[0].data.foreach_set("uv", (coords.reshape(-1, 3)[loops, :2] / tile_size + 0.5).ravel())


def run_batch():
    with open(base.TILES_OFFSETS_JSON, encoding="utf-8") as f:
        manifest = json.load(f)
    bodies, _, bridges, elevation_of = base.load_ground(manifest)
    detailed = base.ZONE["maquettes"]
    track = None
    if base.ZONE is base.zones.ZONES["tramway"]:
        track = passages.load_track(os.path.join(base.zones.DATA, "transports", "tramway.json"))

    def select(features: list) -> list:
        features = reperes.without_replaced(features)
        return features if track is None else passages.open_above(features, track)

    city = []
    if detailed:
        city = load_city()
        if not city:
            raise FileNotFoundError(f"Aucune maquette trouvée : {SOURCES}")
        surroundings = masking.Surroundings(city)
    total = Counter()

    with tempfile.TemporaryDirectory() as folder:
        textures = Textures(folder)
        for filename, info in manifest.items():
            stem = os.path.splitext(filename)[0]
            tile_name = "_".join(part.capitalize() for part in stem.split("_"))
            if "--manquantes" in sys.argv and os.path.exists(os.path.join(OUTPUT_GLB_DIR, f"{tile_name}.glb")):
                continue
            b = info["tile_bounds"]
            offset = np.array([info["offset_x"], info["offset_y"], base.Z_OFFSET])
            collection = buildings.get_or_create_collection(tile_name)
            result = terrain.create_terrain_and_water(
                tile_name, elevation_of(filename), b, offset[0], offset[1], base.Z_OFFSET, bodies, collection)
            drape_photo(result[0], os.path.join(ORTHO_DIR, f"{stem}.jpg"), b["xmax"] - b["xmin"])

            inside = [o for o in city if b["xmin"] <= o.center[0] < b["xmax"] and b["ymin"] <= o.center[1] < b["ymax"]]
            computed = [] if "--photos" in sys.argv else [o for o in inside if o.ordinary]
            pictured = [o for o in inside if o not in computed]
            if computed:
                result.append(create_facades(
                    f"{tile_name}_Facades", computed, surroundings, elevation_of(filename), offset, collection))
            if pictured:
                total += check_photos(pictured, textures, surroundings)
            for suffix, is_bridge in (("Buildings", False), ("Bridges", True)):
                result.append(create_city_object(
                    f"{tile_name}_{suffix}", [o for o in pictured if o.is_bridge == is_bridge],
                    textures, offset, collection))
            if not detailed:  # les rues se voient sur la photo : seuls les ponts sont à construire
                result += roads.create_road_objects(
                    tile_name, [], bridges, elevation_of(filename).sample_mesh, b,
                    offset[0], offset[1], base.Z_OFFSET, collection)
                if info["building_count"]:
                    result.append(base.create_buildings(
                        filename, info, tile_name, elevation_of(filename), collection, select))
                result.append(reperes.create(tile_name, b, offset, elevation_of(filename).sample, collection))
            elif info["building_count"]:
                result.append(base.create_buildings(
                    filename, info, f"{tile_name}_Complement", elevation_of(filename), collection,
                    lambda features: uncovered(features, [o for o in city if not o.is_bridge])))
            result = [o for o in result if o]
            bpy.context.view_layer.update()
            # Fichier définitif renommé en dernier : une interruption ne laisse pas de tuile à moitié écrite
            output = os.path.join(OUTPUT_GLB_DIR, f"{tile_name}.glb")
            buildings.export_objects_glb(result, output + ".tmp.glb")
            glb.replace_images(output + ".tmp.glb", PHOTOS)
            os.replace(output + ".tmp.glb", output)
            PHOTOS.clear()
            print(f"[{tile_name}] {len(inside) if detailed else info['building_count']} bâtiments et ponts")

            for obj in result:
                buildings.remove_previous_object(obj.name)
            bpy.data.collections.remove(collection)
            for mat in [m for m in bpy.data.materials if m.name.startswith(("Photo_", "Ortho_"))]:
                bpy.data.materials.remove(mat)
            for image in list(bpy.data.images):
                bpy.data.images.remove(image)
            for mesh in [m for m in bpy.data.meshes if not m.users]:
                bpy.data.meshes.remove(mesh)
            for name in os.listdir(folder):  # sur certaines machines ce dossier est en mémoire
                os.remove(os.path.join(folder, name))
            for obj in inside:
                obj.polygons = None  # seule l'emprise sert encore aux tuiles voisines
            gc.collect()
    if total:
        print(f"{total['photos']} surfaces photographiées : {total['étirées']} photos trop étirées et "
              f"{total['masquées']} cachées par un voisin remplacées par un matériau uni, "
              f"{total['retouchées']} cachées en partie et repeintes")


if __name__ == "__main__":
    run_batch()
