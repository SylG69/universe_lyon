# Paquet téléchargeable

Le jeu est livré en `.zip` pour Windows et pour Linux : l'exécutable, les données générées, `LISEZMOI.txt` et `CREDITS.txt`. Le joueur décompresse et lance, sans rien installer.

| Étape | Où | Quand |
| --- | --- | --- |
| 1. Générer les données | Sur le PC | Quand la ville, le métro ou les véhicules changent |
| 2. Publier `donnees-jeu.zip` | Release GitHub `donnees-jeu` | Après l'étape 1 |
| 3. Exporter et publier le jeu | GitHub, [paquet-jeu.yml](../.github/workflows/paquet-jeu.yml) | À chaque pull request fusionnée dans `main` |

Les données sont à part car les refaire demande 12 Go de sources et plus d'une heure.

## Publier les données

Après avoir suivi [PIPELINE.md](PIPELINE.md), lancer une fois le jeu avec Godot (`godot --path jeu`) jusqu'à la fin de la préparation des tuiles, puis :

```bash
python tools/paquet/paquet.py donnees   # écrit dist/donnees-jeu.zip
gh release create donnees-jeu dist/donnees-jeu.zip --prerelease --title "Données du jeu" --notes "Utilisées pour fabriquer le jeu."
gh release upload donnees-jeu dist/donnees-jeu.zip --clobber   # les fois suivantes
```

Sans `gh` : page « Releases » du dépôt, nouvelle release avec l'étiquette `donnees-jeu`, y déposer le fichier.

Le script s'arrête si une tuile manque, si elle a changé depuis sa préparation, ou si un JSON contient un `NaN`, que Godot refuse.

## Livrer une version

Fusionner une pull request dans `main`. La release `jeu-<numéro>` contient `universe-lyon-windows.zip` et `universe-lyon-linux.zip`. Sans la release `donnees-jeu`, le workflow échoue et le dit.

## Faire le paquet sur son PC

Installer une fois les modèles d'export de Godot 4.8 (menu Éditeur > Gérer les modèles d'exportation), puis :

```bash
python tools/paquet/paquet.py jeu --systeme windows --godot /chemin/vers/godot   # écrit dist/universe-lyon-windows.zip
```

L'un ou l'autre système s'exporte depuis Windows comme depuis Linux.

## À savoir

- Les tuiles sont livrées déjà préparées (`data/tuiles_pretes/`), sans les `.glb`. Un jeu exporté ne sait pas compresser les photos : préparées chez le joueur, elles prendraient 9,3 Go au lieu de 1,9 Go et bien plus de mémoire vidéo.
- Un nouveau type de fichier lu par le jeu doit être ajouté à `ZONE_FILES` ou `SHARED_FILES` dans [paquet.py](../tools/paquet/paquet.py), et sa source à `CREDITS.txt`.
- L'exécutable Windows n'est pas signé : Windows affiche un avertissement.
- GitHub refuse les fichiers de release de plus de 2 Gio ; le script le vérifie.
- **Avant de diffuser publiquement** : la question des licences reste ouverte (section 5 de [SPECS.md](SPECS.md)), en particulier pour les trains de `rail/voie.json`, tirés de données SNCF sous ODbL.
