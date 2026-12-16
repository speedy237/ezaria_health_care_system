"""Evaluation de bout en bout de /api/v1/ask (recherche + generation) sur eval/queries_v1.jsonl.

Mesures automatiques uniquement : type de reponse, citations vers la bonne source, abstention
hors corpus, latence. Ne mesure pas la justesse clinique.
"""

from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

import httpx


def main(api: str, out: str) -> None:
    qs = [json.loads(line) for line in Path("eval/queries_v1.jsonl").read_text("utf-8").splitlines()
          if line.strip()]
    rows = []
    for q in qs:
        t0 = time.perf_counter()
        b = httpx.post(f"{api}/api/v1/ask", json={"question": q["query"]}, timeout=600).json()
        dt = time.perf_counter() - t0
        ev = {e["passage_id"]: e for e in b.get("evidence", [])}
        claims = b.get("generation", {}).get("claims", []) or []
        targets = {tuple(r) for r in q.get("relevant", [])}
        cited = {(ev[p]["citation"]["parent_type"], ev[p]["citation"]["parent_id"])
                 for c in claims for p in c["citations"] if p in ev} if claims else set()
        rows.append({"qid": q["qid"], "kind": q["kind"], "answer_type": b.get("answer_type"),
                     "claims": len(claims),
                     "rejected": b.get("generation", {}).get("rejected_claims", 0),
                     "cites_target": bool(cited & targets), "latency_s": round(dt, 2)})
        print(rows[-1], flush=True)
    ki = [r for r in rows if r["kind"] == "known_item"]
    neg = [r for r in rows if r["kind"] != "known_item"]
    lat = [r["latency_s"] for r in rows]
    summary = {
        "known_item_generated": f"{sum(r['answer_type'] == 'generated_with_citations' for r in ki)}/{len(ki)}",
        "known_item_cites_target": f"{sum(r['cites_target'] for r in ki)}/{len(ki)}",
        "claims_shown": sum(r["claims"] for r in rows),
        "claims_rejected": sum(r["rejected"] for r in rows),
        "out_of_corpus_abstained": f"{sum(r['answer_type'] == 'abstention' for r in neg)}/{len(neg)}",
        "latency_s_p50": round(statistics.median(lat), 1), "latency_s_max": max(lat)}
    Path(out).write_text(json.dumps({"summary": summary, "rows": rows}, indent=1), "utf-8")
    print(json.dumps(summary))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
