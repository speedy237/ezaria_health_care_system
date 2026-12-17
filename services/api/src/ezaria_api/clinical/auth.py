"""Authentification OIDC (Keycloak) : verification des jetons d'acces et roles du realm."""

from __future__ import annotations

import os
from dataclasses import dataclass
from functools import lru_cache

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

# lab_feed : compte de service du laboratoire fictif (lot 06), limite a la gateway.
ROLES = ("clinician", "researcher", "admin", "lab_feed")
_bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Principal:
    username: str
    roles: frozenset[str]

    def has(self, *roles: str) -> bool:
        return bool(self.roles & set(roles))


@lru_cache(maxsize=1)
def _jwks() -> jwt.PyJWKClient:
    url = os.environ.get("OIDC_JWKS_URL",
                         "http://keycloak:8080/realms/ezaria/protocol/openid-connect/certs")
    return jwt.PyJWKClient(url, cache_keys=True, lifespan=600, timeout=5)


def verify_token(token: str) -> Principal:
    issuer = os.environ.get("OIDC_ISSUER", "http://localhost:8180/realms/ezaria")
    audience = os.environ.get("OIDC_AUDIENCE", "ezaria-api")
    try:
        key = _jwks().get_signing_key_from_jwt(token)
        claims = jwt.decode(token, key.key, algorithms=["RS256"], audience=audience,
                            issuer=issuer, options={"require": ["exp", "iat", "iss", "aud"]},
                            leeway=10)
    except jwt.PyJWKClientConnectionError as exc:
        raise HTTPException(503, "fournisseur d'identite injoignable") from exc
    except jwt.PyJWTError as exc:
        raise HTTPException(401, "jeton invalide ou expire",
                            headers={"WWW-Authenticate": "Bearer"}) from exc
    username = claims.get("preferred_username")
    if not username:
        raise HTTPException(401, "jeton sans identifiant utilisateur")
    roles = frozenset(r for r in (claims.get("realm_access") or {}).get("roles", []) if r in ROLES)
    return Principal(username=username, roles=roles)


def current_principal(
        cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> Principal:
    if cred is None or cred.scheme.lower() != "bearer":
        raise HTTPException(401, "authentification requise", headers={"WWW-Authenticate": "Bearer"})
    return verify_token(cred.credentials)


def require_roles(*roles: str):
    def dep(p: Principal = Depends(current_principal)) -> Principal:
        if not p.has(*roles):
            raise HTTPException(403, "role insuffisant pour cette ressource")
        return p
    return dep
