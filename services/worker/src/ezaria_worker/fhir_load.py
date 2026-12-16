"""Chargement des bundles Synthea (bronze) dans HAPI FHIR R4. Patients exclusivement synthetiques.

- Transactions converties en PUT ResourceType/id : rechargement idempotent.
- Types administratifs/financiers volumineux retires (Claim, ExplanationOfBenefit...) : liste
  enregistree dans fhir_loads.dropped_types, jamais silencieuse.
- Chaque ressource recoit une etiquette "synthetic" et meta.source (generateur + sha256 du bundle).
- Envoi par lots ordonnes selon les dependances (integrite referentielle active dans HAPI).
"""

from __future__ import annotations

import hashlib
import json
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

TAG = {"system": "https://ezaria.tevunor.ai/fhir/tags", "code": "synthetic",
       "display": "Donnees synthetiques (Synthea) - pilote de recherche"}
DROP = {"Claim", "ExplanationOfBenefit", "DocumentReference", "MedicationAdministration",
        "SupplyDelivery", "Provenance"}
ORDER = ["Organization", "Location", "Practitioner", "PractitionerRole", "Patient", "Device",
         "Medication", "Encounter", "Condition", "AllergyIntolerance", "Procedure",
         "Immunization", "CareTeam", "CarePlan", "MedicationRequest", "Observation",
         "DiagnosticReport", "ImagingStudy"]
BATCH = 400


def _rewrite_refs(node: Any, urn_map: dict[str, str]) -> Any:
    if isinstance(node, dict):
        out = {}
        for k, v in node.items():
            if k == "reference" and isinstance(v, str) and v in urn_map:
                out[k] = urn_map[v]
            else:
                out[k] = _rewrite_refs(v, urn_map)
        return out
    if isinstance(node, list):
        return [_rewrite_refs(x, urn_map) for x in node]
    return node


def prepare(bundle: dict[str, Any], source: str) -> tuple[list[dict], Counter, Counter]:
    """Renvoie les ressources a charger (references reecrites), les types gardes et retires."""
    urn_map = {}
    for e in bundle.get("entry", []):
        r = e["resource"]
        if e.get("fullUrl", "").startswith("urn:uuid:"):
            urn_map[e["fullUrl"]] = f"{r['resourceType']}/{r['id']}"
    kept, dropped = [], Counter()
    for e in bundle.get("entry", []):
        r = e["resource"]
        if r["resourceType"] in DROP:
            dropped[r["resourceType"]] += 1
            continue
        r = _rewrite_refs(r, urn_map)
        meta = r.setdefault("meta", {})
        meta["source"] = source
        tags = [t for t in meta.get("tag", []) if t.get("code") != TAG["code"]]
        meta["tag"] = tags + [TAG]
        kept.append(r)
    unknown = {r["resourceType"] for r in kept} - set(ORDER)
    if unknown:
        raise ValueError(f"types non ordonnes : {sorted(unknown)}")
    kept.sort(key=lambda r: ORDER.index(r["resourceType"]))
    return kept, Counter(r["resourceType"] for r in kept), dropped


def _request_url(r: dict) -> str:
    """PUT par id, ou PUT conditionnel par identifiant pour les ressources partagees entre
    executions Synthea (memes praticiens/organisations, ids differents)."""
    cond = r.get("_ezaria_if")
    return f"{r['resourceType']}?{cond}" if cond else f"{r['resourceType']}/{r['id']}"


def transaction(resources: list[dict]) -> dict[str, Any]:
    entries = []
    for r in resources:
        url = _request_url(r)
        body = {k: v for k, v in r.items() if k != "_ezaria_if"}
        if r.get("_ezaria_if"):
            body.pop("id", None)
        entries.append({"resource": body, "request": {"method": "PUT", "url": url}})
    return {"resourceType": "Bundle", "type": "transaction", "entry": entries}


def prepare_shared(bundle: dict[str, Any], source: str) -> list[dict]:
    """Bundles hospitalInformation/practitionerInformation : mise a jour conditionnelle sur
    l'identifiant quand Synthea en fournit un (ifNoneExist), sinon PUT par id."""
    res, _, _ = prepare(bundle, source)
    cond = {e["resource"]["id"]: e.get("request", {}).get("ifNoneExist")
            for e in bundle.get("entry", [])}
    for r in res:
        if cond.get(r["id"]):
            r["_ezaria_if"] = cond[r["id"]]
    return res


def post(base: str, body: dict, timeout: int = 600) -> dict:
    req = urllib.request.Request(base.rstrip("/"), data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/fhir+json"},
                                 method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:800]
        raise RuntimeError(f"HAPI {exc.code} : {detail}") from exc


def wait_ready(base: str, seconds: int = 300) -> None:
    deadline = time.time() + seconds
    while True:
        try:
            with urllib.request.urlopen(f"{base.rstrip('/')}/metadata", timeout=10):
                return
        except (urllib.error.URLError, OSError):
            if time.time() > deadline:
                raise
            time.sleep(5)


def send_in_batches(base: str, resources: list[dict]) -> int:
    sent = 0
    i = 0
    while i < len(resources):
        rtype = resources[i]["resourceType"]
        chunk = []
        while i < len(resources) and resources[i]["resourceType"] == rtype and len(chunk) < BATCH:
            chunk.append(resources[i])
            i += 1
        post(base, transaction(chunk))
        sent += len(chunk)
    return sent


