"""Repères modélisés à la main, à leur vraie position, à la place du volume simple de la BD TOPO.

Pour l'instant : l'église de Fleurieux-sur-l'Arbresle. Sources, mesures et incertitudes : docs/FLEURIEUX.md.
La géométrie (repère local, mètres) ne dépend pas de Blender : elle est testée dans tests/test_reperes.py.
Murs, pierre, tuiles et ardoise sont des matériaux distincts, de simples teintes (aucune photo n'est reprise).
"""
import math

# Teintes relevées sur des photos du village (docs/FLEURIEUX.md), en sRGB
TEINTES = {
    "Repere_Enduit": "#E9E3D3",    # chaux blanc crème des murs de l'église
    "Repere_PierreDoree": "#C48F46",  # pierre dorée du portail
    "Repere_PierreClaire": "#C2B79C",  # chaînes d'angle et socle
    "Repere_Tuile": "#964833",     # tuiles canal ou romanes rouge-brun
    "Repere_Ardoise": "#3C4048",   # flèche du clocher
    "Repere_Porte": "#9DB0BC",     # vantaux gris-bleu
    "Repere_Vitrage": "#47525C",   # vitraux et abat-son, vus sombres
}

# Église : le repère local (u, v, z) part du milieu de la façade au sol ; u suit la nef vers l'est, v vers le nord.
EGLISE = {
    "cleabs": "BATIMENT0000000236044657",  # volume BD TOPO remplacé
    "origine": (828197.65, 6527633.65),    # Lambert 93
    "angle": -6.0,                          # degrés : orientation de la nef, mesurée sur le contour BD TOPO
    "clocher": (19.3, -0.1),                # u, v du clocher (point « Clocher » de la BD TOPO)
    "sommet_clocher": 369.2,                # altitude de la pointe, mesurée par la BD TOPO
}
REPERES = [EGLISE]

# Cotes lues sur photo : estimations, à ±1 m
NEF = {"u": (0.0, 10.9), "v": (-3.6, 3.6), "gouttiere": 6.2, "faitage": 8.5}
CHOEUR = {"contour": [(10.9, -4.2), (24.9, -4.2), (24.9, 3.3), (23.7, 5.5), (21.6, 6.8), (10.9, 6.9)],
          "gouttiere": 5.0, "faitage": 7.0}
APPENTI = {"u": (13.4, 20.7), "v": (-7.4, -4.2), "haut": 3.8, "bas": 2.7}
CLOCHER = {"cote": 4.4, "hauteur_fleche": 3.3}
FONDATIONS = 0.4  # m enterrés sous le point le plus bas du sol


def replaced_ids() -> set:
    return {r["cleabs"] for r in REPERES}


def without_replaced(features: list) -> list:
    """Bâtiments de la BD TOPO sans ceux que remplace un repère."""
    return [f for f in features if f["properties"]["cleabs"] not in replaced_ids()]


def srgb_to_linear(hex_color: str) -> tuple:
    values = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in values)


# --- géométrie : un « solide » est une liste de (matériau, polygone), polygone = points (u, v, z) ---

def orient(faces: list) -> list:
    """Tourne chaque face vers l'extérieur (solide convexe : la normale s'éloigne du centre)."""
    points = [p for _, poly in faces for p in poly]
    center = [sum(p[i] for p in points) / len(points) for i in range(3)]
    result = []
    for material, poly in faces:
        normal = [0.0, 0.0, 0.0]
        for a, b in zip(poly, poly[1:] + poly[:1]):  # méthode de Newell
            normal[0] += (a[1] - b[1]) * (a[2] + b[2])
            normal[1] += (a[2] - b[2]) * (a[0] + b[0])
            normal[2] += (a[0] - b[0]) * (a[1] + b[1])
        middle = [sum(p[i] for p in poly) / len(poly) for i in range(3)]
        outward = sum(n * (m - c) for n, m, c in zip(normal, middle, center))
        result.append((material, poly if outward >= 0 else poly[::-1]))
    return result


def prism(contour: list, z0: float, z1: float, wall: str, top: str) -> list:
    """Prisme vertical sur un contour convexe."""
    faces = [(top, [(u, v, z1) for u, v in contour]), (wall, [(u, v, z0) for u, v in contour])]
    for (ua, va), (ub, vb) in zip(contour, contour[1:] + contour[:1]):
        faces.append((wall, [(ua, va, z0), (ub, vb, z0), (ub, vb, z1), (ua, va, z1)]))
    return orient(faces)


def box(u: tuple, v: tuple, z: tuple, material: str) -> list:
    return prism([(u[0], v[0]), (u[1], v[0]), (u[1], v[1]), (u[0], v[1])], z[0], z[1], material, material)


