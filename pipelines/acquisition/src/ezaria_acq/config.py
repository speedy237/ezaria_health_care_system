"""Chemins, quotas et requetes par defaut (DATA_SOURCES.md)."""

from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[4]


def data_dir() -> Path:
    return Path(os.environ.get("EZARIA_DATA_DIR", REPO_ROOT / "data"))


def tools_dir() -> Path:
    return Path(os.environ.get("EZARIA_TOOLS_DIR", REPO_ROOT / "artifacts" / "tools"))


# Quotas d'enregistrements par source. Les volumes sont des objectifs, pas des donnees acquises.
QUOTAS: dict[str, dict[str, int]] = {
    "smoke": {"pubmed": 50, "europepmc": 50, "pmc_oa": 10, "ctgov": 20, "synthea": 10},
    "p0": {"pubmed": 5000, "europepmc": 5000, "pmc_oa": 500, "ctgov": 1000, "synthea": 100},
}

# Plafond d'octets par defaut d'une execution (protection disque) ; surchargeable par --max-bytes.
DEFAULT_MAX_BYTES = 200 * 1024 * 1024

# Taille moyenne par enregistrement (octets), pour le plan. Valeurs mesurees au smoke du
# 2026-12-15 (arrondies au-dessus) : pubmed ~10,6 Ko, europepmc ~7,1 Ko, pmc_oa ~138 Ko,
# ctgov ~12 Ko, synthea ~5,4 Mo par patient.
EST_BYTES_PER_RECORD = {
    "pubmed": 11_000, "europepmc": 8_000, "pmc_oa": 140_000, "ctgov": 13_000, "synthea": 5_500_000,
}

# Premier scenario : oncologie (PRODUCT_SPEC.md). Requetes explicites et versionnees.
DEFAULT_QUERIES: dict[str, str] = {
    "pubmed": '"breast neoplasms"[MeSH Terms] AND ("2021/01/01"[PDAT] : "2026/12/31"[PDAT]) '
              'AND hasabstract[text]',
    "europepmc": '"breast cancer" AND OPEN_ACCESS:y AND (LICENSE:"cc by" OR LICENSE:"cc0") '
                 'AND FIRST_PDATE:[2021-01-01 TO 2026-12-31]',
    "ctgov": "breast cancer",
    "pmc_oa": "from-europepmc",
    "synthea": "seed=20261215;reference_date=20261201;state=Massachusetts",
}