def load_all(conn: psycopg.Connection, bronze_root: Path, base: str,
             only: list[str] | None = None) -> dict[str, Any]:
    wait_ready(base)
    rows = conn.execute("SELECT patient_id, bronze_path, bronze_sha256 FROM synthetic_patients "
                        "ORDER BY patient_id").fetchall()
    done = {r["patient_id"]: r["bundle_sha256"]
            for r in conn.execute("SELECT patient_id, bundle_sha256 FROM fhir_loads")}
    report: dict[str, Any] = {"shared": 0, "loaded": [], "skipped_unchanged": []}
    # Organisations / praticiens communs (bundles hospitalInformation / practitionerInformation)
    # (un jeu par execution Synthea : on charge ceux de chaque dossier d'execution)
    run_dirs = sorted({(bronze_root / r["bronze_path"]).parent for r in rows})
    for run_dir in run_dirs:
        for f in sorted(run_dir.glob("*Information*.json")):
            res = prepare_shared(json.loads(f.read_text("utf-8")), "synthea-4.0.0#shared")
            report["shared"] += send_in_batches(base, res)
    for r in rows:
        pid = r["patient_id"]
        if only and pid not in only:
            continue
        if done.get(pid) == r["bronze_sha256"]:
            report["skipped_unchanged"].append(pid)
            continue
        path = Path(r["bronze_path"])
        path = path if path.is_absolute() else bronze_root / path
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != r["bronze_sha256"]:
            raise RuntimeError(f"checksum bronze different pour {pid}")
        res, kept, dropped = prepare(json.loads(raw), f"synthea-4.0.0#{r['bronze_sha256'][:16]}")
        t0 = time.perf_counter()
        n = send_in_batches(base, res)
        with conn.transaction():
            conn.execute(
                """INSERT INTO fhir_loads(patient_id, bundle_sha256, resources_sent,
                                          resources_kept, dropped_types)
                   VALUES (%s, %s, %s, %s, %s)
                   ON CONFLICT (patient_id) DO UPDATE SET bundle_sha256=EXCLUDED.bundle_sha256,
                     resources_sent=EXCLUDED.resources_sent, resources_kept=EXCLUDED.resources_kept,
                     dropped_types=EXCLUDED.dropped_types, loaded_at=now()""",
                (pid, r["bronze_sha256"], n, Jsonb(dict(kept)), Jsonb(dict(dropped))))
        report["loaded"].append({"patient_id": pid, "resources": n,
                                 "seconds": round(time.perf_counter() - t0, 1)})
        print(json.dumps(report["loaded"][-1]), flush=True)
    return report


def seed_assignments(conn: psycopg.Connection, path: Path) -> int:
    """Assignations de demonstration (comptes fictifs) depuis un fichier versionne."""
    spec = json.loads(path.read_text("utf-8"))
    known = {r["patient_id"] for r in conn.execute("SELECT patient_id FROM synthetic_patients")}
    n = 0
    with conn.transaction():
        for a in spec["assignments"]:
            missing = set(a["patient_ids"]) - known
            if missing:
                raise RuntimeError(f"patients absents de synthetic_patients : {sorted(missing)}")
            for pid in a["patient_ids"]:
                conn.execute(
                    """INSERT INTO care_assignments(username, patient_id, assigned_by)
                       VALUES (%s, %s, 'seed') ON CONFLICT DO NOTHING""", (a["username"], pid))
                n += 1
    return n


def validate_sample(base: str, per_type: int = 10) -> dict[str, Any]:
    """$validate (profil de base FHIR R4) sur un echantillon par type ; rapport des severites.

    Les profils US Core declares par Synthea et les terminologies (SNOMED, LOINC) ne sont pas
    charges localement : les messages correspondants sont comptes a part, sans etre masques."""
    wait_ready(base)
    report: dict[str, Any] = {"per_type": per_type, "types": {}, "top_errors": Counter(),
                              "top_warnings": Counter()}
    for rtype in ORDER:
        url = f"{base.rstrip('/')}/{rtype}?_count={per_type}&_elements=id"
        with urllib.request.urlopen(url, timeout=60) as resp:
            ids = [e["resource"]["id"] for e in json.loads(resp.read()).get("entry", [])]
        sev: Counter = Counter()
        for rid in ids:
            req = urllib.request.Request(f"{base.rstrip('/')}/{rtype}/{rid}/$validate",
                                         headers={"Accept": "application/fhir+json"})
            try:
                with urllib.request.urlopen(req, timeout=120) as resp:
                    oo = json.loads(resp.read())
            except urllib.error.HTTPError as exc:  # 412 = OperationOutcome avec erreurs
                oo = json.loads(exc.read() or b"{}")
            for issue in oo.get("issue", []):
                s = issue.get("severity", "?")
                sev[s] += 1
                msg = (issue.get("diagnostics") or "")[:140]
                if s in ("error", "fatal"):
                    report["top_errors"][msg] += 1
                elif s == "warning":
                    report["top_warnings"][msg] += 1
        if ids:
            report["types"][rtype] = {"validated": len(ids), **sev}
    report["top_errors"] = report["top_errors"].most_common(8)
    report["top_warnings"] = report["top_warnings"].most_common(5)
    return report
