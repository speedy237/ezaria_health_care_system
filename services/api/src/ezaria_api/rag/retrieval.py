"""Recherche lexicale (Postgres), dense (Qdrant), hybride (RRF) et reranking (cross-encoder)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Literal

import psycopg
from pydantic import BaseModel, Field

from . import models
from .qdrant import Qdrant
from .settings import settings
from .store import parent_meta

Mode = Literal["lexical", "dense", "hybrid"]

LEXICAL_SQL = """
WITH q AS (
  SELECT (replace(plainto_tsquery('english', %(q)s)::text, ' & ', ' | '))::tsquery
      || (replace(plainto_tsquery('simple', %(q)s)::text, ' & ', ' | '))::tsquery AS tq)
SELECT c.chunk_id, c.parent_type, c.parent_id, ts_rank_cd(c.tsv, q.tq) AS score
  FROM chunks c, q
 WHERE c.tsv @@ q.tq
 ORDER BY score DESC, c.chunk_id
 LIMIT %(limit)s
"""


class Filters(BaseModel):
    parent_types: list[Literal["document", "trial"]] | None = None
    categories: list[str] | None = Field(default=None, description="voir taxonomy.CATEGORIES")
    year_min: int | None = None
    year_max: int | None = None
    exclude_retracted: bool = True


@dataclass
class Hit:
    chunk_id: str
    parent_type: str
    parent_id: str
    score: float
    ranks: dict[str, int] = field(default_factory=dict)
    rerank: float | None = None


def _keep(meta: dict | None, f: Filters) -> bool:
    if meta is None:
        return False
    if f.parent_types and meta["parent_type"] not in f.parent_types:
        return False
    if f.categories and not set(f.categories) & set(meta["categories"]):
        return False
    if f.exclude_retracted and meta["retracted"]:
        return False
    y = meta["pub_year"]
    if f.year_min is not None and (y is None or y < f.year_min):
        return False
    return not (f.year_max is not None and (y is None or y > f.year_max))


def lexical(conn: psycopg.Connection, query: str, f: Filters, k: int) -> list[Hit]:
    # Post-filtrage sur un pool elargi : suffisant a l'echelle du pilote (limite documentee).
    rows = conn.execute(LEXICAL_SQL, {"q": query, "limit": k * 4}).fetchall()
    meta = parent_meta(conn, {(r["parent_type"], r["parent_id"]) for r in rows})
    hits = [Hit(r["chunk_id"], r["parent_type"], r["parent_id"], float(r["score"]))
            for r in rows if _keep(meta.get((r["parent_type"], r["parent_id"])), f)]
    for i, h in enumerate(hits[:k], 1):
        h.ranks["lexical"] = i
    return hits[:k]


def qdrant_filter(f: Filters) -> dict | None:
    must: list[dict] = []
    must_not: list[dict] = []
    if f.parent_types:
        must.append({"key": "parent_type", "match": {"any": list(f.parent_types)}})
    if f.categories:
        must.append({"key": "categories", "match": {"any": list(f.categories)}})
    rng = {}
    if f.year_min is not None:
        rng["gte"] = f.year_min
    if f.year_max is not None:
        rng["lte"] = f.year_max
    if rng:
        must.append({"key": "pub_year", "range": rng})
    if f.exclude_retracted:
        must_not.append({"key": "categories", "match": {"any": ["retraction"]}})
    out: dict = {}
    if must:
        out["must"] = must
    if must_not:
        out["must_not"] = must_not
    return out or None


def dense(query: str, f: Filters, k: int, client: Qdrant | None = None) -> list[Hit]:
    vec = models.embed_query(query)
    pts = (client or Qdrant()).query(settings().collection, vec, k, qdrant_filter(f))
    hits = [Hit(p["payload"]["chunk_id"], p["payload"]["parent_type"],
                p["payload"]["parent_id"], float(p["score"])) for p in pts]
    for i, h in enumerate(hits, 1):
        h.ranks["dense"] = i
    return hits


def rrf(lists: list[list[Hit]], k_const: int, limit: int) -> list[Hit]:
    merged: dict[str, Hit] = {}
    for hits in lists:
        for rank, h in enumerate(hits, 1):
            m = merged.setdefault(h.chunk_id, Hit(h.chunk_id, h.parent_type, h.parent_id, 0.0))
            m.score += 1.0 / (k_const + rank)
            m.ranks.update(h.ranks)
    return sorted(merged.values(), key=lambda h: (-h.score, h.chunk_id))[:limit]


def sigmoid(x: float) -> float:
    return 1.0 / (1.0 + math.exp(-x))


def rerank(query: str, hits: list[Hit], texts: dict[str, str]) -> list[Hit]:
    if not hits:
        return []
    scores = models.rerank_scores(query, [texts[h.chunk_id] for h in hits])
    for h, s in zip(hits, scores, strict=True):
        h.rerank = sigmoid(float(s))
    return sorted(hits, key=lambda h: (-(h.rerank or 0.0), h.chunk_id))


def search(conn: psycopg.Connection, query: str, mode: Mode, f: Filters, k: int,
           use_rerank: bool) -> list[Hit]:
    cfg = settings()
    pool = max(k, cfg.rerank_pool if use_rerank else k)
    if mode == "lexical":
        hits = lexical(conn, query, f, pool)
    elif mode == "dense":
        hits = dense(query, f, pool)
    else:
        hits = rrf([lexical(conn, query, f, cfg.candidates), dense(query, f, cfg.candidates)],
                   cfg.rrf_k, pool)
    if use_rerank and hits:
        rows = conn.execute("SELECT chunk_id, text FROM chunks WHERE chunk_id = ANY(%s)",
                            ([h.chunk_id for h in hits],)).fetchall()
        hits = rerank(query, hits, {r["chunk_id"]: r["text"] for r in rows})
    return hits[:k]
