# Voie ferrée Lyon – Fleurieux-sur-l'Arbresle

Données de la ligne, prêtes pour l'étape « Transports ». Rien n'est encore construit en 3D.

```bash
python3 tools/ign/fetch_rail.py               # environ 1 minute, bibliothèque standard seule
python3 tools/ign/fetch_rail.py --sans-sncf   # données IGN uniquement (Licence Ouverte)
python3 tests/test_rail.py
```

## Trajet

Vérifié dans les horaires SNCF : Fleurieux est desservie par la ligne **C19, Lyon Saint-Paul – Sain-Bel** (tram-train de l'Ouest lyonnais, ligne SNCF Réseau 782000). Il n'y a pas d'autre gare de départ à Lyon.

| Gare | Abscisse (m) | Altitude de la voie (m) |
| --- | ---: | ---: |
| Lyon Saint-Paul | 0 | 174,9 |
| Lyon Gorge-de-Loup | 1 783 | 186,2 |
| Écully-la-Demi-Lune | 3 920 | 211,7 |
| Tassin | 5 680 | 228,6 |
| Le Méridien – La Ferrière | 6 910 | 215,3 |
| Charbonnières-les-Bains | 8 714 | 232,8 |
| Casino – Lacroix-Laval | 9 530 | 243,8 |
| La Tour-de-Salvagny | 11 212 | 266,6 |
| Lentilly-Charpenay | 14 581 | 313,4 |
| Lentilly | 15 984 | 301,8 |
| **Fleurieux-sur-l'Arbresle** | **18 724** | 283,0 |
| L'Arbresle | 22 685 | 230,7 |
| Sain-Bel (terminus) | 25 489 | 243,6 |

- Jour type (mardi 15 décembre 2026) : 80 trains C19 entre Saint-Paul et L'Arbresle ou Sain-Bel, 42 min pour la ligne entière, tous arrêtés à Fleurieux. S'y ajoutent 42 trains C9 (Brignais), communs jusqu'à Écully seulement.
- Vitesse maximale (SNCF) : 80 km/h jusqu'à Gorge-de-Loup, 100 km/h jusqu'à L'Arbresle, 60 km/h ensuite.
- Voie unique sur l'essentiel du parcours : les trains se croisent dans les gares à plusieurs voies.
- Électrification : 1 500 V continu, donc caténaire à prévoir.

## Contrôles

| Contrôle | Résultat |
| --- | --- |
| Longueur Saint-Paul – Sain-Bel | 25,49 km, contre 25,48 km publiés (Wikipédia) et 25,525 km (point kilométrique SNCF) |
| Continuité | 67 tronçons raccordés, aucun trou, un point tous les 10 m au plus |
| Abscisse des gares et points kilométriques SNCF | moins de 40 m d'écart partout |
| Pente | 21 ‰ au plus, en moyenne sur 100 m |
| Distance entre gare et tracé | 0 à 18 m, mesurée au bord du bâtiment ou du quai |

Altitudes BD TOPO écartées : elles se trompent de 3 à 5 m par endroits (sortie du tunnel après Saint-Paul, Casino) et varient brutalement à l'entrée des tunnels. Le profil suit donc le MNT LiDAR HD, lissé, le même sol que celui du jeu. Dans les tunnels et sur les ponts, il relie en ligne droite les deux extrémités : **cette partie est une estimation**.

## Fichier `data/rail/ligne.json`

Lambert 93, mètres. `s` est l'abscisse depuis le heurtoir de Saint-Paul.

| Clé | Contenu |
| --- | --- |
| `points` | `[s, x, y, z]`, dans l'ordre ; `z` est le niveau du sol sous la voie, sans la hauteur du rail |
| `tunnels`, `ponts` | `s_debut`, `s_fin` (4 tunnels, 22 ponts) |
| `voies` | nombre de voies par portion, selon l'IGN |
| `gares` | nom, `s`, position sur la voie, distance au tracé, emprise au sol |
| `passages_a_niveau` | 7 passages à niveau routiers |
| `sncf` | vitesses, exploitation, quais (longueur, début, fin), 3 passages à niveau de plus |
| `horaires` | trains du jour type : arrêts, heures d'arrivée et de départ |
| `controles` | valeurs mesurées et abscisses suspectes |

Les réponses d'origine sont dans `data/rail/brut/`, dont `troncon_de_voie_ferree.geojson` avec toutes les voies parallèles et d'évitement.

## Sources et licences

| Donnée | Source | Licence |
| --- | --- | --- |
| Voies, gares, ponts, tunnels, passages à niveau | IGN BD TOPO (WFS) | Licence Ouverte 2.0 |
| Altitude | IGN MNT LiDAR HD (WMS) | Licence Ouverte 2.0 |
| Vitesses, quais, points kilométriques, exploitation | SNCF open data | **ODbL** |
| Horaires | SNCF, GTFS TGV, Intercités et TER | **ODbL** |

Les données SNCF ne sont pas en Licence Ouverte : elles ont les mêmes contraintes qu'OpenStreetMap. Elles sont isolées dans les blocs `sncf` et `horaires` pour pouvoir être retirées ; ce point rejoint la question des licences de `SPECS.md`. OpenStreetMap n'a pas été utilisé.

## Matériel roulant

Alstom Citadis Dualis, série U 52500, 24 rames, 100 km/h au plus, 1 500 V et 750 V continu.

Source : Wikipédia. Les valeurs suivantes décrivent la famille Dualis et **ne sont pas confirmées pour les rames de Lyon** :

- longueur 42 m (une version de 52 m existe), 4 caisses ;
- largeur 2,65 m (une version de 2,40 m existe) ;
- hauteur 3,35 ou 3,50 m, selon le passage de l'article ;
- 220 places dont 95 assises ; 250 places par rame selon un élu régional cité dans la presse ;
- plancher bas à 38 cm.

## Relief et bâti manquants

**Aucune gare de la ligne ne tombe dans la zone construite** (X 841500–842500, Y 6519000–6520000), et le tracé n'y entre jamais. Le heurtoir de Saint-Paul est à 149 m au nord de sa limite.

| | Jusqu'à Fleurieux | Jusqu'à Sain-Bel |
| --- | ---: | ---: |
| Longueur à couvrir | 18,7 km, dont 17,0 km hors tunnel | 25,5 km |
| Tuiles de 500 m traversées | 49 | 66 |
| Tuiles avec environ 250 m de décor de chaque côté | 97 | 135 |

- À l'ouest de X = 830000 (avant Fleurieux, vers `s` = 15 230), les numéros de tuiles deviennent négatifs : `GRID_ORIGIN` ne doit pas changer, vérifier que les outils l'acceptent.
- Les maquettes texturées de la Métropole ne concernent pas Lentilly, Fleurieux, L'Arbresle et Sain-Bel, hors Métropole : seulement des bâtiments simples IGN.

## Ce qui manque

- **Quais** : hauteur et largeur inconnues ; aucun quai SNCF décrit à Écully, Tassin et Lentilly-Charpenay. Deux positions incohérentes dans la source sont marquées `position_fiable: false`.
- **Tunnels et ponts** : ni gabarit, ni profil réel, ni forme des ouvrages. Les ponts qui passent au-dessus de la voie ne figurent pas dans le fichier.
- **Voies d'évitement** : le tracé suit une seule voie. L'IGN et la SNCF ne placent pas le début de la double voie d'Écully au même endroit (environ 550 m d'écart).
- **Courbes** : polyligne à lisser dans le jeu. Cassure de 27° à `s` = 18 708, à l'entrée de Fleurieux, due à un aiguillage dans les données.
- **Signalisation, caténaire, bâtiments de gare** : non recherchés ou à modéliser.
- **Horaires** : un seul jour type ; week-ends et vacances non extraits. À retélécharger, le fichier SNCF ne couvre que quelques semaines.
