"""Génère les bâtiments d'une tuile (murs + toits plats) depuis un GeoJSON, puis exporte un .glb.

Le GeoJSON doit être en Lambert 93 (EPSG:2154), en mètres. Voir docs/PIPELINE.md.
"""
import json
import math
import os
import re
import sys

import bpy
import bmesh
import numpy as np
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import facades  # noqa: E402

# ==============================================================================
# CONFIGURATION DE LA TUILE / DU QUARTIER
# ==============================================================================
GEOJSON_PATH = "/chemin/vers/batiments_tuile.geojson"
EXPORT_GLB_PATH = "/chemin/vers/export/Tile_Buildings.glb"  # ou None pour désactiver
COLLECTION_NAME = "Lyon_Buildings_Tile"
OBJECT_NAME = "Buildings_Generated"  # remplacé à chaque relance du script

# Code EPSG attendu si le GeoJSON en déclare un
EXPECTED_EPSG = "2154"
# Distance maximale à l'origine après décalage (m) : au-delà, l'offset est sûrement oublié
MAX_LOCAL_COORD = 50_000.0

# Nom de l'attribut contenant la hauteur en mètres dans les propriétés GeoJSON
HEIGHT_PROP = "hauteur"
DEFAULT_HEIGHT = 10.0
# Altitude réelle du toit (BD TOPO) : prioritaire sur la hauteur quand le sol est en altitude réelle
ROOF_ALTITUDE_PROP = "altitude_minimale_toit"
UNDERSIDE_PROP = "altitude_dessous"  # partie de bâtiment au-dessus d'un passage (passages.py)

# Décalage (offset) soustrait aux coordonnées X et Y du GeoJSON (en mètres)
# Exemple : si votre GeoJSON est déjà recentré sur la tuile, laissez (0.0, 0.0)
OFFSET_X = 0.0
OFFSET_Y = 0.0

# Optionnel : hauteur de base commune (ex. 0.0 si déjà calé sur le terrain, ou altitude Z)
BASE_Z = 0.0

# Optionnel : projeter la base de chaque bâtiment sur un maillage terrain nommé "Terrain"
SNAP_TO_TERRAIN_OBJECT = None  # Ex. "Terrain" ou None

# Utilisés seulement avec un terrain :
FOUNDATION_DEPTH = 0.5  # enfoncement des murs sous le sol, pour masquer les jours entre deux points
MIN_WALL_HEIGHT = 2.0  # hauteur minimale du toit au-dessus du point de sol le plus haut

BLIND_USES = {"Agricole", "Industriel"}  # usages BD TOPO sans fenêtres d'habitation
TILED_HEIGHT = 16.0  # m : ces toits sont plats faute de données ; en tuiles jusqu'à cette hauteur, terrasse au-delà


def get_or_create_collection(name: str):
    if name in bpy.data.collections:
        return bpy.data.collections[name]
    col = bpy.data.collections.new(name)
    bpy.context.scene.collection.children.link(col)
    return col


def remove_previous_object(name: str):
    """Supprime le résultat d'une exécution précédente, pour ne pas superposer les bâtiments."""
    obj = bpy.data.objects.get(name)
    if obj is None:
        return
    mesh = obj.data
    bpy.data.objects.remove(obj, do_unlink=True)
    if mesh and mesh.users == 0:
        bpy.data.meshes.remove(mesh)


def get_terrain_object():
    if not SNAP_TO_TERRAIN_OBJECT:
        return None
    obj = bpy.data.objects.get(SNAP_TO_TERRAIN_OBJECT)
    if obj is None or obj.type != "MESH":
        raise ValueError(f"Maillage terrain introuvable : '{SNAP_TO_TERRAIN_OBJECT}'.")
    return obj


