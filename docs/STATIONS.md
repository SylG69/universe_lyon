# Intérieur des stations de métro

Ce que l'on sait des stations, d'où vient chaque information, et la station pilote : Vieux Lyon – Cathédrale Saint-Jean (ligne D). Relevé du 16 décembre 2026.

Générer : `python tools/blender/stations.py` (voir [Station pilote](#station-pilote)).

## Sources et licences

| Code | Source | Contenu utile | Licence |
| --- | --- | --- | --- |
| **S** | SYTRAL Mobilités, WFS `data.grandlyon.com` (couches `tclarret`, accès), repris dans `reseau.json` | Position des quais et des accès, tracés, accessibilité | Licence Ouverte 2.0 |
| **I** | IGN, MNT LiDAR HD (`data/tuiles_mnt`) | Altitude du sol aux accès | Licence Ouverte 2.0 |
| **W** | Wikipédia en français : article de chaque station, de la ligne D, du métro de Lyon, des rames MPL 75 et MPL 85 | Quais, niveaux, accès, architectes, œuvres, quelques dimensions | CC BY-SA 4.0 |
| **O** | OpenStreetMap, par Overpass | Contour des quais, ascenseur, gabarit | **ODbL** |
| **R** | Rue89Lyon, « La station de métro Vieux Lyon », 10 février 2014 | Architectes, ambiance | Droits réservés : faits cités, rien de copié |
| **P** | Six photos de Wikimedia Commons, catégorie « Vieux-Lyon - Cathédrale Saint-Jean (Lyon Metro) » | Matériaux, couleurs, disposition | CC BY-SA 4.0 : regardées, ni copiées ni utilisées en texture |
| **V** | Ville de Lyon, [« De nouveaux ascenseurs pour le réseau »](https://www.lyon.fr/node/923356) | Remplacement des ascenseurs, 2026-2027 | Droits réservés : faits cités |

- Wikipédia s'appuie surtout sur ferro-lyon.net et sur un livre (Autran, 2008). **ferro-lyon.net refuse l'accès automatique (403) : non consulté**, ses chiffres viennent donc de Wikipédia. Structurae refuse aussi (403).
- Le champ `escalator` de S vaut « faux » pour presque toutes les stations A, B et C, et `ascenseur` aussi, alors que W décrit leurs ascenseurs. « Faux » y signifie donc sans doute « non renseigné ». Seul « vrai » est retenu ici.
- **Introuvable pour toutes les stations** : plans cotés, hauteur des volumes, nombre et position exacte des escaliers, escalators et ascenseurs, hauteur des marches. Profondeur connue pour quatre stations seulement.

Les correspondances viennent de W. Dans les tableaux, la source suit la valeur entre parenthèses. « ? » : inconnu. Accès : nombre de bouches selon W, puis nombre de points selon S ; les deux comptent différemment.

## Ligne D

Quais de même longueur supposés, mais aucune source ne la donne, sauf O pour Vieux Lyon. Ascenseurs et escalators présents partout (S). Toutes accessibles (S).

| Station | Profondeur | Niveaux (W) | Quais (W) | Accès W / S | Correspondances | Architecture, matériaux, œuvre |
| --- | --- | --- | --- | --- | --- | --- |
| Gare de Vaise | ? | souterraine, 2 niveaux | latéraux | 4 / 2 | trains | Didier-Noël Petit. Œuvre de Victor Bosch sur le quai d'arrivée (W) |
| Valmy | ? | 2 niveaux | **central** | 3 / 3 | | Pierre Vurpas. 1008 dalles de quai rétroéclairées, bleues ; grand escalier en amphithéâtre (W) |
| Gorge de Loup | ? | mezzanine semi-enterrée | latéraux | 4 / 5 | trains | Lambert et Chamussy. Béton brut, barres de métal courbes (W) |
| **Vieux Lyon** | près de 30 m sous les funiculaires ; mezzanine à près de 21 m sous la rue (W) | 4 : 1, 0, -1, -2 (O) | latéraux (W, O) | 4 / 4 | F1, F2 | Garbit et Pochon (W, R). Pierre beige (W, P), métal, voûte romane, puits de lumière (W, R). Œuvre de Geormillet (W) |
| Bellecour | ? ; sous la ligne A (W) | 3 niveaux | **central** | 10 / 9 | A | Gimbert et Vergely. Œuvre d'Ivan Avoscan (W) |
| Guillotière | ? | 2 niveaux, mezzanine | latéraux | 4 / 4 | T1 | Gérard Waterlot (mezzanine). Œuvre d'I. et O. Giroud (W) |
| Saxe - Gambetta | ? ; **au-dessus** de la ligne B (W) | 2 niveaux | latéraux | 8 / 8 | B | Gimbert et Vergely. Œuvre de Jacques Bouget au plafond (W) |
| Garibaldi | « assez profonde » (W) | 2 niveaux, mezzanine en deux parties | latéraux | 6 / 6 | | Charbonnel (mezzanine). Puits de lumière décoré par Gilles Barracaud (W) |
| Sans Souci | ? | souterraine | latéraux | 7 / 4 | T4 à 300 m | Gimbert et Vergely (W) |
| Monplaisir - Lumière | ? | souterraine | latéraux | 5 / 5 | | Gimbert et Vergely. Puits de lumière ; œuvre de Philippe Poulet (W) |
| Grange Blanche | ? | mezzanine | **central** | 8 / 7 | T2, T5 | Gimbert et Vergely. Œuvre de Nicolas Schöffer, pyramide de verre (W) |
| Laënnec | quai vers Vaise de plain-pied (W) | souterraine | latéraux | 4 / 4 | T6 à 350 m | Dominique Bérard. Grande baie vitrée (W) |
| Mermoz - Pinel | ? | 2 niveaux, mezzanine | latéraux | 3 / 4 | T6 | Jean-René Salagnac. Vert, blanc, jaune (W) |
| Parilly | « implantation profonde » (W) | souterraine | latéraux | 1 / 2 | | Jourda et Perraudin. Arcs, voûtes, piliers inclinés ; toit peint de Patrice Giorda (W) |
| Gare de Vénissieux | ? | 2 niveaux | latéraux | 2 / 3 | T4, T10, trains | Guy Vanderaa. Grande verrière ; œuvre de Max Schœndorff (W) |

## Ligne A

Plan type (W, d'après Autran) : sous la chaussée, deux voies, **deux quais latéraux de 70 m sur 3 m**. Architectes Gimbert et Vergely sauf mention. Ascenseurs partout (W) ; profondeurs inconnues. Correspondances : B à Charpennes, C à Hôtel de Ville, D à Bellecour ; tramways à Charpennes (T1, T4, T9), Gratte-Ciel (T6) et La Soie (T3, T7, T9).

| Station | Écart au plan type (W) | Accès W / S | Décor (W) |
| --- | --- | --- | --- |
| Perrache | | ? / 2 | |
| Ampère - Victor Hugo | quais « très étroits » ; non accessible selon S, accessible depuis 2015 selon W | 2 / 2 | vestiges gallo-romains exposés |
| Bellecour | quais les plus longs du réseau, pour six voitures | 10 / 9 | « Le Soleil », pierre de Bourgogne |
| Cordeliers | passage sous les voies | 6 / 6 | |
| Hôtel de Ville | au-dessus de la ligne C | 6 / 5 | jaune coquille d'œuf |
| Foch | | 4 / 4 | |
| Masséna | | 4 / 4 | |
| Charpennes | passage sous les voies ; ligne B : une voie, un quai | 7 / 5 | panneaux métalliques blancs et rouges |
| République | | 6 / 4 | |
| Gratte-Ciel | passage sous les voies | 6 / 4 | bas-relief d'Armand Avril |
| Flachet | | 6 / 4 | |
| Cusset | 2 niveaux, mezzanine | 4 / 4 | |
| Laurent Bonnevay | en surface, dans un caisson | 2 / 2 | |
| Vaulx-en-Velin La Soie | tranchée couverte, Novae Architectes ; escalators (S) | 3 / 2 | |

## Ligne B

Deux quais latéraux partout, sauf Charpennes (un seul). Ascenseurs partout (W). Correspondances : trains à Part-Dieu, Jean Macé et Gare d'Oullins ; tramways à Part-Dieu (T1, T3, T4), Place Guichard (T1), Jean Macé (T2), Debourg (T1, T6) et Stade de Gerland (T10).

| Station | Profondeur et dimensions (W) | Niveaux (W) | Accès W / S | Architecture, décor (W) |
| --- | --- | --- | --- | --- |
| Brotteaux | quais de 70 m sur 3 m | 2 | 4 / 3 | Gimbert et Vergely |
| Part-Dieu | station de 104 m sur 30 m | 3 | 3 / 4 | Gimbert et Vergely. Gris et jaune coquille d'œuf ; mosaïque de Jean Piton |
| Place Guichard | ? | souterraine | 4 / 4 | Gimbert et Vergely |
| Saxe - Gambetta | ? ; sous la ligne D | 2 | 8 / 8 | Gimbert et Vergely ; escalators (S, un quai) |
| Jean Macé | ? | souterraine | 4 / 4 | Gimbert et Vergely. Mosaïques sur pilier |
| Place Jean Jaurès | ? | souterraine | 4 / 4 | Robert Dussud ; escalators (S, un quai) |
| Debourg | ? | souterraine | 4 / 4 | Christian Drevet. Caissons rétroéclairés |
| Stade de Gerland | ? | 2, mezzanine | 4 / 4 | Eyraud et Traynard. Dalles de pierre claire |
| Gare d'Oullins | **20 m** ; 80 m sur 25 m, quais de 3,80 m | 2, mezzanine | 4 / 4 | Michel Maurice. Corten dehors, doré dedans |
| Oullins Centre | **24 m** | 3 | 2 / 2 | Atelier Schall |
| Saint-Genis-Laval | **15 m** | ? | 1 / 2 | Atelier Zündel Cristea |

## Ligne C

| Station | Position (W) | Quais (W) | Accès W / S | Décor (W) |
| --- | --- | --- | --- | --- |
| Hôtel de Ville | niveau inférieur, sous la ligne A | **un latéral et un central** ; piliers au ras de la voie | 6 / 5 | Œuvres de Ciesla et Dettinger ; escalators (S) |
| Croix-Paquet | **tranchée ouverte** ; ni ascenseur ni accessibilité (W, S) | latéraux, étroits | 2 / 2 | |
| Croix-Rousse | souterraine, 2 niveaux ; escalators (S) | latéraux | 2 / 2 | Fresque de Robert Duran |
| Hénon | souterraine ; escalators (S) | latéraux | 5 / 5 | Mosaïques de Claude Cognet |
| Cuire | **en surface**, une voie | un latéral | 3 / 3 | |

## Gabarit de la rame et du quai (ligne D)

À respecter par le modèle de rame. Ces valeurs sont dans `RAME`, en tête de `tools/blender/stations.py`.

| Grandeur | Valeur | Origine |
| --- | --- | --- |
| Longueur de la rame | 36,1 m, deux caisses (17,93 m par motrice) | Sourcé : W (MPL 85). L'article anglais donne 36,17 m |
| Largeur | 2,89 m | Sourcé : W. O indique un gabarit de 2,90 m |
| Hauteur au-dessus du rail | 3,45 m | Sourcé : W. O indique un gabarit de 3,50 m |
| Hauteur du plancher, donc du quai | 1,10 m | **Déduit** : valeur W de la rame MPL 75 (lignes A et B). Rien trouvé pour la MPL 85 |
| Écartement des rails de sécurité | 1,435 m | Sourcé : W, O |
| Alimentation | 750 V, troisième rail, frotteurs latéraux | Sourcé : W, O |
| Circulation | **à gauche** | Sourcé : W ; confirmé par S (le quai sud dessert le sens vers Vaise) et P |
| Distance entre bords de quai | 6,40 m | Estimé. O donne de 6,5 à 7,6 m selon le bout, trop imprécis ; valeur de `jeu/metro_line.gd` gardée |
| Axe des voies | 1,70 m de part et d'autre | Estimé, comme `jeu/metro_line.gd` |
| Vide entre rame et quai | 5,5 cm | Découle des valeurs précédentes |
| Nombre et position des portes | ? | Non trouvé |

## Station pilote

`data/stations/vieux_lyon.glb` : environ 12 500 triangles, 10 matériaux, 26 surfaces affichables, 3 petites textures calculées.

```bash
python tools/blender/stations.py                  # lit data/transports/reseau.json
python tools/blender/stations.py --data <dossier> # autre dossier de données
python tools/blender/stations.py --sans-osm       # sans aucune valeur d'OpenStreetMap
```

### Réel, déduit, estimé

| Élément | Valeur | Statut |
| --- | --- | --- |
| Position des quais (bout est) et des quatre accès | voir `reseau.json` | Sourcé : S |
| Orientation | -10,4° | Sourcé : S (tracé) ; O donne -10,6° |
| Altitude des accès | Doyenné 169,0 ; Jean-Carriès 169,6 ; Tramassac 171,9 ; Mourguet 171,0 m | Sourcé : I |
| Rue → mezzanine | 21 m, trois escalators | Sourcé : W (« près de 21 m ») |
| Longueur des quais | 90 m | **Sourcé : O (ODbL)** ; 80 m estimés avec `--sans-osm` |
| Ascenseur sud | position, niveaux 1, 0, -1, -2 | **Sourcé : O (ODbL)** ; déplacé avec `--sans-osm` |
| Quais latéraux, deux voies | | Sourcé : W, O |
| Mezzanine → quais | 4,80 m | **Déduit** : 30 m sous les funiculaires, eux-mêmes un niveau au-dessus de la rue (O, P), soit quais vers 143,2 m d'altitude. À 1 ou 2 m près |
| Mezzanine au-dessus des voies, au bout des quais | | Sourcé : P. Le choix du bout **est** est déduit de la position des arrêts (S) |
| Voûte à arcs métalliques, murs de pierre beige, sol gris, rampes suspendues, ouvertures latérales | | Sourcé : P, W. Dimensions estimées |
| Largeur des quais | 4,0 m | Estimé d'après P. O donne 2,5 à 3 m |
| Sens et emplacement des grands escalators, hall, couloirs vers les rues, portillons, ascenseur nord | | **Estimé**, pour relier des points réels |
| Œuvre | panneau neutre, face aux escalators | Emplacement : W. L'œuvre elle-même n'est pas reproduite |

### Repères

Objets vides du `.glb`, enfants de `STATION_vieux_lyon`. Le **-Z** de Godot regarde dans la direction utile. Propriétés lisibles par `get_meta("extras")`.

| Nom | Usage |
| --- | --- |
| `APPARITION_RUE`, `APPARITION_MEZZANINE`, `APPARITION_QUAI_<arret>` | Placer le joueur, au niveau du sol |
| `QUAI_<arret>_OUEST`, `QUAI_<arret>_EST` | Les deux bouts du bord de quai, tournés vers la voie |
| `RAME_<arret>` | Milieu de la rame à l'arrêt, sur le dessus du rail, tourné dans le sens de marche ; gabarit en propriétés |
| `ACCES_DOYENNE`, `_CARRIES`, `_TRAMASSAC`, `_MOURGUET` | Sol de chaque sortie, tourné vers la rue |
| `GRAND_ESCALATOR_1` à `3`, `ESCALATOR_<arret>`, suivis de `_BAS` ou `_HAUT` | Bouts des escaliers mécaniques, tournés vers le haut de la pente |
| `ASCENSEUR_1_RUE`, `ASCENSEUR_1_QUAI`, `ASCENSEUR_2_QUAI` | Devant les portes, qui ne s'ouvrent pas |
| `CORRESPONDANCE_FUNICULAIRES`, `TUNNEL_OUEST`, `TUNNEL_EST`, `OEUVRE_1` | Raccords futurs |
| `LUMIERE_01`… | Lampes ponctuelles sans ombre ; `portee` en mètres |

`<arret>` : 33265 au sud, vers Vaise ; 33264 au nord, vers Vénissieux.

### Percer le terrain

À faire pour entrer sans chargement ni téléportation :

1. Découper le sol et les bâtiments des tuiles à chaque `ACCES_*`. Le hall est au niveau de la rue, **dans le volume du pâté de maisons** : la façade de la maquette doit être ouverte sur 4 m (Doyenné) ou 3 m, et l'intérieur du bâtiment vidé jusqu'à 175,5 m d'altitude.
2. Percer aussi les collisions, sur les mêmes contours.
3. Couper le soleil sous terre : les faces de la station ne font pas d'ombre vers l'extérieur.
4. Ne plus ramener le joueur à la surface quand il passe sous le niveau de la Saône : les quais sont à -16,8 m dans le jeu (voir `player.gd`).
5. Vérifier le dessus des couloirs Tramassac et Mourguet : ils dépassent du terrain par endroits, sous le bâti.

## Corriger le métro simplifié

La branche `feature/metro-tram` dessine toutes les stations sur le même plan. Valeurs réelles à reporter dans `tools/rail/prepare_metro.py` et `jeu/metro_line.gd` :

| Réglage actuel | Valeur réelle | Source |
| --- | --- | --- |
| Vieux Lyon D : rail à 22 m sous le sol | 26,9 m sous la rue du Doyenné, soit 142,1 m d'altitude | déduit de W, I |
| Voie 0 (sens du tracé) à droite | circulation **à gauche** sur tout le réseau | W, S, P |
| Demi-longueur des quais D : 20 m | 45 m à Vieux Lyon | O |
| Demi-longueur des quais A : environ 29 m | 35 m ; davantage à Bellecour | W |
| Quais à 0,95 m, plancher à 1,0 m | 1,10 m | W, pour la MPL 75 |
| Milieu de station au point d'arrêt officiel | à Vieux Lyon, ce point est le **bout est** des quais : milieu 45 m plus à l'ouest | S, O |
| Axe de la ligne D à Vieux Lyon | le tracé officiel passe 14,3 m au nord des quais ; O confirme la position des quais | S, O |
| Deux quais latéraux partout | quai **central** à Bellecour D, Valmy, Grange Blanche ; un latéral et un central à Hôtel de Ville C | W |
| Croix-Paquet souterraine | tranchée ouverte | W |
| Funiculaires à deux voies | une seule voie entre deux quais à Vieux Lyon | W |

Les autres profondeurs (12 m, et 21 m à Bellecour D et Hôtel de Ville) restent des choix : aucune source trouvée.

## Suivi des fichiers externes

| Fichier | Usage | Auteur | Page d'origine | Licence | Modifications |
| --- | --- | --- | --- | --- | --- |

Aucun fichier externe. Géométrie et textures sont calculées par le script. Les textes utilisent la police intégrée à Blender, convertie en maillage : sa licence est à vérifier avant diffusion.

## Questions ouvertes

- **ODbL** : deux valeurs d'OpenStreetMap entrent dans le `.glb` (longueur des quais, ascenseur). Elles sont isolées dans `osm` de la recette, et `--sans-osm` s'en passe. Décision liée à la question des licences de [SPECS.md](SPECS.md), section 5.
- Relevé sur place ou demande de plans à SYTRAL Mobilités : seul moyen de remplacer les dimensions estimées.
