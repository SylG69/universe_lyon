# Universe Lyon : pipeline SIG vers moteur de jeu

Complète la partie « Pipeline SIG vers 3D » des [spécifications](SPECS.md).

Objectif : transformer les données ouvertes de Lyon (LiDAR HD, Data Grand Lyon, OpenStreetMap) en un maillage 3D propre et navigable, en 4 étapes :

1. préparation SIG dans QGIS ;
2. génération de la géométrie dans Blender ;
3. optimisation pour le temps réel ;
4. export vers le moteur.

## 1. Préparation et recadrage dans QGIS

Les données brutes (MNT/MNS LiDAR HD au pas de 50 cm, emprises bâties, voirie, fleuves) sont en mètres dans un système projeté. Conserver ces valeurs absolues dans un moteur de jeu provoque du jittering (tremblement des sommets et des collisions).

| Système | Coordonnées à Lyon (ordre de grandeur) |
| --- | --- |
| Lambert 93 (EPSG:2154), référence du projet | X ≈ 842 000 m, Y ≈ 6 519 000 m |
| Lambert CC46 (EPSG:3946), à reprojeter | X ≈ 1 840 000 m, Y ≈ 5 175 000 m |

> **Correction** : le texte d'origine donnait les deux jeux de valeurs comme du Lambert 93. Le second correspond au CC46. Vérifier le système de chaque source avant de croiser les couches.

1. **Définir une tuile pilote** (ex. 500 m × 500 m ou 1 km × 1 km) autour d'un quartier test (Confluence, Presqu'île ou pentes de Fourvière), afin de valider le pipeline avant d'automatiser sur toute la ville.
2. **Reprojeter et découper (Clip)** toutes les couches vectorielles (bâtiments, routes, berges, espaces verts) et raster (MNT sol nu, orthophoto) sur la même emprise exacte en Lambert 93.
3. **Calculer la hauteur du bâti** (attribut `hauteur`) si elle est absente, pour chaque polygone de bâtiment : `hauteur = MNS − MNT`, ou lecture directe du MNH.

   > **Correction** : le texte d'origine soustrayait le MNT au « MNS ou MNH ». Le MNH est déjà une hauteur au-dessus du sol, il ne faut rien lui soustraire.

4. **Translater l'origine vers (0, 0)** : soustraire les coordonnées (X_ref, Y_ref) du centre de la tuile pilote à toutes les géométries, ou noter l'offset exact, pour aligner toutes les tuiles entre elles sans trou ni décalage.
5. **Exporter en formats d'échange propres** :
   - MNT / MNS : GeoTIFF (32-bit float) découpé sur la tuile ;
   - vecteurs (bâtiments, routes, fleuves) : GeoJSON ou DXF / Shapefile, après suppression des géométries invalides et des doublons dans QGIS.

### Récupération directe à l'IGN (voie utilisée)

[`tools/ign/fetch_ign_tiles.py`](../tools/ign/fetch_ign_tiles.py) remplace toute l'étape QGIS : il télécharge les bâtiments, les rues et les cours d'eau (BD TOPO) et le MNT (LiDAR HD) sur la Géoplateforme, et range les tuiles dans `data/` (non versionné). Zone de Lyon : 3 × 3 km, de Vaise à la Presqu'île (1er, 5e, sud du 4e et du 9e, nord du 2e), soit 36 tuiles.

#### Plusieurs zones

Les zones sont décrites dans [`tools/zones.py`](../tools/zones.py) : emprise alignée sur 500 m, `z_offset`, dossier, maquettes disponibles ou non. Les scripts IGN et Blender acceptent `--zone <nom>` (Lyon par défaut) :

```
python tools/ign/fetch_ign_tiles.py --zone fleurieux
python tools/blender/batch_textured_to_glb.py --zone fleurieux
blender --background --python tools/blender/batch_textured_to_glb.py -- --zone fleurieux
```

Fleurieux-sur-l'Arbresle (bourg et halte, 1 × 2 km, `z_offset` 240) est rangée dans `data/zones/fleurieux/`, avec la même organisation que `data/`.

La zone `ligne` n'est pas un rectangle : ses 68 tuiles bordent la voie ferrée entre Lyon et Fleurieux, là où elle est à l'air libre. Elle a besoin de `data/rail/ligne.json` ([FERROVIAIRE.md](FERROVIAIRE.md)), et son relief (1 m) et ses photos (24 cm) sont moins fins.

