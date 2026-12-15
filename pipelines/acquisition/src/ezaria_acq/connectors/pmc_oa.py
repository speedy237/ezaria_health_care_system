"""PMC Open Access Subset via AWS Open Data (bucket public pmc-oa-opendata).

L'ancien OA Web Service (oa.fcgi) repond 404 depuis la refonte PMC d'aout 2026 ; la source
officielle est desormais le bucket S3 public, interroge en HTTPS anonyme (aucun compte AWS,
aucun cout pour l'utilisateur). Seuls les articles dont license_code figure dans
allowed_licenses du registre sont telecharges (JATS XML uniquement).
"""

from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from typing import Any
from urllib.parse import parse_qs, urlparse

from ..http import FetchError, PoliteClient
from ..storage import SourceStore
from .base import Connector, FetchContext

BUCKET = "pmc-oa-opendata"
BUCKET_URL = f"https://{BUCKET}.s3.amazonaws.com"
_S3NS = {"s3": "http://s3.amazonaws.com/doc/2006-03-01/"}
_PMCID = re.compile(r"^PMC\d+$")


def s3_to_https(s3_url: str) -> tuple[str, str | None]:
    """s3://bucket/key?md5=x -> (https URL, md5)."""
    parsed = urlparse(s3_url)
    if parsed.scheme != "s3" or parsed.netloc != BUCKET:
        raise FetchError(f"URL S3 inattendue : {s3_url}")
    md5 = parse_qs(parsed.query).get("md5", [None])[0]
    return f"{BUCKET_URL}{parsed.path}", md5


def latest_version_prefix(xml_bytes: bytes, pmcid: str) -> str | None:
    root = ET.fromstring(xml_bytes)
    best: tuple[int, str] | None = None
    for p in root.findall("s3:CommonPrefixes/s3:Prefix", _S3NS):
        m = re.fullmatch(rf"{pmcid}\.(\d+)/", p.text or "")
        if m and (best is None or int(m.group(1)) > best[0]):
            best = (int(m.group(1)), p.text)
    return best[1] if best else None


def candidates_from_europepmc(epmc: SourceStore, allowed: set[str]) -> list[str]:
    """PMCID issus des enregistrements Europe PMC deja acquis et dont la licence annoncee est autorisee.

    Pre-filtre seulement : la licence faisant foi est le license_code des metadonnees PMC.
    """
    out: list[str] = []
    seen: set[str] = set()
    for e in epmc.entries():
        if e.get("kind") != "record":
            continue
        pmcid = e.get("pmcid")
        if pmcid and pmcid not in seen and e.get("license") in allowed:
            out.append(pmcid)
            seen.add(pmcid)
    return out


class PMCOAConnector(Connector):
    source_id = "pmc_oa"

    def count(self, client: PoliteClient, query: str) -> int | None:
        return None  # pas de comptage global pertinent : les candidats viennent d'Europe PMC

    def fetch(self, ctx: FetchContext) -> None:
        store, client = ctx.store, ctx.client
        allowed = set(ctx.source.get("allowed_licenses") or [])
        if not allowed:
            raise FetchError("pmc_oa : allowed_licenses vide dans le registre")
        ids: list[str] = ctx.options.get("ids") or []
        if not ids:
            epmc = SourceStore(store.root.parent.parent, "europepmc")
            ids = candidates_from_europepmc(epmc, allowed)
        ids = [i for i in ids if _PMCID.match(i)]
        entries = store.entries()
        done = {e["record_id"] for e in entries if e.get("kind") in ("record", "rejected")}
        pending = [i for i in ids if i not in done]
        ctx.stats.skipped_duplicates += len(ids) - len(pending)
        if ctx.dry_run:
            ctx.stats.notes.append(f"{len(pending)} PMCID candidats ; "
                                   f"{min(len(pending), ctx.budget.max_records)} prevus (dry-run)")
            return
        if not pending:
            ctx.stats.notes.append("aucun candidat : lancer d'abord fetch europepmc ou passer --ids")

        for pmcid in pending:
            if ctx.budget.done():
                break
            self._fetch_one(ctx, pmcid, allowed)
        ctx.stats.stopped_reason = ctx.budget.stopped_reason or "candidats epuises"

    def _fetch_one(self, ctx: FetchContext, pmcid: str, allowed: set[str]) -> None:
        client, store = ctx.client, ctx.store
        listing = client.get(BUCKET_URL + "/", {"list-type": "2", "prefix": f"{pmcid}.",
                                                "delimiter": "/"})
        prefix = latest_version_prefix(listing.content, pmcid)
        if not prefix:
            store.reject(pmcid, "absent du sous-ensemble PMC OA (aucun objet S3)", ctx.run_id)
            ctx.stats.rejected += 1
            return
        version_dir = prefix.rstrip("/")
        meta_url = f"{BUCKET_URL}/{version_dir}/{version_dir}.json"
        meta_resp = client.get(meta_url)
        meta: dict[str, Any] = json.loads(meta_resp.content)
        lic = (meta.get("license_code") or "").strip()
        reason = None
        if not meta.get("is_pmc_openaccess"):
            reason = "is_pmc_openaccess=false"
        elif lic not in allowed:
            reason = f"licence {lic or 'inconnue'} hors allowed_licenses"
        elif meta.get("is_retracted"):
            reason = "article retracte"
        elif not meta.get("xml_url"):
            reason = "pas de JATS XML"
        if reason:
            store.reject(pmcid, reason, ctx.run_id, license=lic or None, version_dir=version_dir)
            ctx.stats.rejected += 1
            return

        xml_url, md5 = s3_to_https(meta["xml_url"])
        xml_resp = client.get(xml_url)
        if md5 and hashlib.md5(xml_resp.content).hexdigest() != md5:  # noqa: S324 - controle PMC
            raise FetchError(f"{pmcid}: md5 du XML different de celui annonce par PMC")
        meta_rel = f"{version_dir}/{version_dir}.json"
        xml_rel = f"{version_dir}/{version_dir}.xml"
        if not ctx.write(meta_rel, meta_resp.content, meta_url, article_license=lic):
            return
        if not ctx.write(xml_rel, xml_resp.content, xml_url, article_license=lic, md5=md5):
            return
        ctx.add_record(pmcid, xml_rel, license=lic, version_dir=version_dir,
                       pmid=meta.get("pmid"), doi=meta.get("doi"),
                       is_manuscript=meta.get("is_manuscript"))
