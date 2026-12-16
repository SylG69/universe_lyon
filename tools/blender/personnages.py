"""Génère les personnages habillés et articulés (.glb) à partir des données MakeHuman (CC0).

    python tools/blender/personnages.py --telecharger    # la première fois (270 Mo)
    python tools/blender/personnages.py [nom ...]

Sortie : data/personnages/<nom>.glb. Chaque recette de PERSONNAGES mélange librement corps, peau,
coiffure et habits : c'est la base du futur éditeur de personnage.
"""

import json
import os
import sys
import urllib.request
import zipfile

import numpy as np

DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "data")
SOURCES = os.path.join(DATA_DIR, "sources", "personnages")
OUTPUT = os.path.join(DATA_DIR, "personnages")
ASSETS_URL = "https://files.makehumancommunity.org/asset_packs/makehuman_system_assets/makehuman_system_assets_cc0.zip"
BASE_URL = "https://raw.githubusercontent.com/makehumancommunity/makehuman/master/makehuman/data/"
BASE_FILES = [
    "3dobjs/base.obj", "rigs/default.mhskel", "rigs/default_weights.mhw",
    "eyes/high-poly/high-poly.mhclo", "eyes/high-poly/high-poly.obj", "eyes/materials/brown_eye.png",
]
ORIGINS = ("caucasian", "african", "asian")
MAX_TEXTURE = 2048
SCALE = 0.1  # MakeHuman compte en décimètres

# feminin : 0 = corps masculin, 1 = corps féminin, toute valeur intermédiaire est permise.
# origines : mélange (européenne, africaine, asiatique). teinte : couleur appliquée aux cheveux.
PERSONNAGES = {
    "alix": dict(feminin=0.5, origines=(0.6, 0.2, 0.2), peau="young_caucasian_female", cheveux="short03",
                 teinte=(0.55, 0.36, 0.22), habits=["male_casualsuit05", "shoes06"], taille=1.72),
    "camille": dict(feminin=1.0, origines=(0.5, 0.5, 0.0), peau="young_african_female", cheveux="afro01",
                    teinte=(0.25, 0.18, 0.15), habits=["male_casualsuit03", "shoes05"], taille=1.68),
    "louis": dict(feminin=0.0, origines=(1.0, 0.0, 0.0), peau="young_caucasian_male", cheveux="short02",
                  teinte=(0.45, 0.32, 0.22), habits=["male_casualsuit01", "shoes01"], taille=1.80),
    "mai": dict(feminin=1.0, origines=(0.0, 0.0, 1.0), peau="young_asian_female", cheveux="long01",
                teinte=(0.20, 0.16, 0.15), habits=["female_elegantsuit01", "shoes03"], taille=1.64),
}


def download() -> None:
    for name in BASE_FILES + [f"targets/macrodetails/{o}-{g}-young.target" for o in ORIGINS for g in ("male", "female")]:
        path = os.path.join(SOURCES, "base", name.replace("macrodetails/", ""))
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            urllib.request.urlretrieve(BASE_URL + name, path)
    archive = os.path.join(SOURCES, "assets.zip")
    if not os.path.exists(archive):
        urllib.request.urlretrieve(ASSETS_URL, archive + ".part")
        os.replace(archive + ".part", archive)
    if not os.path.isdir(os.path.join(SOURCES, "assets")):
        with zipfile.ZipFile(archive) as z:
            z.extractall(os.path.join(SOURCES, "assets"))


def read_obj(path: str, group: str | None = None):
    """Retourne (sommets, uv, faces) ; une face est une liste de (sommet, uv)."""
    vertices, uvs, faces, current = [], [], [], None
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if not parts:
                continue
            if parts[0] == "v":
                vertices.append([float(v) for v in parts[1:4]])
            elif parts[0] == "vt":
                uvs.append([float(v) for v in parts[1:3]])
            elif parts[0] == "g":
                current = parts[1]
            elif parts[0] == "f" and (group is None or current == group):
                faces.append([tuple(int(i) - 1 for i in p.split("/")[:2]) for p in parts[1:]])
    return np.array(vertices), np.array(uvs), faces


