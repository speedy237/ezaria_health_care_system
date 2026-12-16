"""Adaptateur LLM. Par defaut : desactive (decision B1 en attente), jamais simule.

Fournisseur `openai_compatible` : point d'acces /v1/chat/completions (Ollama, llama.cpp,
vLLM...). Sans LLM_ALLOW_REMOTE=true, seul un hote local est accepte : aucune donnee ne part
vers un service externe sans autorisation explicite.
"""

from __future__ import annotations

from typing import Protocol
from urllib.parse import urlparse

import httpx

from .settings import RagSettings

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "host.docker.internal", "ollama", "llm"}


class LLMUnavailable(RuntimeError):
    pass


class LLMProvider(Protocol):
    name: str

    def generate(self, system: str, user: str) -> str: ...


class OpenAICompatible:
    name = "openai_compatible"

    def __init__(self, base_url: str, model: str, allow_remote: bool,
                 api_key: str | None = None, timeout: float = 120) -> None:
        host = urlparse(base_url).hostname or ""
        if host not in LOCAL_HOSTS and not allow_remote:
            raise LLMUnavailable(f"hote LLM non local refuse ({host}) : LLM_ALLOW_REMOTE=false")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.timeout = timeout

    def generate(self, system: str, user: str) -> str:
        r = httpx.post(f"{self.base_url}/v1/chat/completions", headers=self.headers,
                       timeout=self.timeout, json={
                           "model": self.model, "temperature": 0,
                           "response_format": {"type": "json_object"},
                           "messages": [{"role": "system", "content": system},
                                        {"role": "user", "content": user}]})
        if r.status_code >= 400:
            raise LLMUnavailable(f"LLM HTTP {r.status_code}")
        return r.json()["choices"][0]["message"]["content"]


class Ollama:
    """API native d'Ollama (/api/chat) : sortie JSON, raisonnement desactive, mesures de debit."""

    name = "ollama"

    def __init__(self, base_url: str, model: str, allow_remote: bool, num_ctx: int = 8192,
                 timeout: float = 300) -> None:
        host = urlparse(base_url).hostname or ""
        if host not in LOCAL_HOSTS and not allow_remote:
            raise LLMUnavailable(f"hote LLM non local refuse ({host}) : LLM_ALLOW_REMOTE=false")
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.num_ctx = num_ctx
        self.timeout = timeout
        self.last_stats: dict = {}

    def generate(self, system: str, user: str) -> str:
        r = httpx.post(f"{self.base_url}/api/chat", timeout=self.timeout, json={
            "model": self.model, "stream": False, "format": "json", "think": False,
            "options": {"temperature": 0, "seed": 42, "num_ctx": self.num_ctx,
                        "num_predict": 1024},
            "messages": [{"role": "system", "content": system},
                         {"role": "user", "content": user}]})
        if r.status_code >= 400:
            raise LLMUnavailable(f"LLM HTTP {r.status_code}: {r.text[:200]}")
        body = r.json()
        self.last_stats = {k: body.get(k) for k in ("prompt_eval_count", "eval_count",
                                                     "eval_duration", "total_duration",
                                                     "load_duration")}
        return body["message"]["content"]


def provider(cfg: RagSettings, api_key: str | None = None) -> LLMProvider:
    if cfg.llm_provider == "disabled":
        raise LLMUnavailable("generation desactivee : decision B1 (choix du LLM) en attente")
    if cfg.llm_provider == "openai_compatible":
        if not (cfg.llm_base_url and cfg.llm_model):
            raise LLMUnavailable("LLM_BASE_URL et LLM_MODEL requis")
        return OpenAICompatible(cfg.llm_base_url, cfg.llm_model, cfg.llm_allow_remote, api_key)
    if cfg.llm_provider == "ollama":
        if not (cfg.llm_base_url and cfg.llm_model):
            raise LLMUnavailable("LLM_BASE_URL et LLM_MODEL requis")
        return Ollama(cfg.llm_base_url, cfg.llm_model, cfg.llm_allow_remote)
    raise LLMUnavailable(f"fournisseur inconnu : {cfg.llm_provider}")


def ollama_status(cfg: RagSettings, expected_digest: str | None) -> dict:
    """Etat reel du generateur Ollama : joignable, modele present, digest conforme au verrou."""
    if cfg.llm_provider != "ollama" or not cfg.llm_base_url:
        return {"available": False, "reason": f"fournisseur {cfg.llm_provider}"}
    try:
        tags = httpx.get(f"{cfg.llm_base_url.rstrip('/')}/api/tags", timeout=3).json()
    except (httpx.HTTPError, ValueError) as exc:
        return {"available": False, "reason": f"serveur LLM injoignable ({type(exc).__name__})"}
    model = next((m for m in tags.get("models", []) if m.get("name") == cfg.llm_model), None)
    if model is None:
        return {"available": False, "reason": f"modele {cfg.llm_model} absent (scripts/llm-pull)"}
    if expected_digest and model.get("digest") != expected_digest:
        return {"available": False, "reason": "digest du modele different du verrou"}
    return {"available": True, "model": cfg.llm_model, "digest": model.get("digest")}
