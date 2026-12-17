# Journal initial
Aucun lot exécuté par ce dossier de prompts. Aucun téléchargement, test ni déploiement effectué. Remplir: date, lot, statut, commit, tâches accomplies, commandes exécutées, preuves, défauts, blocages, décisions, prochaines tâches. Ne jamais effacer les blocages non résolus.

---

## Lot 00 — Audit et initialisation

- **Date** : 2026-12-15
- **Statut** : PASS (porte de validation atteinte), avec blocages listés ci-dessous
- **Commits** : `1990745` import des specs d'origine non modifiées ; commit d'initialisation du lot 00 (voir `git log`)
- **Push distant** : aucun (non autorisé)

### Tâches accomplies
- Lecture de l'intégralité du dossier : CLAUDE.md, MASTER_PROMPT, PRODUCT_SPEC, SYSTEM_ARCHITECTURE, DATA_SOURCES, DATA_GOVERNANCE, CLINICAL_SAFETY, CLINICAL_RAG_SPEC, MULTIMODAL_SPEC, AI_MODEL_REGISTRY, TESTING_STRATEGY, UI_UX_SPEC, DEPLOYMENT_LOCAL/CLOUD, ACCEPTANCE_CRITERIA, TASK_PLAN, prompts 00-10.
- Inspection du dépôt : dossier local = specs seules ; dépôt GitHub `speedy237/ezaria_health_care_system` **public et vide**. Aucun code à préserver ; specs conservées intactes à la racine.
- Audit Windows non destructif → `docs/audit/ENVIRONMENT_AUDIT.md` ; script reproductible `scripts/audit.ps1` (+ `scripts/audit.sh` pour la VM, non exécuté).
- Initialisation : Git local (`main`), `.gitignore`, `.gitattributes`, `.editorconfig`, `.env.example` (sans secret), `pyproject.toml` + `uv.lock` (outillage), `.python-version`, `data/README.md`.
- ADR 0001 (monorepo), 0002 (runtime Docker Desktop/WSL2), 0003 (versions), 0004 (profils Compose et budget — proposé).
- Plan P0/P1 et registre des blocages : `docs/PLAN_P0_P1.md`.
- Tests de base : `tests/test_repo_hygiene.py`, `tests/test_audit_script.py`.

