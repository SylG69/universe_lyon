"""Repère et efface, sur les photos obliques des maquettes, les bâtiments voisins qui cachent la surface.

Ces photos d'avion ne sont pas redressées : la déformation d'une photo sur sa surface donne la direction de
l'appareil. Un rayon lancé vers lui dit si la photo montre bien la surface, ou le toit d'un voisin.
"""
import math

import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

from facades import area_vector

CELL = 0.5  # m : finesse du contrôle sur chaque surface
MAX_CELLS = 40  # par côté, pour les très grandes surfaces
START = 0.2  # m : départ des rayons devant la surface
RANGE = 200.0  # m
PARTY_WALL = 1.2  # m : un volume plus proche rend le mur mitoyen, donc sans fenêtre
MIN_ELEVATION = 0.3  # sinus : plus bas, la photo n'a pas été prise d'avion
MIN_VISIBLE = 0.15  # part visible en dessous de laquelle la photo est abandonnée


def plane_gradient(ring, uv, size):
    """Retourne (axes du plan de la surface, pixels par mètre le long de ces axes)."""
    centered = ring - ring.mean(axis=0)
    _, _, axes = np.linalg.svd(centered, full_matrices=False)
    gradient = np.linalg.lstsq(centered @ axes[:2].T, (uv - uv.mean(axis=0)) * size, rcond=None)[0]
    return axes[:2], gradient


def camera_direction(ring, uv, size):
    """
    Direction de l'appareil vu de la surface ; None si elle n'est pas mesurable.
    Une surface inclinée par rapport à l'axe de prise de vue est raccourcie du cosinus de cet angle.
    """
    normal = area_vector(ring)
    area = np.linalg.norm(normal)
    if area < 1e-3:
        return None
    axes, gradient = plane_gradient(ring, uv, size)
    directions, scale, _ = np.linalg.svd(gradient)
    if scale[0] < 1e-9:
        return None
    cosine = min(1.0, scale[1] / scale[0])
    shift = math.sqrt(1.0 - cosine ** 2) * (directions[:, 1] @ axes)
    direction = normal / area * cosine + shift * (1.0 if shift[2] > 0 else -1.0)  # l'avion est au-dessus
    return direction if direction[2] > MIN_ELEVATION else None


def grow(mask):
    """Étend un masque d'une case dans les huit directions."""
    padded = np.pad(mask, 1)
    return np.any([np.roll(padded, (i, j), (0, 1)) for i in (-1, 0, 1) for j in (-1, 0, 1)], axis=0)[1:-1, 1:-1]


def inside_ring(points, ring):
    """Masque des points 2D situés dans le contour."""
    inside = np.zeros(len(points), dtype=bool)
    x, y = points.T
    for (x1, y1), (x2, y2) in zip(ring, np.roll(ring, -1, axis=0)):
        if y1 != y2:
            inside ^= ((y1 > y) != (y2 > y)) & (x < (x2 - x1) * (y - y1) / (y2 - y1) + x1)
    return inside


class Patch:
    """Partie d'une photo plaquée sur une surface, découpée en cases ; hidden : cases à effacer."""

    def __init__(self, low, high, hidden, visible):
        self.low, self.high, self.hidden, self.visible = low, high, hidden, visible

    def erase(self, pixels):
        """Remplace les cases cachées par la couleur médiane de ce qui est visible. Lignes de bas en haut."""
        size = np.array(pixels.shape[1::-1])
        first = np.clip(np.floor(self.low * size).astype(int), 0, size - 1)
        last = np.clip(np.ceil(self.high * size).astype(int), first + 1, size)
        cells = np.array(self.hidden.shape[::-1])
        col, row = (np.clip(((np.arange(first[k], last[k]) + 0.5) / size[k] - self.low[k])
                            / (self.high[k] - self.low[k]) * cells[k], 0, cells[k] - 1).astype(int) for k in (0, 1))
        area = pixels[first[1]:last[1], first[0]:last[0]]
        area[self.hidden[np.ix_(row, col)]] = np.median(area[self.visible[np.ix_(row, col)]], axis=0)


class Surroundings:
    """Tous les volumes de la ville, pour savoir ce que l'appareil photo pouvait voir."""

    def __init__(self, objects):
        self.origin = np.floor(objects[0].center)  # Blender calcule en simple précision
        points, faces = [], []
        for obj in objects:
            for _, rings, _, _ in obj.polygons:
                faces.append(range(len(points), len(points) + len(rings[0])))
                points.extend((rings[0] - self.origin).tolist())
        self.tree = BVHTree.FromPolygons(points, faces)

    def touches(self, ring) -> bool:
        """Vrai pour un mur mitoyen : un autre volume juste devant la plus grande partie de la surface."""
        normal = area_vector(ring)
        area = np.linalg.norm(normal)
        if area < 1e-3:
            return False
        center = ring.mean(axis=0)
        points = np.vstack([center, (ring + center) / 2]) - self.origin + normal / area * START
        hits = [self.tree.ray_cast(Vector(p), Vector(normal), PARTY_WALL)[0] is not None for p in points]
        return np.mean(hits) > 0.5

    def inspect(self, ring, uv, size):
        """Retourne (part visible, Patch ou None s'il n'y a rien à effacer)."""
        direction = camera_direction(ring, uv, size)
        low, high = uv.min(axis=0), uv.max(axis=0)
        if direction is None or (high - low).min() < 1e-6:
            return 1.0, None
        _, gradient = plane_gradient(ring, uv, size)
        step = CELL * np.linalg.svd(gradient, compute_uv=False)[0]  # en pixels
        cols, rows = np.clip(np.ceil((high - low) * size / step), 2, MAX_CELLS).astype(int)
        u, v = np.meshgrid((np.arange(cols) + 0.5) / cols, (np.arange(rows) + 0.5) / rows)
        centers = low + np.column_stack([u.ravel(), v.ravel()]) * (high - low)
        inside = inside_ring(centers, uv)
        if not inside.any():
            return 1.0, None

        to_space = np.linalg.lstsq(np.column_stack([uv - low, np.ones(len(uv))]), ring - self.origin, rcond=None)[0]
        normal = area_vector(ring)
        starts = np.column_stack([centers - low, np.ones(len(centers))]) @ to_space + normal / np.linalg.norm(normal) * START
        hidden = np.zeros(len(centers), dtype=bool)
        target = Vector(direction)
        for i in np.flatnonzero(inside):
            hidden[i] = self.tree.ray_cast(Vector(starts[i]), target, RANGE)[0] is not None
        visible_share = 1.0 - hidden[inside].mean()
        if not hidden.any():
            return 1.0, None
        inside, hidden = inside.reshape(rows, cols), hidden.reshape(rows, cols)
        # Une case de plus autour : gouttières et cheminées ne sont pas dans les maquettes
        erased = grow(hidden)
        visible = inside & ~erased
        return visible_share if visible.any() else 0.0, Patch(low, high, erased & grow(inside), visible)