def make_ground_sampler(terrain_obj):
    """Retourne une fonction (x, y) -> altitude du sol en coordonnées monde, ou None hors terrain."""
    if terrain_obj is None:
        return None
    bpy.context.view_layer.update()
    to_world = terrain_obj.matrix_world.copy()
    to_local = to_world.inverted()
    # ray_cast travaille dans le repère local de l'objet
    direction = (to_local.to_3x3() @ Vector((0.0, 0.0, -1.0))).normalized()

    def sample(x: float, y: float):
        hit, loc, _, _ = terrain_obj.ray_cast(to_local @ Vector((x, y, 5000.0)), direction)
        return (to_world @ loc).z if hit else None

    return sample


def iter_polygons(geometry: dict):
    """Retourne chaque polygone sous la forme [contour extérieur, trou, trou, ...]."""
    geom_type = geometry.get("type")
    coords = geometry.get("coordinates") or []
    if geom_type == "Polygon":
        coords = [coords]
    elif geom_type != "MultiPolygon":
        return
    for poly in coords:
        if poly:
            yield poly


def check_coordinates(data: dict, offset_x: float, offset_y: float):
    """Refuse un GeoJSON en degrés, dans un autre système, ou dont l'offset est oublié."""
    crs_name = str((((data.get("crs") or {}).get("properties")) or {}).get("name", ""))
    epsg = re.search(r"EPSG:.*?(\d+)$", crs_name)
    if "CRS84" in crs_name or (epsg and epsg.group(1) != EXPECTED_EPSG):
        raise ValueError(f"GeoJSON en {crs_name} : le réexporter en EPSG:{EXPECTED_EPSG}.")

    points = [
        pt
        for feat in data.get("features", [])
        for poly in iter_polygons(feat.get("geometry") or {})
        for pt in poly[0]
    ]
    if not points:
        raise ValueError("Aucun polygone dans le GeoJSON.")
    # Sans système déclaré : des coordonnées toutes autour de (4.8, 45.7) sont des degrés
    if all(4.0 < p[0] < 6.0 and 45.0 < p[1] < 47.0 for p in points):
        raise ValueError(f"Coordonnées en degrés : réexporter le GeoJSON en EPSG:{EXPECTED_EPSG}.")
    far = max(max(abs(p[0] - offset_x), abs(p[1] - offset_y)) for p in points)
    if far > MAX_LOCAL_COORD:
        raise ValueError(f"Point à {far:.0f} m de l'origine : vérifier l'offset.")


def read_altitude(props: dict, name: str):
    try:
        z = float(props.get(name))
    except (TypeError, ValueError):
        return None
    return z if math.isfinite(z) else None


def read_height(props: dict):
    """Retourne (hauteur, True si la valeur vient des données)."""
    try:
        height = float(props.get(HEIGHT_PROP))
    except (TypeError, ValueError):
        return DEFAULT_HEIGHT, False
    if not math.isfinite(height) or height <= 0.0:
        return DEFAULT_HEIGHT, False
    return height, True


def clean_ring_2d(ring, offset_x: float, offset_y: float):
    """Convertit en coordonnées locales et supprime le point final doublonné si présent."""
    pts = [(pt[0] - offset_x, pt[1] - offset_y) for pt in ring if len(pt) >= 2]
    if len(pts) >= 2 and pts[0] == pts[-1]:
        pts.pop()
    # Supprime les points consécutifs identiques
    cleaned = []
    for p in pts:
        if not cleaned or (abs(p[0] - cleaned[-1][0]) > 1e-5 or abs(p[1] - cleaned[-1][1]) > 1e-5):
            cleaned.append(p)
    return cleaned if len(cleaned) >= 3 else []


def signed_area_2d(pts):
    area = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area += (x1 * y2 - x2 * y1)
    return 0.5 * area


