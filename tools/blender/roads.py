"""Rues, chemins et ponts à partir des tronçons de route de la BD TOPO."""
import math
from collections import defaultdict

import numpy as np

import terrain

# Largeurs (m) quand la BD TOPO n'en donne pas
DEFAULT_WIDTHS = {"Sentier": 1.8, "Escalier": 2.5, "Chemin": 2.5, "Route empierrée": 3.0}
DEFAULT_ROAD_WIDTH = 3.5
PATH_NATURES = {"Sentier", "Escalier", "Chemin", "Route empierrée"}
IGNORED_NATURES = {"Bac ou liaison maritime"}

STEP = 1.0  # finesse du plaquage sur le terrain (m)
ROAD_LIFT = 0.14  # surélévation des chaussées ; les chemins sont dessous pour éviter le scintillement
PATH_LIFT = 0.09

SIDEWALK = 2.0  # ajouté de chaque côté d'une route sur un pont
DECK_THICKNESS = 1.0
FOOTBRIDGE_RISE = 4.0, 15.0  # m au-dessus du sol : une passerelle peut finir en l'air, contre un bâtiment
PARAPET_HEIGHT = 1.0
PARAPET_WIDTH = 0.25

MAT_ROAD, MAT_PATH, MAT_BRIDGE = range(3)


class Section:
    def __init__(self, feature: dict):
        props = feature["properties"]
        coords = feature["geometry"]["coordinates"]
        self.points = [tuple(coords[0][:2])]
        for p in coords[1:]:
            if math.dist(p[:2], self.points[-1]) > 0.05:
                self.points.append(tuple(p[:2]))
        self.end_z = [coords[0][2], coords[-1][2]]
        self.is_path = props["nature"] in PATH_NATURES
        width = float(props["largeur_de_chaussee"] or 0.0)
        self.width = width or DEFAULT_WIDTHS.get(props["nature"], DEFAULT_ROAD_WIDTH)
        level = props["position_par_rapport_au_sol"] or "0"
        self.level = int(level) if level.lstrip("-").isdigit() else 0  # « Gué ou radier » : au niveau du sol
        self.material = MAT_PATH if self.is_path else MAT_ROAD
        self.lift = PATH_LIFT if self.is_path else ROAD_LIFT
        self.nodes = [node_key(self.points[0]), node_key(self.points[-1])]
        self.node_heights = None  # altitudes des extrémités, pour un pont

        self.deck_half = self.width / 2 + (0.5 if self.is_path else SIDEWALK)
        self.lengths = [math.dist(p, q) for p, q in zip(self.points, self.points[1:])]
        reach = self.deck_half + 2.0
        xs, ys = [p[0] for p in self.points], [p[1] for p in self.points]
        self.bbox = (min(xs) - reach, min(ys) - reach, max(xs) + reach, max(ys) + reach)


def node_key(point):
    return round(point[0], 1), round(point[1], 1)


def distance_to_line(point, line) -> float:
    best = math.inf
    for (x1, y1), (x2, y2) in zip(line, line[1:]):
        length2 = (x2 - x1) ** 2 + (y2 - y1) ** 2
        t = max(0.0, min(1.0, ((point[0] - x1) * (x2 - x1) + (point[1] - y1) * (y2 - y1)) / length2))
        best = min(best, math.dist(point, (x1 + t * (x2 - x1), y1 + t * (y2 - y1))))
    return best


def load_sections(features):
    """
    Retourne (rues au sol, ponts). Tunnels, projets et liaisons fictives sont écartés.
    Les ponts attendent encore leurs altitudes : voir set_bridge_heights.
    """
    sections = []
    for feature in features:
        props = feature["properties"]
        if props["fictif"] or props["etat_de_l_objet"] != "En service" or props["nature"] in IGNORED_NATURES:
            continue
        section = Section(feature)
        if section.level >= 0 and len(section.points) >= 2:
            sections.append(section)

    streets = [s for s in sections if s.level == 0]
    for i, s in enumerate(streets):  # quelques mm d'écart : deux rues qui se croisent ne scintillent pas
        s.lift += (i % 10) * 0.004
    bridges = [s for s in sections if s.level > 0]
    # Deux voies parallèles sur le même ouvrage : ne garder que le tablier le plus large
    bridges = [
        s for s in bridges
        if not all(
            any(o.width > s.width and distance_to_line(p, o.points) < o.deck_half + 2.0 for o in bridges)
            for p in middle_points(s)
        )
    ]
    return streets, bridges


def middle_points(section):
    (x1, y1), (x2, y2) = section.points[0], section.points[-1]
    return [(x1 + t * (x2 - x1), y1 + t * (y2 - y1)) for t in (0.3, 0.5, 0.7)]


