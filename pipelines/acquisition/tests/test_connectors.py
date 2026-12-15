import hashlib
import json
from pathlib import Path

import httpx
import pytest
from conftest import FakeCTGov, FakeEPMC, FakePubMed, make_client

from ezaria_acq.cli import run_fetch
from ezaria_acq.connectors.pmc_oa import latest_version_prefix, s3_to_https
from ezaria_acq.connectors.synthea import parse_query
from ezaria_acq.http import FetchError, redact
from ezaria_acq.registry import Registry
from ezaria_acq.storage import SourceStore
from ezaria_acq.verify import verify_source


def records(data_dir: Path, sid: str) -> list[dict]:
    return [e for e in SourceStore(data_dir, sid).entries() if e["kind"] == "record"]


# --- PubMed -------------------------------------------------------------------------------
def test_pubmed_fetch_respects_limit_and_writes_manifest(registry: Registry, data_dir: Path) -> None:
    fake = FakePubMed(250)
    stats = run_fetch(registry, "pubmed", limit=120, client=make_client(fake), ddir=data_dir)
    assert stats.new_records == 120
    assert [len(c) for c in fake.efetch_calls] == [100, 20]
    recs = records(data_dir, "pubmed")
    assert len({r["record_id"] for r in recs}) == 120
    assert recs[0]["doi"].startswith("10.0000/syn.")
    assert verify_source(SourceStore(data_dir, "pubmed"))["status"] == "PASS"


def test_pubmed_resume_has_no_duplicates(registry: Registry, data_dir: Path) -> None:
    fake = FakePubMed(80)
    run_fetch(registry, "pubmed", limit=30, client=make_client(fake), ddir=data_dir)
    run_fetch(registry, "pubmed", limit=30, client=make_client(fake), ddir=data_dir)
    stats = run_fetch(registry, "pubmed", limit=100, client=make_client(fake), ddir=data_dir)
    assert stats.new_records == 20  # corpus epuise : 80 au total
    ids = [r["record_id"] for r in records(data_dir, "pubmed")]
    assert len(ids) == len(set(ids)) == 80
    fetched = [p for call in fake.efetch_calls for p in call]
    assert len(fetched) == len(set(fetched)) == 80  # aucun PMID re-telecharge


def test_dry_run_writes_nothing(registry: Registry, data_dir: Path) -> None:
    stats = run_fetch(registry, "pubmed", limit=10, dry_run=True,
                      client=make_client(FakePubMed(50)), ddir=data_dir)
    assert stats.dry_run and stats.new_records == 0
    assert any("dry-run" in n for n in stats.notes)
    assert not (data_dir / "bronze").exists()


def test_retry_on_429_then_success(registry: Registry, data_dir: Path) -> None:
    fake = FakePubMed(10)
    fake.fail_next = 2
    stats = run_fetch(registry, "pubmed", limit=5, client=make_client(fake), ddir=data_dir)
    assert stats.new_records == 5
    assert stats.requests >= 4


def test_retry_gives_up(registry: Registry, data_dir: Path) -> None:
    client = make_client(lambda r: httpx.Response(503))
    client.max_retries = 2
    with pytest.raises(FetchError):
        run_fetch(registry, "ctgov", limit=5, client=client, ddir=data_dir)


def test_max_bytes_stops_before_writing(registry: Registry, data_dir: Path) -> None:
    stats = run_fetch(registry, "pubmed", limit=200, max_bytes=3000,
                      client=make_client(FakePubMed(300)), ddir=data_dir)
    assert stats.bytes_written <= 3000
    assert stats.new_records < 200
    assert "max-bytes" in (stats.stopped_reason or "")


# --- ClinicalTrials.gov -------------------------------------------------------------------
def test_ctgov_pagination_and_resume(registry: Registry, data_dir: Path) -> None:
    fake = FakeCTGov(250)
    s1 = run_fetch(registry, "ctgov", limit=150, client=make_client(fake), ddir=data_dir)
    s2 = run_fetch(registry, "ctgov", limit=150, client=make_client(fake), ddir=data_dir)
    assert s1.new_records == 150 and s2.new_records == 100
    assert s2.stopped_reason == "resultats epuises"
    recs = records(data_dir, "ctgov")
    assert len({r["record_id"] for r in recs}) == 250
    assert recs[0]["data_timestamp"] == "2026-12-14T10:00:04"
    s3 = run_fetch(registry, "ctgov", limit=10, client=make_client(fake), ddir=data_dir)
    assert s3.new_records == 0


# --- Europe PMC ---------------------------------------------------------------------------
def test_europepmc_cursor_and_empty_body_retry(registry: Registry, data_dir: Path) -> None:
    fake = FakeEPMC(30, empty_first=1)
    stats = run_fetch(registry, "europepmc", limit=25, client=make_client(fake), ddir=data_dir)
    assert stats.new_records == 25
    recs = records(data_dir, "europepmc")
    assert {r["license"] for r in recs} == {"CC BY", "CC BY-NC"}
    stats2 = run_fetch(registry, "europepmc", limit=25, client=make_client(fake), ddir=data_dir)
    assert stats2.new_records == 5


