# ezaria-acquisition (lot 01)

Acquisition de données publiques autorisées et synthétiques vers la zone bronze. Pilote de recherche, pas un dispositif médical.

```powershell
cd pipelines/acquisition
uv sync --group dev --extra dicom
uv run ezaria-acq catalog                         # sources et statuts
uv run ezaria-acq plan --quota smoke              # comptages réels + estimation d'espace
uv run ezaria-acq fetch --source pubmed --quota smoke --dry-run
uv run ezaria-acq fetch --source pubmed --quota smoke
uv run ezaria-acq fetch --source europepmc --quota smoke
uv run ezaria-acq fetch --source pmc_oa --quota smoke      # candidats issus d'Europe PMC
uv run ezaria-acq fetch --source ctgov --quota smoke
uv run ezaria-acq fetch --source synthea --quota smoke --install-tool
uv run ezaria-acq synth-dicom --out ..\..\data\fixtures\dicom\synthetic_phantom_001.dcm
uv run ezaria-acq verify
uv run ezaria-acq import-manual --source has --file <pdf> --title "<titre>" --url <url> --license-note "<note>"
```

Options de `fetch` : `--limit N` (nouveaux enregistrements), `--max-bytes B` (défaut 200 Mo par exécution ; Synthea P0 = ~550 Mo, passer `--max-bytes 700000000`), `--dry-run`, `--query`, `--ids` (pmc_oa).

Variables optionnelles (hors Git) : `NCBI_API_KEY`, `NCBI_EMAIL` (débit PubMed 10 req/s au lieu de 3), `EZARIA_DATA_DIR`, `EZARIA_TOOLS_DIR`.

Tests : `uv run pytest` (hors ligne) ; `uv run pytest -m network` (smoke API réelles, dossier temporaire).

Gouvernance : `registry/sources.json` ; décisions : `docs/adr/0005-acquisition-bronze-et-licences.md`.
