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

Decompressed Program image: **63.75 MiB** (`0x3fc0000` bytes).

## 3. Installer

**Confirmed.** ARM32 (not Thumb) machine code, loaded at **`0x10000000`**. Built with GCC, statically links a small RTOS, a NAND driver, and a FAT12 implementation to read the update file from USB. Responsible for validating and flashing the Program block.

Known landmarks (corrected/expanded after a full flashing session, §13 — this supersedes the older bullet points below):

- File offset `0x00–0x7F` is a container header (name, version, size, load address), **not code**. Entry/vector table is at file offset `0x80` = **`0x10000000`**, not `0x10000080` as an earlier session guessed.
- **Confirmed, corrected:** the old "region dispatch table at `0x1006d570`, 5 rows" description was wrong in detail (found by hand-disassembly without real function boundaries). The real structure, fully confirmed in §13: `0x1006d570` is an **array of up to 6 table-pointers** (one per section-type ID, 0–5, range-checked in `FUN_1000058c`), each pointing to a small per-type table of `{namePtr, func@+4, func@+8, func@+0xc, func@+0x10}`. Type `1` = "Main" (the Program/OS section) → table at `0x1006476c` → `func@+4 = FUN_1000211c` (magic-check + incremental checksum, called once per received chunk), `func@+8 = FUN_1000203c` (finalize; a no-op for Main). See §13 for the full call chain and other types (Data, Wave ×2).
- `"#8Z33"` magic-check is the **same function** as the checksum accumulator, `FUN_1000211c` — it checks the magic string only on the first chunk, then accumulates a running byte-sum on every chunk, and compares the final sum against the section header's own checksum field once all declared bytes have arrived. Confirmed via decompile and a real successful flash (§13).
- A boot-region checksum helper at `0x10038e4c` (byte-sum of a header width, then a running LE-word sum) — **not used for the Program region** in an OS-only update; the Program/Main region uses the simpler scheme above instead. The Boot section is absent from `8Z33OS_.PGM`, which only updates the OS.
