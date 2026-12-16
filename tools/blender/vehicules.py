"""Génère les véhicules (.glb) par le code, sans modèle ni texture externe.

    python tools/blender/vehicules.py [nom ...]

Sortie : data/vehicules/<nom>.glb, une recette par véhicule dans VEHICULES.
Repère : avant vers +Y, droite vers +X, zéro sur le plan de roulement (dans Godot : avant vers -Z).

La carrosserie est une feuille (s, v) posée sur la caisse : s va du milieu de la caisse au milieu du nez,
v monte du bas de caisse au milieu du toit. Vitres, portes et livrée sont des formes dessinées sur cette feuille.
La caisse est symétrique dans les deux sens : on ne dessine que l'avant droit.
"""

import math
import os
import sys
from functools import lru_cache

import numpy as np

OUTPUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data", "vehicules")

# Longueurs en mètres. Sources et estimations : docs/VEHICULES.md.
VEHICULES = {
    "metro_d": dict(
        lettre="D",
        # debout : extrémité sans banc, réservée aux fauteuils roulants et aux voyageurs debout
        voitures=[dict(numero="321", debout="arriere"), dict(numero="322", debout=None)],
        longueur=17.934, ecart=0.302,  # ecart : entre deux voitures, nez à nez
        plancher=1.10, plafond=3.175, paroi=0.10,
        profil=[(1.31, 0.50), (1.39, 0.80), (1.435, 1.10), (1.445, 1.50), (1.437, 1.90), (1.41, 2.40), (1.365, 2.85)],
        toit=[(1.33, 3.05), (1.26, 3.18), (1.12, 3.30), (0.85, 3.39), (0.45, 3.44), (0.0, 3.45)],
        # Avancée du nez selon la hauteur ; forme : 2 = ellipse, plus grand = plus carré
        nez=dict(avancee=[(0.50, 0.93), (0.80, 1.14), (1.10, 1.28), (1.45, 1.39), (1.70, 1.417), (2.20, 1.38),
                          (2.70, 1.29), (3.05, 1.19), (3.30, 1.05), (4.60, 0.75)], forme=4.2,
                 vitre=dict(bas=1.72, haut=3.16, demi=1.27, rayon=0.26)),
        portes=dict(centres=(0.0, 5.05), largeur=1.50, hauteur=1.90, course=0.65, recul=0.06,
                    vitre=dict(largeur=0.46, bas=1.50, haut=2.86, rayon=0.07)),
        vitres=dict(centres=(1.80, 3.25, 6.72), largeur=1.25, bas=1.87, haut=2.92, rayon=0.11),
        bogies=dict(entraxe=11.5, empattement=2.0, rayon=0.5025, rayon_acier=0.43, voie=1.98, voie_acier=1.50),
        bancs=[dict(centre=2.525, places=6), dict(centre=6.95, places=4)],
        livree=dict(haut="ivoire", bas="petrole", filet="safran", porte="safran"),
    ),
}

# Nom : (matériau, couleur linéaire). La couleur est portée par les sommets : un matériau sert à plusieurs teintes.
TEINTES = {
    "ivoire": ("Laque", (0.78, 0.76, 0.68)), "petrole": ("Laque", (0.012, 0.115, 0.155)),
    "safran": ("Laque", (0.80, 0.33, 0.025)), "joint": ("Laque", (0.012, 0.013, 0.015)),
    "porte_interieur": ("Laque", (0.70, 0.68, 0.61)), "vitre_loin": ("Laque", (0.035, 0.05, 0.055)),
    "sombre": ("Mat", (0.022, 0.023, 0.025)), "pneu": ("Mat", (0.016, 0.016, 0.017)),
    "sol": ("Mat", (0.085, 0.09, 0.095)), "plinthe": ("Mat", (0.11, 0.12, 0.125)),
    "paroi": ("Mat", (0.70, 0.68, 0.61)), "caisson": ("Mat", (0.62, 0.60, 0.53)),
    "plafond": ("Mat", (0.50, 0.50, 0.49)), "lame": ("Mat", (0.27, 0.27, 0.27)),
    "coque": ("Mat", (0.76, 0.74, 0.67)), "tissu": ("Mat", (0.014, 0.16, 0.20)),
    "inox": ("Metal", (0.55, 0.56, 0.57)), "acier": ("Metal", (0.25, 0.25, 0.26)),
    "vitre": ("Vitre", (0.05, 0.075, 0.08)),
    "lampe": ("Eclairage", (1.0, 0.95, 0.85)), "feu": ("Feu", (0.9, 0.02, 0.01)),
}
MATERIAUX = {  # rugosité, métal, opacité, lumière émise
    "Laque": (0.28, 0.0, 1.0, 0.0), "Mat": (0.75, 0.0, 1.0, 0.0), "Metal": (0.32, 0.9, 1.0, 0.0),
    "Vitre": (0.06, 0.0, 0.30, 0.0), "Eclairage": (0.5, 0.0, 1.0, 2.0), "Feu": (0.5, 0.0, 1.0, 2.0),
}
# Niveaux de détail : segments par angle arrondi, tranches du nez, côtés des roues, distance d'affichage conseillée
NIVEAUX = [dict(coin=5, nez=14, roue=28, jusqua=60), dict(coin=2, nez=5, roue=12, jusqua=160),
           dict(coin=0, nez=3, roue=6, jusqua=0)]


# ---------------------------------------------------------------- Feuille de carrosserie

