"""Telechargement controle du jeu NLM Montgomery County CXR et des poids PSPNet.

Un seul ecrivain, reprise possible (fichiers deja presents et non vides ignores),
manifeste avec sha256 et taille par fichier. Aucune autre source.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

BASE = ("https://data.lhncbc.nlm.nih.gov/public/Tuberculosis-Chest-X-ray-Datasets/"
        "Montgomery-County-CXR-Set/MontgomerySet")
FOLDERS = ["CXR_png", "ManualMask/leftMask", "ManualMask/rightMask", "ClinicalReadings"]
EXTRA = ["NLM-MontgomeryCXRSet-ReadMe.pdf"]
WEIGHTS_URL = ("https://github.com/mlmed/torchxrayvision/releases/download/v1/"
               "pspnet_chestxray_best_model_4.pth")
UA = {"User-Agent": "ezaria-research-pilot/0.5"}


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def _download(url: str, dest: Path, tries: int = 4) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if dest.exists() and dest.stat().st_size > 0:
        return
    tmp = dest.with_suffix(dest.suffix + ".part")
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=300) as r, open(tmp, "wb") as f:
                while chunk := r.read(1 << 20):
                    f.write(chunk)
            tmp.replace(dest)
            return
        except OSError as exc:  # reseau lent : reprise avec attente croissante
            print(f"[retry {i + 1}] {url}: {exc}", flush=True)
            time.sleep(2 ** (i + 1))
    raise RuntimeError(f"echec du telechargement: {url}")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def fetch_montgomery(root: Path) -> dict:
    files: list[tuple[str, str]] = []
    for folder in FOLDERS:
        html = _get(f"{BASE}/{folder}/index.html").decode("utf-8", "replace")
        names = sorted(set(re.findall(r"MCUCXR_\d+_[01]\.(?:png|txt)", html)))
        files += [(f"{BASE}/{folder}/{n}", f"{folder}/{n}") for n in names]
    files += [(f"{BASE}/{n}", n) for n in EXTRA]
    manifest = []
    for k, (url, rel) in enumerate(files, 1):
        dest = root / rel
        _download(url, dest)
        manifest.append({"path": rel, "url": url, "bytes": dest.stat().st_size,
                         "sha256": sha256(dest)})
        if k % 50 == 0:
            print(f"[montgomery] {k}/{len(files)}", flush=True)
    out = {"source": "nlm-montgomery-cxr", "base_url": BASE, "files": len(manifest),
           "bytes": sum(m["bytes"] for m in manifest),
           "retrieved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "items": manifest}
    (root / "manifest.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def fetch_weights(root: Path) -> dict:
    dest = root / "pspnet_chestxray_best_model_4.pth"
    _download(WEIGHTS_URL, dest)
    out = {"url": WEIGHTS_URL, "bytes": dest.stat().st_size, "sha256": sha256(dest)}
    (root / "weights_manifest.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


if __name__ == "__main__":
    what, target = sys.argv[1], Path(sys.argv[2])
    res = fetch_weights(target) if what == "weights" else fetch_montgomery(target)
    print(json.dumps({k: v for k, v in res.items() if k != "items"}))
