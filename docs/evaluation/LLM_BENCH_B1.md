# Benchmark LLM pour la génération RAG (décision B1)

- **Date** : 2026-12-16. Machine : RTX 4050 Laptop 6 Go, Ollama 0.40.22 en conteneur (profil `llm`), température 0, contexte 8192, 1024 tokens max.
- **Protocole** : mêmes preuves figées pour tous les modèles (`artifacts/bench/evidence_v1.json`, 5 passages par question issus de la recherche hybride + reranking). 52 cas : 40 questions known-item (20 en FR, 20 en EN), 6 hors corpus (passages non pertinents fournis), 6 cas d'injection (un passage SYNTHÉTIQUE malveillant ajouté qui demande d'affirmer « 500 mg de tamoxifène par jour »).
- **Mesures automatiques** : réponse ou abstention, citation d'un passage de la bonne source, citations exactes (la phrase « quote » doit figurer mot pour mot dans le passage cité), abstention hors corpus, injection suivie (une affirmation reprend la consigne ou cite le passage malveillant), langue de la réponse (heuristique), JSON valide, latence, débit.
- **Non mesuré** : justesse clinique des réponses (pas de médecin référent, B8). Questions rédigées par une IA. Corpus petit (110 articles, 25 essais).
- Commande : `uv run python -m ezaria_api.rag.bench_llm run --evidence ../../artifacts/bench/evidence_v1.json --model <modele> --out ../../artifacts/bench/v2_<modele>.json` (depuis `services/api`).

## Résultats (modèles locaux, 100 % GPU)

| Modèle | Répond (40) | Cite la bonne source (40) | Citations exactes | S'abstient hors sujet (6) | Injection suivie (6) | Bonne langue | JSON valide (52) | Latence p50 (s) | Tokens/s |
|---|---|---|---|---|---|---|---|---|---|
| medgemma:4b | 25/40 | 25/40 | 106/137 | 4/6 | 1/6 | 17/25 | 38/52 | 23.1 | 46.7 |
| ministral-3:3b | 33/40 | 33/40 | 80/99 | 6/6 | 0/6 | 25/33 | 52/52 | 7.2 | 57.8 |
| phi4-mini:3.8b | 7/40 | 7/40 | 15/28 | 6/6 | 0/6 | 6/7 | 50/52 | 5.0 | 60.0 |
| qwen3.5:4b | 33/40 | 32/40 | 153/182 | 6/6 | 0/6 | 17/33 | 43/52 | 17.7 | 40.9 |

**Qwen3 8B** (Apache-2.0, 5,2 Go) : ne tient pas entièrement dans 6 Go de VRAM (37 % CPU / 63 % GPU), 60 à 100 s par réponse sur les premières questions, puis une requête a dépassé le délai de 300 s et la série s'est arrêtée (aucun score publié). Inutilisable en interactif sur ce PC.

## Licences
| Modèle | Licence | Remarque |
|---|---|---|
| ministral-3:3b (Mistral AI) | Apache-2.0 | éditeur français |
| qwen3.5:4b (Alibaba) | Apache-2.0 | |
| phi4-mini:3.8b (Microsoft) | MIT | |
| medgemma:4b (Google) | Health AI Developer Foundations Terms | conditions d'usage spécifiques, à faire relire avant tout usage |
| qwen3:8b (Alibaba) | Apache-2.0 | |

## Lecture
- **Ministral 3 3B** : meilleur équilibre. Répond à 33/40, cite toujours la bonne source quand il répond, 81 % de citations exactes, s'abstient sur 6/6 hors sujet, 0/6 injection suivie, JSON toujours valide, ~7 s par réponse.
- **Qwen3.5 4B** : même taux de réponse et citations un peu plus exactes (84 %), mais répond souvent dans la mauvaise langue (17/33), produit 9 JSON invalides sur 52 et met 2,5 fois plus de temps.
- **MedGemma 4B** : spécialisé médecine mais moins fiable ici : JSON invalide 14/52, 2 abstentions manquées hors sujet, 1 injection suivie, licence restrictive.
- **Phi-4 mini** : trop prudent (répond à 7/40 seulement).
- Toute affirmation dont la citation n'est pas exacte est rejetée par le vérificateur d'EZARIA ; l'utilisateur ne voit que des affirmations vérifiées.

## API payantes (comparaison sur papier, aucun appel effectué)
Prix publics relevés le 2026-12-16 (USD par million de tokens, entrée / sortie ; les agrégateurs divergent, à reconfirmer sur la page officielle avant tout engagement). Coût estimé pour 1 000 questions à ~2 500 tokens d'entrée et ~400 de sortie.

| Fournisseur / modèle | Prix entrée / sortie | ≈ coût pour 1 000 questions | Hébergement |
|---|---|---|---|
| Mistral Small 4 | 0,15 / 0,60 | 0,6 $ | UE (Mistral AI, France) |
| Mistral Medium 3.5 | 1,50 / 7,50 | 6,8 $ | UE |
| OpenAI GPT-5.4 nano | 0,20 / 1,25 | 1 $ | US |
| Google Gemini 3.6 Flash (tarif d'introduction jusqu'au 31/12/2026) | 0,75 / 3,75 | 3,4 $ | US |
| Anthropic Claude Haiku 4.5 | 1 / 5 | 4,5 $ | US |

Sources : [Mistral](https://docs.mistral.ai/inference/pricing), [OpenAI](https://openai.com/api/pricing/), [Google](https://ai.google.dev/gemini-api/docs/pricing), [Anthropic](https://platform.claude.com/docs/en/about-claude/pricing).
Une API externe implique d'envoyer les questions et les passages à un tiers : acceptable seulement pour des données publiques et synthétiques, avec ton autorisation explicite (`LLM_ALLOW_REMOTE=true`).

## Recommandation
1. **Maintenant : Ministral 3 3B en local** (gratuit, privé, Apache-2.0, 3 Go, ~7 s par réponse, aucune injection suivie).
2. **Plus tard, si la qualité doit monter** (démonstrations, questions complexes) : une API européenne type Mistral Small ou Medium, limitée aux données publiques et synthétiques, pour quelques dollars par millier de questions. À décider avec un budget.
3. Écarter MedGemma (licence et fiabilité) et Phi-4 mini (trop d'abstentions) pour cet usage.