def smooth(xs, ys, x):
    """Courbe douce passant par les points (Hermite)."""
    i = int(np.clip(np.searchsorted(xs, x) - 1, 0, len(xs) - 2))
    slopes = np.gradient(ys, xs)
    h = xs[i + 1] - xs[i]
    t = (x - xs[i]) / h
    return ((2 * t**3 - 3 * t**2 + 1) * ys[i] + (t**3 - 2 * t**2 + t) * h * slopes[i]
            + (3 * t**2 - 2 * t**3) * ys[i + 1] + (t**3 - t**2) * h * slopes[i + 1])


class Skin:
    """Surface (s, v) -> point de l'avant droit de la caisse, extérieure ou intérieure (inside).

    Sur les flancs, s = y et v = z. Les deux surfaces partagent s et v : un trou percé au même endroit
    dans les deux se raccorde par une simple bande.
    """

    def __init__(self, recipe, inside=False):
        self.inside = inside
        self.depths, self.reaches = map(np.array, zip(*recipe["nez"]["avancee"]))
        self.flank = recipe["longueur"] / 2 - self.reaches.max()  # fin des flancs droits
        wall, roof = recipe["profil"], recipe["toit"]
        if inside:
            gap, top = recipe["paroi"], recipe["plafond"]
            wall = [(x - gap, z) for x, z in wall if z >= recipe["plancher"]] + [(1.25, top - 0.205)]
            roof = [(1.08, top - 0.005), (1.04, top), (0.0, top)]
        v = [z for _, z in wall]
        for (x0, z0), (x1, z1) in zip([wall[-1]] + roof, roof):
            v.append(v[-1] + math.hypot(x1 - x0, z1 - z0))
        self.v = np.array(v)
        self.x, self.z = np.array(wall + roof).T
        self.cove, self.ceiling = v[len(wall) - 1], v[len(wall) + 1]  # intérieur : caisson incliné, puis plafond plat
        # Point symétrique de l'autre côté du toit : la tangente y est horizontale
        self.ghost = (np.append(self.v, 2 * v[-1] - v[-2]), np.append(self.x, -self.x[-2]), np.append(self.z, self.z[-2]))
        # Contour du nez vu de dessus, parcouru à vitesse constante
        angles, power = np.linspace(0, math.pi / 2, 600), 2 / recipe["nez"]["forme"]
        across, along = np.cos(angles).clip(0) ** power, np.sin(angles) ** power
        width = max(x for x, _ in recipe["profil"])
        steps = np.hypot(np.diff(across) * width, np.diff(along) * self.reaches.max())
        self.contour = self.flank + np.concatenate([[0], np.cumsum(steps)]), across, along
        self.end = float(self.contour[0][-1])  # milieu du nez

    @lru_cache(None)
    def point(self, s, v):
        if self.inside:
            x, z = np.interp(v, self.v, self.x), np.interp(v, self.v, self.z)
            depth = np.interp(min(v, 3.1), self.depths, self.reaches) - 0.09
        else:
            x, z = smooth(self.ghost[0], self.ghost[1], v), smooth(self.ghost[0], self.ghost[2], v)
            depth = smooth(self.depths, self.reaches, v)
        if s <= self.flank:
            return np.array([x, s, z])
        lengths, across, along = self.contour
        return np.array([x * np.interp(s, lengths, across), self.flank + depth * np.interp(s, lengths, along), z])

    @lru_cache(None)
    def normal(self, s, v):
        """Vers l'extérieur de la caisse."""
        e = 2e-3
        s0, v0 = min(s, self.end - 2 * e), min(max(v, self.v[0] + e), self.v[-1] - 2 * e)
        n = np.cross(self.point(s0 + e, v0) - self.point(s0 - e, v0), self.point(s0, v0 + e) - self.point(s0, v0 - e))
        if s >= self.end - 1e-6 or v >= self.v[-1] - 1e-6:
            n[0] = 0  # plan de symétrie
        return n / np.linalg.norm(n)


def rounded(center, v0, v1, width, radius, steps):
    """Rectangle aux angles arrondis, dans le sens direct. steps = 0 : angles vifs."""
    half, middle, tall = width / 2, (v0 + v1) / 2, (v1 - v0) / 2
    if steps == 0:
        return [(center - half, v0), (center + half, v0), (center + half, v1), (center - half, v1)]
    points = []
    for quarter, (a, b) in enumerate([(1, -1), (1, 1), (-1, 1), (-1, -1)]):
        for i in range(steps + 1):
            angle = math.pi / 2 * (quarter - 1 + i / steps)
            points.append((center + a * (half - radius) + radius * math.cos(angle),
                           middle + b * (tall - radius) + radius * math.sin(angle)))
    return points


def contains(polygon, p):
    inside = False
    for (x0, y0), (x1, y1) in zip(polygon, polygon[1:] + polygon[:1]):
        if (y0 > p[1]) != (y1 > p[1]) and p[0] < (x1 - x0) * (p[1] - y0) / (y1 - y0) + x0:
            inside = not inside
    return inside


def clip(polygon, end):
    """Garde la partie 0 <= s <= end d'une forme à cheval sur un plan de symétrie."""
    for limit, way in ((0.0, -1), (end, 1)):
        result = []
        for a, b in zip(polygon, polygon[1:] + polygon[:1]):
            if way * (a[0] - limit) <= 0:
                result.append(a)
            if (a[0] - limit) * (b[0] - limit) < 0:
                t = (limit - a[0]) / (b[0] - a[0])
                result.append((limit, a[1] + t * (b[1] - a[1])))
        polygon = result
    return polygon


