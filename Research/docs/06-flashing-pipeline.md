# Firmware flashing pipeline

## 10. Firmware flashing pipeline — confirmed end-to-end

**Goal of this thread: modify and reflash the firmware with custom features, starting with tap tempo.** This session built and validated the full pipeline (recompress → repack → reflash) using a cosmetic test patch, and it **worked on real hardware** — this is the load-bearing finding for everything that follows.

### 10a. Container header fields (confirmed)

Both the Installer and Program sections in `8Z33OS_.PGM` share one header layout. Offsets below are relative to each section's own start (Installer starts at file offset `0x00`; Program/"Main" starts at file offset `0x100080`):

| rel. offset | field | notes |
| --- | --- | --- |
| `+0x00` | name (asciiz) | "Installer" / "Program"; length checked `< 0x18` by `FUN_1000058c` |
| `+0x18` | version (asciiz) | e.g. `2.00.2`; length checked `< 0xc`; compared against template strings `0.00.0`/`1.00.0` via a semver-style comparator, `FUN_100004e0` — likely a downgrade-guard, not fully understood |
| `+0x40` | **checksum, little-endian uint32** | **Confirmed by two independent flash attempts** (one with a stale value → hardware rejected; one corrected → hardware accepted). Equals the sum of *every byte of the fully decompressed section*, mod 2³². For Program this is file offset `0x1000c0`. |
| `+0x6e` | section-type ID (uint16) | indexes the 6-slot table array at installer VA `0x1006d570` (§3). Program/OS = type `1` ("Main"). Range-checked `0–5` by `FUN_1000058c`. |
| `+0x74` | flag byte, `'U'` (`0x55`) when set | adds 4 bytes to an internal offset calculation in the streaming loop (`FUN_10000ff0`); exact purpose not fully traced |
| `+0x78` | load address, uint32 | `0x20040000` for Program |
| `+0x7c` | total trailing payload length, little-endian uint32 | length of everything from this section's own 4-byte length-prefix to EOF of that section's data, i.e. `(LZSS stream length) + 4` for Program. This is the stop condition in the chunked-read loop. |

Immediately following the Program header's declared length field is a separate **4-byte big-endian** length field (file offset `0x100100`) giving the LZSS stream's length by itself, with the stream starting right after it at `0x100104`. **Note the endianness difference between these two adjacent-looking length fields — this caused a real bug, see §10d.**

**Optional `Wave` sections [STATIC]:** the .PGM/updater container is a sequence of sections with 128-byte headers (`name` at `+0x00`, payload length at `+0x7C`). The local stock file has only `Installer` (file `0x0`) and `Program` (file `0x100080`), with no trailing section or appended data. However, the installer type table at VA `0x1006D570` includes Boot/Main/Data and two Wave entries; the write-capable **type-4 Wave** entry at VA `0x100647D0` is `{name="Wave", 0x100020B8, 0x100020BC, init=0x100022C4, handler=0x10002164}`. Init `0x100022C4` sets up NDD/flash structures (`0x100067A0`, `0x100068B8`, `0x10006AAC`), checks register `0x8056A000` bit `0x1000`, and calls `0x10006B0C`/`0x10006D34`/`0x10007150`; handler `0x10002164` reads the header `+0x7C` length, reserves storage via `0x10006B68`/`0x10006B74`, and streams payload chunks through `0x10006BEC` → `0x10009CC4` block-storage write logic. The native Windows updater plugin (function `0x180001CD0`) parses the same 128-byte headers, compares section names against `Installer`/`Boot`/`Program`/`Wave`, uses mask bits Boot=`1`, Program=`2`, Wave=`4`, and sets state IDs `8`/`16`/`20`/`25`; managed `FirmwareScene.StartUpdating` passes mask `6` (Program|Wave). A file without a Wave section is normally skipped, not an error. No Wave section/content is present in the local stock update file.

### 10b. Validation call chain (confirmed via Ghidra decompile)

Traced end-to-end in the installer (base `0x10000000`):

