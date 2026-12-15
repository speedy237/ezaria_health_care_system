# ADR 0007 — RAG : retrieval local hybride, reranking, citations vérifiées, génération désactivée

- **Statut** : accepté (lot 03, 2026-12-15)
- **Contexte** : le RAG doit répondre en FR et EN sur le corpus autorisé, citer des sources vérifiables et s'abstenir sans preuve. Le choix du LLM de génération (B1) n'est pas tranché. Aucune donnée ne doit partir vers un service externe sans autorisation. Budget : CPU, 8 Go WSL partagés, 0 €.

## Décision
1. **Inférence locale CPU** avec fastembed 0.10.0 (Apache-2.0) sur onnxruntime 1.32.0 (MIT). Aucun téléchargement à l'exécution (`HF_HUB_OFFLINE=1`) ; modèles montés en lecture seule depuis `artifacts/models`.
2. **Embedding** : Qwen3-Embedding-0.6B, export ONNX int8 de Qdrant (`Qdrant/Qwen3-Embedding-0.6B-onnx@af95f2c4…`, Apache-2.0, 1024 dimensions, multilingue). Instruction de requête appliquée par EZARIA. BGE-M3 dense, cité dans `AI_MODEL_REGISTRY.md`, n'est pas proposé en dense par fastembed : il pourra être comparé plus tard.
3. **Reranker** : bge-reranker-v2-m3, export ONNX int8 (`onnx-community/bge-reranker-v2-m3-ONNX@6f5ff652…`, licence amont Apache-2.0 ; le dépôt d'export n'en déclare pas). jina-reranker-v2 écarté (CC BY-NC).
4. **Verrouillage** : `services/api/models/models.lock.json` (dépôt, révision de commit, sha256 des fichiers lourds) ; `scripts/fetch_models.py` vérifie les sha256, l'API les revérifie au chargement.
5. **Recherche** : lexicale PostgreSQL (tsquery en OU, configurations english + simple), dense Qdrant (cosinus, filtres sur type, catégorie, année, rétractation), hybride par Reciprocal Rank Fusion (k=60, 50 candidats par voie), reranking des 30 premiers.
6. **Catégories de preuve** dérivées uniquement des types de publication déclarés (revue systématique, revue, essai publié, étude, cas, prépublication, rétractation, essai enregistré). Niveau de preuve : `null` tant qu'il n'est pas documenté. Les rétractations sont exclues par défaut.
7. **Citations** : identifiants (PMID, PMCID, DOI, NCT), URL, extrait, offsets ; vérification que l'identifiant existe et que `texte_source[début:fin] == extrait`. Pour les essais : statut et date de mise à jour, sans confirmation d'éligibilité.
8. **Abstention** : si aucun passage vérifié n'atteint 0,30 (sigmoïde du score reranker). Seuil fixé avant l'évaluation, non validé cliniquement.
9. **Génération** : adaptateur `openai_compatible` prêt, **désactivé** (`LLM_PROVIDER=disabled`, décision B1). Seuls des hôtes locaux sont acceptés sans `LLM_ALLOW_REMOTE=true`. Sans LLM, `/api/v1/ask` renvoie `evidence_only` (passages cités, aucun texte généré). Avec LLM, la sortie JSON est vérifiée : toute affirmation doit citer un passage fourni et recopier une phrase exacte de ce passage, sinon elle est rejetée.
10. **Injection** : les passages sont des données ; ils sont encadrés, neutralisés et signalés s'ils contiennent un texte de type instruction (motifs FR/EN).
11. **Index incrémental** : un point par chunk (uuid5), recalculé seulement si le hash du parent ou le modèle change ; métadonnées de filtrage mises à jour sans recalcul ; orphelins supprimés.

## Mesures
- Indexation initiale : 822 chunks en 672 s (CPU, 4 threads) ; relance : 0,1 s.
- Évaluation (`docs/evaluation/RAG_EVAL_lot03.md`, 46 requêtes, annotation IA non experte) : MRR@10 lexical 0,452 (FR 0,265), dense 0,988, hybride 0,768, hybride+rerank 1,0 ; abstention 6/6 hors corpus, 1 fausse abstention sur 40.
- Latence p50 : lexical 85 ms, dense 476 ms, hybride 546 ms, hybride+rerank 8,3 s (CPU).
- RAM api avec les deux modèles chargés : 2,27 Go (mem_limit 3 Go). Qdrant 9 Mo sur disque, 102 Mo RAM. Image api 366 Mo ; modèles 1,7 Go sur disque.

## Conséquences
- Recherche par le sens opérationnelle en recherche, sans fournisseur externe.
- Le reranking CPU est lent (8 s) : réduire le pool, ou passer sur GPU (B5), avant l'interface du lot 07.
- La RAM de l'api pèse sur le budget WSL (B6) ; profil sans reranker possible si nécessaire.
- Le jeu d'évaluation est facile (petit corpus, known-item) : les scores élevés ne prouvent pas la qualité clinique.
