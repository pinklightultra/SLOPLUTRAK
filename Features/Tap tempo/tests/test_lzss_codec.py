"""Round-trip and edge-case tests for the PGM LZSS codec."""
import random

import pytest

from lzss_codec import decode, encode


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"a",
        b"ab",
        b"abc",
        b"a" * 17,
        b"a" * 18,
        b"a" * 19,
        bytes(range(256)),
        b"#8Z33" + b"\x00" * 4096,
        b"SEQTRAK" * 5000,
        b"\x00" * 65536,
        b"\xff" * 65536,
    ],
    ids=[
        "empty", "one-byte", "two-bytes", "three-bytes",
        "17-same", "18-same", "19-same", "all-byte-values",
        "firmware-signature-plus-zeros", "repetitive-text",
        "64k-zeros", "64k-ones",
    ],
)
def test_round_trip(data):
    assert decode(encode(data)) == data


def test_round_trip_seeded_random():
    rng = random.Random(0x5E07)
    data = bytes(rng.getrandbits(8) for _ in range(32768))
    assert decode(encode(data)) == data


def test_round_trip_mixed_compressible_and_random():
    rng = random.Random(42)
    noise = bytes(rng.getrandbits(8) for _ in range(4096))
    data = (b"\x00" * 8192) + noise + (b"SEQTRAK" * 1000) + noise + (b"\x00" * 8192)
    assert decode(encode(data)) == data


def test_decode_literal_only_stream():
    # 0xFF flag byte = eight literal tokens, then clean end-of-stream.
    assert decode(bytes([0xFF]) + b"ABCDEFGH") == b"ABCDEFGH"


def test_encode_does_not_mutate_input():
    data = bytearray(b"SEQTRAK" * 100)
    before = bytes(data)
    encode(bytes(data))
    assert bytes(data) == before


def test_decode_empty_stream():
    assert decode(b"") == b""
