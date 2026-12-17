"""Interrupteurs des extensions P1 (lot 06).

EZARIA_FEATURES liste les extensions actives, separees par des virgules
(ex. "gateway,monitoring,graph,voice"). Absente ou vide : aucune extension. Une extension
desactivee repond 404 avec un statut explicite, jamais une reponse simulee.
"""

from __future__ import annotations

import os

from fastapi import HTTPException

EXTENSIONS = ("gateway", "monitoring", "graph", "voice")


def enabled() -> frozenset[str]:
    raw = os.environ.get("EZARIA_FEATURES", "")
    return frozenset(x.strip() for x in raw.split(",") if x.strip() in EXTENSIONS)


def is_enabled(name: str) -> bool:
    return name in enabled()


def require(name: str):
    def dep() -> None:
        if not is_enabled(name):
            raise HTTPException(404, {"status": "disabled",
                                      "reason": f"extension '{name}' desactivee (EZARIA_FEATURES)"})
    return dep
