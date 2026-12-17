# Universe Lyon : spécifications

Modéliser Lyon en 3D et permettre au joueur de s'y déplacer. Le cœur du projet repose sur deux piliers :

- une **chaîne de production géospatiale**, pour transformer le relief, les fleuves et le bâti en maillage navigable ;
- un **moteur de jeu** calibré pour les grands espaces urbains.

## 1. Spécifications fonctionnelles

### Déplacements et navigation

- Contrôle à la 3e ou 1re personne : marche, course, saut, vélo/trottinette, ou caméra libre d'exploration.
- Gestion des pentes marquées (collines de Fourvière et de la Croix-Rousse), des escaliers/traboules et des traversées de ponts sur le Rhône et la Saône.

### Repérage urbain et quartiers clés

- Zones identifiables et cohérentes : Vieux Lyon, Presqu'île, Fourvière, Croix-Rousse, Part-Dieu, Confluence, berges du Rhône et de la Saône.
- Noms de rues/places, repères visuels et carte/minimap synchronisée.

### Collisions et traversabilité

Séparation claire entre :

- volumes solides : façades, murets, tabliers de ponts, garde-corps ;
- zones franchissables : passages, tunnels, arcades ;
- zones non praticables : eau profonde des fleuves, hors-limites.

### Ambiance, éclairage et temps

- Cycle jour/nuit, avec éclairage public, monuments illuminés et reflets sur l'eau.
- Variations météo simples.

### Interactions et boucles de jeu (selon le genre)

- Points d'intérêt, quêtes/livraisons/photographie/exploration.
- Trafic ou PNJ optionnels.
- Sauvegarde de position et réglages graphiques/contrôles.

## 2. Spécifications techniques

### Système de coordonnées et échelle

- Unité métrique cohérente : 1 unité = 1 mètre.
- Conversion des coordonnées géographiques réelles (Lambert 93 / WGS84) vers un repère local centré sur Lyon (ex. autour de Bellecour ou de la Confluence), pour éviter les imprécisions flottantes à grande distance.

### Découpage spatial et streaming

- Ville découpée en tuiles/chunks chargés dynamiquement selon la position du joueur.
- LOD (Level of Detail) : versions allégées des bâtiments et accessoires lointains.
- Occlusion culling.
- Framerate stable, cible **60 FPS**.

### Pipeline SIG vers 3D

