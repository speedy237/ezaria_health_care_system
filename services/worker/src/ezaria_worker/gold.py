"""Silver -> Gold : chunks avec offsets et index lexical PostgreSQL (tsvector + GIN).

Incremental : un parent n'est re-decoupe que si son content_hash a change. Les embeddings
denses (Qdrant) relevent du lot 03.
"""

from __future__ import annotations

from collections import Counter
from typing import Any

import psycopg

from .chunking import chunk_text

ENGLISH = {None, "", "eng", "en", "english"}


def ts_config(language: str | None) -> str:
    return "english" if (language or "").lower() in ENGLISH else "simple"


def document_fields(d: dict[str, Any]) -> list[tuple[str, str]]:
    fields = [("title", d["title"])]
    if d["abstract"]:
        fields.append(("abstract", d["abstract"]))
    for i, sec in enumerate(d["body_sections"] or []):
        fields.append((f"body:{i}", sec["text"]))
    return fields


def trial_fields(t: dict[str, Any]) -> list[tuple[str, str]]:
    out = [("title", t["title"])]
    if t["brief_summary"]:
        out.append(("brief_summary", t["brief_summary"]))
    if t["eligibility_text"]:
        out.append(("eligibility", t["eligibility_text"]))
    return out


def _rebuild(conn: psycopg.Connection, parent_type: str, parent_id: str, parent_hash: str,
             fields: list[tuple[str, str]], cfg: str, metrics: Counter) -> None:
    conn.execute("DELETE FROM chunks WHERE parent_type=%s AND parent_id=%s",
                 (parent_type, parent_id))
    for field, text in fields:
        for c in chunk_text(text):
            conn.execute(
                """INSERT INTO chunks(chunk_id, parent_type, parent_id, field, seq, start_offset,
                     end_offset, text, ts_config, parent_hash)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s::regconfig,%s)""",
                (f"{parent_type}:{parent_id}:{field}:{c.seq}", parent_type, parent_id, field,
                 c.seq, c.start, c.end, c.text, cfg, parent_hash))
            metrics["chunks_written"] += 1
    metrics[f"{parent_type}s_rechunked"] += 1


def build_gold(conn: psycopg.Connection) -> Counter:
    metrics: Counter = Counter()
    stale_docs = conn.execute(
        """SELECT d.* FROM documents d WHERE NOT EXISTS (
             SELECT 1 FROM chunks c WHERE c.parent_type='document' AND c.parent_id=d.doc_id
               AND c.parent_hash=d.content_hash)
           ORDER BY d.doc_id""").fetchall()
    stale_trials = conn.execute(
        """SELECT t.* FROM trials t WHERE NOT EXISTS (
             SELECT 1 FROM chunks c WHERE c.parent_type='trial' AND c.parent_id=t.nct_id
               AND c.parent_hash=t.content_hash)
           ORDER BY t.nct_id""").fetchall()
    conn.commit()
    for d in stale_docs:
        with conn.transaction():
            _rebuild(conn, "document", d["doc_id"], d["content_hash"], document_fields(d),
                     ts_config(d["language"]), metrics)
    for t in stale_trials:
        with conn.transaction():
            _rebuild(conn, "trial", t["nct_id"], t["content_hash"], trial_fields(t), "english",
                     metrics)
    with conn.transaction():
        cur = conn.execute(
            """DELETE FROM chunks c WHERE (c.parent_type='document' AND NOT EXISTS
                 (SELECT 1 FROM documents d WHERE d.doc_id=c.parent_id))
               OR (c.parent_type='trial' AND NOT EXISTS
                 (SELECT 1 FROM trials t WHERE t.nct_id=c.parent_id))""")
        metrics["orphan_chunks_deleted"] += cur.rowcount
    return metrics
