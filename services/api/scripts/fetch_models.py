"""Telecharge les modeles verrouilles dans models.lock.json (revision epinglee, sha256 verifie).

Usage : uv run python scripts/fetch_models.py --dest ../../artifacts/models
Reprise : un fichier deja present avec le bon sha256 n'est pas retelecharge.
Aucun jeton n'est requis ni lu (depots publics).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from huggingface_hub import hf_hub_download

LOCK = Path(__file__).resolve().parents[1] / "models" / "models.lock.json"


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def model_dir(dest: Path, entry: dict) -> Path:
    return dest / entry["hf_repo"].replace("/", "__") / entry["revision"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dest", type=Path, required=True)
    ap.add_argument("--role", choices=["embedding", "reranker", "asr"])
    args = ap.parse_args()
    lock = json.loads(LOCK.read_text(encoding="utf-8"))
    ok = True
    for entry in lock["models"]:
        if args.role and entry["role"] != args.role:
            continue
        if "hf_repo" not in entry:   # LLM Ollama (lot 04) : telecharge par scripts/llm-pull.ps1
            continue
        target = model_dir(args.dest, entry)
        for rel, expected in entry["files"].items():
            path = target / rel
            if not (path.exists() and (expected is None or sha256(path) == expected)):
                print(f"[fetch] {entry['hf_repo']}@{entry['revision'][:8]} {rel}", flush=True)
                hf_hub_download(entry["hf_repo"], rel, revision=entry["revision"],
                                local_dir=target)
            if expected is not None:
                got = sha256(path)
                status = "OK" if got == expected else f"MISMATCH {got}"
                ok &= got == expected
                print(f"[sha256] {rel} {status}", flush=True)
        (target / "MODEL_LOCK.json").write_text(json.dumps(entry, indent=2), encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
