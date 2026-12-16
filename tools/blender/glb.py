"""Remplace les images d'un .glb par des fichiers, sans passer par Blender qui les décompresserait toutes en mémoire."""
import json
import os
import struct


def _pad(data: bytes, filler: bytes) -> bytes:
    return data + filler * (-len(data) % 4)


def replace_images(path: str, files: dict) -> None:
    """files : {nom de l'image dans le .glb: chemin du fichier JPEG ou PNG}. Toutes les images doivent y être."""
    with open(path, "rb") as f:
        _, _, total = struct.unpack("<4sII", f.read(12))
        size, _ = struct.unpack("<II", f.read(8))
        gltf = json.loads(f.read(size))
        binary_start = 20 + size + 8
        images = {image["bufferView"]: image for image in gltf.get("images", [])}
        offset = 0
        temporary = path + ".part"
        views = gltf.get("bufferViews", [])
        sources = []
        for index, view in enumerate(views):
            if index in images:
                source = files[images[index]["name"]]
                length = os.path.getsize(source)
                with open(source, "rb") as photo:
                    images[index]["mimeType"] = "image/png" if photo.read(4) == b"\x89PNG" else "image/jpeg"
                sources.append((source, 0, length))
            else:
                length = view["byteLength"]
                sources.append((None, binary_start + view.get("byteOffset", 0), length))
            view["byteOffset"], view["byteLength"] = offset, length
            offset += length + (-length % 4)
        gltf["buffers"][0]["byteLength"] = offset
        header = _pad(json.dumps(gltf, separators=(",", ":")).encode(), b" ")
        with open(temporary, "wb") as out:
            out.write(struct.pack("<4sII", b"glTF", 2, 28 + len(header) + offset))
            out.write(struct.pack("<II", len(header), 0x4E4F534A) + header)
            out.write(struct.pack("<II", offset, 0x004E4942))
            for source, start, length in sources:
                if source:
                    with open(source, "rb") as photo:
                        out.write(_pad(photo.read(), b"\0"))
                else:
                    f.seek(start)
                    out.write(_pad(f.read(length), b"\0"))
    os.replace(temporary, path)
