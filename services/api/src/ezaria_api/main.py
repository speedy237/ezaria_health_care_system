"""EZARIA API (lot 02) : sante des services et inventaire des donnees.

Pilote de recherche, pas un dispositif medical. Authentification/RBAC : lot 04 (Keycloak).
En attendant, l'API n'est publiee que sur 127.0.0.1 et n'expose aucune donnee individuelle.
"""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Any, Literal

import httpx
import psycopg
from fastapi import Depends, FastAPI, HTTPException, Response
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from . import __version__
from .clinical.auth import Principal, require_roles
from .clinical.routes import router as clinical_router
from .ext import features
from .ext.gateway import router as gateway_router
from .ext.graph import router as graph_router
from .ext.monitoring import router as monitoring_router
from .ext.voice import router as voice_router
from .imaging import router as imaging_router
from .rag.retrieval import Filters

PILOT_STATUS = os.environ.get("EZARIA_PILOT_STATUS", "research-pilot-not-a-medical-device")
log = logging.getLogger("ezaria.api")


def _warmup() -> None:
    """Charge l'encodeur et le reclasseur ONNX une fois au demarrage (lot 07) : sans cela la
    premiere recherche apres redemarrage depassait 60 s. Echec non bloquant, juste journalise."""
    try:
        from .rag.models import embed_query, rerank_scores

        embed_query("warmup")
        rerank_scores("warmup", ["warmup passage"])
        log.info("modeles RAG prechauffes")
    except Exception as exc:  # noqa: BLE001 - le service reste utilisable, la recherche dira 503
        log.warning("prechauffage RAG impossible : %s", type(exc).__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if os.environ.get("EZARIA_WARMUP", "0") == "1":
        threading.Thread(target=_warmup, name="rag-warmup", daemon=True).start()
    yield


app = FastAPI(
    lifespan=lifespan,
    title="EZARIA Healthcare System API",
    version=__version__,
    description="TEVUNOR AI - pilote de recherche. Pas un dispositif medical. "
                "Donnees publiques autorisees et patients synthetiques uniquement.",
)
app.include_router(clinical_router)
app.include_router(imaging_router)
for _r in (gateway_router, monitoring_router, graph_router, voice_router):
    app.include_router(_r)   # chaque routeur verifie son interrupteur (EZARIA_FEATURES)
# Corpus scientifique : cliniciens et chercheurs ; l'administrateur n'y accede pas par defaut.
corpus_reader = require_roles("clinician", "researcher")
any_role = require_roles("clinician", "researcher", "admin")


def database_url() -> str:
    if os.environ.get("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    return (f"postgresql://{os.environ.get('POSTGRES_USER', 'ezaria')}:"
            f"{os.environ['POSTGRES_PASSWORD']}@{os.environ.get('POSTGRES_HOST', 'postgres')}:"
            f"{os.environ.get('POSTGRES_PORT', '5432')}/{os.environ.get('POSTGRES_DB', 'ezaria')}")


def qdrant_url() -> str:
    return os.environ.get("QDRANT_URL", "http://qdrant:6333")


@contextmanager
def db() -> Iterator[psycopg.Connection]:
    with psycopg.connect(database_url(), row_factory=dict_row, connect_timeout=3) as conn:
        yield conn


@app.get("/health/live")
def live() -> dict[str, str]:
    return {"status": "live", "version": __version__}


@app.get("/health/ready")
def ready(response: Response) -> dict[str, Any]:
    checks: dict[str, Any] = {}
    try:
        with db() as conn:
            row = conn.execute("SELECT max(version) AS v FROM schema_migrations").fetchone()
        checks["postgres"] = {"status": "ok", "schema": row["v"]}
    except Exception as exc:  # noqa: BLE001 - rapporte l'etat reel du service
        checks["postgres"] = {"status": "error", "error": type(exc).__name__}
    try:
        headers = {}
        if os.environ.get("QDRANT_API_KEY"):
            headers["api-key"] = os.environ["QDRANT_API_KEY"]
        r = httpx.get(f"{qdrant_url()}/readyz", timeout=3, headers=headers)
        checks["qdrant"] = {"status": "ok" if r.status_code == 200 else "error",
                            "http": r.status_code}
    except httpx.HTTPError as exc:
        checks["qdrant"] = {"status": "error", "error": type(exc).__name__}
    ok = all(c["status"] == "ok" for c in checks.values())
    response.status_code = 200 if ok else 503
    return {"status": "ready" if ok else "not_ready", "checks": checks}


def _generation_status(cfg) -> str:
    from .rag.llm import ollama_status
    from .rag.settings import lock_entry

    if cfg.llm_provider == "disabled":
        return "unavailable (LLM desactive par configuration)"
    if cfg.llm_provider == "ollama":
        st = ollama_status(cfg, lock_entry("generator").get("ollama_digest"))
        if not st["available"]:
            return f"unavailable ({st['reason']})"
        return (f"experimental ({cfg.llm_model}, local ; affirmations verifiees par citation "
                "exacte ; non valide cliniquement)")
    return f"experimental ({cfg.llm_provider})"


def rag_capabilities() -> dict[str, str]:
    """Etat reel : modeles presents sur disque, collection Qdrant peuplee, LLM configure."""
    from .rag import models as rag_models
    from .rag.qdrant import Qdrant, QdrantError
    from .rag.settings import settings as rag_settings

    cfg = rag_settings()
    emb = rag_models.check_files("embedding")["available"]
    rr = rag_models.check_files("reranker")["available"]
    try:
        info = Qdrant(timeout=3).collection_info(cfg.collection)
        points = (info or {}).get("points_count") or 0
    except (QdrantError, httpx.HTTPError):
        points = 0
    dense_ok = emb and points > 0
    return {
        "rag_lexical_search": "operational-research",
        "rag_dense_search": "operational-research" if dense_ok else
        "unavailable (modele d'embedding ou index Qdrant absent)",
        "rag_reranking": "operational-research" if rr else "unavailable (reranker absent)",
        "rag_citations": "operational-research (identifiant + offsets verifies)",
        "rag_abstention": "experimental (seuil reranker non valide cliniquement)"
        if rr else "unavailable (reranker absent)",
        "rag_generation": _generation_status(cfg),
    }


def clinical_capabilities() -> dict[str, str]:
    from .clinical import fhir

    try:
        httpx.get(f"{fhir.base_url()}/metadata", timeout=3).raise_for_status()
        fhir_ok = "operational-research (HAPI FHIR R4, patients synthetiques)"
    except httpx.HTTPError as exc:
        fhir_ok = f"unavailable (serveur FHIR injoignable : {type(exc).__name__})"
    jwks = os.environ.get("OIDC_JWKS_URL",
                          "http://keycloak:8080/realms/ezaria/protocol/openid-connect/certs")
    try:
        httpx.get(jwks, timeout=3).raise_for_status()
        auth = "operational-research (OIDC Keycloak, RBAC par patient, audit)"
    except httpx.HTTPError as exc:
        auth = f"unavailable (fournisseur d'identite injoignable : {type(exc).__name__})"
    return {"fhir_records": fhir_ok, "authentication": auth,
            "trial_matching": "experimental (recoupement lexical ; aucune eligibilite calculee)"}


def imaging_capabilities() -> dict[str, str]:
    """Orthanc (profil imaging) sonde en direct ; la segmentation tourne hors ligne (lot 05)."""
    url = os.environ.get("ORTHANC_URL", "http://orthanc:8042")
    pw = os.environ.get("ORTHANC_PASSWORD", "")
    try:
        r = httpx.get(f"{url}/system", auth=("ezaria", pw), timeout=2)
        r.raise_for_status()
        server = f"operational-research (Orthanc {r.json().get('Version', '?')}, DICOMweb, OHIF)"
    except (httpx.HTTPError, ValueError) as exc:
        server = f"unavailable (Orthanc injoignable : {type(exc).__name__} ; profil imaging)"
    return {"imaging_server": server,
            "imaging": "experimental (segmentation pulmonaire sur radiographie, jeu NLM "
                       "Montgomery, evaluation hors ligne ; aucun diagnostic)"}


def extension_capabilities() -> dict[str, str]:
    """Lot 06 : etat reel de chaque extension (interrupteur + dependance sondee)."""
    on = features.enabled()
    out: dict[str, str] = {}
    out["ext_gateway"] = ("experimental (laboratoire fictif -> FHIR, controles + journal)"
                          if "gateway" in on else "disabled")
    out["ext_monitoring"] = ("experimental (constantes synthetiques rejouees, evenements "
                             "simules, seuils non valides)" if "monitoring" in on else "disabled")
    if "graph" in on:
        try:
            with db() as conn:
                n = conn.execute("SELECT count(*) AS n FROM kg_edges").fetchone()["n"]
            out["ext_graph"] = (f"experimental ({n} relations sourcees, MeSH NLM + essais)" if n
                                else "unavailable (graphe vide : ezaria-worker graph-build)")
        except psycopg.Error as exc:
            out["ext_graph"] = f"unavailable ({type(exc).__name__})"
    else:
        out["ext_graph"] = "disabled"
    if "voice" in on:
        try:
            r = httpx.get(f"{os.environ.get('VOICE_URL', 'http://voice:8010')}/health/ready",
                          timeout=5)
            out["ext_voice"] = ("experimental (Whisper small local, transcription a confirmer)"
                                if r.status_code == 200 else
                                "unavailable (modele Whisper absent)")
        except httpx.HTTPError as exc:
            out["ext_voice"] = f"unavailable (service vocal injoignable : {type(exc).__name__})"
    else:
        out["ext_voice"] = "disabled"
    return out


@app.get("/api/v1/features")
def get_features() -> dict[str, Any]:
    """Interrupteurs actifs, sans sonde (lu par l'interface pour afficher ou non une entree)."""
    return {"features": sorted(features.enabled())}


@app.get("/api/v1/status")
def status() -> dict[str, Any]:
    """Statut reel des capacites. Rien n'est annonce operationnel sans implementation."""
    return {
        "pilot_status": PILOT_STATUS,
        "version": __version__,
        "capabilities": {
            "data_inventory": "operational-research",
            "lexical_index": "operational-research",
            **rag_capabilities(),
            **clinical_capabilities(),
            **imaging_capabilities(),
            **extension_capabilities(),
        },
        "features": sorted(features.enabled()),
    }


class SearchRequest(BaseModel):
    query: str = Field(min_length=2, max_length=1000)
    mode: Literal["lexical", "dense", "hybrid"] = "hybrid"
    rerank: bool = True
    k: int = Field(default=10, ge=1, le=50)
    filters: Filters = Filters()


class AskRequest(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    k: int = Field(default=5, ge=1, le=20)
    filters: Filters = Filters()


def _rag_error(exc: Exception) -> HTTPException:
    return HTTPException(status_code=503, detail={"status": "unavailable", "reason": str(exc)})


@app.post("/api/v1/search")
def rag_search(req: SearchRequest, _: Principal = Depends(corpus_reader)) -> dict[str, Any]:
    from .rag.citations import build
    from .rag.models import ModelUnavailable
    from .rag.qdrant import QdrantError
    from .rag.retrieval import search
    from .rag.store import chunks_by_id, parent_meta

    try:
        with db() as conn:
            hits = search(conn, req.query, req.mode, req.filters, req.k, req.rerank)
            chunks = chunks_by_id(conn, [h.chunk_id for h in hits])
            meta = parent_meta(conn, {(h.parent_type, h.parent_id) for h in hits})
            results = [{"rank": i, "score": round(h.score, 6),
                        "rerank_score": None if h.rerank is None else round(h.rerank, 4),
                        "ranks": h.ranks,
                        "citation": build(conn, chunks[h.chunk_id],
                                          meta[(h.parent_type, h.parent_id)])}
                       for i, h in enumerate(hits, 1)]
    except (ModelUnavailable, QdrantError, httpx.HTTPError) as exc:
        raise _rag_error(exc) from exc
    return {"query": req.query, "mode": req.mode, "rerank": req.rerank,
            "pilot_status": PILOT_STATUS, "results": results}


@app.post("/api/v1/ask")
def rag_ask(req: AskRequest, _: Principal = Depends(corpus_reader)) -> dict[str, Any]:
    from .rag.answer import ask
    from .rag.llm import LLMUnavailable
    from .rag.models import ModelUnavailable
    from .rag.qdrant import QdrantError

    try:
        with db() as conn:
            return {"pilot_status": PILOT_STATUS, **ask(conn, req.question, req.filters, req.k)}
    except (ModelUnavailable, QdrantError, httpx.HTTPError, LLMUnavailable) as exc:
        raise _rag_error(exc) from exc


@app.get("/api/v1/inventory")
def get_inventory(_: Principal = Depends(any_role)) -> dict[str, Any]:
    from .inventory_sql import fetch_inventory

    with db() as conn:
        return fetch_inventory(conn)
