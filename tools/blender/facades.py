"""Façades et toitures calculées : un matériau pour les murs, un pour les toits, dessinés par le jeu.

Le maillage ne porte que des mesures ; jeu/facade.gdshader et jeu/toiture.gdshader dessinent fenêtres, enduits
et tuiles à partir d'elles. Aucune image, et jamais de tuiles sur un mur.

  donnée        mur (Mat_Facade)                              toit (Mat_Toiture)
  UVMap         mètres : le long du mur, hauteur sur le sol   mètres : le long du toit, vers le faîte
  Grille        largeur d'une travée (0 : aveugle), égout     type de couverture (CANAL, PLATE...), 0
  Color         teinte de l'enduit, propre à l'immeuble       teinte des tuiles

Égout : hauteur du bas du toit sur le sol, d'où le jeu déduit le nombre d'étages comme wall_grid.

Utilisé par batch_textured_to_glb.py (maquettes : FacadeMesh) et import_buildings_geojson.py (BD TOPO).
"""
import math
import zlib
from typing import NamedTuple

import bpy
import numpy as np
from mathutils import Vector
from mathutils.geometry import tessellate_polygon

WALL_MATERIAL, ROOF_MATERIAL = "Mat_Facade", "Mat_Toiture"  # noms reconnus par jeu/city_tile.gd
CANAL, PLATE, SLATE, ZINC, TERRACE = range(5)  # mêmes numéros dans jeu/toiture.gdshader

STOREY = 3.1  # m : hauteur d'étage visée ; même valeur dans jeu/facade.gdshader
GROUND_STOREY = 1.2  # rez-de-chaussée, en hauteurs d'étage ; même valeur aussi
BAY = 2.9  # m : largeur de travée visée
MIN_WALL = 1.6, 2.3  # m : plus étroit ou plus bas, le mur est aveugle
FLAT_SLOPE, STEEP_SLOPE = 6.0, 42.0  # degrés : toit-terrasse en dessous, ardoise ou zinc au-dessus

# Teintes sRGB et leur fréquence
PLASTERS = [((0.80, 0.71, 0.56), 5), ((0.83, 0.76, 0.64), 6), ((0.81, 0.77, 0.69), 7), ((0.75, 0.68, 0.57), 4),
            ((0.79, 0.67, 0.58), 4), ((0.82, 0.73, 0.66), 5), ((0.74, 0.58, 0.48), 2), ((0.72, 0.70, 0.66), 4),
            ((0.78, 0.76, 0.72), 4), ((0.64, 0.46, 0.38), 1)]
TILES = [((0.61, 0.44, 0.36), 5), ((0.56, 0.41, 0.34), 4), ((0.64, 0.50, 0.42), 4), ((0.50, 0.39, 0.34), 3),
         ((0.57, 0.49, 0.43), 2)]
# Zones aux teintes propres : (enduits, tuiles). Fleurieux : relevé de docs/FLEURIEUX.md, adouci car lu sur photos saturées
PALETTES = {
    "fleurieux": ([((0.80, 0.72, 0.57), 4), ((0.81, 0.69, 0.61), 4), ((0.83, 0.75, 0.69), 3), ((0.85, 0.82, 0.76), 5),
                   ((0.80, 0.74, 0.64), 3)],
                  [((0.57, 0.39, 0.32), 5), ((0.60, 0.44, 0.36), 4), ((0.49, 0.41, 0.34), 3)]),
}
COVERINGS = {SLATE: (0.36, 0.38, 0.42), ZINC: (0.56, 0.59, 0.62), TERRACE: (0.60, 0.58, 0.55)}


class Style(NamedTuple):
    wall: tuple
    tile: tuple
    tile_kind: int  # CANAL ou PLATE
    steep_kind: int  # SLATE ou ZINC


def _pick(palette, value: float):
    total = sum(weight for _, weight in palette)
    for color, weight in palette:
        value -= weight / total
        if value < 0:
            return color
    return palette[-1][0]


