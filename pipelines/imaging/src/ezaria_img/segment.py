"""Segmentation pulmonaire : modele PSPNet (TorchXRayVision, ChestX-Det) et methode de base.

Pretraitement : remplissage en carre (pas de recadrage, pour ne pas couper les culs-de-sac),
redimensionnement 512, normalisation [-1024, 1024] attendue par TorchXRayVision.
La prediction est ramenee a la resolution d'origine avant toute mesure.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from skimage import filters, measure, morphology
from skimage.transform import resize

MODEL_NAME = "torchxrayvision.chestx_det.PSPNet"
LEFT, RIGHT = "Left Lung", "Right Lung"
UNCERTAIN_LOW, UNCERTAIN_HIGH = 0.3, 0.7


def pad_square(img: np.ndarray, fill: float) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    h, w = img.shape
    s = max(h, w)
    top, left = (s - h) // 2, (s - w) // 2
    out = np.full((s, s), fill, dtype=img.dtype)
    out[top:top + h, left:left + w] = img
    return out, (top, left, h, w)


def unpad(sq: np.ndarray, box: tuple[int, int, int, int], order: int) -> np.ndarray:
    top, left, h, w = box
    s = max(h, w)
    full = resize(sq, (s, s), order=order, preserve_range=True, anti_aliasing=False)
    return full[top:top + h, left:left + w]


@dataclass
class LungResult:
    left: np.ndarray          # masque booleen, poumon gauche du patient
    right: np.ndarray
    prob_left: np.ndarray | None = None   # probabilites a 512 (pour l'incertitude)
    prob_right: np.ndarray | None = None

    @property
    def both(self) -> np.ndarray:
        return np.logical_or(self.left, self.right)

    def uncertainty(self) -> dict:
        if self.prob_left is None:
            return {"available": False, "reason": "methode deterministe sans probabilites"}
        p = np.maximum(self.prob_left, self.prob_right)
        region = p > 0.1
        unc = np.logical_and(p > UNCERTAIN_LOW, p < UNCERTAIN_HIGH)
        frac = float(unc.sum() / max(region.sum(), 1))
        return {"available": True, "uncertain_fraction": round(frac, 4),
                "definition": f"part des pixels pulmonaires candidats avec "
                              f"{UNCERTAIN_LOW} < p < {UNCERTAIN_HIGH}"}


class PSPNetSegmenter:
    def __init__(self, weights_dir: Path):
        import torch
        import torchxrayvision as xrv

        self.torch = torch
        self.xrv = xrv
        torch.set_num_threads(4)
        self.model = xrv.baseline_models.chestx_det.PSPNet(cache_dir=str(weights_dir))
        self.model.eval()
        self.i_left = self.model.targets.index(LEFT)
        self.i_right = self.model.targets.index(RIGHT)

    def __call__(self, img: np.ndarray, maxval: int) -> LungResult:
        x = self.xrv.datasets.normalize(img, maxval)          # [-1024, 1024]
        sq, box = pad_square(x, fill=-1024.0)
        sq512 = resize(sq, (512, 512), order=1, preserve_range=True, anti_aliasing=True)
        t = self.torch.from_numpy(sq512.astype(np.float32))[None, None]
        with self.torch.no_grad():
            prob = self.torch.sigmoid(self.model(t))[0].numpy()
        pl, pr = prob[self.i_left], prob[self.i_right]
        left = unpad(pl, box, order=1) > 0.5
        right = unpad(pr, box, order=1) > 0.5
        return LungResult(left=left, right=right, prob_left=pl, prob_right=pr)


def baseline_segment(img: np.ndarray, maxval: int) -> LungResult:
    """Methode de base sans apprentissage : seuil d'Otsu + morphologie + 2 plus grandes
    composantes sombres internes au thorax, separees par la ligne mediane."""
    h, w = img.shape
    scale = 512 / max(h, w)
    small = resize(img / maxval, (int(h * scale), int(w * scale)), anti_aliasing=True)
    dark = small < filters.threshold_otsu(small)
    # retirer le fond relie aux bords (air hors du corps)
    lab = measure.label(dark)
    border = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])))
    inner = np.isin(lab, [v for v in np.unique(lab) if v not in border and v != 0])
    inner = morphology.opening(inner, morphology.disk(3))
    inner = morphology.remove_small_holes(inner, max_size=500)
    lab = measure.label(inner)
    regions = sorted(measure.regionprops(lab), key=lambda r: r.area, reverse=True)[:2]
    mid = small.shape[1] / 2
    left_s = np.zeros_like(inner)
    right_s = np.zeros_like(inner)
    for r in regions:
        target = left_s if r.centroid[1] > mid else right_s   # gauche du patient = droite image
        target[lab == r.label] = True
    left = resize(left_s.astype(float), (h, w), order=0) > 0.5
    right = resize(right_s.astype(float), (h, w), order=0) > 0.5
    return LungResult(left=left, right=right)


def quality_flags(res: LungResult) -> list[str]:
    """Controles simples declenchant l'abstention ; ils ne jugent pas la pathologie."""
    flags = []
    h, w = res.left.shape
    total = h * w
    for name, m in (("gauche", res.left), ("droit", res.right)):
        frac = m.sum() / total
        if frac < 0.02:
            flags.append(f"poumon {name} absent ou tres petit ({frac:.3f} de l'image)")
        else:
            n = measure.label(m).max()
            if n > 3:
                flags.append(f"poumon {name} fragmente ({n} morceaux)")
    if res.left.any() and res.right.any():
        cl = np.argwhere(res.left)[:, 1].mean()
        cr = np.argwhere(res.right)[:, 1].mean()
        if cl < cr:
            flags.append("lateralite incoherente (gauche et droit inverses)")
    u = res.uncertainty()
    if u.get("available") and u["uncertain_fraction"] > 0.15:
        flags.append(f"incertitude elevee ({u['uncertain_fraction']:.2f})")
    return flags
