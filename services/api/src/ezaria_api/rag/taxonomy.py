"""Categories de preuve derivees des types de publication declares (jamais inventees)."""

from __future__ import annotations

CATEGORIES = ("guideline", "systematic_review", "review", "trial_publication", "study",
              "case_report", "preprint", "retraction", "registered_trial")

_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("retraction", ("retraction of publication", "retraction notice", "retracted publication")),
    ("preprint", ("preprint",)),
    ("guideline", ("practice guideline", "guideline", "consensus development conference")),
    ("systematic_review", ("systematic review", "meta-analysis")),
    ("trial_publication", ("randomized controlled trial", "clinical trial")),
    ("case_report", ("case reports", "case-report")),
    ("review", ("review", "review-article", "scoping review")),
]


def categorize(pub_types: list[str] | None, parent_type: str = "document") -> list[str]:
    if parent_type == "trial":
        return ["registered_trial"]
    types = [t.lower() for t in (pub_types or [])]
    cats = [cat for cat, keys in _RULES if any(any(k in t for k in keys) for t in types)]
    if "systematic_review" in cats and "review" in cats:
        cats.remove("review")  # « systematic review » contient « review » : la plus precise gagne
    return cats or ["study"]
