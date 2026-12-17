"""Graphe biomedical source (lot 06) : lecture seule, chaque lien avec ses preuves.

Construit par `ezaria-worker graph-build` a partir de l'indexation MeSH (NLM) des notices et des
declarations des essais. Aucune relation inferee par un modele ; aucune donnee patient.
"""

from __future__ import annotations

from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query

from ..clinical.auth import Principal, require_roles
from ..clinical.routes import db
from .features import require

router = APIRouter(prefix="/api/v1/graph", dependencies=[Depends(require("graph"))])
reader = require_roles("clinician", "researcher")
NodeId = Annotated[str, Query(min_length=3, max_length=120, pattern=r"^[\w :,.'()/+-]+$")]

NOTICE = ("Graphe documentaire : relations issues de l'indexation MeSH (NLM) et des "
          "declarations des promoteurs d'essais. Co-indexation = cooccurrence, pas causalite.")
SOURCE_URL = {"pubmed": "https://pubmed.ncbi.nlm.nih.gov/{}/",
              "ctgov": "https://clinicaltrials.gov/study/{}",
              "europepmc": "https://europepmc.org/article/{}"}


def _url(source: str, record: str) -> str | None:
    tpl = SOURCE_URL.get(source)
    return tpl.format(record.replace(":", "/")) if tpl else None


@router.get("/concepts")
def search_concepts(q: str = Query(min_length=2, max_length=80), limit: int = Query(20, le=50),
                    _: Principal = Depends(reader),
                    conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    rows = conn.execute(
        """SELECT n.node_id, n.kind, n.label, n.scheme, n.code,
                  (SELECT count(*) FROM kg_edges e WHERE e.src = n.node_id OR e.dst = n.node_id)
                    AS degree
           FROM kg_nodes n
           WHERE n.kind IN ('concept', 'trial')
             AND (lower(n.label) LIKE %(q)s OR lower(n.code) LIKE %(q)s)
           ORDER BY degree DESC, n.label LIMIT %(l)s""",
        {"q": f"%{q.casefold().replace('%', '').replace('_', '')}%", "l": limit}).fetchall()
    return {"query": q, "notice": NOTICE, "concepts": [dict(r) for r in rows]}


@router.get("/neighbors")
def neighbors(node: NodeId, limit: int = Query(25, ge=1, le=60),
              _: Principal = Depends(reader),
              conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    center = conn.execute("SELECT node_id, kind, label, scheme, code FROM kg_nodes "
                          "WHERE node_id = %s", (node,)).fetchone()
    if center is None:
        raise HTTPException(404, "noeud inconnu")
    edges = conn.execute(
        """SELECT e.edge_id, e.src, e.dst, e.relation, e.method, e.weight,
                  o.node_id, o.kind, o.label, o.scheme, o.code
           FROM kg_edges e JOIN kg_nodes o
             ON o.node_id = CASE WHEN e.src = %(n)s THEN e.dst ELSE e.src END
           WHERE e.src = %(n)s OR e.dst = %(n)s
           ORDER BY (o.kind = 'document'), e.weight DESC, o.label LIMIT %(l)s""",
        {"n": node, "l": limit}).fetchall()
    ids = [e["edge_id"] for e in edges]
    ev: dict[str, list[dict[str, Any]]] = {}
    for r in conn.execute(
            """SELECT edge_id, source_id, record_id, bronze_sha256 FROM kg_evidence
               WHERE edge_id = ANY(%s) ORDER BY source_id, record_id""", (ids,)):
        ev.setdefault(r["edge_id"], []).append(
            {"source": r["source_id"], "record": r["record_id"], "url": _url(r["source_id"],
                                                                            r["record_id"]),
             "bronze_sha256": r["bronze_sha256"]})
    missing = [i for i in ids if not ev.get(i)]
    if missing:   # garde-fou : un lien sans preuve ne doit jamais etre servi
        raise HTTPException(500, "arete sans preuve detectee (graphe a reconstruire)")
    return {"notice": NOTICE, "center": dict(center), "edges": [{
        "edge_id": e["edge_id"], "relation": e["relation"], "method": e["method"],
        "weight": e["weight"], "direction": "out" if e["src"] == node else "in",
        "neighbor": {k: e[k] for k in ("node_id", "kind", "label", "scheme", "code")},
        "evidence": ev[e["edge_id"]][:10], "evidence_total": len(ev[e["edge_id"]])}
        for e in edges]}