def set_bridge_heights(bridges, ground):
    """
    Les extrémités d'un pont reposent sur le terrain ; entre elles, la pente est régulière.
    Les altitudes BD TOPO ne servent que de repli : certaines décrivent le quai sous le pont.
    Exception : le bout d'une passerelle piétonne donné bien au-dessus du sol y reste.
    """
    links = defaultdict(list)
    fallback = {}
    paths = {node for s in bridges if s.is_path for node in s.nodes}
    for s in bridges:
        a, b = s.nodes
        links[a].append((b, sum(s.lengths)))
        links[b].append((a, sum(s.lengths)))
        fallback[a], fallback[b] = s.end_z

    heights, fixed = {}, set()
    for node, neighbours in links.items():
        if len(neighbours) == 1:
            z = float(ground(*node))
            raised = node in paths and FOOTBRIDGE_RISE[0] < fallback[node] - z < FOOTBRIDGE_RISE[1]
            heights[node] = fallback[node] if math.isnan(z) or raised else z + ROAD_LIFT
            fixed.add(node)
        else:
            heights[node] = 0.0
    start = sum(heights[n] for n in fixed) / max(len(fixed), 1)
    for node in heights.keys() - fixed:
        heights[node] = start
    for _ in range(500):  # moyenne pondérée : donne une pente constante le long de chaque ouvrage
        for node in heights.keys() - fixed:
            weights = [(1 / length, heights[other]) for other, length in links[node]]
            heights[node] = sum(w * z for w, z in weights) / sum(w for w, _ in weights)

    for s in bridges:
        s.node_heights = [heights[n] for n in s.nodes]
        s.is_end = [n in fixed for n in s.nodes]


def side_vectors(points):
    """Vecteur vers la gauche à chaque sommet, allongé dans les virages pour garder la largeur."""
    dirs = [((x2 - x1) / math.dist((x1, y1), (x2, y2)), (y2 - y1) / math.dist((x1, y1), (x2, y2)))
            for (x1, y1), (x2, y2) in zip(points, points[1:])]
    sides = []
    for i in range(len(points)):
        before, after = dirs[max(i - 1, 0)], dirs[min(i, len(dirs) - 1)]
        tx, ty = before[0] + after[0], before[1] + after[1]
        norm = math.hypot(tx, ty)
        if norm < 1e-6:
            tx, ty, norm = *before, 1.0
        tx, ty = tx / norm, ty / norm
        stretch = 1.0 / max(0.5, tx * before[0] + ty * before[1])
        sides.append((-ty * stretch, tx * stretch))
    return np.array(sides)


def cross_sections(section):
    """Découpe l'axe tous les STEP mètres. Retourne (centres, vecteurs latéraux, distance 0..1)."""
    points, sides = np.array(section.points), side_vectors(section.points)
    total = sum(section.lengths)
    centers, laterals, along = [points[:1]], [sides[:1]], [np.zeros(1)]
    done = 0.0
    for i, length in enumerate(section.lengths):
        t = np.linspace(0.0, 1.0, max(1, math.ceil(length / STEP)) + 1)[1:, None]
        centers.append(points[i] * (1 - t) + points[i + 1] * t)
        laterals.append(sides[i] * (1 - t) + sides[i + 1] * t)
        along.append((done + t[:, 0] * length) / total)
        done += length
    return np.concatenate(centers), np.concatenate(laterals), np.concatenate(along)


class MeshBuilder:
    """Accumule des faces et ne garde que celles dont le centre est dans la tuile."""

    def __init__(self, bounds):
        self.bounds = bounds
        self.verts, self.faces, self.materials = [], [], []
        self.count = 0

    def add(self, verts, faces, material):
        center = verts[faces].mean(axis=1)
        b = self.bounds
        keep = ((center[:, 0] >= b["xmin"]) & (center[:, 0] < b["xmax"])
                & (center[:, 1] >= b["ymin"]) & (center[:, 1] < b["ymax"])
                & np.isfinite(center[:, 2]))
        faces = faces[keep]
        if not len(faces):
            return
        used, compact = np.unique(faces, return_inverse=True)
        self.verts.append(verts[used])
        self.faces.append(compact.reshape(faces.shape) + self.count)
        self.materials.append(np.full(len(faces), material))
        self.count += len(used)


def face_up(verts, triangles):
    """Oriente les triangles vers le haut (un virage serré peut en retourner)."""
    a, b, c = (verts[triangles[:, k], :2] for k in range(3))
    area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
    flipped = triangles.copy()
    flipped[area < 0] = flipped[area < 0][:, ::-1]
    return flipped[np.abs(area) > 1e-6]


