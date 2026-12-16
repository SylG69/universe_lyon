# Fleurieux-sur-l'Arbresle : repères et palette du village

Complète [PIPELINE.md](PIPELINE.md) et [FERROVIAIRE.md](FERROVIAIRE.md). Zone `fleurieux` de [`tools/zones.py`](../tools/zones.py) : bourg et halte, 1 × 2 km, 8 tuiles de 500 m (`tile_x-4` et `tile_x-3`, `y54` à `y57`).

```bash
python tools/ign/fetch_ign_tiles.py --zone fleurieux --manquantes     # 525 s mesurées, 8 tuiles
python tools/blender/batch_textured_to_glb.py --zone fleurieux --manquantes   # 112 s, 8 tuiles
```

Le serveur de l'IGN est lent (30 s à 2,5 min par tuile pour la photo aérienne) : la commande se relance telle quelle.

## Sources consultées

| Page | Résultat | Ce qu'on en a tiré |
| --- | --- | --- |
| [Mairie, « Le village en images »](https://www.fleurieuxsurlarbresle.fr/fr/rb/868948/le-village-en-images) | lue | 12 photos sans légende (église, mairie, école, château, pigeonnier, paysages) |
| [Mairie, « Patrimoine »](https://www.fleurieuxsurlarbresle.fr/fr/rb/883989/patrimoine-70) | lue | mairie et école, château de Bel Air, église, croix de chemin, ouvrages d'art ; inventaire commencé en 1988 par des bénévoles |
| [Mairie, « Histoire et patrimoine »](https://www.fleurieuxsurlarbresle.fr/fr/rb/868883/histoire-et-patrimoine-42) | lue | association Histoire et Patrimoine Fleurinois (2014) ; lavoir de Levy |
| [France-Voyage, photos](https://www.france-voyage.com/villes-villages/photos-fleurieux-sur-l-arbresle-27356.htm) | lue | 6 photos : centre bourg, lavoir de Levy, four à pain du Morillon, points de vue |
| [Altitude Rando, album](https://www.altituderando.com/spip.php?page=album-photo&id_rando=18705) | lue | 50 photos légendées d'une boucle : croix du Morillon, four à pain de Lévy, châteaux du Chêne et Bel-Air |
| [Pays de l'Arbresle, balade](https://www.paysdelarbresle.fr/events/rendez-vous-decouverte-visite-aperitive-balade-autour-de-fleurieux-sur-larbresle/) | lue | église, lavoir, four à pain, château du Chêne (musée de l'outil ancien dans les pavillons), panorama du Poteau |
| [Geneawiki](https://fr.geneawiki.com/wiki/69086_-_Fleurieux-sur-l%27Arbresle) | **refusée (403)** | rien : l'accès automatique est interdit, on n'a pas insisté |

Les textes sont maigres : ils nomment les lieux mais décrivent peu les bâtiments. La forme, les matériaux et les couleurs viennent surtout de l'examen de 9 photos (église, centre bourg, mairie, château, école, pigeonnier et pressoir, lavoir, four, paysage), vues en copie de travail dans le dossier temporaire puis supprimées.

**Droits des images.** Aucune des pages n'indique de licence ; Altitude Rando porte « Photos : BFM » (droits d'auteur). Toutes sont traitées comme protégées : aucune n'est dans le dépôt, utilisée comme texture ou dérivée en texture. Elles n'ont servi qu'à lire des formes et des teintes. Aucune donnée OpenStreetMap n'est utilisée.

## Lieux repérés

Positions en Lambert 93 (EPSG:2154), centre de l'emprise, dans la BD TOPO de l'IGN (Licence Ouverte) ; `cleabs` = identifiant de l'objet. Le **sol** est celui du MNT LiDAR HD.

| Lieu | Position (X, Y) | Sol (m) | Objet BD TOPO (`cleabs`) | Source et état |
| --- | --- | ---: | --- | --- |
| **Église** | 828 210,0 ; 6 527 632,0 | 350,2 | bâtiment `BATIMENT0000000236044657` (nature « Eglise ») ; clocher `CONSPONC0000000013215246` (828 216,8 ; 6 527 631,5 ; pointe à 369,2 m) | photos mairie et France-Voyage. **Modélisée**, voir plus bas |
| Mairie | 828 201,7 ; 6 527 576,7 | 349,6 | bâtiment `BATIMENT0000000236044651` ; zone `SURFACTI0000000209255609` | photo mairie. Façade à fronton triangulaire et horloge |
| Place Benoît Dubost | 828 225,7 ; 6 527 610,7 | 348,5 | zone `SURFACTI0000002008495938` | BD TOPO. Place entre l'église et la mairie |
| Place des Deux Chouettes | 828 160,2 ; 6 527 624,6 | | zone `SURFACTI0000002244511706` | BD TOPO |
| Château Bel-Air | 828 312,1 ; 6 527 132,1 | 341,7 | bâtiment `BATIMENT0000000236044388` (nature « Château », 2 étages, 10,3 m) ; zone `PAIHABIT0000000013232067` | BD TOPO, mairie, Altitude Rando. Le château aux quatre tourelles coniques de la photo « chateau.jpg » est **peut-être** celui-ci : non établi |
| École du Chêne / château du Chêne | 827 912,8 ; 6 527 417,5 | | zone `SURFACTI0000000025926946` (« École Primaire le Chêne ») | **hors de l'emprise** (x < 828 000). Photo d'école : bâtiment ancien à tourelle d'ardoise accolé à une école récente blanche. Lien école-château probable, non établi |
| Halte ferroviaire | 828 848,0 ; 6 528 610,2 | 283,1 | équipement `EQ_RESEA0000000013173219` | BD TOPO. Aucun bâtiment de gare identifiable : voir [FERROVIAIRE.md](FERROVIAIRE.md) |
| Croix | 827 975,3 ; 6 528 211,5 | | `CONSPONC0000000335028233` | BD TOPO, croix de chemin ; à 25 m en dehors de l'emprise |
| Croix | 828 284,6 ; 6 527 993,7 | | `CONSPONC0000000335028805` | BD TOPO, croix de chemin |
| Croix | 828 535,5 ; 6 527 554,2 | | `CONSPONC0000000335028806` | BD TOPO, croix de chemin |
| Cimetière | 828 109,7 ; 6 527 761,5 | | `CIMETIER0000000013224390` | BD TOPO |
| Salle François Baraduc | 828 243,1 ; 6 527 470,3 | | bâtiment `BATIMENT0000000236044593` | BD TOPO |
| Lavoir de Levy, fours à pain de Lévy et du Morillon, croix du Morillon, pigeonnier et pressoir | non trouvés | | aucun | photos et textes, mais **pas de coordonnées** : ces lieux-dits ne figurent pas dans la zone de la BD TOPO |
| Panorama du Poteau | non trouvé | | aucun | texte du Pays de l'Arbresle ; lieu-dit hors zone |

Une des croix est celle du Morillon ou de Lévy : laquelle, on l'ignore.

## Ce que montrent les photos

**Église.** Nef blanche crépie à la chaux (blanc cassé), façade-pignon à faible pente couronnée d'une croix. Portail gothique flamboyant en pierre dorée sculptée, vantaux gris-bleu. Chaînes d'angle et pilastres de la façade en pierre claire à gros blocs ; socle gris-beige. Fenêtres hautes étroites cintrées, oculus rond. Clocher carré crépi aux angles de pierre, abat-son à lamelles, flèche pyramidale d'ardoise. Appentis bas couverts de tuiles rouges. Époque : portail de style gothique tardif sur un édifice repris (l'enduit est récent) ; **aucune date** dans les sources lues.

**Mairie.** Bâtisse de deux niveaux enduite saumon, encadrements de fenêtres et chaînage en pierre claire, volets bleus, porte bleu-vert, fronton triangulaire avec une horloge à chiffres romains, balcon en fer forgé bleu, perron à deux volées.

**Châteaux.** Corps allongé de deux niveaux, enduit rose pâle, volets blancs, quatre tourelles rondes à toit conique d'ardoise surmonté d'une girouette, grande toiture de tuiles patinées de mousse. Mur de clôture en moellons de pierre brune.

**Pigeonnier et pressoir.** Tour carrée crépie en blanc, chaînes et encadrements de pierre dorée, toit pyramidal d'ardoise, porte de bois. Mur crépi clair couronné de tuiles canal et abri ouvert à charpente de bois pour un pressoir. Lieu non identifié.

**Lavoir de Levy et four à pain.** Lavoir : bassins et murets de moellons, au bord d'un étang. Four : petit volume de moellons à joints clairs, toit de tuiles canal vieillies, cheminée de brique, porte de bois.

## Matériaux et teintes du village

Teintes estimées à l'œil sur des photos non étalonnées, assez saturées : à lire comme des ordres de grandeur, à valider sur place. Forme de réglage pour le module des façades et des toits (entrées en sRGB) :

```python
PALETTE_FLEURIEUX = {
    "enduit": {"ocre_dore": "#D9A94F", "saumon": "#E3A98E", "rose_pale": "#E6B9A5", "blanc_casse": "#EAE4D6"},
    "pierre": {"doree": "#C48F46", "claire": "#C2B79C", "moellon": "#8C6A4A", "socle": "#A89F91"},
    "toit": {"tuile": "#964833", "tuile_patinee": "#6B5A3C", "ardoise": "#3C4048"},
    "volets": {"rouge": "#A63D3A", "bleu": "#2F7BC0", "blanc": "#F0EAE0"},
    "porte": {"gris_bleu": "#9DB0BC", "bois": "#9A6A3A"},
}
```

- **Murs** : enduits à la chaux ocre jaune ou saumon sur les maisons anciennes, blanc cassé sur l'église et le pigeonnier ; pierre jaune dorée (nature exacte non précisée par les sources) pour les encadrements, chaînes d'angle et portails ; moellons bruns apparents pour les murs de clôture et les dépendances.
- **Toits** : tuiles canal ou romanes rouge-brun à pente douce, patinées par la mousse ; ardoise sombre réservée aux tourelles, clochers et pigeonniers.
- **Volets** : rouge brique, bleu vif (mairie), blanc.
- La BD TOPO donne aussi des attributs `materiaux_des_murs` et `materiaux_de_la_toiture` (codes à deux chiffres), mais près de 6 bâtiments sur 10 n'en ont pas et la liste des codes n'a pas été vérifiée : à ne pas utiliser en l'état. Le code `10` de la toiture (433 des 588 bâtiments qui en ont un) correspond probablement aux tuiles.

## Église modélisée

[`tools/blender/reperes.py`](../tools/blender/reperes.py) remplace le volume simple de l'église par un modèle propre, avec des matériaux distincts pour les murs (enduit), la pierre, les tuiles et l'ardoise. Le batch texturé l'ajoute à la tuile `x-4_y55` (objet `_Reperes`) et retire le volume BD TOPO de `_Buildings`. Ni texture ni photo : de simples teintes.

| Élément | Origine |
| --- | --- |
| Position, orientation de la nef (−6° par rapport à l'est), emprise | **mesurées** : contour BD TOPO (cadastre, précision annoncée 3 m) |
| Position du clocher, altitude de sa pointe (369,2 m, soit 19 m au-dessus du sol) | **mesurées** : point « Clocher » de la BD TOPO |
| Découpage en nef (7,2 × 10,9 m), chœur et sacristies (14 × 11 m), appentis au sud | **déduit du contour** ; la fonction de chaque volume est supposée |
| Forme : nef à pignon, portail gothique, tour carrée à flèche, chaînes d'angle, croix, appentis | **lue sur photo** |
| Teintes | **lues sur photo** |
| Hauteurs de gouttière (6,2 m) et de faîtage (8,5 m), du chœur (5,0 et 7,0 m), de la flèche (3,3 m) | **estimées** sur photo, à ±1 à 2 m. La BD TOPO donne 3,9 m pour toute l'église : manifestement trop bas, non utilisé |
| Portail (3,2 m de large, 5,2 m de haut), fenêtres, abat-son, pentes de toit | **estimés**, sans cote |
| Façade à l'ouest, portail face à la place des Deux Chouettes | **supposée** : tour à l'est et place à l'ouest, sans orientation donnée par les sources |

En résumé : l'implantation (position, orientation, emprise, hauteur de la pointe du clocher) est mesurée ; les hauteurs des volumes et tous les détails sont estimés. C'est une première approche, pas un relevé.

## Reste incertain

- Date de l'église, de la mairie, des châteaux ; qui est le château du Chêne, et où se trouve le pigeonnier.
- Coordonnées des lavoirs, fours, croix du Morillon et de Lévy : ces lieux-dits sont au-delà de la zone, à ajouter si on l'agrandit.
- Orientation du portail de l'église, forme du toit du chœur, présence d'un bas-côté.
- Teintes exactes : photos retouchées ou saturées, sans repère de couleur.
- Géneawiki n'a pas pu être lu.

## Ajouts à faire dans les autres documents

- `CLAUDE.md` : ajouter `docs/FLEURIEUX.md` aux documents, et `tools/blender/reperes.py` aux outils.
- `docs/PIPELINE.md` : section « Repères modélisés » (`reperes.py`, objet `_Reperes`, filtre `without_replaced` du batch texturé) ; durées de Fleurieux ci-dessus.
- `docs/SPECS.md`, section 5 : aucune donnée OpenStreetMap n'a été utilisée pour Fleurieux. Ajouter une ligne sur la licence des photos du village (non libres : consultation seulement).
- Tableau de suivi des modèles et textures externes (à créer) : aucun modèle ni texture externe pour l'instant.
- Module des façades et des toits de `feature/rendu-corrections` : y charger `PALETTE_FLEURIEUX` pour les bâtiments ordinaires de Fleurieux (non fait ici).

## Suite proposée

1. Brancher `PALETTE_FLEURIEUX` sur le module des façades dès qu'il est fusionné.
2. Modéliser la mairie (façade symétrique, horloge) puis le château Bel-Air (tourelles), dans `reperes.py`.
3. Agrandir la zone vers l'ouest (école et château du Chêne) et vers les hameaux de Lévy et du Morillon pour y poser lavoir, fours et croix.
4. Bâtiment de la halte, avec [FERROVIAIRE.md](FERROVIAIRE.md).
5. Quelques détails de façade de l'église (oculus, vitraux) sans texture externe.
