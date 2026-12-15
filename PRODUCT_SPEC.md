# Produit
EZARIA Healthcare System — TEVUNOR AI. Plateforme de recherche clinique multimodale, FR/EN, centrée sur les professionnels. Domaines: oncologie (premier scénario), neurodégénérescence et maladies rares (extensions).
## P0 obligatoire
Assistant scientifique RAG avec citations vérifiables, recherche d'essais cliniques, dossier synthétique FHIR, chronologie et observations biologiques, une tâche d'imagerie ciblée sur un dataset autorisé, synthèse contextualisée avec provenance et incertitude, authentification, audit, interface web fonctionnelle. Mode expert (questions scientifiques) et mode interprétation (résultats patient). Aucun diagnostic autonome, prescription ni alerte réelle.
## P1 extensions
IRM/CT/PET/échographie chacun derrière feature flag et seulement si modèle, indication, licence et tests disponibles; graphe biomédical; mode vocal FR/EN avec confirmation des transcriptions; surveillance simulée; deux établissements et laboratoire fictifs via FHIR; présélection explicable d'essais sans déclarer l'éligibilité; simulation de scénarios exclusivement de recherche, sans prédiction d'efficacité individuelle.
## Profils
Médecin, spécialiste, chirurgien, radiologue, infirmier, biologiste, interne/résident, chercheur, administrateur. Matrice RBAC minimale: clinicien accède aux patients assignés, chercheur uniquement corpus/données autorisées, administrateur gère comptes sans accès clinique par défaut. Cofondateurs: Gael Kamdem (R&D IA), Raissa Nzouadjeu (biologie), Jordan Yiyueme (plateforme/MLOps); médecin référent à recruter.
