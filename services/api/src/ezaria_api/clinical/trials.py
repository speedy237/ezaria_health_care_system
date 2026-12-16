"""Recherche d'essais du corpus local pour un patient synthetique.

Le systeme ne calcule AUCUNE eligibilite : il propose des essais dont les pathologies recoupent
les problemes actifs du dossier, affiche les criteres tels que publies avec le statut
"inconnu", et enregistre la revue d'un humain.
"""

from __future__ import annotations

import re
from typing import Any

import psycopg

STOP = {"of", "the", "and", "or", "in", "with", "without", "disorder", "finding", "situation",
        "procedure", "history", "chronic", "acute", "primary", "secondary", "stage", "type",
        "due", "to", "by", "for", "on", "not", "other", "unspecified", "positive", "negative",
        "early", "advanced", "metastatic", "patient", "patients", "disease"}
# Equivalences lexicales minimales et documentees (pas de terminologie medicale complete).
SYNONYMS = {"neoplasm": "cancer", "carcinoma": "cancer", "tumor": "cancer", "tumour": "cancer",
            "malignant": "cancer", "mammary": "breast"}
UNKNOWN = "inconnu - non evalue automatiquement, validation humaine requise"


def terms(text: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return {SYNONYMS.get(w, w) for w in words if len(w) > 2 and w not in STOP}


def split_criteria(text: str | None) -> list[dict[str, str]]:
    """Decoupe le texte d'eligibilite publie en criteres, sans le modifier."""
    out, section = [], "non precise"
    for line in (text or "").splitlines():
        s = line.strip()
        if not s:
            continue
        low = s.lower().rstrip(":")
        if low.startswith("inclusion criteria"):
            section = "inclusion"
            continue
        if low.startswith("exclusion criteria"):
            section = "exclusion"
            continue
        out.append({"section": section, "text": re.sub(r"^[*\-\u2022]\s*", "", s),
                    "status": UNKNOWN})
    return out


def candidates(conn: psycopg.Connection, conditions: list[dict], limit: int = 10) -> list[dict]:
    cond_terms = {}
    for c in conditions:
        t = terms(c["concept"]["text"] or "")
        if t:
            cond_terms[c["concept"]["text"]] = t
    if not cond_terms:
        return []
    rows = conn.execute(
        """SELECT nct_id, title, overall_status, phases, conditions, min_age, max_age, sex,
                  last_update, eligibility_text FROM trials""").fetchall()
    scored = []
    for r in rows:
        trial_terms = set().union(*(terms(c) for c in r["conditions"])) if r["conditions"] else set()
        matches = [{"patient_condition": name, "shared_terms": sorted(t & trial_terms)}
                   for name, t in cond_terms.items() if len(t & trial_terms) >= 2
                   or (t & trial_terms and len(trial_terms) == 1)]
        if matches:
            scored.append((sum(len(m["shared_terms"]) for m in matches), r, matches))
    scored.sort(key=lambda x: (-x[0], x[1]["nct_id"]))
    return [{"nct_id": r["nct_id"], "title": r["title"], "overall_status": r["overall_status"],
             "status_as_of": r["last_update"], "phases": r["phases"],
             "trial_conditions": r["conditions"], "why_listed": m,
             "published_constraints": {"min_age": r["min_age"], "max_age": r["max_age"],
                                       "sex": r["sex"]},
             "criteria": split_criteria(r["eligibility_text"]),
             "eligibility": UNKNOWN,
             "url": f"https://clinicaltrials.gov/study/{r['nct_id']}"}
            for _, r, m in scored[:limit]]


def reviews(conn: psycopg.Connection, pid: str) -> list[dict[str, Any]]:
    return conn.execute(
        """SELECT id, nct_id, reviewer, decision, note, created_at FROM trial_reviews
           WHERE patient_id = %s ORDER BY created_at DESC""", (pid,)).fetchall()


def add_review(conn: psycopg.Connection, pid: str, nct: str, reviewer: str, decision: str,
               note: str | None) -> dict[str, Any]:
    if conn.execute("SELECT 1 FROM trials WHERE nct_id = %s", (nct,)).fetchone() is None:
        raise KeyError(nct)
    row = conn.execute(
        """INSERT INTO trial_reviews(patient_id, nct_id, reviewer, decision, note)
           VALUES (%s, %s, %s, %s, %s) RETURNING id, created_at""",
        (pid, nct, reviewer, decision, note)).fetchone()
    conn.commit()
    return {"id": row["id"], "created_at": row["created_at"], "nct_id": nct,
            "decision": decision}
