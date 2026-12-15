"""Contrat commun des connecteurs."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from ..http import PoliteClient
from ..registry import Source
from ..storage import Budget, RunStats, SourceStore


@dataclass
class FetchContext:
    source: Source
    store: SourceStore
    client: PoliteClient
    query: str
    budget: Budget
    stats: RunStats
    dry_run: bool = False
    options: dict[str, Any] = field(default_factory=dict)

    @property
    def run_id(self) -> str:
        return self.stats.run_id

    def file_meta(self, url: str, **extra: Any) -> dict[str, Any]:
        from ..http import redact

        return {"run_id": self.run_id, "query": self.query, "url": redact(url),
                "license": self.source.get("license"), **extra}

    def write(self, rel: str, data: bytes, url: str, **extra: Any) -> bool:
        """Ecrit un fichier brut si le budget octets le permet. Retourne False sinon."""
        if not self.budget.can_write(len(data)):
            return False
        entry = self.store.write_file(rel, data, self.file_meta(url, **extra))
        if not entry.get("existed"):
            self.budget.bytes += len(data)
            self.stats.files_written += 1
            self.stats.bytes_written += len(data)
        return True

    def add_record(self, record_id: str, file_rel: str, **extra: Any) -> None:
        self.store.record(record_id, file_rel, self.run_id, **extra)
        self.budget.records += 1
        self.stats.new_records += 1


class Connector:
    source_id: str = ""

    def count(self, client: PoliteClient, query: str) -> int | None:  # pragma: no cover - interface
        raise NotImplementedError

    def fetch(self, ctx: FetchContext) -> None:  # pragma: no cover - interface
        raise NotImplementedError