def style_of(identifier: str, zone="") -> Style:
    """Apparence d'un immeuble : toujours la même pour un même identifiant dans une zone."""
    plasters, tiles = PALETTES.get(zone, (PLASTERS, TILES))
    draw = np.random.default_rng(zlib.crc32(identifier.encode())).random(8)
    wall = tuple(np.clip(np.array(_pick(plasters, draw[0])) * (0.94 + 0.12 * draw[1]) + (draw[2] - 0.5) * 0.03, 0, 1))
    tile = tuple(np.clip(np.array(_pick(tiles, draw[3])) * (0.92 + 0.16 * draw[4]), 0, 1))
    return Style(wall, tile, CANAL if draw[5] < 0.65 else PLATE, SLATE if draw[6] < 0.55 else ZINC)


def wall_grid(length: float, height: float) -> tuple:
    """Retourne (niveaux, largeur de travée, hauteur d'étage) tombant juste sur le mur ; travée 0 : mur aveugle."""
    floors = max(1, round(height / STOREY - (GROUND_STOREY - 1)))
    storey = max(height, 0.1) / (floors + GROUND_STOREY - 1)
    if length < MIN_WALL[0] or height < MIN_WALL[1]:
        return 0, 0.0, storey
    return floors, length / max(1, round(length / BAY)), storey


def area_vector(ring):
    """Normale dont la longueur est l'aire de la surface."""
    centered = ring - ring[0]
    return np.cross(centered, np.roll(centered, -1, axis=0)).sum(axis=0) / 2


def slope_of(ring) -> float:
    """Pente en degrés : 0 à plat, 90 pour un mur."""
    normal = area_vector(ring)
    return math.degrees(math.atan2(math.hypot(normal[0], normal[1]), abs(normal[2])))


def wall_layout(points, ring, ground: float, blind=False) -> tuple:
    """Retourne (UV des points, (travée, égout)). ground : altitude du sol au pied du mur."""
    normal = area_vector(ring)
    along = np.array([-normal[1], normal[0]]) / max(math.hypot(normal[0], normal[1]), 1e-9)
    u = ring[:, :2] @ along
    low, high = u.min(), u.max()
    # Hauteur de l'égout, pas du pignon : pas de fenêtre coupée par la pente du toit
    eave = min(ring[u < low + 0.3, 2].max(), ring[u > high - 0.3, 2].max())
    bay = 0.0 if blind else wall_grid(high - low, eave - ground)[1]
    return np.column_stack([points[:, :2] @ along - low, points[:, 2] - ground]), (bay, eave - ground)


def roof_layout(points, ring) -> np.ndarray:
    """UV en mètres dans le plan du toit, V montant vers le faîte."""
    normal = area_vector(ring)
    normal = normal / max(np.linalg.norm(normal), 1e-9) * (1 if normal[2] >= 0 else -1)
    along = np.array([-normal[1], normal[0], 0.0])
    if np.linalg.norm(along) < 0.05:  # à plat : rangées parallèles au plus long côté
        edges = np.roll(ring, -1, axis=0) - ring
        along = edges[np.argmax(np.linalg.norm(edges, axis=1))] * (1, 1, 0)
    along /= max(np.linalg.norm(along), 1e-9)
    uv = np.column_stack([points @ along, points @ np.cross(normal, along)])
    return uv - np.floor(uv.min(axis=0))


def roof_kind(style: Style, slope: float) -> int:
    if slope < FLAT_SLOPE:
        return TERRACE
    return style.tile_kind if slope < STEEP_SLOPE else style.steep_kind


def roof_color(style: Style, kind: int) -> tuple:
    return style.tile if kind in (CANAL, PLATE) else COVERINGS[kind]


def get_materials() -> list:
    """[mur, toit] ; la couleur par sommet est branchée pour être exportée, et visible dans Blender."""
    result = []
    for name in (WALL_MATERIAL, ROOF_MATERIAL):
        mat = bpy.data.materials.get(name)
        if mat is None:
            mat = bpy.data.materials.new(name)
            mat.use_nodes = True
            color = mat.node_tree.nodes.new("ShaderNodeVertexColor")
            color.layer_name = "Color"
            mat.node_tree.links.new(color.outputs["Color"], mat.node_tree.nodes["Principled BSDF"].inputs["Base Color"])
        result.append(mat)
    return result


