# Runbook — EZARIA sur PC Windows (lot 09)

Pilote de recherche sur données synthétiques et publiques. **Pas un dispositif médical**, aucun usage de soins.

## Matériel de référence (poste de recette, 2026-12-16)

| Élément | Valeur mesurée |
|---|---|
| Processeur | Intel Core i5-12450HX (12e génération) |
| Mémoire | 15,7 Go, dont 12 Go alloués à WSL2 / Docker (`.wslconfig`) |
| GPU | NVIDIA RTX 4050 Laptop, 6 Go (LLM local) ; tout le reste tourne sur CPU |
| Système | Windows 11, Docker Desktop (WSL2), Compose v2, Git, uv, Node 24 (tests web seulement) |
| Espace EZARIA | images ~8,6 Go ; modèles RAG 1,9 Go ; LLM 3 Go (volume Ollama 17 Go avec les modèles du banc B1) ; données 0,7 Go ; base 0,5 Go |

Minimum conseillé : 12 Go pour Docker, 25 Go libres. Sans GPU, le LLM tourne sur CPU (réponses beaucoup plus lentes) ou se désactive : l'assistant renvoie alors les preuves seules.

## Installation (une fois)

```powershell
git clone https://github.com/speedy237/ezaria_health_care_system.git
cd ezaria_health_care_system
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1 -Download -WithImaging
```

- Crée `.env` et génère localement 9 secrets (jamais affichés, jamais dans Git).
- `-Download` télécharge les modèles verrouillés (embedding, reranker, Ministral 3 3B) ; `-WithImaging` ajoute les poids PSPNet et le jeu NLM Montgomery (usage recherche, non redistribuable). Environ 5 Go, gratuits. Sans `-Download`, rien n'est téléchargé.
- Construit les images `ezaria-api`, `ezaria-worker`, `ezaria-web`.

## Utilisation quotidienne

```powershell
powershell -ExecutionPolicy Bypass -File scripts/start.ps1      # pile prête en 62 à 81 s (mesuré)
powershell -ExecutionPolicy Bypass -File scripts/seed.ps1       # première fois : -Fetch ; rejouable sans doublon (166 s)
powershell -ExecutionPolicy Bypass -File scripts/smoke.ps1      # 14 contrôles (dont extensions) ; -WithLlm ajoute une vraie question au LLM
powershell -ExecutionPolicy Bypass -File scripts/stop.ps1       # arrête, conserve toutes les données
```

| Service | URL (liée à 127.0.0.1) |
|---|---|
| Application web | http://localhost:3000 |
| API (état) | http://127.0.0.1:8000/api/v1/status |
| Keycloak | http://localhost:8180 |
| Orthanc / OHIF | http://127.0.0.1:8042/ohif/viewer (compte `ezaria`, mot de passe `ORTHANC_PASSWORD`) |

Comptes fictifs : `dr.martin`, `dr.nguyen` (cliniciens), `chercheur.demo`, `admin.demo` ; mot de passe `EZARIA_DEMO_PASSWORD` du `.env`.

### Extensions expérimentales (lot 06, ADR 0014)

| Extension | Où | Comptes |
|---|---|---|
| Surveillance simulée | dossier patient, onglet « Surveillance » | cliniciens de l'établissement du patient |
| Résultats du laboratoire fictif | même onglet ; envoi : `seed.ps1 -LabSim` ou `docker compose --profile core run --rm worker lab-sim --patient <id> --seq <n>` | compte de service `ezaria-lab-sim` |
| Graphe sourcé | menu « Graphe » | cliniciens et chercheurs |
| Dictée | Littérature, « Poser une question » : « Dicter » ou « Importer un fichier audio » | cliniciens et chercheurs |

Couper une extension : `EZARIA_FEATURES=gateway,graph` (par exemple) dans `.env`, puis
`docker compose --profile core up -d api`. Liste vide : aucune extension. Dr Martin est rattaché à
l'Hôpital fictif Nord, Dr Nguyen à la Clinique fictive Sud : chacun ne voit que ses patients.
La dictée a besoin du modèle Whisper (`setup.ps1 -Download`, 486 Mo) ; sans lui, `start.ps1` ne
lance pas le service vocal et `/api/v1/status` l'indique.

## Sauvegarde et restauration

```powershell
powershell -ExecutionPolicy Bypass -File scripts/backup.ps1                              # backups\<horodatage>\ (20,6 Mo)
powershell -ExecutionPolicy Bypass -File scripts/restore.ps1 -BackupDir backups\<horodatage>   # vérifie sur des copies
powershell -ExecutionPolicy Bypass -File scripts/restore.ps1 -BackupDir backups\<horodatage> -Mode Apply -ConfirmOverwrite   # écrase (jamais testé sur la pile réelle)
```

Les sauvegardes contiennent des données synthétiques et des radiographies Montgomery : elles restent sur le poste.

## Tests

```powershell
uv run --group dev pytest                                                    # racine
cd services/api; $env:EZARIA_API_URL="http://127.0.0.1:8000"; uv run --group dev pytest   # dont sécurité
cd services/worker; uv run --group dev pytest                                 # EZARIA_TEST_DATABASE_URL pour l'intégration
cd services/voice; $env:EZARIA_ASR_DIR="..\..\artifacts\models\Systran__faster-whisper-small\536b0662742c02347bc0e980a01041f333bce120"; uv run --group dev pytest
powershell -ExecutionPolicy Bypass -File scripts/voice-fixtures.ps1          # audio de recette (voix Windows, synthétiques)
cd services/web; npm ci; npx playwright test                                 # Edge installé requis
```

## Dépannage

- **503 juste après le démarrage** : HAPI FHIR met jusqu'à une minute à répondre ; `start.ps1` attend désormais HAPI et Orthanc avant de rendre la main.
- **Recherche lente (10 à 30 s)** : reranking sur CPU ; ne pas lancer d'évaluation ou d'analyse lourde en parallèle.
- **Après un redémarrage de WSL** : relancer `scripts/start.ps1`. Les autres projets Docker du poste ne sont pas touchés.
- **Ne jamais** lancer `docker compose down -v` ni `docker system prune` : ils effacent les volumes (base, index, imagerie, modèles).
