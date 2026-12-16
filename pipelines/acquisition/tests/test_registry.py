import json
from pathlib import Path

import pytest

from ezaria_acq.cli import main, run_fetch
from ezaria_acq.registry import DEFAULT_REGISTRY, AccessDenied, Registry, RegistryError, validate


def test_registry_is_valid_and_complete(registry: Registry) -> None:
    expected = {"pubmed", "europepmc", "pmc_oa", "ctgov", "synthea", "has", "inca", "orphadata",
                "tcia", "clinvar", "civic", "opentargets", "gdc", "brats", "ptbxl",
                "mimic_iv", "mimic_cxr", "adni", "nlm_montgomery_cxr"}
    assert set(registry.sources) == expected


def test_controlled_sources_are_blocked(registry: Registry) -> None:
    for sid in ("mimic_iv", "mimic_cxr", "adni"):
        assert registry.get(sid).status == "BLOCKED"


def test_approved_sources_have_license_evidence(registry: Registry) -> None:
    for s in registry.sources.values():
        if s.status == "APPROVED":
            assert s.get("license_evidence"), s.id
            assert s.get("license_checked"), s.id


def test_controlled_cannot_be_approved() -> None:
    data = json.loads(Path(DEFAULT_REGISTRY).read_text(encoding="utf-8"))
    for s in data["sources"]:
        if s["source_id"] == "mimic_iv":
            s["status"] = "APPROVED"
            s["license_evidence"] = ["x"]
    with pytest.raises(RegistryError):
        validate(data)


@pytest.mark.parametrize("sid", ["has", "tcia", "mimic_iv", "adni"])
def test_fetch_refused_for_non_approved(registry: Registry, data_dir: Path, sid: str) -> None:
    with pytest.raises(AccessDenied):
        registry.require_fetchable(sid)
    assert not data_dir.exists()


def test_cli_refuses_blocked_source_import(data_dir: Path, tmp_path: Path) -> None:
    f = tmp_path / "doc.pdf"
    f.write_bytes(b"%PDF-1.4 synthetic")
    rc = main(["import-manual", "--source", "mimic_iv", "--file", str(f), "--title", "t",
               "--url", "https://example.invalid", "--license-note", "n"])
    assert rc == 3
    assert not (data_dir / "bronze" / "mimic_iv").exists()


def test_manual_import_is_idempotent_and_pending_review(data_dir: Path, tmp_path: Path) -> None:
    f = tmp_path / "reco.pdf"
    f.write_bytes(b"%PDF-1.4 synthetic recommendation")
    args = ["import-manual", "--source", "has", "--file", str(f), "--title", "Reco test",
            "--url", "https://www.has-sante.fr/", "--license-note", "a verifier"]
    assert main(args) == 0
    assert main(args) == 0
    manifest = (data_dir / "bronze" / "has" / "manifest.jsonl").read_text(encoding="utf-8")
    records = [json.loads(x) for x in manifest.splitlines() if '"record"' in x]
    assert len(records) == 1
    assert records[0]["license_review"] == "pending"


def test_run_fetch_rejects_non_positive_limit(registry: Registry, data_dir: Path) -> None:
    with pytest.raises(ValueError):
        run_fetch(registry, "ctgov", limit=0, ddir=data_dir)
