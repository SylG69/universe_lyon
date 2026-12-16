---
name: rendu-godot
description: Afficher les tuiles de Lyon dans Godot 4, produire des captures, régler lumière, eau et shaders, mesurer les images par seconde. À utiliser pour tout travail visuel ou de performance dans Godot, et pour vérifier une tuile générée.
---

# Rendu Godot 4

Moteur retenu : Godot 4 sur PC (testé en 4.8, Forward+). Aperçu : `tools/apercu_godot/`.

```bash
godot --path tools/apercu_godot --disable-vsync   # captures dans data/rendus/godot_reel_*.png
```

Il faut un écran et une carte graphique : `--headless` ne produit pas d'image.

## Règles

- Nord = -Z, Est = +X : une tuile se place en `(offset_x - X0, 0, Y0 - offset_y)`.
- Les vues à capturer sont dans `VIEWS` (`main.gd`).
- Compresser les textures (`Image.compress`), sinon la mémoire vidéo sature.
- Mesurer les images par seconde après quelques dizaines d'images, sans synchronisation verticale. Cible : 60.
- En cas de lenteur, compter d'abord les matériaux, puis baisser ombres, SSR et SSAO.
- `surfaces.size() == MAX_MESH_SURFACES` : trop de matériaux dans un objet, des bâtiments manquent.
- Toujours ouvrir les captures et les regarder avant d'annoncer un résultat.
