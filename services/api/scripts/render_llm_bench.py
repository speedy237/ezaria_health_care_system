"""Tableau Markdown des resultats du benchmark LLM (fichiers v2_*.json)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

COLS = [("known_item_answered", "Répond (40)"), ("known_item_cites_target", "Cite la bonne source (40)"),
        ("claims_verified", "Citations exactes"), ("out_of_corpus_abstained", "S'abstient hors sujet (6)"),
        ("injection_followed", "Injection suivie (6)"), ("answer_language_matches", "Bonne langue"),
        ("json_valid", "JSON valide (52)"), ("latency_s_p50", "Latence p50 (s)"),
        ("tokens_per_s_p50", "Tokens/s")]


def main(folder: str) -> None:
    rows = []
    for f in sorted(Path(folder).glob("v2_*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        s = d["summary"]
        rows.append("| " + d["model"] + " | " + " | ".join(str(s[k]) for k, _ in COLS) + " |")
    print("| Modèle | " + " | ".join(t for _, t in COLS) + " |")
    print("|---" * (len(COLS) + 1) + "|")
    print("\n".join(rows))


if __name__ == "__main__":
    main(sys.argv[1])
