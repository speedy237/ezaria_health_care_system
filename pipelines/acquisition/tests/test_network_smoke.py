"""Smoke reseau REEL (API publiques). Exclu par defaut ; lancer avec : uv run pytest -m network

Ecrit uniquement dans un dossier temporaire, quotas minimes (2 enregistrements par source).
"""

from pathlib import Path

import pytest

from ezaria_acq.cli import run_fetch
from ezaria_acq.registry import Registry
from ezaria_acq.storage import SourceStore
from ezaria_acq.verify import verify_source

pytestmark = pytest.mark.network


@pytest.mark.parametrize("sid", ["pubmed", "europepmc", "ctgov"])
def test_real_api_fetch_and_resume(registry: Registry, data_dir: Path, sid: str) -> None:
    s1 = run_fetch(registry, sid, limit=2, ddir=data_dir)
    s2 = run_fetch(registry, sid, limit=2, ddir=data_dir)
    assert s1.new_records == 2 and s2.new_records == 2
    report = verify_source(SourceStore(data_dir, sid))
    assert report["status"] == "PASS"
    assert report["unique_records"] == report["records"] == 4


def test_real_pmc_oa_license_gate(registry: Registry, data_dir: Path) -> None:
    run_fetch(registry, "europepmc", limit=3, ddir=data_dir)
    s = run_fetch(registry, "pmc_oa", limit=1, ddir=data_dir)
    assert s.new_records + s.rejected >= 1
    recs = [e for e in SourceStore(data_dir, "pmc_oa").entries() if e["kind"] == "record"]
    assert all(r["license"] in {"CC0", "CC BY"} for r in recs)
