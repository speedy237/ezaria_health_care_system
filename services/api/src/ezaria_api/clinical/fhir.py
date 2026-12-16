"""Client FHIR R4 minimal vers HAPI (reseau interne). Lecture seule cote API."""

from __future__ import annotations

import os
from typing import Any

import httpx

SYNTHETIC_TAG = ("https://ezaria.tevunor.ai/fhir/tags", "synthetic")
MAX_RESOURCES = 20000
PAGE_SIZE = 500


class FhirUnavailable(RuntimeError):
    pass


def base_url() -> str:
    return os.environ.get("FHIR_BASE_URL", "http://hapi:8080/fhir").rstrip("/")


def _get(url: str, params: dict | None = None) -> dict[str, Any]:
    try:
        r = httpx.get(url, params=params, timeout=60,
                      headers={"Accept": "application/fhir+json"})
    except httpx.HTTPError as exc:
        raise FhirUnavailable(f"serveur FHIR injoignable ({type(exc).__name__})") from exc
    if r.status_code == 404:
        return {}
    if r.status_code >= 400:
        raise FhirUnavailable(f"serveur FHIR : HTTP {r.status_code}")
    return r.json()


def read(rtype: str, rid: str) -> dict[str, Any]:
    return _get(f"{base_url()}/{rtype}/{rid}")


def search(rtype: str, params: dict[str, str], limit: int | None = None) -> list[dict[str, Any]]:
    """Recherche avec suivi de pagination ; plafond explicite (erreur plutot que troncature).

    limit : nombre voulu (ex. 1 avec _sort pour le plus recent) ; sinon toutes les pages."""
    # Pagination par _offset avec tri stable : les liens « next » (_getpages) de HAPI 9.0.0
    # echouent en HTTP 500 au-dela de 2000 resultats (defaut trouve au lot 08).
    out: list[dict[str, Any]] = []
    count = min(limit, PAGE_SIZE) if limit else PAGE_SIZE
    query = {**params, "_count": str(count)}
    query.setdefault("_sort", "_id")
    offset = 0
    while True:
        page = _get(f"{base_url()}/{rtype}", {**query, "_offset": str(offset)})
        entries = [e["resource"] for e in page.get("entry", []) if "resource" in e]
        out += entries
        if limit and len(out) >= limit:
            return out[:limit]
        if len(out) > MAX_RESOURCES:
            raise FhirUnavailable(f"plus de {MAX_RESOURCES} ressources {rtype} : pagination requise")
        if len(entries) < count:
            return out
        offset += count


def is_synthetic(resource: dict[str, Any]) -> bool:
    return any((t.get("system"), t.get("code")) == SYNTHETIC_TAG
               for t in resource.get("meta", {}).get("tag", []))


def provenance(resource: dict[str, Any]) -> dict[str, Any]:
    meta = resource.get("meta", {})
    return {"resource": f"{resource.get('resourceType')}/{resource.get('id')}",
            "version": meta.get("versionId"), "last_updated": meta.get("lastUpdated"),
            "source": meta.get("source"), "synthetic": is_synthetic(resource)}


def concept(cc: dict[str, Any] | None) -> dict[str, Any]:
    cc = cc or {}
    coding = (cc.get("coding") or [{}])[0]
    return {"text": cc.get("text") or coding.get("display"), "system": coding.get("system"),
            "code": coding.get("code")}
