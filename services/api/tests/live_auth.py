"""Jetons reels Keycloak pour les tests live (client ezaria-dev-cli, comptes fictifs).

Le mot de passe de demonstration est lu dans EZARIA_DEMO_PASSWORD ou, a defaut, dans le .env
local (jamais affiche)."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

import httpx

KC = os.environ.get("EZARIA_KEYCLOAK_URL", "http://127.0.0.1:8180")


def _demo_password() -> str:
    if os.environ.get("EZARIA_DEMO_PASSWORD"):
        return os.environ["EZARIA_DEMO_PASSWORD"]
    env = Path(__file__).resolve().parents[3] / ".env"
    for line in env.read_text("utf-8").splitlines():
        if line.startswith("EZARIA_DEMO_PASSWORD="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError("EZARIA_DEMO_PASSWORD introuvable")


@lru_cache(maxsize=8)
def token(username: str) -> str:
    r = httpx.post(f"{KC}/realms/ezaria/protocol/openid-connect/token", timeout=20, data={
        "grant_type": "password", "client_id": "ezaria-dev-cli", "username": username,
        "password": _demo_password(), "scope": "openid"})
    r.raise_for_status()
    return r.json()["access_token"]


def headers(username: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token(username)}"}


def _env_value(key: str) -> str:
    if os.environ.get(key):
        return os.environ[key]
    env = Path(__file__).resolve().parents[3] / ".env"
    for line in env.read_text("utf-8").splitlines():
        if line.startswith(f"{key}="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError(f"{key} introuvable")


@lru_cache(maxsize=1)
def lab_token() -> str:
    """Compte de service du laboratoire fictif (client_credentials, lot 06)."""
    r = httpx.post(f"{KC}/realms/ezaria/protocol/openid-connect/token", timeout=20, data={
        "grant_type": "client_credentials", "client_id": "ezaria-lab-sim",
        "client_secret": _env_value("LAB_GATEWAY_CLIENT_SECRET")})
    r.raise_for_status()
    return r.json()["access_token"]