### Commandes exécutées (reproductibles)
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/audit.ps1 -Quiet
uv lock
uv sync --group dev
uv run --group dev pytest
uv run --group dev ruff check tests
```
Commandes d'audit ponctuelles : `Get-CimInstance` (OS/CPU/GPU), `Get-PSDrive`, `Get-PhysicalDisk`, `nvidia-smi`, `wsl --status`, `wsl -l -v`, `docker version`, `docker compose version`, `docker info`, `docker ps`, `docker images`, `docker system df`, `netstat -ano`, `git ls-remote`, API publique GitHub.

### Preuves
- Rapport brut anonymisé : `artifacts/audit/env-windows-*.json` (hors Git).
- pytest : voir section « Résultat des tests » ci-dessous (résultat réel de la dernière exécution).

### Résultat des tests
- 2026-12-15, Windows 11 / Python 3.12.16 / pytest 9.2.0 : `uv run --group dev pytest -q` → **39 passed, 0 failed, 0 skipped**.
  Une exécution antérieure, avant la mise à jour de ce fichier, donnait 38 passed / 1 failed (`test_progress_keeps_blockers_section`, attendu).
- `uv run --group dev ruff check tests` → All checks passed (après correction PLW1510).
- Couverture : hygiène du dépôt (specs préservées, livrables présents, `.gitignore`, aucun `.env`/donnée suivi, `.env.example` sans valeur sensible, motifs de secrets) et exécution réelle de `scripts/audit.ps1` avec contrôle d'anonymisation. **Aucun test fonctionnel clinique : aucun service n'existe encore.**

### Dépendances installées
- Uniquement l'environnement virtuel local `.venv/` (pytest, ruff ; versions exactes dans `uv.lock`). Python 3.12.16 était déjà présent. **Aucune installation système**, aucun conteneur démarré, aucun téléchargement de données ou de modèle.

### Environnement constaté (résumé)
Windows 11 Famille build 26300 ; i5-12450HX 8C/12T ; 15,7 Go RAM ; RTX 4050 Laptop 6 Go ; 90,5 Go libres sur C: ; Docker Desktop 4.41.2 (Engine 28.1.1, Compose 2.35.1, runtime nvidia déclaré) ; WSL2 plafonné à 8 Go / 4 CPU, sans distribution Ubuntu ; git 2.49, uv 0.13.13, Node 24.24, Java 21 ; PowerShell 5.1 seulement.

### Blocages (ne pas effacer tant que non résolus)
- **B1 — LLM de génération** : DÉCISION REQUISE avant le lot 03 (modèle local quantifié sur 6 Go VRAM vs API externe approuvée, données publiques/synthétiques uniquement).
- **B2 — Push GitHub** : NON AUTORISÉ ; dépôt distant public ; `gh` non authentifié.
- **B3 — VM cloud** : BLOCKED (paramètres non fournis) — lot 10.
- **B4 — MIMIC-IV / MIMIC-CXR / ADNI** : BLOCKED par défaut (DUA).
- **B5 — GPU en conteneur** : NOT RUN (nécessite le pull d'une image CUDA).
- **B6 — Mémoire** : risque ; 8 Go WSL partagés avec d'autres stacks actives ; ~1 Go libre côté hôte lors de l'audit.
- **B7 — trivy/syft absents** : installation à valider au lot 08.
- **B8 — Médecin référent non recruté** : aucune validation clinique possible.
- **B9 — Clé NCBI** : optionnelle, à fournir hors Git.

### Limites
- Estimations RAM/disque de l'ADR 0004 non mesurées (mesure prévue au lot 02).
- `scripts/audit.sh` écrit mais non exécuté (aucun hôte Linux autorisé).
- Aucun fichier Compose produit à ce lot (profils proposés seulement) ; aucune image Docker épinglée.

### Décisions
ADR 0001-0003 acceptées ; ADR 0004 proposée.

### Prochaines tâches (lot 01, non démarré)
CLI d'acquisition Python (`catalog/plan/fetch/verify`), connecteurs PubMed/Europe PMC/PMC OA/ClinicalTrials.gov v2, Synthea seed, registre licences machine-readable, quotas smoke.

---

## Lot 01 — Acquisition des données

- **Date** : 2026-12-15 (interrompu le matin par une perte de connexion du poste, repris l'après-midi)
- **Statut** : PASS (porte de validation atteinte), limites listées ci-dessous
- **Commits** : `53dcd0e` (code avant tests) puis commit de clôture du lot 01 (voir `git log`)
- **Push distant** : aucun (non autorisé)

### Tâches accomplies
- Vérification réelle des API (sondes du 2026-12-15) : PubMed E-utilities, Europe PMC REST (réponses vides intermittentes constatées → retry), ClinicalTrials.gov API 2.0.5, PMC OA. **L'OA Web Service PMC (`oa.fcgi`) renvoie 404** ; bascule sur le bucket public AWS `pmc-oa-opendata` (HTTPS anonyme, sans compte ni coût), qui fournit `license_code` et md5 par article.
- Registre machine-readable `pipelines/acquisition/registry/sources.json` : 18 sources ; 5 APPROVED (pubmed, europepmc, pmc_oa, ctgov, synthea) avec preuves de licence ; 10 REVIEW ; 3 BLOCKED (MIMIC-IV, MIMIC-CXR, ADNI).
- Paquet `pipelines/acquisition` (Python 3.12, `uv.lock`) : CLI `ezaria-acq catalog | plan | fetch | verify | import-manual | synth-dicom`, options `--dry-run`, `--limit`, `--max-bytes`, `--query`, `--ids`, `--install-tool`.
- Connecteurs PubMed, Europe PMC, PMC OA (porte de licence CC0 / CC BY), ClinicalTrials.gov v2, Synthea v4.0.0 (jar sha256 vérifié), import manuel HAS/INCa (revue des droits `pending`), fixture DICOM synthétique.
- ADR 0005 ; état réel des données : `docs/data/DATA_REGISTRY_STATUS.md` ; mode d'emploi : `pipelines/acquisition/README.md`.

### Commandes exécutées (reproductibles, depuis `pipelines/acquisition`)
```powershell
uv sync --group dev --extra dicom
uv run ezaria-acq catalog
uv run ezaria-acq plan --quota smoke
uv run ezaria-acq fetch --source pubmed --quota smoke
uv run ezaria-acq fetch --source europepmc --quota smoke
uv run ezaria-acq fetch --source ctgov --quota smoke
uv run ezaria-acq fetch --source pmc_oa --quota smoke
uv run ezaria-acq fetch --source pubmed --limit 10        # reprise
uv run ezaria-acq fetch --source ctgov --limit 5          # reprise
uv run ezaria-acq fetch --source synthea --quota smoke --dry-run
uv run ezaria-acq fetch --source synthea --quota smoke    # puis relancé : idempotent
uv run ezaria-acq synth-dicom --out ..\..\data\fixtures\dicom\synthetic_phantom_001.dcm
uv run ezaria-acq verify
uv run pytest -q
uv run pytest -m network -q
uv run ruff check src tests
```

### Preuves et résultats des tests
- `uv run pytest -q` (hors ligne) : **29 passed, 4 deselected** (Python 3.12.16, pytest 9.2.0). Couvre : registre et portes d'accès (REVIEW/BLOCKED refusés, contrôlé ≠ APPROVED), limite, reprise sans doublon (aucun PMID re-téléchargé), dry-run sans écriture, retry 429/503 et abandon, `--max-bytes`, pagination ctgov et Europe PMC, corps vide, porte de licence PMC OA, md5 PMC, candidats depuis Europe PMC, détection d'altération, immuabilité bronze, masquage des clés, fixture DICOM déterministe.
- `uv run pytest -m network -q` (API réelles, dossier temporaire) : **4 passed**.
- `ruff check` : All checks passed. Tests racine : 39 passed.
- Smoke réel : `ezaria-acq verify` → **PASS** sur les 5 sources : 60 références PubMed (toutes avec résumé), 50 Europe PMC, 10 textes intégraux PMC OA (CC BY 9, CC0 1), 25 essais, 11 patients Synthea ; aucun doublon, aucun checksum en écart. Bronze total ~62,4 Mo.
- Reproductibilité Synthea : deux générations avec le même seed → 11 bundles patients identiques octet pour octet.
- Les fichiers de test simulent la forme des API ; leurs contenus sont synthétiques.

### Coût / stockage réels
- 0 € dépensé. Téléchargements : jar Synthea 201 Mo (outil, hors Git, `artifacts/tools/`) ; données 62,4 Mo (hors Git).
- Tailles mesurées par enregistrement (base des estimations du plan) : PubMed ~10,6 Ko, Europe PMC ~7,1 Ko, PMC OA ~138 Ko, ctgov ~12 Ko, Synthea ~5,4 Mo par patient → quota P0 estimé à ~0,9 Go au total, dont ~550 Mo Synthea.

### Défauts rencontrés et corrigés
- Premier téléchargement du jar corrompu (deux reprises concurrentes après la coupure) : sha256 en écart détecté, fichier rejeté, re-téléchargé, sha256 conforme.
- Raison d'arrêt PubMed erronée (« liste épuisée » au lieu de « limite atteinte ») : corrigée.

### Limites
- Les statuts APPROVED sont des décisions d'ingénierie fondées sur les pages officielles ; **relecture par Louis attendue**, ce n'est pas un avis juridique. Aucun entraînement de modèle autorisé sur les résumés.
- HAS et INCa : import manuel prêt mais **aucun document importé** (revue des droits document par document à faire).
- TCIA et Orphadata : restent en REVIEW, aucune sélection faite (prévue aux lots 05 et 06).
- Pas de déduplication inter-sources (PubMed ↔ Europe PMC ↔ PMC) : lot 02.
- Quotas P0 non lancés (smoke uniquement), conformément à « commencer par les quotas smoke ».

### Blocages
- B1 à B9 du lot 00 inchangés.
- Aucun nouveau blocage. NCBI_API_KEY toujours optionnelle (débit 3 req/s suffisant au smoke).

### Prochaines tâches (lot 02, non démarré)
Compose `core` (postgres, qdrant, api, worker) ; silver/gold avec déduplication DOI/PMID/NCT, quarantaine, validation de schéma ; mesures RAM réelles.

## Lot 02 — Plateforme de données

- **Date** : 2026-12-15
- **Statut** : PASS (porte de validation atteinte), limites listées ci-dessous
- **Commit** : commit de clôture du lot 02 (voir `git log`)
- **Push distant** : aucun (non autorisé)

### Tâches accomplies
- `compose.yaml` racine, profil `core` : postgres 16.15, qdrant 1.20.4, api FastAPI, worker. Images épinglées par digest, ports sur 127.0.0.1, conteneurs applicatifs non-root, secrets via `.env` ignoré par Git (`scripts/init-env.ps1` les génère sans les afficher).
- `services/worker` (`ezaria-worker`) : migrations SQL, indexation bronze, silver normalisé et dédoublonné (DOI/PMID/PMCID, fusion inter-sources), quarantaine, reprise par fichier, gold (chunks à offsets exacts + index lexical tsvector/GIN), inventaire.
- `services/api` : `/health/live`, `/health/ready` (vérifie réellement Postgres et Qdrant, 503 sinon), `/api/v1/status` (capacités non livrées annoncées « unavailable »), `/api/v1/inventory`.
- ADR 0006 (plateforme silver/gold) ; ADR 0004 complété avec la RAM mesurée.

### Commandes exécutées (depuis la racine)
```
powershell -File scripts/init-env.ps1
docker compose --profile core config --quiet
docker compose --profile core build
docker compose --profile core up -d postgres qdrant api
docker compose --profile core run --rm worker run-all     # 2 fois : idempotence
docker compose --profile core down ; docker compose --profile core up -d   # persistance (sans -v)
```

### Preuves et résultats
- Ingestion réelle du bronze du lot 01 : 110 documents (10 en texte intégral PMC OA, fusionnés avec leurs notices Europe PMC), 120 liens document-source, 25 essais, 11 patients synthétiques, 0 quarantaine, 0 observation non-UCUM.
- Gold : 822 chunks (721 documents, 101 essais), 822/822 offsets exacts vérifiés en SQL ; requête lexicale « HER2 trastuzumab » renvoie des résultats classés.
- Second `run-all` : 0 fichier retraité, 0 chunk recalculé, totaux identiques (idempotence PASS).
- Après `down`/`up` : `/health/ready` = ready (schéma 0001, Qdrant HTTP 200), totaux identiques (persistance PASS).
- Tests worker : 25 passés (18 unitaires + 7 d'intégration sur une base PostgreSQL dédiée `ezaria_test` : migrations idempotentes, double ingestion, fusion par enregistrement pont, interruption `--max-files` puis reprise, quarantaine checksum/titre/licence avec retentative, source non approuvée non ingérée, gold incrémental).
- Tests API : 4 passés (services absents rapportés en 503, aucune capacité non livrée annoncée, requête d'inventaire identique au worker).
- Tests racine : 39 passés. Ruff : aucun défaut (worker, api).
- Recherche de secrets : aucune valeur de `.env` présente dans les fichiers suivis ou à suivre.

### Coût / stockage réels
- 0 €. RAM au repos : postgres 20–44 Mo, qdrant 88 Mo, api 44 Mo. Base 13 Mo. Images worker 133 Mo, api 150 Mo ; postgres déjà présent, qdrant 204 Mo téléchargés.

### Défauts rencontrés et corrigés
- Worker en conteneur : `IndexError` sur la résolution de la racine du dépôt ; chemins pris des variables d'environnement.
- Parseur JATS : expression de résumé mal formée, test `or` sur des éléments ElementTree remplacé par `is None`.

### Limites
- Pas d'authentification avant le lot 04 : l'API n'est publiée que sur 127.0.0.1 et n'expose que des agrégats.
- Qdrant sans collection ni embeddings (lot 03).
- Backend S3/MinIO non implémenté (erreur explicite).
- Requête d'inventaire dupliquée entre worker et API (égalité testée).
- Les tests d'intégration exigent `EZARIA_TEST_DATABASE_URL` (sinon ignorés, signalé par pytest).
- Avertissement de dépréciation Starlette sur `httpx` dans le TestClient, sans effet sur les tests.

### Blocages
- B1 à B9 inchangés. **B1 (LLM de génération) doit être tranché avant le lot 03.**

### Prochaines tâches (lot 03, non démarré)
Embeddings et collections Qdrant, recherche hybride lexicale + vectorielle, RAG avec citations ; dépend de la décision B1.

## Lot 03 — RAG clinique (retrieval)

- **Date** : 2026-12-15
- **Statut** : PASS pour la porte « l'API répond à des requêtes réelles sur corpus autorisé ; rapport retrieval et citations ». **Génération désactivée : décision B1 en attente** (pas de mock).
- **Commit** : commit de clôture du lot 03 (voir `git log`)
- **Push distant** : aucun (non autorisé)

### Tâches accomplies
- Modèles locaux verrouillés : Qwen3-Embedding-0.6B int8 (embedding) et bge-reranker-v2-m3 int8 (reranking), Apache-2.0, révisions et sha256 dans `services/api/models/models.lock.json`.
- `ezaria_api.rag` : index Qdrant incrémental, recherche lexicale, dense, hybride (RRF) et reranking, filtres (type, catégorie, année, rétractation), citations vérifiées, abstention, garde-fous anti-injection, adaptateur LLM local uniquement (désactivé).
- API : `POST /api/v1/search`, `POST /api/v1/ask`, `/api/v1/status` calculé à partir de l'état réel (modèles, collection, LLM).
- Jeu d'évaluation `services/api/eval/queries_v1.jsonl` (46 requêtes FR/EN), rapport `docs/evaluation/RAG_EVAL_lot03.md` et JSON brut.
- ADR 0007.

### Commandes exécutées (depuis la racine)
```
cd services/api ; uv run python scripts/fetch_models.py --dest ../../artifacts/models ; cd ../..
docker compose --profile core build api
docker compose --profile core up -d api
docker compose --profile core run --rm -T api python -m ezaria_api.rag.index
docker compose --profile core run --rm -T api python -m ezaria_api.rag.evaluate --queries eval/queries_v1.jsonl > docs/evaluation/rag_eval_lot03.json
cd services/api ; uv run python scripts/render_eval.py ../../docs/evaluation/rag_eval_lot03.json ../../docs/evaluation/RAG_EVAL_lot03.md
$env:EZARIA_API_URL="http://127.0.0.1:8000" ; uv run --group dev pytest -q -m live
```

### Preuves et résultats
- Téléchargement : 1,7 Go depuis Hugging Face (dépôts publics, sans jeton), 4 sha256 vérifiés.
- Indexation : 822/822 chunks en 672 s ; seconde exécution 0,1 s (7 métadonnées mises à jour, aucun recalcul).
- Évaluation (annotation IA non experte, known-item) : MRR@10 lexical 0,452 (EN 0,639, FR 0,265), dense 0,988, hybride 0,768, hybride+rerank 1,0 ; Recall@5 hybride+rerank 40/40.
- Abstention : 6/6 requêtes hors corpus ; 1 fausse abstention sur 40 (q05-fr, score 0,291 pour un seuil de 0,30).
- Citations : 230/230 vérifiées (identifiant présent, offsets identiques au texte source).
- Tests API : 24 unitaires passés, 10 tests sur la stack réelle passés (recherche 3 modes, FR vers sources EN, filtres essais, rétractation exclue, abstention, `evidence_only` sans LLM, injection). Tests racine : 39 passés. Ruff : aucun défaut.

### Coût / stockage réels
- 0 €. Modèles 1,7 Go (`artifacts/models`, hors Git). Image api 366 Mo. Qdrant 9 Mo disque.
- RAM au repos après requêtes : api 2,27 Go (limite 3 Go), qdrant 102 Mo, postgres 44 Mo.

### Défauts rencontrés et corrigés
- Une revue systématique recevait aussi la catégorie « review » : catégorie la plus précise retenue, métadonnées Qdrant mises à jour sans recalcul.

### Limites
- Génération de réponse indisponible tant que B1 n'est pas tranché ; détection de conflits entre sources indisponible sans génération.
- Reranking lent sur CPU (p50 8,3 s) ; dense p50 476 ms.
- Jeu d'évaluation petit et facile, rédigé par une IA : ne prouve pas l'exactitude clinique. Revue médicale requise (B8).
- Seuil d'abstention non calibré sur un jeu séparé.
- Post-filtrage de la voie lexicale (suffisant à l'échelle du pilote).
- Pas d'authentification avant le lot 04 (API sur 127.0.0.1).

### Blocages
- B1 — LLM de génération : tranché le 2026-12-16 (voir lot 03 bis).
- B5 (GPU en conteneur) devient utile pour accélérer le reranking.
- B6 (mémoire) : l'api utilise désormais ~2,3 Go.
- B2, B3, B4, B7, B8, B9 inchangés.

### Prochaines tâches
- Lot 03 bis, après décision B1 : brancher le LLM choisi et mesurer la fidélité des réponses.
- Lot 04 : dossier clinique FHIR synthétique et authentification.


## Lot 03 bis — Génération de réponses citées (décision B1)

- Date : 2026-12-16. Statut : **terminé** (expérimental, non validé cliniquement).
- Décision : Ministral 3 3B local (Apache-2.0) via Ollama sur GPU, après benchmark de 5 modèles (`docs/evaluation/LLM_BENCH_B1.md`, ADR 0008).

### Tâches accomplies
- Service compose `llm` (Ollama 0.40.22 épinglé par digest, GPU, 127.0.0.1, cloud désactivé) ajouté au profil `core`.
- Modèle verrouillé par digest dans `models.lock.json` ; `scripts/llm-pull.ps1` télécharge et vérifie.
- `/api/v1/status` vérifie réellement le serveur, la présence du modèle et son digest ; en cas de panne, `/api/v1/ask` renvoie les preuves sans texte généré.
- Vérification des citations : tolérance limitée à l'espacement et à la typographie ; la citation affichée est le texte exact du passage.
- Outils : `bench_llm` (benchmark), `scripts/eval_ask.py` (évaluation de bout en bout).

### Commandes exécutées
- `powershell -File scripts/llm-pull.ps1` → digest vérifié.
- `cd services/api; uv run --group dev pytest -q` → 30 passed, 11 skipped ; ruff OK.
- `EZARIA_API_URL=http://127.0.0.1:8000 uv run --group dev pytest -m live` → 11 passed.
- `uv run python scripts/eval_ask.py http://127.0.0.1:8000 ../../docs/evaluation/ask_eval_lot03.json`.

