"""Recette vocale (lot 06) : WER, langue detectee et latence sur l'audio synthetique SAPI.

Usage : uv run python scripts/eval_voice.py --url http://127.0.0.1:8010 \
            --audio ../../artifacts/voice-fixtures --out ../../docs/evaluation/lot06/voice_eval.json
Ou, avec --inprocess, appelle l'application directement (EZARIA_ASR_DIR doit pointer le modele).
Les resultats sont mesures, rien n'est estime. Audio synthetique, pas de voix humaine : le WER
obtenu ne prejuge pas des performances sur une vraie dictee (accents, bruit, vocabulaire).
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import time
import unicodedata
from datetime import UTC, datetime
from pathlib import Path

import httpx

PHRASES = Path(__file__).resolve().parents[1] / "fixtures" / "phrases.json"


def words(text: str) -> list[str]:
    t = unicodedata.normalize("NFC", text).casefold().replace("’", "'")
    t = re.sub(r"[^\w' -]", " ", t)
    t = t.replace("'", " ").replace("-", " ")
    return t.split()


def wer(ref: str, hyp: str) -> tuple[int, int]:
    r, h = words(ref), words(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)], len(r)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8010")
    ap.add_argument("--audio", type=Path, required=True)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--inprocess", action="store_true")
    a = ap.parse_args()
    if a.inprocess:
        from fastapi.testclient import TestClient

        from ezaria_voice.app import app
        client = TestClient(app)
        base = ""
    else:
        client = httpx.Client(timeout=300)
        base = a.url.rstrip("/")
    phrases = json.loads(PHRASES.read_text(encoding="utf-8"))["phrases"]
    rows, errs, total = [], 0, 0
    for p in phrases:
        audio = (a.audio / f"{p['id']}.wav").read_bytes()
        for mode in ("auto", p["lang"]):
            t0 = time.perf_counter()
            r = client.post(f"{base}/transcribe", params={"language": mode}, content=audio,
                            headers={"Content-Type": "audio/wav"})
            wall = time.perf_counter() - t0
            r.raise_for_status()
            body = r.json()
            e, n = wer(p["text"], body["text"])
            if mode == "auto":
                errs, total = errs + e, total + n
            rows.append({"id": p["id"], "language_mode": mode, "reference": p["text"],
                         "hypothesis": body["text"], "word_errors": e, "words": n,
                         "detected_language": body["language"],
                         "language_ok": body["language"] == p["lang"],
                         "duration_s": body["duration_s"], "processing_s": body["processing_s"],
                         "wall_s": round(wall, 2)})
            print(f"{p['id']} [{mode}] wer={e}/{n} lang={body['language']} "
                  f"{body['processing_s']}s : {body['text']}", flush=True)
    auto = [r for r in rows if r["language_mode"] == "auto"]
    by_lang = {}
    for lang in ("fr", "en"):
        sub = [r for r in auto if r["id"].startswith(lang)]
        by_lang[lang] = {"wer": round(sum(r["word_errors"] for r in sub) /
                                      max(1, sum(r["words"] for r in sub)), 4),
                         "language_detected_ok": sum(r["language_ok"] for r in sub),
                         "n": len(sub)}
    summary = {"generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
               "audio": "synthese vocale Windows SAPI (Hortense fr-FR, Zira en-US), 16 kHz mono",
               "wer_auto_language": round(errs / max(1, total), 4), "by_language": by_lang,
               "processing_s_median": statistics.median(r["processing_s"] for r in rows),
               "processing_s_max": max(r["processing_s"] for r in rows),
               "real_time_factor_median": round(statistics.median(
                   r["processing_s"] / r["duration_s"] for r in rows), 3),
               "limits": "voix de synthese, pas de voix humaine ni de bruit ; non valide "
                         "cliniquement ; transcription toujours a confirmer",
               "rows": rows}
    print(json.dumps({k: v for k, v in summary.items() if k != "rows"}, indent=2,
                     ensure_ascii=False))
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n",
                         encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