def read_target(path: str, count: int) -> np.ndarray:
    delta = np.zeros((count, 3))
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.split()
            if len(parts) == 4 and not line.startswith("#"):
                delta[int(parts[0])] = [float(v) for v in parts[1:]]
    return delta


def body_shape(base: np.ndarray, recipe: dict) -> np.ndarray:
    result = base.copy()
    total = sum(recipe["origines"])
    for origin, share in zip(ORIGINS, recipe["origines"]):
        for gender, part in (("female", recipe["feminin"]), ("male", 1 - recipe["feminin"])):
            if share * part:
                path = os.path.join(SOURCES, "base", "targets", f"{origin}-{gender}-young.target")
                result += read_target(path, len(base)) * (share / total * part)
    return result


class Garment:
    """Objet ajusté au corps (.mhclo) : chaque sommet suit trois sommets du corps."""

    def __init__(self, path: str):
        self.links, self.weights, self.offsets, self.hidden = [], [], [], set()
        self.scale = {}
        obj, section = None, None
        with open(path, encoding="utf-8") as f:
            for line in f:
                parts = line.split()
                if not parts or parts[0].startswith("#"):
                    continue
                if parts[0] == "obj_file":
                    obj = parts[1]
                elif parts[0] in ("x_scale", "y_scale", "z_scale"):
                    self.scale["xyz".index(parts[0][0])] = (int(parts[1]), int(parts[2]), float(parts[3]))
                elif parts[0] == "verts":
                    section = "verts"
                elif parts[0] == "delete_verts":
                    section = "delete"
                elif section == "verts" and parts[0].isdigit():
                    if len(parts) == 1:
                        self.links.append([int(parts[0])] * 3)
                        self.weights.append([1, 0, 0])
                        self.offsets.append([0, 0, 0])
                    else:
                        self.links.append([int(p) for p in parts[:3]])
                        self.weights.append([float(p) for p in parts[3:6]])
                        self.offsets.append([float(p) for p in parts[6:9]])
                elif section == "delete" and parts[0].isdigit():
                    self.read_hidden(parts)
        self.links, self.weights, self.offsets = map(np.array, (self.links, self.weights, self.offsets))
        _, self.uvs, self.faces = read_obj(os.path.join(os.path.dirname(path), obj))

    def read_hidden(self, parts: list[str]) -> None:
        i = 0
        while i < len(parts):
            first = last = int(parts[i])
            if i + 2 < len(parts) and parts[i + 1] == "-":
                last = int(parts[i + 2])
                i += 2
            self.hidden.update(range(first, last + 1))
            i += 1

    def fit(self, body: np.ndarray) -> np.ndarray:
        size = [abs(body[a, axis] - body[b, axis]) / d for axis, (a, b, d) in sorted(self.scale.items())] or [1, 1, 1]
        return (body[self.links] * self.weights[:, :, None]).sum(axis=1) + self.offsets * size

    def skin(self, weights: np.ndarray) -> np.ndarray:
        result = (weights[self.links] * np.clip(self.weights, 0, None)[:, :, None]).sum(axis=1)
        return result / np.maximum(result.sum(axis=1, keepdims=True), 1e-6)


def read_skeleton(count: int):
    """Retourne (os, articulations, poids[sommet, os]) sans les os du visage ni des orteils."""
    folder = os.path.join(SOURCES, "base", "rigs")
    with open(os.path.join(folder, "default.mhskel"), encoding="utf-8") as f:
        skeleton = json.load(f)
    with open(os.path.join(folder, "default_weights.mhw"), encoding="utf-8") as f:
        raw = json.load(f)["weights"]
    bones = skeleton["bones"]

    def kept(name: str) -> str:
        chain = [name]
        while bones[chain[-1]]["parent"]:
            chain.append(bones[chain[-1]]["parent"])
        for ancestor in reversed(chain):
            if ancestor == "head" or ancestor.startswith("foot."):
                return ancestor
        return bones[name]["parent"] if name.startswith("breast") else name

    names = []
    def visit(parent):
        for name, bone in bones.items():
            if bone["parent"] == parent:
                if kept(name) == name:
                    names.append(name)
                visit(name)
    visit(None)
    weights = np.zeros((count, len(names)))
    for name, pairs in raw.items():
        column = names.index(kept(name))
        for vertex, weight in pairs:
            weights[vertex, column] += weight
    weights /= np.maximum(weights.sum(axis=1, keepdims=True), 1e-6)
    return {n: bones[n] for n in names}, skeleton["joints"], weights


