import numpy as np
import pydicom

from ezaria_img.dicomio import ISSUER, make_dx, make_seg, to_bytes, uid_from


def test_dx_and_seg_are_valid_and_traceable():
    img = np.random.default_rng(0).integers(0, 4095, (2000, 1600)).astype(np.float32)
    dx = make_dx("MCUCXR_0001_0", "MC-0001", img, 4095, 0.0875, {"sex": "F"})
    assert max(dx.Rows, dx.Columns) == 1024
    assert dx.IssuerOfPatientID == ISSUER and dx.StudyDate == ""
    assert float(dx.PixelSpacing[0]) > 0.0875
    back = pydicom.dcmread(__import__("io").BytesIO(to_bytes(dx)))
    assert back.pixel_array.shape == (dx.Rows, dx.Columns)
    m = np.zeros(img.shape, bool)
    m[500:1500, 200:700] = True
    seg = make_seg(dx, m, m[:, ::-1], algo_name="m", algo_version="1", weights_sha="ab" * 32,
                   case_id="MCUCXR_0001_0")
    assert seg.Modality == "SEG" and len(seg.SegmentSequence) == 2
    plane = seg.SharedFunctionalGroupsSequence[0].PlaneOrientationSequence[0]
    assert list(plane.ImageOrientationPatient) == [1, 0, 0, 0, 1, 0]
    assert seg.StudyInstanceUID == dx.StudyInstanceUID
    assert "EXPERIMENTAL" in seg.SeriesDescription
    assert uid_from("a") == uid_from("a") != uid_from("b")
