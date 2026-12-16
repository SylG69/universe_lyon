---
name: donnees-geo-lyon
description: Récupérer ou modifier les données géographiques du projet (IGN BD TOPO, LiDAR HD, orthophoto, maquettes 3D de la Métropole de Lyon), changer de zone, gérer Lambert 93 / CC46, la grille de tuiles ou tiles_offsets.json. À utiliser avant de toucher à tools/ign, tools/qgis ou tools/blender/citygml.py.
---

# Données géographiques

Tout va dans `data/`, non versionné. Détails : `docs/PIPELINE.md`.

## Sources

| Donnée | Accès | Système |
| --- | --- | --- |
| Bâtiments, rues, eau (BD TOPO) | WFS `data.geopf.fr/wfs/ows`, couches `BDTOPO_V3:*` | Lambert 93 (EPSG:2154) |
| Relief (MNT LiDAR HD), photo aérienne | WMS `data.geopf.fr/wms-r` | Lambert 93 |
| Façades, toits, ponts, monuments (maquettes 2018) | archives `LYON_<n>EME_2018.zip`, environ 3 Go chacune, à placer dans `data/sources/` | **CC46 (EPSG:3946)** |

Adresse des archives : `https://download.data.grandlyon.com/files/grandlyon/imagerie/2018/maquette/LYON_5EME_2018.zip` (le 1er s'écrit `LYON_1ER`).

## Commandes

```bash
python tools/ign/fetch_ign_tiles.py   # bâtiments, rues, eau, MNT, orthophoto, manifeste
```

Autre zone : l'ajouter à `tools/zones.py` (emprise alignée sur 500 m) et à `City.SOURCES` dans `jeu/city.gd`, puis passer `--zone <nom>` aux scripts. Pour Lyon, télécharger les archives des arrondissements couverts.

## Règles

- Ne jamais modifier `GRID_ORIGIN` : les numéros de tuiles en dépendent.
- Ne jamais mélanger CC46 et Lambert 93 : passer par `tools/blender/projection.py`.
- Un bâtiment appartient à une seule tuile et n'est jamais coupé.
- La `hauteur` BD TOPO part du point de sol le plus **bas** : préférer `altitude_minimale_toit`.
- Les altitudes BD TOPO des ponts ne sont pas fiables ; `-1000` signifie « inconnue ».
- Les fichiers CityGML mêlent les versions 1.0 et 2.0 : comparer les noms de balises sans l'espace de noms.
- Citer IGN et Métropole de Lyon (Licence Ouverte) dans toute diffusion.
