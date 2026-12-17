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


# Lot 06 : cloisonnement par etablissement fictif. Un patient rattache a un etablissement n'est
# visible que d'un clinicien assigne ET membre de cet etablissement (defense en profondeur : une
# assignation erronee vers un autre etablissement ne suffit pas).
_ALLOWED = """
    SELECT ca.patient_id FROM care_assignments ca
    LEFT JOIN patient_establishment pe ON pe.patient_id = ca.patient_id
    WHERE ca.username = %(u)s
      AND (pe.org_id IS NULL OR EXISTS (SELECT 1 FROM establishment_members m
                                        WHERE m.username = ca.username AND m.org_id = pe.org_id))
"""


def assigned_patients(conn: psycopg.Connection, p: Principal) -> list[str]:
    if not p.has("clinician"):
        return []
    return [r["patient_id"] for r in conn.execute(
        _ALLOWED + " ORDER BY ca.patient_id", {"u": p.username})]


def establishments_of(conn: psycopg.Connection, username: str) -> list[dict[str, str]]:
    return [dict(r) for r in conn.execute(
        """SELECT e.org_id, e.name, e.kind FROM establishment_members m
           JOIN establishments e USING (org_id) WHERE m.username = %s ORDER BY e.org_id""",
        (username,))]


def require_patient(conn: psycopg.Connection, p: Principal, patient_id: str, action: str) -> None:
    """Seul un clinicien assigne accede au dossier. Meme reponse 404 si absent ou interdit
    (pas d'enumeration des patients). Chaque tentative est auditee."""
    ok = p.has("clinician") and conn.execute(
        _ALLOWED + " AND ca.patient_id = %(p)s", {"u": p.username, "p": patient_id}
    ).fetchone() is not None
    audit(conn, p.username, action, patient_id, allowed=ok)
    if not ok:
        raise HTTPException(404, NOT_FOUND)
