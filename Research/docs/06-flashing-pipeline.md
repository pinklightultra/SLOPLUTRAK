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
| `+0x6e` | section-type ID (uint16) | indexes the 6-slot table array at installer VA `0x1006d570`. Program/OS = type `1` ("Main"). Validation accepts `{0,1,2,3,4,5,0xFFFF}` (`0xFFFF` = Installer/carrier section; type 5 has a NULL table slot and would crash if actually processed). |
| `+0x74` | flag byte, `'U'` (`0x55`) when set | marks a 4-byte-prefixed LZSS stream. The installer skips/consumes the 4-byte big-endian prefix and adjusts its counters; the value itself is never read/validated. |
| `+0x78` | load address, uint32 | `0x20040000` for Program |
| `+0x7c` | total trailing payload length, little-endian uint32 | length of everything from this section's own 4-byte length-prefix to EOF of that section's data, i.e. `(LZSS stream length) + 4` for Program. This is the stop condition in the chunked-read loop. |

Immediately following the Program header's declared length field is a separate **4-byte big-endian** length field (file offset `0x100100`) giving the LZSS stream's length by itself, with the stream starting right after it at `0x100104`. **Note the endianness difference between these two adjacent-looking length fields — this caused a real bug, see §10d.**

**Optional `Wave` sections [STATIC]:** the .PGM/updater container is a sequence of sections with 128-byte headers (`name` at `+0x00`, payload length at `+0x7C`). The local stock file has only `Installer` (file `0x0`) and `Program` (file `0x100080`), with no trailing section or appended data. However, the installer type table at VA `0x1006D570` includes Boot/Main/Data and two Wave entries: **type 4 = write-capable Wave at VA `0x100647BC`** (`+C=0x100022C4`, `+10=0x10002164`); **`0x100647D0` is the plain no-op type-3 Wave table**. Init `0x100022C4` sets up NDD/flash structures (`0x100067A0`, `0x100068B8`, `0x10006AAC`), checks 16-bit register `0x8056A002` bit `0x1000`, and calls `0x10006B0C`/`0x10006D34`/`0x10007150`; handler `0x10002164` reads header `+0x7C`, reserves NDD storage via `0x10006B68`/`0x10006B74`, and streams chunks through `0x10006BEC` → `0x10009CC4`. The native Windows updater plugin (`0x180001CD0`) parses the same 128-byte headers, compares names against `Installer`/`Boot`/`Program`/`Wave`, uses mask bits Boot=`1`, Program=`2`, Wave=`4`, and sets state IDs `8`/`16`/`20`/`25`; managed `FirmwareScene.StartUpdating` passes mask `6` (Program|Wave). A file without a Wave section is normally skipped, not an error. No Wave section/content is present in the local stock update file.

### 10b. Validation call chain (confirmed via Ghidra decompile)

Traced end-to-end in the installer (base `0x10000000`):

- `FUN_10000fe8` — real top-level per-section update task entry (the old `FUN_10000ff0` label was mid-prologue). Reads section type from header `+0x6e`, looks up `DAT_1006d570[type_id]`, reads/decompresses chunks, calls `table[+4]` with section-info struct, updates progress (`FUN_100018f8`), and loops until declared length (`+0x7c`) or 64 MB output; after all sections calls each active type's `table[+8]` finalize once.
- `FUN_1000058c` — per-section header sanity check: nonzero length, name/version string bounds, type in `{0,1,2,3,4,5,0xFFFF}`. Returns `1` on failure.
- `FUN_10001fd4` — generic incremental byte-sum checksum handler (used by Data/type-3 Wave and shared by Main/Boot): accumulates chunk bytes into struct `+0x14`, and when cumulative count `+0x10 >= header[+0x7c]` compares against LE u32 `header[+0x40]` (0 match, 2 mismatch).
- `FUN_1000211c` (Main/Program `table[+4]`) — first chunk `memcmp`s `"#8Z33"` (code 9 on mismatch), then generic checksum.
- `FUN_10002268` (Boot `table[+4]`) — requires target `0x20000000` and chunk length `0x40000`; compares custom checksum `FUN_10038e4c(buf,0x3ffe0,2,1)` against LE u32 at `buf+0x3fff8` (does not use header `+0x40`).
- `FUN_1000203c` (Main finalize) — no-op (`return 0`); other types' finalize table entries are also mostly no-ops.