def to_blender(points: np.ndarray, ground: float, scale: float) -> np.ndarray:
    """Passe de Y vers le haut à Z vers le haut, pieds à zéro."""
    return np.column_stack([points[:, 0], -points[:, 2], points[:, 1] - ground]) * scale


def add_mesh(name, points, uvs, faces, weights, bones, armature, material):
    import bpy

    used = sorted({v for face in faces for v, _ in face})
    index = {v: i for i, v in enumerate(used)}
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points[used].tolist(), [], [[index[v] for v, _ in face] for face in faces])
    layer = mesh.uv_layers.new(name="UVMap")
    layer.data.foreach_set("uv", uvs[[t for face in faces for _, t in face]].ravel())
    mesh.shade_smooth()
    mesh.materials.append(material)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    for column, bone in enumerate(bones):
        values = weights[used, column]
        touched = np.nonzero(values > 0.005)[0]
        if len(touched):
            group = obj.vertex_groups.new(name=bone)
            for i in touched:
                group.add([int(i)], float(values[i]), "REPLACE")
    obj.parent = armature
    obj.modifiers.new("Armature", "ARMATURE").object = armature


def add_armature(name, bones, joints):
    import bpy

    armature = bpy.data.objects.new(name, bpy.data.armatures.new(name))
    bpy.context.scene.collection.objects.link(armature)
    bpy.context.view_layer.objects.active = armature
    bpy.ops.object.mode_set(mode="EDIT")
    for bone, info in bones.items():
        edit = armature.data.edit_bones.new(bone)
        edit.head, edit.tail = joints[info["head"]], joints[info["tail"]]
        if info["parent"]:
            edit.parent = armature.data.edit_bones[info["parent"]]
    bpy.ops.object.mode_set(mode="OBJECT")
    return armature


def make_material(name, texture, tint=None, normal=None):
    import bpy

    def load(path, is_color):
        image = bpy.data.images.load(path)
        if not is_color:
            image.colorspace_settings.name = "Non-Color"
        largest = max(image.size)
        if largest > MAX_TEXTURE:
            image.scale(*(round(s * MAX_TEXTURE / largest) for s in image.size))
        if tint and is_color:
            # Les chevelures sont livrées blondes ou brunes : on garde le relief, on change la couleur
            pixels = np.empty(len(image.pixels), np.float32)
            image.pixels.foreach_get(pixels)
            pixels = pixels.reshape(-1, 4)
            gray = pixels[:, :3].mean(axis=1)
            solid = pixels[:, 3] > 0.5
            gray /= max(float(gray[solid].mean()) if solid.any() else 1.0, 1e-3)
            pixels[:, :3] = np.clip(np.minimum(gray, 1.8)[:, None] * np.array(tint, np.float32), 0, 1)
            image.pixels.foreach_set(pixels.ravel())
        if largest > MAX_TEXTURE or (tint and is_color):
            image.pack()
        return image

    material = bpy.data.materials.new(name)
    material.use_nodes = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Roughness"].default_value = 0.2 if name == "Yeux" else 0.6 if name == "Peau" else 0.8
    image = nodes.new("ShaderNodeTexImage")
    image.image = load(texture, True)
    links.new(image.outputs["Color"], shader.inputs["Base Color"])
    if name in ("Cheveux", "Sourcils", "Cils", "Yeux"):
        links.new(image.outputs["Alpha"], shader.inputs["Alpha"])
    if normal:
        bump, relief = nodes.new("ShaderNodeTexImage"), nodes.new("ShaderNodeNormalMap")
        bump.image = load(normal, False)
        links.new(bump.outputs["Color"], relief.inputs["Color"])
        links.new(relief.outputs["Normal"], shader.inputs["Normal"])
    return material


