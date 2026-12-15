"""PubMed via NCBI E-utilities (esearch + efetch XML)."""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from typing import Any

from ..http import PoliteClient
from .base import Connector, FetchContext

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
ESEARCH = f"{EUTILS}/esearch.fcgi"
EFETCH = f"{EUTILS}/efetch.fcgi"
BATCH = 100
ESEARCH_MAX = 9999  # limite de retstart+retmax d'esearch pour PubMed


def common_params() -> dict[str, Any]:
    params: dict[str, Any] = {"tool": "ezaria-acquisition"}
    if os.environ.get("NCBI_EMAIL"):
        params["email"] = os.environ["NCBI_EMAIL"]
    if os.environ.get("NCBI_API_KEY"):
        params["api_key"] = os.environ["NCBI_API_KEY"]
    return params


def parse_articles(xml_bytes: bytes) -> list[dict[str, Any]]:
    root = ET.fromstring(xml_bytes)
    out = []
    for art in root.iter("PubmedArticle"):
        pmid = art.findtext("MedlineCitation/PMID")
        if not pmid:
            continue
        doi = None
        for aid in art.iter("ArticleId"):
            if aid.get("IdType") == "doi" and aid.text:
                doi = aid.text.strip()
        out.append({
            "pmid": pmid.strip(),
            "doi": doi,
            "has_abstract": art.find("MedlineCitation/Article/Abstract") is not None,
            "year": art.findtext("MedlineCitation/Article/Journal/JournalIssue/PubDate/Year"),
        })
    return out


class PubMedConnector(Connector):
    source_id = "pubmed"

    def count(self, client: PoliteClient, query: str) -> int | None:
        resp = client.get(ESEARCH, {**common_params(), "db": "pubmed", "term": query,
                                    "retmax": 0, "retmode": "json"})
        return int(resp.json()["esearchresult"]["count"])

    def fetch(self, ctx: FetchContext) -> None:
        store, client = ctx.store, ctx.client
        state = store.load_state(ctx.query)
        known = store.known_ids()
        wanted = len(known) + ctx.budget.max_records

        ids = state.get("ids")
        need_search = ids is None or (
            len(ids) < min(wanted, ESEARCH_MAX) and len(ids) < state.get("count", 0))
        if need_search:
            if ctx.dry_run:
                total = self.count(client, ctx.query)
                ctx.stats.notes.append(f"esearch: {total} resultats ; aucun telechargement (dry-run)")
                ctx.stats.notes.append(f"efetch prevu : {min(total or 0, ctx.budget.max_records)} "
                                       f"articles par lots de {BATCH}")
                return
            retmax = min(wanted, ESEARCH_MAX)
            params = {**common_params(), "db": "pubmed", "term": ctx.query, "retmax": retmax,
                      "retmode": "json", "sort": "pub_date"}
            resp = client.get(ESEARCH, params)
            data = resp.json()["esearchresult"]
            ctx.write(f"{ctx.run_id}/esearch.json", resp.content, str(resp.url))
            # Union ordonnee : la liste deja figee reste en tete (reprise stable).
            merged = list(ids or [])
            seen = set(merged)
            merged += [i for i in data["idlist"] if i not in seen]
            state.update({"ids": merged, "count": int(data["count"])})
            store.save_state(ctx.query, state)

        pending = [i for i in state["ids"] if i not in known]
        ctx.stats.skipped_duplicates += len(state["ids"]) - len(pending)
        if ctx.dry_run:
            ctx.stats.notes.append(f"{len(pending)} PMID en attente ; aucun telechargement (dry-run)")
            return

        batch_no = 0
        while pending and not ctx.budget.done():
            size = min(BATCH, ctx.budget.remaining_records)
            batch, pending = pending[:size], pending[size:]
            resp = client.get(EFETCH, data={**common_params(), "db": "pubmed",
                                            "id": ",".join(batch), "retmode": "xml"},
                              method="POST")
            batch_no += 1
            rel = f"{ctx.run_id}/efetch_{batch_no:04d}.xml"
            if not ctx.write(rel, resp.content, EFETCH, pmids=len(batch)):
                break
            returned = parse_articles(resp.content)
            got = {a["pmid"] for a in returned}
            for art in returned:
                if art["pmid"] in known:
                    ctx.stats.skipped_duplicates += 1
                    continue
                ctx.add_record(art["pmid"], rel, doi=art["doi"], has_abstract=art["has_abstract"],
                               year=art["year"])
                known.add(art["pmid"])
            missing = [p for p in batch if p not in got]
            if missing:
                ctx.stats.notes.append(f"{len(missing)} PMID non renvoyes par efetch : {missing[:5]}")
        if ctx.budget.done():
            ctx.stats.stopped_reason = ctx.budget.stopped_reason
        elif not pending:
            ctx.stats.stopped_reason = "liste esearch epuisee"
