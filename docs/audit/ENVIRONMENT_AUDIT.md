# Audit de l'environnement Windows — lot 00

- **Date** : 2026-12-15 (UTC)
- **Méthode** : commandes en lecture seule (DEPLOYMENT_LOCAL.md) puis `scripts/audit.ps1`, reproductible.
  Rapport JSON brut : `artifacts/audit/env-windows-<horodatage>.json` (hors Git, anonymisé).
- **Aucune installation, aucune modification système, aucun conteneur démarré ou arrêté, aucun prune.**

## 1. Dépôt existant

| Élément | Constat | Preuve |
|---|---|---|
| Dossier local `ezaria_fable/` | Dossier de spécifications seulement (18 `.md` + `prompts/00…10`). Pas de code, pas de dépôt Git avant ce lot. | `Get-ChildItem -Recurse` |
| Dépôt GitHub `speedy237/ezaria_health_care_system` | **Public**, **vide** (taille 0, aucune ref), créé le 2026-12-15. | `git ls-remote` (0 ref), API publique GitHub |
| Prototype existant | Seule la vitrine https://ezaria-preview.netlify.app/fr/ est citée (UI_UX_SPEC) ; ce n'est pas l'application. Aucun code applicatif à préserver. | UI_UX_SPEC.md |
| GitHub CLI | Installé (2.106.1), **non authentifié**. | `gh auth status` |

Conséquence : le dépôt local est initialisé ici (branche `main`), premier commit = specs d'origine non modifiées. **Aucun push** (non autorisé ; le dépôt distant étant public, tout push serait visible publiquement).

## 2. Matériel et OS

| Élément | Valeur |
|---|---|
| OS | Windows 11 Famille, build 26300, x64 |
| CPU | Intel Core i5-12450HX — 8 cœurs / 12 threads ; hyperviseur actif |
| RAM | 15,7 Go ; **~1 Go libre** au moment de l'audit (autres projets actifs) |
| GPU | NVIDIA GeForce RTX 4050 Laptop **6 Go VRAM** (driver 581.86, CUDA driver API 13.0) + Intel UHD |
| Disque | SSD NVMe 477 Go ; C: **90,5 Go libres** |

## 3. Virtualisation et conteneurs

| Élément | Valeur |
|---|---|
| WSL | Version par défaut 2 ; **seule distribution : `docker-desktop`** (pas d'Ubuntu) |
| `.wslconfig` | `memory=8GB`, `swap=4GB`, `processors=4` |
| Docker | Docker Desktop 4.41.2, Engine 28.1.1, Compose v2.35.1 ; VM Docker : 4 CPU, 7,8 Go |
| Runtime GPU Docker | Runtime `nvidia` déclaré. **Accès GPU en conteneur non testé** (nécessiterait de télécharger une image CUDA → NOT RUN) |
| Occupation Docker | 83 images (41 Go, 21 Go récupérables), 49 volumes (18 Go), 4 conteneurs actifs d'autres projets |

Les conteneurs, images et volumes des autres projets ne sont pas touchés. Aucun `prune` sans accord.

## 4. Outils

| Outil | Version | Statut |
|---|---|---|
| git | 2.49.0 | OK (user.name configuré) |
| uv | 0.13.13 | OK — Python 3.12.16 déjà présent via uv |
| Python (PATH) | 3.13.12 (miniconda) | présent ; le projet épingle 3.12 (voir ADR 0003) |
| Node / npm | 24.24.0 / 11.21.3 | OK ; pnpm absent (activable via corepack au lot 07) |
| Java | OpenJDK 21.0.13 (Temurin) | OK — utile pour Synthea (lot 01) |
| make, curl, ssh, winget, choco | présents | OK |
| PowerShell | 5.1 uniquement (pas de pwsh 7) | les scripts doivent rester compatibles 5.1 |
| trivy, syft | absents | requis pour scan/SBOM (lot 08) → installation à valider |
| ollama | absent | — |

## 5. Ports locaux

Ports candidats libres au moment de l'audit : 3000, 5432, 6333, 6379, 7474, 7687, 8000, 8042, 8080, 8180, 9000, 9001, 11434.
Ports déjà publiés par d'autres projets : 127.0.0.1:8766, 127.0.0.1:3334.

## 6. Contraintes déduites

1. **Mémoire** : budget conteneurs ≤ ~7,5 Go (plafond WSL 8 Go), partagé avec les stacks déjà actives. Le profil `core` doit tenir dans ~5 Go ; les profils `imaging`, `graph`, `voice`, `observability` ne seront pas lancés simultanément.
2. **GPU 6 Go** : suffisant pour embeddings (BGE-M3), petits modèles de vision (TorchXRayVision, MONAI), Whisper small/medium ; insuffisant pour un LLM médical de type MedGemma 4B en précision pleine (quantification 4 bits à évaluer) ; exclut les grands modèles.
3. **Disque** : 90 Go libres ; quotas smoke/P0 de DATA_SOURCES.md compatibles, à mesurer à chaque lot.
4. **Performances FS** : pas de distribution WSL Linux → dépôt sur NTFS ; bind mounts plus lents. Acceptable pour le pilote, à réévaluer.
