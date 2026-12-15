"""Parametres RAG explicites (variables d'environnement, valeurs par defaut documentees)."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

LOCK_PATH = Path(__file__).resolve().parents[3] / "models" / "models.lock.json"


@dataclass(frozen=True)
class RagSettings:
    models_dir: Path
    collection: str
    candidates: int          # candidats par voie avant fusion
    rrf_k: int               # constante de Reciprocal Rank Fusion
    rerank_pool: int         # candidats envoyes au reranker
    abstain_threshold: float  # score reranker (sigmoide) minimal pour repondre
    llm_provider: str        # disabled | openai_compatible
    llm_base_url: str | None
    llm_model: str | None
    llm_allow_remote: bool   # False : seul un point d'acces local (127.0.0.1, hote docker) est admis


@lru_cache(maxsize=1)
def settings() -> RagSettings:
    return RagSettings(
        models_dir=Path(os.environ.get("EZARIA_MODELS_DIR", "/models")),
        collection=os.environ.get("EZARIA_QDRANT_COLLECTION", "ezaria_chunks_qwen3e06b_v1"),
        candidates=int(os.environ.get("EZARIA_RAG_CANDIDATES", "50")),
        rrf_k=int(os.environ.get("EZARIA_RAG_RRF_K", "60")),
        rerank_pool=int(os.environ.get("EZARIA_RAG_RERANK_POOL", "30")),
        abstain_threshold=float(os.environ.get("EZARIA_RAG_ABSTAIN_THRESHOLD", "0.30")),
        llm_provider=os.environ.get("LLM_PROVIDER", "disabled"),
        llm_base_url=os.environ.get("LLM_BASE_URL") or None,
        llm_model=os.environ.get("LLM_MODEL") or None,
        llm_allow_remote=os.environ.get("LLM_ALLOW_REMOTE", "false").lower() == "true",
    )


@lru_cache(maxsize=1)
def model_lock() -> dict:
    return json.loads(LOCK_PATH.read_text(encoding="utf-8"))


def lock_entry(role: str) -> dict:
    return next(m for m in model_lock()["models"] if m["role"] == role)


def model_path(role: str) -> Path:
    e = lock_entry(role)
    return settings().models_dir / e["hf_repo"].replace("/", "__") / e["revision"]
