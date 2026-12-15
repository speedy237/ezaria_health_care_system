"""Fixtures hors ligne. Les reponses simulees ci-dessous sont SYNTHETIQUES : elles reproduisent la
forme des API reelles (verifiee par sondes le 2026-12-15) mais aucun contenu reel."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from ezaria_acq.http import PoliteClient
from ezaria_acq.registry import Registry


@pytest.fixture
def data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    d = tmp_path / "data"
    monkeypatch.setenv("EZARIA_DATA_DIR", str(d))
    monkeypatch.setenv("EZARIA_TOOLS_DIR", str(tmp_path / "tools"))
    monkeypatch.delenv("NCBI_API_KEY", raising=False)
    monkeypatch.delenv("NCBI_EMAIL", raising=False)
    return d


@pytest.fixture
def registry() -> Registry:
    return Registry()


def make_client(handler: Callable[[httpx.Request], httpx.Response]) -> PoliteClient:
    return PoliteClient(rate_per_s=None, backoff_base=0.0, transport=httpx.MockTransport(handler),
                        sleep=lambda s: None)


def pubmed_xml(pmids: list[str]) -> bytes:
    arts = "".join(
        f"<PubmedArticle><MedlineCitation><PMID>{p}</PMID><Article><Journal><JournalIssue>"
        f"<PubDate><Year>2024</Year></PubDate></JournalIssue></Journal>"
        f"<Abstract><AbstractText>Synthetic abstract {p}.</AbstractText></Abstract></Article>"
        f"</MedlineCitation><PubmedData><ArticleIdList><ArticleId IdType=\"doi\">10.0000/syn.{p}"
        f"</ArticleId></ArticleIdList></PubmedData></PubmedArticle>"
        for p in pmids)
    return f"<?xml version=\"1.0\"?><PubmedArticleSet>{arts}</PubmedArticleSet>".encode()


class FakePubMed:
    """Simule esearch/efetch sur un corpus de N PMID synthetiques."""

    def __init__(self, n: int) -> None:
        self.ids = [str(1000 + i) for i in range(n)]
        self.efetch_calls: list[list[str]] = []
        self.fail_next = 0

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if self.fail_next:
            self.fail_next -= 1
            return httpx.Response(429, headers={"Retry-After": "0"})
        if req.url.path.endswith("esearch.fcgi"):
            retmax = int(req.url.params.get("retmax", 20))
            body = {"esearchresult": {"count": str(len(self.ids)), "idlist": self.ids[:retmax]}}
            return httpx.Response(200, json=body)
        if req.url.path.endswith("efetch.fcgi"):
            form = dict(x.split("=", 1) for x in req.content.decode().split("&"))
            ids = form["id"].replace("%2C", ",").split(",")
            self.efetch_calls.append(ids)
            return httpx.Response(200, content=pubmed_xml(ids))
        return httpx.Response(404)


class FakeCTGov:
    def __init__(self, n: int) -> None:
        self.nct = [f"NCT{90000000 + i:08d}" for i in range(n)]
        self.calls = 0

    def __call__(self, req: httpx.Request) -> httpx.Response:
        self.calls += 1
        if req.url.path.endswith("/version"):
            return httpx.Response(200, json={"apiVersion": "2.0.5",
                                             "dataTimestamp": "2026-12-14T10:00:04"})
        start = int(req.url.params.get("pageToken", "0") or 0)
        size = int(req.url.params["pageSize"])
        chunk = self.nct[start:start + size]
        studies = [{"protocolSection": {
            "identificationModule": {"nctId": n, "briefTitle": "Synthetic"},
            "statusModule": {"overallStatus": "RECRUITING",
                             "lastUpdatePostDateStruct": {"date": "2026-01-01"}},
            "eligibilityModule": {"eligibilityCriteria": "synthetic"}}} for n in chunk]
        body: dict = {"totalCount": len(self.nct), "studies": studies}
        if start + size < len(self.nct):
            body["nextPageToken"] = str(start + size)
        return httpx.Response(200, json=body)


class FakeEPMC:
    def __init__(self, n: int, empty_first: int = 0) -> None:
        self.n = n
        self.empty_first = empty_first

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if self.empty_first:
            self.empty_first -= 1
            return httpx.Response(200, content=b"")
        cursor = req.url.params["cursorMark"]
        start = 0 if cursor == "*" else int(cursor)
        size = int(req.url.params["pageSize"])
        res = [{"id": f"PMC{500 + i}", "source": "PMC", "pmcid": f"PMC{500 + i}",
                "pmid": str(2000 + i), "license": "cc by" if i % 2 == 0 else "cc by-nc",
                "isOpenAccess": "Y", "abstractText": "synthetic"}
               for i in range(start, min(start + size, self.n))]
        nxt = str(start + size) if start + size < self.n else cursor
        return httpx.Response(200, content=json.dumps({
            "version": "6.9", "hitCount": self.n, "nextCursorMark": nxt,
            "resultList": {"result": res}}).encode())
