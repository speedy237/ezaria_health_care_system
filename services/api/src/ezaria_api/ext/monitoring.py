"""Surveillance SIMULEE (lot 06) : relecture de constantes synthetiques et evenements marques.

Aucun appareil, aucune mesure reelle. Pour chaque patient synthetique, un scenario de 30 minutes
(un echantillon toutes les 10 s) est genere de facon deterministe a partir de son identifiant,
puis rejoue en flux SSE a vitesse acceleree. Des regles de demonstration (seuils fixes, non
valides cliniquement) produisent des evenements « simules » : ce ne sont pas des alarmes.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import random
import time
from collections.abc import AsyncIterator, Iterator
from dataclasses import dataclass
from typing import Any

import psycopg
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from ..clinical.access import require_patient
from ..clinical.auth import Principal, require_roles
from ..clinical.routes import PatientId, db
from .features import require

router = APIRouter(prefix="/api/v1/patients", dependencies=[Depends(require("monitoring"))])
clinician = require_roles("clinician")

STEP_S = 10
SAMPLES = 180          # 30 minutes simulees
NOTICE = ("Constantes SYNTHETIQUES rejouees (aucun appareil). Seuils de demonstration non "
          "valides cliniquement : les evenements ne sont pas des alarmes.")
# (cle, seuil, sens, nombre d'echantillons consecutifs)
RULES = [
    ("spo2_low", "spo2", 90.0, "below", 3),
    ("heart_rate_high", "heart_rate", 120.0, "above", 3),
    ("resp_rate_high", "resp_rate", 24.0, "above", 3),
]


def scenario(patient_id: str) -> Iterator[dict[str, Any]]:
    """Serie deterministe. Un patient sur deux (selon son empreinte) presente un episode de
    desaturation avec tachycardie entre les minutes 12 et 17."""
    seed = int(hashlib.sha256(patient_id.encode()).hexdigest()[:12], 16)
    rng = random.Random(seed)
    episode = seed % 2 == 0
    hr0, spo0, rr0, sbp0 = rng.uniform(64, 84), rng.uniform(96, 98.5), rng.uniform(13, 17), \
        rng.uniform(112, 132)
    for i in range(SAMPLES):
        t = i * STEP_S
        k = 0.0
        if episode and 720 <= t <= 1020:
            k = min(1.0, (t - 720) / 120, (1020 - t) / 90)
        yield {"t": t,
               "heart_rate": round(hr0 + 48 * k + rng.gauss(0, 2.2), 1),
               "spo2": round(min(100.0, spo0 - 10 * k + rng.gauss(0, 0.5)), 1),
               "resp_rate": round(rr0 + 11 * k + rng.gauss(0, 0.9), 1),
               "systolic_bp": round(sbp0 - 8 * k + rng.gauss(0, 3.0), 1)}


@dataclass
class Detector:
    """Regles a seuil avec persistance ; un evenement a l'entree et a la sortie d'un etat."""

    def __post_init__(self) -> None:
        self.streak = {r[0]: 0 for r in RULES}
        self.active = {r[0]: False for r in RULES}

    def feed(self, sample: dict[str, Any]) -> list[dict[str, Any]]:
        out = []
        for key, var, thr, sense, n in RULES:
            v = sample[var]
            hit = v < thr if sense == "below" else v > thr
            self.streak[key] = self.streak[key] + 1 if hit else 0
            if not self.active[key] and self.streak[key] >= n:
                self.active[key] = True
                out.append({"rule": key, "state": "start", "t": sample["t"], "value": v,
                            "threshold": thr, "simulated": True})
            elif self.active[key] and not hit:
                self.active[key] = False
                out.append({"rule": key, "state": "end", "t": sample["t"], "value": v,
                            "threshold": thr, "simulated": True})
        return out


def replay_events(patient_id: str) -> list[dict[str, Any]]:
    d = Detector()
    return [e for s in scenario(patient_id) for e in d.feed(s)]


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


async def _stream(patient_id: str, interval_ms: int, limit: int) -> AsyncIterator[str]:
    yield _sse("meta", {"patient_id": patient_id, "step_s": STEP_S, "samples": min(limit, SAMPLES),
                        "interval_ms": interval_ms, "notice": NOTICE, "simulated": True})
    d = Detector()
    for i, s in enumerate(scenario(patient_id)):
        if i >= limit:
            break
        t0 = time.perf_counter_ns()
        events = d.feed(s)
        detect_us = (time.perf_counter_ns() - t0) // 1000
        yield _sse("sample", s)
        for e in events:
            yield _sse("event", {**e, "detect_us": detect_us})
        await asyncio.sleep(interval_ms / 1000)
    yield _sse("end", {"simulated": True})


@router.get("/{patient_id}/monitoring/stream")
def monitoring_stream(patient_id: PatientId,
                      interval_ms: int = Query(250, ge=0, le=5000),
                      limit: int = Query(SAMPLES, ge=1, le=SAMPLES),
                      p: Principal = Depends(clinician),
                      conn: psycopg.Connection = Depends(db)) -> StreamingResponse:
    require_patient(conn, p, patient_id, "patient.monitoring")
    return StreamingResponse(_stream(patient_id, interval_ms, limit),
                             media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


@router.get("/{patient_id}/events")
def patient_events(patient_id: PatientId, p: Principal = Depends(clinician),
                   conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    """Arrivees de resultats (gateway) et resume des evenements simules du scenario."""
    require_patient(conn, p, patient_id, "patient.events")
    rows = conn.execute(
        """SELECT id, kind, source, ref, summary, created_at FROM clinical_events
           WHERE patient_id = %s ORDER BY id DESC LIMIT 50""", (patient_id,)).fetchall()
    return {"patient_id": patient_id, "data_mode": "synthetic-only", "notice": NOTICE,
            "events": [{**r, "created_at": r["created_at"].isoformat()} for r in rows],
            "monitoring_scenario_events": replay_events(patient_id)}
