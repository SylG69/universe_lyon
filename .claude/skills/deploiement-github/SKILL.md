---
name: deploiement-github
description: Build et déploiement GitHub Actions du projet - workflow build-tuiles, releases, échec de CI, ajout d'un export Godot. À utiliser avant de modifier .github/workflows ou pour comprendre pourquoi un build s'est lancé ou non.
---

# Déploiement GitHub

`.github/workflows/build-tuiles.yml` se lance **uniquement quand une pull request est fusionnée dans `main`**. Un push direct ou une pull request fermée sans fusion ne déclenche rien.

Étapes : tests, téléchargement IGN, génération des tuiles simples, release `build-<numéro>` contenant `tuiles-lyon.zip`.

## Livrer

Circuit : `feature/<nom>` → `develop` → pull request vers `main`.

```bash
git switch develop && git pull
git switch -c feature/ma-fonction
# commits au nom de SylG69, sans ligne Co-Authored-By
git push -u origin feature/ma-fonction
git switch develop && git merge --no-ff feature/ma-fonction && git push
gh pr create --base main --head develop
gh pr merge --merge           # déclenche le build : demander l'accord de l'utilisateur avant
gh run watch
gh release list
```

Pas de `--squash` ni de `--delete-branch` de `develop` vers `main` : `develop` est permanente et son historique divergerait de `main`.

## Règles

- Garder `types: [closed]` **et** la condition `merged == true` : l'un sans l'autre ne suffit pas.
- Utiliser `merge_commit_sha`, pas la branche de la pull request.
- Les tuiles texturées ne sont pas construites ici : environ 3 Go d'archives par arrondissement.
- Ne jamais versionner `data/` ni de secret. `github.token` suffit pour les releases.
- Citer l'IGN, et la Métropole de Lyon si ses maquettes sont incluses, dans les notes de release.

## Jeu à télécharger

`.github/workflows/paquet-jeu.yml` exporte le jeu (Windows, Linux) avec `tools/paquet/paquet.py` et publie la release `jeu-<numéro>`. Même déclencheur. Les données viennent de la release `donnees-jeu`, à mettre à jour à la main quand elles changent : voir `docs/PAQUET.md`.
