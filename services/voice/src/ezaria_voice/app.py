"""Service de transcription vocale local (lot 06, extension P1, EXPERIMENTAL).

Whisper small (conversion CTranslate2) execute sur CPU en int8, modele lu en lecture seule depuis
un dossier verrouille (revision et sha256 dans models.lock.json), sans acces reseau. L'audio
n'est jamais ecrit sur disque ni journalise. Le texte rendu est un BROUILLON : l'interface exige
une confirmation humaine avant tout usage. Service interne (aucun port publie) : seule l'API,
qui applique authentification et controle des roles, l'appelle.
"""

from __future__ import annotations

import io
import json
import logging
import os
import threading
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request

from . import __version__

log = logging.getLogger("ezaria.voice")
MAX_BYTES = 10 * 1024 * 1024
MAX_SECONDS = 60.0
SAMPLE_RATE = 16000
ACCEPTED = {"audio/wav", "audio/x-wav", "audio/wave", "audio/webm", "audio/ogg", "audio/mpeg",
            "audio/mp4"}



def _warm() -> None:
    try:
        model()
        log.info("modele Whisper charge")
    except Exception as exc:  # noqa: BLE001 - /health/ready rapportera l'etat reel
        log.warning("chargement Whisper impossible : %s", type(exc).__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    if os.environ.get("EZARIA_ASR_WARMUP", "1") == "1":
        threading.Thread(target=_warm, daemon=True).start()
    yield


app = FastAPI(title="EZARIA voice", version=__version__, lifespan=lifespan)
_lock = threading.Lock()   # un decodage a la fois : memoire bornee, latence previsible


def model_dir() -> Path:
    return Path(os.environ.get("EZARIA_ASR_DIR", "/models/asr"))


@lru_cache(maxsize=1)
def lock_entry() -> dict[str, Any]:
    p = model_dir() / "MODEL_LOCK.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


@lru_cache(maxsize=1)
def model():
    from faster_whisper import WhisperModel

    d = model_dir()
    if not (d / "model.bin").exists():
        raise FileNotFoundError(f"modele Whisper absent ({d}) : fetch_models.py --role asr")
    return WhisperModel(str(d), device="cpu", compute_type="int8",
                        cpu_threads=int(os.environ.get("EZARIA_ASR_THREADS", "4")),
                        local_files_only=True)


# Sondes sur la boucle d'evenements (pas le pool de threads) : elles repondent meme pendant
# un decodage qui sature le CPU.
@app.get("/health/live")
async def live() -> dict[str, str]:
    return {"status": "live", "version": __version__}


@app.get("/health/ready")
async def ready() -> dict[str, Any]:
    ok = (model_dir() / "model.bin").exists()
    if not ok:
        raise HTTPException(503, {"status": "unavailable", "reason": "modele Whisper absent"})
    entry = lock_entry()
    return {"status": "ready", "model": entry.get("hf_repo"), "revision": entry.get("revision"),
            "loaded": model.cache_info().currsize == 1}


@app.post("/transcribe")
async def transcribe(request: Request,
                     language: str = Query("auto", pattern="^(auto|fr|en)$")) -> dict[str, Any]:
    ctype = request.headers.get("content-type", "").split(";")[0].strip().lower()
    if ctype not in ACCEPTED:
        raise HTTPException(415, f"type audio non accepte : {ctype or 'absent'}")
    raw = await request.body()
    if not raw:
        raise HTTPException(400, "audio vide")
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, "audio trop volumineux (10 Mo maximum)")
    from faster_whisper.audio import decode_audio

    try:
        audio = decode_audio(io.BytesIO(raw), sampling_rate=SAMPLE_RATE)
    except Exception as exc:
        raise HTTPException(422, "audio illisible") from exc
    duration = len(audio) / SAMPLE_RATE
    if duration > MAX_SECONDS:
        raise HTTPException(413, f"audio trop long ({duration:.0f} s, 60 s maximum)")
    if duration < 0.3:
        raise HTTPException(422, "audio trop court")
    try:
        m = model()
    except FileNotFoundError as exc:
        raise HTTPException(503, {"status": "unavailable", "reason": str(exc)}) from exc
    t0 = time.perf_counter()
    with _lock:
        segments, info = m.transcribe(audio, language=None if language == "auto" else language,
                                      beam_size=5, vad_filter=True, condition_on_previous_text=False)
        segs = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(),
                 "avg_logprob": round(s.avg_logprob, 3),
                 "no_speech_prob": round(s.no_speech_prob, 3)} for s in segments]
    elapsed = time.perf_counter() - t0
    text = " ".join(s["text"] for s in segs).strip()
    entry = lock_entry()
    return {"text": text, "language": info.language,
            "language_probability": round(info.language_probability, 3),
            "duration_s": round(duration, 2), "processing_s": round(elapsed, 2),
            "segments": segs, "model": {"repo": entry.get("hf_repo"),
                                        "revision": entry.get("revision"),
                                        "runtime": "faster-whisper 1.2.1 CPU int8"}}
