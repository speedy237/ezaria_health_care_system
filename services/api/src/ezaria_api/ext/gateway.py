"""Gateway d'interoperabilite (lot 06) : laboratoire FICTIF -> dossier FHIR.

Le laboratoire simule s'authentifie avec son propre compte de service OIDC (role lab_feed) et
envoie un Bundle FHIR transaction. La gateway controle tout avant de verser au serveur FHIR :
taille, types autorises, patient connu et rattache a un etablissement, emetteur = laboratoire du
compte, unites UCUM, etiquette « synthetique », creations idempotentes (ifNoneExist), references
internes uniquement. Le journal garde empreinte, comptes et duree, jamais les valeurs.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field
from typing import Any

import httpx
import psycopg
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from psycopg.types.json import Jsonb

from ..clinical import fhir
from ..clinical.access import audit
from ..clinical.auth import Principal, require_roles
from ..clinical.routes import db
from .features import require

router = APIRouter(prefix="/api/v1/gateway", dependencies=[Depends(require("gateway"))])
lab_feed = require_roles("lab_feed")

MAX_BYTES = 256 * 1024
MAX_ENTRIES = 50
ALLOWED = {"Observation", "DiagnosticReport"}
UCUM = "http://unitsofmeasure.org"


class Rejected(ValueError):
    pass


@dataclass
class Checked:
    identifier: str
    patient_id: str
    counts: dict[str, int] = field(default_factory=dict)
    abnormal: int = 0


def _refs(node: Any) -> list[str]:
    if isinstance(node, dict):
        out = [node["reference"]] if isinstance(node.get("reference"), str) else []
        return out + [r for k, v in node.items() if k != "reference" for r in _refs(v)]
    if isinstance(node, list):
        return [r for v in node for r in _refs(v)]
    return []


def validate_lab_bundle(bundle: Any, lab_org_ref: str) -> Checked:
    """Controle structurel et semantique minimal. Leve Rejected avec une raison lisible."""
    if not isinstance(bundle, dict) or bundle.get("resourceType") != "Bundle" or \
            bundle.get("type") != "transaction":
        raise Rejected("Bundle FHIR de type transaction attendu")
    ident = (bundle.get("identifier") or {}).get("value")
    if not isinstance(ident, str) or not 3 <= len(ident) <= 80:
        raise Rejected("Bundle.identifier.value obligatoire (deduplication)")
    entries = bundle.get("entry")
    if not isinstance(entries, list) or not 1 <= len(entries) <= MAX_ENTRIES:
        raise Rejected(f"1 a {MAX_ENTRIES} entrees attendues")
    full_urls = {e.get("fullUrl") for e in entries if isinstance(e, dict)}
    patients: set[str] = set()
    counts: dict[str, int] = {}
    abnormal = 0
    for i, e in enumerate(entries):
        r = e.get("resource") if isinstance(e, dict) else None
        req = e.get("request") if isinstance(e, dict) else None
        if not isinstance(r, dict) or r.get("resourceType") not in ALLOWED:
            raise Rejected(f"entree {i} : seuls Observation et DiagnosticReport sont acceptes")
        if not isinstance(req, dict) or req.get("method") != "POST" or \
                req.get("url") != r["resourceType"] or not req.get("ifNoneExist"):
            raise Rejected(f"entree {i} : creation conditionnelle (POST + ifNoneExist) exigee")
        if not str(e.get("fullUrl", "")).startswith("urn:uuid:"):
            raise Rejected(f"entree {i} : fullUrl urn:uuid attendu")
        tags = {(t.get("system"), t.get("code")) for t in (r.get("meta") or {}).get("tag", [])}
        if ("urn:ezaria:tags", "synthetic") not in tags:
            raise Rejected(f"entree {i} : etiquette « synthetic » manquante")
        if [p.get("reference") for p in r.get("performer", [])] != [lab_org_ref]:
            raise Rejected(f"entree {i} : l'emetteur doit etre {lab_org_ref}")
        subj = (r.get("subject") or {}).get("reference", "")
        if not subj.startswith("Patient/"):
            raise Rejected(f"entree {i} : sujet Patient obligatoire")
        patients.add(subj.removeprefix("Patient/"))
        for ref in _refs(r):
            if ref != subj and ref != lab_org_ref and ref not in full_urls:
                raise Rejected(f"entree {i} : reference externe interdite ({ref[:40]})")
        if r["resourceType"] == "Observation":
            q = r.get("valueQuantity") or {}
            if q.get("system") != UCUM or not q.get("code") or \
                    not isinstance(q.get("value"), int | float):
                raise Rejected(f"entree {i} : valeur numerique en unite UCUM exigee")
            codes = {c.get("code") for x in r.get("interpretation", [])
                     for c in x.get("coding", [])}
            abnormal += bool(codes & {"H", "L", "HH", "LL", "A", "AA"})
        counts[r["resourceType"]] = counts.get(r["resourceType"], 0) + 1
    if len(patients) != 1:
        raise Rejected("un seul patient par message")
    return Checked(ident, patients.pop(), counts, abnormal)


def _record(conn: psycopg.Connection, **row: Any) -> None:
    with conn.transaction():
        conn.execute(
            """INSERT INTO gateway_messages(message_id, sender, sender_org, patient_id,
                     bundle_sha256, status, reason, resources, forwarded_ms)
               VALUES (%(message_id)s, %(sender)s, %(sender_org)s, %(patient_id)s, %(sha)s,
                       %(status)s, %(reason)s, %(resources)s, %(forwarded_ms)s)
               ON CONFLICT (message_id) DO NOTHING""",
            {"reason": None, "patient_id": None, "forwarded_ms": None, "resources": Jsonb({}),
             **row})


@router.post("/lab-results")
async def lab_results(request: Request, p: Principal = Depends(lab_feed),
                      conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    if request.headers.get("content-type", "").split(";")[0] not in (
            "application/fhir+json", "application/json"):
        raise HTTPException(415, "application/fhir+json attendu")
    raw = await request.body()
    if len(raw) > MAX_BYTES:
        raise HTTPException(413, f"message trop volumineux (> {MAX_BYTES} octets)")
    # Base et FHIR sont synchrones : traitement hors de la boucle d'evenements.
    return await run_in_threadpool(_process, raw, p, conn)


def _process(raw: bytes, p: Principal, conn: psycopg.Connection) -> dict[str, Any]:
    sha = hashlib.sha256(raw).hexdigest()
    lab = conn.execute(
        """SELECT e.org_id, e.fhir_id FROM establishment_members m JOIN establishments e
           USING (org_id) WHERE m.username = %s AND e.kind = 'laboratory'""",
        (p.username,)).fetchone()
    if lab is None:
        audit(conn, p.username, "gateway.lab_results", None, allowed=False)
        raise HTTPException(403, "compte non rattache a un laboratoire")
    base = {"sender": p.username, "sender_org": lab["org_id"], "sha": sha}
    try:
        checked = validate_lab_bundle(json.loads(raw), f"Organization/{lab['fhir_id']}")
        known = conn.execute("SELECT 1 FROM patient_establishment WHERE patient_id = %s",
                             (checked.patient_id,)).fetchone()
        if known is None:
            raise Rejected("patient inconnu ou non rattache a un etablissement")
    except (ValueError, Rejected) as exc:
        reason = str(exc) if isinstance(exc, Rejected) else "JSON invalide"
        _record(conn, message_id=f"rejected:{sha[:32]}", status="rejected", reason=reason,
                **base)
        audit(conn, p.username, "gateway.lab_results", None, allowed=True, status="rejected")
        raise HTTPException(422, {"status": "rejected", "reason": reason}) from exc
    message_id = f"{lab['org_id']}:{checked.identifier}"
    if conn.execute("SELECT 1 FROM gateway_messages WHERE message_id = %s AND status='accepted'",
                    (message_id,)).fetchone():
        audit(conn, p.username, "gateway.lab_results", checked.patient_id, status="duplicate")
        return {"message_id": message_id, "status": "duplicate", "forwarded": False}
    t0 = time.perf_counter()
    try:
        r = httpx.post(fhir.base_url(), content=raw, timeout=60,
                       headers={"Content-Type": "application/fhir+json"})
        r.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(503, {"status": "unavailable",
                                  "reason": f"serveur FHIR : {type(exc).__name__}"}) from exc
    ms = round((time.perf_counter() - t0) * 1000)
    _record(conn, message_id=message_id, status="accepted", patient_id=checked.patient_id,
            resources=Jsonb(checked.counts), forwarded_ms=ms, **base)
    with conn.transaction():
        conn.execute(
            """INSERT INTO clinical_events(patient_id, kind, source, ref, summary)
               VALUES (%s, 'lab_result_received', %s, %s, %s)""",
            (checked.patient_id, lab["org_id"], checked.identifier,
             Jsonb({"observations": checked.counts.get("Observation", 0),
                    "outside_reference_range": checked.abnormal, "synthetic": True})))
    audit(conn, p.username, "gateway.lab_results", checked.patient_id, status="accepted")
    return {"message_id": message_id, "status": "accepted", "forwarded": True,
            "resources": checked.counts, "forwarded_ms": ms}
