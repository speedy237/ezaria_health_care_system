"""EZARIA API (lot 02) : sante des services et inventaire des donnees.

Pilote de recherche, pas un dispositif medical. Authentification/RBAC : lot 04 (Keycloak).
En attendant, l'API n'est publiee que sur 127.0.0.1 et n'expose aucune donnee individuelle.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import httpx
import psycopg
from fastapi import FastAPI, Response
from psycopg.rows import dict_row

from . import __version__

PILOT_STATUS = os.environ.get("EZARIA_PILOT_STATUS", "research-pilot-not-a-medical-device")

app = FastAPI(
    title="EZARIA Healthcare System API",
    version=__version__,
    description="TEVUNOR AI - pilote de recherche. Pas un dispositif medical. "
                "Donnees publiques autorisees et patients synthetiques uniquement.",
)


def database_url() -> str:
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    return (f"postgresql://{os.environ.get('POSTGRES_USER', 'ezaria')}:"
            f"{os.environ['POSTGRES_PASSWORD']}@{os.environ.get('POSTGRES_HOST', 'postgres')}:"
            f"{os.environ.get('POSTGRES_PORT', '5432')}/{os.environ.get('POSTGRES_DB', 'ezaria')}")


def qdrant_url() -> str:
    return os.environ.get("QDRANT_URL", "http://qdrant:6333")


@contextmanager
def db() -> Iterator[psycopg.Connection]:
    with psycopg.connect(database_url(), row_factory=dict_row, connect_timeout=3) as conn:
        yield conn


@app.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "live", "version": __version__}


@app.get("/health/ready")
def ready(response: Response) -> dict[str, Any]:
    checks: dict[str, Any] = {}
    try:
        with db() as conn:
            row = conn.execute("SELECT max(version) AS v FROM schema_migrations").fetchone()
        checks["postgres"] = {"status": "ok", "schema": row["v"]}
    except Exception as exc:  # noqa: BLE001 - rapporte l'etat reel du service
        checks["postgres"] = {"status": "error", "error": type(exc).__name__}
    try:
        headers = {}
        if os.environ.get("QDRANT_API_KEY"):
            headers["api-key"] = os.environ["QDRANT_API_KEY"]
        r = httpx.get(f"{qdrant_url()}/readyz", timeout=3, headers=headers)
        checks["qdrant"] = {"status": "ok" if r.status_code == 200 else "error",
                            "http": r.status_code}
    except httpx.HTTPError as exc:
        checks["qdrant"] = {"status": "error", "error": type(exc).__name__}
    ok = all(c["status"] == "ok" for c in checks.values())
    response.status_code = 200 if ok else 503
    return {"status": "ready" if ok else "not_ready", "checks": checks}


@app.get("/api/v1/status")
def status() -> dict[str, Any]:
    """Statut reel des capacites. Rien n'est annonce operationnel sans implementation."""
    return {
        "pilot_status": PILOT_STATUS,
        "version": __version__,
        "capabilities": {
            "data_inventory": "operational-research",
            "lexical_index": "operational-research",
            "rag_assistant": "unavailable (lot 03)",
            "fhir_records": "unavailable (lot 04)",
            "imaging": "unavailable (lot 05)",
            "authentication": "unavailable (lot 04) - API liee a 127.0.0.1 uniquement",
        },
    }


@app.get("/api/v1/inventory")
def get_inventory() -> dict[str, Any]:
    from .inventory_sql import fetch_inventory

    with db() as conn:
        return fetch_inventory(conn)
