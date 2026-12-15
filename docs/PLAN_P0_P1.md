# Plan P0 / P1 — EZARIA Healthcare System

Établi au lot 00 (2026-12-15) à partir de PRODUCT_SPEC, SYSTEM_ARCHITECTURE, ACCEPTANCE_CRITERIA et de l'audit. **Aucun délai garanti.** Chaque lot se termine par tests réels, preuves, commit local et mise à jour de PROGRESS.md.

## Tranche verticale P0 (priorité absolue)
Données scientifiques → RAG cité → patient synthétique FHIR → interface → évaluation.

| Lot | Contenu P0 | Dépend de | Porte de validation |
|---|---|---|---|
| 01 Acquisition | CLI `catalog/plan/fetch/verify` (`--dry-run`, `--limit`, `--max-bytes`) ; PubMed, Europe PMC, PMC OA, ClinicalTrials.gov v2 ; Synthea (seed) ; registre licences ; quotas **smoke** | 00 | manifestes réels, reprise sans doublon, tests fixtures + smoke réseau |
| 02 Data platform | compose `core` (postgres, qdrant, api, worker) ; bronze/silver/gold ; dédup DOI/PMID/NCT ; quarantaine ; audit log | 01 | `docker compose config`, ingestion idempotente, mesures RAM réelles |
| 03 RAG | baseline lexicale puis BGE-M3/hybride ; génération JSON citée ; vérification des citations ; abstention | 02 + **décision LLM** | Recall@5, MRR, citations résolubles, tests injection |
| 04 Clinique/FHIR | HAPI FHIR R4 ; patients Synthea ; chronologie ; biologie UCUM ; RBAC/Keycloak ; essais (critères, sans éligibilité) | 02 | tests RBAC négatifs, contrats FHIR |
| 05 Vision | **une** tâche (radiographie ou segmentation) sur dataset autorisé ; Orthanc/OHIF ; ou BLOCKED documenté | 02 (parallèle à 04) | métriques réelles par patient, pas de fuite train/test |
| 07 UI | Next.js FR/EN ; parcours P0 sans bouton factice ; statuts réels affichés | 03, 04 | Playwright E2E parcours principal |
| 08 Validation | rapports test/scientifique ; SBOM ; scan dépendances | 03-07 | PASS/FAIL/BLOCKED/NOT RUN prouvés |
| 09 Windows | setup/start/stop/smoke/backup/restore.ps1 ; seed idempotent | 08 | restauration vérifiée |
| 10 Cloud | overlay compose, TLS, scripts Linux ; **après autorisation et paramètres VM** | 09 | smoke HTTPS + rollback, ou BLOCKED |

## P1 (seulement après la tranche verticale)
Lot 06 et extensions : IRM/CT/PET/échographie (feature flags), graphe Neo4j, voix Whisper FR/EN, surveillance simulée, deux établissements + labo fictifs FHIR, présélection explicable d'essais, simulation de scénarios de recherche.

## Blocages et décisions en attente (au 2026-12-15)

| ID | Sujet | Statut | Impact | Action attendue |
|---|---|---|---|---|
| B1 | Fournisseur LLM pour la génération RAG | **DÉCISION REQUISE** avant lot 03 | génération ; la recherche et les citations restent faisables | choisir : modèle local quantifié (6 Go VRAM) ou API externe approuvée (coût + données publiques/synthétiques seulement) |
| B2 | Push vers GitHub | **NON AUTORISÉ** | aucun ; commits locaux | autorisation explicite ; le dépôt distant est **public** |
| B3 | Paramètres VM cloud (hôte, OS, budget, domaine) | **BLOCKED** pour lot 10 | lot 10 uniquement | à fournir avant lot 10 |
| B4 | Datasets contrôlés (MIMIC-IV, MIMIC-CXR, ADNI) | **BLOCKED** par défaut (DUA) | aucun pour P0 | ne pas utiliser |
| B5 | Accès GPU depuis conteneur | **NOT RUN** | vision/embeddings GPU ; repli CPU possible | test au lot 03/05 (pull image CUDA à valider) |
| B6 | Mémoire limitée (8 Go WSL partagés, autres stacks actives) | RISQUE | profils simultanés | voir ADR 0002/0004 |
| B7 | Outils trivy/syft absents | à installer au lot 08 | SBOM/scan | accord d'installation |
| B8 | Médecin référent non recruté | RISQUE permanent | aucune validation clinique possible | aucune revendication clinique |
| B9 | Clé API NCBI / email de contact | optionnel | débit PubMed limité sans clé | fournir hors Git si souhaité |
