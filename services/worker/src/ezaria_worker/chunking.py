"""Decoupage en chunks avec offsets exacts dans le texte source (verification de citations)."""

from __future__ import annotations

import re
from dataclasses import dataclass

_SENT_END = re.compile(r"(?<=[.!?])\s+|\n\n+")


@dataclass(frozen=True)
class Chunk:
    seq: int
    start: int
    end: int
    text: str


def chunk_text(text: str, max_chars: int = 1200, overlap: int = 200) -> list[Chunk]:
    """Fenetres <= max_chars coupees de preference en fin de phrase, avec recouvrement.

    Invariant : text[c.start:c.end] == c.text pour chaque chunk.
    """
    if not text or not text.strip():
        return []
    if overlap >= max_chars:
        raise ValueError("overlap doit etre < max_chars")
    n = len(text)
    bounds = sorted({m.end() for m in _SENT_END.finditer(text)} | {n})
    chunks: list[Chunk] = []
    start = 0
    while start < n:
        while start < n and text[start].isspace():
            start += 1
        if start >= n:
            break
        limit = start + max_chars
        candidates = [b for b in bounds if start < b <= limit]
        end = max(candidates) if candidates else min(limit, n)
        # Pas de chunk vide de sens : au moins 1/3 de la fenetre si on coupe en phrase.
        if candidates and end - start < max_chars // 3 and limit < n:
            end = min(limit, n)
        stripped_end = end
        while stripped_end > start and text[stripped_end - 1].isspace():
            stripped_end -= 1
        chunks.append(Chunk(len(chunks), start, stripped_end, text[start:stripped_end]))
        if end >= n:
            break
        nxt = end - overlap
        # Reprise sur une frontiere de phrase si possible, et progression stricte.
        back = [b for b in bounds if nxt <= b < end]
        nxt = min(back) if back else nxt
        start = max(nxt, start + 1)
    return chunks
