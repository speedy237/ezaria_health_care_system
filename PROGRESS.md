# Journal initial
Aucun lot exécuté par ce dossier de prompts. Aucun téléchargement, test ni déploiement effectué. Remplir: date, lot, statut, commit, tâches accomplies, commandes exécutées, preuves, défauts, blocages, décisions, prochaines tâches. Ne jamais effacer les blocages non résolus.

---

## Lot 00 — Audit et initialisation

- **Date** : 2026-12-15
- **Statut** : PASS (porte de validation atteinte), avec blocages listés ci-dessous
- **Commits** : `1990745` import des specs d'origine non modifiées ; commit d'initialisation du lot 00 (voir `git log`)
- **Push distant** : aucun (non autorisé)

### Tâches accomplies
- Lecture de l'intégralité du dossier : CLAUDE.md, MASTER_PROMPT, PRODUCT_SPEC, SYSTEM_ARCHITECTURE, DATA_SOURCES, DATA_GOVERNANCE, CLINICAL_SAFETY, CLINICAL_RAG_SPEC, MULTIMODAL_SPEC, AI_MODEL_REGISTRY, TESTING_STRATEGY, UI_UX_SPEC, DEPLOYMENT_LOCAL/CLOUD, ACCEPTANCE_CRITERIA, TASK_PLAN, prompts 00-10.
- Inspection du dépôt : dossier local = specs seules ; dépôt GitHub `speedy237/ezaria_health_care_system` **public et vide**. Aucun code à préserver ; specs conservées intactes à la racine.
- Audit Windows non destructif → `docs/audit/ENVIRONMENT_AUDIT.md` ; script reproductible `scripts/audit.ps1` (+ `scripts/audit.sh` pour la VM, non exécuté).
- Initialisation : Git local (`main`), `.gitignore`, `.gitattributes`, `.editorconfig`, `.env.example` (sans secret), `pyproject.toml` + `uv.lock` (outillage), `.python-version`, `data/README.md`.
- ADR 0001 (monorepo), 0002 (runtime Docker Desktop/WSL2), 0003 (versions), 0004 (profils Compose et budget — proposé).
- Plan P0/P1 et registre des blocages : `docs/PLAN_P0_P1.md`.
- Tests de base : `tests/test_repo_hygiene.py`, `tests/test_audit_script.py`.

### Commandes exécutées (reproductibles)
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/audit.ps1 -Quiet
uv lock
uv sync --group dev
uv run --group dev pytest
uv run --group dev ruff check tests
```
Commandes d'audit ponctuelles : `Get-CimInstance` (OS/CPU/GPU), `Get-PSDrive`, `Get-PhysicalDisk`, `nvidia-smi`, `wsl --status`, `wsl -l -v`, `docker version`, `docker compose version`, `docker info`, `docker ps`, `docker images`, `docker system df`, `netstat -ano`, `git ls-remote`, API publique GitHub.

### Preuves
- Rapport brut anonymisé : `artifacts/audit/env-windows-*.json` (hors Git).
- pytest : voir section « Résultat des tests » ci-dessous (résultat réel de la dernière exécution).

### Résultat des tests
- 2026-12-15, Windows 11 / Python 3.12.16 / pytest 9.2.0 : `uv run --group dev pytest -q` → **39 passed, 0 failed, 0 skipped**.
  Une exécution antérieure, avant la mise à jour de ce fichier, donnait 38 passed / 1 failed (`test_progress_keeps_blockers_section`, attendu).
- `uv run --group dev ruff check tests` → All checks passed (après correction PLW1510).
- Couverture : hygiène du dépôt (specs préservées, livrables présents, `.gitignore`, aucun `.env`/donnée suivi, `.env.example` sans valeur sensible, motifs de secrets) et exécution réelle de `scripts/audit.ps1` avec contrôle d'anonymisation. **Aucun test fonctionnel clinique : aucun service n'existe encore.**

### Dépendances installées
- Uniquement l'environnement virtuel local `.venv/` (pytest, ruff ; versions exactes dans `uv.lock`). Python 3.12.16 était déjà présent. **Aucune installation système**, aucun conteneur démarré, aucun téléchargement de données ou de modèle.

### Environnement constaté (résumé)
Windows 11 Famille build 26300 ; i5-12450HX 8C/12T ; 15,7 Go RAM ; RTX 4050 Laptop 6 Go ; 90,5 Go libres sur C: ; Docker Desktop 4.41.2 (Engine 28.1.1, Compose 2.35.1, runtime nvidia déclaré) ; WSL2 plafonné à 8 Go / 4 CPU, sans distribution Ubuntu ; git 2.49, uv 0.13.13, Node 24.24, Java 21 ; PowerShell 5.1 seulement.

### Blocages (ne pas effacer tant que non résolus)
- **B1 — LLM de génération** : DÉCISION REQUISE avant le lot 03 (modèle local quantifié sur 6 Go VRAM vs API externe approuvée, données publiques/synthétiques uniquement).
- **B2 — Push GitHub** : NON AUTORISÉ ; dépôt distant public ; `gh` non authentifié.
- **B3 — VM cloud** : BLOCKED (paramètres non fournis) — lot 10.
- **B4 — MIMIC-IV / MIMIC-CXR / ADNI** : BLOCKED par défaut (DUA).
- **B5 — GPU en conteneur** : NOT RUN (nécessite le pull d'une image CUDA).
- **B6 — Mémoire** : risque ; 8 Go WSL partagés avec d'autres stacks actives ; ~1 Go libre côté hôte lors de l'audit.
- **B7 — trivy/syft absents** : installation à valider au lot 08.
- **B8 — Médecin référent non recruté** : aucune validation clinique possible.
- **B9 — Clé NCBI** : optionnelle, à fournir hors Git.

### Limites
- Estimations RAM/disque de l'ADR 0004 non mesurées (mesure prévue au lot 02).
- `scripts/audit.sh` écrit mais non exécuté (aucun hôte Linux autorisé).
- Aucun fichier Compose produit à ce lot (profils proposés seulement) ; aucune image Docker épinglée.

### Décisions
ADR 0001-0003 acceptées ; ADR 0004 proposée.

### Prochaines tâches (lot 01, non démarré)
CLI d'acquisition Python (`catalog/plan/fetch/verify`), connecteurs PubMed/Europe PMC/PMC OA/ClinicalTrials.gov v2, Synthea seed, registre licences machine-readable, quotas smoke.
