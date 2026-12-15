"""Registre machine-readable des sources et regles d'acces (DATA_GOVERNANCE.md)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

STATUSES = {"APPROVED", "REVIEW", "BLOCKED"}
CATEGORIES = {"public", "synthetic", "controlled"}
PURPOSES = {"rag", "eval", "demo", "train", "cloud"}
REQUIRED_FIELDS = {
    "source_id", "name", "url", "connector", "access", "version", "license",
    "license_evidence", "license_checked", "purposes", "restrictions", "provenance",
    "category", "status", "retention", "checksum",
}

DEFAULT_REGISTRY = Path(__file__).resolve().parents[2] / "registry" / "sources.json"


class RegistryError(ValueError):
    pass


class AccessDenied(PermissionError):
    """Acces refuse par la gouvernance (statut REVIEW/BLOCKED ou usage non autorise)."""


@dataclass(frozen=True)
class Source:
    raw: dict[str, Any]

    @property
    def id(self) -> str:
        return self.raw["source_id"]

    @property
    def status(self) -> str:
        return self.raw["status"]

    @property
    def connector(self) -> str | None:
        return self.raw["connector"]

    def get(self, key: str, default: Any = None) -> Any:
        return self.raw.get(key, default)


def validate(data: dict[str, Any]) -> list[Source]:
    if data.get("schema") != "ezaria.source-registry/v1":
        raise RegistryError("schema inattendu")
    seen: set[str] = set()
    sources = []
    for entry in data.get("sources", []):
        missing = REQUIRED_FIELDS - entry.keys()
        if missing:
            raise RegistryError(f"{entry.get('source_id')}: champs manquants {sorted(missing)}")
        sid = entry["source_id"]
        if sid in seen:
            raise RegistryError(f"source_id duplique : {sid}")
        seen.add(sid)
        if entry["status"] not in STATUSES:
            raise RegistryError(f"{sid}: statut invalide {entry['status']}")
        if entry["category"] not in CATEGORIES:
            raise RegistryError(f"{sid}: categorie invalide {entry['category']}")
        if set(entry["purposes"]) != PURPOSES:
            raise RegistryError(f"{sid}: finalites attendues {sorted(PURPOSES)}")
        if entry["status"] == "APPROVED" and not entry["license_evidence"]:
            raise RegistryError(f"{sid}: APPROVED sans preuve de licence")
        if entry["category"] == "controlled" and entry["status"] != "BLOCKED":
            raise RegistryError(f"{sid}: donnees controlees doivent rester BLOCKED")
        sources.append(Source(entry))
    return sources


class Registry:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path or DEFAULT_REGISTRY)
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.sources = {s.id: s for s in validate(data)}

    def get(self, source_id: str) -> Source:
        try:
            return self.sources[source_id]
        except KeyError as exc:
            raise RegistryError(f"source inconnue : {source_id}") from exc

    def require_fetchable(self, source_id: str) -> Source:
        src = self.get(source_id)
        if src.status != "APPROVED":
            raise AccessDenied(f"{source_id}: statut {src.status}, acquisition automatique refusee")
        if src.connector in (None, "manual"):
            raise AccessDenied(f"{source_id}: pas de connecteur automatique")
        return src

    def require_importable(self, source_id: str) -> Source:
        src = self.get(source_id)
        if src.status == "BLOCKED":
            raise AccessDenied(f"{source_id}: BLOCKED, import interdit")
        if src.connector != "manual":
            raise AccessDenied(f"{source_id}: n'est pas une source a import manuel")
        return src