def tessellate(outline, lines=(), shapes=()):
    """Découpe le contour en triangles (sens direct) qui suivent les lignes et les bords des formes."""
    from mathutils import Vector
    from mathutils.geometry import delaunay_2d_cdt

    points, edges = [], []
    for path, closed in [(outline, True), *[(p, True) for p in shapes], *[(line, False) for line in lines]]:
        first = len(points)
        points += [Vector(p) for p in path]
        edges += [(i, i + 1) for i in range(first, len(points) - 1)] + ([(len(points) - 1, first)] if closed else [])
    vertices, _, faces, *_ = delaunay_2d_cdt(points, edges, [], 0, 1e-5)
    result = []
    for face in faces:
        a, b, c = (tuple(vertices[i]) for i in face)
        area = (b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])
        if abs(area) > 1e-9 and contains(outline, np.mean([a, b, c], axis=0)):
            result.append((a, b, c) if area > 0 else (a, c, b))
    return result


def painter(shapes, default):
    """Teinte au point (s, v) : la dernière forme qui le contient l'emporte."""
    def paint(s, v):
        for polygon, key in reversed(shapes):
            if contains(polygon, (s, v)):
                return key
        return default(s, v)
    return paint


# ---------------------------------------------------------------- Maillages

class Part:
    """Objet en construction : triangles colorés, donnés dans le repère de la voiture."""

    def __init__(self, name, origin=(0, 0, 0)):
        self.name, self.origin = name, np.array(origin, float)
        self.index, self.points, self.faces, self.normals, self.keys = {}, [], [], [], []

    def add(self, points, key, normals=None):
        points = [np.asarray(p, float) for p in points]
        flat = np.cross(points[1] - points[0], points[2] - points[0])
        size = np.linalg.norm(flat)
        places = [tuple(np.round(p - self.origin, 5)) for p in points]
        if size < 1e-9 or len(set(places)) < 3:
            return
        for place in places:
            if place not in self.index:
                self.index[place] = len(self.points)
                self.points.append(place)
        self.faces.append([self.index[place] for place in places])
        self.keys.append(key)
        self.normals += [tuple(n) for n in normals] if normals is not None else [tuple(flat / size)] * 3

    def quad(self, a, b, c, d, key, normals=None):
        n = normals
        self.add([a, b, c], key, n and [n[0], n[1], n[2]])
        self.add([a, c, d], key, n and [n[0], n[2], n[3]])

    def box(self, center, size, key):
        center, (x, y, z) = np.array(center, float), np.array(size) / 2 * np.eye(3)
        for u, v, w in ((x, y, z), (y, z, x), (z, x, y)):
            for way in (1, -1):
                self.quad(*(center + way * w + a * u + way * b * v for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))), key)

    def extrude(self, outline, place, low, high, key, hole=None):
        """Plaque : contour (a, b) de sens direct, posé par place(a, b, h) entre deux hauteurs, avec un trou facultatif."""
        for a, b, c in tessellate(outline, shapes=[hole] if hole else []):
            if hole and contains(hole, np.mean([a, b, c], axis=0)):
                continue
            self.add([place(*a, high), place(*b, high), place(*c, high)], key)
            self.add([place(*a, low), place(*c, low), place(*b, low)], key)
        for path in [outline] + ([hole[::-1]] if hole else []):
            for a, b in zip(path, path[1:] + path[:1]):
                self.quad(place(*a, low), place(*b, low), place(*b, high), place(*a, high), key)

    def tube(self, path, radius, key, sides=8, caps=False):
        path, rings = np.array(path, float), []
        turns = np.arange(sides) * 2 * math.pi / sides
        for i, p in enumerate(path):
            along = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
            along /= np.linalg.norm(along)
            u = np.cross(along, (1, 0, 0) if abs(along[0]) < 0.8 else (0, 0, 1))
            u /= np.linalg.norm(u)
            rings.append((p, np.outer(np.cos(turns), u) + np.outer(np.sin(turns), np.cross(along, u))))
        for (p, m), (q, n) in zip(rings, rings[1:]):
            for k in range(sides):
                j = (k + 1) % sides
                self.quad(p + m[k] * radius, p + m[j] * radius, q + n[j] * radius, q + n[k] * radius, key, [m[k], m[j], n[j], n[k]])
        if caps:
            for (p, m), way in ((rings[0], -1), (rings[-1], 1)):
                for k in range(sides):
                    self.add([p, p + m[k] * radius, p + m[(k + 1) % sides] * radius][::way], key)

    def lathe(self, center, profile, sides, axis=0):
        """Révolution autour de X (axis 0) ou Z (axis 2). profile : (position sur l'axe, rayon, teinte vers le point suivant)."""
        def spin(h, r, k):
            a = 2 * math.pi * (k % sides) / sides
            return np.array([h, r * math.cos(a), r * math.sin(a)] if axis == 0 else [r * math.cos(a), r * math.sin(a), h])
        for (h0, r0, key), (h1, r1, _) in zip(profile, profile[1:]):
            size = math.hypot(h1 - h0, r1 - r0)
            for k in range(sides):
                corners = [center + spin(h, r, i) for h, r, i in ((h0, r0, k), (h0, r0, k + 1), (h1, r1, k + 1), (h1, r1, k))]
                self.quad(*corners, key, [spin((r0 - r1) / size, (h1 - h0) / size, i) for i in (k, k + 1, k + 1, k)])

    def spread(self, skin, triangles, paint, offset=0.0, quarters=((1, 1), (1, -1), (-1, 1), (-1, -1))):
        """Pose des triangles (s, v) sur les quarts de la caisse. paint(s, v) donne la teinte, None pour un trou."""
        for triangle in triangles:
            middle = np.mean(triangle, axis=0)
            key = paint(*middle)
            if key is None:
                continue
            # À l'intérieur, les arêtes entre paroi, caisson et plafond restent vives
            normals = [skin.normal(s, middle[1] if skin.inside else v) for s, v in triangle]
            points = [skin.point(*p) + offset * n for p, n in zip(triangle, normals)]
            if max(p[0] for p in points) < 1e-6:
                continue  # coin du toit et du nez, replié dans le plan de symétrie
            for sx, sy in quarters:
                mirror, order = np.array([sx, sy, 1]), 1 if (sx * sy > 0) != skin.inside else -1
                facing = -mirror if skin.inside else mirror
                self.add([p * mirror for p in points][::order], key, [n * facing for n in normals][::order])

    def finish(self, parent):
        import bpy

        mesh = bpy.data.meshes.new(self.name)
        mesh.from_pydata(self.points, [], self.faces)
        used = sorted({TEINTES[key][0] for key in self.keys})
        for name in used:
            mesh.materials.append(make_material(name))
        mesh.polygons.foreach_set("material_index", [used.index(TEINTES[key][0]) for key in self.keys])
        colors = mesh.color_attributes.new("Teinte", "FLOAT_COLOR", "CORNER")
        values = np.array([[*TEINTES[key][1], 1.0] for key in self.keys], np.float32)
        colors.data.foreach_set("color", values.repeat(3, axis=0).ravel())
        mesh.shade_smooth()
        mesh.normals_split_custom_set(self.normals)
        obj = add_object(self.name, mesh, parent)
        obj.location = self.origin
        return obj


