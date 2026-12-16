"""Imagerie de recherche (lot 05) exposee a l'application : etudes Orthanc, image rendue,
masques du DICOM SEG et metriques d'evaluation tracees.

Donnees : jeu public NLM Montgomery (patients reels desidentifies, espace MC-####), jamais
relies aux dossiers synthetiques. Lecture seule. Chaque acces est audite.
"""
from __future__ import annotations

import json
import os
import re
import struct
import zlib
from functools import lru_cache
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import psycopg
from fastapi import APIRouter, Depends, HTTPException, Response

from .clinical.access import audit
from .clinical.auth import Principal, require_roles
from .clinical.routes import db

router = APIRouter(prefix="/api/v1/imaging")
reader = require_roles("clinician", "researcher")
STUDY_DESC = "NLM Montgomery CXR - recherche"
ORTHANC_ID = re.compile(r"^[0-9a-f]{8}(-[0-9a-f]{8}){4}$")
NOTICE = ("Jeu de recherche public (NLM Montgomery), patients desidentifies sans lien avec les "
          "dossiers synthetiques. Segmentation experimentale : mesure de contour, aucun diagnostic.")


def _orthanc() -> httpx.Client:
    return httpx.Client(base_url=os.environ.get("ORTHANC_URL", "http://orthanc:8042"),
                        auth=("ezaria", os.environ.get("ORTHANC_PASSWORD", "")), timeout=20)


def _get(c: httpx.Client, path: str, **kw: Any) -> httpx.Response:
    try:
        r = c.get(path, **kw)
        r.raise_for_status()
        return r
    except httpx.HTTPError as exc:
        raise HTTPException(503, {"status": "unavailable",
                                  "reason": f"Orthanc : {type(exc).__name__}"}) from exc


@lru_cache(maxsize=1)
def _evaluation() -> dict[str, Any]:
    path = Path(os.environ.get("IMAGING_EVAL_PATH", "/app/eval/imaging/segmentation_eval.json"))
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def _case_eval(case_id: str) -> dict[str, Any] | None:
    for r in _evaluation().get("cases", []):
        if r["case_id"] == case_id:
            return {k: r[k] for k in ("model", "baseline", "uncertainty", "quality_flags",
                                      "abstain", "label_abnormal", "image_sha256")}
    return None


def _series(c: httpx.Client, study: dict[str, Any]) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for sid in study.get("Series", []):
        s = _get(c, f"/series/{sid}").json()
        mod = s["MainDicomTags"].get("Modality", "")
        out[mod] = {"series": sid, "instance": s["Instances"][0],
                    "description": s["MainDicomTags"].get("SeriesDescription", "")}
    return out


def _study_view(c: httpx.Client, study: dict[str, Any]) -> dict[str, Any]:
    tags, pat = study["MainDicomTags"], study["PatientMainDicomTags"]
    series = _series(c, study)
    case_id = tags.get("StudyID", "")
    return {"id": study["ID"], "study_uid": tags.get("StudyInstanceUID"), "case_id": case_id,
            "pseudo_id": pat.get("PatientID"), "sex": pat.get("PatientSex"),
            "study_date": tags.get("StudyDate") or None,
            "modalities": sorted(series), "has_segmentation": "SEG" in series,
            "segmentation_description": series.get("SEG", {}).get("description"),
            "evaluation": _case_eval(case_id)}


def _research_studies(c: httpx.Client) -> list[dict[str, Any]]:
    studies = _get(c, "/studies", params={"expand": ""}).json()
    return [s for s in studies if s["MainDicomTags"].get("StudyDescription") == STUDY_DESC]


