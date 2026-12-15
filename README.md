# Dossier Fable — EZARIA
Copier ces documents dans un dossier de spécifications du dépôt (CLAUDE.md à la racine ou fusionner avec instructions existantes). Transmettre MASTER_PROMPT.md, puis prompts/00 à 10 un par un; demander lecture des autres documents. Les fichiers sont des spécifications et prompts, pas le logiciel construit. Le modèle ou agent doit avoir accès au terminal pour exécuter les tâches. Windows local puis VM Linux supposée; paramètres réels à confirmer avant déploiement. Les liens sources sont points d'entrée et les droits doivent être vérifiés. Prioriser données publiques autorisées et synthétiques. Ne pas transmettre de secrets ou dossiers patients au modèle. Voir ACCEPTANCE_CRITERIA.md pour la recette.

## État du dépôt (lot 00)
Pilote de recherche, **pas un dispositif médical**. Seul le lot 00 (audit et initialisation) est réalisé : aucun service applicatif n'existe encore.
- Audit : `docs/audit/ENVIRONMENT_AUDIT.md` — relancer avec `powershell -ExecutionPolicy Bypass -File scripts/audit.ps1`
- Plan et blocages : `docs/PLAN_P0_P1.md` ; décisions : `docs/adr/` ; journal : `PROGRESS.md`
- Tests de base : `uv sync --group dev` puis `uv run --group dev pytest`