def add_object(name, mesh=None, parent=None):
    import bpy

    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.parent = parent
    return obj


def make_material(name):
    import bpy

    if name in bpy.data.materials:
        return bpy.data.materials[name]
    roughness, metallic, alpha, glow = MATERIAUX[name]
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.use_backface_culling = alpha == 1  # seule la vitre se voit des deux côtés
    nodes, links = material.node_tree.nodes, material.node_tree.links
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    for field, value in (("Roughness", roughness), ("Metallic", metallic), ("Alpha", alpha), ("Emission Strength", glow)):
        shader.inputs[field].default_value = value
    if glow:
        shader.inputs["Emission Color"].default_value = (*next(c for m, c in TEINTES.values() if m == name), 1)
    color = nodes.new("ShaderNodeVertexColor")
    color.layer_name = "Teinte"
    links.new(color.outputs["Color"], shader.inputs["Base Color"])
    return material


# ---------------------------------------------------------------- Caisse

def belt(recipe, s):
    """Hauteur de la vague qui sépare les deux couleurs : basse au milieu de la caisse, haute au nez."""
    t = np.clip((s - 1.0) / (recipe["longueur"] / 2 - 1.6), 0, 1)
    return 1.16 + 0.50 * t * t * (3 - 2 * t)


def openings(recipe, skin, level):
    """Formes percées dans la caisse : (contour du joint, contour du trou, genre)."""
    steps, floor, found = NIVEAUX[level]["coin"], recipe["plancher"], []
    doors, windows, front = recipe["portes"], recipe["vitres"], recipe["nez"]["vitre"]

    def frame(kind, edge, center, low, high, width, radius):
        found.append([clip(rounded(center, low - g, high + g, width + 2 * g, radius + g, steps), skin.end) for g in (edge, 0.0)] + [kind])

    for center in doors["centres"]:
        frame("porte", 0.015, center, floor, floor + doors["hauteur"], doors["largeur"], 0.05)
    for center in windows["centres"]:
        frame("vitre", 0.028, center, windows["bas"], windows["haut"], windows["largeur"], windows["rayon"])
    frame("vitre", 0.035, skin.end, front["bas"], front["haut"], 2 * front["demi"], front["rayon"])
    return found


def sheet(skin, level, shapes, curves=()):
    """Triangles de la feuille, suivant ses courbures et les formes, et tranches du nez."""
    low, high = skin.v[0], skin.v[-1]
    levels = list(skin.v[1:-1]) if level < 2 else list(skin.v[2:-1:2])
    if level == 0 and not skin.inside:
        levels += [(a + b) / 2 for a, b in zip(skin.v[6:], skin.v[7:])]
    count = NIVEAUX[level]["nez"]
    cuts = [skin.flank + (skin.end - skin.flank) * i / count for i in range(count)]
    lines = [[(0.0, v), (skin.end, v)] for v in levels] + [[(s, low), (s, high)] for s in cuts] + list(curves)
    return tessellate([(0.0, low), (skin.end, low), (skin.end, high), (0.0, high)], lines, shapes), cuts


