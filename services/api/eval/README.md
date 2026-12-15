# Jeu d'évaluation RAG v1 (lot 03)

- `queries_v1.jsonl` : 46 requêtes. 40 « known-item » (20 cibles du corpus, chacune en anglais
  et en français, formulées en paraphrase du titre) et 6 requêtes hors corpus qui doivent
  conduire à une abstention.
- **Annotation : rédigée par Claude (IA), non experte, provisoire.** La pertinence est
  définie par l'identité du document cible, pas par un jugement clinique. Ce jeu mesure la
  capacité à retrouver un document connu ; il ne mesure ni l'exactitude médicale ni la
  fidélité d'une réponse générée. Une revue par un médecin référent (blocage B8) reste requise.
- Le seuil d'abstention a été fixé à 0,30 (score reranker après sigmoïde) **avant** l'exécution
  de l'évaluation ; il n'existe pas de jeu séparé de calibration.
