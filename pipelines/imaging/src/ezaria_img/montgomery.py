"""Lecture du jeu NLM Montgomery County CXR (138 radiographies, 1 par patient).

Donnees de recherche publiques, desidentifiees par la NLM. Jamais reliees a d'autres
dossiers (MULTIMODAL_SPEC) : l'identifiant de cas reste interne au jeu.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

CASE_RE = re.compile(r"MCUCXR_(\d{4})_([01])")


@dataclass(frozen=True)
class Case:
    case_id: str          # ex. MCUCXR_0001_0
    number: str           # 0001
    abnormal: bool        # suffixe 1 = tuberculose selon la NLM
    image: Path
    left_mask: Path       # poumon gauche DU PATIENT (cote droit de l'image)
    right_mask: Path      # poumon droit du patient (cote gauche de l'image)
    reading: Path

    @property
    def pseudo_id(self) -> str:
        return f"MC-{self.number}"


def list_cases(root: Path) -> list[Case]:
    cases = []
    for img in sorted((root / "CXR_png").glob("MCUCXR_*.png")):
        m = CASE_RE.match(img.stem)
        if not m:
            continue
        cases.append(Case(
            case_id=img.stem, number=m.group(1), abnormal=m.group(2) == "1", image=img,
            # Les dossiers NLM sont nommes selon le cote de l'IMAGE (verifie sur les
            # centroides : leftMask est a gauche de l'image = poumon droit du patient).
            left_mask=root / "ManualMask" / "rightMask" / img.name,
            right_mask=root / "ManualMask" / "leftMask" / img.name,
            reading=root / "ClinicalReadings" / f"{img.stem}.txt",
        ))
    return cases


def load_image(path: Path) -> tuple[np.ndarray, int]:
    """Retourne l'image en float32 et la valeur maximale theorique (bits stockes)."""
    im = Image.open(path)
    arr = np.asarray(im)
    if arr.ndim == 3:
        arr = arr[..., :3].mean(axis=2)
    arr = arr.astype(np.float32)
    peak = float(arr.max())
    maxval = 255 if peak <= 255 else (4095 if peak <= 4095 else 65535)
    return arr, maxval


def load_mask(path: Path) -> np.ndarray:
    arr = np.asarray(Image.open(path))
    if arr.ndim == 3:
        arr = arr[..., 0]
    return arr > 0


def read_clinical(path: Path) -> dict:
    """Lecture brute : sexe, age et lecture clinique telles que fournies (donnees non fiables)."""
    if not path.exists():
        return {"available": False}
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    out: dict = {"available": True, "raw": " | ".join(lines)[:500]}
    for ln in lines:
        low = ln.lower()
        if low.startswith("patient's sex") or low.startswith("patient sex"):
            out["sex"] = ln.split(":", 1)[-1].strip()
        elif low.startswith("patient's age") or low.startswith("patient age"):
            out["age"] = ln.split(":", 1)[-1].strip()
    findings = [ln for ln in lines if not re.match(r"(?i)patient'?s? (sex|age)", ln)]
    out["reading"] = " ".join(findings)[:300]
    return out