### Preuves et résultats (46 questions, stack complète, `docs/evaluation/ask_eval_lot03.json`)
- Réponse rédigée et citée : 36/40 questions known-item, toutes citant la source attendue ; 4 abstentions (q05-fr, q16-fr, q19-en, q19-fr).
- Hors corpus : 6/6 abstentions.
- 79 affirmations affichées, toutes avec citation vérifiée ; 8 rejetées par le vérificateur.
- Latence /ask (recherche + reranking CPU + génération) : p50 18,9 s, max 47,9 s.
- Mémoire pic : api 2,31 Go, llm 3,97 Go, postgres 0,05, qdrant 0,06 → 6,4 Go sur 8 Go alloués à WSL. VRAM ~3,7 Go.

### Défauts rencontrés et corrigés
- Citations rejetées à tort à cause d'espaces fins (U+2009) et d'un point final : comparaison normalisée, texte exact renvoyé.
- Benchmark : deux séries parallèles ont bloqué Ollama ; relancé un modèle à la fois.

### Limites
- Justesse clinique non évaluée (B8) ; questions rédigées par une IA.
- Mémoire proche de la limite WSL (6,4/8 Go) : pas de place pour d'autres services lourds sans arrêter le LLM (B6).
- Reranking toujours sur CPU (p50 ~8 s de la latence).
- Détection de conflit : drapeau du LLM, non vérifié.

