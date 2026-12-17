---
name: rendu-godot
description: Lancer et modifier le jeu Godot 4 (dossier jeu/) - balade, personnages animés, eau et reflets, collisions, trains et gares, métro et stations, captures, parcours d'essai, images par seconde. À utiliser pour tout travail dans Godot, et pour vérifier une tuile générée.
---

# Jeu Godot 4

Godot 4.8, Forward+, Jolt. Projet : `jeu/`. Les tuiles et personnages sont lus dans `data/` au lancement, pas importés.

```bash
godot --headless --path jeu --import         # après un clone ou l'ajout d'un class_name
godot --path jeu                             # jouer dans Lyon
godot --path jeu -- --zone fleurieux         # commencer à Fleurieux, même monde
godot --path jeu -- --essai                  # parcours automatique, data/rendus/jeu_essai_*.png, code 1 si échec
godot --path jeu -- --captures               # vues fixes et images/s, data/rendus/jeu_*.png
godot --path jeu -- --captures --sans-lod    # même chose sans simplification au loin, pour comparer
```

Il faut un écran et une carte graphique : `--headless` ne produit pas d'image.

| Fichier | Rôle |
| --- | --- |
| `main.gd` | chargement, partie, sauvegarde, pause |
| `city.gd` | réunion des zones en un monde, suivi du joueur, rues, raccords de pont |
| `tile_cache.gd` | prépare chaque `.glb` une fois dans `data/cache_godot/` (photos en 3 finesses, sols par carrés de 100 m) |
| `city_tile.gd` | une tuile : finesse des photos et collisions selon la distance (seuils en tête) |
| `streamer.gd` | file de chargement en arrière-plan |
| `player.gd`, `character.gd` | déplacements et caméra ; modèle et animation calculée |
| `water.gd`, `water.gdshader` | reflets par caméra symétrique |
| `horizon.gd` | relief lointain autour des tuiles |
| `track.gd`, `train.gd` | voie ferrée et rame, dessinées par le code |
| `timetable.gd`, `railway.gd` | position des trains selon l'heure ; gares, montée, voyage, descente |
| `facade.gdshader`, `toiture.gdshader` | murs et toits des immeubles, dessinés sans image ; mesures venant de `tools/blender/facades.py` |
| `wall.gdshader`, `stone.gdshaderinc` | murs de monuments sans photo ; pierre calculée, partagée avec le sol |
| `metro_line.gd`, `metro_train.gd`, `metro_model.gd`, `metro.gd` | tunnels, stations et passages ; rame dessinée par le code ; rame modélisée (`data/vehicules/metro_<ligne>.glb`, si elle existe) ; accès, portes, voyage |
| `tram_line.gd`, `tramway.gd` | tramway : plateforme et arrêts dans la rue ; rames, montée, voyage |
| `terrain.gdshader` | photo aérienne, grain de près, pierre sur les murs de quai |

## Règles

- Nord = -Z, Est = +X. Origine du jeu : Lambert 93 (842000, 6519500), altitude 160 m. `City.SOURCES` doit suivre `tools/zones.py` (dossier, `z_offset`).
- Les reflets supposent **un seul niveau d'eau** : seule la zone de Lyon est reflétée (`mirror`).
- Le terrain doit garder ses faces arrière masquées : la caméra des reflets regarde à travers.
- La géométrie est chargée jusqu'à 4 km ; photos fines et collisions suivent le joueur.
- Un train est une fonction de l'heure (`Timetable.locate`) : avancer `railway.time` suffit à tout déplacer. Le métro lit la même heure.
- Métro : `player.underground` désactive relief, eau et bords du monde ; la ville est masquée. Collisions du sous-sol sur la couche `MetroLine.LAYER` : des fondations de la maquette descendent dans les stations. Sols et murs longés : volumes pleins (`MetroLine.solid`), le joueur s'accroche aux arêtes d'un maillage.
- Accès du métro en surface seuls : `-- --essai --metro --acces` ; noter ceux pris dans un mur dans `BLOCKED` (`prepare_metro.py`).
- Essai du métro seul : `-- --essai --metro` ; ajouter `--rames` pour ne faire que les trajets et visiter les stations à quai central.
- Tramway seul : `-- --essai --tram --zone tramway`.
- La tuile de départ (pont Bonaparte, `X24_Y38`) doit exister, sinon le jeu reste en pause et l'essai échoue.
- Pas de sol hors de 130 m : avant de déplacer le joueur au loin, `await main.load_around(point)`.
- Ne rien installer de lourd en une image : passer par `streamer.request`, qui étale le travail.
- Changer le format du cache : augmenter `TileCache.VERSION`.
- Compresser les textures (`Image.compress`), une par une, sinon la mémoire sature.
- `surfaces.size() == MAX_MESH_SURFACES` : trop de matériaux dans un objet, des bâtiments manquent.
- Après toute modification des déplacements ou des tuiles : `--essai`. Cible : 60 images/s.
- Toujours ouvrir les captures et les regarder avant d'annoncer un résultat.
