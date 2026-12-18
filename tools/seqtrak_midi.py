#!/usr/bin/env python3
"""Read-first MIDI/SysEx helper for Yamaha SEQTRAK research.

Safe by default:
  --list                 list MIDI input/output ports
  --monitor [SECONDS]    print inbound messages; tempo SysEx is decoded
  --set-tempo BPM        only PRINTS the tempo frame unless --write is given

Hardware I/O requires:  python -m pip install mido python-rtmidi
Frame construction/parsing is stdlib-only and unit-tested offline.

Documented tempo Parameter Change (OS 2.00.2):
  F0 43 1n 7F 1C 0C 30 40 76 <msb> <lsb> F7
  value = (msb << 7) | lsb, range 5..300, default 00 78 = 120 BPM.

This tool does not flash firmware and does not send bulk/content transfers.
"""
from __future__ import annotations

import argparse
import sys
import time

TEMPO_ADDRESS = (0x30, 0x40, 0x76)
TEMPO_MIN, TEMPO_MAX = 5, 300


def tempo_frame(bpm: int, device: int = 0) -> bytes:
    """Build the documented Project Common Tempo parameter-change frame."""
    if not TEMPO_MIN <= bpm <= TEMPO_MAX:
        raise ValueError(f"BPM must be {TEMPO_MIN}..{TEMPO_MAX}, got {bpm}")
    if not 0 <= device <= 15:
        raise ValueError(f"device must be 0..15, got {device}")
    return bytes([
        0xF0, 0x43, 0x10 | device, 0x7F, 0x1C, 0x0C,
        *TEMPO_ADDRESS, (bpm >> 7) & 0x7F, bpm & 0x7F, 0xF7,
    ])


def parse_tempo_frame(frame: bytes) -> int | None:
    """Return BPM if frame is a valid tempo parameter change, else None."""
    if len(frame) != 12:
        return None
    if frame[0] != 0xF0 or frame[-1] != 0xF7:
        return None
    if frame[1] != 0x43 or frame[2] & 0xF0 != 0x10:
        return None
    if frame[3:6] != bytes([0x7F, 0x1C, 0x0C]):
        return None
    if tuple(frame[6:9]) != TEMPO_ADDRESS:
        return None
    msb, lsb = frame[9], frame[10]
    if msb & 0x80 or lsb & 0x80:
        return None
    bpm = (msb << 7) | lsb
    return bpm if TEMPO_MIN <= bpm <= TEMPO_MAX else None


def _midi():
    try:
        import mido  # type: ignore
    except ImportError:
        raise SystemExit(
            "Hardware mode needs: python -m pip install mido python-rtmidi"
        )
    return mido


def list_ports() -> None:
    mido = _midi()
    print("Inputs:")
    for name in mido.get_input_names():
        print(f"  {name}")
    print("Outputs:")
    for name in mido.get_output_names():
        print(f"  {name}")


def choose(names: list[str], match: str | None, kind: str) -> str:
    if match:
        hits = [n for n in names if match.lower() in n.lower()]
        if not hits:
            raise SystemExit(f"No {kind} port matching {match!r}. Available: {names}")
        return hits[0]
    hits = [n for n in names if "seqtrak" in n.lower()]
    if len(hits) == 1:
        return hits[0]
    if len(names) == 1:
        return names[0]
    raise SystemExit(f"Pass --port. Available {kind} ports: {names}")


def monitor(seconds: float, port_match: str | None) -> None:
    mido = _midi()
    name = choose(mido.get_input_names(), port_match, "input")
    print(f"Listening on {name!r} for {seconds:g}s (Ctrl+C to stop)...")
    deadline = time.monotonic() + seconds
    with mido.open_input(name) as port:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                break
            msg = port.receive(block=False)
            if msg is None:
                time.sleep(min(0.05, remaining))
                continue
            if msg.type == "sysex":
                frame = bytes([0xF0, *msg.data, 0xF7])
                bpm = parse_tempo_frame(frame)
                suffix = f"  -> TEMPO {bpm} BPM" if bpm is not None else ""
                print(frame.hex(" ").upper() + suffix)
            else:
                print(msg)


def set_tempo(bpm: int, device: int, write: bool, port_match: str | None) -> None:
    frame = tempo_frame(bpm, device)
    print("Tempo frame:", frame.hex(" ").upper())
    if not write:
        print("Dry run only. Re-run with --write to send it to the instrument.")
        return
    mido = _midi()
    name = choose(mido.get_output_names(), port_match, "output")
    print(f"Sending to {name!r} ...")
    with mido.open_output(name) as port:
        port.send(mido.Message("sysex", data=list(frame[1:-1])))
    print("Sent. Verify the tempo on the SEQTRAK display/app.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--list", action="store_true", help="list MIDI ports")
    ap.add_argument("--monitor", type=float, nargs="?", const=10.0,
                    help="listen for N seconds (default 10)")
    ap.add_argument("--set-tempo", type=int, metavar="BPM",
                    help="build a tempo change frame (5..300)")
    ap.add_argument("--device", type=int, default=0, help="SysEx device nibble 0..15")
    ap.add_argument("--write", action="store_true",
                    help="actually send --set-tempo (otherwise dry run)")
    ap.add_argument("--port", help="substring of the MIDI port name")
    args = ap.parse_args()

    if args.list:
        list_ports()
    if args.monitor is not None:
        monitor(args.monitor, args.port)
    if args.set_tempo is not None:
        set_tempo(args.set_tempo, args.device, args.write, args.port)
    if not (args.list or args.monitor is not None or args.set_tempo is not None):
        ap.print_help()


if __name__ == "__main__":
    main()
