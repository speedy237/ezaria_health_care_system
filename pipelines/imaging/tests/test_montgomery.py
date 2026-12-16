import numpy as np
import pytest
from PIL import Image

from ezaria_img import montgomery as mc


@pytest.fixture
def tree(tmp_path):
    for d in ("CXR_png", "ManualMask/leftMask", "ManualMask/rightMask", "ClinicalReadings"):
        (tmp_path / d).mkdir(parents=True)
    img = np.zeros((40, 60), np.uint8)
    Image.fromarray(img).save(tmp_path / "CXR_png/MCUCXR_0007_1.png")
    left_img = img.copy()
    left_img[:, :20] = 255           # cote gauche de l'image
    Image.fromarray(left_img).save(tmp_path / "ManualMask/leftMask/MCUCXR_0007_1.png")
    right_img = img.copy()
    right_img[:, 40:] = 255
    Image.fromarray(right_img).save(tmp_path / "ManualMask/rightMask/MCUCXR_0007_1.png")
    (tmp_path / "ClinicalReadings/MCUCXR_0007_1.txt").write_text(
        "Patient's Sex: M\nPatient's Age: 045Y\nright upper lobe infiltrate\n")
    return tmp_path


def test_case_parsing_and_patient_laterality(tree):
    (c,) = mc.list_cases(tree)
    assert c.case_id == "MCUCXR_0007_1" and c.abnormal and c.pseudo_id == "MC-0007"
    # poumon gauche du patient = cote droit de l'image = dossier rightMask
    assert np.argwhere(mc.load_mask(c.left_mask))[:, 1].mean() > 30
    assert np.argwhere(mc.load_mask(c.right_mask))[:, 1].mean() < 30


def test_clinical_reading_is_parsed_raw(tree):
    (c,) = mc.list_cases(tree)
    r = mc.read_clinical(c.reading)
    assert r["sex"] == "M" and r["age"] == "045Y"
    assert r["reading"] == "right upper lobe infiltrate"
    assert mc.read_clinical(tree / "absent.txt") == {"available": False}


def test_load_image_detects_bit_depth(tree):
    arr, maxval = mc.load_image(tree / "CXR_png/MCUCXR_0007_1.png")
    assert maxval == 255 and arr.dtype == np.float32
