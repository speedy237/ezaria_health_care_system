"""Dossier synthetique : chronologie, biologie (UCUM, valeurs de reference), resume avec provenance.

Regles : rien n'est infere ni complete. Une valeur de reference absente de la source est
signalee comme absente ; aucune interpretation clinique n'est produite par le systeme.
"""

from __future__ import annotations

from datetime import date
from typing import Any

from . import fhir

UCUM = "http://unitsofmeasure.org"
LAB = "laboratory"
TIMELINE_TYPES = {
    "Encounter": ("period.start", "type"),
    "Condition": ("onsetDateTime", "code"),
    "Procedure": ("performedPeriod.start", "code"),
    "MedicationRequest": ("authoredOn", "medicationCodeableConcept"),
    "Immunization": ("occurrenceDateTime", "vaccineCode"),
    "DiagnosticReport": ("effectiveDateTime", "code"),
    "AllergyIntolerance": ("recordedDate", "code"),
    "CarePlan": ("period.start", "category"),
}


def _path(res: dict, dotted: str) -> Any:
    cur: Any = res
    for part in dotted.split("."):
        cur = cur.get(part) if isinstance(cur, dict) else None
    return cur


def _cc(value: Any) -> dict:
    if isinstance(value, list):
        value = value[0] if value else None
    return fhir.concept(value)


def patient(pid: str) -> dict[str, Any]:
    res = fhir.read("Patient", pid)
    if not res:
        return {}
    if not fhir.is_synthetic(res):
        # Garde-fou : le pilote ne sert que des dossiers etiquetes synthetiques.
        raise fhir.FhirUnavailable("ressource Patient sans etiquette synthetique : refusee")
    return res


def demographics(res: dict[str, Any]) -> dict[str, Any]:
    name = (res.get("name") or [{}])[0]
    birth = res.get("birthDate")
    deceased = res.get("deceasedDateTime")
    age = None
    if birth:
        b = date.fromisoformat(birth)
        end = date.fromisoformat(deceased[:10]) if deceased else date.today()
        age = end.year - b.year - ((end.month, end.day) < (b.month, b.day))
    return {"id": res["id"], "display_name": " ".join(name.get("given", []) + [name.get("family", "")]).strip(),
            "gender": res.get("gender"), "birth_date": birth, "age_years": age,
            "deceased": bool(deceased or res.get("deceasedBoolean")),
            "synthetic": fhir.is_synthetic(res), "provenance": fhir.provenance(res)}


def timeline(pid: str, types: list[str] | None = None, limit: int = 200) -> dict[str, Any]:
    events = []
    for rtype, (date_path, code_field) in TIMELINE_TYPES.items():
        if types and rtype not in types:
            continue
        for r in fhir.search(rtype, {"patient": pid}):
            when = _path(r, date_path)
            events.append({"date": when, "type": rtype, "concept": _cc(r.get(code_field)),
                           "status": r.get("status") or _cc(r.get("clinicalStatus")).get("code"),
                           "provenance": fhir.provenance(r)})
    events.sort(key=lambda e: e["date"] or "", reverse=True)
    return {"total": len(events), "returned": min(limit, len(events)),
            "undated": sum(1 for e in events if not e["date"]), "events": events[:limit]}


def _quantity(q: dict | None) -> dict[str, Any] | None:
    if not q:
        return None
    ucum = q.get("system") == UCUM and bool(q.get("code"))
    return {"value": q.get("value"), "unit": q.get("unit"), "code": q.get("code"),
            "system": q.get("system"),
            "ucum_check": "ok" if ucum else "non conforme (systeme UCUM ou code absent)"}


def _ref_range(rr: list[dict] | None) -> dict[str, Any]:
    if not rr:
        return {"status": "absente de la source", "ranges": []}
    return {"status": "fournie par la source", "ranges": [
        {"low": _quantity(r.get("low")), "high": _quantity(r.get("high")),
         "text": r.get("text")} for r in rr]}


def lab_observation(o: dict[str, Any]) -> dict[str, Any]:
    return {"date": o.get("effectiveDateTime") or _path(o, "effectivePeriod.start"),
            "concept": fhir.concept(o.get("code")), "status": o.get("status"),
            "value": _quantity(o.get("valueQuantity")),
            "value_text": None if o.get("valueQuantity") else (
                o.get("valueString") or _cc(o.get("valueCodeableConcept")).get("text")),
            "interpretation": _cc(o.get("interpretation")).get("text"),
            "reference_range": _ref_range(o.get("referenceRange")),
            "provenance": fhir.provenance(o)}


def labs(pid: str, code: str | None = None, limit: int = 500) -> dict[str, Any]:
    params = {"patient": pid, "category": LAB, "_sort": "-date"}
    if code:
        params["code"] = code
    obs = [lab_observation(o) for o in fhir.search("Observation", params)]
    series: dict[str, dict] = {}
    for o in obs:
        key = f"{o['concept']['system']}|{o['concept']['code']}"
        s = series.setdefault(key, {"concept": o["concept"], "count": 0, "latest": o})
        s["count"] += 1
    quality = {
        "observations": len(obs),
        "with_quantity": sum(1 for o in obs if o["value"]),
        "ucum_ok": sum(1 for o in obs if o["value"] and o["value"]["ucum_check"] == "ok"),
        "with_reference_range": sum(1 for o in obs if o["reference_range"]["ranges"]),
    }
    return {"quality": quality, "series": sorted(series.values(), key=lambda s: -s["count"]),
            "observations": obs[:limit], "returned": min(limit, len(obs)),
            "note": "Aucune interpretation automatique : valeurs et references telles que "
                    "fournies par la source (donnees synthetiques Synthea)."}


def summary(pid: str, res: dict[str, Any]) -> dict[str, Any]:
    """Resume deterministe (regles fixes, sans LLM) ; chaque element porte sa provenance."""
    def items(rtype: str, params: dict, field: str, keep) -> list[dict]:
        return [{"concept": _cc(r.get(field)), "date": r.get("onsetDateTime") or
                 r.get("authoredOn") or r.get("recordedDate"), "provenance": fhir.provenance(r)}
                for r in fhir.search(rtype, {"patient": pid, **params}) if keep(r)]

    def active(r: dict) -> bool:
        return _cc(r.get("clinicalStatus")).get("code") == "active"

    conditions = items("Condition", {}, "code", active)
    meds = items("MedicationRequest", {"status": "active"}, "medicationCodeableConcept",
                 lambda r: True)
    allergies = items("AllergyIntolerance", {}, "code", active)
    lab = labs(pid, limit=0)
    encounters = fhir.search("Encounter", {"patient": pid, "_sort": "-date"}, limit=1)
    missing = [label for label, lst in (("aucun probleme actif documente", conditions),
                                        ("aucun traitement actif documente", meds),
                                        ("aucune allergie active documentee", allergies)) if not lst]
    if lab["quality"]["with_reference_range"] == 0:
        missing.append("valeurs de reference biologiques absentes de la source")
    return {
        "generated_by": "regles-deterministes-v1 (sans LLM)",
        "patient": demographics(res),
        "active_conditions": conditions,
        "active_medications": meds,
        "active_allergies": allergies,
        "latest_labs": [s["latest"] for s in lab["series"][:12]],
        "last_encounter": ({"date": _path(encounters[0], "period.start"),
                            "type": _cc(encounters[0].get("type")),
                            "provenance": fhir.provenance(encounters[0])}
                           if encounters else None),
        "missing_or_unknown": missing,
        "safety": "Resume factuel de donnees synthetiques. Aucun diagnostic, aucune "
                  "recommandation therapeutique ; a verifier par un professionnel.",
    }
