"""Génère l'intérieur des stations de métro (.glb) avec Blender.

    python tools/blender/stations.py [nom ...] [--data dossier] [--sans-osm]

Sortie : <data>/stations/<nom>.glb, à ses vraies coordonnées dans le repère du jeu (Lambert 93 moins
(842000, 6519500), altitude moins 160 m). Positions lues dans <data>/transports/reseau.json.
Une recette par station dans STATIONS ; l'origine de chaque valeur est dans docs/STATIONS.md.

Les volumes d'air sont des boîtes alignées sur la station : l'enveloppe est la limite entre l'air et la
matière, donc sans trou et tournée vers le joueur. Voûtes, marches et mobilier s'y ajoutent.
"""

import json
import math
import os
import sys
from collections import defaultdict

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")
ORIGIN = (842000.0, 6519500.0)  # comme City.ORIGIN dans jeu/city.gd
ALTITUDE = 160.0

# Gabarit de la rame de la ligne D, à respecter par le modèle de rame (sources dans docs/STATIONS.md)
RAME = dict(longueur=36.1, largeur=2.89, hauteur=3.45, plancher=1.10)
JEU_QUAI = 0.055  # entre la rame et le quai : voies à 1,70 m de l'axe, comme dans jeu/metro_line.gd

# Couleur linéaire, rugosité, lumière émise. Le métal reste non métallique : rien à refléter sous terre.
MATERIALS = {
    "Pierre": ((0.62, 0.55, 0.44), 0.75, 0),
    "Carrelage": ((0.23, 0.22, 0.21), 0.55, 0),
    "Dallage": ((0.50, 0.42, 0.31), 0.50, 0),
    "Panneau": ((0.46, 0.47, 0.48), 0.80, 0),
    "Beton": ((0.07, 0.068, 0.065), 0.95, 0),
    "Metal_sombre": ((0.022, 0.024, 0.028), 0.45, 0),
    "Metal_clair": ((0.42, 0.43, 0.45), 0.38, 0),
    "Bande": ((0.68, 0.67, 0.62), 0.80, 0),
    "Lumiere": ((1.0, 0.95, 0.85), 0.5, 2.5),
    "Verriere": ((0.70, 0.85, 1.0), 0.5, 1.2),
}
JOINTS = {"Pierre": (1.2, 0.6), "Carrelage": (0.4, 0.4), "Dallage": (0.6, 0.6)}  # taille des plaques, en m

STEP = 0.2  # contremarche d'escalier mécanique
RUN = 0.3464  # giron donnant une pente de 30°