**Decompression is `FUN_10002a6c`** (ARM LZSS decoder), not `FUN_1005879a` (which is a Thumb `memcpy`). Full decoder/chunking details and protocol path are in §10e.

### 10c. Recompressor (confirmed byte-exact)

A C implementation of Okumura's reference LZSS codec (binary-tree match finder for the encoder, same core loop as the Python decompressor in §12) was built and verified: decoding the stock `.PGM`'s stream reproduces `seqtrak_program_decompressed.bin` exactly, and re-encoding that same decompressed image reproduces the stock compressed stream **byte-for-byte** — strong evidence Yamaha's own encoder is this same reference algorithm. Build: `gcc -O2 -o lzss lzss.c`; usage `lzss d in.lz out.bin` / `lzss e in.bin out.lz`.

### 10d. Test patch — confirmed working on real hardware

To validate the whole pipeline with a reversible, user-visible change, two single-byte edits were made to the decompressed Program image: `0x203ed400` (`"SEQTRAK"` → `"SEQTRAX"`) and `0x2068df84` (`"SEQTRAK_"` → `"SEQTRAY_"`) — two candidate locations for the string behind the device's USB `iProduct` descriptor (confirmed via `lsusb`/`udevadm` on the host to be firmware-sourced, not a host-side USB database override). Both edits compressed as literals, so the stream length didn't change.

**A real methodology bug occurred and is worth recording:** the first rebuilt `.PGM` forgot to update the `+0x40` checksum field at all → hardware rejected it (red status LED, \~2s after the first progress-LED group lit). The second attempt updated the checksum but wrote it **big-endian** (confusing it with the neighboring, genuinely-big-endian stream-length field at file offset `0x100100`) → hardware rejected it again, identically. The third attempt, writing the checksum little-endian and verifying the result programmatically against the installer's actual comparison semantics before presenting it, **was accepted by the hardware**. Lesson, in the same spirit as the §8f ARM/Thumb mode bug: **always verify an assumption against the actual consuming code's behavior (endianness, in this case), not just against a plausible-looking numeric match** — a correct-looking value can still be wrong if written back with the wrong byte order.

**Result, confirmed on real hardware:** after flashing the corrected patch, the device's USB audio name (as seen in the host's audio patchbay / `lsusb`) changed from `SEQTRAK` to **`SEQTRAX`**. This confirms:

