"""Mode vocal FR/EN (lot 06, EXPERIMENTAL) : transcription locale + confirmation obligatoire.

L'API authentifie, limite et journalise (taille et duree, jamais l'audio ni le texte), puis
relaie au service interne `voice` (Whisper local). Le texte rendu est un brouillon : il n'est
envoye a l'assistant qu'apres confirmation explicite de l'utilisateur dans l'interface, et la
confirmation est elle-meme auditee (texte modifie ou non, sans contenu).
"""

from __future__ import annotations

import os
import secrets
from typing import Any

import httpx
import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from ..clinical.access import audit
from ..clinical.auth import Principal, require_roles
from ..clinical.routes import db
from .features import require

router = APIRouter(prefix="/api/v1/voice", dependencies=[Depends(require("voice"))])
speaker = require_roles("clinician", "researcher")
MAX_BYTES = 10 * 1024 * 1024
NOTICE = ("Transcription automatique locale (Whisper), experimentale : relisez et corrigez "
          "avant d'envoyer. Ne dictez aucune donnee de patient reel.")


def voice_url() -> str:
    return os.environ.get("VOICE_URL", "http://voice:8010")


@router.post("/transcribe")
async def transcribe(request: Request,
                     language: str = Query("auto", pattern="^(auto|fr|en)$"),
                     p: Principal = Depends(speaker),
                     conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    ctype = request.headers.get("content-type", "")
    if not ctype.startswith("audio/"):
        raise HTTPException(415, "contenu audio attendu")
    raw = await request.body()
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "audio trop volumineux (10 Mo maximum)")
    try:
        async with httpx.AsyncClient(timeout=120) as client:
            r = await client.post(f"{voice_url()}/transcribe", params={"language": language},
                                  content=raw, headers={"Content-Type": ctype})
    except httpx.HTTPError as exc:
        raise HTTPException(503, {"status": "unavailable",
                                  "reason": f"service vocal injoignable ({type(exc).__name__})"}
                            ) from exc
    if r.status_code != 200:
        detail = r.json().get("detail") if r.headers.get("content-type", "").startswith(
            "application/json") else r.text[:200]
        raise HTTPException(r.status_code if r.status_code < 500 else 503, detail)
    body = r.json()
    transcript_id = secrets.token_urlsafe(12)
    await run_in_threadpool(audit, conn, p.username, "voice.transcribe", None, bytes=len(raw),
          duration_s=body.get("duration_s"), language=body.get("language"),
          transcript_id=transcript_id)
    return {"status": "draft_requires_confirmation", "transcript_id": transcript_id,
            "notice": NOTICE, **body}


class Confirmation(BaseModel):
    transcript_id: str = Field(min_length=8, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    edited: bool


@router.post("/confirm")
def confirm(c: Confirmation, p: Principal = Depends(speaker),
            conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    audit(conn, p.username, "voice.confirm", None, transcript_id=c.transcript_id,
          edited=c.edited)
    return {"status": "confirmed", "transcript_id": c.transcript_id}
