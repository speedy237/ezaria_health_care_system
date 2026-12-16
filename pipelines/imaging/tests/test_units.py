import numpy as np
import pytest

from ezaria_img.fusion import Evidence, fuse
from ezaria_img.metrics import dice, iou, summarize
from ezaria_img.segment import LungResult, baseline_segment, pad_square, quality_flags, unpad

ISS = "NLM-MONTGOMERY-CXR"


def phantom(h=600, w=500):
    """Thorax synthetique : corps clair, deux 'poumons' sombres, fond d'air sombre."""
    img = np.full((h, w), 200.0)
    yy, xx = np.mgrid[:h, :w]
    body = ((yy - h / 2) / (h * 0.45)) ** 2 + ((xx - w / 2) / (w * 0.45)) ** 2 < 1
    img[body] = 2500
    right = ((yy - h / 2) / (h * 0.28)) ** 2 + ((xx - w * 0.32) / (w * 0.11)) ** 2 < 1
    left = ((yy - h / 2) / (h * 0.28)) ** 2 + ((xx - w * 0.68) / (w * 0.11)) ** 2 < 1
    img[right | left] = 600
    return img, left, right   # left = gauche du patient = droite de l'image


def test_dice_iou_basics():
    a = np.zeros((10, 10), bool)
    a[:5] = True
    assert dice(a, a) == 1.0 and iou(a, a) == 1.0
    assert dice(a, ~a) == 0.0
    assert dice(np.zeros((3, 3)), np.zeros((3, 3))) == 1.0
    b = np.zeros_like(a)
    b[:, :5] = True
    assert dice(a, b) == pytest.approx(0.5)
    assert iou(a, b) == pytest.approx(25 / 75)


def test_summarize_ci_contains_mean():
    s = summarize([0.9, 0.95, 0.97, 0.8])
    assert s["n"] == 4 and s["ci95_mean"][0] <= s["mean"] <= s["ci95_mean"][1]
    assert summarize([]) == {"n": 0}


def test_pad_unpad_roundtrip_preserves_geometry():
    img = np.zeros((300, 200))
    img[100:150, 20:60] = 1
    sq, box = pad_square(img, 0)
    assert sq.shape == (300, 300)
    back = unpad(sq, box, order=0)
    assert back.shape == img.shape and np.array_equal(back > 0.5, img > 0.5)


def test_baseline_finds_both_lungs_with_laterality():
    img, left, right = phantom()
    res = baseline_segment(img, 4095)
    assert dice(res.left, left) > 0.9 and dice(res.right, right) > 0.9
    assert quality_flags(res) == []


def test_quality_flags_abstain_on_missing_lung_and_inverted_sides():
    _, left, right = phantom()
    missing = LungResult(left=left, right=np.zeros_like(right))
    assert any("absent" in f for f in quality_flags(missing))
    assert any("lateralite" in f for f in quality_flags(LungResult(left=right, right=left)))


def test_quality_flags_high_uncertainty():
    _, left, right = phantom()
    p = np.full((64, 64), 0.5)
    res = LungResult(left=left, right=right, prob_left=p, prob_right=p)
    assert any("incertitude" in f for f in quality_flags(res))


def ev(mod, status="disponible", pid="MC-0001", iss=ISS, date=None, summary="x", **data):
    return Evidence(pid, iss, mod, date, "src", status, summary, data)


def test_fusion_refuses_cross_namespace_join():
    rep = fuse("MC-0001", ISS, [ev("imagerie"), ev("biologie", pid="7f8e9cef", iss="synthea")])
    assert len(rep.rejected) == 1 and "jointure refusee" in rep.rejected[0]
    assert all(e["modality"] != "biologie" for v in rep.by_date.values() for e in v)


def test_fusion_missing_modalities_and_unknown_date():
    rep = fuse("MC-0001", ISS, [ev("imagerie")])
    assert rep.missing_modalities == ["lecture_clinique", "biologie"]
    assert list(rep.by_date) == ["date absente de la source"]
    assert rep.abstain is False


def test_fusion_abstains_without_usable_evidence():
    rep = fuse("MC-0001", ISS, [ev("imagerie", status="abstention", summary="poumon absent")])
    assert rep.abstain is True
    assert any("abstention" in d for d in rep.discordances)
    assert fuse("MC-0001", ISS, []).abstain is True


def test_fusion_orders_by_date_and_flags_discordances():
    rep = fuse("P1", "synthea", [
        ev("biologie", pid="P1", iss="synthea", date="2026-02-01"),
        ev("imagerie", pid="P1", iss="synthea", date="2025-01-01", sex="F"),
        ev("lecture_clinique", pid="P1", iss="synthea", date="2025-01-01", sex="M"),
    ])
    assert list(rep.by_date) == ["2025-01-01", "2026-02-01"]
    assert any("sexe" in d for d in rep.discordances)
