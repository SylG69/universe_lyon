"""Répartit une couche de bâtiments en tuiles GeoJSON, à lancer dans la console Python de QGIS.

Chaque bâtiment est attribué entier à une seule tuile : il n'est jamais coupé, donc un bâtiment
de bordure peut dépasser de sa tuile. Écrit aussi tiles_offsets.json, qui décrit toute la grille,
tuiles sans bâtiment comprises (parcs, fleuves). Voir docs/PIPELINE.md.
"""
import json
import math
import os

from qgis.core import (
    QgsFeature,
    QgsField,
    QgsFields,
    QgsProject,
    QgsVectorFileWriter,
    QgsVectorLayer,
    QgsWkbTypes,
)
from qgis.PyQt.QtCore import QVariant

# ==============================================================================
# CONFIGURATION DE LA GRILLE ET DE L'EXPORT
# ==============================================================================
# Nom exact d'une couche chargée dans le projet QGIS, ou chemin fichier (.shp, .gpkg, .geojson)
SOURCE_LAYER = "batiments_lyon"

OUTPUT_GEOJSON_DIR = "/chemin/vers/tuiles_geojson"
OUTPUT_OFFSETS_JSON = "/chemin/vers/export_glb/tiles_offsets.json"

# Système attendu : Lambert 93, en mètres
EXPECTED_CRS = "EPSG:2154"

# Taille d'une tuile en mètres (ex. 500.0 ou 1000.0)
TILE_SIZE = 500.0

# Coin sud-ouest de la tuile x00_y00. Fixe, pour que la numérotation ne dépende pas de l'étendue
# de la couche. Ne plus le modifier une fois des tuiles produites.
GRID_ORIGIN = (830000.0, 6500000.0)

# Optionnel : ne garder que les bâtiments de l'emprise [xmin, ymin, xmax, ymax] (ou None = tout)
CUSTOM_EXTENT = None

# Optionnel : champ à recopier dans l'attribut "hauteur" (ou None pour garder la couche telle quelle)
HEIGHT_FIELD = None

# True : offset = centre de la tuile ; False : offset = coin (xmin, ymin)
CENTER_OFFSET = True

# Préfixe des fichiers GeoJSON générés
FILE_PREFIX = "tile"


def resolve_source_layer(source) -> QgsVectorLayer:
    layers = QgsProject.instance().mapLayersByName(source)
    if len(layers) > 1:
        raise ValueError(f"Plusieurs couches s'appellent '{source}' dans le projet.")
    if layers:
        layer = layers[0]
    elif os.path.isfile(source):
        layer = QgsVectorLayer(source, "buildings_source", "ogr")
    else:
        raise ValueError(f"Couche introuvable dans QGIS ou sur le disque : '{source}'")

    if not layer.isValid():
        raise ValueError(f"Couche invalide : '{source}'")
    if layer.crs().authid() != EXPECTED_CRS:
        raise ValueError(
            f"Couche en {layer.crs().authid() or 'système inconnu'} : la reprojeter en {EXPECTED_CRS}."
        )
    if HEIGHT_FIELD and layer.fields().indexOf(HEIGHT_FIELD) == -1:
        raise ValueError(f"Champ de hauteur introuvable : '{HEIGHT_FIELD}'")
    return layer


def group_features_by_tile(layer: QgsVectorLayer, fields: QgsFields):
    """Retourne {(ix, iy): [QgsFeature]} ; un point intérieur au bâtiment décide de sa tuile."""
    src_height_idx = layer.fields().indexOf(HEIGHT_FIELD) if HEIGHT_FIELD else -1
    out_height_idx = fields.indexOf("hauteur")
    tiles = {}
    skipped = invalid = 0

    for src in layer.getFeatures():
        geom = src.geometry()
        anchor = None if geom.isEmpty() else geom.pointOnSurface()
        if anchor is None or anchor.isEmpty():
            skipped += 1
            continue
        point = anchor.asPoint()
        if CUSTOM_EXTENT:
            xmin, ymin, xmax, ymax = CUSTOM_EXTENT
            if not (xmin <= point.x() < xmax and ymin <= point.y() < ymax):
                continue
        if not geom.isGeosValid():
            invalid += 1

        ix = math.floor((point.x() - GRID_ORIGIN[0]) / TILE_SIZE)
        iy = math.floor((point.y() - GRID_ORIGIN[1]) / TILE_SIZE)
        if ix < 0 or iy < 0:
            raise ValueError(f"Bâtiment au sud ou à l'ouest de GRID_ORIGIN : {point.x()}, {point.y()}")

        attributes = src.attributes()
        attributes += [None] * (fields.count() - len(attributes))
        if HEIGHT_FIELD:
            try:
                attributes[out_height_idx] = float(src.attribute(src_height_idx))
            except (TypeError, ValueError):
                attributes[out_height_idx] = None

        feat = QgsFeature(fields)
        feat.setGeometry(geom)
        feat.setAttributes(attributes)
        tiles.setdefault((ix, iy), []).append(feat)

    if skipped:
        print(f"ATTENTION : {skipped} entités sans géométrie exploitable, ignorées.")
    if invalid:
        print(f"ATTENTION : {invalid} géométries invalides conservées ; les réparer dans QGIS.")
    return tiles


