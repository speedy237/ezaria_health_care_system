"""Lot 06 : analyse MeSH, construction du graphe et message de laboratoire fictif (sans reseau)."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from ezaria_worker.extensions import lab_bundle
from ezaria_worker.graph import GraphBuilder, europepmc_major_topics, node_key, pubmed_major_topics

PUBMED = b"""<PubmedArticleSet><PubmedArticle><MedlineCitation><PMID>111</PMID>
<MeshHeadingList>
 <MeshHeading><DescriptorName UI="D001943" MajorTopicYN="Y">Breast Neoplasms</DescriptorName></MeshHeading>
 <MeshHeading><DescriptorName UI="D006801" MajorTopicYN="N">Humans</DescriptorName></MeshHeading>
 <MeshHeading><DescriptorName UI="D047072" MajorTopicYN="N">Aromatase Inhibitors</DescriptorName>
   <QualifierName UI="Q000627" MajorTopicYN="Y">therapeutic use</QualifierName></MeshHeading>
 <MeshHeading><DescriptorName UI="D005260" MajorTopicYN="N">Female</DescriptorName></MeshHeading>
</MeshHeadingList></MedlineCitation></PubmedArticle></PubmedArticleSet>"""

EPMC = json.dumps({"resultList": {"result": [{"source": "MED", "id": "222", "meshHeadingList": {
    "meshHeading": [{"majorTopic_YN": "Y", "descriptorName": "Breast Neoplasms"},
                    {"majorTopic_YN": "N", "descriptorName": "Olaparib",
                     "meshQualifierList": {"meshQualifier": [{"majorTopic_YN": "Y"}]}},
                    {"majorTopic_YN": "N", "descriptorName": "Adult"}]}}]}}).encode()


def test_pubmed_major_topics_keep_descriptor_or_qualifier_major() -> None:
    assert pubmed_major_topics(PUBMED) == {"111": [("Breast Neoplasms", "D001943"),
                                                   ("Aromatase Inhibitors", "D047072")]}


def test_europepmc_major_topics() -> None:
    assert europepmc_major_topics(EPMC) == {"MED:222": [("Breast Neoplasms", None),
                                                        ("Olaparib", None)]}


def test_node_key_is_stable_and_safe() -> None:
    assert node_key("mesh", "  Breast   Neoplasms ") == "mesh:breast neoplasms"
    weird = node_key("condition", "x;DROP TABLE kg_nodes")
    assert weird.startswith("condition:h") and len(weird) == len("condition:h") + 16


def _build() -> GraphBuilder:
    g = GraphBuilder()
    for pmid, topics in pubmed_major_topics(PUBMED).items():
        g.add_literature(f"pubmed:{pmid}", "t", topics, ("pubmed", pmid, "p", "0" * 64))
    for rid, topics in europepmc_major_topics(EPMC).items():
        g.add_literature(f"europepmc:{rid}", "t", topics, ("europepmc", rid, "e", "1" * 64))
    g.add_trial({"nct_id": "NCT0", "title": "Essai", "conditions": ["Breast Neoplasms"],
                 "interventions": ["Olaparib"], "bronze_path": "c", "bronze_sha256": "2" * 64})
    g.link_labels()
    return g


def test_graph_every_edge_has_evidence_and_generic_terms_are_dropped() -> None:
    g = _build()
    labels = {n["label"] for n in g.nodes.values()}
    assert "Humans" not in labels and "Female" not in labels and "Adult" not in labels
    assert all(g.evidence[e] for e in g.edges)
    rel = sorted(e["relation"] for e in g.edges.values())
    assert rel.count("co_indexed") == 2 and rel.count("same_label") == 2
    # Co-indexation symetrique : une seule arete par paire, etayee par la notice d'origine.
    co = [e for e in g.edges.values() if e["relation"] == "co_indexed"
          and {e["src"], e["dst"]} == {"mesh:breast neoplasms", "mesh:olaparib"}]
    assert len(co) == 1 and {ev[0] for ev in g.evidence[co[0]["edge_id"]]} == {"europepmc"}


def test_graph_is_deterministic() -> None:
    a, b = _build(), _build()
    assert sorted(a.edges) == sorted(b.edges) and a.nodes == b.nodes


def test_lab_bundle_is_deterministic_synthetic_and_idempotent() -> None:
    issued = datetime(2026, 12, 16, 22, 0, tzinfo=UTC)
    b1 = lab_bundle("7f8e9cef-f2fa-7470-35e8-dd4a95069f44", 1, issued)
    assert b1 == lab_bundle("7f8e9cef-f2fa-7470-35e8-dd4a95069f44", 1, issued)
    assert b1["type"] == "transaction" and b1["identifier"]["value"] == "BIOSIM-7f8e9cef-0001"
    kinds = [e["resource"]["resourceType"] for e in b1["entry"]]
    assert kinds.count("Observation") == 4 and kinds.count("DiagnosticReport") == 1
    for e in b1["entry"]:
        r = e["resource"]
        assert any(t["system"] == "urn:ezaria:tags" and t["code"] == "synthetic" for t in r["meta"]["tag"])
        assert e["request"]["method"] == "POST" and "ifNoneExist" in e["request"]
        assert e["fullUrl"].startswith("urn:uuid:")
        if r["resourceType"] == "Observation":
            assert r["valueQuantity"]["system"] == "http://unitsofmeasure.org"
            assert r["performer"] == [{"reference": "Organization/ezaria-org-biosim-lab"}]
    assert lab_bundle("7f8e9cef-f2fa-7470-35e8-dd4a95069f44", 2, issued) != b1
