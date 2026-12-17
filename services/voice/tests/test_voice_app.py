"""Controles d'entree du service vocal (sans modele) et transcription reelle si le modele est la."""

from __future__ import annotations

import io
import math
import os
import struct
import wave
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from ezaria_voice.app import app

client = TestClient(app)
ROOT = Path(__file__).resolve().parents[3]
FIXTURES = ROOT / "artifacts" / "voice-fixtures"


def tone_wav(seconds: float) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(b"".join(struct.pack("<h", int(3000 * math.sin(i / 8)))
                               for i in range(int(16000 * seconds))))
    return buf.getvalue()


def test_rejects_unknown_media_type() -> None:
    r = client.post("/transcribe", content=b"abc", headers={"Content-Type": "text/plain"})
    assert r.status_code == 415


def test_rejects_empty_and_oversized() -> None:
    assert client.post("/transcribe", content=b"",
                       headers={"Content-Type": "audio/wav"}).status_code == 400
    big = b"\0" * (10 * 1024 * 1024 + 1)
    assert client.post("/transcribe", content=big,
                       headers={"Content-Type": "audio/wav"}).status_code == 413


def test_rejects_unreadable_audio() -> None:
    r = client.post("/transcribe", content=b"RIFF....not audio",
                    headers={"Content-Type": "audio/wav"})
    assert r.status_code == 422


def test_rejects_too_long_and_too_short() -> None:
    assert client.post("/transcribe", content=tone_wav(61),
                       headers={"Content-Type": "audio/wav"}).status_code == 413
    assert client.post("/transcribe", content=tone_wav(0.1),
                       headers={"Content-Type": "audio/wav"}).status_code == 422


def test_language_parameter_is_restricted() -> None:
    r = client.post("/transcribe?language=de", content=tone_wav(1),
                    headers={"Content-Type": "audio/wav"})
    assert r.status_code == 422


@pytest.mark.skipif(not (Path(os.environ.get("EZARIA_ASR_DIR", "/nonexistent")) / "model.bin")
                    .exists() or not FIXTURES.exists(),
                    reason="modele Whisper (EZARIA_ASR_DIR) ou audio de recette absent")
def test_real_transcription_fr() -> None:
    r = client.post("/transcribe?language=auto", content=(FIXTURES / "fr-01.wav").read_bytes(),
                    headers={"Content-Type": "audio/wav"})
    assert r.status_code == 200
    body = r.json()
    assert body["language"] == "fr"
    assert "aromatase" in body["text"].lower()
    assert body["model"]["repo"] == "Systran/faster-whisper-small"
