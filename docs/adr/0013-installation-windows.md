# ADR 0013 — Installation Windows reproductible et interface conteneurisée

Statut : accepté (lot 09, 2026-12-17)

## Contexte
Jusqu'au lot 08, l'interface web tournait hors Docker (`next start`) et l'installation reposait sur une dizaine de commandes dispersées dans PROGRESS.md. Le lot 09 demande une installation reproductible sur PC Windows, un seed idempotent, un smoke et une sauvegarde/restauration testés.

## Décision
- Service `web` dans `compose.yaml` (profil core) : image `ezaria-web:0.9.0` construite depuis `node:24-alpine` épinglé par digest, sortie Next.js standalone, utilisateur non root, système de fichiers en lecture seule, 512 Mo, port 127.0.0.1:3000. Le BFF parle à l'API et à Keycloak par le réseau interne ; le navigateur voit Keycloak sur localhost:8180.
- Secret `WEB_SESSION_SECRET` (48 octets aléatoires, base64url) généré par `init-env.ps1`, jamais affiché.
- Six scripts PowerShell 5.1 (`setup`, `start`, `stop`, `seed`, `smoke`, `backup`/`restore`) et une bibliothèque commune `lib-ezaria.ps1`. Les téléchargements volumineux exigent `-Download` explicite. `stop.ps1` utilise `docker compose stop` ; aucun script n'appelle `down -v` ni `prune`.
- `start.ps1` attend la santé de PostgreSQL, Keycloak, API et web puis une vraie réponse de HAPI et Orthanc (qui n'ont pas de sonde).

## Conséquences
- Une installation propre se fait en quatre commandes ; temps mesurés dans docs/RUNBOOK_LOCAL.md.
- Le mode Apply de la restauration reste non testé sur la pile réelle (écrasement).
- La recette « clone propre » valide installation et construction ; elle ne relance pas une seconde pile complète en parallèle (mémoire du poste).
