#!/usr/bin/env python3
"""Build and validate a tap-tempo-enabled SEQTRAK PGM without flashing it."""
import argparse
import hashlib
import struct
import sys
from pathlib import Path

try:
    from patch_core import patch_image
    from lzss_codec import decode, encode
except ImportError as exc:
    raise SystemExit(f"Could not import project modules: {exc}")

STREAM = 0x100104
CHECKSUM = 0x1000C0
PAYLOAD_LEN = 0x1000FC
STREAM_LEN = 0x100100


def progress(step: int, total: int, message: str) -> None:
    """Print a numbered milestone; the last line identifies the current step."""
    print(f"[{step:02d}/{total:02d}] {message}", flush=True)


def build(stock: bytes) -> bytes:
    """Return a patched PGM. Progress is printed as each build stage completes."""
    total = 12
    progress(1, total, "Checking PGM container size and declared compressed-stream length")
    if len(stock) <= STREAM:
        raise ValueError("Input is too small to be a SEQTRAK PGM.")
    declared = struct.unpack_from(">I", stock, STREAM_LEN)[0]
    if len(stock) != STREAM + declared:
        raise ValueError(f"PGM size mismatch: header expects {STREAM + declared}, file is {len(stock)} bytes.")

    progress(2, total, "Extracting the compressed firmware stream")
    old_stream = stock[STREAM:]

    progress(3, total, "Decompressing original firmware (LZSS)")
    image = decode(old_stream)

    progress(4, total, "Checking firmware signature and supported image")
    if not image.startswith(b"#8Z33"):
        raise ValueError("Decompressed firmware does not start with #8Z33; unsupported PGM.")

    progress(5, total, "Applying tap-tempo patch (instruction checks, ARM assembly, code hooks)")
    patched = patch_image(image, progress=lambda msg: print(f"       - {msg}", flush=True))

    progress(6, total, "Recompressing patched firmware (LZSS)")
    new_stream = encode(patched)

    progress(7, total, "Checking installer prefix is unchanged")
    if new_stream[:0x400] != old_stream[:0x400]:
        raise ValueError("LZSS installer prefix mismatch. No output written.")

    progress(8, total, "Round-trip decoding compressed output for integrity")
    if decode(new_stream) != patched:
        raise ValueError("LZSS round-trip verification failed.")

    progress(9, total, "Rebuilding PGM checksum and length fields")
    out = bytearray(stock[:STREAM])
    struct.pack_into("<I", out, CHECKSUM, sum(patched) & 0xffffffff)
    struct.pack_into("<I", out, PAYLOAD_LEN, len(new_stream) + 4)
    struct.pack_into(">I", out, STREAM_LEN, len(new_stream))
    out.extend(new_stream)

    progress(10, total, "Validating rebuilt PGM lengths and checksum")
    if len(out) != STREAM + struct.unpack_from(">I", out, STREAM_LEN)[0]:
        raise ValueError("Output stream length validation failed.")
    if struct.unpack_from("<I", out, PAYLOAD_LEN)[0] != len(new_stream) + 4:
        raise ValueError("Output payload length validation failed.")
    if struct.unpack_from("<I", out, CHECKSUM)[0] != (sum(decode(out[STREAM:])) & 0xffffffff):
        raise ValueError("Output checksum validation failed.")

    progress(11, total, "Confirming no unrelated PGM header bytes changed")
    allowed = set(range(CHECKSUM, CHECKSUM + 4)) | set(range(PAYLOAD_LEN, STREAM + 4))
    unexpected = [i for i, (a, b) in enumerate(zip(stock[:STREAM], out[:STREAM])) if a != b and i not in allowed]
    if unexpected:
        raise ValueError(f"Unexpected PGM header modifications: {unexpected[:12]}")

    progress(12, total, "All in-memory build checks passed")
    return bytes(out)


def main():
    ap = argparse.ArgumentParser(description="Create a tap-tempo-enabled SEQTRAK OS 2.00.2 PGM.")
    ap.add_argument("stock_pgm", type=Path, help="Original, unmodified stock .PGM")
    ap.add_argument("-o", "--output", type=Path, help="Output path (default: add _tap_tempo before extension)")
    args = ap.parse_args()
    src = args.stock_pgm.expanduser().resolve()
    if not src.is_file():
        ap.error(f"Input file not found: {src}")
    dst = args.output.expanduser().resolve() if args.output else src.with_name(src.stem + "_tap_tempo" + src.suffix)
    if src == dst:
        ap.error("Output path must differ from input; stock PGM is never overwritten.")
    if dst.exists():
        ap.error(f"Output already exists: {dst}; choose another name or move it.")
    try:
        print("SEQTRAK tap-tempo PGM builder — starting", flush=True)
        print(f"Input:  {src}", flush=True)
        original = src.read_bytes()
        result = build(original)
        print("Writing validated result to a new output file...", flush=True)
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(result)
    except Exception as exc:
        print(f"\nBUILD STOPPED — current step failed: {exc}", file=sys.stderr)
        print("No output PGM was written by this run.", file=sys.stderr)
        raise SystemExit(1)
    print("\nSUCCESS — patched PGM built and validated")
    print(f"Input:       {src}")
    print(f"Output:      {dst}")
    print(f"Size:        {len(original):,} -> {len(result):,} bytes")
    print(f"SHA-256:     {hashlib.sha256(result).hexdigest()}")
    print("\nKeep the original stock PGM as your recovery copy. This script does not flash the device.")


if __name__ == "__main__":
    main()
