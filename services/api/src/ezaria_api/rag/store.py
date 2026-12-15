"""Acces Postgres en lecture pour le RAG (chunks, metadonnees des parents)."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg.rows import dict_row

from .taxonomy import categorize


def database_url() -> str:
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    return (f"postgresql://{os.environ.get('POSTGRES_USER', 'ezaria')}:"
            f"{os.environ['POSTGRES_PASSWORD']}@{os.environ.get('POSTGRES_HOST', 'postgres')}:"
            f"{os.environ.get('POSTGRES_PORT', '5432')}/{os.environ.get('POSTGRES_DB', 'ezaria')}")


@contextmanager
def connect() -> Iterator[psycopg.Connection]:
    with psycopg.connect(database_url(), row_factory=dict_row, connect_timeout=5) as conn:
        yield conn


PARENT_META_SQL = """
SELECT 'document' AS parent_type, d.doc_id AS parent_id, d.title, d.pub_year, d.pub_date,
       d.journal, d.language, d.license, d.pub_types, d.has_fulltext,
       NULL::text AS overall_status, NULL::text AS last_update, '[]'::jsonb AS countries,
       (SELECT jsonb_object_agg(i.id_type, i.id_value) FROM document_identifiers i
         WHERE i.doc_id = d.doc_id) AS identifiers,
       (SELECT jsonb_agg(DISTINCT s.source_id) FROM document_sources s
         WHERE s.doc_id = d.doc_id) AS sources
  FROM documents d WHERE d.doc_id = ANY(%(docs)s)
UNION ALL
SELECT 'trial', t.nct_id, t.title, NULL, NULL, NULL, 'en', NULL, '[]'::jsonb, false,
       t.overall_status, t.last_update, t.countries,
       jsonb_build_object('nct', t.nct_id), '["ctgov"]'::jsonb
  FROM trials t WHERE t.nct_id = ANY(%(trials)s)
"""


def parent_meta(conn: psycopg.Connection, keys: set[tuple[str, str]]) -> dict[tuple[str, str], dict]:
    docs = [k[1] for k in keys if k[0] == "document"]
    trials = [k[1] for k in keys if k[0] == "trial"]
    out: dict[tuple[str, str], dict] = {}
    for r in conn.execute(PARENT_META_SQL, {"docs": docs, "trials": trials}).fetchall():
        r["categories"] = categorize(r["pub_types"], r["parent_type"])
        r["retracted"] = "retraction" in r["categories"]
        out[(r["parent_type"], r["parent_id"])] = r
    return out


def chunks_by_id(conn: psycopg.Connection, ids: list[str]) -> dict[str, dict[str, Any]]:
    rows = conn.execute(
        """SELECT chunk_id, parent_type, parent_id, field, seq, start_offset, end_offset, text,
                  parent_hash FROM chunks WHERE chunk_id = ANY(%s)""", (ids,)).fetchall()
    return {r["chunk_id"]: r for r in rows}


def source_field_text(conn: psycopg.Connection, parent_type: str, parent_id: str,
                      field: str) -> str | None:
    """Texte du champ silver d'origine, pour verifier les offsets d'une citation."""
    if parent_type == "document":
        d = conn.execute("SELECT title, abstract, body_sections FROM documents WHERE doc_id=%s",
                         (parent_id,)).fetchone()
        if d is None:
            return None
        if field in ("title", "abstract"):
            return d[field]
        if field.startswith("body:"):
            i = int(field.split(":", 1)[1])
            secs = d["body_sections"] or []
            return secs[i]["text"] if i < len(secs) else None
        return None
    t = conn.execute(
        "SELECT title, brief_summary, eligibility_text FROM trials WHERE nct_id=%s",
        (parent_id,)).fetchone()
    if t is None:
        return None
    return {"title": t["title"], "brief_summary": t["brief_summary"],
            "eligibility": t["eligibility_text"]}.get(field)
