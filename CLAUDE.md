# Universe Lyon

Jeu en 3D permettant de se déplacer dans Lyon, reconstruite à partir de données ouvertes. Projet en phase de spécification ; seul code présent : les scripts du pipeline.

## Documents

- [docs/SPECS.md](docs/SPECS.md) : spécifications fonctionnelles et techniques
- [docs/PIPELINE.md](docs/PIPELINE.md) : pipeline SIG (QGIS, Blender) vers moteur de jeu
- [tools/ign/](tools/ign/) : téléchargement des données IGN en tuiles, vers `data/` (non versionné)
- [tools/qgis/](tools/qgis/) : découpage en tuiles (bâtiments, MNT)
- [tools/blender/](tools/blender/) : génération des `.glb` (`bpy`), version simple ou texturée
- [tools/apercu_godot/](tools/apercu_godot/) : captures des tuiles dans Godot
- [tests/](tests/) : `python tests/test_pipeline.py`
- [.github/workflows/](.github/workflows/) : build et release, uniquement à la fusion d'une pull request dans `main`

## Règles Git et GitHub

- Toujours travailler dans une branche dédiée à la fonctionnalité (`feature/<nom>`), créée depuis `develop`. Jamais de commit direct sur `develop` ni `main`.
- Fusionner les branches terminées dans `develop`, puis ouvrir une pull request de `develop` vers `main`.
- Commits toujours au nom de l'utilisateur, `SylG69` (identité Git déjà configurée), sans ligne `Co-Authored-By` ni autre auteur.

## Questions ouvertes

Moteur décidé : Godot 4 sur PC.

Les questions non tranchées (genre du jeu, licences des données, zone du prototype) sont écrites dans la section 5 de `docs/SPECS.md`. L'utilisateur a choisi d'y revenir plus tard.

- Ne pas les reposer à chaque échange ni les considérer comme décidées : les propositions notées sont de simples pistes.
- Si une tâche dépend réellement de l'une d'elles, le signaler à ce moment-là.
- Ajouter toute nouvelle question à cette section ; une fois tranchée, la cocher et y noter la décision.
