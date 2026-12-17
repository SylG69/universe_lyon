# Universe Lyon

Jeu en 3D permettant de se déplacer dans Lyon, reconstruite à partir de données ouvertes. Code présent : le pipeline de données et le début du jeu (balade à pied).

## Documents

- [docs/SPECS.md](docs/SPECS.md) : spécifications fonctionnelles et techniques
- [docs/PIPELINE.md](docs/PIPELINE.md) : pipeline SIG (QGIS, Blender) vers moteur de jeu
- [docs/TRANSPORTS.md](docs/TRANSPORTS.md), [docs/FERROVIAIRE.md](docs/FERROVIAIRE.md) : données des transports (métro, tram, trains) et de la ligne vers Fleurieux
- [docs/VEHICULES.md](docs/VEHICULES.md) : modèles 3D et textures des véhicules, suivi des licences
- [tools/zones.py](tools/zones.py) : zones (`lyon`, `fleurieux`, `ligne` entre les deux, `tramway` le long de T1), choisies avec `--zone`
- [tools/ign/](tools/ign/) : téléchargement des données IGN en tuiles, vers `data/` (non versionné)
- [tools/qgis/](tools/qgis/) : découpage en tuiles (bâtiments, MNT)
- [tools/blender/](tools/blender/) : génération des `.glb` (`bpy`), version simple ou texturée, et des personnages
- [tools/rail/](tools/rail/) : voie ferrée, trains, métro et tramway préparés pour le jeu
- [tools/transports/](tools/transports/) : lignes, arrêts et horaires
- [docs/PAQUET.md](docs/PAQUET.md) : fabriquer et publier le jeu à télécharger
- [jeu/](jeu/) : projet Godot (jeu, captures de contrôle, parcours d'essai)
- [tests/](tests/) : `python -m unittest discover tests`
- [.github/workflows/](.github/workflows/) : build et release, uniquement à la fusion d'une pull request dans `main`

## Règles Git et GitHub

- Toujours travailler dans une branche dédiée à la fonctionnalité (`feature/<nom>`), créée depuis `develop`. Jamais de commit direct sur `develop` ni `main`.
- Fusionner les branches terminées dans `develop`, puis ouvrir une pull request de `develop` vers `main`.
- Commits toujours au nom de l'utilisateur, `SylG69` (identité Git déjà configurée), sans ligne `Co-Authored-By` ni autre auteur.

## Questions ouvertes

Décidé : Godot 4 sur PC ; deux modes de jeu, Exploration et Quêtes (étapes en section 6 de `docs/SPECS.md`) ; véhicules aux noms et livrées fictifs, sous licence libre. Étape en cours : les transports (train de Fleurieux et métro faits, tramway T1 commencé ; voiture à faire) ; ne pas commencer les suivantes sans demande.

Les questions non tranchées (licences des données, zone du prototype) sont écrites dans la section 5 de `docs/SPECS.md`. L'utilisateur a choisi d'y revenir plus tard.

- Ne pas les reposer à chaque échange ni les considérer comme décidées : les propositions notées sont de simples pistes.
- Si une tâche dépend réellement de l'une d'elles, le signaler à ce moment-là.
- Ajouter toute nouvelle question à cette section ; une fois tranchée, la cocher et y noter la décision.
