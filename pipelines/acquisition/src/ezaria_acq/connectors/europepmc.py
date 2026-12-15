"""Europe PMC REST search (resultType=core, pagination par cursorMark)."""

from __future__ import annotations

from typing import Any

from ..http import PoliteClient
from .base import Connector, FetchContext

SEARCH = "https://www.ebi.ac.uk/europepmc/webservices/rest/search"
PAGE_MAX = 100


def normalise_license(value: str | None) -> str | None:
    """'cc by' -> 'CC BY', 'cc0' -> 'CC0' ; None si absent."""
    if not value:
        return None
    return value.strip().upper().replace("CC-", "CC ")


def record_fields(r: dict[str, Any]) -> dict[str, Any]:
    return {
        "epmc_source": r.get("source"),
        "pmid": r.get("pmid"),
        "pmcid": r.get("pmcid"),
        "doi": r.get("doi"),
        "license": normalise_license(r.get("license")),
        "is_open_access": r.get("isOpenAccess") == "Y",
        "first_publication_date": r.get("firstPublicationDate"),
        "has_abstract": bool(r.get("abstractText")),
    }


class EuropePMCConnector(Connector):
    source_id = "europepmc"

    def _params(self, query: str, cursor: str, size: int) -> dict[str, Any]:
        return {"query": query, "resultType": "core", "format": "json",
                "cursorMark": cursor, "pageSize": size}

    def count(self, client: PoliteClient, query: str) -> int | None:
        resp = client.get(SEARCH, {**self._params(query, "*", 1), "resultType": "idlist"})
        return int(resp.json()["hitCount"])

    def fetch(self, ctx: FetchContext) -> None:
        store, client = ctx.store, ctx.client
        state = store.load_state(ctx.query)
        if state.get("exhausted"):
            ctx.stats.stopped_reason = "resultats deja epuises pour cette requete"
            return
        known = store.known_ids()
        cursor = state.get("cursor", "*")
        page_no = state.get("pages", 0)

        if ctx.dry_run:
            total = self.count(client, ctx.query)
            ctx.stats.notes.append(
                f"hitCount={total} ; reprise au curseur {cursor!r} ; "
                f"{ctx.budget.max_records} enregistrements prevus ; aucun telechargement (dry-run)")
            return

        while not ctx.budget.done():
            size = max(1, min(PAGE_MAX, ctx.budget.remaining_records))
            resp = client.get(SEARCH, self._params(ctx.query, cursor, size))
            data = resp.json()
            results = data.get("resultList", {}).get("result", [])
            page_no += 1
            rel = f"{ctx.run_id}/page_{page_no:05d}.json"
            if not ctx.write(rel, resp.content, str(resp.url), api_version=data.get("version"),
                             hit_count=data.get("hitCount")):
                break
            for r in results:
                rid = f"{r.get('source')}:{r.get('id')}"
                if rid in known:
                    ctx.stats.skipped_duplicates += 1
                    continue
                ctx.add_record(rid, rel, **record_fields(r))
                known.add(rid)
            nxt = data.get("nextCursorMark")
            exhausted = not results or not nxt or nxt == cursor
            cursor = nxt or cursor
            store.save_state(ctx.query, {"cursor": cursor, "pages": page_no,
                                         "hit_count": data.get("hitCount"),
                                         "exhausted": exhausted})
            if exhausted:
                ctx.stats.stopped_reason = "resultats epuises"
                return
        ctx.stats.stopped_reason = ctx.budget.stopped_reason