def body(recipe, name, level, skin):
    """Carrosserie. Aux niveaux 1 et 2, portes et vitres sont peintes et il n'y a pas d'intérieur."""
    part, steps, livery = Part(name), NIVEAUX[level]["coin"], recipe["livree"]
    doors, holes, shapes = recipe["portes"], openings(recipe, skin, level), []
    wave = [(s, belt(recipe, s)) for s in np.linspace(0, skin.end, (41, 9, 4)[level])]
    if level < 2:
        shapes.append(([(s, v - 0.045) for s, v in wave] + wave[::-1], livery["filet"]))
    for outer, inner, kind in holes:
        if level < 2:
            shapes.append((outer, "joint"))
        if level == 0:
            shapes.append((inner, "vitre" if kind == "vitre" else None))
        else:
            shapes.append((inner, "vitre_loin" if kind == "vitre" else livery["porte"]))
    if level == 1:
        glass = doors["vitre"]
        for center in {way * c for c in doors["centres"] for way in (-1, 1)}:
            for way in (-1, 1):
                middle = center + way * doors["largeur"] / 4
                if middle > 0:
                    shapes.append((rounded(middle, glass["bas"], glass["haut"], glass["largeur"], glass["rayon"], steps), "vitre_loin"))
    low, pivot, half = skin.v[0], recipe["bogies"]["entraxe"] / 2, recipe["longueur"] / 2
    arch = [(-1.62, low), (1.55, low), (1.42, 0.85), (1.22, 1.055), (-1.30, 1.055), (-1.48, 0.85)]
    shapes.append(([(pivot + s, v) for s, v in arch], "sombre" if level == 2 else None))
    if level < 2:
        shapes.append((clip(rounded(skin.end, 0.56, 1.00, 1.15, 0.10, steps), skin.end), "sombre"))  # logement d'attelage
        shapes.append((rounded(skin.end - 1.02, 0.88, 1.32, 0.30, 0.149, 2 * steps), "joint"))  # optique
    if level == 0:
        shapes.append((rounded(skin.flank - 0.02, low, skin.v[-1], 0.012, 0, 0), "joint"))  # raccord du nez
        shapes += [(rounded(skin.flank + 0.43, v, v + 0.035, 0.30, 0.017, 3), "joint") for v in np.arange(1.95, 2.85, 0.085)]
    triangles, _ = sheet(skin, level, [p for p, _ in shapes], [wave])
    part.spread(skin, triangles, painter(shapes, lambda s, v: livery["haut"] if v > belt(recipe, s) else livery["bas"]))
    if level < 2:
        # Dessous de caisse et coffres techniques, qui ferment aussi les passages de roues
        part.box((0, 0, 1.065), (2.6, 2 * half - 1.0, 0.02), "sombre")
        part.box((0, 0, 0.75), (2.5, 2 * pivot - 3.2, 0.58), "sombre")
        part.box((0, 0, 0.94), (0.9, 2 * half - 1.2, 0.23), "sombre")
        for way in (-1, 1):
            part.box((0, way * (pivot + 2.0), 0.78), (2.2, 0.85, 0.52), "sombre")
    if level == 0:
        for way in (-1, 1):  # attelages
            part.box((0, way * (half - 0.45), 0.78), (0.18, 0.5, 0.16), "sombre")
            part.box((0, way * (half - 0.22), 0.78), (0.34, 0.30, 0.26), "acier")
            for side in (-1, 1):
                part.tube([(side * 0.08, way * (half - 0.09), 0.78), (side * 0.08, way * (half - 0.01), 0.78)], 0.055, "sombre", 12, True)
    return part, holes


def lining(recipe, name, shell, holes):
    """Habillage intérieur percé comme la caisse, tableaux des ouvertures et plancher."""
    part, skin, floor = Part(name), Skin(recipe, inside=True), recipe["plancher"]
    skirt, edge, ceiling = [(0.0, floor + 0.10), (shell.end, floor + 0.10)], skin.cove, skin.ceiling
    shapes = [(inner, None) for _, inner, _ in holes]
    shapes.append((rounded(3.75, ceiling + 0.30, ceiling + 0.46, 7.5, 0, 0), "lampe"))
    shapes += [(rounded(skin.flank / 2, ceiling + d, ceiling + d + 0.03, skin.flank, 0, 0), "lame") for d in (0.06, 0.18, 0.56, 0.68, 0.80, 0.92)]
    triangles, cuts = sheet(skin, 0, [p for p, _ in shapes], [skirt])
    part.spread(skin, triangles, painter(shapes, lambda s, v: "plafond" if v > ceiling else "caisson" if v > edge else
                                         "paroi" if v > floor + 0.10 else "plinthe"))
    for _, inner, kind in holes:
        for a, b in zip(inner, inner[1:] + inner[:1]):
            if a[0] == b[0] and a[0] in (0.0, skin.end):
                continue  # bord dû au plan de symétrie
            key = "paroi" if kind == "vitre" else "inox" if max(a[1], b[1]) < floor + 0.02 else "joint"
            corners = [shell.point(*a), shell.point(*b), skin.point(*b), skin.point(*a)]
            for sx in (-1, 1):
                for sy in (-1, 1):
                    part.quad(*[p * (sx, sy, 1) for p in corners][::sx * sy], key)
    edges = [skin.point(s, floor) for s in [0.0, *cuts, skin.end]]
    for a, b in zip(edges, edges[1:]):
        for sy in (1, -1):
            part.quad(*[p * (1, sy, 1) for p in (a * (-1, 1, 1), a, b, b * (-1, 1, 1))][::sy], "sol")
    return part


