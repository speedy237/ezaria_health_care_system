"""Abstraction de stockage objet (cles type S3 : '<source>/<chemin>').

Backend implemente : systeme de fichiers local (zone bronze en lecture seule).
Backend S3 : NON IMPLEMENTE au lot 02 (statut 'unavailable') ; il sera ajoute si un stockage
objet est autorise au deploiement cloud (lot 10). Aucun faux backend.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any, Protocol


class ObjectStore(Protocol):
    def get(self, key: str) -> bytes: ...
    def exists(self, key: str) -> bool: ...
    def sha256(self, key: str) -> str: ...
    def manifest(self, source_id: str) -> Iterator[dict[str, Any]]: ...


class LocalBronzeStore:
    """Lecture de data/bronze/<source>/... ; aucune ecriture (bronze immuable)."""

    backend = "local-fs"

    def __init__(self, root: Path) -> None:
        self.root = Path(root)

    def _path(self, key: str) -> Path:
        p = (self.root / key).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError(f"cle hors du stockage : {key}")
        return p

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def sha256(self, key: str) -> str:
        h = hashlib.sha256()
        with self._path(key).open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
        return h.hexdigest()

    def manifest(self, source_id: str) -> Iterator[dict[str, Any]]:
        p = self.root / source_id / "manifest.jsonl"
        if not p.exists():
            return
        with p.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    yield json.loads(line)


def open_store(uri: str) -> LocalBronzeStore:
    if uri.startswith("s3://"):
        raise NotImplementedError("backend S3 indisponible au lot 02 (voir ADR 0006)")
    return LocalBronzeStore(Path(uri.removeprefix("file://")))
