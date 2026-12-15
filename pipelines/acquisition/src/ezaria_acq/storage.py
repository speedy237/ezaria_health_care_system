"""Zone bronze immuable : fichiers bruts, manifeste JSONL, checkpoints et budget."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any


def utcnow() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_run_id() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class ImmutabilityError(RuntimeError):
    pass


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class Budget:
    """Plafonds d'une execution : enregistrements nouveaux et octets ecrits."""

    max_records: int
    max_bytes: int
    records: int = 0
    bytes: int = 0
    stopped_reason: str | None = None

    @property
    def remaining_records(self) -> int:
        return max(self.max_records - self.records, 0)

    def can_write(self, size: int) -> bool:
        if self.bytes + size > self.max_bytes:
            self.stopped_reason = f"max-bytes atteint ({self.bytes} + {size} > {self.max_bytes})"
            return False
        return True

    def done(self) -> bool:
        if self.records >= self.max_records:
            self.stopped_reason = self.stopped_reason or f"limite atteinte ({self.max_records})"
            return True
        return self.stopped_reason is not None


@dataclass
class RunStats:
    source_id: str
    run_id: str
    query: str
    dry_run: bool
    started_at: str = field(default_factory=utcnow)
    new_records: int = 0
    skipped_duplicates: int = 0
    rejected: int = 0
    files_written: int = 0
    bytes_written: int = 0
    requests: int = 0
    stopped_reason: str | None = None
    notes: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return dict(self.__dict__)


class SourceStore:
    """Stockage bronze d'une source. Ecritures atomiques ; un fichier existant n'est jamais modifie."""

    def __init__(self, data_dir: Path, source_id: str) -> None:
        self.source_id = source_id
        self.root = Path(data_dir) / "bronze" / source_id
        self.manifest_path = self.root / "manifest.jsonl"
        self.state_dir = self.root / "_state"

    # --- manifeste -------------------------------------------------------
    def entries(self) -> list[dict[str, Any]]:
        if not self.manifest_path.exists():
            return []
        out = []
        with self.manifest_path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    out.append(json.loads(line))
        return out

    def known_ids(self) -> set[str]:
        return {e["record_id"] for e in self.entries() if e.get("kind") == "record"}

    def append(self, entry: dict[str, Any]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        line = json.dumps(entry, ensure_ascii=False, sort_keys=True)
        with self.manifest_path.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
            fh.flush()
            os.fsync(fh.fileno())

    # --- fichiers bruts --------------------------------------------------
    def write_file(self, rel: str, data: bytes, meta: dict[str, Any]) -> dict[str, Any]:
        path = self.root / rel
        digest = sha256_bytes(data)
        if path.exists():
            if sha256_file(path) == digest:
                return {"path": rel, "sha256": digest, "bytes": len(data), "existed": True}
            raise ImmutabilityError(f"{path} existe avec un contenu different (bronze immuable)")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".part")
        tmp.write_bytes(data)
        os.replace(tmp, path)
        entry = {
            "kind": "file", "source_id": self.source_id, "path": rel, "sha256": digest,
            "bytes": len(data), "fetched_at": utcnow(), **meta,
        }
        self.append(entry)
        return entry

    def register_file(self, path: Path, meta: dict[str, Any]) -> dict[str, Any]:
        """Enregistre un fichier deja produit dans bronze (ex. sortie Synthea)."""
        rel = path.relative_to(self.root).as_posix()
        entry = {
            "kind": "file", "source_id": self.source_id, "path": rel, "sha256": sha256_file(path),
            "bytes": path.stat().st_size, "fetched_at": utcnow(), **meta,
        }
        self.append(entry)
        return entry

    def import_file(self, src: Path, rel: str, meta: dict[str, Any]) -> dict[str, Any]:
        path = self.root / rel
        if path.exists():
            raise ImmutabilityError(f"{path} existe deja")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".part")
        shutil.copyfile(src, tmp)
        os.replace(tmp, path)
        return self.register_file(path, meta)

    def record(self, record_id: str, file_rel: str, run_id: str, **extra: Any) -> None:
        self.append({
            "kind": "record", "source_id": self.source_id, "record_id": record_id,
            "file": file_rel, "run_id": run_id, "recorded_at": utcnow(), **extra,
        })

    def reject(self, record_id: str, reason: str, run_id: str, **extra: Any) -> None:
        self.append({
            "kind": "rejected", "source_id": self.source_id, "record_id": record_id,
            "reason": reason, "run_id": run_id, "recorded_at": utcnow(), **extra,
        })

    def log_run(self, stats: RunStats) -> None:
        self.append({"kind": "run", "source_id": self.source_id, "finished_at": utcnow(),
                     **stats.as_dict()})

    # --- checkpoints -----------------------------------------------------
    def _state_path(self, query: str) -> Path:
        return self.state_dir / (hashlib.sha1(query.encode("utf-8")).hexdigest()[:16] + ".json")

    def load_state(self, query: str) -> dict[str, Any]:
        p = self._state_path(query)
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
        return {"query": query}

    def save_state(self, query: str, state: dict[str, Any]) -> None:
        p = self._state_path(query)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_suffix(".part")
        tmp.write_text(json.dumps({**state, "query": query, "updated_at": utcnow()},
                                  ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, p)