def add_building(bm, layers, rings, height: float, sample_ground, roof_z=None, style=None,
                 blind=False, underside=None) -> tuple[int, bool]:
    """
    Ajoute un bâtiment ; rings[0] est anti-horaire, les trous sont horaires.
    Ainsi les normales des murs sortent toujours du volume, cours comprises.
    layers : couches « UVMap », « Grille » et « Color » décrites dans facades.py.
    roof_z, s'il est connu, fixe le toit ; sinon il est à height au-dessus du sol le plus bas.
    underside : altitude du dessous d'une partie suspendue, qui ne touche pas le sol.
    Retourne (nombre de points hors terrain, True si le toit est complet).
    """
    misses = 0
    style = style or facades.style_of("")

    def dress(face, uv, grid, color):
        for loop, point in zip(face.loops, uv):
            loop[layers[0]].uv, loop[layers[1]].uv, loop[layers[2]] = point, grid, (*color, 1.0)

    if sample_ground is None:
        base_z = [[BASE_Z] * len(ring) for ring in rings]
        z_top = BASE_Z + height
    else:
        ground = [[sample_ground(x, y) for x, y in ring] for ring in rings]
        hits = [z for ring in ground for z in ring if z is not None]
        misses = sum(len(ring) for ring in ground) - len(hits)
        mean_z = sum(hits) / len(hits) if hits else BASE_Z
        base_z = [
            [(mean_z if z is None else z) - FOUNDATION_DEPTH for z in ring] for ring in ground
        ]
        z_top = max(min(hits, default=mean_z) + height if roof_z is None else roof_z, max(hits, default=mean_z) + MIN_WALL_HEIGHT)

    if underside is not None:
        base_z = [[underside] * len(ring) for ring in rings]

    top_verts, bottom_verts = [], []
    for ring, ring_z in zip(rings, base_z):
        bottom = [bm.verts.new((x, y, z)) for (x, y), z in zip(ring, ring_z)]
        top = [bm.verts.new((x, y, z_top)) for x, y in ring]
        top_verts.extend(top)
        bottom_verts.extend(bottom)

        for i in range(len(ring)):
            j = (i + 1) % len(ring)
            face = bm.faces.new((bottom[i], bottom[j], top[j], top[i]))
            face.material_index = 0
            corners = np.array([v.co[:] for v in face.verts])
            foot = min(ring_z[i], ring_z[j]) + (FOUNDATION_DEPTH if sample_ground and underside is None else 0.0)
            dress(face, *facades.wall_layout(corners, corners, foot, blind), style.wall)

    # Toit : triangulation qui laisse les cours ouvertes
    points = [p for ring in rings for p in ring]
    roof_area = 0.0
    flat = np.array([(x, y, z_top) for x, y in points])
    roof_uv = facades.roof_layout(flat, flat[:len(rings[0])])
    wall_height = z_top - min(z for ring_z in base_z for z in ring_z)
    covering = style.tile_kind if wall_height < TILED_HEIGHT else facades.TERRACE
    for tri in tessellate_polygon([[Vector((x, y, 0.0)) for x, y in ring] for ring in rings]):
        area = signed_area_2d([points[i] for i in tri])
        if abs(area) < 1e-9:
            continue
        if area < 0.0:
            tri = tuple(reversed(tri))
        try:
            face = bm.faces.new([top_verts[i] for i in tri])
        except ValueError:
            continue
        roof_area += abs(area)
        face.material_index = 1
        dress(face, roof_uv[list(tri)], (covering, 0.0), facades.roof_color(style, covering))
        if underside is not None:
            face = bm.faces.new([bottom_verts[i] for i in reversed(tri)])
            face.material_index = 1
            dress(face, roof_uv[list(reversed(tri))], (facades.TERRACE, 0.0), facades.roof_color(style, facades.TERRACE))

    expected_area = sum(signed_area_2d(ring) for ring in rings)
    return misses, abs(roof_area - expected_area) <= 0.01 * abs(expected_area) + 0.01