# --- PMC OA ---------------------------------------------------------------------------------
LIST_XML = (b'<?xml version="1.0"?><ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
            b"<CommonPrefixes><Prefix>PMC500.1/</Prefix></CommonPrefixes>"
            b"<CommonPrefixes><Prefix>PMC500.2/</Prefix></CommonPrefixes></ListBucketResult>")


def test_pmc_helpers() -> None:
    assert latest_version_prefix(LIST_XML, "PMC500") == "PMC500.2/"
    url, md5 = s3_to_https("s3://pmc-oa-opendata/PMC1.1/PMC1.1.xml?md5=abc")
    assert url == "https://pmc-oa-opendata.s3.amazonaws.com/PMC1.1/PMC1.1.xml" and md5 == "abc"
    with pytest.raises(FetchError):
        s3_to_https("s3://other-bucket/x")


def _pmc_handler(license_code: str, xml: bytes, md5: str | None = None):
    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if path == "/":
            pmcid = req.url.params["prefix"].rstrip(".")
            return httpx.Response(200, content=LIST_XML.replace(b"PMC500", pmcid.encode()))
        if path.endswith(".json"):
            vd = path.strip("/").split("/")[0]
            return httpx.Response(200, json={
                "pmcid": vd.split(".")[0], "is_pmc_openaccess": True, "license_code": license_code,
                "is_retracted": False, "pmid": 1,
                "xml_url": f"s3://pmc-oa-opendata/{vd}/{vd}.xml?md5="
                           f"{md5 or hashlib.md5(xml).hexdigest()}"})
        if path.endswith(".xml"):
            return httpx.Response(200, content=xml)
        return httpx.Response(404)
    return handler


def test_pmc_oa_downloads_only_allowed_licenses(registry: Registry, data_dir: Path) -> None:
    xml = b"<article>synthetic JATS</article>"
    s = run_fetch(registry, "pmc_oa", limit=5, options={"ids": ["PMC500", "PMC501"]},
                  client=make_client(_pmc_handler("CC BY", xml)), ddir=data_dir)
    assert s.new_records == 2
    s2 = run_fetch(registry, "pmc_oa", limit=5, options={"ids": ["PMC777"]},
                   client=make_client(_pmc_handler("CC BY-NC", xml)), ddir=data_dir)
    assert s2.new_records == 0 and s2.rejected == 1
    entries = SourceStore(data_dir, "pmc_oa").entries()
    assert any(e["kind"] == "rejected" and "CC BY-NC" in e["reason"] for e in entries)
    assert verify_source(SourceStore(data_dir, "pmc_oa"))["status"] == "PASS"


def test_pmc_oa_md5_mismatch_is_fatal(registry: Registry, data_dir: Path) -> None:
    with pytest.raises(FetchError):
        run_fetch(registry, "pmc_oa", limit=1, options={"ids": ["PMC900"]},
                  client=make_client(_pmc_handler("CC0", b"<a/>", md5="0" * 32)), ddir=data_dir)


def test_pmc_oa_candidates_from_europepmc(registry: Registry, data_dir: Path) -> None:
    run_fetch(registry, "europepmc", limit=6, client=make_client(FakeEPMC(6)), ddir=data_dir)
    s = run_fetch(registry, "pmc_oa", limit=10,
                  client=make_client(_pmc_handler("CC BY", b"<a/>")), ddir=data_dir)
    assert s.new_records == 3  # seuls les candidats annonces "CC BY" par Europe PMC


# --- verify & divers ----------------------------------------------------------------------
def test_verify_detects_tampering(registry: Registry, data_dir: Path) -> None:
    run_fetch(registry, "ctgov", limit=5, client=make_client(FakeCTGov(5)), ddir=data_dir)
    store = SourceStore(data_dir, "ctgov")
    f = next(e for e in store.entries() if e["kind"] == "file" and "studies_" in e["path"])
    (store.root / f["path"]).write_bytes(b"tampered")
    report = verify_source(store)
    assert report["status"] == "FAIL" and report["checksum_mismatch"] == [f["path"]]


def test_bronze_is_immutable(data_dir: Path) -> None:
    from ezaria_acq.storage import ImmutabilityError

    store = SourceStore(data_dir, "ctgov")
    store.write_file("x/a.json", b"1", {})
    assert store.write_file("x/a.json", b"1", {})["existed"]
    with pytest.raises(ImmutabilityError):
        store.write_file("x/a.json", b"2", {})


def test_redact_hides_api_key() -> None:
    assert "SECRET" not in redact("https://x/y?db=pubmed&api_key=SECRET&term=a")


def test_synthea_query_parsing() -> None:
    assert parse_query("seed=1;reference_date=20261201;state=Massachusetts")["seed"] == "1"
    with pytest.raises(FetchError):
        parse_query("seed=abc;reference_date=2026;state=X")


def test_manifest_lines_are_json(registry: Registry, data_dir: Path) -> None:
    run_fetch(registry, "ctgov", limit=3, client=make_client(FakeCTGov(3)), ddir=data_dir)
    for line in (data_dir / "bronze" / "ctgov" / "manifest.jsonl").read_text("utf-8").splitlines():
        json.loads(line)
