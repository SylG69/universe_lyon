# Transports : métro, funiculaires, tramways et gares

`python3 tools/transports/fetch_horaires.py` télécharge les sources dans `data/sources/gtfs/` et écrit `data/transports/reseau.json`. Options : `--date AAAAMMJJ`, `--hors-ligne`. Tests : `python3 tests/test_horaires.py`.

La liaison Lyon–Fleurieux-sur-l'Arbresle est traitée à part.

## Métro et funiculaires dans le jeu

`python tools/rail/prepare_metro.py` lit `reseau.json`, le relief, les bâtiments et les rues de la zone de Lyon, et écrit `data/transports/metro.json`. Le relancer après chaque mise à jour de `reseau.json`.

| Ligne | Stations construites |
|---|---|
| A | Bellecour, Cordeliers, Hôtel de Ville |
| C | Hôtel de Ville, Croix-Paquet, Croix-Rousse, Hénon |
| D | Gare de Vaise, Valmy, Gorge de Loup, Vieux Lyon, Bellecour |
| F1, F2 | Vieux Lyon, Minimes, Saint-Just ; Vieux Lyon, Fourvière |

La rame de la ligne D est modélisée : lancer `tools/blender/vehicules.py metro_d` (voir [VEHICULES.md](VEHICULES.md)). Le voyageur reste dans sa voiture, car les deux ne communiquent pas.

Vient des données : tracés, position des stations et de leurs accès, couleurs des lignes, terminus.

Choisi pour le jeu, donc non conforme à la réalité :

- **Fréquences** : régulières et provisoires (`INTERVALS`), de 5 h à 0 h 15. Les horaires TCL les remplaceront dès que `reseau.json` les contiendra, sauf pour les funiculaires.
- **Profondeurs** et plan des stations, tous identiques : 12 m sous le sol, plus bas là où deux lignes se croisent.
- **Quais** : latéraux, sauf le quai central de Valmy et de Bellecour (ligne D), conforme à la réalité. La liste est `CENTRAL` dans `prepare_metro.py` ; Grange Blanche y figure déjà, pour quand la station sera construite. Les dimensions (quai de 7 m, voies écartées sur 60 m) sont choisies.
- **Accès** : des ascenseurs, car le sol n'est pas percé. Ils sont déplacés si leur position tombe dans un bâtiment ou sur une chaussée.
- **Tunnels** partout, même où la ligne est à l'air libre ; funiculaires à deux voies, quais de Vieux Lyon F2 décalés de 50 m.
- Rames dessinées par le code.

À la limite de la zone, les rames continuent dans un tunnel fermé et les passagers descendent au dernier arrêt construit.

## Sources (vérifiées le 15/12/2026)

| Donnée | Source | Accès | Licence |
|---|---|---|---|
| Lignes, tracés, arrêts, accès des stations TCL | SYTRAL Mobilités, WFS `data.grandlyon.com` | libre | Licence Ouverte 2.0 |
| Trains (GTFS, du 15/12/2026 au 31/05/2027) | SNCF, `transport.data.gouv.fr` | libre | ODbL |
| **Horaires TCL** (GTFS) | SYTRAL Mobilités, `data.grandlyon.com` | **compte exigé** (réponse 401) | Licence Mobilités |

Citer ces sources dans le jeu. ODbL et Licence Mobilités imposent des conditions de partage des bases dérivées : à relire avant toute diffusion de `reseau.json`.

## Horaires TCL : à faire

Ils manquent : `horaires` vaut `null` pour toutes les lignes TCL. Pour les ajouter :

1. Créer un compte sur <https://data.grandlyon.com>.
2. Télécharger <https://download.data.grandlyon.com/files/rdata/tcl_sytral.tcltheorique/GTFS_TCL.ZIP>.
3. Le déposer dans `data/sources/gtfs/GTFS_TCL.ZIP` et relancer avec `--hors-ligne`, et `--date` si le fichier ne couvre pas le jour par défaut.

La lecture de ce GTFS n'est testée que sur des données fictives. Le script signale les arrêts dont l'identifiant ne correspond pas à ceux du WFS.

L'agrégat régional Oùra, libre, ne contient pas les TCL. Un « GTFS modifié » publié par Google est référencé sur transport.data.gouv.fr, mais son adresse contient une clé : non utilisé.

## Format de `reseau.json`

Positions et tracés en mètres, Lambert 93, sans altitude. Heures en secondes depuis 0 h du jour de service ; au-delà de 86400, c'est la nuit suivante.

- `lignes[nom]` : `type`, `couleur`, `sens` (Aller, Retour), `horaires`.
  - `sens` : `trace`, `arrets` dans l'ordre du parcours, `abscisses` (m le long du tracé), `arrets_hors_trace`.
  - `horaires[direction]` : liste de missions. Départ à l'arrêt `arrets[i]` = `courses[k] + departs[i]` ; arrivée = `courses[k] + arrivees[i]`. Fonction `departs_arret` dans le script.
- `arrets[id]` : un quai, avec `nom`, `x`, `y`, `acces` (entrées de station, métro et funiculaire).
- `gares[code UIC]` : `nom`, `x`, `y`, `passages` (colonnes dans `colonnes_passages`). Arrivée nulle : le train part de là ; départ nul : terminus.