- The full pipeline — decompress → patch → recompress → fix length/checksum fields → reflash — works end-to-end on real hardware.
- **The USB `iProduct` string is sourced from `0x203ed400`**, not `0x2068df84` (which remains unidentified — possibly a Bluetooth or other protocol's device name, padded for in-place suffix appending).
- The `+0x40` checksum (§10a) is a real, actively-enforced check, not dead data.

### 10e. Installer decompression, chunking, and section-info struct [STATIC]

**LZSS decoder `FUN_10002a6c`:** Okumura-style 4096-byte ring window, max match length 18.

- Persistent globals: ring index `r` at `0x101000b8`; 4096-byte window at `0x101000bc..0x101010bb`.
- Reset `FUN_100029b0`: zeroes `0x101000bc..0x101010a9` (`0xFEE` = 4096−18 bytes), sets `0x101000b8 = 0xFEE`.
- Token format: flag byte with 8 flags LSB-first; `bit=1` literal; `bit=0` match word where `b0` = low 8 index, `b1 & 0x0f` + 3 = length 3..18, ring start = `b0 | ((b1 & 0xf0)<<4)`. Copy is `window[(idx+k) & 0xfff]` (ring start index, not a relative distance). Output bytes are written to both output buffer and ring.
- **Chunk boundary caveat:** only ring index is persisted, not pending flag bits or partial tokens. Callers must split on complete flag-byte groups except for the final known-complete chunk.
- `FUN_100029e4` is the boundary scanner: returns the largest input prefix ending on a complete flag-byte group (rewinds before an incomplete flag group).

**File-based update task `FUN_10000fe8`:** created by `FUN_100008fc` (RTOS event flag `0x10100024`, priority `0x1F`, stack `0x2000`).

- Raw staging buffer `0x10141bdc` size `0x40000`; decompressed staging buffer `0x101c1ebc` up to `0x4000000` (64 MB).
- Counters/state: raw fill `0x101c1be4`, decompressed fill `0x101c1be8`, cumulative raw `0x10141bb8`, file/output offset `0x101c1bdc`, EOF `0x101c1bec`, active-type bitmask `0x101c1bf0`, 128-byte header buffer `0x101c1bf4`, version-compare result `0x101c1c74`, running checksum `0x1010002c`, error `0x10100038`, LED progress `0x10100030`; path string `g:\8Z33OS_.PGM` at `0x10141bbc`.
- Per header: `FUN_1000058c` validates, `FUN_100029b0` resets LZSS. Type `0xFFFF` (Installer carrier) is skipped (`offset += 0x80 + header[+0x7c]`, plus 4 if `'U'`).
- For `'U'` sections: first 4 payload bytes are skipped; the 4-byte big-endian value is never read/validated. `header[+0x7c]` includes this 4-byte prefix.
- Reads up to `0x40000` raw bytes; non-final chunks are trimmed by `FUN_100029e4` to a complete flag-group boundary, with trailing partial bytes re-read next iteration. Final chunk uses exact remaining raw bytes without boundary scan.
- Delivers one decompressed chunk when raw reaches `header[+0x7c]` or decompressed fill reaches `0x4000000` (stock Program `0x3fc0000` fits in one delivery). After all headers, iterates active-type bitmask and calls each table `+8` finalize once.

**Protocol chunk handler `FUN_10000c2c`:** shared by SysEx data handler (`0x10003434` inside `FUN_10003380`) and secondary text/serial handler (`0x1000564c` inside `FUN_10004ad0`). Accumulates into raw buffer `0x10141bdc`. For `'U'` sections, first call skips 4 input bytes and decrements `header[+0x7c] -= 4` in place, seeding cumulative count `0x10141bb8 = 4`. When raw fill ≥ `0x40000`, boundary-scans, decompresses safe prefix into decompressed buffer, and `memcpy`s leftover raw bytes to buffer start. Holds output below declared length/64 MB; delivers when complete.

**Unresolved discrepancy:** with stock Program `header[+0x7c] = stream_len + 4`, the first-call `-4` plus counter seeded at 4 appears to make the completion test fire 4 bytes early. Either the protocol sender adjusts length/payload differently or it is masked in practice; verify with a real SysEx transfer.

**Section-info struct passed to handlers:**

| Off | Meaning |
| --- | --- |
| `+0x00` | pointer to 128-byte section header |
| `+0x04` | destination/load address for this chunk (`load_addr + prior_output_len`) |
| `+0x08` | data buffer pointer (`0x101c1ebc`) |
| `+0x0C` | decompressed chunk length |
| `+0x10` | cumulative progress counter compared to header `+0x7c` (file path: raw bytes consumed; protocol path: cumulative decompressed output) |
| `+0x14` | running byte-sum checksum |
| `+0x18` | state/flag used by Wave init to bypass generic flash path |

Note the `+0x10` semantic mismatch: file path counts raw consumed bytes (matching compressed length), protocol path counts decompressed output. Stock Program still passes checksum because final decompressed size exceeds declared compressed length; compressed section < compressed stream or >64 MB split could misbehave.

### 10f. Type table, update modes, storage paths, and boot map [STATIC]

**Type table at `0x1006D570`:** array of pointers; each table is 5 × u32 `{namePtr, +4 chunk handler, +8 finalize, +C pre-write/init, +10 post-write/final}`.

| Type | Table VA | Name | +4 | +8 | +C | +10 |
| ---: | --- | --- | --- | --- | --- | --- |
| 0 Boot | `0x10064758` | `0x100647A0` | `0x10002268` | no-op `0x10002034` | `0x100020E8` | `0x100020D4` |
| 1 Main | `0x1006476C` | `0x10064798` | `0x1000211C` | no-op `0x1000203C` | `0x10002044` | `0x100020FC` |
| 2 Data | `0x100647A8` | `0x10064790` | `0x1000209C` → `0x10001FD4` | no-op | no-op | no-op |
| 3 Wave plain | `0x100647D0` | `0x10064788` | `0x100020B8` → `0x10001FD4` | no-op | no-op | no-op |
| 4 Wave NDD write | `0x100647BC` | `0x10064788` | `0x100020B8` → `0x10001FD4` | no-op | `0x100022C4` | `0x10002164` |
| 5 | NULL | — | — | — | — | — |

All-finalize uses `+8`; `FUN_10000688` calls `+C`, then `+10` if struct `+0x18 != 0` (e.g. Wave init bypass), else generic flash-write chain then `+10`.

**`FUN_10000688` generic NOR-flash writer chain (Boot/Main/Data/type-3 Wave):**

1. `FUN_1000241C` prep/layout: CFI/AMD-style NOR flash probe/init (`FUN_10031C9C`, command sequences `0xAA/0x55/0x90` at `+0x555/+0x2AA` for 16-bit or 32-bit equivalents), target range→erase-block lookup (`FUN_1000231C`), inclusive read-modify-write alignment preserving partial first/last block bytes.
2. `FUN_1000258C` compare pass (20–40%): marks changed blocks at `0x145c1ed4 + idx`; skips blocks whose start is in **`[0x22C00000, 0x24000000)`** when version compare `FUN_100004E0(device,file)` returns true.
3. `FUN_10002774` erase pass (40–60%); failure code `5`.
4. `FUN_1000286C` program pass (60–90%); failure code `6`.
5. `FUN_1000258C` verify pass (90–98%); mismatch code `7`.
6. Main `+C=0x10002044` copies first 16 image bytes to `0x1010009C`, writes `FF` in buffer at those positions, and `+10=0x100020FC` calls `FUN_10002830` to program the real first 16 bytes last. Boot `+C/+10` call `FUN_100029A0(0/1)`, toggling `0x8056A008` bit 12 (polarity 0) before/after flashing [likely boot write-enable/lock].

**Version/downgrade comparator `FUN_100004E0(device,file)`:** true iff neither string is `"0.00.0"`, `device <= file` lexicographically, and both strings are `< "1.00.0"` or both `>= "1.00.0"`. In file path it compares the initial Installer header version (offset 0) against device version; Program header version is only length-validated. Why blocks `[0x22C00000,0x24000000)` are skipped when comparator true is unresolved.

**Wave type-4 NDD path:**

- Init `FUN_100022C4`: sets struct `+0x18=1` (skip generic NOR chain); first chunk only (`struct+4==0`): `FUN_100067A0` copies config `0x10064C18` (0x50 B), `FUN_100068B8` initializes NDD controller, `FUN_10006AAC` channel lock/check; if `(*(u16*)0x8056A002 & 0x1000)==0`, calls `FUN_10006D34` (recreate channel-0 NDD mode 4) and `FUN_10007150` (allocator init/scan); `FUN_10006B0C` creates/selects channel-0 NDD mode 1 and checks state `+0x18==1`.
- Handler `FUN_10002164`: clears `+0x18`, `FUN_10006B68`→`FUN_100096D4` fills geometry `{capacity, free/adjusted, 0x40000 bytes/unit, 0x40 pages/unit, 0x1000 page/block size}`. If target byte offset `struct+4 == 0`, reserves `ceil(header[+0x7c]/0x40000)` units via `FUN_10006B74`→`FUN_100069E4`→`FUN_1000A6E8` (failure code `4`). Converts load offset to page index `target/0x1000`, loops in `0x40000` chunks (64 pages) calling `FUN_10006BEC`→`FUN_10009CC4(NDD_obj,page_index,0x40,source)` expecting return `0x40` (else code `6`).
- Wave header load address (`+0x78`) acts as **byte offset in NDD logical storage** (nonzero; `0` allocates from free pool). NDD chain: `FUN_10006BEC`→`FUN_10006CC0(0)` channel-0 object `0x1011C9B0`/vtable `0x10063930`→`FUN_10009CC4`, which splits 4KB-page offsets and calls lower block-device methods `+0x20/+0x28/+0x30/+0x34`. Physical medium/driver below this is unresolved; the shared controller MMIO window (`0x80500000` base, status `0x8056xxxx`) and low-thunk resolution are documented in `11-content-catalog-and-app.md` §6.

**Update modes / boot reset:**

- Retained mode byte at `0x0003FE00` read/written by `FUN_10038D3C`/`FUN_10038D2C`; not cleared by installer BSS zeroing.
- Mode selector `FUN_10005C74(param 0..3)`: `0→mode 0`, `1→mode 8`, `2→mode 7`, `3→mode 4`; stores mode at `0x0003FE00`, calls `FUN_1002C7FC` (writes `0x80000020 |= 0x100`, `0x80000024 |= 1` reset/power request), then loops. Callers: SysEx command `0x100031C0` (`F0 43 ... 64 00 06 <mode>`) and secondary text protocol `0x100041F8`.
- Mode effects in init `FUN_10000A10`:
  - **mode 4:** starts only SysEx worker task `0x10000B74` + timer `0x10003870`; `10000FE8` takes update-wait branch (SysEx update path).
  - **modes 7/8:** start text worker `0x10000BD0` + SysEx worker.
  - **other modes:** initialize USB/FAT/filesystem and run file update path reading `g:\8Z33OS_.PGM` (10 retries × 500 ms; error `0xA`).
- SysEx update parser `FUN_10003C7C`: frames `F0 43 <00|10> 7F 1C 0C 64 <sub> <cmd> ... F7`; sub0 table `0x1006485C` (cmd6 reads mode and jumps `0x10005C74`), sub1 table `0x10064834` (finalize/abort/status), sub2 table `0x10064890` (cmd1 header `0x100036AC`, cmd2 data `0x10003380`). Data unpack 8-to-7 via `0x100031CC` with mod-128 checksum; finalize `0x1000350C` checks declared vs received count (error `0x12`). Timer `0x10003870` handles 10/30 tick inactivity timeout error `0xE`.
- Secondary text/serial path (modes 7/8) `FUN_10004AD0` handles ASCII commands (`AT+TRTS=32000`, `+TRCTS:`, `+TRXTS:`, `+TRDTS:`, `+WFCST:`, `+WFDST:`, `+WFJAP:`, `+WFDAP:`, `+INIT:DONE,`) with its own framed upload using `FUN_10000C2C`.

**Failure codes:** `1` bad header; `2` checksum mismatch; `3` Boot wrong target/len; `4` flash prep or Wave NDD reservation failure; `5` erase; `6` program/NDD write; `7` verify; `9` Main `#8Z33` magic; `0xA` file mount/open retries exhausted; SysEx protocol `0xD..0x12` (`0xE` timeout/abort, `0xF` sequence mismatch, `0x10` unpack/checksum, `0x11` header/data reject, `0x12` finalize length mismatch). Error `FUN_10000B44(code,1)` stores at `0x10100038`, clears LED state, signals main task event 4.

**Boot reset/memory map:** installer vectors at `0x10000000`; reset `0x10000280` disables caches/MPU (`CP15`), programs five regions from table `0x10000380` (128 MB `0x10000000`, 4 MB `0x16C00000`, 16 MB `0x17000000`, 64 MB `0x20000000` flash window, 2 GB `0x80000000` peripherals), sets mode stacks, jumps `0x10006678` → eForce init → MainTask entry `0x10005F60` (pointer at `0x10064B7C`, name `MainTask` at `0x10064A8C`). The region programming resembles CP15 c6 MPU config rather than a classic MMU; earlier "ARMv7-A" label may need revisiting.

**Program embedded section table:** records at file `0x80` are `{u32 id, u32 reserved(0), u32 addr, u32 len}` with IDs `0x104,0x105,0x111,0x118,0x119,0x11A,0x120,0x121,0x107,0x106,0x121,0x130,0x131,0x132` and sentinel `0xFFFFFFFF` at record 14 (see `02-program-image.md`). Installer reads it from flash (`FUN_10038A04`) only for version metadata: Boot version at `addr(0x104)+len(0x104)-0x20 = 0x2003FFE0`; Main/Program version at `addr(0x121)-0x20 = 0x22BFFFE0`. Installation is driven by container headers/load address, not by this table; alias records are runtime views and the writer only special-cases `[0x22C00000,0x24000000)`.

### 10g. Installer open questions

- Off-by-4 discrepancy in protocol `FUN_10000C2C` `'U'` length accounting (verify against real SysEx bytes/sender).
- Purpose of skipping flash `[0x22C00000,0x24000000)` when version comparator returns true.
- Physical medium/lower driver behind NDD Wave storage; exact meaning of `0x8056A002` bit12 / `0x8056A008` bit12.
- Exact mapping of reboot modes `0/4/7/8` to Windows plugin labels Loader/Updater/Normal.
- Source/init of retained mode byte `0x0003FE00` before first installer entry.
- Boot section image structure (absent from stock); only `0x20`-byte trailer/version/checksum contract known.
- Detailed NOR CFI chip geometry/vendor IDs.