Nettoyer et convertir les données géographiques dans QGIS puis Blender (ou via un script d'import automatisé) afin de générer :

- un terrain propre ;
- des routes/berges alignées ;
- des volumes de bâtiments ;
- des collisions simplifiées (boîtes/enveloppes convexes plutôt que des maillages ultra-denses).

Détail des étapes : [PIPELINE.md](PIPELINE.md).

### Architecture logicielle

Séparer nettement :

1. la couche de données/génération de niveau ;
2. la simulation (mouvements, physique, collisions, éventuelles règles de jeu) ;
3. le rendu.

## 3. Choix technologiques

| Domaine | Options recommandées | Usage dans le projet |
| --- | --- | --- |
| Moteur de jeu | Godot (open-source, léger), Unreal Engine (rendu réaliste, World Partition), Unity (écosystème large, web/mobile/PC) | Déplacements, physique, collisions, streaming de zone et rendu temps réel |
| Préparation 3D & SIG | QGIS, Blender (avec scripts Python), Cesium (si streaming de tuiles 3D géoréférencées) | Traitement des cartes/altitudes, génération/nettoyage des maillages et textures |
| Cible et performance | PC / Web (WebGPU/WebGL) selon le moteur | Prioriser le rendu instancié (façades répétitives, mobilier urbain, arbres) et le baking de lumière |

## 4. Sources des visuels et données de Lyon

Croiser plusieurs sources complémentaires pour reconstruire Lyon fidèlement sans tout sculpter à la main.

### Relief et nuages de points (IGN)

Le programme national **LiDAR HD** couvre la commune de Lyon et fournit des données altimétriques précises : MNT (sol nu), MNS (sur-sol), nuages de points. Elles permettent de restituer fidèlement les pentes de Fourvière et de la Croix-Rousse ainsi que les hauteurs de bâti.

### Bâtiments et urbanisme (Data Grand Lyon / IGN)

Le portail **Data Grand Lyon** propose en Licence Ouverte des jeux de données 3D sur le bâti de la Métropole (contours et volumes de toitures, lignes de faîtage, hauteurs), complétables par les couches bâtiment et voirie de l'IGN.

### Tracé des rues, fleuves et emprises

**OpenStreetMap** et les données ouvertes métropolitaines fournissent le réseau viaire, les ponts, les espaces verts et le tracé du Rhône et de la Saône, pour placer routes, berges et cours d'eau.

### Textures de façades, toits et monuments

- **Banque de textures modulaires** : textures tuilables (pierre dorée lyonnaise, enduits, ardoises/tuiles, pavés, eau) avec cartes de relief/rugosité (normal / roughness), appliquées procéduralement ou par zones.
- **Modélisation dédiée aux monuments** : modéliser à la main dans Blender les lieux emblématiques (basilique de Fourvière, opéra, cathédrale Saint-Jean, ponts majeurs, tours), en s'appuyant sur des photos de référence prises sur place.

## 5. Questions ouvertes

Les points cochés sont décidés, les autres restent à trancher plus tard.

- [x] **Moteur et plateforme** : **Godot 4 sur PC**, décidé le 15 décembre 2026.
  - Raisons : léger, natif sous Linux, importe les `.glb`, scènes et scripts en texte faciles à versionner.
  - Conséquence : le chargement des tuiles autour du joueur est à programmer nous-mêmes.
- [x] **Genre du jeu** : deux modes, décidés le 15 décembre 2026 (voir section 6).
  - **Exploration** : parcourir la ville à pied ou avec les moyens de transport.
  - **Quêtes** : missions, PNJ, police, pompiers, etc.
- [ ] **Licences des données** : quelles obligations si le jeu est distribué ?
  - OpenStreetMap est sous ODbL : attribution et, dans certains cas, partage à l'identique des bases dérivées. Plus contraignant que la Licence Ouverte.
- [ ] **Zone du prototype** : par quel secteur commencer ?
  - Proposition : environ 1 km² sur Vieux Lyon et Fourvière (forte pente, Saône, ponts, bâti dense), pour tester toute la chaîne avant la ville entière.
- [x] **Livrées des véhicules** : **noms et livrées fictifs, modèles et textures sous licence libre**, décidé le 16 décembre 2026.
  - Raison : les marques et logos restent protégés, même sur un modèle 3D libre.
  - Noms à choisir ; détails dans [VEHICULES.md](VEHICULES.md).

## 6. Étapes du jeu

1. [ ] **Balade à pied** dans la zone déjà construite (Vieux Lyon, Fourvière, Saône). Étape en cours, projet dans `jeu/`.
2. [ ] **Transports** : voiture, train, métro, tramway.
   - Les gares, stations de métro et arrêts de tramway doivent être fonctionnels (y entrer, attendre, monter, descendre).
   - Bus : plus tard.
   - Commencé : train entre Saint-Paul et Fleurieux, gares intermédiaires comprises ([FERROVIAIRE.md](FERROVIAIRE.md)).
   - Commencé : métro A, C, D et funiculaires, 13 stations accessibles à pied ([TRANSPORTS.md](TRANSPORTS.md#métro-et-funiculaires-dans-le-jeu)).
   - Commencé : tramway T1, 9 arrêts de Quai Claude Bernard à la Part-Dieu ([TRANSPORTS.md](TRANSPORTS.md#tramway-dans-le-jeu)). Perrache et le reste de la ligne à faire.
3. [ ] **Quêtes** : missions, PNJ, police, pompiers.
4. [ ] **Éditeur de personnage** : genre (homme, femme et autres genres, de façon inclusive), habits, coupe de cheveux, etc.

L'ordre des étapes 2 à 4 n'est pas fixé.
