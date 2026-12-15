# Rapport d'évaluation retrieval et citations (lot 03)

- Jeu : queries_v1 (annotation IA non experte, known-item) ; 46 requêtes
- Modèles : embedding `Qdrant/Qwen3-Embedding-0.6B-onnx@af95f2c416ff`, reranker `onnx-community/bge-reranker-v2-m3-ONNX@6f5ff6529851`
- Paramètres : {'candidates': 50, 'rrf_k': 60, 'rerank_pool': 30}
- Résultats mesurés par `python -m ezaria_api.rag.evaluate` sur le corpus réel du lot 02 ; JSON brut conservé à côté de ce rapport.

| Configuration | Langue | n | Recall@1 | Recall@5 | Recall@10 | MRR@10 |
|---|---|---|---|---|---|---|
| lexical | en | 20 | 0.55 | 0.8 | 0.8 | 0.639 |
| lexical | fr | 20 | 0.2 | 0.35 | 0.4 | 0.265 |
| lexical | all | 40 | 0.375 | 0.575 | 0.6 | 0.452 |
| dense | en | 20 | 1.0 | 1.0 | 1.0 | 1.0 |
| dense | fr | 20 | 0.95 | 1.0 | 1.0 | 0.975 |
| dense | all | 40 | 0.975 | 1.0 | 1.0 | 0.988 |
| hybrid | en | 20 | 0.8 | 0.9 | 1.0 | 0.846 |
| hybrid | fr | 20 | 0.55 | 0.9 | 1.0 | 0.689 |
| hybrid | all | 40 | 0.675 | 0.9 | 1.0 | 0.768 |
| hybrid+rerank | en | 20 | 1.0 | 1.0 | 1.0 | 1.0 |
| hybrid+rerank | fr | 20 | 1.0 | 1.0 | 1.0 | 1.0 |
| hybrid+rerank | all | 40 | 1.0 | 1.0 | 1.0 | 1.0 |

| Configuration | Latence p50 (ms) | Latence max (ms) |
|---|---|---|
| lexical | 85 | 463 |
| dense | 476 | 15265 |
| hybrid | 546 | 893 |
| hybrid+rerank | 8251 | 15745 |

## Abstention (hybrid+rerank)

- Seuil : 0.3 (fixé avant l'évaluation)
- Requêtes hors corpus avec abstention : 6/6
- Requêtes known-item avec réponse : 39/40
- Réponse et cible dans le top 5 : 39/40

## Citations

- Citations vérifiées (identifiant présent et offsets identiques au texte source) : 230/230

## Échecs (hybrid+rerank, cible absente du top 5)

- aucun

## Limites

- Annotation rédigée par une IA, non experte ; known-item uniquement.
- Fidélité et exactitude des réponses générées : non mesurées (aucun LLM, B1).
- Erreurs critiques cliniques : non évaluables sans médecin référent (B8).
