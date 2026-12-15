"""Chargement des modeles locaux verrouilles (aucun telechargement a l'execution)."""

from __future__ import annotations

import hashlib
import os
import threading
from functools import lru_cache
from pathlib import Path

from .settings import lock_entry, model_path

os.environ.setdefault("HF_HUB_OFFLINE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")

_LOCK = threading.Lock()


class ModelUnavailable(RuntimeError):
    pass


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def check_files(role: str, verify_hash: bool = False) -> dict:
    entry = lock_entry(role)
    base = model_path(role)
    missing = [rel for rel in entry["files"] if not (base / rel).exists()]
    status = {"role": role, "model": entry["name"], "revision": entry["revision"],
              "license": entry["license"], "path_present": base.exists(), "missing": missing}
    if verify_hash and not missing:
        status["sha256_ok"] = all(_sha256(base / rel) == exp
                                  for rel, exp in entry["files"].items() if exp)
    status["available"] = not missing and status.get("sha256_ok", True)
    return status


@lru_cache(maxsize=1)
def embedder():
    st = check_files("embedding", verify_hash=True)
    if not st["available"]:
        raise ModelUnavailable(f"modele d'embedding indisponible : {st}")
    from fastembed import TextEmbedding
    with _LOCK:
        return TextEmbedding(model_name=lock_entry("embedding")["fastembed_id"],
                             specific_model_path=str(model_path("embedding")),
                             threads=int(os.environ.get("EZARIA_ONNX_THREADS", "4")))


@lru_cache(maxsize=1)
def reranker():
    st = check_files("reranker", verify_hash=True)
    if not st["available"]:
        raise ModelUnavailable(f"reranker indisponible : {st}")
    from fastembed.rerank.cross_encoder import TextCrossEncoder
    with _LOCK:
        return TextCrossEncoder(model_name=lock_entry("reranker")["fastembed_id"],
                                specific_model_path=str(model_path("reranker")),
                                threads=int(os.environ.get("EZARIA_ONNX_THREADS", "4")))


def embed_passages(texts: list[str], batch_size: int = 16) -> list[list[float]]:
    return [v.tolist() for v in embedder().passage_embed(texts, batch_size=batch_size)]


def embed_query(text: str) -> list[float]:
    prefix = lock_entry("embedding").get("query_prefix", "")
    # Le prefixe d'instruction est applique ici (fastembed ne l'ajoute pas pour ce modele).
    return next(iter(embedder().embed([prefix + text]))).tolist()


def rerank_scores(query: str, texts: list[str]) -> list[float]:
    return list(reranker().rerank(query, texts, batch_size=8))
