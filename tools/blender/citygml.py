"""Lecture des maquettes 3D texturées de la Métropole de Lyon (CityGML dans un .zip, en CC46)."""
import posixpath
import xml.etree.ElementTree as ET
import zipfile

import numpy as np

from projection import cc46_to_lambert93

GML = "{http://www.opengis.net/gml}"
SURFACE_TYPES = ("WallSurface", "RoofSurface", "GroundSurface", "ClosureSurface", "OuterCeilingSurface", "OuterFloorSurface")
IGNORED_SURFACES = ("GroundSurface",)


class CityObject:
    """Un bâtiment ou un pont : liste de (image ou None, [anneaux xyz], [anneaux uv] ou None, type)."""

    def __init__(self, source: str, polygons):
        self.source = source
        self.polygons = polygons
        points = np.concatenate([rings[0] for _, rings, _, _ in polygons])
        self.min, self.max = points.min(axis=0), points.max(axis=0)
        self.center = (self.min + self.max) / 2


def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _ring_points(ring):
    pos_list = ring.find(f"{GML}posList")
    if pos_list is not None:
        values = pos_list.text.split()
    else:
        values = " ".join(pos.text for pos in ring.iter(f"{GML}pos")).split()
    return np.array(values, dtype=np.float64).reshape(-1, 3)


def _polygons(element, kind="", found=None):
    """Parcourt un objet en retenant le type de surface (mur, toit, sol) de chaque polygone."""
    found = [] if found is None else found
    name = _local(element.tag)
    if name in SURFACE_TYPES:  # pas « lod2MultiSurface », qui se trouve entre le mur et son polygone
        kind = name
    if name == "Polygon":
        if kind not in IGNORED_SURFACES:
            found.append((element, kind))
        return found
    for child in element:
        _polygons(child, kind, found)
    return found


def _touches(polygons, extent) -> bool:
    points = np.concatenate([rings[0][1] for rings, _ in polygons])
    x, y = cc46_to_lambert93(points[:, 0], points[:, 1])
    return x.max() >= extent[0] and x.min() < extent[2] and y.max() >= extent[1] and y.min() < extent[3]


def read_gml(archive: zipfile.ZipFile, gml_name: str, extent=None):
    """
    Retourne les CityObject d'un fichier, en Lambert 93. Les images sont des chemins dans l'archive.
    extent (xmin, ymin, xmax, ymax) : ignore les objets entièrement dehors, pour économiser la mémoire.
    """
    names = {n.lower(): n for n in archive.namelist()}
    folder = posixpath.dirname(gml_name)
    uv_of, image_of = {}, {}
    members = []
    with archive.open(gml_name) as stream:
        for _, element in ET.iterparse(stream):
            tag = _local(element.tag)  # les fichiers mêlent CityGML 1.0 et 2.0
            if tag == "ParameterizedTexture":
                app = element.tag[: -len(tag)]
                uri = element.findtext(f"{app}imageURI", "").strip().replace("\\", "/")
                image = names.get(posixpath.join(folder, uri).lower())
                for coords in element.iter(f"{app}textureCoordinates"):
                    ring = coords.get("ring", "").lstrip("#")
                    try:
                        uv_of[ring] = np.array(coords.text.split(), dtype=np.float64).reshape(-1, 2)
                    except ValueError:  # valeurs « -1.#IND00 » dans certains fichiers : face laissée sans photo
                        continue
                    image_of[ring] = image
                element.clear()
            elif tag == "cityObjectMember":
                polygons = []
                for polygon, kind in _polygons(element):
                    rings = [(r.get(f"{GML}id"), _ring_points(r)) for r in polygon.iter(f"{GML}LinearRing")]
                    if rings and len(rings[0][1]) >= 4:
                        polygons.append((rings, kind))
                if polygons and (extent is None or _touches(polygons, extent)):
                    members.append(polygons)
                element.clear()

    objects = []
    for member in members:
        converted = []
        for rings, kind in member:
            ids = [ring_id for ring_id, _ in rings]
            points = []
            for _, ring in rings:
                x, y = cc46_to_lambert93(ring[:, 0], ring[:, 1])
                points.append(np.column_stack([x, y, ring[:, 2]])[:-1])  # dernier point = premier
            uvs = [uv_of.get(i) for i in ids]
            textured = all(uv is not None and len(uv) == len(p) + 1 for uv, p in zip(uvs, points))
            image = image_of.get(ids[0]) if textured else None
            converted.append((image, points, [uv[:-1] for uv in uvs] if image else None, kind))
        objects.append(CityObject(gml_name, converted))
    return objects


def load_archive(path: str, extent=None):
    """Retourne (bâtiments, monuments, ponts) d'une archive d'arrondissement."""
    buildings, monuments, bridges = [], [], []
    with zipfile.ZipFile(path) as archive:
        for name in archive.namelist():
            upper = name.upper()
            if not upper.endswith(".GML") or "_TIN_" in upper or "_EAU_" in upper:
                continue
            if "PONT" in upper:
                target = bridges
            elif "REMARQUABLE" in upper:
                target = monuments
            elif "_BATI_" in upper:
                target = buildings
            else:
                continue
            target.extend(read_gml(archive, name, extent))
    return buildings, monuments, bridges