def bench(recipe, part, side, center, seats):
    """Banc le long de la paroi, dos aux vitres : coque, coussins, joues, accoudoirs."""
    floor, pitch = recipe["plancher"], 0.48
    wall, half = recipe["profil"][3][0] - recipe["paroi"] - 0.005, seats * pitch / 2

    def place(d, z, y):
        return np.array([side * (wall - d), center + y, floor + z])

    def slab(outline, y0, y1, key, hole=None):
        # Le sens du contour dans l'espace dépend du côté
        part.extrude(outline, place, *((y0, y1) if side > 0 else (y1, y0)), key, hole)

    slab([(0.0, 0.10), (0.36, 0.10), (0.42, 0.34), (0.55, 0.37), (0.57, 0.41), (0.54, 0.44), (0.17, 0.46), (0.09, 0.80), (0.0, 0.82)], -half, half, "coque")
    slab([(0.0, 0.0), (0.30, 0.0), (0.33, 0.10), (0.0, 0.10)], -half, half, "plinthe")
    for i in range(seats):
        y = -half + pitch * (i + 0.5)
        slab([(0.20, 0.455), (0.52, 0.435), (0.53, 0.455), (0.51, 0.475), (0.21, 0.495)], y - 0.215, y + 0.215, "tissu")
        slab([(0.16, 0.51), (0.19, 0.515), (0.125, 0.775), (0.095, 0.77)], y - 0.215, y + 0.215, "tissu")
    screen = [(0.0, 0.10), (0.36, 0.10), (0.46, 0.32), (0.56, 0.36), (0.60, 0.44), (0.59, 0.86), (0.54, 0.97), (0.44, 1.01), (0.0, 1.01)]
    window = [(0.14, 0.66), (0.44, 0.66), (0.48, 0.70), (0.48, 0.84), (0.44, 0.89), (0.14, 0.89)]
    for way in (-1, 1):
        slab(screen, *sorted((way * half, way * (half + 0.045))), "coque", window)
        y = way * (half + 0.022)
        part.tube([place(0.57, 0.95, y), place(0.57, recipe["plafond"] - floor, y)], 0.017, "inox")
    for i in range(2, seats, 2):
        part.tube([place(*p, -half + pitch * i) for p in ((0.13, 0.64), (0.24, 0.68), (0.42, 0.68), (0.50, 0.63), (0.52, 0.46))], 0.013, "inox", 6)


def furniture(recipe, part, standing):
    floor, top, half, doors = recipe["plancher"], recipe["plafond"], recipe["longueur"] / 2, recipe["portes"]["centres"]
    for way, end in ((1, "avant"), (-1, "arriere")):
        for side in (-1, 1):
            for info in recipe["bancs"]:
                if standing == end and info["centre"] > doors[-1]:
                    for i in range(5):  # appuis debout
                        y = way * (info["centre"] + (i - 2) * 0.40)
                        part.box((side * 1.325, y, floor + 0.68), (0.06, 0.38, 0.24), "coque")
                        part.box((side * 1.285, y, floor + 0.68), (0.11, 0.34, 0.20), "tissu")
                else:
                    bench(recipe, part, side, way * info["centre"], info["places"])
            # Barre haute au bord des bancs
            part.tube([(side * 0.60, way * 0.95, top - 0.14), (side * 0.60, way * (half - 1.1), top - 0.14)], 0.016, "inox", 6, True)
            for y in (1.1, 4.0, 6.0, half - 1.2):
                part.tube([(side * 0.60, way * y, top - 0.14), (side * 0.60, way * y, top)], 0.012, "inox", 6)
        # Pupitre capoté et lisse devant la baie
        part.box((0, way * (half - 0.43), floor + 0.26), (2.10, 0.36, 0.52), "plinthe")
        part.box((0, way * (half - 0.41), floor + 0.54), (2.24, 0.42, 0.05), "coque")
        part.box((0, way * (half - 0.40), floor + 0.96), (2.42, 0.10, 0.12), "coque")
    # Barres centrales en raquette : au droit des portes et entre elles
    middles = [(a + b) / 2 for a, b in zip(doors, doors[1:])]
    for y in sorted({way * c for c in [*doors, *middles] for way in (-1, 1)}):
        part.lathe((0, y, floor), [(0.0, 0.05, "inox"), (0.015, 0.05, "inox"), (0.015, 0.0, "inox")], 12, axis=2)
        part.tube([(0, y, floor), (0, y, floor + 0.75)], 0.018, "inox")
        part.tube([(0, y, floor + 1.72), (0, y, top)], 0.018, "inox")
        for way in (-1, 1):
            bow = ((0, 0), (0.05, 0.12), (0.085, 0.35), (0.085, 0.60), (0.05, 0.85), (0, 0.97))
            part.tube([(0, y + way * w, floor + 0.75 + h) for w, h in bow], 0.015, "inox")


def leaf(recipe, name, skin, side, center, way):
    """Vantail fermé, à fleur de caisse. Origine : milieu du vantail, au niveau du plancher, sur la peau extérieure."""
    doors, floor, glass, gap = recipe["portes"], recipe["plancher"], recipe["portes"]["vitre"], 0.003
    width, mirror = doors["largeur"] / 2, np.array([side, 1, 1])
    middle, low, high = center + way * width / 2, floor + gap, floor + doors["hauteur"] - gap
    part = Part(name, (side * skin.point(0, floor)[0], middle, floor))
    outline = rounded(middle - way * gap / 2, low, high, width - gap, 0.04, 3)  # les deux vantaux se touchent
    frame, pane = (rounded(middle, glass["bas"] - g, glass["haut"] + g, glass["largeur"] + 2 * g, glass["rayon"] + g, 5) for g in (0.02, 0.0))
    rubber = rounded(center + way * 0.015, low, high, 0.03, 0, 0)  # bourrelet anti-pincement
    lines = [[(middle - width, v), (middle + width, v)] for v in skin.v if low < v < high]
    triangles = tessellate(outline, lines, [rubber, frame, pane])

    def place(p, depth):
        return (skin.point(*p) + depth * skin.normal(0, p[1])) * mirror

    outside, inside = -0.004, -0.045
    for depth, facing, color, seal, hole in ((outside, 1, recipe["livree"]["porte"], "joint", "vitre"), (inside, -1, "porte_interieur", "porte_interieur", None)):
        paint = painter([(rubber, "joint"), (frame, seal), (pane, hole)], lambda s, v: color)
        for triangle in triangles:
            key = paint(*np.mean(triangle, axis=0))
            if key:
                part.add([place(p, depth) for p in triangle][::side * facing], key,
                         [facing * skin.normal(0, v) * mirror for _, v in triangle][::side * facing])
    for path in (outline, pane[::-1]):
        for a, b in zip(path, path[1:] + path[:1]):
            part.quad(*[place(a, inside), place(b, inside), place(b, outside), place(a, outside)][::side], "joint")
    return part


