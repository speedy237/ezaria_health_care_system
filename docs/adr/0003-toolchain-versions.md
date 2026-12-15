# ADR 0003 — Versions de la chaîne d'outils

- Statut : Accepté (lot 00)
- Date : 2026-12-15

## Décision

| Outil | Version retenue | Justification | Verrouillage |
|---|---|---|---|
| Python | **3.12** (3.12.16 déjà installé via uv) | compatibilité la plus large de l'écosystème ML (PyTorch, MONAI, sentence-transformers) ; 3.13 du PATH non utilisé pour le projet | `.python-version`, `requires-python = ">=3.12,<3.13"` |
| Gestionnaire Python | uv 0.13.13 | rapide, lockfile multiplateforme | `uv.lock` par composant |
| Node.js | 24 LTS (24.24.0 installé) | LTS en cours | `engines` + lockfile au lot 07 |
| Java | Temurin 21 LTS | Synthea (lot 01), HAPI FHIR tourne en conteneur | documenté, non requis par le runtime |
| Docker Engine / Compose | 28.1.1 / v2.35.1 (existant) | pas de mise à jour sans accord | — |

## Règles
- Toute dépendance est ajoutée via uv/npm avec lockfile commité ; la licence de chaque dépendance directe est consignée au lot qui l'introduit.
- Images Docker épinglées par tag précis (et digest au lot 09) ; jamais `latest`.
- Versions vérifiées au moment de l'ajout (registre officiel), pas de mémoire.

## Dépendances verrouillées au lot 00
Groupe `dev` racine : pytest, ruff (versions exactes dans `uv.lock`). Licences : pytest MIT, ruff MIT.
