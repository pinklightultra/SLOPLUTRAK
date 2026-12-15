# Program image and memory map

## 4. Program image — architecture & load address

**Confirmed, corrected from an earlier wrong assumption in this project.** The decompressed Program image loads at **`0x20040000`** (not `0x10000000`, which is only the Installer's address — an earlier session mistakenly reused that base and got spurious-but-plausible-looking disassembly as a result; always sanity-check against a known landmark, see below).

- **Architecture: full ARMv7-A**, mixed ARM32/Thumb-2 (not Cortex-M). Entry code starts in ARM mode.
- **SoC: Yamaha SWX09** (per seqtrak-docs). RTOS: **eForce** (µITRON-family).
- Confirmed landmark: `0x20040400` — ARM exception vector table, `ldr pc,[pc,#0x18]` ×8, identical idiom to the Installer's own vector table. Any Ghidra import should show this when the base is set correctly.
- First 1024 bytes of the decompressed image are a plaintext prologue: 128-byte copyright string, then a 16-byte-record section table (14 records, Boot/Main/Data/Wave windows), then padding.

**Ghidra setup:** import raw binary, ARM little-endian v7 (mixed ARM/Thumb), base address `0x20040000`.

## 5. Code vs. data layout

**Confirmed, corrected once.** Function density (from a corrected-base Ghidra export) is dense from `0x20000000` through roughly `0x20400000`, then drops to near-zero. The executable OS occupies roughly the first **4 MB** of the image (an earlier estimate of 3.7 MB / file offset `0x3a0000` was based on a stale pre-correction export and slightly undercounts — re-verify the real boundary from a fresh function list before trusting any "code region" cutoff). The remaining ~60 MB is non-code resources, but **not sample/waveform PCM**: sections 6/7 are sparse `8Z33 FactorySet` metadata/parameter images and sections 3–5 contain DSPX09 firmware/parameter sections (`12-dsp-swp70.md`). No dense PCM region exists in the Program image (see below).

**Section table (confirmed, file offset `0x80`, 14×16-byte records + `0xFFFFFFFF` sentinel at record 14):** each record is `{u32 id, u32 reserved (0), u32 addr, u32 len}`. The high byte `0x01` is part of each 32-bit ID (earlier notes dropped it). The image's own prologue declares multiple address-space regions, not one flat `file_offset = VA − 0x20040000` mapping:

| rec | id | addr | len | notes |
| --- | --- | --- | --- | --- |
| 0 | 0x104 | 0x20000000 | 0x40000 | absent from image (reserved window) |
| 1 | 0x105 | 0x20040400 | 0xfbfc00 (15.75 MB) | **Main** — file `0x400..0xFC0000`; code + most data tables |
| 2 | 0x111 | 0x21000000 | 0x7f0000 (7.94 MB) | file `0xFC0000..0x17B0000`; preset table at `0xFC0000` (`2032 × 0x700` to `0x1339000`); extra region `0x16C0000..0x1710000` holds `10 × 0x700` sound records, `9 × 0x700` `PHhd` records and `392 × 0x200` metadata/name records |
| 3–5 | 0x118–0x11a | 0x217f0000+ | 0x4000 + 0x1000 + 0xB000 | file `0x17B0000..0x17C0000`; DSPX09 Firmware + two DSPX09 Parameter scenes; see `12-dsp-swp70.md` |
| 6 | 0x120 | 0x21800000 | 0x1400000 (20 MB) | file `0x17C0000..0x2BC0000`; sparse `8Z33 FactorySet` metadata/parameter image (~`0x33k` bytes/MB neither `00` nor `FF`) |
| 7 | 0x121 | 0x22c00000 | 0x1400000 (20 MB) | file `0x2BC0000..0x3FC0000`; second `8Z33 FactorySet` sparse image, nearly identical to rec 6 |
| 8 | 0x107 | 0x20008000 | 0x38000 | overlaps reserved window; alias/no extra file bytes |
| 9 | 0x106 | 0x20040400 | 0 | empty |
| 10 | 0x121 | 0x22c00000 | 0x1400000 | alias of record 7; no additional file bytes |
| 11–13 | 0x130–0x132 | 0x15800000+ | up to 20 MB each | alias records; no additional file bytes |

The earlier section-mapping puzzle is resolved: file size is `0x3FC0000` (63.75 MiB), records 8/10/11/12/13 are alias records with no additional file bytes, and the contiguous file ranges above give the real mapping for file offsets beyond section 1. The preset table is therefore in **section 2** at VA `0x21000000` / file `0xFC0000`.

**No factory PCM in the Program image [STATIC]:** the longest contiguous non-`FF` runs are only `0x4CF` bytes in section 2 and `0xF15` bytes in sections 6/7; the `DSPX09` blob is firmware/parameters, not sample data. The stock `.PGM` also contains only `Installer` and `Program` sections, no `Wave` section (the updater format can carry one; see `06-flashing-pipeline.md` §10a).