def asset(kind: str, name: str, extension: str) -> str:
    folder = os.path.join(SOURCES, "assets", kind, name)
    return os.path.join(folder, next(f for f in sorted(os.listdir(folder)) if f.endswith(extension)))


def textures_of(kind: str, name: str):
    """Image et relief cités dans le fichier de matériau."""
    path = asset(kind, name, ".mhmat")
    found = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            parts = line.split(maxsplit=1)
            if len(parts) == 2:
                found[parts[0]] = os.path.join(os.path.dirname(path), parts[1].strip())
    normal = found.get("normalmapTexture")
    return found["diffuseTexture"], normal if normal and os.path.exists(normal) else None


def build(name: str, recipe: dict) -> None:
    import bpy

    bpy.ops.wm.read_factory_settings(use_empty=True)
    base, uvs, faces = read_obj(os.path.join(SOURCES, "base", "3dobjs", "base.obj"), "body")
    body = body_shape(base, recipe)
    skin_vertices = sorted({v for face in faces for v, _ in face})
    ground = body[skin_vertices, 1].min()
    scale = recipe["taille"] / (body[skin_vertices, 1].max() - ground)
    bones, joints, weights = read_skeleton(len(base))
    joints = {j: to_blender(body[v].mean(axis=0)[None], ground, scale)[0] for j, v in joints.items()}

    parts = [("Yeux", Garment(os.path.join(SOURCES, "base", "eyes", "high-poly", "high-poly.mhclo")),
              make_material("Yeux", os.path.join(SOURCES, "base", "eyes", "materials", "brown_eye.png")))]
    tint = recipe["teinte"]
    for label, kind, item, color in [
        ("Cheveux", "hair", recipe["cheveux"], tint),
        ("Sourcils", "eyebrows", "eyebrow001", tuple(0.6 * c for c in tint)),
        ("Cils", "eyelashes", "eyelashes01", None),
        *[(f"Habit{i}", "clothes", h, None) for i, h in enumerate(recipe["habits"])],
    ]:
        texture, normal = textures_of(kind, item)
        parts.append((label, Garment(asset(kind, item, ".mhclo")), make_material(label, texture, color, normal)))

    # Les semelles passent sous la plante des pieds : c'est le point le plus bas qui touche le sol
    fitted = [garment.fit(body) for _, garment, _ in parts]
    lift = min([ground] + [p[:, 1].min() for p in fitted])
    joints = {j: p + [0, 0, (ground - lift) * scale] for j, p in joints.items()}
    armature = add_armature(name.capitalize(), bones, joints)
    for (label, garment, material), points in zip(parts, fitted):
        add_mesh(label, to_blender(points, lift, scale), garment.uvs, garment.faces, garment.skin(weights),
                 bones, armature, material)
    hidden = set().union(*(g.hidden for _, g, _ in parts))
    visible = [face for face in faces if not any(v in hidden for v, _ in face)]
    add_mesh("Peau", to_blender(body, lift, scale), uvs, visible, weights, bones, armature,
             make_material("Peau", textures_of("skins", recipe["peau"])[0]))

    os.makedirs(OUTPUT, exist_ok=True)
    path = os.path.join(OUTPUT, name + ".glb")
    bpy.ops.export_scene.gltf(filepath=path, export_format="GLB", export_yup=True, export_animations=False,
                              export_skins=True)
    print(f"{name} : {len(visible)} faces de peau, {os.path.getsize(path) / 1e6:.1f} Mo")


def main(arguments: list[str]) -> None:
    if "--telecharger" in arguments:
        download()
    names = [a for a in arguments if not a.startswith("--")] or list(PERSONNAGES)
    for name in names:
        build(name, PERSONNAGES[name])


if __name__ == "__main__":
    main(sys.argv[1:])
