# ADR 0008 — LLM de génération : Ministral 3 3B local (décision B1)

- Statut : Accepté (lot 03 bis)
- Date : 2026-12-16
- Décideur : Louis (TEVUNOR AI), sur la base de `docs/evaluation/LLM_BENCH_B1.md`

## Contexte
Le RAG du lot 03 renvoyait seulement des preuves citées : la rédaction d'une réponse attendait le choix d'un LLM (B1). Contraintes : PC avec RTX 4050 6 Go, aucune donnée contrôlée vers un tiers, aucun coût sans accord.

## Décision
- Modèle : **Ministral 3 3B** (Mistral AI, Apache-2.0), quantification Q4_K_M, tag Ollama `ministral-3:3b`, digest verrouillé dans `services/api/models/models.lock.json`.
- Moteur : Ollama 0.40.22 (image épinglée par digest), service compose `llm` dans les profils `core` et `llm`, GPU NVIDIA, publié sur 127.0.0.1 uniquement, cloud Ollama désactivé (`OLLAMA_NO_CLOUD=1`), un seul modèle chargé.
- Paramètres : température 0, seed 42, contexte 8192, 1024 tokens max, sortie JSON.
- Installation / vérification : `scripts/llm-pull.ps1` (refuse un digest différent du verrou).
- Garde-fous inchangés : chaque affirmation doit citer un passage fourni et une citation retrouvée dans ce passage, sinon elle est rejetée ; sans affirmation vérifiée, abstention. La comparaison tolère seulement l'espacement (espaces fins/insécables) et la typographie (apostrophes, tirets) ; la citation affichée est toujours le texte exact du passage. Passages de type instruction signalés au modèle et ignorés.
- Dégradation : si le serveur LLM est absent, le modèle manquant ou le digest différent, `/api/v1/status` l'indique et `/api/v1/ask` renvoie les preuves citées sans texte généré (aucune simulation).

## Alternatives écartées
Qwen3.5 4B (langue de réponse souvent fausse, JSON invalide 9/52, 2,5 × plus lent), MedGemma 4B (licence HAI-DEF, JSON invalide 14/52, une injection suivie), Phi-4 mini (répond à 7/40), Qwen3 8B (dépasse 6 Go de VRAM, 60 à 100 s par réponse). API payantes : non utilisées (pas d'accord de budget ni de transfert) ; Mistral Small hébergé UE reste l'option si la qualité doit monter, pour des données publiques ou synthétiques seulement.

## Conséquences
- VRAM : ~3,4 Go pour le LLM. Mémoire Docker : voir PROGRESS (lot 03 bis).
- Réponses expérimentales, non validées cliniquement ; évaluation par un médecin requise (B8).
