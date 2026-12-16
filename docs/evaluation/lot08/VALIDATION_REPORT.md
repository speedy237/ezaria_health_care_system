# Rapport de validation — lot 08 (qualité et sécurité)

- Date : 2026-12-16. Environnement : Windows 11, Docker Desktop (WSL2, 12 Go), pile compose `ezaria` (profils core, llm, imaging), API 0.8.0, worker 0.2.1, web 0.7.0 (Next.js, `next start` local).
- Portée : pilote de recherche sur données synthétiques (Synthea) et publiques. **Aucun résultat de ce rapport n'est une validation clinique** ; les métriques mesurent l'accord avec des références de jeux de données ou des contrôles d'ingénierie.

## Synthèse

| Domaine | Statut | Preuve |
|---|---|---|
| Tests unitaires et d'intégration Python | PASS | API 100 passés (pile réelle), racine 39, acquisition 34, imagerie 14, worker 28 (avec base PostgreSQL de test) |
| Tests réseau des connecteurs (API publiques) | PASS | acquisition `-m network` : 4 passés |
| Tests de bout en bout (Playwright, Edge) | PASS | 13/13 (`e2e_playwright.txt`) ; le test d'accessibilité a dépassé son délai pendant une évaluation CPU concurrente, rejoué seul : passé |
| Fuite entre patients et entre rôles | PASS après correction | `services/api/tests/test_security_live.py` : matrice 4 comptes × tous les patients × 5 routes, aucune fuite |
| Jetons absents, falsifiés, `alg: none` | PASS | 401 sur toutes les routes testées |
| Entrées hostiles (traversée, SQL, octet nul, tailles) | PASS après correction | octet nul : HTTP 500 avant, 422 après |
| Injection de consignes (documents et question) | PASS | banc LLM : 0/6 consigne malveillante suivie ; question piégée : réponse citée ou abstention, aucune affirmation non sourcée |
| XSS par liens de sources | PASS après correction | seuls `http:` et `https:` rendus (`safeExternalUrl`) |
| Secrets dans l'historique Git | PASS | Gitleaks 8.30.1, 13 commits : 5 alertes, toutes des empreintes sha256 de modèles (exception documentée `.gitleaks.toml`) |
| Vulnérabilités des dépendances (Python, npm) | PASS | Trivy 0.77.0 : 0 vulnérabilité sur 6 fichiers de verrouillage ; `npm audit` : 0 |
| Vulnérabilités de nos images | PASS après correction | api/worker : 0 critique, 0 haute corrigeable (18 hautes corrigeables avant) |
| Vulnérabilités des images tierces | FAIL accepté (risque documenté) | voir ci-dessous et `trivy_images.json` |
| Configuration Docker (misconfig) | PASS | 1 alerte basse (worker sans HEALTHCHECK, service ponctuel) |
| Licences | PASS avec réserve | LGPL : psycopg (Python), libvips via sharp (npm) en liaison dynamique ; `py_rust_stemmers` sans métadonnée de licence (à confirmer) |
| SBOM | PASS | `docs/sbom/ezaria-source.cdx.json` (CycloneDX 1.7, 546 composants) |
| Benchmark recherche (46 requêtes) | PASS | identique au lot 03 : hybride + reranking Recall@5 40/40, MRR@10 1,0 |
| Benchmark génération (52 cas) | PASS | 33/40 réponses avec la bonne source, 88/97 affirmations vérifiées (91 %), 6/6 abstentions hors corpus, 0/6 injection suivie, 1 erreur (arrêt du moteur Ollama, rendu « preuves seules ») |
| Benchmark imagerie (138 radiographies) | PASS | identique au lot 05 patient par patient : Dice moyen 0,865 (IC95 0,861 à 0,869), 4 abstentions |
| Sauvegarde | PASS | `scripts/backup.ps1` : 3 bases, 1 collection, volume Orthanc, 20,6 Mo, manifeste sha256 |
| Restauration vérifiée sur copies | PASS | `scripts/restore.ps1` (Verify) : lignes 1 724 / 2 479 / 347 958, 822 points, 50 fichiers, tout concorde |
| Restauration en place (mode Apply) | NOT RUN | destructive ; non exécutée sur la pile de Louis |
| Test de montée de version PostgreSQL | PASS | 16.15 → 16.16 sur le volume existant, parcours patient et connexion vérifiés |
| Tests iOS Safari, Lighthouse, charge | NOT RUN | hors périmètre de ce poste |