def add_street(builder, section, ground):
    centers, laterals, _ = cross_sections(section)
    across = max(2, math.ceil(section.width / STEP))
    offsets = np.linspace(section.width / 2, -section.width / 2, across + 1)
    xy = (centers[:, None, :] + laterals[:, None, :] * offsets[None, :, None]).reshape(-1, 2)

    index = np.arange(len(xy)).reshape(len(centers), across + 1)
    a, b, c, d = index[:-1, :-1].ravel(), index[:-1, 1:].ravel(), index[1:, 1:].ravel(), index[1:, :-1].ravel()
    triangles = [np.stack([a, b, c], -1), np.stack([a, c, d], -1)]

    # Disques aux extrémités, pour combler les carrefours
    angles = np.linspace(0, 2 * math.pi, 16, endpoint=False)
    for point in (section.points[0], section.points[-1]):
        rings = [np.array([point])]
        radii = np.linspace(0, section.width / 2, max(1, math.ceil(section.width / 2 / STEP)) + 1)[1:]
        rings += [np.array(point) + r * np.stack([np.cos(angles), np.sin(angles)], -1) for r in radii]
        base = len(xy)
        xy = np.concatenate([xy, *rings])
        i, j = np.arange(16), (np.arange(16) + 1) % 16
        triangles.append(np.stack([np.full(16, base), base + 1 + i, base + 1 + j], -1))
        for k in range(len(radii) - 1):
            inner, outer = base + 1 + 16 * k, base + 17 + 16 * k
            triangles.append(np.stack([inner + i, outer + i, outer + j], -1))
            triangles.append(np.stack([inner + i, outer + j, inner + j], -1))

    z = ground(xy[:, 0], xy[:, 1]) + section.lift
    z[len(centers) * (across + 1):] -= 0.002  # disques juste sous la chaussée
    verts = np.column_stack([xy, z])
    builder.add(verts, face_up(verts, np.concatenate(triangles)), section.material)


def add_bridge(builder, section):
    """Tablier plein avec garde-corps. Piles et arches ne sont pas décrites par les données."""
    centers, laterals, along = cross_sections(section)
    z = section.node_heights[0] * (1 - along) + section.node_heights[1] * along
    w, p = section.deck_half, section.deck_half - PARAPET_WIDTH
    t, h = -DECK_THICKNESS, PARAPET_HEIGHT
    # Profil parcouru de sorte que les faces [a, c, b] regardent vers l'extérieur
    profile = np.array([(w, t), (-w, t), (-w, h), (-p, h), (-p, 0), (p, 0), (p, h), (w, h)])
    n = len(profile)
    xy = centers[:, None, :] + laterals[:, None, :] * profile[None, :, 0, None]
    verts = np.concatenate([xy, (z[:, None] + profile[None, :, 1])[..., None]], -1).reshape(-1, 3)

    base = np.arange(len(centers) - 1) * n
    for k in range(n):
        m = (k + 1) % n
        a, b, c, d = base + k, base + m, base + m + n, base + k + n
        triangles = np.concatenate([np.stack([a, c, b], -1), np.stack([a, d, c], -1)])
        builder.add(verts, triangles, section.material if k == 4 else MAT_BRIDGE)

    caps = np.array([(0, 5, 4), (0, 4, 1), (1, 4, 3), (1, 3, 2), (0, 7, 6), (0, 6, 5)])
    if section.is_end[0]:
        builder.add(verts, caps[:, ::-1], MAT_BRIDGE)
    if section.is_end[1]:
        builder.add(verts, caps + (len(centers) - 1) * n, MAT_BRIDGE)


def touches(section, b) -> bool:
    x0, y0, x1, y1 = section.bbox
    return x1 >= b["xmin"] and x0 < b["xmax"] and y1 >= b["ymin"] and y0 < b["ymax"]


def create_road_objects(tile_name, streets, bridges, ground, bounds, offset_x, offset_y, z_offset, collection):
    """ground(x, y) donne l'altitude réelle du terrain maillé."""
    materials = [
        terrain.get_material("Mat_Road", (0.13, 0.13, 0.14)),
        terrain.get_material("Mat_Path", (0.45, 0.40, 0.32)),
        terrain.get_material("Mat_Bridge", (0.60, 0.56, 0.48)),
    ]
    objects = []
    for suffix, sections in (("Roads", streets), ("Bridges", bridges)):
        builder = MeshBuilder(bounds)
        for section in sections:
            if touches(section, bounds):
                add_street(builder, section, ground) if suffix == "Roads" else add_bridge(builder, section)
        if builder.faces:
            verts = np.concatenate(builder.verts) - (offset_x, offset_y, z_offset)
            objects.append(terrain.create_mesh_object(
                f"{tile_name}_{suffix}", verts, np.concatenate(builder.faces), materials, collection,
                np.concatenate(builder.materials)))
    return objects
