"""Extensions P1 du lot 06 cote worker : etablissements fictifs et laboratoire simule.

- seed_establishments : deux etablissements et un laboratoire FICTIFS, publies comme
  Organization FHIR (HAPI) et rattaches aux comptes et patients synthetiques (PostgreSQL).
- lab_simulate : le laboratoire fictif BioSim produit un compte rendu de biologie SYNTHETIQUE
  (valeurs deterministes) et l'envoie a la gateway de l'API avec son propre compte de service
  OIDC (client_credentials). Le worker ne parle jamais directement a HAPI pour ces resultats :
  c'est la gateway qui controle et verse au dossier.
"""

from __future__ import annotations

import hashlib
import json
import os
import random
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import psycopg

from .fhir_load import post, transaction, wait_ready

SYNTHETIC_TAG = {"system": "urn:ezaria:tags", "code": "synthetic",
                 "display": "Donnee synthetique (pilote de recherche)"}

# Analyses simulees : LOINC, unite UCUM, intervalle de reference de demonstration.
PANEL = [
    ("718-7", "Hemoglobin [Mass/volume] in Blood", "g/dL", 12.0, 16.0, 13.5, 1.4),
    ("2160-0", "Creatinine [Mass/volume] in Serum or Plasma", "mg/dL", 0.5, 1.1, 0.85, 0.2),
    ("2823-3", "Potassium [Moles/volume] in Serum or Plasma", "mmol/L", 3.5, 5.1, 4.2, 0.45),
    ("2345-7", "Glucose [Mass/volume] in Serum or Plasma", "mg/dL", 70.0, 99.0, 92.0, 14.0),
]


def seed_establishments(conn: psycopg.Connection, path: Path, fhir_base: str) -> dict[str, Any]:
    spec = json.loads(path.read_text("utf-8"))
    known = {r["patient_id"] for r in conn.execute("SELECT patient_id FROM synthetic_patients")}
    resources = []
    for e in spec["establishments"]:
        resources.append({
            "resourceType": "Organization", "id": e["fhir_id"],
            "meta": {"tag": [SYNTHETIC_TAG]},
            "identifier": [{"system": "urn:ezaria:org", "value": e["org_id"]}],
            "active": True,
            "type": [{"coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/organization-type",
                "code": "prov" if e["kind"] == "hospital" else "other",
                "display": "Healthcare Provider" if e["kind"] == "hospital" else "Other"}],
                "text": "laboratoire fictif" if e["kind"] == "laboratory"
                else "etablissement fictif"}],
            "name": e["name"]})
    wait_ready(fhir_base)
    post(fhir_base, transaction(resources))
    n_patients = 0
    with conn.transaction():
        for e in spec["establishments"]:
            conn.execute("""INSERT INTO establishments(org_id, name, kind, fhir_id)
                            VALUES (%s, %s, %s, %s)
                            ON CONFLICT (org_id) DO UPDATE SET name=EXCLUDED.name,
                              kind=EXCLUDED.kind, fhir_id=EXCLUDED.fhir_id""",
                         (e["org_id"], e["name"], e["kind"], e["fhir_id"]))
        for m in spec["members"]:
            conn.execute("INSERT INTO establishment_members VALUES (%s, %s) ON CONFLICT DO NOTHING",
                         (m["username"], m["org_id"]))
        for org, pids in spec["patients"].items():
            missing = set(pids) - known
            if missing:
                raise RuntimeError(f"patients absents de synthetic_patients : {sorted(missing)}")
            for pid in pids:
                conn.execute("""INSERT INTO patient_establishment VALUES (%s, %s)
                                ON CONFLICT (patient_id) DO UPDATE SET org_id=EXCLUDED.org_id""",
                             (pid, org))
                n_patients += 1
    return {"organizations_fhir": len(resources), "members": len(spec["members"]),
            "patients": n_patients}


