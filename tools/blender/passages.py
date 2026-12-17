"""Ouvre les bâtiments de la BD TOPO au-dessus du tramway (trémie de la Part-Dieu).

Un bâtiment traversé est séparé en deux : ce qui est à côté de la voie garde ses murs jusqu'au sol,
ce qui est au-dessus est porté à CLEARANCE mètres du rail et reçoit un dessous (« altitude_dessous »).
"""
import json
import math

import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

CLEARANCE = 6.0  # m au-dessus du rail : fil de contact compris
MARGIN = 2.6  # m libres au-delà de l'axe de chaque voie
MIN_LENGTH = 5.0  # m de voie sous le bâtiment : en dessous, les deux sources se frôlent seulement


def load_track(path: str) -> np.ndarray:
    """Points [x, y, altitude du rail, demi-écart des voies] de tramway.json."""
    with open(path, encoding="utf-8") as f:
        lines = json.load(f)["lignes"]
    return np.array([p for line in lines.values() for p in line["points"]])


def inside(rings, point) -> bool:
    """Règle pair-impair : les cours sont dehors."""
    x, y = point
    found = False
    for ring in rings:
        for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
            if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
                found = not found
    return found


def corridor(track: np.ndarray) -> list:
    """Contour du passage autour d'un morceau de voie, prolongé de 5 m à chaque bout."""
    direction = np.gradient(track[:, :2], axis=0)
    direction /= np.linalg.norm(direction, axis=1)[:, None]
    points = track[:, :2].copy()
    points[0] -= 5 * direction[0]
    points[-1] += 5 * direction[-1]
    side = np.column_stack([direction[:, 1], -direction[:, 0]]) * (track[:, 3:4] + MARGIN)
    return [tuple(p) for p in np.concatenate([points + side, (points - side)[::-1]])]


def outlines(triangles: list, points: list) -> list:
    """Polygones [contour, cour, ...] délimitant des triangles anti-horaires."""
    edges = {(t[i], t[(i + 1) % 3]) for t in triangles for i in range(3)}
    following = {}
    for a, b in edges:
        if (b, a) not in edges:
            following.setdefault(a, []).append(b)
    rings = []
    while following:
        start = current = next(iter(following))
        ring = []
        while True:
            ring.append(current)
            after = following[current].pop()
            if not following[current]:
                del following[current]
            current = after
            if current == start or current not in following:
                break
        rings.append([points[i] for i in ring])
    area = lambda ring: sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, ring[1:] + ring[:1])) / 2
    outer = [[ring] for ring in rings if area(ring) > 0.5]
    for ring in rings:
        if area(ring) < -0.5:
            middle = ((ring[0][0] + ring[1][0]) / 2, (ring[0][1] + ring[1][1]) / 2)
            for polygon in outer:
                if inside(polygon[:1], middle):
                    polygon.append(ring)
                    break
    return outer


def split(rings: list, path: list) -> tuple:
    """(polygones hors du passage, polygones dans le passage) d'une emprise [contour, cour, ...]."""
    origin = rings[0][0]
    points, edges = [], []
    for ring in [*rings, path]:
        first = len(points)
        points += [Vector((p[0] - origin[0], p[1] - origin[1])) for p in ring]
        edges += [(first + i, first + (i + 1) % len(ring)) for i in range(len(ring))]
    verts, _, faces, *_ = delaunay_2d_cdt(points, edges, [], 0, 1e-4)
    verts = [(v.x + origin[0], v.y + origin[1]) for v in verts]
    parts = [], []
    for face in faces:
        a, b, c = (verts[i] for i in face)
        turn = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        center = (a[0] + b[0] + c[0]) / 3, (a[1] + b[1] + c[1]) / 3
        if inside(rings, center):
            parts[inside([path], center)].append(tuple(face) if turn > 0 else tuple(face)[::-1])
    return outlines(parts[0], verts), outlines(parts[1], verts)


def open_above(features: list, track: np.ndarray) -> list:
    """Remplace chaque bâtiment traversé par ses parties à côté et au-dessus de la voie."""
    step = float(np.median(np.hypot(*np.diff(track[:, :2], axis=0).T)))
    result = []
    for feature in features:
        geometry = feature["geometry"]
        polygons = geometry["coordinates"] if geometry["type"] == "MultiPolygon" else [geometry["coordinates"]]
        beside, above = [], []
        for polygon in polygons:
            rings = [[tuple(p[:2]) for p in ring[:-1]] for ring in polygon]
            outer = np.array(rings[0])
            near = ((track[:, :2] > outer.min(axis=0)) & (track[:, :2] < outer.max(axis=0))).all(axis=1)
            under = [i for i in np.flatnonzero(near) if inside(rings, track[i, :2])]
            if len(under) * step < MIN_LENGTH:
                beside.append(polygon)
                continue
            # Quelques points de plus : la voie peut longer le bord avant d'entrer
            extra = math.ceil(10 / step)
            piece = track[max(under[0] - extra, 0):under[-1] + extra + 1]
            left, over = split(rings, corridor(piece))
            beside += left
            above += [(p, float(piece[:, 2].max()) + CLEARANCE) for p in over]
        if not above:
            result.append(feature)
            continue
        name = feature["properties"]["cleabs"]
        print(f"Passage du tramway ouvert sous {name} : {len(beside)} parties à côté, {len(above)} au-dessus")
        if beside:
            result.append({**feature, "geometry": {"type": "MultiPolygon", "coordinates": beside}})
        for polygon, low in above:
            roof = feature["properties"].get("altitude_minimale_toit")
            if roof is None or roof < low + 1:
                continue  # plus bas que la rame : rien ne passe au-dessus
            result.append({**feature, "properties": {**feature["properties"], "altitude_dessous": low},
                           "geometry": {"type": "Polygon", "coordinates": polygon}})
    return result
