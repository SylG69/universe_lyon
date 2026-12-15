---
name: rendu-godot
description: Lancer et modifier le jeu Godot 4 (dossier jeu/) - balade, personnages animés, eau et reflets, collisions, zones, captures, parcours d'essai, images par seconde. À utiliser pour tout travail dans Godot, et pour vérifier une tuile générée.
---

# Jeu Godot 4

Godot 4.8, Forward+, Jolt. Projet : `jeu/`. Les tuiles et personnages sont lus dans `data/` au lancement, pas importés.

```bash
godot --headless --path jeu --import         # après un clone ou l'ajout d'un class_name
godot --path jeu                             # jouer dans Lyon
godot --path jeu -- --zone fleurieux         # autre zone
godot --path jeu -- --essai                  # parcours automatique, data/rendus/jeu_essai_*.png, code 1 si échec
godot --path jeu -- --captures               # vues fixes et images/s, data/rendus/jeu_*.png
```

Il faut un écran et une carte graphique : `--headless` ne produit pas d'image.

| Fichier | Rôle |
| --- | --- |
| `main.gd` | chargement, partie, sauvegarde, pause |
| `city.gd` | zones, suivi du joueur, rues, raccords de pont |
| `tile_cache.gd` | prépare chaque `.glb` une fois dans `data/cache_godot/` (photos en 3 finesses, sols par carrés de 100 m) |
| `city_tile.gd` | une tuile : finesse des photos et collisions selon la distance (seuils en tête) |
| `streamer.gd` | file de chargement en arrière-plan |
| `player.gd`, `character.gd` | déplacements et caméra ; modèle et animation calculée |
| `water.gd`, `water.gdshader` | reflets par caméra symétrique |
| `terrain.gdshader` | photo aérienne, grain de près, pierre sur les murs de quai |

## Règles

- Nord = -Z, Est = +X. Les zones de `City.ZONES` doivent suivre `tools/zones.py` (emprise, `z_offset`).
- Les reflets supposent **un seul niveau d'eau** (`unified_water`).
- Le terrain doit garder ses faces arrière masquées : la caméra des reflets regarde à travers.
- La géométrie de toutes les tuiles reste chargée ; seules les photos et les collisions suivent le joueur.
- Pas de sol hors de 130 m : avant de déplacer le joueur au loin, `await main.load_around(point)`.
- Ne rien installer de lourd en une image : passer par `streamer.request`, qui étale le travail.
- Changer le format du cache : augmenter `TileCache.VERSION`.
- Compresser les textures (`Image.compress`), une par une, sinon la mémoire sature.
- `surfaces.size() == MAX_MESH_SURFACES` : trop de matériaux dans un objet, des bâtiments manquent.
- Après toute modification des déplacements ou des tuiles : `--essai`. Cible : 60 images/s.
- Toujours ouvrir les captures et les regarder avant d'annoncer un résultat.
