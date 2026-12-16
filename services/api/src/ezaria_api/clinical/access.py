"""Controle d'acces par patient et journal d'audit (sans contenu clinique)."""

from __future__ import annotations

import psycopg
from fastapi import HTTPException
from psycopg.types.json import Jsonb

from .auth import Principal

NOT_FOUND = "patient introuvable ou non autorise"


def audit(conn: psycopg.Connection, actor: str, action: str, target: str | None,
          **details: object) -> None:
    conn.execute("INSERT INTO audit_log(actor, action, target, details) VALUES (%s, %s, %s, %s)",
                 (actor, action, target, Jsonb(details)))
    conn.commit()


def assigned_patients(conn: psycopg.Connection, p: Principal) -> list[str]:
    if not p.has("clinician"):
        return []
    return [r["patient_id"] for r in conn.execute(
        "SELECT patient_id FROM care_assignments WHERE username = %s ORDER BY patient_id",
        (p.username,))]


def require_patient(conn: psycopg.Connection, p: Principal, patient_id: str, action: str) -> None:
    """Seul un clinicien assigne accede au dossier. Meme reponse 404 si absent ou interdit
    (pas d'enumeration des patients). Chaque tentative est auditee."""
    ok = p.has("clinician") and conn.execute(
        "SELECT 1 FROM care_assignments WHERE username = %s AND patient_id = %s",
        (p.username, patient_id)).fetchone() is not None
    audit(conn, p.username, action, patient_id, allowed=ok)
    if not ok:
        raise HTTPException(404, NOT_FOUND)
