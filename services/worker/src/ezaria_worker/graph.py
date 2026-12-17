"""Graphe biomedical source (lot 06, extension P1).

Construit uniquement a partir de donnees deja ingerees et autorisees :
- indexation MeSH des notices PubMed / Europe PMC (sujets majeurs, attribues par la NLM) ;
- conditions et interventions declarees dans les essais ClinicalTrials.gov.

Chaque arete garde au moins une preuve (source, identifiant d'enregistrement, fichier bronze et
son sha256). Aucune relation n'est inferee par un modele : co-indexation = deux sujets majeurs
d'une meme notice ; correspondance condition/MeSH = libelle identique (non validee).
Reconstruction complete et transactionnelle : rejouer donne exactement le meme graphe.
"""

from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from itertools import combinations
from typing import Any

import psycopg

from .objectstore import LocalBronzeStore

# Sujets trop generiques pour porter une relation utile.
GENERIC = {"humans", "female", "male", "animals", "adult", "aged", "middle aged", "child",
           "adolescent", "young adult", "aged, 80 and over", "infant", "mice", "rats",
           "retrospective studies", "prospective studies", "treatment outcome", "risk factors"}

Evidence = tuple[str, str, str, str]          # source_id, record_id, bronze_path, sha256


def norm(label: str) -> str:
    return re.sub(r"\s+", " ", label).strip().casefold()


def node_key(prefix: str, label: str) -> str:
    n = norm(label)
    if len(n) <= 80 and re.fullmatch(r"[\w ,.'()/+-]+", n):
        return f"{prefix}:{n}"
    return f"{prefix}:h{hashlib.sha256(n.encode()).hexdigest()[:16]}"


def pubmed_major_topics(xml_bytes: bytes) -> dict[str, list[tuple[str, str | None]]]:
    """PMID -> [(libelle, UI MeSH)] des descripteurs majeurs (descripteur ou qualificatif)."""
    out: dict[str, list[tuple[str, str | None]]] = {}
    root = ET.fromstring(xml_bytes)
    for art in root.iter("PubmedArticle"):
        pmid = art.findtext(".//MedlineCitation/PMID")
        if not pmid:
            continue
        topics = []
        for mh in art.iter("MeshHeading"):
            d = mh.find("DescriptorName")
            if d is None or not d.text:
                continue
            major = d.get("MajorTopicYN") == "Y" or any(
                q.get("MajorTopicYN") == "Y" for q in mh.findall("QualifierName"))
            if major:
                topics.append((d.text, d.get("UI")))
        out[pmid.strip()] = topics
    return out


def europepmc_major_topics(json_bytes: bytes) -> dict[str, list[tuple[str, str | None]]]:
    out: dict[str, list[tuple[str, str | None]]] = {}
    for r in json.loads(json_bytes).get("resultList", {}).get("result", []):
        topics = []
        for mh in (r.get("meshHeadingList") or {}).get("meshHeading", []):
            quals = (mh.get("meshQualifierList") or {}).get("meshQualifier", [])
            if mh.get("descriptorName") and (mh.get("majorTopic_YN") == "Y" or any(
                    q.get("majorTopic_YN") == "Y" for q in quals)):
                topics.append((mh["descriptorName"], None))
        out[f"{r.get('source')}:{r.get('id')}"] = topics
    return out


