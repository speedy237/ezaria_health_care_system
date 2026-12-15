# État réel des données acquises

Source : `uv run ezaria-acq verify` exécuté le 2026-12-15 à 12:35 UTC (rapport complet : `data/bronze/_reports/verify-latest.json`, hors Git). Les données elles-mêmes ne sont pas dans Git.

| Source | Statut registre | Enregistrements uniques | Fichiers | Taille sur disque | Licences par enregistrement | Vérification |
|---|---|---|---|---|---|---|
| pubmed | APPROVED | 60 (2 exécutions : 50 + reprise 10) | 4 | 0,65 Mo | niveau source (NLM ; résumés sous copyright éditeurs) | PASS |
| europepmc | APPROVED | 50 | 1 | 0,36 Mo | CC BY 47, CC0 3 | PASS |
| pmc_oa | APPROVED | 10 textes intégraux JATS | 20 | 1,38 Mo | CC BY 9, CC0 1 | PASS |
| ctgov | APPROVED | 25 essais (20 + reprise 5) | 4 | 0,35 Mo | niveau source (ClinicalTrials.gov) | PASS |
| synthea | APPROVED | 11 patients synthétiques FHIR R4 (‑p 10 + 1 décédé) | 13 | 59,6 Mo | synthétique, Apache-2.0 | PASS |
| fixture DICOM | — | 1 fantôme CT synthétique (`data/fixtures/dicom/synthetic_phantom_001.dcm`) | 1 | 33 Ko | synthétique | test pydicom PASS |
| has, inca | REVIEW | 0 (import manuel disponible) | — | — | — | — |
| orphadata, tcia, clinvar, civic, opentargets, gdc, brats, ptbxl | REVIEW | 0 | — | — | — | — |
| mimic_iv, mimic_cxr, adni | BLOCKED | 0 | — | — | — | — |

**Total bronze : ~62,4 Mo.** Quotas smoke de DATA_SOURCES.md atteints : 50 références (et plus), 20 essais (et plus), 10 dossiers synthétiques (et plus), 1 fixture DICOM synthétique.

Requêtes (premier scénario oncologie, `pipelines/acquisition/src/ezaria_acq/config.py`) :
- PubMed : `"breast neoplasms"[MeSH Terms]`, 2021–2026, avec résumé — 80 812 résultats disponibles.
- Europe PMC : `"breast cancer"`, Open Access, CC BY ou CC0, 2021–2026 — 218 971 résultats.
- ClinicalTrials.gov : condition `breast cancer` — 17 111 études (API 2.0.5, données du 2026-12-14).
- Synthea : seed 20261215, date de référence 2026-12-01, Massachusetts.