def gable(u: tuple, v: tuple, eaves: float, ridge: float, wall: str, roof: str) -> list:
    """Toit à deux pans, faîtage le long de u, pignons en `wall`."""
    middle = (v[0] + v[1]) / 2
    a, b, c, d = (u[0], v[0], eaves), (u[1], v[0], eaves), (u[1], v[1], eaves), (u[0], v[1], eaves)
    top0, top1 = (u[0], middle, ridge), (u[1], middle, ridge)
    return orient([(wall, [a, d, top0]), (wall, [b, c, top1]), (roof, [a, b, top1, top0]),
                   (roof, [d, c, top1, top0]), (wall, [a, b, c, d])])


def pointed_arch(width: float, spring: float, steps: int = 6) -> list:
    """Arc brisé équilatéral posé au sol : points (v, z) d'un polygone convexe."""
    angles = [math.radians(60) * i / steps for i in range(steps + 1)]
    right = [(width * (math.cos(t) - 0.5), spring + width * math.sin(t)) for t in angles]
    left = [(-v, z) for v, z in right[::-1]]
    return [(-width / 2, 0.0), (width / 2, 0.0)] + right + left[1:]


def portal(front: float) -> list:
    """Portail : encadrement en pierre dorée, vantaux gris-bleu en avant, sur la façade (u = 0)."""
    faces = []
    for width, spring, depth, material in ((3.2, 2.3, 0.25, "Repere_PierreDoree"), (2.3, 1.9, 0.33, "Repere_Porte")):
        outline = pointed_arch(width, spring)
        faces += orient([(material, [(-depth, v, z) for v, z in outline]),
                         (material, [(0.0, v, z) for v, z in outline])]
                        + [(material, [(0.0, va, za), (0.0, vb, zb), (-depth, vb, zb), (-depth, va, za)])
                           for (va, za), (vb, zb) in zip(outline, outline[1:] + outline[:1])])
    return faces


def church(sommet: float) -> list:
    """Église dans son repère local ; `sommet` : hauteur de la pointe du clocher au-dessus du sol (z = 0)."""
    (u0, u1), (v0, v1) = NEF["u"], NEF["v"]
    walls, stone, tile, slate, window = "Repere_Enduit", "Repere_PierreClaire", "Repere_Tuile", "Repere_Ardoise", "Repere_Vitrage"
    faces = box((u0, u1), (v0, v1), (-3.0, NEF["gouttiere"]), walls) + gable((u0, u1), (v0, v1), NEF["gouttiere"], NEF["faitage"], walls, tile)
    faces += prism(CHOEUR["contour"], -3.0, CHOEUR["gouttiere"], walls, walls)
    faces += gable((10.9, 24.9), (-4.2, 6.9), CHOEUR["gouttiere"], CHOEUR["faitage"], walls, tile)
    # Appentis au sud : toit à un pan, penté vers l'extérieur
    (au0, au1), (av0, av1) = APPENTI["u"], APPENTI["v"]
    faces += orient([(walls, [(au0, av0, -3.0), (au1, av0, -3.0), (au1, av1, -3.0), (au0, av1, -3.0)]),
                     (walls, [(au0, av0, -3.0), (au0, av1, -3.0), (au0, av1, APPENTI["bas"]), (au0, av0, APPENTI["haut"])]),
                     (walls, [(au1, av0, -3.0), (au1, av1, -3.0), (au1, av1, APPENTI["bas"]), (au1, av0, APPENTI["haut"])]),
                     (walls, [(au0, av1, -3.0), (au1, av1, -3.0), (au1, av1, APPENTI["bas"]), (au0, av1, APPENTI["bas"])]),
                     (tile, [(au0, av0, APPENTI["haut"]), (au1, av0, APPENTI["haut"]), (au1, av1, APPENTI["bas"]), (au0, av1, APPENTI["bas"])]),
                     (walls, [(au0, av0, -3.0), (au1, av0, -3.0), (au1, av0, APPENTI["haut"]), (au0, av0, APPENTI["haut"])])])
    # Clocher : fût crème, chaînes d'angle, abat-son, flèche d'ardoise
    c, (cu, cv) = CLOCHER["cote"] / 2, EGLISE["clocher"]
    base = sommet - CLOCHER["hauteur_fleche"]
    faces += box((cu - c, cu + c), (cv - c, cv + c), (-3.0, base), walls)
    top = [(cu - c - 0.15, cv - c - 0.15), (cu + c + 0.15, cv - c - 0.15), (cu + c + 0.15, cv + c + 0.15), (cu - c - 0.15, cv + c + 0.15)]
    pyramid = [(slate, [(u, v, base) for u, v in top[::-1]])]
    pyramid += [(slate, [(ua, va, base), (ub, vb, base), (cu, cv, sommet)]) for (ua, va), (ub, vb) in zip(top, top[1:] + top[:1])]
    faces += orient(pyramid)
    for su in (-1, 1):
        for sv in (-1, 1):  # chaînes d'angle
            faces += box((cu + su * c - 0.25, cu + su * c + 0.25), (cv + sv * c - 0.25, cv + sv * c + 0.25), (-3.0, base), stone)
        edge_u, edge_v = cu + su * c, cv + su * c  # abat-son sur chacune des quatre faces
        out = (lambda e: (e, e + 0.04)) if su > 0 else (lambda e: (e - 0.04, e))
        faces += box(out(edge_u), (cv - 0.45, cv + 0.45), (base - 2.2, base - 0.6), window)
        faces += box((cu - 0.45, cu + 0.45), out(edge_v), (base - 2.2, base - 0.6), window)
    # Façade ouest : chaînes d'angle, socle, croix, portail
    for v in (v0 + 0.35, v1 - 0.35):
        faces += box((-0.25, 0.0), (v - 0.35, v + 0.35), (-3.0, NEF["gouttiere"]), stone)
    faces += box((-0.06, 0.0), (v0, v1), (-3.0, 0.8), stone)
    faces += box((-0.2, 0.2), (-0.12, 0.12), (NEF["faitage"], NEF["faitage"] + 1.2), stone)
    faces += box((-0.2, 0.2), (-0.45, 0.45), (NEF["faitage"] + 0.6, NEF["faitage"] + 0.9), stone)
    faces += portal(0.0)
    for u in (3.0, 7.5):  # fenêtres hautes de la nef, de chaque côté
        for v in (v0, v1):
            faces += box((u - 0.45, u + 0.45), (v - (0.05 if v < 0 else 0.0), v + (0.05 if v > 0 else 0.0)), (2.0, 4.9), window)
    return faces