```bash
python tools/ign/fetch_rail.py
python tools/rail/prepare_metro.py                       # métro : tunnels, stations, accès et passages (docs/TRANSPORTS.md)
python tools/rail/prepare_voie.py                        # voie, quais et trains pour le jeu
python tools/ign/fetch_ign_tiles.py --zone ligne
python tools/blender/batch_textured_to_glb.py --zone ligne
python tools/ign/fetch_ign_tiles.py --zone tramway
python tools/rail/prepare_tram.py                        # avec bpy ; avant les tuiles, qui ouvrent les bâtiments sur la voie
python tools/blender/batch_textured_to_glb.py --zone tramway
python tools/ign/fetch_horizon.py                        # relief lointain, commun à tout le jeu
```

La zone `tramway` (18 tuiles) borde la ligne T1 et demande `data/transports/reseau.json`. Elle est en volumes simples de la BD TOPO : les maquettes du 3e et du 7e ne sont pas téléchargées.

Le jeu réunit les quatre zones en un seul monde, à l'origine de Lyon (`City.SOURCES`).

- Elle est à l'ouest de `GRID_ORIGIN` : les numéros de tuiles en X sont négatifs (`tile_x-4_y55`).
- Hors Métropole, pas de maquettes : volumes simples et ponts de la BD TOPO sous la photo aérienne.
- Étangs étagés : un niveau mesuré par plan d'eau permanent ; les bassins intermittents restent à sec.
- Des abris sous les arbres sont trop hauts : la BD TOPO y a mesuré la cime.

La `hauteur` de la BD TOPO est mesurée depuis le point de sol le plus bas du bâtiment. Le batch utilise donc de préférence `altitude_minimale_toit`.

### Scripts de découpage QGIS (pour d'autres sources)

À lancer dans la console Python de QGIS, dans cet ordre :

1. [`tools/qgis/grid_clip_buildings_geojson.py`](../tools/qgis/grid_clip_buildings_geojson.py) répartit les bâtiments en tuiles GeoJSON et écrit `tiles_offsets.json`, qui décrit toute la grille.
   - Un bâtiment n'est jamais coupé : il est attribué entier à une seule tuile et peut en dépasser.
   - La grille part de `GRID_ORIGIN`, fixe, pour que les numéros de tuiles restent stables.
   - Les tuiles sans bâtiment (parcs, fleuves) figurent au manifeste, pour recevoir leur terrain.
2. [`tools/qgis/grid_clip_mnt.py`](../tools/qgis/grid_clip_mnt.py) découpe le MNT sur cette grille, avec un débord de `MARGIN` mètres.
   - Pour plusieurs dalles LiDAR HD, créer d'abord un raster virtuel (`.vrt`) dans QGIS.
   - Sortie en `.npz` et non en GeoTIFF : le Python de Blender n'a pas GDAL et perdrait le géoréférencement.

Ces deux scripts n'ont pas encore été exécutés dans QGIS.

## 2. Génération du maillage dans Blender

Idéalement piloté par un script Python `bpy`, pour être reproductible sur plusieurs tuiles. Chaque couche a un rôle distinct.

### A. Terrain et fleuves (Rhône et Saône)