- `FUN_10000ff0` — top-level per-section streaming loop. Reads the section's type ID from header `+0x6e`, looks up its table via `DAT_1006d570[type_id]`, then repeatedly: reads a chunk from USB/storage, calls `table[+4]` with the section-info struct, updates a progress indicator (`FUN_100018f8` — almost certainly the bottom-row LED progress bar), and loops until the declared length (header `+0x7c`) is reached. After all sections, calls each active type's `table[+8]` once (finalize).
- `FUN_1000058c` — per-section header sanity check, called once before streaming starts: nonzero length, name/version string-length bounds, type ID in range `0–5`. Returns `1` (abort) on any failure.
- `FUN_1000211c` (Main/Program's `table[+4]`) — does three things depending on call state: (1) on the very first chunk, `memcmp`s the first 5 bytes against literal `"#8Z33"`, aborting with code `9` on mismatch; (2) on every chunk, accumulates a running byte-sum into the section-info struct; (3) once the cumulative received-byte count reaches the declared length (header `+0x7c`), compares the accumulated sum against header `+0x40` — `0` (success) if equal, `2` (checksum fail) otherwise.
- `FUN_1000203c` (Main/Program's `table[+8]`, finalize) — confirmed to be a no-op (`return 0;`) for this type.

**Where decompression actually happens is still not pinned down** — the streaming loop appears to move raw (compressed) bytes from a storage-read buffer into a processing buffer via `FUN_10002a6c`/`FUN_1005879a`, neither of which has been examined; one of these is the likely candidate for an inline LZSS decompress, since the checksum is confirmed (empirically, on real stock data) to be computed over fully *decompressed* bytes, not the compressed stream. Not yet traced — would need to be understood before any patch that changes the compressed stream's internal structure in a way that isn't a simple same-length literal substitution.

### 10c. Recompressor (confirmed byte-exact)

A C implementation of Okumura's reference LZSS codec (binary-tree match finder for the encoder, same core loop as the Python decompressor in §12) was built and verified: decoding the stock `.PGM`'s stream reproduces `seqtrak_program_decompressed.bin` exactly, and re-encoding that same decompressed image reproduces the stock compressed stream **byte-for-byte** — strong evidence Yamaha's own encoder is this same reference algorithm. Build: `gcc -O2 -o lzss lzss.c`; usage `lzss d in.lz out.bin` / `lzss e in.bin out.lz`.

### 10d. Test patch — confirmed working on real hardware

To validate the whole pipeline with a reversible, user-visible change, two single-byte edits were made to the decompressed Program image: `0x203ed400` (`"SEQTRAK"` → `"SEQTRAX"`) and `0x2068df84` (`"SEQTRAK_"` → `"SEQTRAY_"`) — two candidate locations for the string behind the device's USB `iProduct` descriptor (confirmed via `lsusb`/`udevadm` on the host to be firmware-sourced, not a host-side USB database override). Both edits compressed as literals, so the stream length didn't change.

**A real methodology bug occurred and is worth recording:** the first rebuilt `.PGM` forgot to update the `+0x40` checksum field at all → hardware rejected it (red status LED, \~2s after the first progress-LED group lit). The second attempt updated the checksum but wrote it **big-endian** (confusing it with the neighboring, genuinely-big-endian stream-length field at file offset `0x100100`) → hardware rejected it again, identically. The third attempt, writing the checksum little-endian and verifying the result programmatically against the installer's actual comparison semantics before presenting it, **was accepted by the hardware**. Lesson, in the same spirit as the §8f ARM/Thumb mode bug: **always verify an assumption against the actual consuming code's behavior (endianness, in this case), not just against a plausible-looking numeric match** — a correct-looking value can still be wrong if written back with the wrong byte order.

**Result, confirmed on real hardware:** after flashing the corrected patch, the device's USB audio name (as seen in the host's audio patchbay / `lsusb`) changed from `SEQTRAK` to **`SEQTRAX`**. This confirms:

- The full pipeline — decompress → patch → recompress → fix length/checksum fields → reflash — works end-to-end on real hardware.
- **The USB `iProduct` string is sourced from `0x203ed400`**, not `0x2068df84` (which remains unidentified — possibly a Bluetooth or other protocol's device name, padded for in-place suffix appending).
- The `+0x40` checksum (§10a) is a real, actively-enforced check, not dead data.