def to_world(point: tuple, origin: tuple, angle: float) -> tuple:
    """Repère local (u, v, z) vers Lambert 93 : x, y, z relatifs au sol de référence."""
    cos, sin = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    u, v, z = point
    return origin[0] + cos * u - sin * v, origin[1] + sin * u + cos * v, z


def footprint(step: float = 3.0) -> list:
    """Points (u, v) où mesurer le sol : tout le contour du repère."""
    us = [i * step for i in range(int(25 / step) + 1)]
    return [(u, v) for u in us for v in (-7.4, -3.6, 0.0, 3.6, 6.9)]


def create(tile_name: str, bounds: dict, offset: tuple, ground, collection):
    """Repères de la tuile en un seul objet Blender, ou None. ground(x, y) : altitude du sol en Lambert 93, NaN si inconnue."""
    import bpy
    import bmesh

    found = [r for r in REPERES if bounds["xmin"] <= r["origine"][0] < bounds["xmax"] and bounds["ymin"] <= r["origine"][1] < bounds["ymax"]]
    if not found:
        return None
    bm = bmesh.new()
    names = list(TEINTES)
    for repere in found:
        samples = [float(ground(*to_world((u, v, 0.0), repere["origine"], repere["angle"])[:2])) for u, v in footprint()]
        samples = [z for z in samples if not math.isnan(z)]
        high, low = max(samples), min(samples)  # sol de référence : le plus haut, les fondations descendent au plus bas
        sommet = repere["sommet_clocher"] - high
        for material, poly in church(sommet):
            verts = []
            for p in poly:
                x, y, z = to_world(p, repere["origine"], repere["angle"])
                z = max(z, low - high - FONDATIONS) + high  # un mur ne descend pas sous la fondation
                verts.append(bm.verts.new((x - offset[0], y - offset[1], z - offset[2])))
            try:
                face = bm.faces.new(verts)
            except ValueError:  # face dégénérée
                continue
            face.material_index = names.index(material)
    mesh = bpy.data.meshes.new(f"{tile_name}_Reperes")
    bm.to_mesh(mesh)
    bm.free()
    for name, color in TEINTES.items():
        material = bpy.data.materials.get(name)
        if material is None:
            material = bpy.data.materials.new(name)
            material.use_nodes = True
            bsdf = material.node_tree.nodes.get("Principled BSDF")
            bsdf.inputs["Base Color"].default_value = (*srgb_to_linear(color), 1.0)
            bsdf.inputs["Roughness"].default_value = 0.9
        mesh.materials.append(material)
    obj = bpy.data.objects.new(f"{tile_name}_Reperes", mesh)
    collection.objects.link(obj)
    return obj
