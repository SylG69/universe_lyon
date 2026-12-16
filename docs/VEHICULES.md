# Véhicules : modèles, textures et licences

Ressources pour modéliser voitures, vélos, trottinettes, bus, tramways, métros et trains. Sert à l'étape « Transports » des [spécifications](SPECS.md).

**Piste retenue pour l'instant** : modéliser nous-mêmes les véhicules emblématiques (tramway, métro, TER), prendre des modèles libres pour les voitures, vélos et trottinettes, et des matériaux CC0 pour les surfaces.

Dans le jeu : le train de Fleurieux et les rames des lignes A, C, F1 et F2 sont dessinés par le code (`jeu/train.gd`, `jeu/metro_train.gd`) ; la ligne D utilise la rame modélisée ci-dessous. `jeu/metro_model.gd` charge `data/vehicules/metro_<ligne>.glb` s'il existe, sinon la rame reste dessinée par le code. Aucun modèle externe.

## Générateur

`tools/blender/vehicules.py` dessine chaque véhicule d'après une recette (dimensions, profil, nez, portes, vitres, bogies, bancs, livrée) et écrit `data/vehicules/<nom>.glb`.

```bash
.venv/bin/python tools/blender/vehicules.py metro_d
godot --path jeu --script captures_vehicule.gd -- metro_d   # vues de contrôle dans data/rendus/
```

Repère dans Godot, comme `train.gd` : avant vers -Z, droite vers +X, zéro sur le plan de roulement, 1 unité = 1 m.

| Objet | Origine et usage |
| --- | --- |
| `Voiture_<v>` | Milieu de la voiture, au sol. Voiture 1 devant |
| `Porte_<v>_<rang>_<D ou G>_<Av ou Ar>` | Bas du vantail, sur la peau extérieure ; rang 1 devant, côté droit ou gauche. Ouvrir : écarter de `recul_porte`, puis glisser de `course_porte` vers l'avant (`Av`, -Z) ou l'arrière (`Ar`, +Z) |
| `Bogie_<v>_<b>` | Pivot, au sol ; tourne autour de Y |
| `Essieu_<v>_<b>_<e>` | Centre de l'essieu, enfant du bogie ; tourne autour de X |
| `Phares_Av`, `Feux_Av`, `Phares_Ar`, `Feux_Ar` | À afficher selon le sens de marche |
| `Caisse_<v>_N0`, `Interieur_<v>_N0` | Niveau proche, avec portes, bogies et essieux |
| `Caisse_<v>_N1`, `Caisse_<v>_N2` | Niveaux lointains : caisse seule, portes peintes et fermées |

`course_porte`, `recul_porte` et `distances` (seuils conseillés entre niveaux, en mètres) sont dans la métadonnée `extras` de la racine. **Un seul niveau doit être visible à la fois** : c'est au jeu de le choisir, le .glb les contient tous (`metro_model.gd` s'en charge).

Les couleurs sont portées par les sommets : six matériaux suffisent (laque, mat, métal, vitre, éclairage, feu rouge) et aucune texture n'est utilisée.

## Métro de la ligne D (`metro_d`)

Rame inspirée du MPL 85 : deux voitures sans passage entre elles, sur pneus, sans conducteur, baies vitrées aux quatre extrémités. Livrée inventée : ivoire et pétrole séparés par une vague, portes safran.

| Dimension | Valeur | Source |
| --- | --- | --- |
| Longueur de la rame, d'une voiture | 36,17 m ; 17,934 m | [Ferro-Lyon](http://www.ferro-lyon.net/Metro-sur-pneus/ligne-D/87-040Le-MPL85), [Wikipédia](https://fr.wikipedia.org/wiki/MPL_85) |
| Largeur, hauteur | 2,89 m ; 3,45 m | Les mêmes |
| Plancher, hauteur sous plafond | 1,10 m ; 2,075 m | Ferro-Lyon |
| Entraxe des bogies, empattement | 11,50 m ; 2,00 m | Ferro-Lyon |
| Roues à pneus, roues de secours en acier | 1,005 m ; 0,86 m de diamètre | Ferro-Lyon |
| Portes | 3 par face et par voiture, deux vantaux, passage de 1,30 × 1,90 m | Ferro-Lyon |
| Places assises | 72 (32 et 40), en long depuis 2009 | Ferro-Lyon, Wikipédia |

**Estimé** :

- d'après un [dessin de profil](https://commons.wikimedia.org/wiki/File:MPL85_motrice_profil.svg) et des photos de Wikimedia Commons : position des portes, taille des vitres, forme du nez, courbure des flancs, passages de roues ;
- écart entre voitures (0,30 m), déduit des deux longueurs en supposant que les attelages ne dépassent pas ;
- répartition des bancs (6 places entre les portes, 4 aux extrémités), qui redonne le total réel ; barres, pupitre et appuis simplifiés ;
- voie des pneus (1,98 m), roues de guidage, châssis, et piste de roulement supposée au niveau du rail.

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