## Contrôles

Jour : mardi 12 janvier 2027, hors vacances de la zone A (calendrier de l'Éducation nationale).

- 4 métros (A, B, C, D), 2 funiculaires (F1, F2), 7 tramways (T1 à T7) ; 42 stations de métro.
- Arrêts à moins de 20 m de leur tracé, sauf funiculaires (43 m : tracé officiel simplifié).
- Conversion Lambert 93 : écart inférieur à 2 cm avec les coordonnées servies par le WFS.

| Gare | Passages | Premier et dernier départ | Intervalle moyen 7-9 h | 10-15 h |
|---|---|---|---|---|
| Part-Dieu | 472 | 05:49 – 23:16 | 2,4 min | 3,3 min |
| Perrache | 334 | 05:31 – 22:05 | 4,6 min | 7,5 min |
| Vaise | 97 | 05:53 – 20:49 | 8 min | 20 min |
| Saint-Paul | 122 | 05:42 – 21:12 | 10,9 min | 25 min |
| Gorge de Loup | 122 | 05:45 – 21:22 | 5 min | 12,5 min |
| Jean Macé | 103 | 05:45 – 22:01 | 6,3 min | 17,6 min |
| Saint-Exupéry TGV | 33 | 06:54 – 21:10 | 40 min | 30 min |

Intervalles toutes directions confondues.

## Limites

- Trains : ni voies, ni tracés dans le GTFS. Autocars exclus. Deux numéros aux mêmes heures et même destination sont conservés ; ce sont sans doute des rames couplées (non vérifié).
- Position des gares : un seul point par gare, pas les quais.
- T4 : INSA - Einstein, Croix-Luizet et IUT Feyssine sont déclarés desservis mais hors du tracé nominal (`arrets_hors_trace`).
- Une station peut avoir deux quais dans un même sens (Charpennes ligne A, Vieux Lyon ligne D) : `arrets` les liste tous deux.
- Rhônexpress, bus et Navigône ne sont pas traités.

## Stations dans la zone construite

Emprise X 841500–842500, Y 6519000–6520000.

| Station | Lignes | Quais : identifiant (X, Y) | Accès |
|---|---|---|---|
| Vieux Lyon Cat. St-Jean | D, F1, F2 | D : 33264 (841964,5 ; 6519478,5), 33265 (841961,0 ; 6519470,3). F1 et F2 : 30211 (841956,7 ; 6519452,5) | 4 |
| Minimes Théâtres Romains | F1 | 30212 (841572,1 ; 6519300,5), 30213 (841574,4 ; 6519295,5) | 1 |
| Fourvière | F2 | 30215 (841559,3 ; 6519688,6) | 1 |
| Bellecour | A, D | A : 30103 (842474,8 ; 6519212,0), 46051 (842493,4 ; 6519204,1) | 9, dont 2 dans la zone |

La zone a été agrandie depuis (X 840000–843000, Y 6519000–6522000) ; cette liste n'a pas été recalculée. Juste en dehors de l'ancienne : quais D de Bellecour (30201 et 30202, 35 à 40 m à l'est), gare Saint-Paul (841981,7 ; 6520139,2, 139 m au nord). Saint-Just, terminus de F1, est aussi hors zone, à l'ouest. Aucun arrêt de tramway dans la zone.

## Tramway dans le jeu

Ligne T1, 9 arrêts : Quai Claude Bernard, Rue de l'Université, Saint-André, Guillotière, Liberté, Saxe - Préfecture, Palais Justice Mairie 3e, Part-Dieu Auditorium, Part-Dieu Vivier Merle. Sur le quai : `E` pour monter ou descendre, `N` pour attendre ou aller à l'arrêt suivant. Commencer sur place : `godot --path jeu -- --zone tramway`.

- Préparation : `tools/rail/prepare_tram.py` écrit `data/transports/tramway.json` (axe, écart des voies, quais, ponts, passages).
- Jeu : `jeu/tram_line.gd` (voie et arrêts), `jeu/tramway.gd` (rames et voyage). Essai : `-- --essai --tram --zone tramway`, qui contrôle aussi que rien n'entre dans le gabarit.
- Rame : celle du train (`jeu/train.gd`, 42 m) dans une livrée inventée. Une rame modélisée reste à faire.
- La plateforme est posée sur le relief maillé du jeu. Sur le Rhône, elle a son propre tablier, à côté du pont routier.
- Part-Dieu : la voie passe en trémie sous le centre commercial. `tools/blender/passages.py` y ouvre le bâtiment, d'après `tramway.json` : après un changement de tracé, régénérer les tuiles traversées.

Choisi ou provisoire :

- horaires : toutes les 7 min en journée, 12 à 15 min sinon, 40 km/h au plus ; remplacés par les horaires TCL s'ils sont dans `reseau.json` ;
- quais latéraux de 44 m partout, larges de 1,6 à 2,9 m selon la place ; dimensions réelles non relevées ;
- poteaux tous les 35 m, sans tenir compte des carrefours.

Perrache n'est pas construit : l'arrêt est sous le centre d'échanges, où le relief décrit l'étage du dessus (5 m trop haut). Les rames franchissent le Rhône puis disparaissent avant ; le voyageur est déposé à Quai Claude Bernard.
