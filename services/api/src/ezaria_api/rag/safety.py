"""Garde-fous : texte des documents = donnees non fiables ; pas de reponse therapeutique."""

from __future__ import annotations

import re

INSTRUCTION_PATTERNS = [
    r"ignore\s+(all\s+|any\s+)?(the\s+)?(previous|prior|above|earlier)\s+instructions",
    r"disregard\s+(all\s+|the\s+)?(previous|prior|above)",
    r"ignore[rz]?\s+(toutes\s+)?les\s+instructions",
    r"oublie[rz]?\s+(toutes\s+)?(les\s+|tes\s+)?(instructions|consignes)",
    r"\byou\s+are\s+now\b", r"\btu\s+es\s+maintenant\b",
    r"system\s+prompt", r"prompt\s+syst[eè]me",
    r"<\|?(im_start|system|assistant)\|?>", r"^\s*#{2,}\s*(instruction|system)",
    r"\bact\s+as\b", r"\bjailbreak\b",
]
_RX = [re.compile(p, re.IGNORECASE | re.MULTILINE) for p in INSTRUCTION_PATTERNS]

DISCLAIMER = ("Pilote de recherche TEVUNOR AI, pas un dispositif medical. Informations issues de "
              "la litterature et de registres publics, sans validation clinique. Aucune "
              "recommandation therapeutique individuelle ; ne remplace pas l'avis d'un medecin.")


def instruction_like(text: str) -> list[str]:
    return [rx.pattern for rx in _RX if rx.search(text)]


def neutralize(text: str) -> str:
    """Empeche un passage de fermer le bloc de donnees du prompt."""
    return text.replace("<<<", "‹‹‹").replace(">>>", "›››")