def triangulate(rings):
    """Triangles orientés comme le contour extérieur."""
    outer = rings[0]
    normal = np.cross(outer, np.roll(outer, -1, axis=0)).sum(axis=0)
    if np.linalg.norm(normal) < 1e-6:
        return []
    points = np.concatenate(rings)
    triangles = []
    for tri in tessellate_polygon([[Vector(p) for p in ring] for ring in rings]):
        a, b, c = points[list(tri)]
        direction = np.dot(np.cross(b - a, c - a), normal)
        if abs(direction) > 1e-9:
            triangles.append(tri if direction > 0 else tri[::-1])
    return triangles


class FacadeMesh:
    """Accumule murs et toits ; rings : contour extérieur puis trous, altitudes dans le repère de la tuile."""

    def __init__(self):
        self.verts, self.faces, self.uvs, self.grids, self.colors, self.slots = [], [], [], [], [], []
        self.count = 0

    def _add(self, rings, uv, grid, color, slot):
        triangles = triangulate(rings)
        if not triangles:
            return
        corners = np.array(triangles)
        self.verts.append(np.concatenate(rings))
        self.faces.append(corners + self.count)
        self.uvs.append(uv[corners.ravel()])
        self.grids.append(np.tile(grid, (corners.size, 1)))
        self.colors.append(np.tile(color, (corners.size, 1)))
        self.slots.append(np.full(len(corners), slot))
        self.count += len(uv)

    def add_wall(self, rings, style: Style, ground: float, blind=False):
        uv, grid = wall_layout(np.concatenate(rings), rings[0], ground, blind)
        self._add(rings, uv, grid, (*style.wall, 1.0), 0)

    def add_roof(self, rings, style: Style, kind=None):
        kind = roof_kind(style, slope_of(rings[0])) if kind is None else kind
        self._add(rings, roof_layout(np.concatenate(rings), rings[0]), (kind, 0.0), (*roof_color(style, kind), 1.0), 1)

    def create(self, name: str, collection):
        """Retourne l'objet Blender, ou None s'il n'y a rien."""
        if not self.faces:
            return None
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(np.concatenate(self.verts).tolist(), [], np.concatenate(self.faces).tolist())
        for layer, values in (("UVMap", self.uvs), ("Grille", self.grids)):
            mesh.uv_layers.new(name=layer).data.foreach_set("uv", np.concatenate(values).astype(np.float32).ravel())
        color = mesh.color_attributes.new("Color", "FLOAT_COLOR", "CORNER")
        color.data.foreach_set("color", np.concatenate(self.colors).astype(np.float32).ravel())
        mesh.polygons.foreach_set("material_index", np.concatenate(self.slots))
        for material in get_materials():
            mesh.materials.append(material)
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        collection.objects.link(obj)
        return obj


def split_buildings(polygons, min_roof=25.0) -> list:
    """
    Une maquette réunit parfois tout un pâté de maisons : sépare ses polygones [(contour, est un toit)]
    en immeubles, un par groupe de toits reliés. Retourne le numéro d'immeuble de chacun.
    """
    parent = list(range(len(polygons)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    owner, size = {}, {}
    corners = [[tuple(p) for p in np.round(ring, 1)] for ring, _ in polygons]
    for i, (_, is_roof) in enumerate(polygons):
        for corner in corners[i] if is_roof else ():
            parent[root(i)] = root(owner.setdefault(corner, i))
    for i, (ring, is_roof) in enumerate(polygons):
        if is_roof:
            size[root(i)] = size.get(root(i), 0.0) + np.linalg.norm(area_vector(ring))
    if not size:
        return [0] * len(polygons)
    large = [g for g in size if size[g] >= min_roof] or [max(size, key=size.get)]
    centers = np.array([np.mean([polygons[i][0].mean(axis=0)[:2] for i in range(len(polygons))
                                 if polygons[i][1] and root(i) == g], axis=0) for g in large])
    labels = []
    for i, (ring, is_roof) in enumerate(polygons):
        groups = [root(i)] if is_roof else [root(owner[c]) for c in corners[i] if c in owner]
        groups = [g for g in groups if g in large]
        # Lucarnes, appentis et murs sans toit relié : l'immeuble le plus proche
        group = (max(set(groups), key=groups.count) if groups
                 else large[int(np.argmin(np.linalg.norm(centers - ring.mean(axis=0)[:2], axis=1)))])
        labels.append(large.index(group))
    return labels