class GraphBuilder:
    def __init__(self) -> None:
        self.nodes: dict[str, dict[str, Any]] = {}
        self.edges: dict[str, dict[str, Any]] = {}
        self.evidence: dict[str, set[Evidence]] = defaultdict(set)

    def node(self, node_id: str, kind: str, label: str, scheme: str | None = None,
             code: str | None = None) -> str:
        cur = self.nodes.get(node_id)
        if cur is None:
            self.nodes[node_id] = {"node_id": node_id, "kind": kind, "label": label,
                                   "scheme": scheme, "code": code}
        elif code and not cur["code"]:
            cur["code"] = code
        return node_id

    def edge(self, src: str, dst: str, relation: str, method: str, ev: Evidence,
             symmetric: bool = False) -> None:
        if symmetric and dst < src:
            src, dst = dst, src
        eid = hashlib.sha256(f"{src}|{relation}|{dst}".encode()).hexdigest()[:24]
        if eid not in self.edges:
            self.edges[eid] = {"edge_id": eid, "src": src, "dst": dst, "relation": relation,
                               "method": method}
        self.evidence[eid].add(ev)

    def add_literature(self, doc_id: str, title: str, topics: list[tuple[str, str | None]],
                       ev: Evidence) -> None:
        doc = self.node(doc_id, "document", title or doc_id)
        concepts = []
        for label, ui in topics:
            if norm(label) in GENERIC:
                continue
            cid = self.node(node_key("mesh", label), "concept", label, "MeSH", ui)
            concepts.append(cid)
            self.edge(doc, cid, "indexed_with_major_topic",
                      "indexation MeSH NLM (sujet majeur)", ev)
        for a, b in combinations(sorted(set(concepts)), 2):
            self.edge(a, b, "co_indexed", "co-indexation dans une meme notice", ev,
                      symmetric=True)

    def add_trial(self, t: dict[str, Any]) -> None:
        ev: Evidence = ("ctgov", t["nct_id"], t["bronze_path"], t["bronze_sha256"])
        trial = self.node(f"trial:{t['nct_id']}", "trial", t["title"] or t["nct_id"],
                          "ClinicalTrials.gov", t["nct_id"])
        for cond in t["conditions"] or []:
            cid = self.node(node_key("condition", cond), "concept", cond, "CT.gov condition")
            self.edge(trial, cid, "studies_condition", "declaration du promoteur (CT.gov)", ev)
        for itv in t["interventions"] or []:
            iid = self.node(node_key("intervention", itv), "concept", itv,
                            "CT.gov intervention")
            self.edge(trial, iid, "tests_intervention", "declaration du promoteur (CT.gov)", ev)

    def link_labels(self) -> None:
        """Condition/intervention d'essai et descripteur MeSH au libelle identique."""
        mesh = {norm(n["label"]): k for k, n in self.nodes.items() if n["scheme"] == "MeSH"}
        for k, n in list(self.nodes.items()):
            if n["scheme"] in ("CT.gov condition", "CT.gov intervention") and \
                    norm(n["label"]) in mesh:
                for eid, e in list(self.edges.items()):
                    if e["dst"] == k:
                        for ev in self.evidence[eid]:
                            self.edge(k, mesh[norm(n["label"])], "same_label",
                                      "correspondance lexicale exacte (non validee)", ev)


def collect(conn: psycopg.Connection, store: LocalBronzeStore) -> GraphBuilder:
    g = GraphBuilder()
    rows = conn.execute("""SELECT s.source_id, s.record_id, s.doc_id, s.bronze_path,
                                  s.bronze_sha256, d.title
                           FROM document_sources s JOIN documents d USING (doc_id)
                           WHERE s.source_id IN ('pubmed', 'europepmc')
                           ORDER BY s.source_id, s.bronze_path, s.record_id""").fetchall()
    parsed: dict[tuple[str, str], dict[str, list]] = {}
    for r in rows:
        key = (r["source_id"], r["bronze_path"])
        if key not in parsed:
            raw = store.get(f"{r['source_id']}/{r['bronze_path']}")
            parsed[key] = (pubmed_major_topics(raw) if r["source_id"] == "pubmed"
                           else europepmc_major_topics(raw))
        topics = parsed[key].get(r["record_id"], [])
        ev: Evidence = (r["source_id"], r["record_id"], r["bronze_path"], r["bronze_sha256"])
        g.add_literature(r["doc_id"], r["title"], topics, ev)
    for t in conn.execute("""SELECT nct_id, title, conditions, interventions, bronze_path,
                                    bronze_sha256 FROM trials ORDER BY nct_id"""):
        g.add_trial(t)
    g.link_labels()
    return g


def build_graph(conn: psycopg.Connection, store: LocalBronzeStore) -> dict[str, Any]:
    g = collect(conn, store)
    with conn.transaction():
        conn.execute("DELETE FROM kg_evidence")
        conn.execute("DELETE FROM kg_edges")
        conn.execute("DELETE FROM kg_nodes")
        with conn.cursor() as cur:
            cur.executemany("""INSERT INTO kg_nodes(node_id, kind, label, scheme, code)
                               VALUES (%(node_id)s, %(kind)s, %(label)s, %(scheme)s, %(code)s)""",
                            list(g.nodes.values()))
            cur.executemany("""INSERT INTO kg_edges(edge_id, src, dst, relation, method, weight)
                               VALUES (%s, %s, %s, %s, %s, %s)""",
                            [(e["edge_id"], e["src"], e["dst"], e["relation"], e["method"],
                              len(g.evidence[e["edge_id"]])) for e in g.edges.values()])
            cur.executemany("""INSERT INTO kg_evidence(edge_id, source_id, record_id, bronze_path,
                                                       bronze_sha256) VALUES (%s,%s,%s,%s,%s)""",
                            [(eid, *ev) for eid, evs in g.evidence.items() for ev in sorted(evs)])
    by_rel: dict[str, int] = defaultdict(int)
    for e in g.edges.values():
        by_rel[e["relation"]] += 1
    digest = hashlib.sha256(json.dumps(
        sorted((e["edge_id"], len(g.evidence[e["edge_id"]])) for e in g.edges.values())
    ).encode()).hexdigest()
    return {"nodes": len(g.nodes), "edges": len(g.edges),
            "evidence": sum(len(v) for v in g.evidence.values()),
            "edges_by_relation": dict(sorted(by_rel.items())), "graph_sha256": digest}
