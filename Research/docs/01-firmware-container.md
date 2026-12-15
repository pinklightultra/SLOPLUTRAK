# Firmware container and installer

## 1. Update file container (`8Z33OS_.PGM`)

**Confirmed.** The `.PGM` file is a Yamaha firmware-update container, not an image file despite the extension. Structure:

- Plaintext header: `"Boot Program #8Z33 Copyright(C) 2021 Yamaha Corporation..."`, version string `2.00.2`.
- A **section table** (16-byte records) listing the blocks present in the file.
- **Installer** block — raw ARM machine code, in the clear, no compression.
- **Program** block — the main OS, stored **LZSS-compressed** (see §2).

No cryptographic signature was found anywhere in the installer (no SHA/MD5/AES/RSA constant tables present) — only a plain additive checksum protects each section. This has not been fully proven safe to bypass; see §10.

## 2. Compression — LZSS

**Confirmed.** The Program block is compressed with a standard Okumura-style LZSS variant: 4096-byte window, 18-byte max match length, flag-byte-prefixed token stream. Decompressing with a zero-filled initial dictionary reproduces the exact expected byte count (stream consumed to its last byte) and matches the firmware's own internal checksum fields once reconstructed. A working Python decompressor was built and used throughout this project (see §11 for the core loop).

- **Firmware decoder [STATIC]:** `FUN_10002A6C` (ARM) is the in-installer LZSS decoder; `FUN_100029B0` resets the ring (`r = 0xFEE` at `0x101000B8`, window `0x101000BC..0x101010BB`), and `FUN_100029E4` finds the largest prefix ending on a complete flag-byte group so chunks can be split safely. Earlier notes guessed `FUN_10002A6C`/`FUN_1005879A`; `FUN_1005879A` is actually a Thumb `memcpy`. Details: `06-flashing-pipeline.md` §10e.
- Chunk-boundary caveat: the decoder persists only the ring index, not pending flag bits/partial tokens, so callers must feed complete flag-byte groups (except the final known-complete chunk) via the boundary scanner.

Decompressed Program image: **63.75 MiB** (`0x3fc0000` bytes).

## 3. Installer

**Confirmed.** ARM32 (not Thumb) machine code, loaded at **`0x10000000`**. Built with GCC, statically links a small RTOS, a NAND driver, and a FAT12 implementation to read the update file from USB. Responsible for validating and flashing the Program block.

Known landmarks (corrected/expanded after a full flashing session, §13 — this supersedes the older bullet points below):

- File offset `0x00–0x7F` is a container header (name, version, size, load address), **not code**. Entry/vector table is at file offset `0x80` = **`0x10000000`**, not `0x10000080` as an earlier session guessed.
- **Confirmed, corrected:** `0x1006d570` is an **array of up to 6 table-pointers** (section-type IDs 0–5; `FUN_1000058C` accepts `{0,1,2,3,4,5,0xFFFF}`, where `0xFFFF` is the Installer/carrier section and type 5 has a NULL table slot). Each table is `{namePtr, +4 chunk handler, +8 all-finalize, +0xC pre-write/init, +0x10 post-write/final handler}`. Type `1` = "Main" (Program/OS) → table `0x1006476C` → `+4=0x1000211C` (magic-check + incremental checksum), `+8=0x1000203C` (no-op). **Type 4 = write-capable Wave table at `0x100647BC`** (`+C=0x100022C4`, `+10=0x10002164`); `0x100647D0` is the plain no-op type-3 Wave table. Full table and call chain: `06-flashing-pipeline.md` §10e/§10f.
- `"#8Z33"` magic-check is the **same function** as the checksum accumulator, `FUN_1000211c` — it checks the magic string only on the first chunk, then accumulates a running byte-sum on every chunk, and compares the final sum against the section header's own checksum field once all declared bytes have arrived. Confirmed via decompile and a real successful flash (§13).
- A boot-region checksum helper at `0x10038e4c` (byte-sum of a header width, then a running LE-word sum) — **not used for the Program region** in an OS-only update; the Program/Main region uses the simpler scheme above instead. The Boot section is absent from `8Z33OS_.PGM`, which only updates the OS.
