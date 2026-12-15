"""Integration reelle avec PostgreSQL (base de test dediee, videe a chaque test).

Lancer avec EZARIA_TEST_DATABASE_URL=postgresql://.../ezaria_test ; sinon les tests sont ignores.
Le mini-bronze est construit dans un dossier temporaire avec des contenus SYNTHETIQUES.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest

from ezaria_worker.db import connect, migrate
from ezaria_worker.gold import build_gold
from ezaria_worker.inventory import inventory
from ezaria_worker.objectstore import LocalBronzeStore
from ezaria_worker.silver import index_bronze, process_source, sync_registry

URL = os.environ.get("EZARIA_TEST_DATABASE_URL")
pytestmark = [pytest.mark.db, pytest.mark.skipif(not URL, reason="EZARIA_TEST_DATABASE_URL absent")]

REGISTRY = {"schema": "ezaria.source-registry/v1", "sources": [
    {"source_id": s, "name": s, "status": st, "category": "public", "license": None,
     "purposes": {"rag": True, "eval": True, "demo": True, "train": False, "cloud": False},
     **({"allowed_licenses": ["CC0", "CC BY"]} if s == "pmc_oa" else {})}
    for s, st in [("pubmed", "APPROVED"), ("europepmc", "APPROVED"), ("pmc_oa", "APPROVED"),
                  ("ctgov", "APPROVED"), ("synthea", "APPROVED"), ("has", "REVIEW")]]}


def pubmed_xml(items: list[tuple[str, str, str]]) -> bytes:
    arts = "".join(
        f"<PubmedArticle><MedlineCitation><PMID>{p}</PMID><Article><Journal><Title>J</Title>"
        f"<JournalIssue><PubDate><Year>2024</Year></PubDate></JournalIssue></Journal>"
        f"<ArticleTitle>{t}</ArticleTitle><Abstract><AbstractText>Abstract of {t}. "
        f"HER2 synthetic evidence.</AbstractText></Abstract><Language>eng</Language></Article>"
        f"</MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType=\"doi\">{d}</ArticleId>"
        f"</ArticleIdList></PubmedData></PubmedArticle>" for p, d, t in items)
    return f"<PubmedArticleSet>{arts}</PubmedArticleSet>".encode()


class MiniBronze:
    def __init__(self, root: Path) -> None:
        self.root = root

    def add(self, source: str, rel: str, data: bytes, record_ids: list[str],
            meta: dict | None = None, sha_override: str | None = None) -> None:
        p = self.root / source / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        man = self.root / source / "manifest.jsonl"
        with man.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"kind": "file", "path": rel, "bytes": len(data),
                                 "sha256": sha_override or hashlib.sha256(data).hexdigest(),
                                 "fetched_at": "2026-12-15T00:00:00Z", "run_id": "r1"}) + "\n")
            for rid in record_ids:
                fh.write(json.dumps({"kind": "record", "record_id": rid, "file": rel,
                                     **(meta or {}).get(rid, {})}) + "\n")


@pytest.fixture
def conn():
    with connect(URL) as c:
        c.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public;")
        c.commit()
        migrate(c)
        sync_registry(c, REGISTRY)
        yield c


def run(conn, bronze: Path, sources: list[str], max_files: int | None = None) -> dict:
    store = LocalBronzeStore(bronze)
    out = {}
    for s in sources:
        index_bronze(conn, store, s)
        out[s] = process_source(conn, store, s, "test-run", {"CC0", "CC BY"}, max_files)
    return out


def totals(conn) -> dict:
    return inventory(conn)["totals"]


def test_migrations_idempotent(conn) -> None:
    assert migrate(conn) == []


def test_ingest_idempotent_and_dedup(conn, tmp_path: Path) -> None:
    b = MiniBronze(tmp_path)
    b.add("pubmed", "r1/efetch_0001.xml",
          pubmed_xml([("1", "10.1/a", "Alpha"), ("2", "10.1/b", "Beta")]), ["1", "2"])
    epmc = {"resultList": {"result": [
        {"id": "PMC7", "source": "PMC", "pmcid": "PMC7", "pmid": "1", "doi": "10.1/A",
         "title": "Alpha (EPMC)", "license": "cc by", "pubYear": "2024"},
        {"id": "PMC8", "source": "PMC", "pmcid": "PMC8", "doi": "10.1/c", "title": "Gamma",
         "license": "cc by", "pubYear": "2024"}]}}
    b.add("europepmc", "r1/page_00001.json", json.dumps(epmc).encode(), ["PMC:PMC7", "PMC:PMC8"])
    run(conn, tmp_path, ["pubmed", "europepmc"])
    t1 = totals(conn)
    assert t1["documents"] == 3  # Alpha fusionne (PMID + DOI), Beta, Gamma
    assert t1["document_source_links"] == 4
    alpha = conn.execute("SELECT * FROM documents WHERE doc_id='pmid:1'").fetchone()
    assert alpha["title"] == "Alpha"  # PubMed prioritaire sur Europe PMC
    conn.commit()
    second = run(conn, tmp_path, ["pubmed", "europepmc"])
    assert all(m.get("files_processed", 0) == 0 for m in second.values())
    assert totals(conn) == t1


def test_bridging_record_merges_two_documents(conn, tmp_path: Path) -> None:
    b = MiniBronze(tmp_path)
    b.add("pubmed", "r1/efetch_0001.xml", pubmed_xml([("5", "10.1/x", "Five")]), ["5"])
    epmc1 = {"resultList": {"result": [{"id": "PMC50", "source": "PMC", "pmcid": "PMC50",
                                        "title": "Five bis", "license": "cc0"}]}}
    epmc2 = {"resultList": {"result": [{"id": "X1", "source": "MED", "pmid": "5",
                                        "pmcid": "PMC50", "title": "Five ter"}]}}
    b.add("europepmc", "r1/page_00001.json", json.dumps(epmc1).encode(), ["PMC:PMC50"])
    b.add("europepmc", "r1/page_00002.json", json.dumps(epmc2).encode(), ["MED:X1"])
    m = run(conn, tmp_path, ["pubmed", "europepmc"])
    assert m["europepmc"]["documents_merged"] == 1
    assert totals(conn)["documents"] == 1
    ids = conn.execute("SELECT id_type, id_value FROM document_identifiers ORDER BY 1").fetchall()
    assert {(r["id_type"], r["id_value"]) for r in ids} == {("doi", "10.1/x"), ("pmid", "5"),
                                                            ("pmcid", "PMC50")}


def test_interrupted_run_resumes_without_duplicates(conn, tmp_path: Path) -> None:
    b = MiniBronze(tmp_path)
    for i in range(3):
        b.add("pubmed", f"r1/efetch_000{i + 1}.xml",
              pubmed_xml([(str(10 + i), f"10.2/{i}", f"Doc {i}")]), [str(10 + i)])
    first = run(conn, tmp_path, ["pubmed"], max_files=1)
    assert first["pubmed"]["files_processed"] == 1 and first["pubmed"]["files_deferred"] == 2
    assert totals(conn)["documents"] == 1
    run(conn, tmp_path, ["pubmed"])
    assert totals(conn)["documents"] == 3
    n = conn.execute("SELECT count(*) AS n FROM processed_files WHERE layer='silver'").fetchone()["n"]
    assert n == 3


def test_quarantine_bad_checksum_bad_record_and_license(conn, tmp_path: Path) -> None:
    b = MiniBronze(tmp_path)
    b.add("pubmed", "r1/efetch_0001.xml", pubmed_xml([("20", "10.3/a", "Ok")]), ["20"],
          sha_override="0" * 64)
    b.add("pubmed", "r1/efetch_0002.xml", pubmed_xml([("21", "10.3/b", "")]), ["21"])
    jats = (b'<article><front><article-meta><article-id pub-id-type="pmcid">PMC99</article-id>'
            b"<title-group><article-title>NC article</article-title></title-group></article-meta>"
            b"</front><body><p>x</p></body></article>")
    b.add("pmc_oa", "PMC99.1/PMC99.1.xml", jats, ["PMC99"], meta={"PMC99": {"license": "CC BY-NC"}})
    m = run(conn, tmp_path, ["pubmed", "pmc_oa"])
    reasons = {r["reason"] for r in conn.execute("SELECT reason FROM quarantine")}
    assert "sha256 different du manifeste" in reasons
    assert "titre manquant" in reasons
    assert any("CC BY-NC" in r for r in reasons)
    assert m["pubmed"]["quarantined_files"] == 1
    assert totals(conn)["documents"] == 0
    # Le fichier au checksum faux n'est pas marque traite : il sera retente.
    again = run(conn, tmp_path, ["pubmed"])
    assert again["pubmed"]["quarantined_files"] == 1
    assert conn.execute("SELECT count(*) AS n FROM quarantine").fetchone()["n"] == 3


def test_non_approved_source_is_not_ingested(conn, tmp_path: Path) -> None:
    b = MiniBronze(tmp_path)
    b.add("has", "manual/abc.pdf", b"%PDF synthetic", ["abc"])
    store = LocalBronzeStore(tmp_path)
    assert index_bronze(conn, store, "has")["manifest_records"] == 1
    inv = {s["source_id"]: s for s in inventory(conn)["sources"]}
    assert inv["has"]["status"] == "REVIEW" and inv["has"]["silver_records"] == 0


def test_gold_incremental_and_offsets(conn, tmp_path: Path) -> None:
    b = MiniBronze(tmp_path)
    b.add("pubmed", "r1/efetch_0001.xml", pubmed_xml([("30", "10.4/a", "Gold doc")]), ["30"])
    run(conn, tmp_path, ["pubmed"])
    m1 = build_gold(conn)
    assert m1["documents_rechunked"] == 1
    assert build_gold(conn)["documents_rechunked"] == 0
    conn.execute("UPDATE documents SET abstract='Changed synthetic abstract.', content_hash='new'")
    conn.commit()
    assert build_gold(conn)["documents_rechunked"] == 1
    hit = conn.execute("""SELECT parent_id FROM chunks
                          WHERE tsv @@ websearch_to_tsquery('english', 'changed abstract')""").fetchall()
    assert [h["parent_id"] for h in hit] == ["pmid:30"]
    conn.commit()