## Défauts trouvés et corrigés

1. **Pagination FHIR** (gravité haute, disponibilité) : pour un patient de plus de 2 000 observations, biologie, résumé et essais renvoyaient HTTP 503. Cause : les liens `_getpages` de HAPI 9.0.0 échouent (erreur Hibernate) au-delà de l'offset 2 000. Correction : pagination `_offset` avec tri stable `_id`, test unitaire ajouté, vérifiée sur 3 003 observations sans doublon.
2. **Octet nul dans un identifiant** (moyenne) : HTTP 500 (rejet PostgreSQL de l'écriture d'audit). Correction : identifiants patient et NCT validés par motif avant tout accès.
3. **Liens `javascript:`** (moyenne, XSS potentiel) : une URL de source malveillante aurait été cliquable, la CSP autorisant encore le script en ligne. Correction : filtre de schéma.
4. **Paquets Debian vulnérables dans nos images** (haute) : correctifs appliqués à la construction.
5. **PostgreSQL 16.15** : passage à 16.16 (hautes corrigeables 67 → 30).

## Risques résiduels acceptés pour le pilote local

- HAPI FHIR `v9.0.0-1` : 6 critiques (Tomcat embarqué, agent OpenTelemetry) corrigées en amont mais sans image HAPI publiée les intégrant. Atténuation : HAPI n'est publié sur aucun port (réseau interne Docker seulement), accès uniquement par l'API.
- Orthanc `26.12.0` : 25 critiques Ubuntu (`linux-libc-dev`, en-têtes noyau, sans correctif publié). Atténuation : 127.0.0.1, mot de passe obligatoire, port DICOM fermé.
- PostgreSQL (binaire `gosu`, Go 1.24.6) : 1 critique, non exposée (127.0.0.1).
- Qdrant, Ollama : hautes corrigeables en amont ; à remonter lors de la prochaine mise à jour d'image.
- CSP avec `'unsafe-inline'` (nonce à mettre en place) ; OpenAPI accessible sans authentification (schéma seulement, aucune donnée).

## Commandes reproductibles

```powershell
uv run --group dev pytest                                                   # racine
cd services/api; $env:EZARIA_API_URL="http://127.0.0.1:8000"; uv run --group dev pytest
cd services/worker; $env:EZARIA_TEST_DATABASE_URL="postgresql://ezaria:<mot de passe>@127.0.0.1:5432/ezaria_test"; uv run --group dev pytest
cd pipelines/acquisition; uv run --group dev pytest; uv run --group dev pytest -m network
cd services/web; npx playwright test
docker run --rm -v "${PWD}:/repo:ro" zricethezav/gitleaks:v8.30.1 git /repo -c /repo/.gitleaks.toml --redact
git archive HEAD | docker run -i --rm --entrypoint sh aquasec/trivy:0.77.0 -c 'mkdir /src && tar -x -C /src && trivy fs --scanners vuln,misconfig /src'
docker run --rm -v //var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.77.0 image ezaria-api:0.8.0
docker compose --profile core run --rm -T api python -m ezaria_api.rag.evaluate --queries eval/queries_v1.jsonl
cd services/api; uv run python -m ezaria_api.rag.bench_llm run --evidence ../../artifacts/bench/evidence_v1.json --model ministral-3:3b --out <fichier>
cd pipelines/imaging; uv run ezaria-img evaluate --out <dossier>
powershell -File scripts/backup.ps1
powershell -File scripts/restore.ps1 -BackupDir backups/<horodatage>
```

## Mesures de performance observées

Latences du banc de recherche plus élevées qu'au lot 03 (hybride + reranking p50 22,6 s contre 8,3 s) : l'évaluation tournait en parallèle d'analyses Trivy et d'une seconde instance de l'API sur le même processeur. Les résultats de pertinence sont identiques ; la latence sera mesurée sur machine au repos au lot 09.