def lab_bundle(patient_id: str, seq: int, issued: datetime) -> dict[str, Any]:
    """Compte rendu synthetique deterministe pour (patient, numero de sequence)."""
    rng = random.Random(f"biosim|{patient_id}|{seq}")
    report_key = f"BIOSIM-{patient_id[:8]}-{seq:04d}"
    entries, results = [], []
    for code, display, unit, low, high, mean, sd in PANEL:
        value = round(max(0.1, rng.gauss(mean, sd * 1.6)), 2)
        full = f"urn:uuid:{_uuid(report_key + code)}"
        interp = "H" if value > high else "L" if value < low else "N"
        obs = {
            "resourceType": "Observation", "status": "final",
            "meta": {"tag": [SYNTHETIC_TAG]},
            "identifier": [{"system": "urn:ezaria:biosim:obs", "value": f"{report_key}-{code}"}],
            "category": [{"coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/observation-category",
                "code": "laboratory"}]}],
            "code": {"coding": [{"system": "http://loinc.org", "code": code, "display": display}],
                     "text": display},
            "subject": {"reference": f"Patient/{patient_id}"},
            "effectiveDateTime": (issued - timedelta(hours=2)).isoformat(),
            "issued": issued.isoformat(),
            "performer": [{"reference": "Organization/ezaria-org-biosim-lab"}],
            "valueQuantity": {"value": value, "unit": unit, "system": "http://unitsofmeasure.org",
                              "code": unit},
            "interpretation": [{"coding": [{
                "system": "http://terminology.hl7.org/CodeSystem/v3-ObservationInterpretation",
                "code": interp}]}],
            "referenceRange": [{
                "low": {"value": low, "unit": unit, "system": "http://unitsofmeasure.org",
                        "code": unit},
                "high": {"value": high, "unit": unit, "system": "http://unitsofmeasure.org",
                         "code": unit},
                "text": "intervalle de demonstration du laboratoire fictif"}]}
        entries.append({"fullUrl": full, "resource": obs, "request": {
            "method": "POST", "url": "Observation",
            "ifNoneExist": f"identifier=urn:ezaria:biosim:obs|{report_key}-{code}"}})
        results.append({"reference": full})
    report = {
        "resourceType": "DiagnosticReport", "status": "final",
        "meta": {"tag": [SYNTHETIC_TAG]},
        "identifier": [{"system": "urn:ezaria:biosim:report", "value": report_key}],
        "category": [{"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v2-0074",
                                  "code": "LAB"}]}],
        "code": {"text": "Bilan biologique simule (laboratoire fictif BioSim)"},
        "subject": {"reference": f"Patient/{patient_id}"},
        "issued": issued.isoformat(),
        "performer": [{"reference": "Organization/ezaria-org-biosim-lab"}],
        "result": results}
    entries.append({"fullUrl": f"urn:uuid:{_uuid(report_key)}", "resource": report, "request": {
        "method": "POST", "url": "DiagnosticReport",
        "ifNoneExist": f"identifier=urn:ezaria:biosim:report|{report_key}"}})
    return {"resourceType": "Bundle", "type": "transaction",
            "identifier": {"system": "urn:ezaria:biosim:message", "value": report_key},
            "meta": {"tag": [SYNTHETIC_TAG]}, "entry": entries}


def _uuid(seed: str) -> str:
    h = hashlib.sha256(seed.encode()).hexdigest()
    return f"{h[:8]}-{h[8:12]}-{h[12:16]}-{h[16:20]}-{h[20:32]}"


def _http(url: str, data: bytes, headers: dict[str, str], timeout: int = 120) -> tuple[int, Any]:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, json.loads(resp.read() or b"null")
    except urllib.error.HTTPError as exc:
        body = exc.read()
        try:
            return exc.code, json.loads(body)
        except ValueError:
            return exc.code, body.decode("utf-8", "replace")[:400]


def lab_token() -> str:
    secret = os.environ.get("LAB_GATEWAY_CLIENT_SECRET")
    if not secret:
        raise SystemExit("LAB_GATEWAY_CLIENT_SECRET absent (scripts/init-env.ps1)")
    url = os.environ.get("OIDC_TOKEN_URL",
                         "http://keycloak:8080/realms/ezaria/protocol/openid-connect/token")
    form = urllib.parse.urlencode({"grant_type": "client_credentials",
                                   "client_id": "ezaria-lab-sim",
                                   "client_secret": secret}).encode()
    code, body = _http(url, form, {"Content-Type": "application/x-www-form-urlencoded"}, 30)
    if code != 200:
        raise RuntimeError(f"jeton du laboratoire refuse par Keycloak (HTTP {code})")
    return body["access_token"]


def lab_simulate(patient_id: str, seq: int, api_url: str) -> dict[str, Any]:
    bundle = lab_bundle(patient_id, seq, datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
                        + timedelta(days=seq))
    t0 = time.perf_counter()
    code, body = _http(f"{api_url.rstrip('/')}/api/v1/gateway/lab-results",
                       json.dumps(bundle).encode(),
                       {"Content-Type": "application/fhir+json",
                        "Authorization": f"Bearer {lab_token()}"})
    return {"http": code, "round_trip_ms": round((time.perf_counter() - t0) * 1000),
            "response": body}
