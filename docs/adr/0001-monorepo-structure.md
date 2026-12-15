# ADR 0001 — Structure monorepo

- Statut : Accepté (lot 00)
- Date : 2026-12-15

## Contexte
SYSTEM_ARCHITECTURE.md impose un monorepo (web, api, worker, pipelines, infra, scripts, tests, docs, artifacts, data). Le dépôt GitHub cible est vide ; le seul contenu existant est le dossier de spécifications, qu'il faut préserver.

## Décision
- Les documents de référence restent **à la racine, sans modification** (CLAUDE.md et les prompts y font référence par nom).
- Arborescence :

```
apps/web/            Next.js + TypeScript (lot 07)
services/api/        FastAPI + Pydantic, /api/v1, /health/live, /health/ready (lot 02+)
services/worker/     tâches Python asynchrones (lot 02+)
pipelines/           acquisition et transformation bronze/silver/gold (lots 01-02)
infra/compose/       Docker Compose et profils (lot 02, 09)
infra/cloud/         overlay et scripts VM (lot 10)
scripts/             audit, setup, start, stop, smoke, backup, restore (PowerShell + bash)
tests/               tests transverses (hygiène, intégration, E2E)
docs/                audit, ADR, plans, rapports
data/                ignoré par Git sauf data/README.md et data/fixtures/ autorisées
artifacts/           ignoré par Git (rapports bruts, modèles, index)
```

- Chaque composant Python aura son propre `pyproject.toml` + `uv.lock` ; le `pyproject.toml` racine ne porte que l'outillage de dépôt (pytest, ruff).
- Les dossiers ne sont créés qu'au lot qui les implémente, pour ne pas afficher de composants vides.

## Conséquences
Pas de déplacement des specs ; lisibilité de la racine un peu réduite, en échange d'aucune référence cassée.
