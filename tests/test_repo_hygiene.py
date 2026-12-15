"""Tests de base du lot 00 : hygiene du depot, absence de secrets, presence du referentiel.

Ces tests sont hors ligne et deterministes. Ils ne valident aucune fonctionnalite clinique.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

REFERENCE_DOCS = [
    "CLAUDE.md",
    "MASTER_PROMPT.md",
    "PRODUCT_SPEC.md",
    "SYSTEM_ARCHITECTURE.md",
    "DATA_SOURCES.md",
    "DATA_GOVERNANCE.md",
    "CLINICAL_SAFETY.md",
    "ACCEPTANCE_CRITERIA.md",
    "PROGRESS.md",
] + [f"prompts/{n}" for n in (
    "00_AUDIT.md", "01_ACQUISITION.md", "02_DATA_PLATFORM.md", "03_RAG.md", "04_CLINICAL.md",
    "05_VISION.md", "06_EXTENSIONS.md", "07_UI.md", "08_VALIDATION.md", "09_LOCAL.md", "10_CLOUD.md",
)]

LOT00_DELIVERABLES = [
    ".gitignore",
    ".gitattributes",
    ".env.example",
    "pyproject.toml",
    "uv.lock",
    "scripts/audit.ps1",
    "scripts/audit.sh",
    "docs/audit/ENVIRONMENT_AUDIT.md",
    "docs/PLAN_P0_P1.md",
    "docs/adr/0001-monorepo-structure.md",
    "docs/adr/0002-runtime-local-docker-desktop-wsl2.md",
    "docs/adr/0003-toolchain-versions.md",
    "docs/adr/0004-compose-profiles-budget.md",
]

# Motifs de secrets courants (cles cloud, tokens GitHub, cles privees, cles API generiques).
SECRET_PATTERNS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
]


def tracked_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True
    ).stdout.decode("utf-8")
    return [ROOT / p for p in out.split("\0") if p]


@pytest.mark.parametrize("rel", REFERENCE_DOCS)
def test_reference_documents_preserved(rel: str) -> None:
    path = ROOT / rel
    assert path.is_file(), f"document de reference manquant : {rel}"
    assert path.stat().st_size > 0


@pytest.mark.parametrize("rel", LOT00_DELIVERABLES)
def test_lot00_deliverables_present(rel: str) -> None:
    assert (ROOT / rel).is_file(), f"livrable du lot 00 manquant : {rel}"


def test_gitignore_protects_secrets_data_and_artifacts() -> None:
    lines = {ln.strip() for ln in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()}
    for required in (".env", "artifacts/", "data/*", ".venv/", "node_modules/"):
        assert required in lines, f".gitignore doit contenir {required!r}"
    assert "!.env.example" in lines


def test_no_env_file_or_data_tracked() -> None:
    rels = [p.relative_to(ROOT).as_posix() for p in tracked_files()]
    assert ".env" not in rels
    assert not [r for r in rels if r.startswith("artifacts/")]
    allowed_data = {"data/README.md"}
    leaked = [r for r in rels if r.startswith("data/") and r not in allowed_data
              and not r.startswith("data/fixtures/")]
    assert not leaked, f"donnees suivies par Git : {leaked}"


def test_env_example_has_no_secret_values() -> None:
    sensitive = re.compile(r"(PASSWORD|SECRET|API_KEY|TOKEN)$")
    for raw in (ROOT / ".env.example").read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        key, _, value = line.partition("=")
        if sensitive.search(key):
            assert value == "", f"{key} doit rester vide dans .env.example"


def test_no_secret_patterns_in_tracked_files() -> None:
    hits = []
    for path in tracked_files():
        if not path.is_file() or path.stat().st_size > 2_000_000:
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        for pat in SECRET_PATTERNS:
            if pat.search(text):
                hits.append(f"{path.relative_to(ROOT)}: {pat.pattern}")
    assert not hits, f"secrets potentiels : {hits}"


def test_progress_keeps_blockers_section() -> None:
    text = (ROOT / "PROGRESS.md").read_text(encoding="utf-8")
    assert "Lot 00" in text
    assert "Blocages" in text
