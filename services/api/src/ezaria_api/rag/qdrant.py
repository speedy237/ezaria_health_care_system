"""Client REST Qdrant minimal (httpx), sans dependance supplementaire."""

from __future__ import annotations

import os
from typing import Any

import httpx


class QdrantError(RuntimeError):
    pass


class Qdrant:
    def __init__(self, url: str | None = None, api_key: str | None = None,
                 timeout: float = 30) -> None:
        url = url or os.environ.get("QDRANT_URL", "http://qdrant:6333")
        key = api_key if api_key is not None else os.environ.get("QDRANT_API_KEY")
        headers = {"api-key": key} if key else {}
        self.http = httpx.Client(base_url=url, headers=headers, timeout=timeout)

    def _req(self, method: str, path: str, **kw: Any) -> Any:
        r = self.http.request(method, path, **kw)
        if r.status_code >= 400:
            raise QdrantError(f"{method} {path} -> HTTP {r.status_code}: {r.text[:300]}")
        return r.json().get("result")

    def collection_info(self, name: str) -> dict | None:
        r = self.http.get(f"/collections/{name}")
        if r.status_code == 404:
            return None
        if r.status_code >= 400:
            raise QdrantError(f"GET collection -> HTTP {r.status_code}")
        return r.json()["result"]

    def ensure_collection(self, name: str, dim: int, keyword_fields: list[str],
                          int_fields: list[str]) -> bool:
        info = self.collection_info(name)
        if info is not None:
            size = info["config"]["params"]["vectors"]["size"]
            if size != dim:
                raise QdrantError(f"collection {name} : dimension {size} != {dim}")
            return False
        self._req("PUT", f"/collections/{name}",
                  json={"vectors": {"size": dim, "distance": "Cosine"}})
        for f in keyword_fields:
            self._req("PUT", f"/collections/{name}/index?wait=true",
                      json={"field_name": f, "field_schema": "keyword"})
        for f in int_fields:
            self._req("PUT", f"/collections/{name}/index?wait=true",
                      json={"field_name": f, "field_schema": "integer"})
        return True

    def upsert(self, name: str, points: list[dict]) -> None:
        self._req("PUT", f"/collections/{name}/points?wait=true", json={"points": points})

    def set_payload(self, name: str, point_id: str, payload: dict) -> None:
        self._req("POST", f"/collections/{name}/points/payload?wait=true",
                  json={"payload": payload, "points": [point_id]})

    def delete(self, name: str, ids: list[str]) -> None:
        if ids:
            self._req("POST", f"/collections/{name}/points/delete?wait=true",
                      json={"points": ids})

    def scroll_all(self, name: str, fields: list[str]) -> list[dict]:
        out: list[dict] = []
        offset = None
        while True:
            body: dict[str, Any] = {"limit": 512, "with_payload": fields, "with_vector": False}
            if offset is not None:
                body["offset"] = offset
            res = self._req("POST", f"/collections/{name}/points/scroll", json=body)
            out.extend(res["points"])
            offset = res.get("next_page_offset")
            if offset is None:
                return out

    def query(self, name: str, vector: list[float], limit: int,
              qfilter: dict | None = None) -> list[dict]:
        body: dict[str, Any] = {"query": vector, "limit": limit, "with_payload": True}
        if qfilter:
            body["filter"] = qfilter
        return self._req("POST", f"/collections/{name}/points/query", json=body)["points"]
