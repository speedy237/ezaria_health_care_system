# ADR 0005 — Acquisition : zone bronze, manifestes et portes de licence

- Statut : Accepté (lot 01)
- Date : 2026-12-15

## Contexte
DATA_GOVERNANCE.md impose : registre machine-readable, statut par défaut REVIEW, ingestion des seules sources APPROVED, bronze immuable, checksums, reprise idempotente, quarantaine. L'audit réseau du lot 01 a montré que l'OA Web Service de PMC (`oa.fcgi`) renvoie **404** : NLM a basculé le sous-ensemble Open Access sur AWS Open Data en août 2026.

## Décisions
1. **Registre** `pipelines/acquisition/registry/sources.json` (versionné), validé au chargement : champs obligatoires, sources `controlled` forcément BLOCKED, APPROVED impossible sans preuve de licence.
2. **Portes d'accès** : `fetch` exige APPROVED + connecteur ; `import-manual` (HAS, INCa) accepté pour REVIEW mais marqué `license_review: pending` ; BLOCKED refusé partout (code retour 3).
3. **Bronze** `data/bronze/<source>/<run_id>/…` : réponses brutes telles que reçues, écriture atomique, réécriture refusée si le contenu diffère. `manifest.jsonl` en ajout seul : entrées `file` (sha256, octets, URL sans secret, requête, run), `record` (identifiant PMID / `SRC:id` / PMCID / NCT / id Patient), `rejected` (raison), `run` (statistiques).
4. **Reprise sans doublon** : identifiants déjà présents ignorés ; checkpoints `_state/` (liste esearch figée pour PubMed, `cursorMark` Europe PMC, `pageToken` ClinicalTrials.gov, clé de génération Synthea).
5. **PMC OA** : bucket public `pmc-oa-opendata` en HTTPS anonyme (aucun compte AWS, aucun coût). Texte intégral JATS uniquement si `license_code ∈ {CC0, CC BY}` d'après les métadonnées PMC (Europe PMC sert seulement de pré-filtre) ; md5 PMC vérifié ; NC/ND/SA et articles rétractés rejetés et journalisés.
6. **Synthea v4.0.0** : jar téléchargé seulement avec `--install-tool`, sha256 vérifié contre le registre ; seed, seed clinicien et date de référence fixes. Reproductibilité vérifiée : deux générations → bundles patients identiques octet pour octet.
7. **Client HTTP** : limitation de débit par source, retry exponentiel (429/5xx, erreurs réseau, corps vide observé sur Europe PMC), `Retry-After` respecté, User-Agent générique sans donnée personnelle, clés API masquées dans les manifestes.
8. **Fixture DICOM** : fantôme CT 128×128 déterministe, étiqueté SYNTHETIC dans les tags, seul fichier de `data/` suivi par Git avec `data/README.md`.

## Conséquences
- Les décisions APPROVED sont des décisions d'ingénierie fondées sur les pages officielles citées ; elles doivent être relues par le propriétaire du projet et ne valent pas avis juridique.
- La déduplication inter-sources (DOI/PMID entre PubMed, Europe PMC et PMC) relève du lot 02 (Silver).
- `--limit` porte sur les nouveaux enregistrements ; pour Synthea, les patients décédés sont aussi exportés, le total peut dépasser `-p`.
