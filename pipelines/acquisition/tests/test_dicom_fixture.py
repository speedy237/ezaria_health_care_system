from pathlib import Path

import pytest

pydicom = pytest.importorskip("pydicom")

from ezaria_acq.dicom_fixture import build_phantom
from ezaria_acq.storage import sha256_file


def test_phantom_is_valid_synthetic_and_deterministic(tmp_path: Path) -> None:
    a = build_phantom(tmp_path / "a.dcm")
    b = build_phantom(tmp_path / "b.dcm")
    assert sha256_file(a) == sha256_file(b)
    ds = pydicom.dcmread(a)
    assert ds.PatientName == "SYNTHETIC^PHANTOM"
    assert "SYNTHETIC" in ds.ImageComments
    assert ds.pixel_array.shape == (128, 128)
    assert ds.pixel_array.min() == -1000 and ds.pixel_array.max() == 300
