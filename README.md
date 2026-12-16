# EZARIA — pilote de recherche clinique (TEVUNOR AI)

Assistant de recherche clinique local : dossiers patients **synthétiques** (FHIR), recherche documentaire citée sur sources publiques autorisées, LLM local avec citations vérifiées, imagerie expérimentale (segmentation pulmonaire). **Pilote de recherche, pas un dispositif médical, aucun usage de soins.**

## Démarrer sur un PC Windows

```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1 -Download -WithImaging
powershell -ExecutionPolicy Bypass -File scripts/start.ps1
powershell -ExecutionPolicy Bypass -File scripts/seed.ps1 -Fetch
powershell -ExecutionPolicy Bypass -File scripts/smoke.ps1
```

Puis ouvrir http://localhost:3000. Détails, matériel, URLs, sauvegarde : [docs/RUNBOOK_LOCAL.md](docs/RUNBOOK_LOCAL.md).

## Repères

- Avancement lot par lot, preuves et limites : [PROGRESS.md](PROGRESS.md)
- Décisions d'architecture : [docs/adr/](docs/adr/)
- Validation qualité et sécurité : [docs/evaluation/lot08/VALIDATION_REPORT.md](docs/evaluation/lot08/VALIDATION_REPORT.md)
- SBOM : [docs/sbom/](docs/sbom/)
- Audit de l'environnement : `powershell -ExecutionPolicy Bypass -File scripts/audit.ps1`
