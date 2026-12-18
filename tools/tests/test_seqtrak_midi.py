"""Offline tests for SEQTRAK SysEx frame construction/parsing (no MIDI I/O)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from seqtrak_midi import parse_tempo_frame, tempo_frame


def test_documented_120_bpm_example():
    # From the SEQTRAK MIDI Data List / hardware-verified third-party capture.
    assert tempo_frame(120) == bytes.fromhex("F0 43 10 7F 1C 0C 30 40 76 00 78 F7")
    assert parse_tempo_frame(tempo_frame(120)) == 120


@pytest.mark.parametrize("bpm", [5, 20, 60, 89, 90, 91, 120, 127, 128, 240, 300])
def test_round_trip(bpm):
    assert parse_tempo_frame(tempo_frame(bpm)) == bpm


@pytest.mark.parametrize("device", [0, 1, 7, 15])
def test_device_nibble(device):
    frame = tempo_frame(120, device=device)
    assert frame[2] == 0x10 | device
    assert parse_tempo_frame(frame) == 120


@pytest.mark.parametrize("bad", [0, 4, 301, 1000, -1])
def test_rejects_out_of_range_tempo(bad):
    with pytest.raises(ValueError):
        tempo_frame(bad)


def test_rejects_out_of_range_device():
    with pytest.raises(ValueError):
        tempo_frame(120, device=16)


@pytest.mark.parametrize(
    "frame",
    [
        b"",
        b"\xf0\xf7",
        bytes.fromhex("F0 43 10 7F 1C 0C 30 40 76 00 78"),  # missing F7
        bytes.fromhex("F0 43 10 7F 1C 0C 30 40 77 00 78 F7"),  # wrong address
        bytes.fromhex("F0 44 10 7F 1C 0C 30 40 76 00 78 F7"),  # not Yamaha
        bytes.fromhex("F0 43 10 7F 1C 0C 30 40 76 80 78 F7"),  # 8-bit data byte
        bytes.fromhex("F0 43 10 7F 1C 0C 30 40 76 7F 7F F7"),  # out of range value
        bytes.fromhex("F0 43 10 7F 1C 0C 01 10 21 01 F7"),  # other parameter
    ],
)
def test_parse_rejects_malformed_or_unrelated(frame):
    assert parse_tempo_frame(frame) is None