def lamps(name, skin, way):
    """Phares blancs ou feux rouges d'une extrémité, à allumer selon le sens de marche."""
    part = Part(name)
    v, radius, key = (1.005, 0.085, "lampe") if name.startswith("Phares") else (1.205, 0.075, "feu")
    disc = [(skin.end - 1.02 + radius * math.cos(a), v + radius * math.sin(a)) for a in np.arange(16) * math.pi / 8]
    part.spread(skin, tessellate(disc), lambda *_: key, 0.006, ((1, way), (-1, way)))
    return part


def lettering(part, skin, text, size, face, u, v, key):
    """Écrit sur la caisse, lisible de l'extérieur. face : droite, gauche, avant ou arriere ; u : position en long."""
    import bpy

    curve = bpy.data.curves.new("texte", "FONT")
    curve.body, curve.size, curve.align_x, curve.align_y, curve.resolution_u = text, size, "CENTER", "CENTER", 4
    obj = bpy.data.objects.new("texte", curve)
    mesh = obj.to_mesh()
    mesh.calc_loop_triangles()
    side = 1 if face in ("droite", "avant") else -1

    def place(p):
        if face in ("droite", "gauche"):
            y = u + side * p.x
            at, mirror = (abs(y), v + p.y), (side, math.copysign(1, y), 1)
        else:
            at, mirror = (skin.end - abs(p.x), v + p.y), (-side * math.copysign(1, p.x), side, 1)
        n = skin.normal(*at)
        return (skin.point(*at) + 0.004 * n) * mirror, n * mirror

    for triangle in mesh.loop_triangles:
        (a, b, c), normals = zip(*(place(mesh.vertices[i].co) for i in triangle.vertices))
        order = 1 if np.cross(b - a, c - a).dot(normals[0]) > 0 else -1
        part.add([a, b, c][::order], key, normals[::order])
    obj.to_mesh_clear()
    bpy.data.objects.remove(obj)
    bpy.data.curves.remove(curve)


# ---------------------------------------------------------------- Roulement

def axle(recipe, part, origin, sides):
    """Essieu : deux pneus et deux roues de secours en acier. Tourne autour de X."""
    info, simple = recipe["bogies"], sides < 20
    r, steel = info["rayon"], info["rayon_acier"]

    def wheel(center, side, profile):
        points = [(center + side * h, radius) for h, radius, _ in profile]
        keys = [key for *_, key in profile]
        if side < 0:  # profil parcouru à l'envers, chaque tronçon garde sa teinte
            points, keys = points[::-1], [*keys[-2::-1], keys[-1]]
        part.lathe(origin, [(h, radius, key) for (h, radius), key in zip(points, keys)], sides)

    for side in (-1, 1):
        if simple:
            wheel(side * info["voie"] / 2, side, [(-0.14, 0, "pneu"), (-0.14, r, "pneu"), (0.14, r, "pneu"), (0.14, 0.25, "sombre"), (0.14, 0, "sombre")])
            continue
        wheel(side * info["voie"] / 2, side, [
            (-0.12, 0, "pneu"), (-0.13, r - 0.06, "pneu"), (-0.10, r, "pneu"), (0.10, r, "pneu"), (0.13, r - 0.06, "pneu"), (0.125, 0.29, "inox"),
            (0.08, 0.26, "inox"), (0.06, 0.17, "sombre"), (0.06, 0.14, "inox"), (0.13, 0.12, "inox"), (0.14, 0.09, "inox"), (0.14, 0, "inox")])
        # Table de roulement, et boudin vers l'intérieur de la voie
        wheel(side * info["voie_acier"] / 2, side, [(-0.085, 0, "acier"), (-0.085, steel + 0.03, "acier"), (-0.055, steel + 0.03, "acier"),
                                                    (-0.045, steel, "acier"), (0.06, steel, "acier"), (0.06, 0, "acier")])
    if not simple:
        x, y, z = origin
        part.tube([(x - 0.9, y, z), (x + 0.9, y, z)], 0.075, "acier", 10)
    return part