class Model:
    """Polygones convexes rangés par (partie, matériau), repères et textes, sans dépendre de Blender."""

    def __init__(self):
        self.faces = defaultdict(list)
        self.markers = {}
        self.texts = []
        self.part = ""

    def face(self, points, material, outward):
        """outward : vecteur du côté visible."""
        a, b, c = points[:3]
        u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
        normal = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        if sum(n * o for n, o in zip(normal, outward)) < 0:
            points = points[::-1]
        self.faces[self.part, material].append([tuple(p) for p in points])

    def box(self, x0, x1, y0, y1, z0, z1, material):
        self.prism([(0, z0), (x1 - x0, z0), (x1 - x0, z1), (0, z1)], (x0, y0), (1, 0), 0, y1 - y0, material)

    def prism(self, profile, origin, direction, w0, w1, material, closed=True):
        """Profil (avancée, hauteur) extrudé sur sa gauche entre w0 et w1. Ouvert : seulement le dessus."""
        (dx, dy), (ox, oy) = direction, origin

        def at(point, w):
            return ox + dx * point[0] - dy * w, oy + dy * point[0] + dx * w, point[1]
        cs, cz = (sum(p[i] for p in profile) / len(profile) for i in (0, 1))
        for a, b in zip(profile, profile[1:] + profile[:1] if closed else profile[1:]):
            s, z = b[1] - a[1], a[0] - b[0]  # perpendiculaire à l'arête
            side = (a[0] - cs) * s + (a[1] - cz) * z if closed else (z or -s)
            s, z = (s, z) if side > 0 else (-s, -z)
            self.face([at(a, w0), at(b, w0), at(b, w1), at(a, w1)], material, (dx * s, dy * s, z))
        if closed:
            self.face([at(p, w0) for p in profile], material, (dy, -dx, 0))
            self.face([at(p, w1) for p in profile], material, (-dy, dx, 0))

    def stairs(self, origin, direction, width, z, count, rise, run, material, landing=0.0):
        """Monte depuis origin ; la dernière contremarche rejoint le niveau haut. landing : palier à mi-hauteur."""
        profile, s = [(0, z)], 0.0
        for i in range(count):
            profile.append((s, z + (i + 1) * rise))
            if i < count - 1:
                s += run + (landing if i == count // 2 - 1 else 0)
                profile.append((s, z + (i + 1) * rise))
        self.prism(profile, origin, direction, 0, width, material, closed=False)

    def ramp_wall(self, origin, direction, w0, w1, length, low, high, base, height, material, overhang=0.0):
        """Muret plein qui suit une pente, prolongé à plat de overhang à chaque bout."""
        pieces = [(0, length, low, high)]
        if overhang:
            pieces += [(-overhang, 0, low, low), (length, length + overhang, high, high)]
        for s0, s1, z0, z1 in pieces:
            self.prism([(s0, base), (s0, z0 + height), (s1, z1 + height), (s1, base)], origin, direction, w0, w1, material)

    def escalator(self, name, origin, direction, width, z, rise):
        """Marches de 1 m entre deux flancs. Immobile : les marches seront à animer dans le jeu."""
        count = round(rise / STEP)
        length = (count - 1) * RUN
        side = (width - 1.0) / 2
        dx, dy = direction
        self.stairs((origin[0] - dy * side, origin[1] + dx * side), direction, 1.0, z, count, rise / count, RUN, "Metal_clair")
        for w in (0, width - side):
            self.ramp_wall(origin, direction, w, w + side, length, z, z + rise, z, 0.95, "Metal_sombre", 0.6)
        for end, s, height in (("BAS", -0.8, z), ("HAUT", length + 0.8, z + rise)):
            self.marker(f"{name}_{end}", (origin[0] + dx * s - dy * width / 2, origin[1] + dy * s + dx * width / 2, height), direction)

    def vault(self, x0, x1, y0, y1, spring, rise, along, step, ends, segments=20):
        """Voûte en demi-ellipse vue de dessous, avec arcs et lisses métalliques. along : axe 0 (x) ou 1 (y).
        ends : matériau des deux murs de bout, ou None pour les laisser ouverts."""
        lo, hi, a0, a1 = (x0, x1, y0, y1) if along == 0 else (y0, y1, x0, x1)
        middle, half = (a0 + a1) / 2, (a1 - a0) / 2
        axis = (1, 0, 0) if along == 0 else (0, 1, 0)

        def point(angle, s, inset=0.0):
            across = middle - math.cos(angle) * (half - inset)
            z = spring + math.sin(angle) * (rise - inset)
            return (s, across, z) if along == 0 else (across, s, z)

        def inwards(angle):
            return tuple(b - a for a, b in zip(point(angle, 0), point(angle, 0, 1.0)))
        angles = [math.pi * i / segments for i in range(segments + 1)]
        count = max(1, round((hi - lo) / step))
        for a, b in zip(angles, angles[1:]):
            down = inwards((a + b) / 2)
            self.face([point(a, lo), point(a, hi), point(b, hi), point(b, lo)], "Panneau", down)
            for i in range(count + 1):
                s = min(max(lo + (hi - lo) * i / count, lo + 0.08), hi - 0.08)
                self.face([point(a, s - 0.08, 0.2), point(a, s + 0.08, 0.2), point(b, s + 0.08, 0.2), point(b, s - 0.08, 0.2)],
                          "Metal_sombre", down)
                for sign in (-1, 1):
                    edge = s + sign * 0.08
                    self.face([point(a, edge), point(b, edge), point(b, edge, 0.2), point(a, edge, 0.2)],
                              "Metal_sombre", [sign * v for v in axis])
        for a in angles[2:-2:2]:
            self.face([point(a - 0.012, lo, 0.1), point(a - 0.012, hi, 0.1), point(a + 0.012, hi, 0.1), point(a + 0.012, lo, 0.1)],
                      "Metal_sombre", inwards(a))
        for s, sign, material in ((lo, 1, ends[0]), (hi, -1, ends[1])):
            if material:
                self.face([point(a, s) for a in angles], material, [sign * v for v in axis])

    def spandrel(self, x, y0, y1, spring, rise, material, outward, segments=20):
        """Mur au-dessus d'une voûte, là où elle débouche dans un volume carré."""
        middle, half, top = (y0 + y1) / 2, (y1 - y0) / 2, spring + rise
        curve = [(middle - math.cos(math.pi * i / segments) * half, spring + math.sin(math.pi * i / segments) * rise)
                 for i in range(segments + 1)]
        for (ya, za), (yb, zb) in zip(curve, curve[1:]):
            # Près du sommet, un des deux bords est nul : il reste un triangle
            points = [(x, ya, za), (x, yb, zb)] + [(x, y, top) for y, z in ((yb, zb), (ya, za)) if top - z > 1e-6]
            self.face(points, material, outward)

    def marker(self, name, position, direction=(0, 1), **extras):
        """Objet vide dont le -Z de Godot regarde vers direction."""
        if name in self.markers:
            raise ValueError(f"Repère en double : {name}")
        self.markers[name] = (tuple(position), tuple(direction), extras)

    def sign(self, text, position, outward, size=0.3):
        """Texte clair sur un caisson sombre centré sur position."""
        x, y, z = position
        half = 0.32 * size * len(text) + 0.2
        along = (half, 0.04) if outward[1] else (0.04, half)
        self.box(x - along[0], x + along[0], y - along[1], y + along[1], z - 0.75 * size, z + 0.75 * size, "Metal_sombre")
        self.texts.append((self.part, text, (x + outward[0] * 0.05, y + outward[1] * 0.05, z), outward, size))

    def carve(self, airs, solids=(), openings=()):
        """Faces entre l'air et la matière. airs : (x0, x1, y0, y1, z0, z1, partie, sol, mur, plafond ou None).
        openings : (axe, valeur, limites sur les deux autres axes), parois laissées ouvertes."""
        others = [[a for a in range(3) if a != axis] for axis in range(3)]
        cuts = [set() for _ in range(3)]
        for box in [*airs, *solids]:
            for axis in range(3):
                cuts[axis] |= {round(box[2 * axis], 4), round(box[2 * axis + 1], 4)}
        for axis, value, *limits in openings:
            cuts[axis].add(round(value, 4))
            for i, other in enumerate(others[axis]):
                cuts[other] |= {round(v, 4) for v in limits[2 * i:2 * i + 2]}
        cuts = [sorted(c) for c in cuts]
        owner = {}  # case d'air: boîte qui donne ses matériaux
        for box in [*airs, *solids]:
            spans = [range(cuts[a].index(round(box[2 * a], 4)), cuts[a].index(round(box[2 * a + 1], 4))) for a in range(3)]
            for cell in ((i, j, k) for i in spans[0] for j in spans[1] for k in spans[2]):
                if len(box) > 6:
                    owner[cell] = box
                else:
                    owner.pop(cell, None)
        sides = defaultdict(set)  # (axe, indice du plan, sens, partie, matériau): cases
        for cell, box in owner.items():
            for axis in range(3):
                for sign in (-1, 1):
                    if tuple(c + sign * (a == axis) for a, c in enumerate(cell)) in owner:
                        continue
                    material = box[8] if axis < 2 else box[7] if sign < 0 else box[9]
                    plane = cell[axis] + (sign > 0)
                    u, v = others[axis]
                    cu, cv = ((cuts[a][cell[a]] + cuts[a][cell[a] + 1]) / 2 for a in (u, v))
                    is_open = any(o[0] == axis and abs(o[1] - cuts[axis][plane]) < 1e-3 and o[2] < cu < o[3] and o[4] < cv < o[5]
                                  for o in openings)
                    if material and not is_open:
                        sides[axis, plane, -sign, box[6], material].add((cell[u], cell[v]))
        for (axis, plane, sign, part, material), cells in sides.items():
            self.part = part
            u, v = others[axis]
            while cells:  # réunit les cases voisines en grands rectangles
                i0, j0 = min(cells)
                i1, j1 = i0, j0
                while (i1 + 1, j0) in cells:
                    i1 += 1
                while all((i, j1 + 1) in cells for i in range(i0, i1 + 1)):
                    j1 += 1
                cells -= {(i, j) for i in range(i0, i1 + 1) for j in range(j0, j1 + 1)}
                points = []
                for i, j in ((i0, j0), (i1 + 1, j0), (i1 + 1, j1 + 1), (i0, j1 + 1)):
                    point = [0, 0, 0]
                    point[axis], point[u], point[v] = cuts[axis][plane], cuts[u][i], cuts[v][j]
                    points.append(point)
                self.face(points, material, [sign * (a == axis) for a in range(3)])

    def triangles(self):
        return [(face[0], face[i], face[i + 1]) for faces in self.faces.values() for face in faces for i in range(1, len(face) - 1)]


# ------------------------------------------------------------------------------ éléments communs

def track(m, x0, x1, axis_y, rail):
    """Voie sur pneus : pistes de roulement, rails de sécurité et barres de guidage. rail : dessus des pistes."""
    guide = RAME["largeur"] / 2 - 0.1
    for side in (-1, 1):
        for offset, width, height, material in ((0.98, 0.26, 0.0, "Metal_clair"), (1.435 / 2, 0.07, -0.02, "Metal_clair"),
                                                (guide, 0.10, 0.18, "Metal_sombre")):
            y = axis_y + side * offset
            m.box(x0, x1, y - width / 2, y + width / 2, rail - 0.4, rail + height, material)


def bench(m, x, y, z, facing):
    for i in range(4):
        x0 = x + 0.6 * i
        m.box(x0, x0 + 0.5, *sorted((y, y + facing * 0.45)), z + 0.42, z + 0.47, "Metal_clair")
        m.box(x0, x0 + 0.5, *sorted((y, y + facing * 0.05)), z + 0.47, z + 0.95, "Metal_clair")
    m.box(x, x + 2.3, *sorted((y, y + facing * 0.3)), z + 0.32, z + 0.42, "Metal_sombre")


def gates(m, axis, at, lo, hi, z, passages):
    """Ligne de contrôle laissée ouverte, en travers de l'axe donné ; passages d'au moins 0,9 m."""
    cabinet = min(0.3, (hi - lo - 0.95 * passages) / (passages + 1))
    passage = (hi - lo - cabinet * (passages + 1)) / passages
    for i in range(passages + 1):
        a = lo + i * (passage + cabinet)
        spans = (at - 0.7, at + 0.7, a, a + cabinet) if axis == 0 else (a, a + cabinet, at - 0.7, at + 0.7)
        m.box(*spans, z, z + 1.0, "Metal_clair")


# ------------------------------------------------------------------------------ recettes

def plan_vieux_lyon(m, r, quais, acces):
    """Repère : x vers Bellecour le long des quais, y vers le nord, z = altitude - 160.
    L'origine est au bout est des quais, là où la donnée officielle place les deux arrêts."""
    street = r["altitude_rue"] - ALTITUDE
    mezzanine = street - r["rue_mezzanine"]
    quay = mezzanine - r["mezzanine_quai"]
    rail = quay - RAME["plancher"]
    bed = rail - 0.35
    edge = r["entre_bords"] / 2  # bord de quai
    wall = edge + r["largeur_quai"]
    west = -r["longueur_quai"]
    spring, rise = quay + 3.4, 4.2
    ceiling = spring + rise  # aussi le plafond de la mezzanine
    balcony = 10.5  # la mezzanine domine les voies à partir d'ici
    east = balcony + 9.5
    top = -42.0  # haut des grands escaliers mécaniques
    bottom = top + (round(r["rue_mezzanine"] / STEP) - 1) * RUN
    hall, nave = street + 3.4, street + 6.5
    south, parapet, north = -26.0, -20.0, -13.0  # les grands escaliers mécaniques, puis le couloir d'entrée
    main, carries, tramassac, mourguet = (acces[n] for n in ("DOYENNE", "CARRIES", "TRAMASSAC", "MOURGUET"))
    lift_x, lift_y = r["ascenseur"]
    back, front = tramassac[1] - 1.5, tramassac[1] + 1.5  # couloir des accès sud
    stone = ("Dallage", "Pierre", "Panneau")
    platform = ("Carrelage", "Pierre", "Panneau")
    dark = ("Beton", "Beton", "Metal_sombre")

    m.carve([
        (west, 0, -wall, wall, quay, spring, "Quais", "Carrelage", "Pierre", None),
        (0, balcony, -wall, wall, quay, ceiling, "Quais", *platform),
        (west, balcony, -edge, edge, bed, quay, "Quais", *dark),
        (west - 16, west, -edge - 0.3, edge + 0.3, bed, quay + 3.2, "Quais", *dark),
        (balcony, east + 8, -edge, edge, bed, quay + 4.2, "Quais", *dark),
        (lift_x - 2, lift_x + 2, lift_y + 1.1, -wall, quay, quay + 2.8, "Quais", *platform),
        (lift_x - 2, lift_x + 2, wall, wall + 4, quay, quay + 2.8, "Quais", *platform),
        (balcony, east, south, wall, mezzanine, ceiling, "Mezzanine", "Dallage", "Pierre", None),
        (-4, balcony, south, parapet, mezzanine, ceiling, "Mezzanine", *stone),
        (-14, -4, south, parapet, mezzanine, mezzanine + 8, "Mezzanine", *stone),
        (top, -14, south, parapet, mezzanine, nave, "Hall", "Beton", "Pierre", "Verriere"),
        (top, main[0], parapet, north, street, hall, "Hall", *stone),
        (top - 14, top, south, north, street, hall, "Hall", *stone),
        (carries[0] - 1.5, carries[0] + 1.5, north, carries[1], street, carries[2] + 2.8, "Hall", *stone),
        (top - 14, top - 10, back, south, street, hall, "Hall", *stone),
        (tramassac[0], top - 14, back, front, street, tramassac[2] + 2.8, "Hall", *stone),
        (top - 10, mourguet[0] + 1.5, back, front, street, mourguet[2] + 2.8, "Hall", *stone),
        (mourguet[0] - 1.5, mourguet[0] + 1.5, mourguet[1], back, street, mourguet[2] + 2.8, "Hall", *stone),
        (top - 18, top - 14, -24, -20.5, street, street + 2.8, "Hall", *stone),  # amorce vers les funiculaires
    ], solids=[
        (lift_x - 1.2, lift_x + 1.2, lift_y - 1.1, lift_y + 1.1, street, hall),
    ], openings=[
        (0, 0, -wall, wall, spring, ceiling),  # fermé plus bas par le mur qui suit la voûte
        (0, main[0], main[1] - 2, main[1] + 2, street, street + 2.8),
        (1, carries[1], carries[0] - 1.5, carries[0] + 1.5, carries[2], carries[2] + 2.8),
        (0, tramassac[0], back, front, tramassac[2], tramassac[2] + 2.8),
        (1, mourguet[1], mourguet[0] - 1.5, mourguet[0] + 1.5, mourguet[2], mourguet[2] + 2.8),
    ])

    # --- Quais, voies et voûte
    m.part = "Quais"
    m.vault(west, 0, -wall, wall, spring, rise, 0, 3.0, ("Metal_sombre", None))
    m.spandrel(0, -wall, wall, spring, rise, "Metal_sombre", (1, 0, 0))
    axis = edge - JEU_QUAI - RAME["largeur"] / 2
    for side, (ident, toward) in zip((-1, 1), quais):
        def across(a, b):  # du bord de quai vers le mur
            return sorted((side * (edge + a), side * (edge + b)))
        depth = wall - edge
        track(m, west - 16, east + 8, side * axis, rail)
        for a, b in ((0, 0.12), (0.6, 1.0)):  # nez de quai, bande d'éveil
            y0, y1 = across(a, b)
            m.face([(west, y0, quay + 0.01), (0, y0, quay + 0.01), (0, y1, quay + 0.01), (west, y1, quay + 0.01)], "Bande", (0, 0, 1))
        m.box(west + 2, -1, *across(1.36, 1.64), quay + 3.5, quay + 3.75, "Metal_sombre")
        m.box(west + 2, -1, *across(1.41, 1.59), quay + 3.46, quay + 3.5, "Lumiere")
        for i in range(int(-west / 6)):
            m.box(west + 2.98 + 6 * i, west + 3.02 + 6 * i, *across(1.48, 1.52), quay + 3.75, quay + 6.5, "Metal_sombre")
        m.box(west, 0, *across(depth - 0.15, depth), spring - 0.15, spring + 0.1, "Metal_sombre")
        for x in (-16, -32, -68):
            bench(m, x, side * (wall - 0.1), quay, -side)
            m.box(x + 3, x + 3.4, *across(depth - 0.45, depth - 0.05), quay, quay + 0.9, "Metal_clair")
        for x in (-12, -40, -62, west + 4):
            m.sign("Vieux Lyon", (x, side * (wall - 0.06), quay + 2.3), (0, -side), 0.34)
        m.box(west, west + 0.06, *across(1.6, 2.6), quay, quay + 2.1, "Metal_sombre")  # local technique

        # Escalier fixe côté voie, escalier mécanique côté mur
        height = r["mezzanine_quai"]
        steps = round(height / 0.16)
        length = (steps - 1) * 0.3 + 1.2
        foot = balcony - length
        m.stairs((foot, across(0.2, 2.2)[0]), (1, 0), 2.0, quay, steps, height / steps, 0.3, "Dallage", landing=1.2)
        m.ramp_wall((foot, 0), (1, 0), *across(0, 0.2), length, quay, mezzanine, quay - 0.2, 1.1, "Pierre")
        y0, y1 = across(2.2, depth)
        summit = balcony - 0.9
        m.escalator(f"ESCALATOR_{ident}", (summit - (round(height / STEP) - 1) * RUN, y0), (1, 0), y1 - y0, quay, height)
        m.box(summit, balcony, y0, y1, quay, mezzanine, "Dallage")
        m.sign("Sortie", (foot - 2, side * (edge + 2), quay + 2.9), (-1, 0), 0.26)

        # Repères de jeu. RAME : milieu de la rame à l'arrêt, au niveau de roulement, tourné dans le sens de marche
        for end, x in (("OUEST", west), ("EST", 0.0)):
            m.marker(f"QUAI_{ident}_{end}", (x, side * edge, quay), (0, -side), arret=ident, vers=toward)
        m.marker(f"RAME_{ident}", (west / 2, side * axis, rail), (side, 0), arret=ident, vers=toward, **RAME)
        m.marker(f"APPARITION_QUAI_{ident}", (west / 2 + 8, side * (edge + 2), quay), (0, -side))
    m.box(lift_x - 1.1, lift_x + 1.1, lift_y + 1.1, lift_y + 1.16, quay, quay + 2.2, "Metal_sombre")
    m.box(lift_x - 1.1, lift_x + 1.1, wall + 3.94, wall + 4, quay, quay + 2.2, "Metal_sombre")
    m.marker("ASCENSEUR_1_QUAI", (lift_x, lift_y + 2.2, quay), (0, 1))
    m.marker("ASCENSEUR_2_QUAI", (lift_x, wall + 2.9, quay), (0, -1))
    m.marker("TUNNEL_OUEST", (west - 16, 0, rail), (-1, 0))
    m.marker("TUNNEL_EST", (east + 8, 0, rail), (1, 0))

    # --- Mezzanine
    m.part = "Mezzanine"
    m.vault(balcony, east, south, wall, ceiling, 2.0, 1, 3.0, ("Pierre", "Pierre"))
    for z in (0.15, 0.45, 0.75, 1.05):  # garde-corps au-dessus des voies
        m.box(balcony, balcony + 0.06, -edge, edge, mezzanine + z, mezzanine + z + 0.06, "Metal_clair")
    m.box(balcony - 0.02, balcony + 0.1, -edge, edge, mezzanine, mezzanine + 0.12, "Metal_sombre")
    m.box(east - 0.08, east, -25, -21, mezzanine + 0.7, mezzanine + 2.3, "Panneau")  # œuvre : emplacement neutre
    m.marker("OEUVRE_1", (east - 0.08, -23, mezzanine + 1.5), (-1, 0))
    m.sign("Vieux Lyon", (east - 0.06, 0, mezzanine + 1.9), (-1, 0), 0.5)
    m.sign("Sortie", (4, -23, mezzanine + 2.5), (1, 0), 0.26)
    m.marker("APPARITION_MEZZANINE", (balcony + 4, -10, mezzanine), (0, 1))
    for y0, y1 in ((parapet - 0.1, parapet), (south, south + 0.1)):
        m.box(-4, balcony, y0, y1, ceiling - 0.25, ceiling - 0.1, "Lumiere")
    m.box(balcony, balcony + 0.1, parapet, -wall, ceiling - 0.25, ceiling - 0.1, "Lumiere")
    m.box(east - 0.1, east, south, wall, ceiling - 0.25, ceiling - 0.1, "Lumiere")

    # --- Grands escaliers mécaniques et nef. Décrits depuis le bas : ils montent vers l'ouest
    m.part = "Hall"
    count, unit = r["grands_escalators"], 1.6
    margin = (parapet - south - count * unit) / 2
    for i in range(count):
        m.escalator(f"GRAND_ESCALATOR_{i + 1}", (bottom, south + margin + (i + 1) * unit), (-1, 0), unit, mezzanine, r["rue_mezzanine"])
    for y0, y1 in ((south, south + margin), (parapet - margin, parapet)):
        m.ramp_wall((bottom, 0), (-1, 0), -y1, -y0, bottom - top, mezzanine, street, mezzanine, 0.95, "Metal_clair", 0.6)
    m.box(top, main[0], parapet, parapet + 0.2, street, street + 1.1, "Pierre")
    for i in range(7):
        x = top + 4.4 * i
        m.box(x, x + 0.4, parapet, parapet + 0.4, street + 1.1, hall, "Pierre")
        m.box(x, x + 0.16, south, parapet, nave - 0.35, nave - 0.02, "Metal_sombre")

    # --- Niveau de la rue
    gates(m, 0, -24.0, parapet + 0.2, north, street, 5)
    gates(m, 1, -8.5, carries[0] - 1.5, carries[0] + 1.5, street, 2)
    gates(m, 1, south - 3, top - 14, top - 10, street, 3)
    for x in (-20, -18.6):  # distributeurs sans marque
        m.box(x, x + 0.9, north - 0.6, north, street, street + 1.9, "Metal_sombre")
        m.box(x + 0.2, x + 0.7, north - 0.62, north - 0.6, street + 1.2, street + 1.6, "Lumiere")
    m.sign("Métro D", (-26, -16.4, street + 2.8), (1, 0), 0.26)
    m.sign("Sortie", (-22, -16.4, street + 2.8), (-1, 0), 0.26)
    m.sign("Funiculaires", (top - 13.94, -22.25, street + 3.08), (1, 0), 0.24)
    m.box(top - 18, top - 17.94, -23.4, -21.1, street, street + 2.3, "Metal_sombre")
    m.marker("CORRESPONDANCE_FUNICULAIRES", (top - 17, -22.25, street), (-1, 0))
    for y in (-18, -14.8):
        m.box(top, main[0] - 1, y - 0.1, y + 0.1, hall - 0.06, hall, "Lumiere")
    m.box(top - 12, top - 2, -23, -22.8, hall - 0.06, hall, "Lumiere")
    m.box(top - 12.1, top - 11.9, back + 1, south, hall - 0.06, hall, "Lumiere")
    m.box(top - 9, mourguet[0], tramassac[1] - 0.1, tramassac[1] + 0.1, mourguet[2] + 2.74, mourguet[2] + 2.8, "Lumiere")
    m.box(carries[0] - 0.1, carries[0] + 0.1, north + 1, 0, carries[2] + 2.74, carries[2] + 2.8, "Lumiere")
    m.box(lift_x - 0.9, lift_x + 0.9, lift_y + 1.1, lift_y + 1.16, street, street + 2.2, "Metal_sombre")
    m.marker("ASCENSEUR_1_RUE", (lift_x, lift_y + 2.2, street), (0, 1))

    # --- Accès : marches jusqu'au niveau de la rue, puis palier d'un mètre
    for name, direction in (("CARRIES", (0, 1)), ("TRAMASSAC", (-1, 0)), ("MOURGUET", (0, -1))):
        (x, y, z), (dx, dy) = acces[name], direction
        steps = math.ceil((z - street) / 0.165)
        going = (steps - 1) * 0.3
        side = (x + dy * 1.5, y - dx * 1.5)  # l'extrusion part vers la gauche
        m.stairs((side[0] - dx * (going + 1), side[1] - dy * (going + 1)), direction, 3.0, street, steps, (z - street) / steps, 0.3, "Dallage")
        m.prism([(-1.0, z), (0, z)], side, direction, 0, 3.0, "Dallage", closed=False)
        m.marker(f"ACCES_{name}", (x, y, z), direction)
        m.sign("Métro", (x - dx * 0.3, y - dy * 0.3, z + 2.55), direction, 0.26)
    m.marker("ACCES_DOYENNE", main, (1, 0))
    m.sign("Métro", (main[0] - 0.3, main[1], street + 3.1), (1, 0), 0.3)
    m.marker("APPARITION_RUE", (main[0] - 1.5, main[1], street), (-1, 0))

    # --- Lampes ponctuelles proposées, sans ombres : position et portée
    lamps = [(x, 0, quay + 5.2, 13) for x in range(int(west) + 6, 0, 13)] + [(5, 0, ceiling - 1, 12)]
    lamps += [(balcony + 4.7, y, ceiling + 0.6, 11) for y in (-22, -11, 0)] + [(3, -23, mezzanine + 2.4, 9)]
    lamps += [(x, -23, mezzanine + (bottom - x) * STEP / RUN + 4.5, 11) for x in (-8, -18, -28, -38)]
    lamps += [(x, -16.4, hall - 0.5, 10) for x in (-15, -26, -37, -47)] + [(top - 10, -22, hall - 0.5, 9)]
    lamps += [(carries[0], -4, hall - 0.6, 9), (top - 12, -33, hall - 0.5, 9), (-42, -36, hall - 0.2, 9)]
    lamps += [(lift_x, side * (wall + 2), quay + 2.3, 6) for side in (-1, 1)]
    for i, (x, y, z, reach) in enumerate(lamps):
        m.marker(f"LUMIERE_{i + 1:02d}", (x, y, z), portee=reach)


# osm : valeurs issues d'OpenStreetMap (ODbL), gardées à part ; --sans-osm les remplace par repli (estimé).
STATIONS = {
    "vieux_lyon": dict(
        ligne="D", plan=plan_vieux_lyon,
        quais=[("33265", "Vaise"), ("33264", "Venissieux")],  # au sud, puis au nord
        acces=["DOYENNE", "CARRIES", "TRAMASSAC", "MOURGUET"],  # ordre de reseau.json
        altitude_acces=[169.0, 169.6, 171.9, 171.0],  # MNT LiDAR HD (IGN)
        altitude_rue=169.0, rue_mezzanine=21.0, grands_escalators=3,
        mezzanine_quai=4.8,  # déduit : quais à près de 30 m sous les funiculaires
        entre_bords=6.4, largeur_quai=4.0,  # estimés, comme les stations simplifiées du jeu
        osm=dict(longueur_quai=90.0, ascenseur=(-50.6, -18.6)),
        repli=dict(longueur_quai=80.0, ascenseur=(-48.0, -18.6)),
    ),
}


def frame(recipe, network):
    """Retourne (origine, direction est, passage de Lambert 93 au repère de la station)."""
    stops = [network["arrets"][ident] for ident, _ in recipe["quais"]]
    x, y = (sum(s[k] for s in stops) / len(stops) for k in "xy")
    trace = network["lignes"][recipe["ligne"]]["sens"]["Aller"]["trace"]

    def distance(segment):
        (ax, ay), (bx, by) = segment
        t = ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / math.dist(*segment) ** 2
        t = min(max(t, 0), 1)
        return math.dist((x, y), (ax + t * (bx - ax), ay + t * (by - ay)))
    west, east = sorted(min(zip(trace, trace[1:]), key=distance))
    dx, dy = ((b - a) / math.dist(west, east) for a, b in zip(west, east))
    return (x, y), (dx, dy), lambda px, py: ((px - x) * dx + (py - y) * dy, (py - y) * dx - (px - x) * dy)


def build(recipe, network, use_osm=True):
    """Retourne (modèle, origine Lambert 93, direction de l'axe x)."""
    origin, direction, local = frame(recipe, network)
    points = network["arrets"][recipe["quais"][0][0]]["acces"]
    entrances = {name: (*local(*point), z - ALTITUDE) for name, point, z in zip(recipe["acces"], points, recipe["altitude_acces"])}
    model = Model()
    recipe["plan"](model, {**recipe, **recipe["osm" if use_osm else "repli"]}, recipe["quais"], entrances)
    return model, origin, direction


# ------------------------------------------------------------------------------ export

def joints_image(name, color):
    """Quatre plaques sur quatre, joints sombres et légères différences de teinte. Texture calculée, donc libre."""
    import bpy
    import numpy as np

    size, tiles = 256, 4
    cell = size // tiles
    shade = np.random.default_rng(1).uniform(0.9, 1.04, (tiles, tiles)).repeat(cell, 0).repeat(cell, 1)
    line = np.isin(np.arange(size) % cell, (0, cell - 1))
    shade = np.where(line[:, None] | line[None, :], 0.5, shade)
    pixels = np.ones((size, size, 4), np.float32)
    pixels[..., :3] = (shade[..., None] * np.array(color)) ** (1 / 2.2)  # l'image est en sRGB, MATERIALS en linéaire
    image = bpy.data.images.new(name, size, size)
    image.pixels.foreach_set(pixels.ravel())
    image.pack()
    return image


def make_material(name):
    import bpy

    color, roughness, glow = MATERIALS[name]
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.use_backface_culling = True
    nodes = material.node_tree.nodes
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (*color, 1)
    shader.inputs["Roughness"].default_value = roughness
    if glow:
        shader.inputs["Emission Color"].default_value = (*color, 1)
        shader.inputs["Emission Strength"].default_value = glow
    if name in JOINTS:
        texture = nodes.new("ShaderNodeTexImage")
        texture.image = joints_image(name, color)
        material.node_tree.links.new(texture.outputs["Color"], shader.inputs["Base Color"])
    return material


def uv_of(face, material):
    """Plaques à l'échelle, posées selon l'orientation de la face."""
    width, height = (4 * v for v in JOINTS.get(material, (1, 1)))
    a, b, c = face[:3]
    u, v = [b[i] - a[i] for i in range(3)], [c[i] - a[i] for i in range(3)]
    normal = [abs(u[1] * v[2] - u[2] * v[1]), abs(u[2] * v[0] - u[0] * v[2]), abs(u[0] * v[1] - u[1] * v[0])]
    across, up = ((1, 2), (0, 2), (0, 1))[normal.index(max(normal))]
    return [(p[across] / width, p[up] / height) for p in face]


def add_texts(part, texts, material, root):
    import bpy

    objects = []
    for _, text, position, outward, size in texts:
        curve = bpy.data.curves.new(text, "FONT")
        curve.body, curve.size, curve.align_x, curve.align_y, curve.resolution_u = text, size, "CENTER", "CENTER", 3
        obj = bpy.data.objects.new(text, curve)
        obj.location = position
        obj.rotation_euler = (math.pi / 2, 0, math.atan2(outward[1], outward[0]) + math.pi / 2)
        bpy.context.scene.collection.objects.link(obj)
        objects.append(obj)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.convert(target="MESH")
    bpy.ops.object.join()
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    signs = bpy.context.view_layer.objects.active
    signs.name = f"Textes_{part}"
    signs.data.materials.clear()
    signs.data.materials.append(material)
    signs.parent = root


def export(name, model, origin, direction, folder):
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    collection = bpy.context.scene.collection

    def empty(label, position, angle, parent=None, extras=None):
        obj = bpy.data.objects.new(label, None)
        obj.location = position
        obj.rotation_euler[2] = angle
        obj.parent = parent
        for key, value in (extras or {}).items():
            obj[key] = value
        collection.objects.link(obj)
        return obj
    root = empty(f"STATION_{name}", (origin[0] - ORIGIN[0], origin[1] - ORIGIN[1], 0), math.atan2(direction[1], direction[0]))
    materials = {material: make_material(material) for material in MATERIALS}
    for part in sorted({part for part, _ in model.faces}):
        mesh = bpy.data.meshes.new(part)
        vertices, polygons, slots, uvs = [], [], [], []
        for (owner, material), faces in model.faces.items():
            if owner != part:
                continue
            mesh.materials.append(materials[material])
            for face in faces:
                polygons.append(range(len(vertices), len(vertices) + len(face)))
                vertices.extend(face)
                slots.append(len(mesh.materials) - 1)
                uvs.extend(c for uv in uv_of(face, material) for c in uv)
        mesh.from_pydata(vertices, [], polygons)
        mesh.polygons.foreach_set("material_index", slots)
        mesh.uv_layers.new(name="UVMap").data.foreach_set("uv", uvs)
        obj = bpy.data.objects.new(part, mesh)
        obj.parent = root
        collection.objects.link(obj)
        texts = [t for t in model.texts if t[0] == part]
        if texts:
            add_texts(part, texts, materials["Bande"], root)
    for label, (position, heading, extras) in model.markers.items():
        # Le +Y de Blender devient le -Z de Godot
        empty(label, position, math.atan2(heading[1], heading[0]) - math.pi / 2, root, extras)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_yup=True, export_animations=False, export_extras=True)
    meshes = [o.data for o in bpy.data.objects if o.type == "MESH"]
    print(f"{name} : {sum(len(p.vertices) - 2 for mesh in meshes for p in mesh.polygons)} triangles, {len(materials)} matériaux, "
          f"{sum(len(mesh.materials) for mesh in meshes)} surfaces, {len(model.markers)} repères, {os.path.getsize(path) / 1e3:.0f} ko")


def main(arguments):
    data = os.path.join(ROOT, "data")
    if "--data" in arguments:
        at = arguments.index("--data")
        data = arguments[at + 1]
        arguments = arguments[:at] + arguments[at + 2:]
    with open(os.path.join(data, "transports", "reseau.json"), encoding="utf-8") as f:
        network = json.load(f)
    for name in [a for a in arguments if not a.startswith("--")] or list(STATIONS):
        export(name, *build(STATIONS[name], network, "--sans-osm" not in arguments), os.path.join(data, "stations"))


if __name__ == "__main__":
    main(sys.argv[1:])