@router.get("/studies")
def list_studies(p: Principal = Depends(reader),
                 conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    with _orthanc() as c:
        views = sorted((_study_view(c, s) for s in _research_studies(c)),
                       key=lambda v: v["case_id"])
    ev = _evaluation()
    audit(conn, p.username, "imaging.list", None, count=len(views))
    return {"notice": NOTICE, "status": "experimental", "studies": views,
            "model": ev.get("provenance"), "dataset": ev.get("dataset"),
            "summary": {k: ev.get("summary", {}).get(k) for k in (
                "model.dice", "baseline.dice", "model.dice_left", "model.dice_right",
                "model.dice.normal", "model.dice.tb", "abstentions",
                "model_better_than_baseline", "seconds_per_image_model")}}


def _study_or_404(c: httpx.Client, sid: str) -> dict[str, Any]:
    if not ORTHANC_ID.match(sid):
        raise HTTPException(404, "etude introuvable")
    r = c.get(f"/studies/{sid}")
    if r.status_code == 404:
        raise HTTPException(404, "etude introuvable")
    study = _get(c, f"/studies/{sid}").json()
    if study["MainDicomTags"].get("StudyDescription") != STUDY_DESC:
        raise HTTPException(404, "etude introuvable")
    return study


@router.get("/studies/{sid}")
def get_study(sid: str, p: Principal = Depends(reader),
              conn: psycopg.Connection = Depends(db)) -> dict[str, Any]:
    with _orthanc() as c:
        view = _study_view(c, _study_or_404(c, sid))
    audit(conn, p.username, "imaging.view", view["pseudo_id"], study=sid)
    return {"notice": NOTICE, "status": "experimental", "study": view,
            "model": _evaluation().get("provenance")}


@router.get("/studies/{sid}/image.png")
def study_image(sid: str, _: Principal = Depends(reader)) -> Response:
    with _orthanc() as c:
        series = _series(c, _study_or_404(c, sid))
        if "DX" not in series:
            raise HTTPException(404, "image absente")
        png = _get(c, f"/instances/{series['DX']['instance']}/rendered",
                   headers={"Accept": "image/png"}).content
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


def png_alpha_mask(mask: np.ndarray) -> bytes:
    """PNG niveaux de gris + alpha (type 4) : blanc, opaque sur le masque."""
    h, w = mask.shape
    la = np.zeros((h, w, 2), np.uint8)
    la[..., 0] = 255
    la[..., 1] = np.where(mask, 255, 0)
    raw = b"".join(b"\x00" + la[y].tobytes() for y in range(h))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 4, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))


def unpack_binary_seg(data: bytes, rows: int, cols: int, frames: int) -> np.ndarray:
    """DICOM SEG BINARY : 1 bit par pixel, bits poids faible d'abord, frames contigues."""
    bits = np.unpackbits(np.frombuffer(data, np.uint8), bitorder="little")
    n = rows * cols * frames
    if bits.size < n:
        raise ValueError("donnees de segmentation tronquees")
    return bits[:n].reshape(frames, rows, cols).astype(bool)


@router.get("/studies/{sid}/mask/{segment}.png")
def study_mask(sid: str, segment: int, _: Principal = Depends(reader)) -> Response:
    with _orthanc() as c:
        series = _series(c, _study_or_404(c, sid))
        if "SEG" not in series:
            raise HTTPException(404, "aucune segmentation publiee (abstention ou non calculee)")
        inst = series["SEG"]["instance"]
        tags = _get(c, f"/instances/{inst}/simplified-tags").json()
        rows, cols = int(tags["Rows"]), int(tags["Columns"])
        frames = int(tags.get("NumberOfFrames", 1))
        if not 1 <= segment <= frames:
            raise HTTPException(404, "segment inconnu")
        seq = _get(c, f"/instances/{inst}/content/5200-9230").json()
        numbers = []
        for i in range(len(seq)):
            ref = _get(c, f"/instances/{inst}/content/5200-9230/{i}/0062-000a/0/0062-000b")
            numbers.append(int.from_bytes(ref.content[:2], "little"))   # VR US, petit-boutiste
        raw = _get(c, f"/instances/{inst}/content/7fe0-0010/0").content
    masks = unpack_binary_seg(raw, rows, cols, frames)
    try:
        frame = numbers.index(segment)
    except ValueError as exc:
        raise HTTPException(404, "segment inconnu") from exc
    return Response(png_alpha_mask(masks[frame]), media_type="image/png",
                    headers={"Cache-Control": "private, max-age=300"})
