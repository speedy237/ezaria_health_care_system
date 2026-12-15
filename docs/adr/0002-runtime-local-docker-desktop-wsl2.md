# ADR 0002 — Runtime local : Docker Desktop (WSL2) existant

- Statut : Accepté (lot 00)
- Date : 2026-12-15

## Contexte
L'audit montre Docker Desktop 4.41.2 / Compose v2.35.1 fonctionnel sur WSL2, sans distribution Linux utilisateur, avec un plafond WSL de 8 Go de RAM et d'autres projets actifs. DEPLOYMENT_LOCAL.md recommande le filesystem WSL pour les performances.

## Décision
- Utiliser **le Docker Desktop existant, sans changer sa version ni `.wslconfig`**.
- Dépôt sur NTFS (`C:\…`) pour le pilote ; pas d'installation d'Ubuntu WSL à ce stade.
- Ports publiés uniquement sur `127.0.0.1`. Ports par défaut libres : web 3000, api 8000, postgres 5432, qdrant 6333, fhir 8080, orthanc 8042, keycloak 8180.
- Nom de projet Compose dédié `ezaria` pour isoler volumes et réseaux des autres stacks.
- Jamais `docker compose down -v`, `docker system prune` ou arrêt d'un conteneur tiers sans accord.

## Options à décider par Louis (non bloquantes pour les lots 01-02)
1. Installer une distribution Ubuntu WSL pour accélérer les bind mounts (installation système → accord requis).
2. Monter `memory=` de `.wslconfig` à 10 Go si les profils `core` + `imaging` doivent coexister (modification système → accord requis).

## Conséquences
Les scripts restent compatibles Windows PowerShell 5.1. Le budget mémoire (ADR 0004) est la contrainte principale.
