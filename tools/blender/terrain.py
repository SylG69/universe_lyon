"""Sol, lit des cours d'eau et plans d'eau. Coordonnées en Lambert 93, altitudes réelles."""
import os
from functools import lru_cache

import bpy
import numpy as np

# Maille du terrain en mètres ; doit diviser la taille des tuiles (2 m => 125 000 triangles / 500 m)
TERRAIN_STEP = 2.0
UV_SCALE = 10.0

RIVER_DEPTH = 3.0  # profondeur du lit sous l'eau : le LiDAR ne voit que la surface
WATER_TOLERANCE = 0.3  # le sol à moins de 30 cm au-dessus du niveau est considéré comme de l'eau
BANK_CELLS = 3  # tolérance autour du contour BD TOPO, en mailles


class Elevation:
    """Altitudes d'une tuile, interpolées entre les centres de pixels du MNT."""

    def __init__(self, npz_path: str):
        with np.load(npz_path) as data:
            self.z = data["z"].astype(np.float64)
            self.x0, self.y0 = float(data["x0"]), float(data["y0"])
            self.dx, self.dy = float(data["dx"]), float(data["dy"])

    def sample(self, x, y):
        """Altitude aux points donnés (tableaux) ; NaN hors du MNT."""
        col = (np.asarray(x, dtype=np.float64) - self.x0) / self.dx
        row = (np.asarray(y, dtype=np.float64) - self.y0) / self.dy
        rows, cols = self.z.shape
        outside = (col < 0) | (row < 0) | (col > cols - 1) | (row > rows - 1)
        c = np.clip(np.floor(col).astype(int), 0, cols - 2)
        r = np.clip(np.floor(row).astype(int), 0, rows - 2)
        fc, fr = col - c, row - r
        north = self.z[r, c] * (1 - fc) + self.z[r, c + 1] * fc
        south = self.z[r + 1, c] * (1 - fc) + self.z[r + 1, c + 1] * fc
        return np.where(outside, np.nan, north * (1 - fr) + south * fr)

    def sample_mesh(self, x, y):
        """Altitude de la surface réellement maillée : triangles de maille TERRAIN_STEP."""
        gx = np.asarray(x, dtype=np.float64) / TERRAIN_STEP
        gy = np.asarray(y, dtype=np.float64) / TERRAIN_STEP
        ix, iy = np.floor(gx), np.floor(gy)
        fx, fy = gx - ix, gy - iy

        def corner(i, j):
            return self.sample((ix + i) * TERRAIN_STEP, (iy + j) * TERRAIN_STEP)

        z00, z11 = corner(0, 0), corner(1, 1)
        lower = z00 + fx * (corner(1, 0) - z00) + fy * (z11 - corner(1, 0))
        upper = z00 + fy * (corner(0, 1) - z00) + fx * (z11 - corner(0, 1))
        return np.where(fx >= fy, lower, upper)


@lru_cache(maxsize=12)
def load_elevation(npz_path: str):
    return Elevation(npz_path) if os.path.isfile(npz_path) else None


def get_material(name: str, color, roughness=0.9):
    mat = bpy.data.materials.get(name)
    if mat is None:
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
    return mat


def create_mesh_object(name: str, verts, faces, materials, collection, face_materials=None, smooth=False):
    """Crée un objet depuis des tableaux ; UV métriques projetées du dessus."""
    verts = np.asarray(verts, dtype=np.float64)
    faces = np.asarray(faces)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts.tolist(), [], faces.tolist())
    mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", (verts[faces.ravel(), :2] / UV_SCALE).ravel())
    if face_materials is not None:
        mesh.polygons.foreach_set("material_index", face_materials)
    mesh.polygons.foreach_set("use_smooth", [smooth] * len(mesh.polygons))
    for material in materials:
        mesh.materials.append(material)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


def polygons_of(feature: dict):
    geom = feature["geometry"]
    return [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]


def inside_polygons(features, gx, gy):
    """Masque des points situés dans les polygones (règle pair-impair, îles exclues)."""
    inside = np.zeros(gx.shape, dtype=bool)
    ymin, ymax = gy.min(), gy.max()
    for feature in features:
        crossings = np.zeros(gx.shape, dtype=bool)
        for polygon in polygons_of(feature):
            for ring in polygon:
                for (x1, y1, *_), (x2, y2, *_) in zip(ring, ring[1:]):
                    if y1 == y2 or max(y1, y2) < ymin or min(y1, y2) > ymax:
                        continue
                    crossings ^= ((y1 > gy) != (y2 > gy)) & (gx < (x2 - x1) * (gy - y1) / (y2 - y1) + x1)
        inside |= crossings
    return inside