def export_objects_glb(objs: list[bpy.types.Object], glb_path: str):
    out_dir = os.path.dirname(glb_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    # Sauvegarde la sélection actuelle et isole les objets à exporter
    prev_selected = list(bpy.context.selected_objects)
    prev_active = bpy.context.view_layer.objects.active

    bpy.ops.object.select_all(action='DESELECT')
    for obj in objs:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]

    bpy.ops.export_scene.gltf(
        filepath=glb_path,
        export_format='GLB',
        use_selection=True,
        export_apply=True,
        export_texcoords=True,
        export_normals=True,
        export_materials='EXPORT',
    )

    # Restaure la sélection précédente
    bpy.ops.object.select_all(action='DESELECT')
    for o in prev_selected:
        if o.name in bpy.data.objects:
            o.select_set(True)
    if prev_active and prev_active.name in bpy.data.objects:
        bpy.context.view_layer.objects.active = prev_active

    print(f"Export GLB terminé : {glb_path}")


def create_buildings_object(data: dict, name: str, collection, offset_x, offset_y, sample_ground,
                            z_offset=None, zone=""):
    """
    Crée l'objet bâtiments ; sample_ground(x, y) donne le sol en repère local, ou vaut None.
    z_offset : altitude soustraite au terrain, à fournir pour utiliser les altitudes réelles de toit.
    zone : choisit les teintes (facades.PALETTES).
    """
    check_coordinates(data, offset_x, offset_y)

    bm = bmesh.new()
    layers = bm.loops.layers.uv.new("UVMap"), bm.loops.layers.uv.new("Grille"), bm.loops.layers.float_color.new("Color")
    created = default_heights = ground_misses = bad_roofs = 0

    for feat in data.get("features", []):
        props = feat.get("properties") or {}
        height, from_data = read_height(props)
        roof_z = read_altitude(props, ROOF_ALTITUDE_PROP) if z_offset is not None else None
        if roof_z is not None:
            roof_z -= z_offset
            from_data = True
        underside = read_altitude(props, UNDERSIDE_PROP) if z_offset is not None else None
        if underside is not None:
            underside -= z_offset

        blind = bool(props.get("construction_legere")) or props.get("usage_1") in BLIND_USES
        for poly in iter_polygons(feat.get("geometry") or {}):
            rings = [clean_ring_2d(ring, offset_x, offset_y) for ring in poly]
            if not rings[0]:
                continue
            rings = [ring for ring in rings if ring]
            for k, ring in enumerate(rings):
                # Contour extérieur anti-horaire, cours horaires
                if (signed_area_2d(ring) > 0.0) != (k == 0):
                    ring.reverse()

            identifier = props.get("cleabs") or f"{poly[0][0][0]:.0f}_{poly[0][0][1]:.0f}"
            misses, roof_ok = add_building(
                bm, layers, rings, height, sample_ground, roof_z, facades.style_of(identifier, zone), blind, underside)
            created += 1
            default_heights += not from_data
            ground_misses += misses
            bad_roofs += not roof_ok

    mesh = bpy.data.meshes.new(name=name)
    bm.to_mesh(mesh)
    bm.free()

    for material in facades.get_materials():  # 0 : murs, 1 : toits
        mesh.materials.append(material)

    remove_previous_object(name)
    obj = bpy.data.objects.new(name=name, object_data=mesh)
    collection.objects.link(obj)
    bpy.context.view_layer.update()

    print(f"Import terminé : {created} volumes générés dans '{name}'.")
    if default_heights:
        print(f"ATTENTION : {default_heights} volumes sans hauteur valide ({DEFAULT_HEIGHT} m utilisés).")
    if ground_misses:
        print(f"ATTENTION : {ground_misses} points hors du terrain, altitude estimée.")
    if bad_roofs:
        print(f"ATTENTION : {bad_roofs} toits incomplets (géométrie source probablement invalide).")

    return obj


def build_and_export_buildings(geojson_path: str, collection_name: str, glb_path: str | None):
    with open(geojson_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    sample_ground = make_ground_sampler(get_terrain_object())
    collection = get_or_create_collection(collection_name)
    obj = create_buildings_object(data, OBJECT_NAME, collection, OFFSET_X, OFFSET_Y, sample_ground)
    if glb_path:
        export_objects_glb([obj], glb_path)
    return obj


if __name__ == "__main__":
    build_and_export_buildings(GEOJSON_PATH, COLLECTION_NAME, EXPORT_GLB_PATH)
