"""Citations verifiables : identifiant, URL, extrait et verification des offsets."""

from __future__ import annotations

from typing import Any

import psycopg

from .store import source_field_text


def urls(meta: dict) -> dict[str, str]:
    ids = meta.get("identifiers") or {}
    out = {}
    if "pmid" in ids:
        out["pubmed"] = f"https://pubmed.ncbi.nlm.nih.gov/{ids['pmid']}/"
    if "pmcid" in ids:
        out["pmc"] = f"https://pmc.ncbi.nlm.nih.gov/articles/{ids['pmcid']}/"
    if "doi" in ids:
        out["doi"] = f"https://doi.org/{ids['doi']}"
    if "nct" in ids:
        out["clinicaltrials"] = f"https://clinicaltrials.gov/study/{ids['nct']}"
    return out


def build(conn: psycopg.Connection, chunk: dict, meta: dict) -> dict[str, Any]:
    src = source_field_text(conn, chunk["parent_type"], chunk["parent_id"], chunk["field"])
    offsets_ok = src is not None and src[chunk["start_offset"]:chunk["end_offset"]] == chunk["text"]
    ids = meta.get("identifiers") or {}
    cit = {
        "chunk_id": chunk["chunk_id"],
        "parent_type": chunk["parent_type"],
        "parent_id": chunk["parent_id"],
        "title": meta["title"],
        "identifiers": ids,
        "urls": urls(meta),
        "field": chunk["field"],
        "offsets": [chunk["start_offset"], chunk["end_offset"]],
        "excerpt": chunk["text"],
        "categories": meta["categories"],
        "retracted": meta["retracted"],
        "evidence_level": None,  # non documente par la source : jamais infere
        "sources": meta.get("sources") or [],
        "verification": {
            "identifier_present": bool(ids),
            "offsets_match_source": offsets_ok,
        },
    }
    if chunk["parent_type"] == "document":
        cit.update(pub_year=meta["pub_year"], pub_date=meta["pub_date"],
                   journal=meta["journal"], license=meta["license"])
    else:
        cit.update(trial_status=meta["overall_status"], status_as_of=meta["last_update"],
                   countries=meta["countries"],
                   eligibility_note="Criteres affiches tels que publies ; aucune confirmation "
                                    "d'eligibilite d'un patient.")
    cit["verification"]["verified"] = all(cit["verification"].values())
    return cit
