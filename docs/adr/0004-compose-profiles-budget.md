# ADR 0004 — Profils Docker Compose et budget

- Statut : Proposé (lot 00) — à confirmer par mesures réelles au lot 02
- Date : 2026-12-15

## Contexte
Plafond WSL : 8 Go RAM / 4 CPU, partagé avec d'autres stacks. GPU 6 Go. 90 Go disque libre. Aucune dépense autorisée.

## Profils proposés

| Profil | Services | RAM estimée* | Lot |
|---|---|---|---|
| `core` | postgres, qdrant, api, worker, web, keycloak, hapi-fhir | ~4,5–5,5 Go | 02-04, 07 |
| `imaging` | orthanc, ohif, worker vision (CPU ou GPU) | ~1,5–3 Go | 05 |
| `graph` | neo4j (optionnel) | ~1–1,5 Go | 06 |
| `voice` | whisper local | ~1–2 Go | 06 |
| `gpu` | surcharge `deploy.resources` NVIDIA pour worker vision / embeddings | VRAM ≤ 6 Go | 03, 05 |
| `observability` | mlflow, langfuse (sans données sensibles) | ~1,5 Go | 08 |

\* **Estimations d'ordre de grandeur, non mesurées.** Les limites `mem_limit` seront fixées après mesure `docker stats` au lot 02.

Règle d'exploitation : `core` seul par défaut ; un profil lourd à la fois en plus de `core`.

## Budget financier
- **0 €** engagé. Uniquement logiciels open source et API publiques gratuites (PubMed, Europe PMC, ClinicalTrials.gov v2).
- Aucun LLM externe payant activé (`LLM_PROVIDER=disabled`). Le choix d'un fournisseur ou d'un modèle local quantifié est une décision à prendre avant la génération RAG (lot 03).
- VM cloud : coûts à chiffrer au lot 10, sur paramètres fournis par Louis.

## Budget disque (objectif, à mesurer)
| Poste | Estimation |
|---|---|
| Images Docker EZARIA | 8–12 Go |
| Smoke data (50 réf., 20 essais, 10 patients, 1 DICOM) | < 200 Mo |
| P0 data (5 000 réf., 1 000 essais, 100 patients, 20–100 examens) | 2–10 Go selon imagerie |
| Modèles (BGE-M3, vision, whisper) | 3–8 Go |
| Marge sauvegardes | 10 Go |
