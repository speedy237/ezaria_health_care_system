# ADR 0014 — Extensions P1 : voix, graphe, surveillance simulée, gateway laboratoire

Statut : accepté (lot 06, 17 décembre 2026). Toutes les extensions sont **expérimentales**.

## Contexte

Le lot 06 ajoute, après la tranche verticale P0, quatre extensions demandées par PRODUCT_SPEC (P1) :
dictée FR/EN avec confirmation, graphe biomédical sourcé, rejeu de signaux synthétiques, deux
établissements et un laboratoire fictifs reliés par FHIR. Contraintes : tout local, gratuit, données
synthétiques ou publiques, aucun envoi externe, pas de mock silencieux.

## Décisions

1. **Interrupteurs** : `EZARIA_FEATURES` (défaut `gateway,monitoring,graph,voice`, vide = aucune).
   Une extension coupée répond `404 {"status":"disabled"}` sur toutes ses routes et disparaît de
   l'interface (`GET /api/v1/features`). Son état réel figure dans `/api/v1/status`
   (`ext_*` : `experimental`, ou `unavailable` avec la raison, par exemple service vocal injoignable).
2. **Voix** : service séparé `voice` (réseau interne, sans port publié, conteneur en lecture seule,
   1,5 Go max). Modèle verrouillé :

   | Champ | Valeur |
   |---|---|
   | Modèle | `Systran/faster-whisper-small` révision `536b0662742c02347bc0e980a01041f333bce120` |
   | Licence | MIT (modèle et faster-whisper 1.2.1) |
   | Exécution | CPU, int8, 4 threads, hors ligne (`HF_HUB_OFFLINE=1`) |
   | Taille | 486 Mo, empreintes SHA-256 dans `services/api/models/models.lock.json` |
   | Langues testées | français, anglais (détection automatique) |
   | Statut | EXPERIMENTAL |

   `av` est borné `<16` : av 16+ a supprimé un argument utilisé par faster-whisper 1.2.1.
   Le texte transcrit revient **en brouillon** (`draft_requires_confirmation`) ; l'interface
   l'affiche dans un champ modifiable et ne l'utilise qu'après « Utiliser ce texte ». La
   confirmation est journalisée (identifiant, modifié ou non) ; ni l'audio ni le texte ne sont
   conservés ou journalisés.
3. **Graphe dans PostgreSQL** (tables `kg_nodes`, `kg_edges`, `kg_evidence`) plutôt que Neo4j :
   1 083 relations ne justifient pas un service de plus (mémoire WSL bornée, ADR 0004). Seules
   relations admises : sujets majeurs MeSH de la NLM (PubMed, Europe PMC), co-indexation dans une
   même notice, conditions et interventions déclarées sur ClinicalTrials.gov, correspondance de
   libellé exacte (signalée « non validée »). **Toute relation a au moins une source** (chemin et
   SHA-256 du fichier bronze) ; l'API renvoie 500 si ce n'est pas le cas. Aucune relation n'est
   inférée par un modèle. Reconstruction complète et transactionnelle, empreinte du graphe stable
   entre deux exécutions.
4. **Surveillance simulée** : scénario déterministe par patient (180 points, pas de 10 s), rejoué
   en flux SSE. Règles de démonstration non validées (SpO₂ < 90 %, FC > 120/min, FR > 24/min,
   3 points consécutifs) ; chaque événement porte `simulated: true`. Ce ne sont pas des alarmes.
5. **Établissements et gateway** : organisations FHIR `ezaria-org-nord`, `ezaria-org-sud`,
   `ezaria-org-biosim-lab` (étiquette synthétique). Une affectation de soin ne suffit plus :
   le clinicien doit aussi appartenir à l'établissement du patient. Le laboratoire fictif est un
   compte de service Keycloak (`client_credentials`, rôle `lab_feed`, jeton de 5 minutes) qui ne
   peut appeler que `POST /api/v1/gateway/lab-results`. La gateway refuse tout ce qui n'est pas une
   transaction d'Observations/DiagnosticReport synthétiques, émises par ce laboratoire, en UCUM,
   pour un patient rattaché, sans référence externe, en `POST` conditionnel ; elle limite la taille
   (256 Ko) et le type de contenu, dédoublonne par identifiant de message, journalise acceptations
   et rejets, puis verse au serveur FHIR et crée un événement patient.

## Conséquences

- Le compte de service et le rôle sont ajoutés aux installations existantes par
  `scripts/keycloak-sync.ps1` (import partiel, sans écraser).
- `/api/v1/me` renvoie l'établissement ; le test du lot 04 a été adapté.
- Limites : voir PROGRESS.md, lot 06.
