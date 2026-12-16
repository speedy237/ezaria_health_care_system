# ADR 0012 — Validation qualité et sécurité (lot 08)

- Statut : accepté (2026-12-16)
- Contexte : prompts/08_VALIDATION.md, TESTING_STRATEGY.md ; rapport `docs/evaluation/lot08/VALIDATION_REPORT.md`.

## Décisions

1. **Outils épinglés** : Gitleaks 8.30.1 (historique Git), Trivy 0.77.0 (verrous, configuration, images, SBOM CycloneDX), `npm audit`, axe-core (déjà au lot 07). Exécutés en conteneurs, sans service en ligne ; seules les bases de vulnérabilités publiques de Trivy sont téléchargées. Trivy 0.69.4 (version compromise en mars 2026) n'est pas utilisée.
2. **Pagination FHIR par `_offset` + tri `_id`** au lieu des liens `_getpages` de HAPI, défaillants au-delà de 2 000 résultats sur HAPI 9.0.0.
3. **Validation des identifiants** patient (`^[A-Za-z0-9.-]{1,64}$`) et essai (`^NCT[0-9]{8}$`) au niveau des routes.
4. **Images maison** : `apt-get upgrade` à la construction au-dessus de l'image de base épinglée ; reconstruire régulièrement.
5. **PostgreSQL** épinglé sur 16.16 (nouveau digest), mise à jour mineure sur le volume existant après sauvegarde vérifiée.
6. **Sauvegarde/restauration** : `scripts/backup.ps1` et `scripts/restore.ps1`. Le mode par défaut de la restauration restaure dans des copies et compare au manifeste ; la restauration en place exige `-ConfirmOverwrite`. Sauvegardes dans `backups/` (hors Git, données locales uniquement).
7. **Risques acceptés pour le pilote local** : failles d'images tierces sans correctif publié (HAPI, Orthanc), sous réserve qu'elles restent non exposées (réseau interne ou 127.0.0.1). À réévaluer avant tout déploiement (lot 10).

## Conséquences

- API 0.8.0, worker 0.2.1.
- Les rapports d'analyse d'images ne sont pas une garantie : ils sont datés et doivent être rejoués à chaque mise à jour.
