"""Indexation dense incrementale : chunks gold (Postgres) -> Qdrant.

Usage (conteneur api) : python -m ezaria_api.rag.index [--limit N] [--batch 32]
Un point Qdrant = un chunk (id = uuid5(chunk_id)). Un chunk deja indexe avec le meme
parent_hash et le meme modele n'est pas recalcule. Les points orphelins sont supprimes.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import uuid
from collections import Counter

from . import models
from .qdrant import Qdrant
from .settings import lock_entry, settings
from .store import connect, parent_meta

NS = uuid.UUID("6f1c2a4e-7d3b-4c55-9a0e-2f6b8e1d0c11")
KEYWORD_FIELDS = ["parent_type", "parent_id", "categories", "language", "chunk_id"]
INT_FIELDS = ["pub_year"]


def point_id(chunk_id: str) -> str:
    return str(uuid.uuid5(NS, chunk_id))


def filter_payload(pm: dict) -> dict:
    return {"pub_year": pm["pub_year"], "categories": pm["categories"],
            "language": (pm["language"] or "und").lower()}


def run(limit: int | None = None, batch: int = 32) -> dict:
    cfg = settings()
    emb = lock_entry("embedding")
    model_tag = f"{emb['hf_repo']}@{emb['revision'][:12]}"
    q = Qdrant()
    created = q.ensure_collection(cfg.collection, emb["dim"], KEYWORD_FIELDS, INT_FIELDS)
    existing = {p["id"]: p["payload"] for p in q.scroll_all(
        cfg.collection, ["chunk_id", "parent_hash", "model", "pub_year", "categories",
                         "language"])}
    m: Counter = Counter(collection_created=int(created), points_before=len(existing))
    t0 = time.time()
    with connect() as conn:
        chunks = conn.execute(
            """SELECT chunk_id, parent_type, parent_id, field, seq, text, parent_hash
                 FROM chunks ORDER BY parent_type, parent_id, field, seq""").fetchall()
        wanted = {point_id(c["chunk_id"]): c for c in chunks}
        todo = [c for pid, c in wanted.items()
                if existing.get(pid, {}).get("parent_hash") != c["parent_hash"]
                or existing.get(pid, {}).get("model") != model_tag]
        orphans = [pid for pid in existing if pid not in wanted]
        q.delete(cfg.collection, orphans)
        m["points_deleted"] = len(orphans)
        if limit is not None:
            m["deferred"] = max(0, len(todo) - limit)
            todo = todo[:limit]
        todo_ids = {point_id(c["chunk_id"]) for c in todo}
        keep = [(pid, c) for pid, c in wanted.items() if pid in existing and pid not in todo_ids]
        meta = parent_meta(conn, {(c["parent_type"], c["parent_id"])
                                  for c in todo + [c for _, c in keep]})
    # Metadonnees de filtrage modifiees (ex. taxonomie) : mise a jour sans recalcul du vecteur.
    for pid, c in keep:
        fp = filter_payload(meta[(c["parent_type"], c["parent_id"])])
        if any(existing[pid].get(k) != v for k, v in fp.items()):
            q.set_payload(cfg.collection, pid, fp)
            m["payloads_updated"] += 1
    for i in range(0, len(todo), batch):
        part = todo[i:i + batch]
        vecs = models.embed_passages([c["text"] for c in part], batch_size=batch)
        points = []
        for c, v in zip(part, vecs, strict=True):
            pm = meta[(c["parent_type"], c["parent_id"])]
            points.append({"id": point_id(c["chunk_id"]), "vector": v, "payload": {
                "chunk_id": c["chunk_id"], "parent_type": c["parent_type"],
                "parent_id": c["parent_id"], "field": c["field"],
                "parent_hash": c["parent_hash"], "model": model_tag, **filter_payload(pm)}})
        q.upsert(cfg.collection, points)
        m["points_upserted"] += len(points)
        print(f"[index] {m['points_upserted']}/{len(todo)} "
              f"({time.time() - t0:.0f}s)", file=sys.stderr, flush=True)
    m["seconds"] = round(time.time() - t0, 1)
    m["points_after"] = len(q.scroll_all(cfg.collection, ["chunk_id"]))
    m["chunks_in_gold"] = len(chunks)
    return {"collection": cfg.collection, "model": model_tag, **m}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--batch", type=int, default=32)
    args = ap.parse_args()
    print(json.dumps(run(args.limit, args.batch), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
