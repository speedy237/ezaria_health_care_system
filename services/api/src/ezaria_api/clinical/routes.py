"""Routes /api/v1/me et /api/v1/patients (RBAC par patient, audit, donnees synthetiques)."""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Annotated, Any, Literal

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Path, Query
from psycopg.rows import dict_row
from pydantic import BaseModel, Field

from . import fhir, record, trials
from .access import assigned_patients, audit, establishments_of, require_patient
from .auth import Principal, current_principal, require_roles

router = APIRouter(prefix="/api/v1")
PILOT = os.environ.get("EZARIA_PILOT_STATUS", "research-pilot-not-a-medical-device")
clinician = require_roles("clinician")
# Identifiants valides avant tout acces base ou FHIR (lot 08 : un octet nul donnait HTTP 500).
PatientId = Annotated[str, Path(pattern=r"^[A-Za-z0-9.-]{1,64}$")]
NctId = Annotated[str, Path(pattern=r"^NCT[0-9]{8}$")]


def db() -> Iterator[psycopg.Connection]:
    from ..main import database_url

    with psycopg.connect(database_url(), row_factory=dict_row, connect_timeout=3) as conn:
        yield conn


def _fhir_guard(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except fhir.FhirUnavailable as exc:
        raise HTTPException(503, {"status": "unavailable", "reason": str(exc)}) from exc


def _envelope(**body: Any) -> dict[str, Any]:
    return {"pilot_status": PILOT, "data_mode": "synthetic-only", **body}


@router.get("/me")
def me(p: Principal = Depends(current_principal),
       conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    return {"username": p.username, "roles": sorted(p.roles),
            "establishments": establishments_of(conn, p.username)}


@router.get("/patients")
def list_patients(p: Principal = Depends(clinician),
                  conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    ids = assigned_patients(conn, p)
    audit(conn, p.username, "patient.list", None, count=len(ids))
    out = []
    for pid in ids:
        res = _fhir_guard(record.patient, pid)
        out.append(record.demographics(res) if res else
                   {"id": pid, "status": "absent du serveur FHIR (charger avec fhir-load)"})
    return _envelope(patients=out)


@router.get("/patients/{pid}")
def get_patient(pid: PatientId, p: Principal = Depends(clinician),
                conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    require_patient(conn, p, pid, "patient.read")
    res = _fhir_guard(record.patient, pid)
    if not res:
        raise HTTPException(404, "patient absent du serveur FHIR")
    return _envelope(patient=record.demographics(res))


@router.get("/patients/{pid}/timeline")
def get_timeline(pid: PatientId, types: list[str] | None = Query(None),
                 limit: int = Query(200, ge=1, le=2000), p: Principal = Depends(clinician),
                 conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    require_patient(conn, p, pid, "patient.timeline")
    bad = set(types or []) - set(record.TIMELINE_TYPES)
    if bad:
        raise HTTPException(422, f"types inconnus : {sorted(bad)}")
    return _envelope(patient_id=pid, **_fhir_guard(record.timeline, pid, types, limit))


@router.get("/patients/{pid}/labs")
def get_labs(pid: PatientId, code: str | None = Query(None, max_length=64),
             limit: int = Query(500, ge=0, le=5000), p: Principal = Depends(clinician),
             conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    require_patient(conn, p, pid, "patient.labs")
    return _envelope(patient_id=pid, **_fhir_guard(record.labs, pid, code, limit))


@router.get("/patients/{pid}/summary")
def get_summary(pid: PatientId, p: Principal = Depends(clinician),
                conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    require_patient(conn, p, pid, "patient.summary")
    res = _fhir_guard(record.patient, pid)
    if not res:
        raise HTTPException(404, "patient absent du serveur FHIR")
    return _envelope(**_fhir_guard(record.summary, pid, res))


@router.get("/patients/{pid}/trials")
def get_trials(pid: PatientId, p: Principal = Depends(clinician),
               conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    require_patient(conn, p, pid, "patient.trials")
    res = _fhir_guard(record.patient, pid)
    if not res:
        raise HTTPException(404, "patient absent du serveur FHIR")
    s = _fhir_guard(record.summary, pid, res)
    return _envelope(
        patient_id=pid,
        method="recoupement lexical problemes actifs / pathologies de l'essai (corpus local, "
               "25 essais) ; aucune eligibilite calculee",
        candidates=trials.candidates(conn, s["active_conditions"]),
        reviews=trials.reviews(conn, pid),
        safety="Liste d'essais a examiner par un professionnel. Le systeme ne determine pas "
               "l'eligibilite et ne recommande aucune inclusion.")


class Review(BaseModel):
    decision: Literal["to_discuss", "not_relevant", "needs_information"]
    note: str | None = Field(default=None, max_length=2000)


@router.post("/patients/{pid}/trials/{nct}/reviews", status_code=201)
def post_review(pid: PatientId, nct: NctId, body: Review, p: Principal = Depends(clinician),
                conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    require_patient(conn, p, pid, "trial.review")
    try:
        out = trials.add_review(conn, pid, nct, p.username, body.decision, body.note)
    except KeyError as exc:
        raise HTTPException(404, "essai absent du corpus") from exc
    audit(conn, p.username, "trial.review.created", pid, nct_id=nct, decision=body.decision)
    return _envelope(review=out)
