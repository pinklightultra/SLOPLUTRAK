"""End-to-end offline tests for build_tap_tempo.build() with a synthetic PGM.

No stock Yamaha firmware is required: the PGM is constructed around the same
synthetic patchable image used in test_patch_core, then the full
container -> decompress -> patch -> recompress -> validate path is exercised.
"""
import struct

import pytest

import patch_core as pc
from build_tap_tempo import (
    CHECKSUM, PAYLOAD_LEN, STREAM, STREAM_LEN, build,
)
from lzss_codec import decode, encode
from test_patch_core import synthetic_image


def make_stock_pgm(image: bytes) -> bytes:
    stream = encode(image)
    header = bytearray(STREAM)
    header[0:7] = b"Program"
    header[0x18:0x18 + 6] = b"2.00.2"
    struct.pack_into("<I", header, CHECKSUM, sum(image) & 0xFFFFFFFF)
    struct.pack_into("<I", header, PAYLOAD_LEN, len(stream) + 4)
    struct.pack_into(">I", header, STREAM_LEN, len(stream))
    return bytes(header) + stream


@pytest.fixture(scope="module")
def stock_pgm() -> bytes:
    return make_stock_pgm(synthetic_image())


def test_full_build_round_trip(stock_pgm):
    out = build(stock_pgm)
    expected_image = pc.patch_image(synthetic_image())

    assert len(out) > STREAM
    assert out[:5] == stock_pgm[:5]
    assert decode(out[STREAM:]) == expected_image

    stream_len = struct.unpack_from(">I", out, STREAM_LEN)[0]
    assert len(out) == STREAM + stream_len
    assert struct.unpack_from("<I", out, PAYLOAD_LEN)[0] == stream_len + 4
    assert struct.unpack_from("<I", out, CHECKSUM)[0] == (sum(expected_image) & 0xFFFFFFFF)


def test_build_rejects_declared_length_mismatch(stock_pgm):
    bad = stock_pgm[:-1]
    with pytest.raises(ValueError, match="size mismatch"):
        build(bad)


def test_build_rejects_wrong_signature():
    image = bytearray(synthetic_image())
    image[:5] = b"XXXXX"
    with pytest.raises(ValueError, match="#8Z33"):
        build(make_stock_pgm(bytes(image)))


def test_build_rejects_unsupported_instruction_layout():
    image = bytearray(synthetic_image())
    struct.pack_into("<I", image, pc.fo(pc.UPDATE), 0xE92D4011)
    with pytest.raises(ValueError, match="unexpected original word"):
        build(make_stock_pgm(bytes(image)))
