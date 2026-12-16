# ADR 0009 — Dossier patient synthétique FHIR, identité OIDC et RBAC par patient

- Statut : Accepté (lot 04)
- Date : 2026-12-16

## Décisions
1. **Serveur FHIR** : HAPI FHIR JPA Server `hapiproject/hapi:v9.0.0-1` (Apache-2.0), FHIR R4, base dédiée `hapi` dans le PostgreSQL existant (rôle `hapi`, mot de passe local). **Non publié sur l'hôte** : HAPI n'a pas d'authentification propre, seul l'API EZARIA y accède sur le réseau interne. Désactivés : Clinical Reasoning, CDS Hooks, MDM, bulk, GraphQL, souscriptions, références externes, chargement d'IG ; aucun appel sortant.
2. **Chargement** (`ezaria-worker fhir-load`) : bundles Synthea de la zone bronze (checksum vérifié) convertis en `PUT Type/id` (rechargement idempotent), envoyés par lots de 400 dans l'ordre des dépendances, intégrité référentielle active. Chaque ressource porte l'étiquette `synthetic` et `meta.source = synthea-4.0.0#<sha256 du bundle>`. Types retirés et comptés dans `fhir_loads.dropped_types` : Claim, ExplanationOfBenefit, DocumentReference, MedicationAdministration, SupplyDelivery, Provenance (volumineux ou administratifs, ou référant des ressources retirées).
3. **Identité** : Keycloak 26.8.3 (Apache-2.0), `start-dev` avec base PostgreSQL `keycloak`, realm importé depuis `infra/keycloak/ezaria-realm.json` (mots de passe injectés par placeholders depuis `.env`). Rôles realm : `clinician`, `researcher`, `admin`. Comptes **fictifs** de démonstration. Client `ezaria-web` (public, PKCE S256) pour le lot 07 ; client `ezaria-dev-cli` (password grant) réservé aux tests locaux, à supprimer hors poste local.
4. **API** : jetons RS256 vérifiés (JWKS interne, émetteur public `http://localhost:8180/realms/ezaria`, audience `ezaria-api`, expiration). RBAC côté serveur : clinicien → seuls patients assignés (`care_assignments`) ; chercheur → corpus seulement ; admin → aucun accès clinique ni corpus par défaut (inventaire seulement). Patient non assigné et patient inexistant renvoient la même réponse 404 (pas d'énumération). Chaque accès patient est audité (`audit_log` : acteur, action, patient, autorisé ou non ; aucun contenu clinique).
5. **Biologie** : valeurs et unités telles que fournies ; contrôle UCUM structurel (système `http://unitsofmeasure.org` et code présents), pas de validation grammaticale complète. Valeurs de référence : affichées si présentes dans la ressource, sinon « absente de la source » ; **jamais inventées** (Synthea n'en fournit pas). Aucune interprétation automatique.
6. **Résumé** : règles déterministes (sans LLM) ; chaque élément porte sa provenance (ressource, version, `meta.source`, étiquette synthétique) ; données manquantes listées.
7. **Essais** : recoupement lexical entre problèmes actifs et pathologies des essais du corpus local (petite table d'équivalences documentée). Critères affichés tels que publiés, statut « inconnu - validation humaine requise » ; **aucune éligibilité calculée**. Revue humaine enregistrée (`trial_reviews` : à discuter / non pertinent / informations manquantes), auditée.
8. **Patients ciblés** : 2 patientes synthétiques avec cancer du sein générées par Synthea (module « keep » sur SNOMED 254837009, femmes 50-80 ans, seed 404) pour exercer la recherche d'essais.

## Conséquences
- Mémoire : voir PROGRESS (lot 04). HAPI ~0,9-1,5 Go, Keycloak ~0,5-0,77 Go.
- Les dossiers Synthea (Massachusetts, terminologies US) ne reflètent pas la pratique française.
- Sans terminologie complète (SNOMED/LOINC/UCUM), le recoupement d'essais est volontairement rudimentaire.
