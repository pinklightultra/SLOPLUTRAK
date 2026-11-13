# Program image and memory map

## 4. Program image — architecture & load address

**Confirmed, corrected from an earlier wrong assumption in this project.** The decompressed Program image loads at **`0x20040000`** (not `0x10000000`, which is only the Installer's address — an earlier session mistakenly reused that base and got spurious-but-plausible-looking disassembly as a result; always sanity-check against a known landmark, see below).

- **Architecture: full ARMv7-A**, mixed ARM32/Thumb-2 (not Cortex-M). Entry code starts in ARM mode.
- **SoC: Yamaha SWX09** (per seqtrak-docs). RTOS: **eForce** (µITRON-family).
- Confirmed landmark: `0x20040400` — ARM exception vector table, `ldr pc,[pc,#0x18]` ×8, identical idiom to the Installer's own vector table. Any Ghidra import should show this when the base is set correctly.
- First 1024 bytes of the decompressed image are a plaintext prologue: 128-byte copyright string, then a 16-byte-record section table (14 records, Boot/Main/Data/Wave windows), then padding.

**Ghidra setup:** import raw binary, ARM little-endian v7 (mixed ARM/Thumb), base address `0x20040000`.

## 5. Code vs. data layout

**Confirmed, corrected once.** Function density (from a corrected-base Ghidra export) is dense from `0x20000000` through roughly `0x20400000`, then drops to near-zero. The executable OS occupies roughly the first **4 MB** of the image (an earlier estimate of 3.7 MB / file offset `0x3a0000` was based on a stale pre-correction export and slightly undercounts — re-verify the real boundary from a fresh function list before trusting any "code region" cutoff). The remaining \~60 MB is non-code: sample/waveform audio, preset tables, and other resources.

**Section table (confirmed, file offset `0x80`, 14×16-byte records):** the image's own prologue declares the real memory layout as multiple distinct address-space regions, not one flat `file_offset = VA − 0x20040000` mapping:

| rec | id | addr | len | notes |
| --- | --- | --- | --- | --- |
| 0 | 0x04 | 0x20000000 | 0x40000 | absent from image (reserved window) |
| 1 | 0x05 | 0x20040400 | 0xfbfc00 (15.75 MB) | **Main** — code + most of the data tables documented below live here |
| 2 | 0x11 | 0x21000000 | 0x7f0000 (7.94 MB) |  |
| 3–5 | 0x18–0x1a | 0x217f0000+ | small |  |
| 6 | 0x20 | 0x21800000 | 0x1400000 (20 MB) |  |
| 7 | 0x21 | 0x22c00000 | 0x1400000 (20 MB) |  |
| 8 | 0x07 | 0x20008000 | 0x38000 | overlaps the reserved window |
| 9 | 0x06 | 0x20040400 | 0 | empty |
| 10 | 0x21 | 0x22c00000 | 0x1400000 | **byte-identical to record 7** — confirmed alias/duplicate, not separate file data |
| 11–13 | 0x30–0x32 | 0x15800000+ | up to 20 MB each | disjoint address range from everything else; rec 11+12's combined size exactly equals rec 6's size — likely another alias pair |

Summing declared lengths naively (124 MB) badly overshoots the real 63.75 MB file; de-duplicating the one exact repeat (rec 10) still leaves a mismatch (\~104 MB vs 63.75 MB), so more of these records are aliases of each other than just the one obvious case. **Not fully resolved** — the exact file-offset-to-VA mapping for file offsets beyond section 1's end has not been pinned down. In practice this has not mattered for any finding documented below: everything traced so far (preset table, wave table, every function, every string discussed) sits within file offset `0`–`0xFC0000`, i.e. inside section 1, where the simple `VA = file_offset + 0x20040000` mapping is independently confirmed correct (vector table, valid ARM code, valid data structures throughout). Treat this mapping as unverified for anything beyond file offset `0xFC0000` specifically.