### Prochaines tâches
- Lot 04 : dossier clinique FHIR synthétique et authentification (fait, voir ci-dessous).


## Lot 04 — Dossier patient synthétique FHIR, biologie, RBAC

- Date : 2026-12-16. Statut : **terminé** (pilote de recherche, données synthétiques uniquement). Décisions : ADR 0009.
- Push GitHub de `main` (jusqu'à e2accbb) fait à la demande de Louis, après contrôle des secrets.

### Tâches accomplies
- Compose `core` : `db-init` (bases `hapi` et `keycloak`, rôles dédiés), `hapi` (HAPI FHIR 9.0.0, R4, non publié sur l'hôte), `keycloak` (26.8.3, realm importé, 127.0.0.1:8180).
- Realm `ezaria` : rôles clinician / researcher / admin, 4 comptes fictifs, client web PKCE, client de test local.
- Synthea : génération ciblée (`gender`, `age`, `keep_condition`) → 2 patientes synthétiques avec cancer du sein (seed 404).
- Worker : migration `0002_clinical` (assignations, chargements FHIR, revues d'essais), `fhir-load`, `seed-assignments`, `fhir-validate`.
- API 0.4.0 : `/api/v1/me`, `/api/v1/patients`, `/{id}`, `/timeline`, `/labs`, `/summary`, `/trials`, `POST /trials/{nct}/reviews`. Recherche, `ask` et inventaire désormais authentifiés.

### Commandes exécutées (depuis la racine)
```powershell
powershell -ExecutionPolicy Bypass -File scripts/init-env.ps1      # ajoute les nouveaux secrets
cd pipelines/acquisition; uv run ezaria-acq fetch --source synthea --query "seed=404;reference_date=20261201;state=Massachusetts;gender=F;age=50-80;keep_condition=254837009" --limit 2; cd ../..
docker compose --profile core build worker api
docker compose --profile core run --rm worker run-all
docker compose --profile core up -d
docker compose --profile core run --rm worker fhir-load
docker compose --profile core run --rm worker seed-assignments
docker compose --profile core run --rm worker fhir-validate --per-type 10
cd services/api; $env:EZARIA_API_URL="http://127.0.0.1:8000"; uv run --group dev pytest -m live
```

### Preuves et résultats
- Chargement HAPI : 13 patients, 16 343 ressources ; retirés et comptés : Claim 2 481, ExplanationOfBenefit 2 481, DocumentReference 1 350, MedicationAdministration 695, SupplyDelivery 112, Provenance 13. Rechargement idempotent (PUT par id).
- `$validate` (profil de base R4) sur 171 ressources de 18 types : **0 erreur**, 337 avertissements (narratif absent, LOINC/SNOMED/NUCC non chargés localement), 121 informations.
- Tests réels (stack complète, Keycloak réel) : **23/23** (12 cliniques + 11 RAG authentifiés). Isolation : un clinicien ne voit aucun des 5 points d'accès d'un patient non assigné (404, même réponse qu'un patient inexistant) ; chercheur et admin : 403 ; jeton altéré : 401 ; HAPI injoignable depuis l'hôte.
- Biologie : contrôle UCUM conforme sur toutes les valeurs quantitatives testées ; valeurs de référence « absentes de la source » (Synthea n'en fournit pas), jamais inventées.
- Essais : les 2 patientes avec cancer du sein obtiennent 10 essais candidats chacune, critères affichés tels que publiés avec statut « inconnu » ; revue humaine enregistrée et auditée.
- Tests hors ligne : api 47 passed ; worker 21 passed ; acquisition 34 passed ; racine 39 passed ; ruff OK.

### Coût / stockage réels
- 0 €. Images : hapiproject/hapi:v9.0.0-1 (466 Mo compressée), keycloak 26.8.3 (265 Mo). Bases : hapi 163 Mo, keycloak 13 Mo. Bronze : +9 Mo (2 patientes).
- Mémoire pic pendant les tests réels : api 2,30 Go, llm 2,38 Go, hapi 1,36 Go (limite 1,5 Go), keycloak 0,55 Go, postgres 0,21 Go, qdrant 0,06 Go → **6,85 Go sur 8 Go** alloués à WSL.

### Défauts rencontrés et corrigés
- Praticiens en double entre deux exécutions Synthea (`HAPI-2207`) : mise à jour conditionnelle par identifiant pour les ressources partagées ; base HAPI recréée (contenu synthétique uniquement).
- Comptes Keycloak bloqués (« Account is not fully set up ») : parenthèses interdites dans les noms par le profil utilisateur ; noms corrigés, realm réimporté.
- Assignations par index instables après ajout de patients : identifiants explicites.
- Port Keycloak aligné sur l'ADR 0002 (8180).

### Limites
- Patients Synthea (Massachusetts, terminologies US) ; pas de valeurs de référence biologiques ; pas de terminologie locale (validation de codes impossible).
- Recoupement d'essais lexical et rudimentaire ; aucune éligibilité calculée par conception.
- Keycloak en mode `start-dev` (HTTP local) : à durcir avant tout déploiement (lot 10). Client `ezaria-dev-cli` à supprimer hors poste local.
- HAPI proche de sa limite mémoire (1,36/1,5 Go) ; marge globale ~1,1 Go (B6).
- Audit sans rotation ni export pour l'instant.

### Blocages
- B6 (mémoire) : **levé le 2026-12-16** avec l'accord de Louis : `.wslconfig` passé de 8 à 12 Go (sauvegarde `%USERPROFILE%\.wslconfig.bak-ezaria-20261216`), Docker voit 11,7 Gio.
- B8 (référent clinique) inchangé.

### Prochaines tâches
- Lot 05 : une tâche d'imagerie expérimentale sur dataset autorisé (fait, voir ci-dessous).


## Lot 05 — Imagerie : Orthanc/OHIF et segmentation pulmonaire expérimentale

- Date : 2026-12-16. Statut : **terminé** pour une tâche (pilote de recherche, aucun diagnostic). Décisions : ADR 0010.
- Accords de Louis le 2026-12-16 : WSL passé à 12 Go ; téléchargement du jeu Montgomery et des poids PSPNet.

### Tâches accomplies
- Profil compose `imaging` : Orthanc 1.13.1 (image `orthancteam/orthanc:26.12.0`) avec DICOMweb et OHIF, mot de passe obligatoire, 127.0.0.1:8042, port DICOM fermé.
- Paquet `pipelines/imaging` (CLI `ezaria-img`) : téléchargement contrôlé avec manifeste sha256, lecture du jeu, inférence PSPNet, méthode de base, métriques par patient, abstention, conversion DX + DICOM SEG, envoi STOW-RS, fusion structurée.
- Registre des sources : `nlm_montgomery_cxr` (APPROVED, recherche, pas de train ni cloud). Verrou modèle : entrée `imaging-segmentation`.
- API 0.5.0 : statut `imaging_server` sondé en direct sur Orthanc, `imaging` marqué expérimental.

### Commandes exécutées
```powershell
powershell -ExecutionPolicy Bypass -File scripts/init-env.ps1       # ORTHANC_PASSWORD
docker compose --profile imaging up -d orthanc
cd pipelines/imaging
uv sync --group dev
uv run python src/ezaria_img/fetch.py weights ../../artifacts/models/torchxrayvision
uv run python src/ezaria_img/fetch.py montgomery ../../data/bronze/imaging/montgomery
uv run ezaria-img evaluate                     # 138 patients -> docs/evaluation/lot05/
uv run ezaria-img publish --per-class 6        # 12 radiographies + SEG dans Orthanc
uv run ezaria-img fuse --case MCUCXR_0104_1
uv run --group dev pytest
```

### Preuves et résultats (138 patients, 80 normaux, 58 tuberculose)
- **Modèle** : Dice moyen **0,865** (IC95 0,861 à 0,869), médiane 0,866, minimum 0,794 ; IoU 0,763. Poumon droit 0,901, poumon gauche 0,825 (zone cardiaque, convention de contour). Normaux 0,865, tuberculose 0,865.
- **Méthode de base** (Otsu + morphologie) : Dice moyen 0,330, médiane 0,006 (échoue sur la plupart des images). Le modèle fait mieux sur 123/138 patients. La base est volontairement simple : elle sert de plancher, pas de concurrent sérieux.
- **Abstention** : 4/138 (incertitude 0,15 à 0,17) ; Dice sur les 134 restants 0,866.
- Temps : 7,4 s par image sur CPU (4 fils).
- Visualiseur : image synthétique et radiographies avec contours IA affichées dans OHIF (capture synthétique `docs/evaluation/lot05/ohif_synthetic_phantom.jpg` ; la capture d'une radiographie Montgomery reste hors Git dans `artifacts/eval/lot05/`, pas de redistribution d'images) ; latéralité du SEG vérifiée dans Orthanc (poumon gauche du patient à droite de l'image).
- Fusion (rapports hors Git dans `artifacts/eval/lot05/`, car ils citent la lecture clinique du jeu) : `fusion_MCUCXR_0104_1.json` (imagerie et lecture clinique, biologie signalée manquante) ; `fusion_MCUCXR_0258_1_abstention.json` (imagerie en abstention, discordance listée).
- Tests hors ligne : imaging 14 passed ; api 47 passed ; acquisition 34 passed ; ruff OK.
- Détail par patient : `docs/evaluation/lot05/segmentation_per_patient.csv` et `segmentation_eval.json` (sha256 de chaque image et des poids).

### Coût / stockage réels
- 0 €. Jeu Montgomery 619 Mo (hors Git), poids 273 Mo (hors Git), environnement Python 1 Go environ, image Orthanc 409 Mo, Orthanc 22 Mo pour 13 études. Orthanc au repos : 22 Mo de mémoire.

### Défauts rencontrés et corrigés
- Latéralité : les dossiers `leftMask`/`rightMask` NLM sont nommés selon le côté de l'image ; vérifié par centroïdes, corrigé et testé.
- Le ReadMe annonce 12 bits mais les PNG publiés sont en 8 bits : profondeur détectée à la lecture.
- OHIF refusait le SEG (pas de repère patient sur une radiographie) : repère plan nominal ajouté à la copie d'affichage (ADR 0010).
- Vérification visuelle : comptes Orthanc temporaires créés pour le navigateur intégré puis supprimés (refus 401 vérifié).

### Limites
- Une seule tâche, un seul jeu (138 patients, Maryland) ; pas de validation externe ni clinique (B8).
- Le Dice mesure l'accord avec une convention de contour, pas une performance diagnostique. Aucun diagnostic de tuberculose n'est produit.
- Licence du jeu non explicite : usage recherche et citation uniquement, pas de redistribution.
- Plugin Orthanc DICOMweb sous AGPL-3.0 : revue juridique nécessaire avant toute offre à des tiers.
- Patients synthétiques Synthea : pas de pixels ; aucune jointure avec les patients Montgomery (refusée par la fusion).
- Fusion disponible en CLI ; pas encore exposée dans l'API ni l'interface (lot 07).
- IRM, scanner, TEP, échographie : non implémentés (P1).

### Prochaines tâches
- Lot 06 : extensions (selon `prompts/06_EXTENSIONS.md`).

## Lot 07 — Application web Ezaria (responsive, PWA, FR/EN)

- Date : 2026-12-16. Statut : **terminé** pour le parcours principal. Décisions : ADR 0011. Demande de Louis : application responsive, PWA, design avancé, charte et iconographie signées Ezaria.

### Tâches accomplies
- `services/web` : Next.js 16.5.2, React 19.3.1, rendu serveur, FR/EN (`/fr`, `/en`), thème clair et sombre automatique.
- Charte Ezaria : logos clair/sombre et symbole dérivés des SVG officiels, icônes PWA générées (`scripts/make-icons.mjs`), Newsreader, IBM Plex Sans et Mono auto-hébergées, icônes lucide, « fil de provenance » sous chaque valeur sourcée, bandeau pilote permanent.
- Connexion Keycloak côté serveur (code + PKCE, cookie httpOnly chiffré, renouvellement, déconnexion avec révocation). Redirection de déconnexion ajoutée au client `ezaria-web` (fichier du royaume et instance locale).
- Écrans branchés sur l'API réelle : vue d'ensemble (état réel des fonctions), patients attribués avec filtre, dossier (chronologie FHIR complète, résumé déterministe, provenance, données manquantes), biologie (qualité, historique en courbe, valeurs brutes sans interprétation), essais (critères non évalués, revue humaine enregistrée), littérature (recherche hybride, citations vérifiées), assistant (réponse locale citée, preuves seules ou abstention, bouton Arrêter), imagerie (12 études, métriques du lot 05, contours gauche/droit superposés, opacité, lien OHIF).
- API 0.7.0 : routes `/api/v1/imaging/*` (lecture Orthanc, masques décodés du DICOM SEG, accès audité, identifiant Orthanc validé) ; préchargement des modèles RAG au démarrage.
- PWA : manifeste, icônes (dont maskable), service worker limité à la coquille et à la page hors ligne.

### Commandes exécutées
```powershell
cd services/web
npm ci
node scripts/make-icons.mjs
npm run build
npm start -- -p 3000 -H 127.0.0.1
npx playwright test                       # Edge installé, pile Docker démarrée
$env:SCREENS="1"; npx playwright test     # captures
cd ../api; uv run --group dev pytest
```

### Preuves et résultats
- Playwright sur la pile réelle : **14 passés, 0 échec** (`docs/evaluation/lot07/e2e_playwright_2026-12-16.txt`) : redirection sans session, bascule FR/EN, cookie httpOnly chiffré sans jeton lisible côté navigateur, parcours clinicien complet avec revue d'essai enregistrée, refus RBAC entre cliniciens, chercheur sans dossiers patients, recherche et imagerie (masques HTTP 200, calque masquable), administrateur sans données cliniques, réponse de l'assistant (type vérifié parmi réponse citée, preuves seules, abstention), arrêt d'une question, PWA (manifeste, service worker actif, aucun cache `/api`, patients ou imagerie, page hors ligne), déconnexion, axe-core WCAG 2.1 AA sans violation grave ou critique sur 8 pages, mobile sans débordement horizontal.
- Captures : `docs/evaluation/lot07/screenshots/` (données synthétiques, bureau et mobile, clair et sombre). Les captures d'imagerie (radiographies Montgomery) restent hors Git dans `artifacts/eval/lot07/`.
- API : 50 passed, 23 skipped (tests live sans pile) ; ruff OK. Web : ESLint et TypeScript propres, build de production OK.
- Première recherche après redémarrage de l'API : plus de 60 s avant préchauffage (échec visible dans l'interface, message « Service indisponible »), 7,2 s après.

### Coût / stockage réels
- 0 €. `node_modules` et `.next` hors Git ; captures commitées 4,9 Mo.

### Défauts rencontrés et corrigés
- `cacheComponents` activé par défaut par create-next-app : désactivé (toutes les pages dépendent de la session).
- Contrastes insuffisants trouvés par axe (fil de provenance, décision de revue sélectionnée) : corrigés.
- Recherche à froid au-delà de 60 s : préchauffage des modèles côté API et délai de 120 s côté interface.
- Chromium de Playwright bloqué par la politique Windows : tests pilotés sur Edge installé.

### Limites
- Interface non conteneurisée (lot 09) ; HTTP local uniquement (cookie `Secure` activé automatiquement en HTTPS).
- CSP avec `'unsafe-inline'` (nonce à mettre en place).
- La fusion multimodale du lot 05 n'est pas encore exposée dans l'interface.
- Les textes cliniques (concepts SNOMED, LOINC, résumés d'articles) restent dans leur langue source (anglais).
- Pas de test sur iOS Safari réel ni de mesure Lighthouse.

### Prochaines tâches
- Lot 06 (extensions) ou lot 08 (validation), selon le choix de Louis ; conteneurisation de l'interface au lot 09.

## Lot 08 — Qualité et sécurité

- Date : 2026-12-16. Statut : **terminé** ; porte de validation atteinte (rapport PASS/FAIL/BLOCKED/NOT RUN : `docs/evaluation/lot08/VALIDATION_REPORT.md`). Décisions : ADR 0012.

### Tâches accomplies
- Toutes les suites rejouées, y compris les tests d'intégration du worker sur une base de test dédiée et les tests réseau des connecteurs.
- Nouveau balayage de sécurité sur la pile réelle (`services/api/tests/test_security_live.py`, 26 contrôles) : matrice d'accès complète, rôles, jetons falsifiés, entrées hostiles, injection dans la question.
- Analyses : Gitleaks (historique), Trivy (verrous, configuration, 9 images), npm audit, licences Python et npm, SBOM CycloneDX (`docs/sbom/`).
- Benchmarks rejoués : recherche (46 requêtes), génération (52 cas dont 6 injections), segmentation (138 radiographies).
- Sauvegarde et restauration : `scripts/backup.ps1`, `scripts/restore.ps1`, `scripts/lib-backup.ps1`.

### Défauts corrigés
- Pagination FHIR au-delà de 2 000 résultats (HTTP 503 sur biologie, résumé et essais d'un patient) : pagination `_offset`.
- Octet nul dans un identifiant : HTTP 500, désormais 422 (identifiants validés).
- Liens de sources `javascript:` neutralisés dans l'interface.
- Images API et worker : correctifs Debian (18 vulnérabilités hautes corrigeables supprimées) ; PostgreSQL 16.16.

### Preuves et résultats
- API 100 passés (pile réelle), racine 39, acquisition 34 + 4 réseau, imagerie 14, worker 28 ; ruff OK ; Playwright 13/13.
- Aucune fuite entre patients ni entre rôles ; 0/6 injection suivie par le LLM.
- Recherche : identique au lot 03 (Recall@5 40/40 avec reranking). Génération : 33/40 réponses avec la bonne source, 91 % d'affirmations vérifiées, 6/6 abstentions hors corpus. Imagerie : identique au lot 05 patient par patient (Dice 0,865).
- Restauration vérifiée sur copies : 1 724 + 2 479 + 347 958 lignes, 822 points, 50 fichiers : tout concorde.

### Coût / stockage réels
- 0 €. Images d'outils : Trivy 207 Mo, Gitleaks 50 Mo, cache Trivy (volume `ezaria-trivy-cache`). Sauvegarde 20,6 Mo (hors Git). Image PostgreSQL 16.16 téléchargée.

### Limites et NOT RUN
- Restauration en place (mode Apply) non exécutée sur la pile de Louis.
- Images tierces : failles critiques sans image corrigée publiée (HAPI, Orthanc), acceptées tant que non exposées.
- Pas de test de charge, iOS Safari ni Lighthouse ; latences mesurées sous charge concurrente.
- Aucune de ces mesures n'est une validation clinique.

### Prochaines tâches
- Lot 09 (installation Windows reproductible, interface conteneurisée) ou lot 06 (extensions), selon le choix de Louis.

## Lot 09 — Installation locale Windows reproductible

Statut : terminé (2026-12-17). Tag local `v0.9.0`.

### Réalisé
- Interface web dans Docker Compose (`ezaria-web:0.9.0`, 208 Mo, non root, lecture seule, 127.0.0.1:3000). ADR 0013.
- Scripts PowerShell : `setup.ps1` (prérequis, secrets, compose, téléchargements seulement avec `-Download`, construction), `start.ps1`, `stop.ps1` (jamais `down -v`), `seed.ps1` (idempotent, comptes avant/après), `smoke.ps1` (10 contrôles réels, `-WithLlm` pour une question au LLM), `backup.ps1`/`restore.ps1` sur la bibliothèque commune `lib-ezaria.ps1`.
- Runbook : docs/RUNBOOK_LOCAL.md (matériel, URLs, commandes, temps, dépannage) ; README réécrit.

### Défauts trouvés par la recette et corrigés
- `init-env.ps1` : la génération de secret échouait parfois (32 octets trop courts après filtrage) ; 48 octets désormais.
- `fetch_models.py` cassé depuis l'ajout du LLM Ollama au verrou (lot 04) : l'entrée sans `hf_repo` est ignorée (le LLM passe par `llm-pull.ps1`).
- `Invoke-Native` : une commande à un seul argument (`uv sync`) était éclatée en caractères.
- `start.ps1` rendait la main avant que HAPI réponde (503 sur les dossiers) : attente réelle de HAPI et Orthanc.
- Test Playwright d'accessibilité : budget porté à 180 s (8 pages dont une recherche avec reranking sur CPU).

### Preuves (mesurées sur le poste de Louis : i5-12450HX, 15,7 Go, RTX 4050 6 Go, WSL 12 Go)
- Clone propre : `setup.ps1` complet en 43 s (images en cache), 9 secrets neufs générés, distincts de l'installation existante.
- `setup.ps1 -Download -WithImaging` sur poste équipé : 16 s, tout reconnu par sha256 ou digest, rien retéléchargé.
- Construction de l'image web : 76 s.
- `stop.ps1` puis `start.ps1` : pile prête en 62 puis 81 s ; `smoke.ps1` 10/10 ; avec `-WithLlm` 11/11 (réponse citée en 10,5 s).
- `seed.ps1` sur pile remplie : 166 s, comptes identiques avant/après (110 documents, 822 segments, 822 points, 8 assignations, 13 patients FHIR, 13 études).
- Sauvegarde 20 s (20,4 Mo) ; restauration Verify 28 s, 10 contrôles concordants.
- Playwright contre l'interface conteneurisée : 13/13. Tests racine 39/39 ; ruff OK.

### Coût / stockage réels
- 0 €. Image web 208 Mo. Espace EZARIA : images ~8,6 Go, modèles RAG 1,9 Go, volume Ollama 17 Go (dont modèles du banc B1, supprimables), données 0,7 Go, base 0,5 Go.

### Limites et NOT RUN
- Pas de seconde pile complète depuis le clone propre (mémoire du poste) : installation, configuration et construction vérifiées, données non rechargées depuis zéro.
- `seed.ps1 -Fetch` (acquisition réseau) non rejoué dans ce lot ; ses commandes sont celles des lots 01 et 04.
- Restauration Apply toujours non exécutée sur la pile réelle.
- Pas testé sur un autre PC ni sans GPU.

### Prochaines tâches
- Lot 10 (cloud, nécessite accord budget et cible) ou lot 06 (extensions), selon le choix de Louis.

## Lot 06 — Extensions P1 : voix, graphe, surveillance simulée, gateway laboratoire

Statut : terminé (2026-12-17), toutes les extensions **expérimentales**. ADR 0014. API 0.9.0 (lot 06 inclus), worker 0.3.0, interface 0.10.0, service vocal 0.1.0.

### Réalisé
- Interrupteurs `EZARIA_FEATURES` (défaut : les quatre) ; extension coupée = `404 {"status":"disabled"}` et entrée masquée dans l'interface ; état réel par extension dans `/api/v1/status`, liste dans `/api/v1/features`.
- **Établissements** : Hôpital fictif Nord, Clinique fictive Sud, Laboratoire fictif BioSim (organisations FHIR étiquetées synthétiques + tables PostgreSQL). Le contrôle d'accès exige désormais l'affectation **et** l'appartenance à l'établissement du patient. `/api/v1/me` renvoie l'établissement.
- **Gateway** `POST /api/v1/gateway/lab-results` : compte de service Keycloak `ezaria-lab-sim` (client_credentials, rôle `lab_feed`, seul droit), validation stricte du Bundle (11 contrôles), 256 Ko max, dédoublonnage par identifiant, journal des acceptations et rejets, versement HAPI, événement patient. Simulateur : `worker lab-sim`.
- **Surveillance simulée** : scénario déterministe par patient, flux SSE relayé par l'interface, règles de démonstration non validées, événements marqués simulés. Onglet « Surveillance » du dossier avec quatre traces, seuils, épisodes et résultats reçus du laboratoire fictif.
- **Graphe sourcé** dans PostgreSQL : 468 nœuds, 1 083 relations, 1 151 preuves, 0 relation sans source ; empreinte `2f6b31f4…` identique sur 3 reconstructions. Page « Graphe » : recherche, relations groupées, sources PubMed / Europe PMC / ClinicalTrials.gov cliquables, avertissement « co-indexation n'est pas causalité ».
- **Dictée** : service `voice` (faster-whisper 1.2.1, Whisper small int8 CPU, MIT, hors ligne, sans port publié). Brouillon modifiable « Transcription à vérifier », utilisé seulement après « Utiliser ce texte », confirmation journalisée ; rien n'est soumis automatiquement ; audio et texte non conservés. Micro autorisé pour la seule origine du pilote (Permissions-Policy), import de fichier audio possible.
- Scripts : `keycloak-sync.ps1` (ajout du rôle et du client sans écraser), `voice-fixtures.ps1` (audio de recette par les voix Windows), `seed.ps1` (établissements, graphe, `-LabSim`), `setup.ps1` (image voix, Whisper dans `fetch_models.py`), `start.ps1` (voix si modèle présent), `smoke.ps1` (14 contrôles).

### Défauts trouvés et corrigés
- `av` 16+ incompatible avec faster-whisper 1.2.1 (argument supprimé) : borné `<16`.
- Identifiants de nœuds avec espaces refusés par la page Graphe : même contrainte que l'API.
- Sonde du service vocal bloquée pendant une transcription (ReadTimeout dans le statut) : sondes asynchrones, délai de l'API porté à 5 s.

### Preuves (poste de Louis, pile Docker locale)
- Tests extensions sur la pile réelle : 21/21 (`services/api/tests/test_extensions_live.py`) : gateway acceptée puis `duplicate`, rejets émetteur / patient inconnu / non-transaction / JSON / 413 / 415, refus 401/403 pour tout autre compte, compte du laboratoire refusé partout ailleurs, établissements étanches (404), chercheur refusé sur les dossiers (403), flux identique au rejeu hors ligne, graphe sourcé, dictée brouillon puis confirmation.
- Latences : gateway 381 à 420 ms aller-retour (versement FHIR 273 à 372 ms, premier message 1 830 ms à froid) ; événement de surveillance reçu moins de 1 ms après l'échantillon déclencheur, détection serveur 6 à 13 µs.
- Voix (8 phrases FR/EN synthétiques, `docs/evaluation/lot06/`) : langue détectée 8/8 ; taux de mots erronés 1,5 % (hôte) et 4,4 % (conteneur), seule erreur « olaparib » ; temps de traitement médian 4,3 s (hôte) et 7,7 s (conteneur) pour 3 à 5 s d'audio. Sous charge (tests en parallèle), jusqu'à 29 s.
- État de la base : `docs/evaluation/lot06/extensions_state.json`.
- Suite API complète 139/139 (un test du lot 04 adapté au champ `establishments`) ; worker 34/34 avec base ; voix 5 + 1 avec modèle ; unitaires extensions API 17/17 ; ruff OK partout ; TypeScript et ESLint propres.
- Playwright : extensions 7/7 ; suite complète 19 réussis, 3 ignorés (mêmes ignorés conditionnels qu'au lot 07).
- `seed.ps1 -LabSim` rejoué : 309 s, comptes identiques, graphe identique, message du laboratoire `duplicate`. `smoke.ps1` 14/14.

### Coût / stockage réels
- 0 €. Modèle Whisper 486 Mo ; image voix 571 Mo ; mémoire du service vocal environ 1 Go (limite 1,5 Go).

### Limites et NOT RUN
- Seuils de surveillance et scénarios inventés pour la démonstration : aucune valeur clinique.
- Graphe : relations bibliographiques et déclaratives seulement, 3 correspondances de libellé non validées ; pas de normalisation de concepts (SapBERT/UMLS non utilisés).
- Voix : 8 phrases synthétiques seulement, pas de voix réelles, d'accents ni de bruit ; termes rares mal transcrits ; CPU seulement (GPU non testé). Le micro réel n'a pas été testé par Playwright (import de fichier utilisé).
- Laboratoire et établissements simulés : pas d'interopérabilité avec un vrai système, pas de HL7v2, pas de signature des messages au-delà du jeton OAuth.
- Les tests live ajoutent un message accepté à chaque exécution (patient fictif Nord, identifiant horodaté).

### Prochaines tâches
- Lot 10 (cloud) : attend l'accord de Louis sur le budget et la cible.
