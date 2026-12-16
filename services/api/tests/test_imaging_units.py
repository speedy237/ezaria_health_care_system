import struct
import zlib

import numpy as np
import pytest

from ezaria_api.imaging import ORTHANC_ID, png_alpha_mask, unpack_binary_seg


def test_unpack_binary_seg_little_bit_order():
    m = np.zeros((2, 4, 8), bool)
    m[0, 0, 0] = True          # premier pixel de la frame 1
    m[1, 3, 7] = True          # dernier pixel de la frame 2
    packed = np.packbits(m.ravel(), bitorder="little").tobytes()
    assert np.array_equal(unpack_binary_seg(packed, 4, 8, 2), m)
    with pytest.raises(ValueError):
        unpack_binary_seg(packed[:3], 4, 8, 2)


def test_png_alpha_mask_is_valid_png():
    m = np.zeros((3, 5), bool)
    m[1, 2] = True
    png = png_alpha_mask(m)
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    w, h, depth, ctype = struct.unpack(">IIBB", png[16:26])
    assert (w, h, depth, ctype) == (5, 3, 8, 4)
    idat_len = struct.unpack(">I", png[33:37])[0]
    raw = zlib.decompress(png[41:41 + idat_len])
    rows = [raw[i * 11 + 1:(i + 1) * 11] for i in range(3)]
    assert rows[1][2 * 2 + 1] == 255 and rows[0][1] == 0


def test_orthanc_id_pattern_rejects_injection():
    assert ORTHANC_ID.match("3c088fd2-2b637129-00e15aa8-681c00a0-e10579bb")
    assert not ORTHANC_ID.match("../system")
    assert not ORTHANC_ID.match("3c088fd2-2b637129-00e15aa8-681c00a0-e10579bb/../..")
