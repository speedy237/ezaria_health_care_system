"""Tests API sans dependance externe : les services absents doivent etre rapportes, pas simules."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ezaria_api import inventory_sql
from ezaria_api.main import app

ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    # Ports reserves et inaccessibles : verifie le comportement degrade reel.
    monkeypatch.setenv("DATABASE_URL", "postgresql://x:y@127.0.0.1:1/none")
    monkeypatch.setenv("QDRANT_URL", "http://127.0.0.1:1")
    return TestClient(app)


def test_live(client: TestClient) -> None:
    r = client.get("/health/live")
    assert r.status_code == 200 and r.json()["status"] == "live"


def test_ready_reports_unavailable_services(client: TestClient) -> None:
    r = client.get("/health/ready")
    assert r.status_code == 503
    body = r.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["postgres"]["status"] == "error"
    assert body["checks"]["qdrant"]["status"] == "error"


def test_status_does_not_claim_unimplemented_capabilities(client: TestClient) -> None:
    body = client.get("/api/v1/status").json()
    text = str(body).lower()
    assert "not-a-medical-device" in text or "pas un dispositif" in text
    for cap in ("rag", "fhir", "imaging", "auth"):
        assert cap in text
    assert "unavailable" in text


def _sql_constant(path: Path) -> str:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "INVENTORY_SQL" for t in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f"INVENTORY_SQL absent de {path}")


def test_inventory_sql_matches_worker() -> None:
    worker = ROOT / "services/worker/src/ezaria_worker/inventory.py"
    assert inventory_sql.INVENTORY_SQL == _sql_constant(worker)
