"""Evaluation retrieval : Recall@K, MRR@10, abstention, verification des citations, latence.

Usage (conteneur api) : python -m ezaria_api.rag.evaluate --queries eval/queries_v1.jsonl
La pertinence est evaluee au niveau du parent (document ou essai), chunks dedoublonnes.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

from .citations import build
from .retrieval import Filters, search
from .settings import lock_entry, settings
from .store import chunks_by_id, connect, parent_meta

CONFIGS = [("lexical", "lexical", False), ("dense", "dense", False),
           ("hybrid", "hybrid", False), ("hybrid+rerank", "hybrid", True)]
K = 10


def parent_ranking(hits) -> list[tuple[str, str]]:
    seen: list[tuple[str, str]] = []
    for h in hits:
        key = (h.parent_type, h.parent_id)
        if key not in seen:
            seen.append(key)
    return seen


def metrics_for(ranked: list[tuple[str, str]], relevant: set[tuple[str, str]]) -> dict:
    first = next((i for i, p in enumerate(ranked[:K], 1) if p in relevant), None)
    return {f"recall@{k}": float(bool(set(ranked[:k]) & relevant)) for k in (1, 5, 10)} | {
        "mrr@10": 1.0 / first if first else 0.0, "first_rank": first}


def run(queries: list[dict]) -> dict:
    cfg = settings()
    f = Filters(exclude_retracted=False)
    per_query, agg = [], {}
    citations_checked = citations_ok = 0
    with connect() as conn:
        for name, mode, rr in CONFIGS:
            rows, lat = [], []
            for q in queries:
                t0 = time.perf_counter()
                hits = search(conn, q["query"], mode, f, 30 if rr else K * 3, rr)
                lat.append(time.perf_counter() - t0)
                ranked = parent_ranking(hits)
                rel = {tuple(x) for x in q["relevant"]}
                row = {"qid": q["qid"], "config": name, "top": ranked[:3]}
                if rel:
                    row |= metrics_for(ranked, rel)
                if rr:
                    row["top_rerank"] = round(hits[0].rerank, 4) if hits else 0.0
                    row["abstained"] = row["top_rerank"] < cfg.abstain_threshold
                    chunks = chunks_by_id(conn, [h.chunk_id for h in hits[:5]])
                    meta = parent_meta(conn, {(h.parent_type, h.parent_id) for h in hits[:5]})
                    for h in hits[:5]:
                        c = build(conn, chunks[h.chunk_id], meta[(h.parent_type, h.parent_id)])
                        citations_checked += 1
                        citations_ok += c["verification"]["verified"]
                rows.append(row)
            per_query += rows
            pos = [r for r, q in zip(rows, queries, strict=True) if q["relevant"]]
            summary = {}
            for lang in ("en", "fr", "all"):
                sel = [r for r, q in zip(rows, queries, strict=True)
                       if q["relevant"] and (lang == "all" or q["lang"] == lang)]
                summary[lang] = {m: round(statistics.mean(r[m] for r in sel), 3)
                                 for m in ("recall@1", "recall@5", "recall@10", "mrr@10")}
                summary[lang]["n"] = len(sel)
            summary["latency_ms_p50"] = round(statistics.median(lat) * 1000)
            summary["latency_ms_max"] = round(max(lat) * 1000)
            if rr:
                neg = [r for r, q in zip(rows, queries, strict=True) if not q["relevant"]]
                summary["abstention"] = {
                    "threshold": cfg.abstain_threshold,
                    "out_of_corpus_abstained": f"{sum(r['abstained'] for r in neg)}/{len(neg)}",
                    "known_item_answered": f"{sum(not r['abstained'] for r in pos)}/{len(pos)}",
                    "known_item_answered_and_target_top5":
                        f"{sum((not r['abstained']) and r['recall@5'] for r in pos):.0f}/{len(pos)}",
                }
            agg[name] = summary
    emb, rrk = lock_entry("embedding"), lock_entry("reranker")
    return {
        "eval_set": "queries_v1 (annotation IA non experte, known-item)",
        "n_queries": len(queries),
        "models": {"embedding": f"{emb['hf_repo']}@{emb['revision'][:12]}",
                   "reranker": f"{rrk['hf_repo']}@{rrk['revision'][:12]}"},
        "params": {"candidates": cfg.candidates, "rrf_k": cfg.rrf_k,
                   "rerank_pool": cfg.rerank_pool},
        "summary": agg,
        "citations": {"checked": citations_checked, "verified": citations_ok},
        "per_query": per_query,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--queries", type=Path, required=True)
    args = ap.parse_args()
    queries = [json.loads(line) for line in args.queries.read_text(encoding="utf-8").splitlines()
               if line.strip()]
    print(json.dumps(run(queries), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
