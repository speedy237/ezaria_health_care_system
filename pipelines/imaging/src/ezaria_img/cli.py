"""CLI ezaria-img : evaluate | publish | fuse.

Tous les resultats sont marques EXPERIMENTAL ; ce module ne produit aucun diagnostic.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import platform
import sys
import time
from importlib import metadata
from pathlib import Path

import numpy as np

from . import montgomery as mc
from .fusion import Evidence, fuse
from .metrics import dice, iou, summarize
from .segment import MODEL_NAME, PSPNetSegmenter, baseline_segment, quality_flags

PIXEL_SPACING_MM = 0.0875   # ReadMe NLM


def _repo() -> Path:
    return Path(__file__).resolve().parents[4]


def _weights_sha(weights_dir: Path) -> str:
    man = weights_dir / "weights_manifest.json"
    return json.loads(man.read_text())["sha256"] if man.exists() else "inconnu"


def _file_sha(data: Path) -> dict[str, str]:
    man = data / "manifest.json"
    if not man.exists():
        return {}
    return {i["path"]: i["sha256"] for i in json.loads(man.read_text())["items"]}


def provenance(weights_dir: Path) -> dict:
    return {"model": MODEL_NAME, "torchxrayvision": metadata.version("torchxrayvision"),
            "torch": metadata.version("torch"), "weights_sha256": _weights_sha(weights_dir),
            "weights_training_data": "ChestX-Det (Apache-2.0), sans image Montgomery",
            "preprocessing": "remplissage carre, 512 px, normalisation [-1024,1024], seuil 0.5",
            "evaluation_resolution": "resolution d'origine (masques NLM)",
            "status": "EXPERIMENTAL - non valide cliniquement"}


def score(pred, gt_l, gt_r) -> dict:
    gt = np.logical_or(gt_l, gt_r)
    return {"dice": round(dice(pred.both, gt), 4), "iou": round(iou(pred.both, gt), 4),
            "dice_left": round(dice(pred.left, gt_l), 4),
            "dice_right": round(dice(pred.right, gt_r), 4)}


def cmd_evaluate(a) -> int:
    data, wdir, out = Path(a.data), Path(a.weights), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    cases = mc.list_cases(data)[: a.limit or None]
    if not cases:
        print("aucun cas trouve", file=sys.stderr)
        return 2
    seg = PSPNetSegmenter(wdir)
    shas = _file_sha(data)
    rows, t_model = [], []
    for k, c in enumerate(cases, 1):
        img, maxval = mc.load_image(c.image)
        gl, gr = mc.load_mask(c.left_mask), mc.load_mask(c.right_mask)
        t0 = time.perf_counter()
        pm = seg(img, maxval)
        t_model.append(time.perf_counter() - t0)
        pb = baseline_segment(img, maxval)
        flags = quality_flags(pm)
        rows.append({"case_id": c.case_id, "pseudo_id": c.pseudo_id,
                     "label_abnormal": c.abnormal,
                     "image_sha256": shas.get(f"CXR_png/{c.image.name}", "inconnu"),
                     "shape": list(img.shape), "bits_max": maxval,
                     "model": score(pm, gl, gr), "baseline": score(pb, gl, gr),
                     "uncertainty": pm.uncertainty(), "quality_flags": flags,
                     "abstain": bool(flags), "seconds_model": round(t_model[-1], 2)})
        if k % 10 == 0 or k == len(cases):
            print(f"[evaluate] {k}/{len(cases)} dice modele={rows[-1]['model']['dice']}",
                  flush=True)
    report = {"task": "segmentation pulmonaire, radiographie thoracique de face",
              "dataset": {"name": "NLM Montgomery County CXR Set", "cases": len(rows),
                          "unit": "1 image = 1 patient (pas de fuite inter-patient)",
                          "license": "public NLM, aucune licence explicite : recherche, citation"},
              "provenance": provenance(wdir),
              "host": {"cpu": platform.processor(), "threads": 4, "device": "cpu"},
              "summary": {}}
    for who in ("model", "baseline"):
        for metric in ("dice", "iou", "dice_left", "dice_right"):
            report["summary"][f"{who}.{metric}"] = summarize([r[who][metric] for r in rows])
        for lab, name in ((False, "normal"), (True, "tb")):
            report["summary"][f"{who}.dice.{name}"] = summarize(
                [r[who]["dice"] for r in rows if r["label_abnormal"] is lab])
    kept = [r for r in rows if not r["abstain"]]
    report["summary"]["model.dice.sans_abstention"] = summarize([r["model"]["dice"] for r in kept])
    report["summary"]["abstentions"] = len(rows) - len(kept)
    report["summary"]["model_better_than_baseline"] = sum(
        r["model"]["dice"] > r["baseline"]["dice"] for r in rows)
    report["summary"]["seconds_per_image_model"] = summarize(t_model)
    (out / "segmentation_eval.json").write_text(
        json.dumps({**report, "cases": rows}, indent=1), encoding="utf-8")
    with open(out / "segmentation_per_patient.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["case_id", "label_abnormal", "dice_model", "iou_model", "dice_left",
                    "dice_right", "dice_baseline", "uncertain_fraction", "abstain", "flags"])
        for r in rows:
            w.writerow([r["case_id"], int(r["label_abnormal"]), r["model"]["dice"],
                        r["model"]["iou"], r["model"]["dice_left"], r["model"]["dice_right"],
                        r["baseline"]["dice"], r["uncertainty"].get("uncertain_fraction"),
                        int(r["abstain"]), "; ".join(r["quality_flags"])])
    print(json.dumps(report["summary"], indent=1))
    return 0


def _orthanc_auth() -> tuple[str, str]:
    pw = os.environ.get("ORTHANC_PASSWORD")
    if not pw:
        env = _repo() / ".env"
        for ln in env.read_text(encoding="utf-8").splitlines() if env.exists() else []:
            if ln.startswith("ORTHANC_PASSWORD="):
                pw = ln.split("=", 1)[1].strip()
    if not pw:
        raise SystemExit("ORTHANC_PASSWORD introuvable (lancer scripts/init-env.ps1)")
    return ("ezaria", pw)


def cmd_publish(a) -> int:
    from .dicomio import make_dx, make_seg, stow

    data, wdir = Path(a.data), Path(a.weights)
    cases = mc.list_cases(data)
    pick = [c for c in cases if not c.abnormal][: a.per_class] + \
           [c for c in cases if c.abnormal][: a.per_class]
    if a.case:
        pick = [c for c in cases if c.case_id in a.case]
    seg = PSPNetSegmenter(wdir)
    prov = provenance(wdir)
    auth = _orthanc_auth()
    published = []
    for c in pick:
        img, maxval = mc.load_image(c.image)
        clin = mc.read_clinical(c.reading)
        res = seg(img, maxval)
        dx = make_dx(c.case_id, c.pseudo_id, img, maxval, PIXEL_SPACING_MM, clin)
        datasets = [dx]
        flags = quality_flags(res)
        if not flags:   # overlay seulement si un resultat exploitable existe
            datasets.append(make_seg(dx, res.left, res.right, algo_name=MODEL_NAME,
                                     algo_version=prov["torchxrayvision"],
                                     weights_sha=prov["weights_sha256"], case_id=c.case_id))
        r = stow(a.orthanc_url, auth, datasets)
        published.append({"case_id": c.case_id, "study_uid": dx.StudyInstanceUID,
                          "seg": len(datasets) == 2, "flags": flags, **r})
        print(f"[publish] {c.case_id} seg={len(datasets) == 2} {r}", flush=True)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "published_studies.json").write_text(
        json.dumps({"orthanc": a.orthanc_url, "provenance": prov, "studies": published},
                   indent=1), encoding="utf-8")
    return 0


def cmd_fuse(a) -> int:
    data = Path(a.data)
    ev_path = Path(a.eval)
    rows = {r["case_id"]: r for r in json.loads(ev_path.read_text(encoding="utf-8"))["cases"]}
    c = next((c for c in mc.list_cases(data) if c.case_id == a.case), None)
    if c is None:
        print("cas inconnu", file=sys.stderr)
        return 2
    clin = mc.read_clinical(c.reading)
    evidence = []
    r = rows.get(c.case_id)
    if r:
        evidence.append(Evidence(
            c.pseudo_id, "NLM-MONTGOMERY-CXR", "imagerie", None,
            f"{MODEL_NAME} sur {c.image.name} (sha256 {r['image_sha256'][:12]})",
            "abstention" if r["abstain"] else "disponible",
            "; ".join(r["quality_flags"]) or
            f"segmentation pulmonaire, Dice vs contour NLM {r['model']['dice']}",
            {"label_abnormal": c.abnormal, "uncertainty": r["uncertainty"]}))
    if clin.get("available"):
        evidence.append(Evidence(
            c.pseudo_id, "NLM-MONTGOMERY-CXR", "lecture_clinique", None,
            f"ClinicalReadings/{c.reading.name} (texte source, donnees non fiables)",
            "disponible", clin.get("reading", ""),
            {"sex": (clin.get("sex") or "")[:1].upper() or None, "age": clin.get("age")}))
    rep = fuse(c.pseudo_id, "NLM-MONTGOMERY-CXR", evidence)
    print(json.dumps(rep.to_dict(), indent=1, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> int:
    root = _repo()
    p = argparse.ArgumentParser(prog="ezaria-img")
    p.add_argument("--data", default=str(root / "data/bronze/imaging/montgomery"))
    p.add_argument("--weights", default=str(root / "artifacts/models/torchxrayvision"))
    sub = p.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("evaluate")
    e.add_argument("--out", default=str(root / "docs/evaluation/lot05"))
    e.add_argument("--limit", type=int, default=0)
    pb = sub.add_parser("publish")
    pb.add_argument("--orthanc-url", default="http://127.0.0.1:8042")
    pb.add_argument("--per-class", type=int, default=6)
    pb.add_argument("--case", nargs="*")
    pb.add_argument("--out", default=str(root / "docs/evaluation/lot05"))
    f = sub.add_parser("fuse")
    f.add_argument("--case", required=True)
    f.add_argument("--eval", default=str(root / "docs/evaluation/lot05/segmentation_eval.json"))
    a = p.parse_args(argv)
    return {"evaluate": cmd_evaluate, "publish": cmd_publish, "fuse": cmd_fuse}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
