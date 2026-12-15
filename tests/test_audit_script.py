"""Execute reellement scripts/audit.ps1 (Windows uniquement) et verifie le contrat du rapport.

Le script est en lecture seule ; le rapport est ecrit dans un dossier temporaire.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(
    sys.platform != "win32" or shutil.which("powershell") is None,
    reason="audit.ps1 cible Windows PowerShell",
)


def test_audit_ps1_produces_anonymised_report(tmp_path: Path) -> None:
    proc = subprocess.run(
        [
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(ROOT / "scripts" / "audit.ps1"),
            "-OutDir", str(tmp_path), "-Quiet",
        ],
        check=False, capture_output=True, timeout=300,
    )
    assert proc.returncode == 0, proc.stderr.decode(errors="replace")
    reports = list(tmp_path.glob("env-windows-*.json"))
    assert len(reports) == 1
    raw = reports[0].read_text(encoding="utf-8")
    data = json.loads(raw)

    assert data["schema"] == "ezaria.audit.windows/v1"
    for key in ("os", "memory", "cpu", "gpus", "drives", "wsl", "docker", "ports", "tools"):
        assert key in data, key
    assert data["memory"]["total_gb"] > 0
    assert {"git", "python", "uv", "node"} <= {t["name"] for t in data["tools"]}

    # Anonymisation : ni nom d'utilisateur, ni nom d'hote, ni chemin de profil.
    for env_var in ("USERNAME", "COMPUTERNAME", "USERPROFILE"):
        value = os.environ.get(env_var)
        if value:
            assert value.lower() not in raw.lower(), f"{env_var} present dans le rapport"
