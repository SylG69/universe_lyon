# Véhicules : modèles, textures et licences

Ressources pour modéliser voitures, vélos, trottinettes, bus, tramways, métros et trains. Sert à l'étape « Transports » des [spécifications](SPECS.md).

**Piste retenue pour l'instant** : modéliser nous-mêmes les véhicules emblématiques (tramway, métro, TER), prendre des modèles libres pour les voitures, vélos et trottinettes, et des matériaux CC0 pour les surfaces.

Aujourd'hui, le seul véhicule du jeu est la rame du train de Fleurieux, dessinée par le code (`jeu/train.gd`), sans modèle externe.

## Modèles 3D

Liste issue de recherches fournies le 16 décembre 2026 ; les licences n'ont pas été revérifiées. Sur les sites communautaires, **la licence change d'un modèle à l'autre**.

| Véhicule | Sources à explorer | Réalisme |
| --- | --- | --- |
| Voitures | [Kenney Car Kit](https://kenney.nl/assets/car-kit) (CC0), Poly Pizza, Sketchfab | Faible à moyen ; Kenney a un style très stylisé |
| Vélos | VTT de [Mint](https://mint.gg) (CC0 annoncée, GLB, environ 18 500 triangles), Sketchfab | Bon |
| Trottinettes | Trottinette de Mint (CC0 annoncée, GLB) ; Sketchfab : un modèle simple annoncé CC0, des modèles électriques détaillés souvent avec attribution | Bon de près pour Mint ; le modèle simple convient au loin |
| Bus (plus tard) | Sketchfab, Meshy, packs communautaires | Variable |
| Tramway | Sketchfab, Meshy, modèles communautaires | Variable, souvent stylisé |
| Métro | Sketchfab, modèles génériques CC0 (Mint) | Moyen à bon, pour le décor |
| Train | Sketchfab, Free3D, Meshy, packs ferroviaires | Variable |
| TER | Très peu de modèles réalistes et juridiquement simples | À modéliser ou adapter |

## Vélos et trottinettes

- **Variantes** : partir d'un seul modèle de vélo et le décliner (ville, VTT, électrique, cargo, avec panier). Moins de fichiers à charger, même impression de diversité.
- **Finesse** : 18 500 triangles conviennent à un vélo proche ou conduit par le joueur. Pour les vélos garés en nombre, prévoir une version allégée et un affichage par instances.
- **Vélo en libre-service**, inspiré du Vélo'v sans le copier :
  - vélo de ville à cadre ouvert, panier avant, garde-boue, système de verrouillage ;
  - teinte rouge ou sombre, proche de l'ambiance locale ;
  - ni le nom, ni le logo, ni la livrée d'origine. Noms fictifs possibles, disponibilité non vérifiée : Rhône Vélo, LyonCycle (MétroVélo écarté : sans doute déjà pris à Grenoble) ;
  - états : disponible, attaché à une station, couché, endommagé, en réparation.

## Textures et matériaux

| Source | Contenu | Licence |
| --- | --- | --- |
| [ambientCG](https://ambientcg.com) | Asphalte, marquages routiers, métal, plastique, caoutchouc | CC0 |
| [Poly Haven](https://polyhaven.com) | Matériaux, ciels HDRI, quelques modèles | CC0 |
| Mixos | Agrégateur, reprend notamment les deux précédents | CC0 annoncée, à vérifier à la source |

Usages : carrosseries, vitres, rails, quais, chaussées.

## Marques et livrées

Une licence libre, même CC0, porte sur les droits d'auteur du fichier. Elle ne donne aucun droit sur ce qu'il représente : logo, marque, livrée (SNCF, TCL, Vélo'v, constructeurs automobiles) ou design protégé.

Règles :

- s'inspirer des formes réelles, sans logo ni nom de marque ;
- rester assez générique pour les voitures ;
- inventer les compagnies et leurs livrées.

**Décidé le 16 décembre 2026** : noms et livrées fictifs, modèles et textures sous licence libre uniquement.

## Avant d'ajouter un fichier externe

1. Lire la licence sur la page du modèle lui-même. Écarter les usages non commerciaux (NC) et les interdictions de modifier (ND) tant que la diffusion du jeu n'est pas décidée.
2. Retirer logos et noms de marque du modèle et de ses textures.
3. Remplir une ligne du tableau de suivi et conserver le fichier de licence à côté du modèle, dans le même commit que l'ajout.
4. Contrôler l'échelle (1 unité = 1 m), l'orientation des faces et le nombre de matériaux, puis regarder le résultat dans Godot.

## Suivi des licences

| Fichier | Véhicule ou usage | Auteur | Page d'origine | Licence | Attribution à afficher | Modifications | Téléchargé le |
| --- | --- | --- | --- | --- | --- | --- | --- |

Aucun fichier externe pour l'instant.