- **Terrain (MNT)** : importer le GeoTIFF (addon type BlenderGIS, ou conversion de la grille en maillage/heightmap). Décimer légèrement les zones plates (Presqu'île, berges) en gardant la résolution sur les pentes de Fourvière et de la Croix-Rousse.
- **Lit et niveau d'eau** : projeter le polygone des fleuves sur le terrain pour creuser ou caler les berges, puis créer un plan d'eau distinct à l'altitude de référence du Rhône / de la Saône, afin de gérer les reflets et la transparence dans le moteur.

### B. Voirie et cheminements

- Importer les axes routiers/piétons (GeoJSON / DXF) et les plaquer sur le MNT (Shrinkwrap ou échantillonnage d'altitude).
- Générer des bandes de chaussée/trottoir avec une légère surélévation (~5 à 15 cm) par rapport au terrain, pour éviter le Z-fighting (scintillement des polygones superposés).

### C. Bâtiments modulaires (enveloppe urbaine)

- Extruder chaque emprise selon sa `hauteur`, en séparant murs et toitures en deux material slots (ou deux objets/collections).
- Appliquer une projection UV box / triplanaire automatique sur les murs et toitures, pour assigner des matériaux tuilables (pierre, enduit, tuiles/ardoises) sans déplier à la main des milliers de cubes.
- **Monuments clés** : les isoler de la génération automatique et les remplacer par des maillages dédiés (Fourvière, cathédrale Saint-Jean, ponts, etc.) calés sur les mêmes coordonnées locales.

#### Script d'import

[`tools/blender/import_buildings_geojson.py`](../tools/blender/import_buildings_geojson.py) lit le GeoJSON d'une tuile (Polygon et MultiPolygon), génère les volumes et exporte un `.glb`. Les réglages sont en tête de fichier.

- **Coordonnées** : GeoJSON en EPSG:2154, recentré par `OFFSET_X` / `OFFSET_Y`. Le script refuse les degrés, un autre système déclaré ou un offset oublié.
- **Matériaux** : murs en index 0 (`Mat_Building_Wall`), toitures en index 1 (`Mat_Building_Roof`).
- **UV métriques** : une répétition de texture tous les `UV_SCALE_WALL` / `UV_SCALE_ROOF` mètres. Sur les murs, U suit la longueur réelle de la façade, donc sans étirement sur les façades obliques.
- **Cours intérieures** : les trous des polygones restent ouverts, avec leurs propres murs.
- **Calage sur le relief** : mettre le nom du maillage terrain dans `SNAP_TO_TERRAIN_OBJECT`. Chaque sommet du contour est posé sur le sol, puis enfoncé de `FOUNDATION_DEPTH`. Le toit est à `hauteur` au-dessus du point de sol le plus bas du contour ; le batch utilise l'altitude réelle du toit si elle est connue.
- **Relance** : le résultat précédent (`OBJECT_NAME`) est remplacé.
- **Avertissements** : hauteurs manquantes, points hors terrain et toits incomplets sont comptés en fin d'import.

#### Traitement par lot

[`tools/blender/batch_terrain_and_buildings_to_glb.py`](../tools/blender/batch_terrain_and_buildings_to_glb.py) produit un `Tile_Xnn_Ynn.glb` par tuile, avec les objets `_Terrain`, `_Water`, `_Roads`, `_Bridges` et `_Buildings`. Il réutilise le script d'import pour les bâtiments.

```
blender --background --python tools/blender/batch_terrain_and_buildings_to_glb.py
```

- **Repère** : chaque tuile est centrée sur son propre offset ; le moteur la replace grâce à `tiles_offsets.json`. `Z_OFFSET` est commun à toute la ville.
- **Raccords** : le terrain va d'un bord exact à l'autre de la tuile, donc deux voisines partagent les mêmes points de bord.
- **Eau** ([`terrain.py`](../tools/blender/terrain.py)) : niveau mesuré par le LiDAR, lit creusé de 3 m. Un seul niveau pour toute la zone de Lyon : la Saône et le Rhône y sont à 5 cm près au même niveau (162,28 à 162,33 m). À revérifier avant d'agrandir encore.
- **Relief préparé** ([`leveling.py`](../tools/blender/leveling.py)) : bruit du LiDAR lissé, sauf près de l'eau et des murs. Sous les rues carrossables, l'altitude est lissée le long de l'axe et constante en travers, avec 3 m de raccord. Chemins et escaliers ne sont pas aplanis.
- **Rues** ([`roads.py`](../tools/blender/roads.py)) : largeur BD TOPO, plaquées sur le terrain. Tunnels et projets écartés.
- **Ponts** : tablier et garde-corps, posés sur le terrain aux deux extrémités. Les altitudes BD TOPO des ponts ne sont pas fiables (certaines décrivent le quai).
- **Orientation des faces** : Godot masque les faces vues de dos, Blender non. Contrôler tout nouveau maillage dans Godot.
- **Densité** : `TERRAIN_STEP` règle la maille (2 m par défaut, soit 125 000 triangles pour 500 m).
- **Erreurs** : une tuile en échec n'arrête pas les autres ; la liste des échecs est donnée à la fin.

#### Version texturée (vraies façades)

[`tools/blender/batch_textured_to_glb.py`](../tools/blender/batch_textured_to_glb.py) remplace les volumes simples par les maquettes 3D 2018 de la Métropole de Lyon (Licence Ouverte) : volumes et toits réels, ponts et monuments détaillés avec leurs photos. La photo aérienne IGN est drapée sur le relief. Sortie : `data/export_texture/`.

- Télécharger d'abord les archives `LYON_<n>EME_2018.zip` des arrondissements couverts dans `data/sources/` (environ 3 Go chacune).
- Les maquettes sont en CC46 : conversion par [`projection.py`](../tools/blender/projection.py).
- Les photos sont regroupées en planches de 4096 px : avec une photo par immeuble, Godot perdait des bâtiments et tombait à 3 images/s.
- Les bâtiments de la BD TOPO absents des maquettes sont ajoutés en volumes simples (objet `_Complement_Buildings`).
- **Immeubles** : façades et toitures calculées ([`facades.py`](../tools/blender/facades.py)), sans photo. Le maillage porte des mesures en mètres ; `jeu/facade.gdshader` et `jeu/toiture.gdshader` dessinent étages, fenêtres, volets, boutiques et tuiles calés sur chaque mur. Teintes lyonnaises tirées de l'identifiant de l'immeuble, donc stables. Murs mitoyens aveugles. Aucun fichier externe.
- **Monuments, ponts et tour métallique de Fourvière** (tout objet de plus de 80 m) : photos de la Métropole conservées.
- `--photos` : photos d'avion aussi sur les immeubles. Elles sont prises en biais et un toit voisin cache souvent le mur : [`masking.py`](../tools/blender/masking.py) calcule la direction de l'appareil et repeint les parties cachées.
- Photos trop étirées (moins de 1 pixel par mètre) : remplacées par la pierre calculée de `jeu/wall.gdshader`, sauf les pièces de moins de 4 m² (lampadaires), unies. Le total est affiché en fin de lot.
- `--manquantes` ne génère que les tuiles absentes, pour reprendre un lot interrompu.
- Affichage, jeu et captures : [`jeu/`](../jeu/).

#### Chargement dans le jeu

Toute la ville ne tient pas en mémoire vidéo : avec `--photos`, une tuile dense pèse jusqu'à 800 Mo de photos. Au premier lancement, le jeu prépare chaque tuile dans `data/cache_godot/`, puis charge en arrière-plan selon la distance au joueur :

| Élément | Présent |
| --- | --- |
| Géométrie, simplifiée automatiquement au loin sauf façades calculées | jusqu'à 4 km ; au-delà, relief lointain seul |
| Photos en pleine finesse | tuiles à moins de 90 m |
| Photos au quart, puis au huitième | jusqu'à 600 m, puis au-delà |
| Collisions, par carrés de 100 m | à moins de 130 m |

Les distances sont en tête de `jeu/city_tile.gd`. `FINE_PHOTOS`, dans `jeu/city.gd`, plafonne les photos en pleine finesse à 1,9 Go : à baisser pour une petite carte graphique.

Limites de la version texturée :

- façades d'immeubles plausibles mais inventées : fenêtres, commerces et couleurs ne sont pas ceux de la vraie rue ;
- fenêtres dessinées à plat, sans relief ;
- ombres et voitures imprimées dans la photo du sol, arbres aplatis ;
- murs des quais étirés, car la photo aérienne ne voit pas les parois verticales ;
- le bord nord de la zone peut toucher le 1er arrondissement, non téléchargé.

Limites de la version simple :

- toits plats uniquement ;
- ponts sans piles ni arches, quais en talus, escaliers en pente lisse ;
- environ 0,3 % des points de rue passent sous le terrain, surtout près des murs de soutènement ;
- passages sous immeuble et traboules non percés ;
- sol échantillonné aux sommets du contour seulement : sur une très longue façade en terrain bombé, augmenter `FOUNDATION_DEPTH` ;
- ombrage du terrain calculé tuile par tuile : une légère démarcation peut apparaître aux raccords ;
- testé avec Blender 5.3 (données synthétiques et première zone réelle), pas sous Blender 4.x.

## 3. Optimisation avant l'export moteur

Cible : déplacement fluide à 60 FPS à l'échelle d'une ville.

- **Origine et conventions d'axes** : vérifier l'échelle (1 unité = 1 mètre), appliquer les transformations (Ctrl+A → All Transforms) et connaître le mappage d'axes du moteur cible : Z vers le haut dans Blender et Unreal, Y vers le haut dans Unity et Godot.
- **Collisions séparées** : créer des maillages de collision simplifiés (convex hulls / boîtes) plutôt que d'utiliser les façades détaillées comme mesh collider.
- **LOD et nommage strict** : nommer chaque tuile et sous-objet de façon déterministe, pour faciliter le chargement/déchargement dynamique (streaming) et le batching :
  - `Tile_X01_Y02_Terrain`
  - `Tile_X01_Y02_Buildings`
  - `Tile_X01_Y02_Water`

## 4. Export vers le moteur de jeu

- **Formats recommandés** : glTF 2.0 (`.glb`) ou FBX, selon le moteur et les besoins d'animation/matériaux. Exporter par tuile plutôt qu'en un seul bloc monolithique.
- **Matériaux et lumière** : recréer les shaders finaux (eau, routes mouillées, éclairage nocturne, matériaux triplanar ou world-aligned) directement dans le moteur, en utilisant les textures exportées comme bases (albedo, roughness, normal).

## Personnages

[`tools/blender/personnages.py`](../tools/blender/personnages.py) assemble corps, peau, coiffure, habits et squelette à partir des données MakeHuman, en **CC0** (aucune obligation, même commerciale). Sortie : `data/personnages/<nom>.glb`.

```
python tools/blender/personnages.py --telecharger   # première fois, 270 Mo
```

Une recette de `PERSONNAGES` règle le corps de masculin à féminin sans paliers, le mélange d'origines, la peau, la coiffure et sa teinte, les habits et la taille. Tout habit va sur tout corps : c'est la base du futur éditeur. L'animation est calculée dans `jeu/character.gd`.