def bogie(recipe, name, pivot):
    """Châssis, suspension et roues de guidage horizontales. Pivote autour de Z."""
    info = recipe["bogies"]
    part, r, half = Part(name, (0, pivot, 0)), info["rayon"], info["empattement"] / 2
    part.box((0, pivot, 0.50), (1.2, 0.7, 0.36), "sombre")
    for side in (-1, 1):
        part.box((side * 0.56, pivot, 0.50), (0.16, 2 * half + 1.1, 0.20), "sombre")
        part.box((side * 0.80, pivot, 0.60), (0.62, 0.62, 0.20), "sombre")
        part.lathe((side * 0.80, pivot, 0), [(0.70, 0.25, "sombre"), (0.84, 0.28, "sombre"), (1.04, 0.24, "sombre")], 16, axis=2)
        part.box((side * 1.10, pivot, 0.32), (0.16, 0.50, 0.30), "acier")  # frotteur de prise de courant
        for way in (-1, 1):
            y = pivot + way * (half + r + 0.27)
            part.box((side * 0.72, y, 0.50), (0.60, 0.16, 0.12), "sombre")
            part.lathe((side * 0.98, y, 0), [(0.19, 0, "pneu"), (0.19, 0.24, "pneu"), (0.22, 0.27, "pneu"), (0.32, 0.27, "pneu"),
                                            (0.35, 0.24, "acier"), (0.42, 0.06, "acier"), (0.46, 0.06, "acier"), (0.46, 0, "acier")], 18, axis=2)
    return part


# ---------------------------------------------------------------- Assemblage

def build(name, recipe):
    """Construit le véhicule dans une scène vide et retourne sa racine."""
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    skin, doors, cars = Skin(recipe), recipe["portes"], recipe["voitures"]
    pitch = recipe["longueur"] + recipe["ecart"]
    pivot, half_base, r = recipe["bogies"]["entraxe"] / 2, recipe["bogies"]["empattement"] / 2, recipe["bogies"]["rayon"]
    root = add_object(name)
    root["course_porte"], root["recul_porte"] = doors["course"], doors["recul"]
    root["distances"] = [level["jusqua"] for level in NIVEAUX]
    for i, car in enumerate(cars, 1):
        holder = add_object(f"Voiture_{i}", None, root)
        holder.location.y = ((len(cars) + 1) / 2 - i) * pitch
        shell, holes = body(recipe, f"Caisse_{i}_N0", 0, skin)
        for face in ("droite", "gauche"):
            for u in (-6.3, 6.3):
                lettering(shell, skin, car["numero"], 0.17, face, u, 3.10, "petrole")
        for face in ("avant", "arriere"):
            lettering(shell, skin, car["numero"], 0.20, face, 0, 2.98, "ivoire")
            lettering(shell, skin, recipe["lettre"], 0.42, face, 0, 1.345, "ivoire")
        shell.finish(holder)
        inside = lining(recipe, f"Interieur_{i}_N0", skin, holes)
        furniture(recipe, inside, car["debout"])
        inside.finish(holder)

        centers = sorted({way * c for c in doors["centres"] for way in (-1, 1)}, reverse=True)
        for rank, center in enumerate(centers, 1):
            for side, letter in ((1, "D"), (-1, "G")):
                for way, end in ((1, "Av"), (-1, "Ar")):
                    leaf(recipe, f"Porte_{i}_{rank}_{letter}_{end}", skin, side, center, way).finish(holder)
        for b, way in enumerate((1, -1), 1):
            frame = bogie(recipe, f"Bogie_{i}_{b}", way * pivot).finish(holder)
            for e, shift in enumerate((half_base, -half_base), 1):
                origin = (0, way * pivot + shift, r)
                wheels = axle(recipe, Part(f"Essieu_{i}_{b}_{e}", origin), origin, NIVEAUX[0]["roue"]).finish(frame)
                wheels.location.y = shift  # par rapport au bogie
        for way, end, outer in ((1, "Av", i == 1), (-1, "Ar", i == len(cars))):
            if outer:
                for kind in ("Phares", "Feux"):
                    lamps(f"{kind}_{end}", skin, way).finish(holder)
        for level in (1, 2):
            far, _ = body(recipe, f"Caisse_{i}_N{level}", level, skin)
            for y in (a * pivot + b * half_base for a in (-1, 1) for b in (-1, 1)):
                axle(recipe, far, (0, y, r), NIVEAUX[level]["roue"])
            far.finish(holder)
    for i in range(1, len(cars)):
        y = (len(cars) / 2 - i) * pitch
        bar = Part(f"Attelage_{i}", (0, y, 0.78))
        bar.tube([(0, y - 0.45, 0.78), (0, y + 0.45, 0.78)], 0.06, "acier", 10)
        for side in (-1, 1):
            bar.tube([(side * 0.35, y + a, z) for a, z in ((-0.5, 0.80), (-0.2, 0.68), (0.2, 0.68), (0.5, 0.80))], 0.03, "sombre", 6)
        bar.finish(root)
    return root


def statistics():
    """Par niveau de détail : triangles, surfaces (une par objet et par matériau), noms des matériaux."""
    import bpy

    found = {}
    for obj in bpy.data.objects:
        if obj.type == "MESH":
            level = int(obj.name[-1]) if obj.name[-3:-1] == "_N" else 0
            triangles, surfaces, names = found.get(level, (0, 0, set()))
            found[level] = (triangles + len(obj.data.polygons), surfaces + len(obj.data.materials), names | {m.name for m in obj.data.materials})
    return found


def main(arguments):
    import bpy

    os.makedirs(OUTPUT, exist_ok=True)
    for name in arguments or list(VEHICULES):
        build(name, VEHICULES[name])
        path = os.path.join(OUTPUT, name + ".glb")
        bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_yup=True, export_animations=False,
                                  export_extras=True, export_vertex_color="ACTIVE", export_texcoords=False)
        for level, (triangles, surfaces, names) in sorted(statistics().items()):
            print(f"{name} niveau {level} : {triangles} triangles, {surfaces} surfaces, matériaux : {', '.join(sorted(names))}")
        print(f"{name} : {os.path.getsize(path) / 1e6:.2f} Mo")


if __name__ == "__main__":
    main(sys.argv[1:])
