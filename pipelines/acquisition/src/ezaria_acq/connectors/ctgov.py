"""ClinicalTrials.gov API v2 (/api/v2/studies, pagination par pageToken)."""

from __future__ import annotations

from typing import Any

from ..http import PoliteClient
from .base import Connector, FetchContext

BASE = "https://clinicaltrials.gov/api/v2"
STUDIES = f"{BASE}/studies"
VERSION = f"{BASE}/version"
PAGE_MAX = 100


def study_fields(study: dict[str, Any]) -> dict[str, Any]:
    proto = study.get("protocolSection", {})
    ident = proto.get("identificationModule", {})
    status = proto.get("statusModule", {})
    return {
        "nct_id": ident.get("nctId"),
        "overall_status": status.get("overallStatus"),
        "last_update_post_date": (status.get("lastUpdatePostDateStruct") or {}).get("date"),
        "has_eligibility": "eligibilityModule" in proto,
    }


class CTGovConnector(Connector):
    source_id = "ctgov"

    def count(self, client: PoliteClient, query: str) -> int | None:
        resp = client.get(STUDIES, {"query.cond": query, "pageSize": 1, "countTotal": "true",
                                    "fields": "NCTId", "format": "json"})
        return int(resp.json().get("totalCount", 0))

    def fetch(self, ctx: FetchContext) -> None:
        store, client = ctx.store, ctx.client
        state = store.load_state(ctx.query)
        if state.get("exhausted"):
            ctx.stats.stopped_reason = "resultats deja epuises pour cette requete"
            return
        if ctx.dry_run:
            total = self.count(client, ctx.query)
            ctx.stats.notes.append(f"totalCount={total} ; {ctx.budget.max_records} etudes prevues ; "
                                   "aucun telechargement (dry-run)")
            return

        ver = client.get(VERSION)
        ctx.write(f"{ctx.run_id}/version.json", ver.content, VERSION)
        data_timestamp = ver.json().get("dataTimestamp")

        known = store.known_ids()
        token = state.get("page_token")
        page_no = state.get("pages", 0)
        while not ctx.budget.done():
            params: dict[str, Any] = {"query.cond": ctx.query, "format": "json",
                                      "pageSize": max(1, min(PAGE_MAX, ctx.budget.remaining_records)),
                                      "countTotal": "true"}
            if token:
                params["pageToken"] = token
            resp = client.get(STUDIES, params)
            data = resp.json()
            studies = data.get("studies", [])
            page_no += 1
            rel = f"{ctx.run_id}/studies_{page_no:05d}.json"
            if not ctx.write(rel, resp.content, str(resp.url), data_timestamp=data_timestamp):
                break
            for s in studies:
                f = study_fields(s)
                if not f["nct_id"]:
                    continue
                if f["nct_id"] in known:
                    ctx.stats.skipped_duplicates += 1
                    continue
                ctx.add_record(f["nct_id"], rel, data_timestamp=data_timestamp, **f)
                known.add(f["nct_id"])
            token = data.get("nextPageToken")
            exhausted = not token or not studies
            store.save_state(ctx.query, {"page_token": token, "pages": page_no,
                                         "total_count": data.get("totalCount", state.get("total_count")),
                                         "exhausted": exhausted})
            state["total_count"] = data.get("totalCount", state.get("total_count"))
            if exhausted:
                ctx.stats.stopped_reason = "resultats epuises"
                return
        ctx.stats.stopped_reason = ctx.budget.stopped_reason