def dilate(mask, cells: int):
    for _ in range(cells):
        grown = mask.copy()
        grown[1:] |= mask[:-1]
        grown[:-1] |= mask[1:]
        grown[:, 1:] |= mask[:, :-1]
        grown[:, :-1] |= mask[:, 1:]
        mask = grown
    return mask


def axis_points(start: float, end: float, pad: int = 0):
    count = round((end - start) / TERRAIN_STEP)
    on_grid = abs(start / TERRAIN_STEP - round(start / TERRAIN_STEP)) < 1e-6
    if count < 1 or not on_grid or abs(start + count * TERRAIN_STEP - end) > 1e-6:
        raise ValueError("TERRAIN_STEP doit diviser exactement la taille des tuiles.")
    return start + np.arange(-pad, count + pad + 1) * TERRAIN_STEP


def water_level(water, manifest: dict, elevation_of):
    """Niveau médian mesuré par le LiDAR sur l'eau, commun à toute la zone ; None sans eau."""
    samples = []
    for filename, info in manifest.items():
        elevation = elevation_of(filename)
        if elevation is None:
            continue
        b = info["tile_bounds"]
        gx, gy = np.meshgrid(np.arange(b["xmin"], b["xmax"], 10.0), np.arange(b["ymin"], b["ymax"], 10.0))
        z = elevation.sample(gx, gy)[inside_polygons(water, gx, gy)]
        samples.append(z[np.isfinite(z)])
    samples = np.concatenate(samples) if samples else np.array([])
    return float(np.median(samples)) if samples.size else None


def create_terrain_and_water(tile_name, elevation, bounds, offset_x, offset_y, z_offset, water, level, collection):
    """
    Grille allant d'un bord exact à l'autre : deux tuiles voisines partagent leurs points de bord.
    Le lit est creusé sous le plan d'eau, dont les bords passent sous les berges.
    """
    pad = BANK_CELLS + 2  # débord pour que les tuiles voisines calculent la même rive
    gx, gy = np.meshgrid(
        axis_points(bounds["xmin"], bounds["xmax"], pad), axis_points(bounds["ymin"], bounds["ymax"], pad)
    )
    gz = elevation.sample(gx, gy)
    wet = np.zeros(gz.shape, dtype=bool)
    if level is not None:
        near_water = dilate(inside_polygons(water, gx, gy), BANK_CELLS)
        wet = near_water & (gz < level + WATER_TOLERANCE)
        gz = np.where(wet, level - RIVER_DEPTH, gz)
    water_cells = dilate(wet, 1)

    core = (slice(pad, -pad), slice(pad, -pad))
    gx, gy, gz, water_cells = gx[core], gy[core], gz[core], water_cells[core]
    valid = np.isfinite(gz).ravel()
    if not valid.any():
        raise ValueError("aucune altitude valide dans le MNT.")

    index = np.arange(gx.size).reshape(gx.shape)
    a, b, c, d = index[:-1, :-1].ravel(), index[:-1, 1:].ravel(), index[1:, 1:].ravel(), index[1:, :-1].ravel()
    xy = np.stack([gx.ravel() - offset_x, gy.ravel() - offset_y], -1)

    def add(name, z, triangles, used, material, smooth):
        remap = np.cumsum(used) - 1
        verts = np.column_stack([xy, z])[used]
        return create_mesh_object(name, verts, remap[triangles], [material], collection, smooth=smooth)

    # Même diagonale que Elevation.sample_mesh
    triangles = np.concatenate([np.stack([a, b, c], -1), np.stack([a, c, d], -1)])
    kept = triangles[valid[triangles].all(axis=1)]
    if len(kept) < len(triangles):
        print(f"ATTENTION : [{tile_name}] {len(triangles) - len(kept)} triangles de terrain sans donnée.")
    objects = [add(f"{tile_name}_Terrain", gz.ravel() - z_offset, kept, valid,
                   get_material("Mat_Terrain", (0.32, 0.42, 0.25)), True)]

    flooded = triangles[water_cells.ravel()[triangles].all(axis=1)]
    if len(flooded):
        used = np.zeros(gx.size, dtype=bool)
        used[flooded] = True
        objects.append(add(f"{tile_name}_Water", np.full(gx.size, level - z_offset), flooded, used,
                           get_material("Mat_Water", (0.05, 0.14, 0.17), 0.08), False))
    return objects