def write_geojson_tile(out_path: str, features, fields: QgsFields, source: QgsVectorLayer):
    tile = QgsVectorLayer(QgsWkbTypes.displayString(source.wkbType()), "tile", "memory")
    tile.setCrs(source.crs())
    provider = tile.dataProvider()
    provider.addAttributes(fields.toList())
    tile.updateFields()
    ok, _ = provider.addFeatures(features)
    if not ok or tile.featureCount() != len(features):
        raise RuntimeError(f"Entités refusées pour '{out_path}' : {provider.lastError()}")

    options = QgsVectorFileWriter.SaveVectorOptions()
    options.driverName = "GeoJSON"
    options.fileEncoding = "UTF-8"
    result = QgsVectorFileWriter.writeAsVectorFormatV3(
        tile, out_path, QgsProject.instance().transformContext(), options
    )
    if result[0] != QgsVectorFileWriter.NoError:
        raise RuntimeError(f"Erreur d'écriture GeoJSON '{out_path}' : {result[1]}")


def run_grid_clip():
    layer = resolve_source_layer(SOURCE_LAYER)
    fields = QgsFields(layer.fields())
    if HEIGHT_FIELD and fields.indexOf("hauteur") == -1:
        fields.append(QgsField("hauteur", QVariant.Double))

    tiles = group_features_by_tile(layer, fields)
    if not tiles:
        raise ValueError("Aucun bâtiment à exporter : vérifier la couche et CUSTOM_EXTENT.")

    os.makedirs(OUTPUT_GEOJSON_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(OUTPUT_OFFSETS_JSON) or ".", exist_ok=True)

    # Rectangle complet : une tuile sans bâtiment a quand même besoin de son terrain
    columns = [ix for ix, _ in tiles]
    rows = [iy for _, iy in tiles]
    shift = 0.5 * TILE_SIZE if CENTER_OFFSET else 0.0
    manifest = {}
    for ix in range(min(columns), max(columns) + 1):
        for iy in range(min(rows), max(rows) + 1):
            filename = f"{FILE_PREFIX}_x{ix:02d}_y{iy:02d}.geojson"
            features = tiles.get((ix, iy), [])
            if features:
                write_geojson_tile(os.path.join(OUTPUT_GEOJSON_DIR, filename), features, fields, layer)
                print(f"[{filename}] {len(features)} bâtiment(s)")

            xmin = GRID_ORIGIN[0] + ix * TILE_SIZE
            ymin = GRID_ORIGIN[1] + iy * TILE_SIZE
            manifest[filename] = {
                "offset_x": round(xmin + shift, 3),
                "offset_y": round(ymin + shift, 3),
                "building_count": len(features),
                "tile_bounds": {
                    "xmin": round(xmin, 3),
                    "ymin": round(ymin, 3),
                    "xmax": round(xmin + TILE_SIZE, 3),
                    "ymax": round(ymin + TILE_SIZE, 3),
                },
            }

    with open(OUTPUT_OFFSETS_JSON, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)

    total = sum(len(features) for features in tiles.values())
    print(f"Découpage terminé : {total} bâtiment(s), {len(tiles)} tuile(s) bâties sur {len(manifest)}.")
    print(f"Manifeste d'offsets écrit : {OUTPUT_OFFSETS_JSON}")


if __name__ == "__main__":
    run_grid_clip()
