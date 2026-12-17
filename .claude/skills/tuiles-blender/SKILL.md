---
name: tuiles-blender
description: Générer, corriger ou optimiser les tuiles 3D .glb de Lyon avec Blender (bpy) - terrain, eau, rues, ponts, bâtiments simples ou texturés, planches de textures. À utiliser avant de modifier ou lancer tools/blender.
---

# Tuiles 3D avec Blender

Les scripts tournent avec Blender ou avec le module Python `bpy` (Python 3.13) :

```bash
python3.13 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python tests/test_pipeline.py
.venv/bin/python tools/blender/batch_terrain_and_buildings_to_glb.py   # volumes simples -> data/export_glb
.venv/bin/python tools/blender/batch_textured_to_glb.py                # vraies façades -> data/export_texture
```

La version texturée demande les archives de la Métropole (voir le skill `donnees-geo-lyon`) et plusieurs minutes.

## Organisation

- `leveling.py` : relief lissé et chaussées aplanies, utilisé par toutes les couches.
- `terrain.py` : sol, lit et plan d'eau. `roads.py` : rues et ponts simples.
- `import_buildings_geojson.py` : volumes extrudés BD TOPO.
- `personnages.py` : personnages habillés et articulés (données MakeHuman, CC0), une recette par personnage dans `PERSONNAGES`.
- `facades.py` : façades et toitures calculées, partagées par les maquettes et la BD TOPO. Le contrat avec les shaders du jeu est en tête du fichier.
- `masking.py` : murs mitoyens ; avec `--photos`, efface les toits voisins imprimés sur les façades.
- `vehicules.py` : véhicules dessinés par le code, une recette par véhicule dans `VEHICULES` (noms des objets et dimensions : `docs/VEHICULES.md`). Contrôle : `godot --path jeu --script captures_vehicule.gd -- metro_d`.
- `passages.py` : ouvre les bâtiments traversés par le tramway (zone `tramway`).
- `citygml.py` : lecture des maquettes. `batch_textured_to_glb.py` : assemblage texturé.

## Règles

- 1 unité = 1 m, Z vers le haut dans Blender ; l'export glTF convertit en Y vers le haut.
- Chaque tuile est centrée sur son offset (`tiles_offsets.json`) ; `Z_OFFSET` est commun à toute la ville.
- Deux tuiles voisines doivent partager exactement leurs points de bord.
- Orienter les faces vers l'extérieur : Blender affiche les deux côtés, pas Godot.
- Peu de matériaux par objet (Godot : 256 au maximum, et chaque matériau coûte un appel d'affichage) : regrouper les photos en planches.
- Ne pas superposer deux surfaces à la même hauteur (scintillement).

## Avant de conclure

Lancer les tests, régénérer, puis **regarder une capture Godot** (skill `rendu-godot`). Un export sans erreur ne prouve pas que le résultat est bon.
