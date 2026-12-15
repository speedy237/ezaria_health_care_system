# ADR 0006 — Plateforme de données : silver et gold dans PostgreSQL

- **Statut** : accepté (lot 02, 2026-12-15)
- **Contexte** : bronze immuable produit au lot 01 (`data/bronze/<source>/manifest.jsonl`, sha256 par fichier). Il faut une couche normalisée, dédoublonnée, rejouable, et une couche prête pour la recherche, dans un budget RAM de 8 Go WSL partagés.

## Décision
1. **Silver = PostgreSQL 16** (image `postgres:16-alpine` épinglée par digest). Tables `documents`, `document_identifiers` (doi/pmid/pmcid → doc), `document_sources`, `trials`, `synthetic_patients` (contrainte `synthetic = true`), `quarantine`, `processed_files`, `ingest_runs`, `audit_log`. Migrations SQL versionnées (`schema_migrations`), sérialisées par verrou consultatif.
2. **Dédoublonnage** par identifiants normalisés (DOI en minuscules, PMID numérique, PMCID `PMC…`). Un enregistrement qui relie deux documents existants les fusionne. Priorité des champs : PMC OA (texte intégral) > PubMed > Europe PMC.
3. **Reprise** : une transaction par fichier bronze ; un fichier est marqué traité (couche, source, chemin, sha256) seulement après succès. Un sha256 différent du manifeste met le fichier en quarantaine sans le marquer, il est donc retenté.
4. **Quarantaine** explicite : checksum, enregistrement invalide (titre manquant, NCT mal formé…), licence PMC hors liste autorisée (CC0, CC BY), enregistrement absent du manifeste.
5. **Gold = chunks dans PostgreSQL** avec offsets exacts (`text[start:end] == chunk`), `tsvector` généré et index GIN pour la recherche lexicale. Re-découpage incrémental par `content_hash`, suppression des orphelins.
6. **Qdrant** démarré (v1.20.4, image non-root, clé API, télémétrie coupée) mais **sans collection** : les embeddings arrivent au lot 03.
7. **Stockage objet** : backend local en lecture seule (`LocalBronzeStore`). Le backend S3/MinIO n'est pas implémenté et lève une erreur explicite, pas de simulation.
8. **Compose `core`** : postgres, qdrant, api exposés sur 127.0.0.1 uniquement ; worker en tâche ponctuelle, bronze monté en lecture seule ; conteneurs applicatifs non-root (uid 10001) ; dépendances Python installées avec `--require-hashes`.

## Mesures (docker stats, au repos, après ingestion)
| Service | RAM mesurée | mem_limit |
|---|---|---|
| postgres | 20–44 Mo | 512 Mo |
| qdrant (sans collection) | 88 Mo | 768 Mo |
| api | 44 Mo | 384 Mo |
| worker (ponctuel) | non résident | 512 Mo |

Base silver+gold : 13 Mo (110 documents, 25 essais, 11 patients synthétiques, 822 chunks). Images : worker 133 Mo, api 150 Mo.

## Conséquences
- Une seule base à sauvegarder pour silver et gold ; recherche lexicale disponible sans service supplémentaire.
- L'API duplique la requête d'inventaire du worker (`inventory_sql.py`) pour éviter une dépendance de paquet ; un test vérifie l'égalité.
- À revoir si le volume dépasse quelques millions de chunks (partitionnement ou moteur dédié).
