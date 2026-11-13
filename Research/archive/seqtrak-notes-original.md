# SEQTRAK Firmware Notes

Working reference for reverse-engineering the Yamaha SEQTRAK OS (`8Z33OS_.PGM`, firmware V2.00). Compiled from static analysis in this project. Confidence is marked on each claim: **confirmed** (verified against multiple independent pieces of evidence), **likely** (strong circumstantial evidence, not independently verified), or **speculative** (a plausible guess, treat with caution).

Cross-reference: [jaeggerr/seqtrak-docs](https://github.com/jaeggerr/seqtrak-docs) — an independent, hardware-verified SysEx/MIDI protocol reference for SEQTRAK. Several facts below (load address, SoC, lack of a crypto signature) were corrected or confirmed against that project.

> **Session 4 status banner.** The tempo-change code path has now been found (§11d): index `0x29` = Tempo in a runtime-built parameter table; the BPM+/BPM− handler (`0x200bccc0`, `0x200bcba4`) calls `set_param(mgr, 0x29, bpm)` (`0x200a8c50`). Several earlier claims are **superseded** — §8e's "static searching is hopeless" conclusion (it was a missing-mirror artifact), §8h's "Tempo's table = `FUN_2022e044`", all of §11c, and §12 items 4, 6 and 11. Those sections are kept for history and carry banners pointing to §11d. **No patch has been written yet.**

---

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

## 6. Preset ("Sound") table

**Confirmed.** Fixed-size record array, same 1792-byte (`0x700`) layout as a `sound.bin` inside a user-exchange `.Y3S` file (see §9).

- Table location: file offset `0xfbffff` – `0x1338fff`, **2032 records**.
- Indexing: **1-indexed** — e.g. preset #1590 "Soprano Sax" is at array index 1589 (`table_start + 1589*0x700`).
- Record header: `FF 00×6 01 51 00` then the name, null-separated across short fixed fields (e.g. `"Soprano\0 Sax \0"`).
- A multi-element (AWM) voice references up to 4 waveform numbers at roughly 140-byte intervals within the record; for preset 1590 all 4 elements reference wave **395**.
- Firmware records appear to have **one extra leading byte** (likely a slot-valid flag) versus the portable `sound.bin` layout.

## 7. Waveform table

**Confirmed.** Fixed-size 64-byte records, same layout as `waveform0.bin` inside a `.Y3S` file.

- Table location: file offset `0x3e8b20` onward, **2031 records** found contiguously (documented Wave List has 2024 — the small excess may correspond to the two suspect "Recorded Sample" entries at the end of the documented list, or undocumented internal/test slots).
- Indexing: **1-indexed**, consistent with the preset table.
- Confirmed field: sample rate as a `u32` at relative offset `0x28` (verified `0xAC44` = 44100 for every record checked).
- Likely fields (not fully confirmed): `0x30`/`0x34`/`0x38` — candidate loop-start / loop-end / total-length (ascending order holds for wave 395, but not cleanly for wave 396 — treat with caution).
- Records contain **no embedded name strings** — wave names (e.g. "Soprano Sax1") exist only in Yamaha's external documentation/app, not in firmware. Looked for and ruled out.
- Each 64-byte record is metadata only — it does **not** contain the raw PCM. A pointer/offset to the actual sample data has not yet been located (see §10).

## 8. UI / event dispatch functions

All found within the 3.7 MB code region (§5), using the corrected base (§4).

**Correction on display hardware:** SEQTRAK has no screen. All feedback is via colored LEDs and a fixed set of text-shaped LED cutouts ("sound", "pitch", "mono/poly", "chord", ... "resonance", "reverb", ... "mixer", "song" — up to 4 lit at once). References below to a "display buffer" mean the staging buffer for this LED system, not a screen. Not independently re-confirmed in code (not relevant to do so).

### 8a. Display-label renderer — `FUN_203ba0a8`

- 42-case `tbh` dispatch (case IDs after `-3` offset, so raw byte values 3–45), 1260 bytes.
- Reads a byte from `[r2+0]` (an incoming event/message struct) as the case selector.
- Case bodies mostly copy a fixed string from the literal pool into a display buffer at `[r4+0x100]`/`[r4+0x104]`, byte by byte, terminated by `0xFF`.
- **Conclusion: this is a UI label-rendering function, not a value-apply function.**
- A large, separately-discovered **panel-control name table** (`"beat pad"`, `"record"`, `"page"`, `"delete"`, `"bpm+"`, `"bpm-"`, …, \~43 entries, at file offset `0x3ad52c`) was searched for exhaustively as a possible source for this dispatch — **zero code references found** (literal pool, Thumb2 movw/movt, and ARM movw/movt all checked at the corrected base). Conclusion: that name table is dead/reflection-only data, not used by this or any other live code path found so far.

### 8b. Main dispatcher — `FUN_203b7a5c`

- 76-case `tbh` dispatch (raw byte values 0–75, **no offset subtraction** — different from 8a), by far the largest function found: **9444 bytes**.
- Same calling convention as 8a: reads `[r2+0]` as selector, called with `(ctx=r0, extra=r1, event=r2)`.
- 8 call sites found, all tightly clustered (within \~2.9 KB) around/inside `FUN_203ba0a8` — architecturally a sibling of the label renderer, likely invoked from the same top-level event handler.
- **Most of the 76 cases are the same label-copy pattern as 8a** — this function is also largely UI-facing, not confirmed as "the" parameter-apply engine.
- Notable exceptions, now resolved via Ghidra decompile (user-provided) and further tracing:
  - **Case 73** calls `FUN_203b5e60` — confirmed to be a generic recursive tree-walker (§8c), not tempo-specific. Dead end for "find tempo" purposes, but valuable architecturally.
  - **Case 63** appends a *dynamic* byte taken directly from the event (`param_3[4]`) to the display buffer — confirmed via decompile. Renders a live value, but still display-only; no write path to the audio engine found.
  - **Case 52** calls `FUN_203bada8` — confirmed via decompile: if the event's type tag is `'1'`, copies a variable-length byte array into the display buffer; otherwise tail-calls back into the main dispatcher via the same re-entrant guard pattern as `FUN_203ba090`. Also display-only.
  - **New finding from the decompile:** both `FUN_203bada8` and case 63 flush the display buffer through a function pointer at `ctx+0x108`, called as `(ctx, 0xFF, ctx+0x10c)` when the buffer fills. This is almost certainly **the real LED-driver output callback**. Where `ctx+0x108` gets *assigned* (not called) has not been located — would complete the picture of this subsystem even though it's downstream of the actual target.
  - **Case 44** reads a signed halfword from a different event offset (`[r2+0xa]`) and compares against a pointer constant — stands out structurally from the rest. Not yet traced.
  - Cases 53–58 branch on literal ASCII digit/punctuation bytes (`'1'`,`'3'`,`'7'`,`'9'`,`':'`) in the event — possible sub-mode routing. Not yet traced.
  - Cases 1,2,7,40,46,47,48,62,74,75 call `FUN_203ba090` — confirmed generic "process next chained event once" guard (§8d), not tempo-specific.
  - Case 64 calls two further functions (`0x2039b56c`, `0x2039b61e`) with a fixed pointer argument — not yet traced.

### 8c. Sibling \~74/75-case cluster

Four separate functions, each containing its own \~74–75-case `tbh` switch on what is probably the same underlying enum as §8b:

| Function | Size | Notes |
| --- | --- | --- |
| `FUN_203b57e8` | 90 B | tiny — likely a thin pass-through |
| `FUN_203b5e60` | 58 B | tiny — **called directly from case 73 of the main dispatcher (8b)** |
| `FUN_203b63c0` | 884 B | mid-sized, unexplored |
| `FUN_203b7a5c` | 9444 B | this is §8b itself — it was originally found as a member of this cluster |

Working theory: these are parallel per-event-type handlers for different concerns (display, hardware-apply, MIDI-echo, etc.), all keyed by the same selector byte. Not yet confirmed which (if any) is the "write the value" path. `FUN_203b5e60` is the most promising next target, given the direct call from within the already-explored dispatcher.

### 8d. Other known functions

- `FUN_203ba090` — shared helper, called from at least 6 case bodies across §8a/§8b. Purpose not yet determined.
- `FUN_203bada8` — unexplored, called once (case 52 of §8b).
- `FUN_203b5e1c` — unexplored, called once (case 5 of §8b), followed by an ASCII `'/'` check — possible string/path handling.

### 8e. Architectural finding: parameter/string access goes through base+offset indirection, not static addresses

> **Largely overturned (session 4, §11d-1 #4).** The "zero static cross-references" results below were mostly caused by analysing the image without the `0x10000000` boot-copy mirror loaded in Ghidra. With the mirror applied (§11d-2), strings such as the panel control names **are** statically referenced (e.g. by `FUN_20125b74`). Base+offset access patterns are real, but the conclusion that further static searching is pointless is **withdrawn**.

**Confirmed, and this is the single most important architectural conclusion of the project so far.** Exhaustive cross-reference searches were run against many independent, high-confidence targets — the Tempo range/default descriptor entries, the panel-control name table, the live-captured Record and Tempo wire addresses (`01 10 21`, `30 40 76`), a `"Tempo"` display-name string found directly in Ghidra's string list, and a `bluetooth_midi_adapter.cpp` build-path string — using every static ARM/Thumb addressing mechanism available: direct `BL`/`BLX`, literal-pool 4-byte constants, Thumb2 and ARM `movw`/`movt` pairs, and both 16-bit and 32-bit `ADR`. **Every single one came back with zero hits**, across the full 64 MB image, not just the code region.

This is not bad luck repeated many times; it reflects a real, directly-observed pattern. `FUN_2012ade8` (a confirmed real function, decompiled via Ghidra) was watched constructing parameter bindings by taking a single base pointer and a small fixed offset per binding (`param_1[1] + 0xcc`, `+ 0x128`, etc.), never an absolute address. The strong working conclusion: the entire parameter/label/string system is accessed the same way — through one shared, almost certainly runtime-assigned "device descriptor" base pointer, with every individual field reached via `base + small_offset`, not by any address a static search could ever find. **This means no further absolute-address searching (in any encoding) should be expected to locate Tempo's storage location, its name string's user, or similar targets.** The only way around this with pure static analysis would be to find the base pointer's own origin (where it's first assigned) and the offset-constant table that drives it — both themselves likely runtime-constructed per the same pattern, making this a materially harder search than anything tried so far.

### 8f. C++ object construction chain (track/part builders) — separate from §8a–d, NOT subject to the §8e indirection problem

A second, independent thread, reached by decompiling large functions directly rather than via the dispatcher cluster. **This code uses ordinary direct `BL` calls throughout** (standard C++ method/constructor calling convention), so normal cross-reference search works fine here — it is not affected by the §8e problem.

- **`FUN_2011c1b4`** — constructs one track/part's state object (\~`0x1238`≈ 4.7 KB). Branches on a `param_3` type flag (0 = simple, 1 = full) into two variants; the full-track variant adds extra sub-objects (name object, likely sample-playback engine). **Calls `FUN_2012ade8` unconditionally in both branches** — this, combined with `FUN_2012ade8`'s two groups of \~45 bindings at a consistent `0x28` stride (matching the documented `ah=41`/`ah=42` "Sound Drum/Synth/SAMPLER" per-voice parameter blocks, keyed by part+element number), means **`FUN_2012ade8` almost certainly binds per-voice/sound parameters, not Project Common — Tempo is very unlikely to be registered here.**
- **`FUN_2011b910`** — builds one full track wrapper: allocates via `FUN_2039c210`, calls `FUN_2011c1b4` with the type flag passed through, then builds a couple of sibling sub-objects (`FUN_20129348`, `FUN_20129628`).
- **`FUN_2011b81c`** / **`FUN_2011b844`** — trivial one-line wrappers around `FUN_2011b910(param_1, 0)` and `FUN_2011b910(param_1, 1)` respectively (simple vs. full track factories). **Ghidra reports zero callers for either function** — exhaustively confirmed not to be a Ghidra analysis gap: checked `BL`, literal pool, `movw`/`movt`, and both ADR forms, nothing. Working theory: these are selected through a jump table Ghidra's analyzer failed to recover (the project has already observed Ghidra explicitly emit `/* WARNING: Could not recover jumptable... Too many branches */ /* WARNING: Treating indirect jump as call */` in a different function, confirming this failure mode is real and present in this binary) — i.e. a genuine case of the §8e indirection pattern applying even to function selection, not just data.
- Vtable-pointer idiom observed consistently: every constructor seen so far (`FUN_2011c1b4`, `FUN_200d2498`, `FUN_2011b910`, etc.) writes `*param_1 = DAT_xxxx` as its very first action — standard C++ `this->vptr = &Class::vtable`. **This firmware is very likely C++** (Itanium ABI), not plain C. A Ghidra RTTI analyzer (if available in the local build) or a manual search of defined strings for mangled-looking identifiers could confirm class names directly; not yet attempted successfully (no RTTI analyzer was available in the Ghidra build used so far).

**Update — resolved, important methodology bug found and fixed:** the original "zero callers for `FUN_2011c1b4`/`FUN_2011b910`" result reported above was **wrong**, caused by a real bug, not a finding. `FUN_2011b910` and its neighborhood (`0x2011xxxx`) are **ARM32 code**, not Thumb — confirmed by disassembling `0x2011b910` in ARM mode and getting a clean function prologue that matches the decompiled source exactly (`push {r4-r8,sb,lr}` then immediately `bl FUN_203c63e0`, the first line of the decompile). All prior caller searches in this region had been run in Thumb mode only and found garbage/nothing as a result. **This firmware mixes ARM32 and Thumb-2 by address region** — the `0x203bxxxx`–`0x203cxxxx` dispatcher neighborhood (§8a–8e) is genuinely Thumb and those findings stand, but earlier/lower addresses like `0x2011xxxx`–`0x2022xxxx` are ARM32. **Always verify instruction mode before trusting a "zero callers" result in unexplored address ranges.**

Redoing the caller search in ARM mode immediately validated the fix and confirmed the construction chain:

- `FUN_2011c1b4`: 1 caller, `0x2011b988` — inside `FUN_2011b910`, exactly as the decompiled source shows.
- `FUN_2011b910`: 2 callers, `0x2011b838` and `0x2011b860` — 28 bytes into `FUN_2011b81c` and `FUN_2011b844` respectively (identical offset in both, consistent with them being near-identical trivial wrappers).
- `FUN_2011b81c` / `FUN_2011b844` themselves: **still zero callers, now in ARM mode too** — confirmed not a mode bug this time; they are genuinely only reachable indirectly.

**Ghidra jump-table recovery — investigated, not fixable via settings.** Checked whether Ghidra can be configured to recover the large jump tables it fails on (`/* WARNING: Could not recover jumptable... Too many branches */`). Confirmed via external research: this is a structural limitation of Ghidra's decompiler jump-table algorithm (`JumpBasic`/`JumpBasic2` path-meld analysis failing when too many code paths converge on an indirect branch), not a configurable limit — other people hit the identical message on unrelated binaries, and there's an open upstream Ghidra PR adding support for more jump-table forms, still in progress. No local RTTI analyzer was available in the Ghidra build used for this project either (checked; not present in the analyzer list). **Conclusion: manual reconstruction from raw bytes (as done throughout this project for the dispatchers in §8) remains the only path for tables Ghidra's own analysis can't recover.**

**`FUN_20131100` usage confirmed narrow:** all 62 call sites to this registration helper are *inside* `FUN_2012ade8` itself — nothing else in the codebase calls it. This rules out `FUN_20131100` as a shared/generic registration mechanism; it's dedicated specifically to per-voice parameter binding. A Project-Common-style constructor, if structured analogously, would need its own *different* registration helper — see §8h, where exactly such a helper (`FUN_201c8fa8`) was found.

**Next step for this thread:** `FUN_2011c1b4`/`FUN_2011b910`'s own callers are confirmed fully traced now (just the two trivial wrappers, which are themselves unreachable statically — a dead end for going further *up* this specific chain). The live lead moved to §8h below, which found a different, independently-discovered construction pattern that produced a direct, specific hit on Tempo's address.

## 8g. Guidance for the next session: three live approaches, and what each has already found

Three approaches were in flight when this document was last updated; status of each:

1. **List of every function (fast-decompiled) returning `char *`.** Produced two major finds: §8h's `FUN_20377d20`/`FUN_20377828` (table lookup/allocator pair) and `FUN_2039b6ce` (a string-match helper, signature `char* FUN_2039b6ce(char*, char*)`, used as the comparator inside `FUN_20110e48`, §8h). Worth continuing to skim for more table-lookup-shaped functions (the "scan fixed-stride records between two hardcoded addresses" shape is very recognizable once you've seen it twice).
2. **Top 10 most-frequently (statically) called functions.** Produced `FUN_2039c210`/`FUN_2039c25c` (malloc/free, confirmed, used constantly — not useful as a lead in itself but good context), `FUN_203c6618` (176 calls, a *generic* indirect-call trampoline through an unresolved jump table — same Ghidra limitation as above, heavily used, likely core RTOS plumbing not parameter-specific), and `FUN_2036d160` (171 calls — handle-validate-then-indirect-call pattern against a RAM table at `0x11aca0c0`/count at `iRam11acb458`, same `0x11acxxxx`/`0x11adxxxx` RAM neighborhood as §8h's pool — likely RTOS object/handle dispatch, not parameter-specific, but confirms that whole address neighborhood is live runtime-object territory).
3. **Work backwards from a string to find a table start.** This is how §8h's biggest find (`FUN_2022e044`) was reached, and is the most productive of the three so far — continue this approach first in the next session.

## 8h. RAM-resident object tables and the `0x10000000`–`0x1FFFFFFF` address family

> **Superseded in part (session 4, §11d-1 #1–2).** `FUN_2022e044` (member `+0x6b0`, 128 entries) is **not** Tempo's table: its entries are text-character accessor vtables. `FUN_2022f238` (also 128 entries) is probably another text table (unchecked). The ROM→RAM mapping, the registration/tree analysis, and the list of aggregate-object members below remain valid.

A cluster of discoveries, all pointing to a single, large conclusion.

**Confirmed: a real, working table-lookup pair exists at `0x11ad20d0`–`0x11ad21d4`.** `FUN_20377d20` linearly scans fixed-size 0x34-byte (52-byte) records between these two *hardcoded* addresses, checking a validity-flag byte and a 16-bit ID field at `+0xc`, returning a pointer to the matching record. `FUN_20377828` is the matching allocator: locks a semaphore-like handle (`sRam11ad20cc`, immediately before the table), scans the same range for an empty slot, zeroes it, marks it valid, returns it. Table capacity: **5 slots** `((0x11ad21d4 − 0x11ad20d0) / 0x34)`. Too small to be the parameter/SysEx table; almost certainly a small system resource pool (RTOS object/port handles, consistent with `FUN_2036d160`'s similar pattern in the same address neighborhood, §8g).

**Confirmed: a second, larger, string-keyed table exists at `0x1100a004`.** `FUN_20110e48(name, count)` scans a 5-priority-level × 5-slot grid (record size **0x2010 bytes** — large, holds more than a bare name), matching a string at each record's `+9` against the input name via `FUN_2039b6ce`, with a spinlock (`cRam11007ffe`) and retry-with-yield loop around it (`FUN_2036d024`). On match: consumes the slot, returns a type byte. This is a named-lookup-with-locking pattern — plausibly a command/event registry. **50 call sites found, all tightly clustered in a 4.5 KB span (`0x20111010`–`0x201121a0`)** — strongly suggestive of one large command-name dispatcher checking \~50 distinct names in sequence. The name-string arguments at several call sites were extracted (`0x1035cd54`, `0x1035cd60`, `0x1035cd68`, each paired with a constant `0xbb8`/2984 as the count parameter) but — see below — these addresses could not be read as static content.

**Major conclusion from sessions 1–2, partially overturned by session 3: `0x10000000`–`0x1FFFFFFF` is on-chip SRAM/TCM — but a large, specific sub-range of it (`0x10000000`–`0x105fdaf8`) is populated by a plain byte-for-byte boot-time copy from ROM `0x20090400`, and so *is* statically readable after all, via the mapping `ROM = RAM - 0x10000000 + 0x20090400` (discovered and proven in §11b). This explains most — not all — of the "zero cross-references" results from §8e onward:**

- Two independent attempts to map addresses in this range to file content (`0x1035cd54` and `0x1100a004`, both tried as `VA − 0x10000000`) each landed on real, structured file content that had nothing to do with the target — one on unrelated Thumb-2 instructions elsewhere in the main program, one *inside the already-mapped preset table*, at a non-record-boundary offset. Both are classic signs of a coincidental, wrong mapping, not a correct one.
- The scale of usage is enormous and firmware-wide: **\~1,874 distinct references to the `0x1035xxxx` high-half and \~2,602 to `0x105fxxxx`**, across both ARM and Thumb code, found throughout the entire session (every big-dispatcher case body, this table's name arguments, etc.). Low-half address spans: `0x1035` low-halves cover `0x09e8`–`0xffff` (550 distinct values seen); `0x105f` low-halves cover `0x1db8`–`0xeac0` (294 distinct values seen) — i.e. these are large, heavily-used address ranges, not a handful of constants.
- This is consistent with a common ARM SoC memory map pattern: fast on-chip SRAM/TCM mapped low (here, apparently spanning at least `0x10000000`–`0x11ffffff`+), separate from the slower DRAM where the Program image itself loads (`0x20000000`+, independently confirmed via the vector table, §4).

**Practical implication, corrected by session 3 (§11b/§11c):** for *code* and any data within the specific `0x10000000–0x105fdaf8` copied range, static analysis of the firmware file now *can* reveal real content — proven via an exact instruction-for-instruction match against already-decompiled code (§11b). This is NOT a universal fix, though: (1) the \~11.4MB zero-filled `0x11000000+` BSS range has no ROM source at all — it's genuinely runtime-only, nothing to map back to; (2) data structures that get *written to* by code after boot (e.g. red-black tree nodes built by registration calls, §11c) only have their initial/placeholder ROM content readable this way, not their final post-boot state, since the writes happen in RAM only. Always check which category applies before assuming either "readable" or "unreadable."

**The one significant exception / most promising live lead: `FUN_2022e044`.** A *flash-resident* (not RAM) constructor that sequentially registers IDs `0x00`–`0x7f` (128 entries) via `FUN_201c8fa8`. **Superseded by session 3 (§11c) — the original guess here that index `0x76` (Tempo's `al` byte) was the relevant lookup key was never confirmed and turned out to be the wrong byte.** Session 3 traced the actual live code path (jump table → red-black tree, not a flat array) and confirmed the real key is `am=0x40` (Tempo's `am` byte), registered value `0x10349D10` — see §11c for the correct, code-traced chain. `FUN_201c8fa8` is now known to be a generic shared red-black tree insert (28 call sites total), not a bespoke per-object-kind registrar as first assumed.

**Why this is still the best lead going into the next session:** 128-entry builders keyed by `al` byte are exactly the shape expected for one documented MIDI sub-block's full parameter set (Project Common alone has 13 such sub-blocks per the official "Parameter Base Address" table: General, Send Reverb, Send Delay, Master Effect 1–4, Master EQ, A/D Part Insertion A/B, A/D Part General, USB Audio Input, Scale). **There are almost certainly multiple such builder functions, one per sub-block** — finding and cataloguing them (matching entry-count and value patterns against the documented sub-block parameter lists) is a systematic, promising way to map large parts of the parameter system, independent of whether the RAM-side values can ever be read statically.

**Update — caller found (resolved):** `FUN_2022e044` is called from `FUN_2021e294`, a constructor that builds an aggregate object with multiple sub-object members at fixed offsets, each built by a sibling function via the same `FUN_201c8fa8` registration helper:

| member offset | builder | entries registered via `FUN_201c8fa8` |
| --- | --- | --- |
| `+0x44` | `FUN_2022d778` | 45 |
| `+0x690` | `FUN_2022ddec` | 16 |
| `+0x6b0` | `FUN_2022e044` (Tempo's table) | **128** |
| `+0x6d0` | `FUN_2022f238` | **128** |

Earlier members at `+0x3a0`/`+0x3bc`/`+0x580`/`+0x590`/`+0x650`/`+0x670` use different, unrelated helpers (`0x201c98a0`, `0x201ca004`, `0x2026874c`, `0x20268c60`, `0x20268aac`, `0x202691c8`) — not yet examined. This confirms the §8h prediction that sibling 128-entry builders exist (`FUN_2022f238`), and that the sub-blocks are members of one aggregate object (constructed by `FUN_2021e294`) rather than independent globals. Of `FUN_201c8fa8`'s 1,676 total call sites, 1,359 are a separate, much larger cluster (`0x202126d8`–`0x2021e0f0`) unrelated to this aggregate — not yet investigated. **Not yet done:** identify which Project Common sub-block `FUN_2022f238` and the 16-entry `FUN_2022ddec` correspond to (the 16-entry one is a good candidate for a small sub-block like Scale or Master EQ); trace callers of `FUN_2021e294` itself to name the aggregate object's type.

**Other next actions for a fresh session:**

1. Check a few neighboring entries in `FUN_2022e044` (e.g. `0x75`, `0x77`, or any `al` byte for a sub-parameter whose expected behavior is already known) to see if their registered constants are also in the `0x1034xxxx`/`0x1035xxxx` family — would confirm the whole table is uniformly pointer-valued.
2. Separately, `rtg_if_message.cpp`, `bluetooth_midi_adapter.cpp`, and the large `de-21mode-b-tg/src/{uef,ndd,rtg}/*.cpp` build-path cluster were found in the strings list. The `de-21mode-b-tg` source tree (file names like `up_swp70_dsp_block.cpp` — "SWP" is a real Yamaha tone-generator chip naming convention, e.g. SWP30/51/70) **strongly suggests a separate tone-generator/DSP subsystem**, compiled from a different source tree than the main sequencer code, and plausibly running on a separate core — a plausible explanation for *why* a large, consistent, unmappable address family exists at all (it may be that core's own address space, not simple SRAM, though the practical conclusion — can't be read statically — is the same either way). Not confirmed; worth keeping in mind if revisiting the SRAM/TCM theory. Standard libstdc++ RTTI base-class name strings (`St10ctype_base`, `St8ios_base`, etc.) were also found, confirming genuine C++/libstdc++ use but are not application-specific and not a useful lead on their own.

## 9. Live hardware MIDI capture (user-provided, confirmed)

Real SysEx traffic captured from a running unit while pressing panel buttons. Genuinely new data — not present in the public MIDI Data List or in seqtrak-docs (which had explicitly left button-broadcast behavior untested).

- **Record button** broadcasts a clean, isolated message on every press/release edge: address `01 10 21`, value `01` on press, `00` on release. One message per edge, no noise. This is the cleanest observed signal of anything captured so far — a strong candidate trigger for any tap-tempo gesture, external or internal.
- **Tempo** (`30 40 76`, our documented address) fires live on real hardware when BPM− is pressed: captured sequence `0x5B→0x5A→0x59` (91→90→89), a clean one-step-per-press decrement, confirming the documented SysEx format end-to-end on real hardware.
- **Addresses `01 10 2D`, `01 10 2E`, `01 10 36`** also appear on both Page-press and BPM-press captures, with multi-byte payloads. These look like generic UI/display-state telemetry (possibly “active page index”) rather than anything button- or tempo-specific — noisy, deprioritized.
- The `01 10` block itself does **not** appear in the documented “Parameter Base Address” table (System/Bulk Control/Project Common/Project Track/Sound Common/.../SAMPLER Sample) — it's an undocumented address space, likely ephemeral/live transport-and-UI state rather than a saveable project parameter.

**Negative result, worth recording:** searched the full 64 MB image for both confirmed address triples (`01 10 21` and `30 40 76`) as contiguous literal bytes. Tempo: zero hits anywhere. Record: 4 hits, all confirmed false positives (coincidental matches inside real ARM32 instruction encodings in the early, non-Thumb part of the code region). Conclusion: the firmware does **not** store these wire-format addresses as contiguous byte triples; the big dispatchers (§8a/8b) key on a compact single-byte internal ID (0–75ish), so there must be a translation step between wire address and internal ID that isn't a simple 3-byte table — possibly split fields (block ID as one unit, offset as another) or a computed mapping rather than a flat lookup. 2-byte block-ID searches (`01 10`, `30 40` in both byte orders) were tried and are far too common (hundreds to thousands of hits) to isolate anything without a better-constrained search. Not pursued further for now.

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

## 11. MIDI / SysEx protocol (external reference, confirmed)

From the official MIDI Data List PDF, independently corroborated by jaeggerr/seqtrak-docs (hardware-verified round trips):

- **Parameter Change:** `F0 43 1n 7F 1C 0C ah am al dd...dd F7`
- **Tempo** lives in the "Project Common" block: `ah=30 am=40 al=76`, 2 data bytes, 14-bit value split as 7-bit MSB/LSB (`value = (byte1<<7)|byte2`), range 5–300, default `00 78` = 120.
- Example, 120 BPM: `F0 43 10 7F 1C 0C 30 40 76 00 78 F7` — confirmed working on real hardware by a third party.
- Firmware code path now traced in full, session 2–3 — see §11b/§11c below.

## 11b. Tap-tempo hunt — session 2 log, dead ends, and the ROM→RAM breakthrough

**Dead ends, confirmed closed (don't re-try these):**

- `FUN_20145f4c_parameters` is the real inbound-SysEx address parser: offsets +1='C', +2=msgtype(0x10/0x30), +3/+4=gh/gl(0x7F/0x1C), +5=id(0x0C), +6/+7/+8=ah/am/al. For ah not in a short special-case list, it falls to `FUN_20145e28`, an ARM jump table (`ldrls pc,[pc,r3,lsl#2]` at 0x20145e44, table at 0x20145e4c, 26 entries for ah 0x30-0x49, index = ah-0x30).
- `FUN_20144c88_some_kind_of_sorter` / `FUN_201437ec` / `FUN_20135d6c` / `FUN_20145d74` / `FUN_20145cf4` and the \~10 callers of `FUN_20145cf4` are the **polyphonic note/voice engine** (note-on/off, sustain CC, voice stealing, legato) — confirmed unrelated to Tempo/Record. `FUN_20145cf4` (generic internal-ID→live-object lookup, vtable+0x128 setter call) has no callers outside this cluster.
- Two numeric-signature searches (CMP/MOVW for 5 and 300 as a tempo-clamp guess; movs #0xF0 near #0x43 as a SysEx-header guess) each produced exactly one real candidate, both false positives: a hardware peripheral reset routine (`FUN_2036ddd8`, 0x80400000-0x80408100 MMIO range) and per-voice DSP envelope/pitch-coefficient math.
- A panel-control name string table at VA **0x203ed52c** lists \~94 control names incl. `bpm+`/`bpm-`/`record`, but also debug/reflection-only strings (`Model_PanelParameter`, `Port_Ebs*`, LED-color enum names) — an exhaustive search for a parallel ordered pointer array found zero matches. **Closed.**
- `FUN_203c67c0`'s single-target trampoline resolves to an interior cleanup/unwind label, structurally uninteresting. Its 5 callers (`FUN_2028f800`, `FUN_2028fd34`, `FUN_2028db6c`, `FUN_20290210` ×2) are a fresh, unexplored `0x2028xxxx` cluster — not investigated.

**THE BREAKTHROUGH — the ROM→RAM boot-copy mapping (confirmed, high confidence):**

The real ARM exception vector table is at **VA 0x20040400** (file-start is the "#8Z33" header string, not vectors). Reset vector → `0x200406f8`: textbook ARMv7-A CRT0 (MMU/cache setup, per-exception-mode stacks, then calls `0x200409d8`). That function calls `0x2004091c`, the **.data/.bss RAM-init dispatcher**, which copies several ROM→RAM regions including, critically: **ROM 0x20090400 → RAM 0x10000000..0x105fdaf8** (\~6.2MB) — and a separate zero-fill of RAM `0x11000000..0x11b607c0` (\~11.4MB .bss, no ROM source).

The first range contains the entire "RAM-resident, unreadable" address family that blocked multiple investigations. **Mapping formula: `ROM_addr = RAM_addr - 0x10000000 + 0x20090400`**. Verified: applying it to the jump table's shared fallthrough target lands on code **instruction-for-instruction identical** to the already-decompiled `FUN_20145f4c_parameters` — independent proof the formula is correct. This code is static and compiled, just relocated to RAM at boot for execution speed; it was readable in ROM the entire time.

**Tempo's resolved jump-table handler (ROM 0x20145f30, via the mapping):** reads `am` from the incoming message, looks up a per-am table at **RAM 0x1035da9c** (am as direct byte index), tags the output with category byte 0x30, returns `table[am]` as the internal ID. Five of six implemented handlers in this jump range (0x30,0x31,0x41/0x42,0x48,0x49) follow this shape with different table addresses; the other 20 of 26 slots unconditionally return 0xff (unimplemented).

**Also confirmed this session (IL2CPP dump of SEQTRAK Windows companion app v1.2.0, internally codenamed "traksy", via Il2CppDumper):** `ParameterInfo.AddressHighType` enum confirms `Track = Project = 48 (0x30)` and `PCApp = 1 (0x01)` (Record's undocumented block) straight from Yamaha's own source, plus System=0, FMSound=72, Operator=73, StepRec=112, Song=113, Element=65, ElementFilter=66, SampleElement=80. Generic SysEx builders found: `Common.CreateParameterChange`/`SendStatusParameterChange`/`SendParameterChangeWithArrayValue`. No device-memory-read/diagnostic command found in the app (ReadMemory/WriteMemory/Diagnostic/ServiceMode/FactoryTest/VendorCommand all zero hits) — closed avenue. `ProjectData.Tempo` and `SpeedGainUtils.BPM` are both red herrings (saved-project DB field; auto-tempo-from-played-notes analyzer). Live USB descriptor capture found a **second, hidden USB configuration** (Config 2, all 4 interfaces Vendor-Specific Class 0xFF, reusing the standard MIDI interface's bulk endpoints) — real, undocumented, not yet explored.

## 11c. Session 3 — registration/lookup chain traced further; corrected errors

> **SUPERSEDED (session 4) — see §11d.** The chain below is correctly traced as far as it goes (tree structure, node layout, value `0x10349D10`), but its **conclusion is wrong**: `0x10349D10` is the vtable of a text-character accessor, the category-`0x61` tree is a text table, and Tempo is not registered there. The "start here next session" item at the end of this section is **answered** in §11d-3.

**Confirmed chain (built on 11b):** `FUN_2021e294` first calls `FUN_2021e16c`, which registers each sub-block into a **category-level tree** via `FUN_20260B94(this, 0, category_id, member_offset)` — sequential category IDs 0x60/0x61/0x62 for member offsets +0x690/+0x6b0/+0x6d0. **Member +0x6b0 (Tempo's block, built by `FUN_2022e044`) = category `0x61`.** `FUN_20260B94` builds this category tree keyed by the category byte (combined as `(category<<8)|subtype` for other callers, but subtype=0 for these three calls). This is a *separate* tree from each sub-block's own internal tree.

Within a sub-block, `FUN_201c8fa8` (confirmed 28 callers total, a generic shared utility, not Tempo-specific) is a standard **red-black tree insert** — verified via its companion `FUN_2039eb26`, which is textbook libstdc++-style RB-tree rebalancing (rotations, color bits via a 1-byte color field), nothing SEQTRAK-specific. Node layout (24 bytes, pool-allocated via `FUN_2039c210(0x18)`): colour byte at +0x00, left child +0x08, right child +0x0c, key byte +0x10, **stored value pointer at +0x14**.

**Tempo's registered value, correctly read: `0x10349D10`** (ROM address `0x2022f124`, named `DAT_2022f124` in the decompile — this is the value `FUN_2022e044` boxes and registers under key `am=0x40`, Tempo's own am byte).

**Two errors made and corrected this session — flagged so they aren't repeated:**

- Initially read the 128-entry ROM constant table assuming a flat, linear stride-4 array starting at `DAT_2022f054`. **Wrong** — the decompile's own named DAT addresses are NOT evenly spaced (e.g. index 1 is at +8 not +4, index 16 doesn't match a stride-4 computation at all). This produced an incorrect value (`0x10349ef0`) for index 0x40. **Always read the exact address the decompile names for a given index — never assume linearity from a sampled subset.**
- Chased the (incorrect) `0x10349ef0` value assuming it was a C++ object with a vtable pointer at offset 0 (by analogy with the unrelated inbound-MIDI `(**(code**)(*obj+0x128))(...)` pattern from session 2). Following that chain through the ROM→RAM mapping formula led to a region that, on full inspection, was just a single generic 16-byte stub instruction sequence (`ldr r3,[pc,#4]; str r3,[r0]; bx lr; .word 0x103400c0`) repeating identically dozens of times — i.e. not a real differentiated vtable at all. **Discard this whole sub-thread; it was built on the wrong starting value and the interpretation was also unconfirmed.** The ROM↔RAM mapping formula itself (§11b) remains valid and proven — only this specific application of it was wrong.

**Not yet done — start here next session:** determine what `0x10349D10` actually represents (a live parameter object, a numeric ID, a default/sentinel value, etc.) reliably — via Ghidra's own type/class recovery on the tree-node value field, or by finding and decompiling whatever code actually *reads* a tree node's +0x14 value after a successful `FUN_201c8fa8`-style lookup (which would show how the stored value gets used/interpreted, settling this with certainty instead of guessing at raw bytes under time pressure). That is the single remaining link between "we know which 24-byte tree node holds Tempo's registration" and "we know what changes when tempo changes."

## 11d. Session 4 — Tempo path resolved: parameter table, BPM-button handler, tempo setter

**Net result (read this first).** The tempo-change code is found. A BPM+/BPM− press goes: panel button → listener callback `0x200bce24` → `on_button` `0x200bccc0` → (hold/auto-repeat timers) → `bump` `0x200bcba4`, which clamps and calls **`set_param(mgr, 0x29, bpm)` = `0x200a8c50`**. Index **`0x29` is Tempo's row (`30 40 76`, 2 data bytes) in a 290-row runtime-built parameter table**. The panel's controls (including `bpm+`, `bpm-`, `page`, `synth_pad` ×7) are fully identified. **No patch bytes have been written yet.** The remaining unknowns for a tap-tempo patch are listed in §11d-11.

Address convention: **ROM** addresses are file offsets + `0x20040000`. Code listed at `0x1xxxxxxx` is the RAM alias (§11d-2). Unless noted, every address below is given as ROM.

### 11d-1. Corrections to earlier sections (all supersede §8e / §8h / §11c where they conflict)

| # | Earlier claim | Corrected | Confidence |
| --- | --- | --- | --- |
| 1 | §11c: Tempo is registered at tree key `am=0x40`, value `0x10349D10`, in category `0x61` (member `+0x6b0`, `FUN_2022e044`) | `0x10349D10` is a **vtable address** (see 11d-3). The 128-entry tree built by `FUN_2022e044` is a **text-character accessor table**, not Tempo. Tempo is not in it. | **confirmed** for keys `0x40` and `0x76` (both inspected by disassembly); "the whole tree is text" is **likely** (116 distinct vtables at a regular stride, 2 inspected) |
| 2 | §8h: `FUN_2022e044` = "Tempo's table" | Same as #1. `FUN_2022f238` (the other 128-entry builder) is probably also a text/name table — **not checked**. | likely |
| 3 | §11b: `am` table at `0x1035da9c` gives Tempo's internal ID | That table only maps `am=0x50–0x5a → 0..10` (the 11 tracks) and `0x67–0x69 → 7..9`. **`am=0x40` → `0xff`** (unmapped). Tempo does not resolve through this path. | **confirmed** (table read from ROM via the mapping) |
| 4 | §8e / §12 #6: many strings and tables have "zero static cross-references", closed | Largely a **mapping artifact**: with the `0x10000000` mirror applied in Ghidra, strings (e.g. the panel control names) **are** referenced statically. §8e's conclusion that further static searching is pointless is **withdrawn**. | confirmed (user observation + `FUN_20125b74`) |
| 5 | (session 4, intermediate) `FUN_200a870c`/`FUN_200a8c5c` are methods of the `[0x3d]` object | They are methods of the **manager** class (the one built by `FUN_200ac1e4`); `this+0x10` = `mgr[4]` = model. | confirmed |
| 6 | (session 4, intermediate) `FUN_200ae0f0` might be the tempo setter | It is a **UI value-display** routine (value + payload + callback + flags). Not tempo. | likely |
| 7 | Intermediate hypothesis: tempo stored in tenths of a BPM | **Refuted.** The data field is `(b0<<7)\|b1`, `b0 ∈ 0..2`, max `0x17F`; BPM is a plain integer (range 5–300, default `0x0078`). | confirmed (from user + protocol) |

### 11d-2. Address model (supersedes the ROM→RAM notes in §11b where they differ)

`0x2004091c` (the .data/.bss init dispatcher) was re-read this session. It calls the copy routine `0x200407d4(src, dst, dst_end)` five times and the zero-fill `0x200407e0(start, end)` once (the copy routine itself has **not** been read; the third argument is an end address by calls 4 and 5):

| src (ROM) | dst (RAM) | dst end |
| --- | --- | --- |
| `0x20040400` | `0x00000000` | `0x2f8` |
| `0x20060400` | `0x000002f8` | `0x1ebf0` |
| `0x20080400` | `0x00020000` | `0x28038` |
| `0x2068def8` | `0x105fdaf8` | `0x10613b60` |
| `0x20090400` | `0x10000000` | `0x105fdaf8` |
| zero-fill | `0x11000000` | `0x11b607c0` |

- The last two copies are **contiguous in both source and destination** (`0x20090400 + 0x5fdaf8 = 0x2068def8`), so **one** mirror covers `0x10000000–0x10613b60`: `RAM = ROM − 0x20090400 + 0x10000000`, i.e. **file offset = `RAM − 0x10000000 + 0x50400`**.
- **Patching rule:** code that runs at `0x1xxxxxxx` is just a boot copy. To change it, patch the ROM bytes at `ROM = RAM − 0x10000000 + 0x20090400`, i.e. file offset `RAM − 0x10000000 + 0x50400`. Data in the second range: file offset = `RAM − 0x105fdaf8 + 0x64def8`.
- **Ghidra mirror:** *Window → Memory Map → Add*, name `RAM_MIRROR`, **Byte Mapped**, start `0x10000000`, length `0x613b60`, source `0x20090400`, ratio 1:1, R/W/X. Blocks cannot overlap; shrink or delete any existing block over that range first.
- **Jump tables and vtables inside relocated code hold RAM-alias addresses**, which Ghidra cannot follow without the mirror (this is why `FUN_200a84ec` decompiled as `halt_baddata()`; its five case targets are `0x1001824c/0x1001826c/0x10018118/0x1001825c/0x10018128` = ROM `0x200a864c/0x200a866c/0x200a8518/0x200a865c/0x200a8528`). The §8f "Ghidra can't recover jump tables" conclusion partly dates from this same cause.
- The zero-filled `0x11000000+` range is genuinely runtime-only (see 11d-3 for how a table in it was recovered by emulation).

### 11d-3. The parameter index table (runtime-built, recovered by emulation)

- **Location:** RAM `0x11128db0` (inside the zero-filled range, so no ROM copy exists). **Records are 4 bytes: `{ah, am, al, data_len}`**, indexed by an internal **parameter index** (0..`0x121`, 290 rows). Rows `0xea..0x121` are per-part: the sender adds the part number to `am`.
- **Writer:** `0x20194b4c` (immediately after a reader function at `0x20194a08`), a straight-line function of hundreds of `strb imm → [table+off]` stores. **Recovered by running it in Unicorn with `bl` calls skipped** (see §13). The fill finished within about 1,470 instructions (1,105 non-zero bytes of 1,160); the emulation later diverges (post-fill allocation code) — harmless, but **the tail rows were not independently verified**. Cross-check that passes: the Tempo row matches the public documentation exactly.
- **Saved as `seqtrak_param_table.csv`** (columns: idx dec/hex, ah, am, al, data_len, per-part flag).
- **Tempo = row `0x29` = `{ah=0x30, am=0x40, al=0x76, len=2}`.** The same block, `ah=0x30 am=0x40`:

| idx | al | len | idx | al | len |
| --- | --- | --- | --- | --- | --- |
| `0x27` | `0x7a` | 2 | `0x2b` | `0x7e` | 1 |
| `0x28` | `0x7c` | 2 | `0x51` | `0x63` | 1 |
| **`0x29`** | **`0x76`** | **2** | `0x52` | `0x65` | 1 |
| `0x2a` | `0x7f` | 1 | `0x53`/`0x54` | `0x66`/`0x68` | 1 |

  (Rows `0x13, 0x1d, 0x1f, 0x20` are `ah=01 am=10 al=15/20/22/23`, the group of 8 direct callers of `0x200a870c`; their meaning is not identified.)
- **What `0x10349D10` is:** the vtable of one **stateless accessor class** per tree key. Registration `malloc(4)`s a box holding just the vptr and inserts it in the tree. The vtables are 40-byte records (8 function slots + 2 zero words, i.e. `-fno-rtti`) at a **`0x28` stride in key order** starting at `0x10349d10` (key `0x76` → `0x1034a580`). Slots 0–1 are destructors, slots 2–5 shared base methods, **slots 6/7 = per-key setter/getter that read/write one *character* of a text field** (the setter maps values `1..0x1f` to `0x20`). The byte each key touches differs: key `0x40` uses offset `0x14` of a ~0x84-byte block copied out of a name object, key `0x76` a 16-byte string object at owner `+0x2a8` (only these two were inspected).

### 11d-4. Outbound SysEx path (parameter changes the device emits)

- **Format:** `F0 43 10 7F 1C 0C ah am al data… F7`; data = `len` 7-bit groups, **most significant first**; per-part rows use `am + (part & 0xf)` (see `0x200a8e08`: `am + group*0x10 + (part & 0xf)`).
- **Builders** (decompiled by the user): `FUN_20136078(this, ah, am, al, data, len, direct)`, `FUN_20136218(this, idx, …)` (zero data), `FUN_20136370(this, idx, part, value, direct)`. Each feeds the router `FUN_20135f84` with **source = 1**, or writes straight to the output queue at `this+0x5c`. `FUN_20136370` has 8 direct callers (indices `0xea–0xee`, `0x101`) and `FUN_20136218` has 2; none passes `0x29` — Tempo does **not** use them.
- **The path Tempo actually uses** is the **manager emitter** below (11d-6): `set_param` → `0x200a870c` → observer → SysEx. Generic sender: `0x200a83f4` (prologue builds the `F0 43 10 7F 1C 0C` header; likely).

### 11d-5. Inbound path and the router

- `FUN_20135f84(this, buf, len, source, force_forward)` is the **MIDI input router**: if `source==4`, `FUN_20135eb0` (address filter over 6-byte entries at `this+0x368..0x36c`) can swallow the message; otherwise the engine parser `FUN_20147f0c(*(this+0x50), buf, len, source)` runs. **That function returns 0 = consumed, nonzero = not handled**; unhandled messages are copied into a 0x2000-byte buffer at `(this+0x58)+0x38` and posted via `thunk_FUN_200671b4` (an indirect jump). If `source != 4` the message is also forwarded unconditionally to the object at `this+0x5c` (looks like MIDI thru/merge). `force_forward != 0` skips parsing entirely.
- Callers pass `source` = 1 (the three builders above), 4 (two sites at `0x201371ec`, `0x20137364`), 3 (six sites in the `0x2014xxxx` handler cluster, likely re-emission), plus two unresolved (`0x2013d8c8`, `0x20143a64`).
- **Tempo is not consumed by the engine parser** (`am=0x40 → 0xff`, return 1). Where an inbound Tempo SysEx *is* acted on is **still unknown** (see §11d-11).
- `0x20194a08` (entry; `cmp r1,#9` precedes the `push` at `0x20194a0c`) is a **"message is in the registered set" filter**: for `buf[1]==0x43` it loops a u16 index vector at RAM `0x11128da4`, comparing `buf[6..8]` with table rows; otherwise it matches byte patterns from a vector at `0x11129238` (`0xff` = wildcard). Callers: `0x2011502c`, `0x20115098`, `0x20116e24` (not examined). The vectors are runtime-filled; whether index `0x29` is in them is unknown.

### 11d-6. Manager class and the observer chain

- **`FUN_200ac1e4`** is the constructor of a large **manager** object (call it `mgr`; ~`0x28e*4` bytes), building ~30 subsystem objects: `mgr[3]`, `[4]` (model), `[5]`, `[6]`, `[7]` (**panel**, from singleton accessor `FUN_20128254`), `[0x1e]…[0x38]`, plus small `{vptr, owner}` handler objects `[0x39]…[0x41]`. It also builds four 2000 ms timer objects (`[0x59],[0x61],[0x68],[0x69]`).
- **Observer registration pattern** (*likely* — shape of the code, not a stated fact): small objects are inserted into linked lists (`FUN_2039c724`; list head allocated on first use as `{self,self}`; node `{next, prev, observer}`) belonging to model sub-objects, guarded by a lock-style call (`vtbl+0x44`) and flag bits. Eleven per-track lists (stride `0xf8`, `0xaa8` total) get `mgr[0x3a]`; **`mgr[0x3c]` goes into one global list at `model+0x194`**.
- **`mgr[0x3c]`** is a 0x14-byte object, vtable **`0x10337368`** (ROM `0x203c7768`, a 5-slot vtable in an array at `0x20` stride): fields `+4` owner (`mgr`), `+8` (`mgr+0x3c`), then four u16s `+0xc/+0xe/+0x10/+0x12`. Its **slot 2** = `FUN_200a84ec`, a **property setter with a field selector in `r3`**: case 0 → `+0xc` (parameter index), 1 → `+0xe` (part), 2 → `+0x10`, 3 → `+0x12`, **4 → build and send the SysEx** (checks `idx ≤ 0x121`, reads the table). Field meanings are inferred from usage; case 4 was only partly read.
- **Emitters** (manager methods; `this+0x10` = model): `FUN_200a870c(mgr, idx, x)` and `FUN_200a8c5c(mgr, idx, part, value)`. Each sets a phase counter at `model+0x19a`, takes the **first** list node of `model+0x194` (`head->next`, observer at node `+8`) and calls `observer->vtbl[2](observer, model+0x174, &u16, phase)` for phases 0 (idx), (1 part,) 3, then 4 with a value fetched via `(model+0x174)->vtbl[0xa8]`. (Ghidra drops the 4th argument on the first calls; the phase value is the inferred `r3`.)
- **`0x200a8c50` is a thunk: `cmp r1,#0xe9; bxhi lr; b 0x200a870c`.** It is `set_param(mgr, idx, value)` with **60 direct callers** passing every kind of index. `0x200a8c5c` (22 callers) is the per-part variant (idx `0xea..0x121` only).
- Three sites in the BPM handler call it with `idx = 0x29`: `0x200bcbe8` (`bump`), `0x200bcd74`, `0x200bcddc`.
- Whether `set_param`/the emitter *also* changes the engine's actual tempo, or only broadcasts and notifies, is **not yet established** (see 11d-11, unknown U3).

### 11d-7. Panel controls

- **`FUN_20125b74(this=panel+0x74, parent, name)`** constructs the control table (`FUN_20126dcc` is the panel class; it calls it with `this+0x74` and name string `0x1035d284`; the only caller). The table contains ~50 named controls. **Confirmed by exact offset matches**: the BPM handler uses `panel+0x658` / `panel+0x680` (= container `+0x5e4`/`+0x60c` + `0x74`) and `panel+0x180` (= `master` at container `+0x10c`).
- **Control object** = `0x28` bytes: `+0` vptr (stepped base `0x10353d38` → temp `0x10339a58` → final `0x10339b40`, a 28-slot vtable shared by all controls), `+4` u16, `+8` flag byte, `+0x14` name pointer (array elements have none), **`+0x20` listener-list head**, `+0x24` pointer to a global at `0x105fdbf8`. The "register" call each control makes through that global lands on `bx lr` stubs in the static image (`0x1009e788`, slot 2), so it is a no-op at boot unless the object is replaced at runtime.
- **Groups** (`beat_pad`, `synth_pad`) are group objects holding a heap array: array pointer at group `+0x2c`, **u16 count at group `+0x30`**, elements `0x28` apart. `beat_pad`: group at container `+0x2c`, array ptr container `+0x58`, **16** elements. `synth_pad`: group at container `+0x88`, array ptr container `+0xb4` (heap, 0x118 bytes), **7** elements.
- **Control offsets** (container = `panel+0x74`; add `0x74` for panel-relative):

| control | container offset | panel offset |
| --- | --- | --- |
| `beat_pad` group / array ptr | `+0x2c` / `+0x58` | `+0xa0` / `+0xcc` |
| `record` | `+0x60` | `+0xd4` |
| `synth_pad` group / array ptr | `+0x88` / `+0xb4` | `+0xfc` / `+0x128` |
| `master` (**labelled "ALL" on the hardware**, user-reported) | `+0x10c` | **`+0x180`** |
| **`page`** | `+0x3dc` | **`+0x450`** |
| **`bpm+`** | `+0x5e4` | **`+0x658`** |
| **`bpm-`** | `+0x60c` | **`+0x680`** |

  Other names constructed: `fx_all, fx_single, kick, snare, clap, hat1, hat2, perc1, perc2, synth1, syhtn2` (sic), `sample, sound1–4, play, solo, mute, delete, volume-, volume+, octave, length, key, scale, sampling, undo_redo, clear_fx, swing, project, advance_sound, advance_fx`. Several name strings are shared-tail pieces of longer strings; treat a name as authoritative only with its constructor.
- Panel object = `mgr[7]` (singleton via `FUN_20128254`; **confirmed by the offset matches above**).

### 11d-8. The BPM handler (tempo UI) — the key finding

Constructor `FUN_200bcf10(this, mgr, model=mgr[4], panel=mgr[7], timer_mgr=&mgr[8])` (`&mgr[8]` = byte offset `+0x20` in the manager); instance = `mgr[0x23]` (`0x4c` bytes, vtable `0x10337748`).

**Fields (derived from the constructor and the functions below):**

| off | meaning | conf. |
| --- | --- | --- |
| `+4` | `mgr` | confirmed |
| `+8` | result of `FUN_200aba84(mgr)` (a state object queried by `0x200b2dd4(this[2], id)`) | likely |
| `+0xc` / `+0x10` / `+0x14` | model / panel / timer manager (`&mgr[8]`, an embedded object at manager `+0x20`) | confirmed |
| `+0x18` / `+0x1c` | 1000 ms timers for BPM+ / BPM− (callbacks step +1 / −1, flag 1) | confirmed |
| `+0x20` / `+0x24` | 50 ms timers for BPM+ / BPM− (callbacks step +1 / −1, flag 0) | confirmed |
| `+0x28…` | connection list used by `FUN_200bb880` | speculative |
| `+0x38` / `+0x3c` | observer objects registered on model properties **1** (object at `FUN_2018c478+0xd8`) and **0x1d** (object at `FUN_2018c75c+0x78`) | confirmed (registration) |
| **`+0x40`** | **working BPM** (u16) | likely |
| `+0x42` | repeat counter (byte, counts 50 ms ticks up to 4) | likely |
| **`+0x44` / `+0x46`** | **max / min** (u16), read from the property object at construction (`vtbl+0xc4`, `vtbl+0xc8`) | likely (from the clamp in `bump`) |
| `+0x48` | **the project's starting tempo** — the both-buttons reset restores it (user-reported: BPM+ and BPM− together reset to "the starting value for the recently opened project"); also written by `0x200bce94` | likely (code) + user-reported |

**Button wiring (confirmed):** each of `bpm+` / `bpm-` gets a 0x10-byte listener inserted into the control's list at `control+0x20`; listener `+8` = the BPM handler, **`+0xc` = direction (+1 / −1)**; final vtable `0x10337728`, **slot 2 = `0x200bce24`**.

**Functions:**

| ROM | role |
| --- | --- |
| `0x200bce24` | listener callback: calls `0x200a8aa0(mgr)`, then `0x200b05d4(mgr, 0x15, pressed)`; if that returns 0, `0x200b0fd0(mgr, 0x15)`, then tail-calls `on_button(this, pressed, direction)`; `pressed = (event byte == 1)` |
| `0x200bccc0` | **`on_button(this, pressed, dir)`** — see gesture table below |
| `0x200bcc04` | **`step(this, delta, flag)`**: `flag≠0` (hold timer fired): starts the 50 ms repeat timer for that direction, `+0x42 = 1`, then `bump(this, delta, 1)`; `flag=0` (repeat tick): if `+0x42 ≤ 3` increment it and return (ramp-up delay), else `bump(this, delta, 1)` |
| **`0x200bcba4`** | **`bump(this, delta, flag)`**: `new = cur(+0x40) + delta`; `if new < [+0x46] → [+0x46]` else `min(new, [+0x44])`; **if `new ≠ cur`: `0x200a8c50(mgr, 0x29, new)`** (call at `0x200bcbe8`); then tail-calls `apply` |
| `0x200bcac8` | `apply(this, value, notify, flag)`: UI display update (calls `0x200ab28c(mgr, 4, buf, value)` with value/min/max, then `0x200afd98`, `0x200ae0f0` or `0x200ab984`/`0x200abce4`) |
| `0x200bce94` | method on the BPM handler (`r4 = this`): stores `+0x48 = +0x40 = value` after state checks `0x200b2dd4(this[2], 0xa / 0xd)`, then `apply(this, value, 0, 1)`; **likely** invoked when the model's tempo changes |
| `0x200bcc70 / 84 / 98 / ac` | timer invokers: `step(this, +1,1)`, `(−1,1)`, `(+1,0)`, `(−1,0)` |
| `0x200bc8e8`, `0x200bca18`, `0x200bce10` | release handler / ALL+BPM+ (metronome toggle, user-reported) branch / another branch — **not read** |
| `0x200b91d0(timer_mgr, timer)` → `0x200b9150` | timer start: allocates `{timer_mgr, timer}`, builds a functor, posts it to `timer_mgr+4`; `0x200b9150` **not read** |
| `0x200b1cf8(mgr, control_ptr)` | **"is this control held?"** — likely (used for `master`, `bpm+`, `bpm-`) |

**Timer objects** (`0x20` bytes, vptr `0x103372a8`): `+8` interval ms (1000 or 50; the other timers in `mgr` use 2000), functor `{manager, invoker}` at `+0x14/+0x18` cloned into `+0xc`, `+0x1c` = 0, **`+0x1d` = 1 for the 1000 ms hold timers, 0 for the 50 ms repeat timers** (meaning speculative, probably one-shot vs repeating). Timer manager and tick source are **not identified**.

**`on_button` gesture table (read from disassembly):**

| situation | behaviour |
| --- | --- |
| release (`pressed=0`) | tail-call `0x200bc8e8(this, dir)` (not read) |
| press, `master` (ALL, `panel+0x180`) held | if `dir ≤ 0` return (ALL+BPM− does nothing here); else, if `0x200b2dd4(this[2],5)==0` → `0x200bca18(this)`, else `0x200b02d0(mgr, 0x39)`. **User-reported (not verified): ALL + BPM+ toggles the metronome**, so these two calls are presumably the metronome toggle (one per state of the `0x200b2dd4(…,5)` check) — inference only |
| press, **both** `bpm+` and `bpm-` held | **reset**: if `+0x40 ≠ +0x48` → `set_param(mgr,0x29,+0x48)`; `apply(this,+0x48,1,1)`; `0x200bc8e8(this,+1)`, `0x200bc8e8(this,−1)` (cancels the timers, presumably) |
| otherwise (single press) | if `0x200ab278(mgr,this)==0`: `apply(this,+0x40,1,1)`; **`set_param(mgr,0x29,+0x40)`** (re-asserts the current value); start the 1000 ms timer for that direction. (Branch when `0x200ab278 ≠ 0` → `0x200bce10`, not read.) |

### 11d-9. Property-object convention (new, likely)

A property holder object has: **id selector u16 at `+0x26`** (e.g. `*(u16*)(prop+0x26) = id` immediately before a call), **vtable slots `+0xa4` = set, `+0xa8` = get, `+0x28` = size/count, `+0xa0` = get-for-observer, `+0xc4` = max, `+0xc8` = min, `+0x44` = lock**. The same convention appears with the object at `part+0x30` (id at `+0x56`). Per-part property IDs seen: `0x28, 0x29, 0x33, 0x34, 0x3b, 0x78, 0x79, 0x7a` — a **different ID namespace** from the table index (see 11d-10).

### 11d-10. Dead ends and false positives (don't repeat)

- **BPM clamp search:** ARM immediates `300/301` — 54 sites; 11 `mov/cmp` in app code, **none** is a BPM clamp (most are `add/sub sp,#0x12c` or struct offsets). The only two `cmp #0x12c` are in the `0x2036xxxx`/`0x2037xxxx` range (library-looking). No `5,300` min/max pair exists in data (u16, u32, or stride-4 layouts). The actual clamp is `bump`'s min/max from the property object, which is why constants never appeared.
- **Default `0x0078`:** the only `mov #0x78 → strh` hits are **property IDs `0x78..0x7a`** in an unrolled per-part snapshot function (`0x201aff84`), not a tempo default. Likewise `0x29` stored via `strh` at `0x201b0778`, `0x202006a4`, `0x20205d78` etc. = per-part property IDs (single-byte getters, part selected from `r4&0xf` / `r4>>4`), not Tempo.
- **Immediate `0x29` into `r1` before the *value* builders** — none; Tempo goes through the thunk.
- **`FUN_200a84ec` / `FUN_20208b34` / `FUN_201a8da8`**: the last two names pasted in session 4 were not the functions at `0x200a8b34` / `0x200a8da8` (which are table-reading builder mirrors); don't use them as references.

### 11d-11. Tap-tempo plan — requested gestures, known pieces, open unknowns

**Requested behaviour (user, session 4, revised):** a tap gesture implemented as **either** (A) **`page` held + any synth-pad key**, **or** (B) **`bpm+` held + any synth-pad key** — *both* implemented, for handedness. (An earlier version of (B) used both BPM buttons; the user dropped that, which also removes the collision with the built-in both-buttons reset.) The hardware button the firmware calls `master` is labelled **ALL**; ALL must not be part of either gesture (ALL + BPM+ = metronome toggle, user-reported, unverified).

**Known building blocks:**
- Tempo set primitive: **`bump(this, B − [this+0x40], 1)`** at `0x200bcba4` would clamp to the property's min/max and call `set_param(mgr, 0x29, …)` and the UI update in one go (*inference*, untested). `this` = `mgr[0x23]` (`mgr+0x8c`). Alternative lower-level: `0x200a8c50(mgr, 0x29, bpm)` plus `apply`.
- Held-state query: `0x200b1cf8(mgr, control_ptr)`; control pointers: **`page` = `panel+0x450`**, `bpm+` = `panel+0x658`, `bpm-` = `panel+0x680`, pad *k* = `*(panel+0x128) + k*0x28`, `k = 0..6` (synth pads; `beat_pad`: `*(panel+0xcc) + k*0x28`, `k = 0..15`), with `panel = mgr[7]`.
- Clamp limits: `this+0x46` (min) and `this+0x44` (max) of the BPM handler.
- Patching: same-length ROM edits are proven (§10); the recompressor is byte-exact, so structurally different patches are possible in principle. Code lives at the RAM alias but is patched in ROM (11d-2).

**Interactions to design around (from `on_button`):**
1. **Gesture B (`bpm+` + pad) still touches BPM+'s normal behaviour.** Pressing BPM+ runs the single-press path: re-asserts the current value (`set_param(mgr,0x29,+0x40)`) and **starts the 1000 ms hold timer**. If BPM+ is held for more than 1 s while tapping, the hold timer fires and `step(+1)` begins (then 50 ms auto-repeat after the 4-tick ramp-up), so the tempo would creep up during a long tap session unless the patch cancels that timer (e.g. via the release/cancel routine `0x200bc8e8`, **unread**) once a pad tap is detected. BPM+ **release** (`0x200bc8e8`, unread) may also apply a +1 step; unknown. Gesture B does **not** use BPM−, so the both-buttons reset branch is not triggered (unless the user also presses BPM−).
2. **ALL (`master`) + BPM+** is the metronome toggle (user-reported, unverified) — a tap gesture must not engage when ALL is held, or it will conflict.
3. **Pads and `page` have their normal functions** (pads play/select, `page` pages); a tap gesture must either suppress those or tolerate them.

**Open unknowns (what must be found before writing a patch):**
- **U1 — where synth-pad press events are handled (RESOLVED in §11d-11d: `on_pad` `0x200d6dc8`).** Pads are `0x28`-byte controls of the same class; their listener wiring has **not been read**. A tap hook must catch pad presses and test `page` / BPM held-state. Candidate approach: find the constructor/binder for the pad group (`FUN_20125ad0` and the object that owns `synth_pad`) and the code that attaches pad listeners.
- **U2 — a time source.** Timers are posted to a `timer_mgr+4` queue via `0x200b9150` (unread); no free-running tick/clock getter has been found. Options: reuse the timer-object mechanism (a repeating short timer incrementing a counter), or find the RTOS tick call (eForce).
- **U3 — does `set_param` change the engine tempo?** Established: it requests a SysEx broadcast and the BPM handler's value (`+0x40`) refreshes via a model-property notification (`0x200bce94`, *likely*). Not established: that the audible/sequencer tempo is stored/applied through this same path. A hardware test (patching a button to call `set_param` with a fixed BPM) would settle it cheaply.
- **U4 — where an inbound Tempo SysEx (`30 40 76`) is consumed** (the engine parser returns "not handled"; the forwarded buffer's consumer is unread). Useful as an alternative way to set tempo.
- **U5 — code space** for the patch (candidate found in §11d-11d: the manager's destructor D1, 2,156 usable bytes): find zero-padded/unused regions inside the copied range, or rewrite an existing function in place.
- **U6 — `0x200bc8e8`, `0x200bca18`, `0x200bce10`, `0x200b9150`, `0x200ab278`, `0x200b05d4`, `0x200b0fd0`, `0x200a8aa0`, `0x200b2dd4`** are unread helpers on the BPM path.

**Suggested order:** (1) read `0x200bc8e8` (BPM release/cancel — now important for gesture B), `0x200b9150`; `0x200bca18` is probably the metronome toggle and can be skipped; (2) find pad-listener wiring (U1); (3) find the tick source (U2); (4) minimal hardware experiment for U3 (e.g. change a constant in `bump`'s `0x29` call site or force a fixed BPM on a gesture); (5) write the tap logic (average of the last ~4 intervals, timeout reset after ~2 s, clamp to `[+0x46, +0x44]`); (6) flash and test.

### 11d-11a. Tap-tempo specification (decided with the user, session 4)

**Facts reported by the user (hardware/manual, not verified in firmware):**
- Neither combo (`page` + pad, `bpm+` + pad) is used by any other function.
- BPM+ and BPM− together reset the tempo to the starting value of the most recently opened project (so `+0x48` is that starting tempo, and the reset branch in `on_button` is harmless to us).
- External tempo sync overrides whatever tempo is saved, so the patch does **not** handle sync. The tempo display is **out of scope**.
- **Synth pad section layout:** two rows of four keys. The upper-left key is the Record button (the separate `record` control, `panel+0xd4`); the other seven keys are the scale-locked synth pads (the 7-element array at `*(panel+0x128)`, elements `0x28` apart). **Assumed numbering** (left to right, top to bottom, skipping Record): row 1 = pads 1, 2, 3 (columns 2–4); row 2 = pads 4, 5, 6, 7 (columns 1–4).
- Mapping of firmware array index *k* (0..6) to physical pad *k+1* is **assumed, unverified** (see U1b).

**Behaviour:**
1. **Arming:** taps count only while **(A) `page` is held** or **(B) `bpm+` is held**; the taps are synth-pad presses. **The pads still sound** (no suppression).
2. **Pad sides:** **left = pads 1, 4, 5 = eighth-note taps; right = pads 2, 3, 6, 7 = quarter-note taps.** No smart combining: a sequence needs **eight consecutive taps on the same side**. *Assumption:* a tap from the other side restarts the sequence (it becomes tap 1 of a new sequence on that side).
3. **Window:** keep the timestamps of the **most recent eight taps** and discard older ones. The tempo updates when eight are present. *Assumption:* once eight taps have been collected, **each further tap re-computes from the latest eight** (rolling update), not in batches of eight — correct this if a batch was meant.
4. **Calculation:** average interval = `(t8 − t1) / 7` ms. **Quarter side: BPM = 60000 / avg. Eighth side: BPM = 30000 / avg.** Round to the nearest integer and clamp to the handler's limits `[+0x46, +0x44]` (5–300). Apply with `bump(this, B − [this+0x40], 1)` (§11d-11).
5. **Timeout:** the sequence is discarded **2 s after the last tap** (*assumed measured from the previous tap, not from the first*) **or immediately when `page` (A) / `bpm+` (B) is released**.
6. **Consequences of the 2 s timeout:** the slowest tappable tempo is 30 BPM on the quarter side (2000 ms intervals) and 15 BPM on the eighth side, so tempos below that cannot be tapped. At the fast end, 300 BPM is 200 ms quarter / 100 ms eighth intervals; **a 10 ms clock suffices** (error ≤ Δ/7 per interval, §11d-11c).

**Implementation consequences / new unknowns:**
- **U1b — pad identity (still open; see §11d-11d):** the pad-press handler must tell which of the 7 pads was pressed (control pointer or index) and map it to left/right; the index↔physical-pad mapping must be confirmed by a hardware experiment or by code.
- **U2 — time source: RESOLVED** (§11d-11c): the UI task updates every 10 ms (`mgr[2] = 10`); hook `update` `0x200a7df0` and accumulate. Remaining: code cave + state storage (U5). The 50 ms / 1000 ms timer objects are too coarse to timestamp taps; an RTOS tick or hardware counter read must be found.
- **U7 — release detection (RESOLVED in §11d-11d: `on_page` `0x200d890c` and `on_button` `0x200bccc0`):** BPM+ release is `on_button(pressed=0, dir=+1)` (`0x200bccc0`), which is easy to hook. **`page` release wiring has not been read.** A fallback is to poll the held-state query `0x200b1cf8(mgr, page_ctl)` at each tap, but polling at tap time cannot detect a release and re-press within the 2 s window (it would wrongly continue the old sequence), so a release hook or a periodic poll is preferred.
- **BPM+ held >1 s** starts the hold timer's auto-step (§11d-11 interaction 1); the patch should cancel it once a tap is registered, or taps could drift the tempo.

### 11d-11b. BPM press/release behaviour and the timer system (session 4, continued)

**BPM release (`0x200bc8e8(this, dir)`) — confirmed from disassembly:** cancels the 1000 ms timer and the 50 ms repeat timer for that direction (via `0x200b9248(timer_mgr, timer)`, which sets `timer[+4] = 0` and posts a *cancel* command) and zeroes the repeat counter `+0x42`. **It does not step the tempo.** So releasing BPM+ after a tap sequence is harmless.

**BPM press has two modes (`0x200ab278(mgr, this)` = `mgr[0x178/4] == this`, i.e. "is the BPM handler the owner of the on-screen value popup"; `mgr+0x178` is written by the popup routine `0x200ae0f0`):**
- *Popup not showing:* the first BPM press only shows the tempo (`apply`) and re-sends the current value, and arms the 1000 ms hold timer (steps only if held >1 s).
- *Popup already showing for the BPM handler:* the press **steps immediately** (`0x200bce10` → `step(this, dir, 1)`), starts the 50 ms repeat timer, and after the 4-tick ramp-up keeps stepping every 50 ms while held.

**Consequence for gesture B (`bpm+` held + pad):** if the BPM popup is already showing, the BPM+ press itself changes the tempo by +1 and, if BPM+ is held for ~250 ms+, the tempo **auto-repeats upward** until the repeat timer is cancelled. If the popup is not showing, the 1000 ms hold timer will fire if BPM+ is held that long. The patch should therefore **call `0x200bc8e8(this, +1)` (cancel timers, zero counter) when the first tap of a gesture-B sequence is registered**. A single +1 from the initial press cannot be avoided without also patching `on_button`, but the completed tap sequence sets an absolute tempo, so that +1 is overwritten. (Timer start/cancel are *queued commands*, so cancelling takes effect on the next timer tick, not instantly.)

**Timer system (confirmed from disassembly unless marked):**
- Timer object (`0x20` bytes): `+4` **elapsed counter**, `+8` **interval** (ms-scale values: 50, 1000, 2000), `+0xc…` cloned functor storage, `+0x14/+0x18` functor manager/invoker, `+0x1c` **active flag**, `+0x1d` (1 for the 1000 ms timers, 0 for the 50 ms ones; meaning unknown).
- Timer manager (`&mgr[8]`, embedded object at `mgr+0x20`): a **command vector** at `+4` (16-byte functor entries, appended by `0x200b9150`, a `push_back` with grow routine `0x200b8fdc`) and an **active-timer array** at `+0x10..+0x14`. Start (`0x200b8f68`) sets the active flag and inserts; cancel (`0x200b8e58`) clears it and erases.
- **Tick: `0x200b8c20(timer_mgr, dt)`**: (1) runs every queued command functor (`0x200abcc4`), then destroys them; (2) for each active timer does **`elapsed += dt`**, and fires it when `elapsed ≥ interval`.
- The tick is called from **`0x200a7df0`, slot 2 of the manager's vtable `0x10337310`** (`bool update(mgr)`), as `0x200b8c20(mgr+0x20, mgr[2])`. **`mgr[2]` is therefore the elapsed time `dt` for that update**, in the same units as the timer intervals (*likely milliseconds*, unverified). The same update also drives `mgr[0x21]` (`0x200ba1f8`), `mgr[0x27]` (`0x200d6948`), `mgr[0x26]` (`0x200cad18`, with `dt`), `mgr[0x35]` (`0x200f9978`, with `dt`) and returns 1.
- **Not found:** who calls `update` (no direct `bl`; the vtable slot is called indirectly), who sets `mgr[2]`, and the update period. The constructor never sets `mgr[2]`; the base-constructor trampolines `0x203c63e0`/`0x203c63b8` resolve to low-RAM library code (`0x273a4`, `0x274bc`) and were not read.

**Time-source status (U2) — RESOLVED in §11d-11c (10 ms tick via `mgr[2]`); the notes below are the intermediate investigation.**
- Negative results: no ARMv7 generic-timer reads (`MRRC p15 c14`), no PMU cycle-counter reads or PMU enables in real code (all hits were data disassembled as code), no tiny MMIO-getter function for `0x80xxxxxx`.
- **Best candidate — accumulate our own clock inside `update`:** hook `0x200a7df0` (or a function it calls) and do `now_ms += mgr[2]`. Resolution = the update period, which is **unknown** (if it is 1–10 ms this is sufficient; 50 ms would be too coarse — see the accuracy estimate in §11d-11a).
- Alternatives: create our own repeating short-interval timer (the same object/functor construction as the BPM handler's), or find an RTOS `get_tim`-style call.
- **A cheap hardware experiment** can bound the update period: with the BPM popup showing, hold BPM+ and film the display; auto-repeat after the ramp-up should step every 50 ms ⇒ ≥ 20 steps/s if the update period ≤ 50 ms. This does not give finer resolution than 50 ms but tells whether the units are milliseconds.

**Dead ends this round:** field-signature search for the tick (`ldrb [t,#0x1c]` + `[t,#4]` + `[t,#8]`: 20 unrelated hits); searching for "store at `[obj,#8]` then call `[vptr,#8]`" (0 hits); scanning movw/movt constants for an MMIO getter (1 non-getter hit).

### 11d-11c. Time source resolved: the UI task updates every 10 ms (`mgr[2] = 10`)

**Hardware confirmation (user):** holding BPM+ with the popup showing steps the tempo at **20 steps/s**, matching the 50 ms repeat timer (so the timer intervals are in milliseconds).

**How `mgr[2]` gets its value (confirmed from disassembly):**
- The manager's base-class constructor (`0x200877a4`, a low-RAM routine; low-RAM `0x273a4`) does `this[1] = owner`, **`this[2] = owner[0x48]`**, and registers `this` with the owner via `0x20087c08` (which `push_back`s it into the owner's **module vector at `owner+0x20/+0x24/+0x28`**). So `mgr[2]` is a **constant copied once from its owning task object**, not a measured delta. The owner base class also holds `+0x4c` = s16 id and registers itself in a global map at `0x11340424` keyed by that id.
- Owner/task constructor: base `0x20088030` (low-RAM `0x27c30`, reached through the PLT stub `0x203c6380`), `[this+0x48] = <5th argument>`.
- Derived task constructor **`0x20090844(A, B, C, D, E, entry)`**: creates a handle from `(A, B×4)` via `0x2036d1a0`, `new(0x54)`s the task object, and calls the base with `D` as the stack argument ⇒ **`owner[0x48] = D`**. Its only callers are 13 consecutive calls in one setup function (`0x200919b4 … 0x20091c28`).

**The 13 tasks** (`A, B, C, D, entry`; `D` = the loop period, units ms-scale):

| call | A | B | C | **D** | entry (RAM alias) |
| --- | --- | --- | --- | --- | --- |
| `0x200919b4` | 28 | 2048 | 4096 | 10 | `0x101da2ec` |
| `0x200919d8` | 2 | 16384 | 16384 | 2 | `0x100fbc78` |
| `0x20091a04` | 11 | 4096 | 16384 | 2 | `0x100a1b3c` |
| `0x20091a28` | 6 | 2048 | 4096 | 10 | `0x100822b4` |
| `0x20091a4c` | 10 | 2048 | 2048 | 10 | `0x1008b41c` |
| `0x20091a70` | 8 | 1024 | 1024 | 10 | `0x100a0d6c` |
| `0x20091a94` | 12 | 2048 | 4096 | 2 | `0x100789c8` |
| **`0x20091ab8`** | **24** | **2048** | **32768** | **10** | **`0x1001743c` = the manager factory `0x200a783c`** |
| `0x20091adc` | 30 | 1024 | 32768 | 10 | `0x101eb0e0` |
| `0x20091bbc` | 6 | 2048 | 4096 | 10 | `0x100822d8` |
| `0x20091be0` | 10 | 2048 | 2048 | 10 | `0x1008b444` |
| `0x20091c04` | 8 | 1024 | 1024 | 10 | `0x100a0d94` |
| `0x20091c28` | 26 | 8192 | 8192 | 10 | `0x10001ae0` |

(Meaning of `A, B, C` is not established — plausibly priority / stack / queue sizes. The manager factory is itself the *entry* of task #8, which is why it has no direct callers.)

**Result: the manager's update runs with `dt = mgr[2] = 10`**, i.e. the software timers tick in **10 ms steps**, consistent with the 50 ms repeat (5 ticks), 1000 ms and 2000 ms timers.

**Accuracy (corrects an earlier overestimate in §11d-11a):** with timestamps quantised to Δ ms, the error of `(t8 − t1)` is at most ±Δ, so the average interval is off by at most **Δ/7**. Δ = 10 ms ⇒ ≤ 1.4 ms per interval (≤ 1.4% at 100 ms eighth-note intervals, ≈ 1% at 150 ms). (A 50 ms clock would have given ≤ 7 ms, ~5% at 150 ms; the earlier "~9%" figure doubled the bound.) **A 10 ms clock is sufficient; the "~1 ms resolution" requirement in §11d-11a is relaxed.**

**Implementation approach for the clock:** hook the manager's `update` (`0x200a7df0`, RAM `0x100179f0`) and keep `now_ms += mgr[2]` (or read the timers' own elapsed counters). Storage idea: enlarge the manager allocation (the factory `0x200a783c` does `movw r0,#0xa3c; blx malloc`) and use the extra tail as patch state — it must be **initialised by the patch** because malloc memory is not zeroed. A code cave is still needed (U5).

### 11d-11d. Button listeners, hook points, code cave, and the Page SysEx captures (session 4, continued)

**Button categories (decoded from the map built inside `0x200b1cf8`; confirmed by symbolic decode of the stack table at `0x200b1e34…0x200b21a0`).** `0x200b1cf8(mgr, control_ptr)` ("is this control held?") first looks the control up in a static map (`0x11002d4c`, built once, guard at `0x11002d38`) to get a **category id** (node `+0x14`), passes it to `0x200b2e10(mgr[0x78/4], id)` (a category mask check; nonzero ⇒ returns 0), and otherwise returns `control->vtbl[0xa8](&byte)`'s byte `!= 0`. **Category ids are shared by groups of controls, not unique per control** (so pad identity must come from the array index):

| id | controls |
| --- | --- |
| 0 | the 16 `beat_pad[]` (id inferred: its stores use a zero register) |
| 1 | `record` |
| **2** | **all 7 `synth_pad[]`** |
| 4 | `master` (**ALL**) |
| 5 | 11 controls `panel+0x1a8…0x338` (stride `0x28`; per-track buttons) |
| **9** | **`page`** |
| **21** | **`bpm+` and `bpm-`** |
| others (3, 6, 7, 8, 10–20, 22–24) | other panel buttons (not identified; a few of my symbolic-decode rows for ids 8/10 are unreliable) |

Related helpers: `0x200b21f8(mgr, n≤10)` = "track button *n* held" (table at `0x11002cf0`); `0x200b22c4(mgr)` = "any beat pad held".

**Every button listener callback has the same shape:** `callback(listener, ?, &event)`: `pressed = (event_byte == 1)`; `owner = listener[2]`; `mgr = owner[1]` (Page handler: `owner[0]`); `0x200b05d4(mgr, <category>, pressed)` (nonzero ⇒ event consumed/blocked, return); else `0x200b0fd0(mgr, <category>)`, then a **tail call to the real handler**. All 32 callers of `0x200b05d4` (callback per category): cat 0 `0x200d4758`, cat 1 `0x200c8b5c`, **cat 2 `0x200d6fd8`**, cat 4 `0x200c376c`, cat 5 `0x200c527c`, cat 6 `0x200e7b58`, cat 7 `0x200f21a0`, cat 8 `0x200ba490`, **cat 9 `0x200d8b30`**, cat 10 `0x200c456c`, cat 11 `0x200c46f4` / `0x200d4b70`, cat 12 `0x200c4504` / `0x200d1a48`, cat 13 `0x200bb640`, cat 14 `0x200da4d8`, cat 15 `0x200c449c`, cat 16 `0x200dc198`, cat 17 `0x200db2fc`, cat 18 `0x200f7130`, cat 19 `0x200ef520`, cat 20 `0x200f32d0`, **cat 21 `0x200bce24`**, cat 22 `0x200dd5c0`, cat 23 `0x200cbc38`, cat 24 `0x200ed618`, cat 25 `0x200eea34`, cat 26 `0x200c49cc`, cat 27 `0x200c54a8`, cat 28 `0x200e8354`, cat 29 `0x200f1d20`, one with an unresolved category (`0x200f5528`).

**The three handlers we need (all confirmed from disassembly):**

| input | listener callback | real handler (tail call) | signature |
| --- | --- | --- | --- |
| **Page** (cat 9) | `0x200d8b30` | **`0x200d890c`** | `on_page(this, pressed)` — Page handler = `mgr[0x28]` (`FUN_200d8b9c`, 0x30 bytes; fields: `+0` mgr, `+4` `FUN_200aba84(mgr)`, `+8` model, `+0xc` `mgr[5]`, **`+0x10` panel**, `+0x14` `mgr[0x37]`, `+0x18` page listener (vtable `0x10338310`), `+0x1c…+0x2c` five model observers) |
| **BPM±** (cat 21) | `0x200bce24` | `0x200bccc0` | `on_button(this, pressed, dir)`; `dir = +1` for `bpm+` (§11d-8) |
| **Synth pads** (cat 2) | `0x200d6fd8` | **`0x200d6dc8`** | **`on_pad(this, k, pressed)`**, **`k = (u8) listener[0xc]`** (0..6; the handler starts with `cmp r1,#6 … pophi`, so `k > 6` is rejected). Handler class = `mgr[0x27]` (`FUN_200d703c`, 0x314 bytes) |

**Page SysEx captured by the user (hardware):**
- *Release:* `01 10 2D` `01 01`; `01 10 39` … `01 1A 39`, each `01 01` (11 messages, `am = 0x10 + track`); then `01 10 2E` `0B`; `01 10 36` `00`; `01 10 2E` `01`.
- *Press:* `01 10 2D` `0A 0A`; `01 1x 39` `05 05` for `x = 0..6` (tracks 1–7); `01 1x 39` `07 01` for `x = 7..10` (tracks 8–11).
- **All four addresses match rows of the recovered parameter table exactly:** idx `0x37 = {01,10,2D, len 2}`, `0x38 = {01,10,2E, len 1}`, `0xec = {01,10,36, len 1}`, `0xfa = {01,10,39, len 2}` (per-part, `am = 0x10 + part`, 11 parts). This independently validates the emulated table (including a per-part row and the `am + part` rule).
- The meaning of the values is unknown (they look like per-track pad-mode state). Only **idx `0xec`** is emitted via an immediate call: `0x200d8390` (in `0x200d8328`, a method of the Page handler class) → per-part emitter `0x200a8c5c`. The other rows are emitted without immediates (probably a loop over an index list).
- Track layout implied by the control names: tracks 1–7 = `kick, snare, clap, hat1, hat2, perc1, perc2`; then `synth1`, `synth2` (spelt `syhtn2` in the firmware), a track whose name is a shared-tail string ending in `dx`, and `sample` (the `dx` identification is an inference).

**Hooking mechanics (all feasible):** the entry instructions of the four hook targets are position-independent, so each can be replaced by one `b <cave>` (the cave runs the displaced instruction(s), our logic, then branches back):

| target | first instructions (to displace) |
| --- | --- |
| `on_pad` `0x200d6dc8` | `cmp r1,#6` · `push {r4-r8,lr}` · `mov r5,r1` · … (the `pophi` at `+0x14` uses the `cmp` flags; our code must preserve flags/regs, then replay `cmp r1,#6`) |
| `on_page` `0x200d890c` | `push {r4-r7,lr}` · `subs r5,r1,#0` · `sub sp,sp,#0xc` · … |
| `on_button` `0x200bccc0` | `cmp r1,#0` · `push {r4-r6,lr}` · `mov r5,r2` · … |
| manager `update` `0x200a7df0` | `push {r4,lr}` · `mov r4,r0` · `add r0,r0,#0x20` · `ldr r1,[r4,#8]` · `bl 0x200b8c20` |

**Code cave (U5): there is no padding in the code range** (0 zero runs ≥ 0x30 bytes in `0x20090400–0x203c8000`; the large zero runs at `0x205axxxx`/`0x205e0548` are inside data tables and not trusted). **Candidate:** the manager's destructor **D1 `0x200ad5d8`** (RAM `0x1001d1d8`), up to the next function at `0x200ade48` — **2,160 bytes**. It is referenced only by its vtable slot (`0x203c7710`) and by the sibling D0 `0x200ade48` (called from `0x200ade50`); the manager lives for the whole session, so it should never run. **Risk:** if anything ever deletes the manager, jumping into the cave would misbehave; mitigation: make the first word of D1 a `bx lr` (`0x200ad5d8` = no-op destructor) and use `0x200ad5dc…0x200ade47` (2,156 bytes) for the patch.

**State storage:** enlarge the manager allocation (`movw r0,#0xa3c` in the factory `0x200a783c`) and keep the tap state in the new tail (timestamps, count, side, `now`, held flags); initialise it lazily in the `update` hook (malloc memory is not zeroed).

**Design (proposed, nothing written yet):**
- `update` hook: `now += mgr[2]` (10 ms), plus a timeout check (`now − last_tap ≥ 2000 ms` ⇒ reset).
- `on_page` hook: store `page_held = pressed`; on release reset the sequence.
- `on_button` hook: for `dir > 0` store `bpm_plus_held = pressed`; on release reset the sequence; on a registered tap call `0x200bc8e8(this, +1)` to cancel BPM+'s hold/repeat timers.
- `on_pad` hook: if `pressed == 1` and (`page_held` or `bpm_plus_held`) → record a tap: `side = (k ∈ {0,3,4}) ? eighth : quarter` (assuming `k = pad − 1`; see U1b), restart on a side change, keep the last 8 `now` values, and from the 8th tap compute `BPM = 60000/avg` (quarter side) or `30000/avg` (eighth side), `avg = (t8 − t1)/7` ms, clamp to `[this+0x46, this+0x44]` of the BPM handler (`mgr[0x23]`), then apply `bump(bpm_handler, B − [bpm_handler+0x40], 1)`. The original handlers still run (pads keep sounding).

**Status of the open items:** U1 **resolved** (pad hook `0x200d6dc8`); U7 **resolved** (Page hook `0x200d890c`); U2 **resolved** (10 ms); U5 **resolved** (manager destructor D1 used as the cave, §11d-11e); **U1b resolved** (user-confirmed: pads are ordered like the scale degrees, `k = pad − 1`); **U3 resolved by inference** (`bump` is the exact path the physical BPM± buttons execute, and the tempo audibly changes on the hardware).

### 11d-11e. Tap-tempo patch — implementation, tests and build (session 4, continued)

**Result: patch build 1 exists and is verified offline; it has NOT been run on hardware.** Deliverables (in `tap-tempo/`): `8Z33OS_.PGM` (patched update), `README.md`, and `src/` (`build_patch.py`, `test_patch.py`, `lzss.c`, `make_pgm.py`, `verify_pgm.py`, `layout.json`).

**Design (as built):**
- **State** = a 0x40-byte block at `mgr + 0xa3c`, in the tail of the manager object (the factory's `movw r0,#0xa3c` at `0x200a7844` was changed to `#0xa80`). Layout: `+0` magic `0x54415054` (lazy init: zero-fills on first use, since malloc memory is not zeroed), `+4` `now` (ms), `+8` page_held, `+0xc` bpm+_held, `+0x10` n (0..8), `+0x14` side (1 = left/eighth, 0 = right/quarter), `+0x18` last tap time, `+0x1c` ring head, `+0x20` `ts[8]`.
- **Hooks** (each: first instruction of the target replaced by `b <cave>`; the cave saves `r0–r12, lr`, runs our logic, restores, replays the displaced instruction, and branches to target+4): `update` `0x200a7df0` (replayed `push {r4,lr}`; `now += mgr[2]`; 2000 ms timeout reset), `on_page` `0x200d890c` (replayed `push {r4-r7,lr}`; `mgr = this[0]`; `page_held = pressed`; release resets), `on_button` `0x200bccc0` (replayed `cmp r1,#0`; only `dir > 0`; `mgr = this[1]`; `bpm_held = pressed`; release resets), `on_pad` `0x200d6dc8` (replayed `cmp r1,#6`; `mgr = this[1]`).
- **`on_pad` logic:** presses only, `k ≤ 6`, armed = `page_held | bpm_held`; side = `(0x19 >> k) & 1` (left pads `k = 0, 3, 4`); 2 s timeout check; side change restarts; store `ts[head] = now`, `head = (head+1) & 7`, `n = min(n+1, 8)`; if `bpm_held`, `0x200bc8e8(mgr[0x23], +1)` cancels BPM+'s timers; when `n == 8` (the ring head then indexes the oldest tap): `Δ = newest − oldest` (skip if 0), `BPM = (K + Δ/2) / Δ` with `K = 420000` (quarter) or `210000` (eighth) via a 32-iteration shift-subtract divider, then `bump(mgr[0x23], BPM − (u16)[bph+0x40], 1)` (`0x200bcba4`, which clamps to `[+0x46, +0x44]`).
- **Cave:** manager destructor D1 `0x200ad5d8` (first word → `bx lr`), code at `0x200ad5dc…` (616 of 2,156 bytes used; routines: `get_state` `0x1001d1dc`, update `0x1001d218`, page `0x1001d264`, button `0x1001d298`, pad `0x1001d2d4`, RAM aliases).

**Offline verification (35 checks, all pass):** the patched code was executed in Unicorn with `bump`/cancel stubbed (the stub applies bump's signed clamp): exact BPM at 500 ms quarter and 250 ms eighth spacing for every pad (`k` = 0, 3, 4 left; 1, 2, 5, 6 right), the rolling window (9th tap at 400 ms → 124; eight more → 150), side change, 2 s timeout (and a 1990 ms tap keeps the sequence), Page/BPM+ release resets, BPM− does not arm, gesture B cancels BPM+ timers on each tap, k > 6 and releases ignored, clamping to 300, zero-interval guard, rounding (520 ms → 115), uninitialised-memory lazy init, and **register/stack preservation** (all of `r4–r12`, `lr`, `sp`, `r0–r2` restored; displaced pushes verified).

**Build pipeline (re-verified this session):** `lzss.c` (Okumura reference, zero-filled dictionary) decodes the stock stream to the stock image **and re-encodes it byte-for-byte** (10,780,507 bytes, ~2 s). The stock checksum field equals the byte-sum of the decompressed image mod 2³². **Only three container fields depend on the stream:** checksum `0x1000c0` (LE), payload length `0x1000fc` (LE, stream + 4), stream length `0x100100` (BE); no other field contains the old lengths. The patched file is 139 bytes larger; `verify_pgm.py` checks: lengths, load address, only those 3 fields differ in the header, decoded size, checksum, stream prefix identical to stock, prologue `#8Z33`, and that exactly 575 image bytes differ, all in the intended regions.

**Unverified on hardware (first code patch; §10d only proved same-length literal edits):** hook context safety, that `mgr[2]` is milliseconds, that D1 never runs, that +68 bytes on the manager allocation is safe, and that no mode suppresses the pad / Page / BPM event gates (`0x200b05d4` returning nonzero skips the real handler *and* therefore our hook).

**Suggested hardware test plan:** see `tap-tempo/README.md` (boot and normal operation first, then Page + right pad at a known tempo, left pads, BPM+ gesture, then release/timeout resets).

### 11d-12. Function index (session 4)

| ROM | name / role | conf. |
| --- | --- | --- |
| `0x2004091c` | RAM-init dispatcher (copy list in 11d-2) | confirmed |
| `0x20194b4c` | parameter-table init (stores into `0x11128db0`) | confirmed |
| `0x20194a08` | "message in registered set" filter | likely |
| `0x20135f84` / `0x20135eb0` | MIDI input router / address filter | confirmed (decompile) / likely |
| `0x20147f0c` | engine SysEx handler entry (0 = consumed, nonzero = not handled) | confirmed |
| `0x20145f4c` / `0x20145f30` | address parser / `ah=0x30` handler (`am` table `0x1035da9c`) | confirmed |
| `0x20136078 / 0x20136218 / 0x20136370` | outbound parameter-change builders (source 1) | confirmed (decompile) |
| `0x200a83f4` | generic send-address+data routine | likely |
| `0x200a84ec` | observer property setter (`vtable 0x10337368` slot 2) | confirmed shape |
| `0x200a870c` / `0x200a8c5c` / **`0x200a8c50`** | emitters / thunk **`set_param(mgr, idx, value)`** | confirmed |
| `0x200a8e08` | wrapper for idx `0x120/0x121` only | confirmed |
| `0x200ac1e4` | manager constructor | confirmed |
| `0x20125b74` / `0x20126dcc` | panel control table ctor / panel class ctor | confirmed |
| `0x200bcf10` | BPM handler constructor (`mgr[0x23]`) | confirmed |
| `0x200bccc0 / 0x200bcba4 / 0x200bcc04 / 0x200bcac8` | `on_button` / **`bump`** / `step` / `apply` | confirmed (disassembly) |
| `0x200bce24` / `0x200bce94` | BPM listener callback / tempo-changed method | confirmed / likely |
| `0x200b91d0` | timer start (posts a command) | likely |
| `0x200b9248` / `0x200b9150` | timer cancel (posts a command) / vector `push_back` for the command queue | confirmed |
| **`0x200b8c20`** | **timer tick `(timer_mgr, dt)`**: runs queued commands, `elapsed += dt`, fires expired timers | confirmed |
| **`0x200a7df0`** | manager `update` (vtable `0x10337310` slot 2): calls the tick with `mgr[2]` | confirmed |
| `0x200877a4` / `0x20088030` / `0x20090844` | module base ctor (`mgr[2] = owner[0x48]`) / task-owner base ctor / task-creation wrapper `(A,B,C,D,E,entry)` (13 callers) | confirmed |
| `0x200a783c` | manager factory (`new(0xa3c)` + ctor), entry of task #8 | confirmed |
| `0x200d8b30` / **`0x200d890c`** | Page listener callback / **`on_page(this, pressed)`** | confirmed |
| `0x200d6fd8` / **`0x200d6dc8`** | synth-pad listener callback / **`on_pad(this, k, pressed)`** | confirmed |
| `0x200b05d4` / `0x200b0fd0` | button-event gate `(mgr, category, pressed)` / follow-up `(mgr, category)` | likely |
| `0x200b1cf8` | "is control held?" (category map + `vtbl[0xa8]`) | confirmed |
| `0x200bc8e8` | BPM release: cancel both timers for that direction, zero `+0x42` (no step) | confirmed |
| `0x200ab278` | "BPM handler owns the value popup" (`mgr[0x178/4] == this`) | confirmed |
| `0x200b1cf8` | control "is held" query | likely |
| `0x2018c75c / 0x2018c478 / 0x2018c6ac` | model sub-object accessors (unread) | — |
| `0x20128254` | panel singleton accessor | likely |
| `0x2039c210` / `0x2039c25c` | malloc / free | confirmed |

### 11d-13. Session 4 methodology errors (flagged so they aren't repeated)

- A function-start guess (backwards scan for `push {…,lr}`) was wrong for `0x20194a0c`: the real entry is `0x20194a08` (`cmp r1,#9` before the `push`). **A "zero callers" result after a bad entry address is meaningless**; check the instruction before the `push`.
- A mask bug in an `ldr [reg,#imm]` scan (U-bit handled wrongly) produced a false "0 hits" once; scans keyed on a bare offset like `+0x194` also match **unrelated classes** (generic offsets) — attribute only by co-occurrence of several offsets in one function.
- Naming a script `dis.py` shadows Python's stdlib `dis` and breaks `capstone`.
- Several `0x29` / `0x78` immediates looked like Tempo but were **property IDs in a different namespace** (11d-10). Confirm a candidate by following *both* the index and the value path before believing it.
- Emulating a function with `bl` calls skipped is fine for straight-line table fills, but the run diverges afterwards; verify tail rows independently if they matter.

## 12. Open questions / next steps

1. ~~Does any button/panel press broadcast over MIDI at all?~~ **Answered (§9): yes.** Record and BPM± both confirmed live.
2. ~~Trace `FUN_203b5e60` and `FUN_203ba090`~~ **Done (§8c/8d): both confirmed generic tree/event utilities, not tempo-specific.**
3. ~~Find the caller of `FUN_2011c1b4` / `FUN_2011b910`~~ **Done (§8f): fully traced, both callers found (ARM-mode bug fixed). Dead end for going further up this chain — `FUN_2011b81c`/`FUN_2011b844` are themselves unreachable statically.**
4. ~~Find the caller(s) of `FUN_2022e044`; find other callers of `FUN_201c8fa8`; check neighboring entries for pattern consistency.~~ **All resolved across sessions 1–3 — see §8h/§11b/§11c.** **Session 4 update:** `0x10349D10` is a text-accessor vtable (§11d-3); the Tempo chain is resolved differently, via the parameter table and the BPM handler (§11d). Current top priority: §11d-11.
5. **Corrected by session 3 (§11b/§11c), not a hard boundary after all:** `0x10000000`–`0x1FFFFFFF` is on-chip SRAM/TCM, but the specific range `0x10000000–0x105fdaf8` is a plain ROM→RAM boot copy (source ROM `0x20090400`) and **is statically readable** via `ROM = RAM - 0x10000000 + 0x20090400` — proven correct against already-decompiled code. Code relocated here for execution speed was never actually unreadable, just at a different address than expected. Still genuinely unreadable: the zero-filled `0x11000000+` BSS region (no ROM source exists), and any data a registration/constructor call *writes* into this copied range after boot (its post-boot state isn't in ROM, only whatever placeholder was there at copy time).
6. Panel-control name table (`0x3ad52c`), `Port_Ebs*` strings, the `"Tempo"` display string, `sysExParam`, `bluetooth_midi_adapter.cpp`, `rtg_if_message.cpp`, and the MIDI-blocked strings are all confirmed to have **zero static cross-references** in *both* ARM and Thumb mode, full-image — per §8e, this was considered closed in session 3, but **session 4 withdrew that** (§11d-1 #4): with the RAM mirror loaded in Ghidra these strings and tables *are* statically referenced.
7. **Find the pointer from a 64-byte wave record to its actual PCM data** — needed to extract/listen to raw samples and verify loop-point field guesses from §7. Unrelated side-thread, lower priority than the Tempo hunt.
8. **Confirm or refute the loop-point field guesses** (waveform record offsets `0x30`/`0x34`/`0x38`) with a controlled diff of two `.Y3S` exports differing only in loop settings.
9. ~~Installer checksum/validation beyond the Boot-only helper~~ **Answered (§10): fully traced and confirmed on real hardware. Checksum is a little-endian uint32 at header `+0x40`, equal to the sum of all decompressed bytes mod 2³².**
10. **Ghidra jump-table recovery is a known dead end** (§8f) — confirmed via external research to be a structural Ghidra limitation (JumpBasic path-meld algorithm), not a settings fix. Don't spend time looking for a Ghidra option to fix it.
11. **[Tempo-set function: FOUND (§11d-8). Button handler for BPM±: FOUND. Still open: the synth-pad event hook and a time source — see §11d-11.]** *Original item:* find the tempo-set function and the button-event dispatcher, toward a tap-tempo patch. The flashing pipeline is now proven end-to-end (§10), so this is the actual goal going forward. BPM− is confirmed (§9) to produce clean one-step Tempo SysEx on real hardware, so a setter function exists and is reachable from the panel-button handler — find it, then find where button events are dispatched (a long-press or an otherwise-unused combo is the likely hook point for a tap gesture), then a tick/timer source for measuring inter-tap intervals.
12. Not yet traced: `FUN_10002a6c` / `FUN_1005879a` in the installer (§10b) — one of these likely performs the inline LZSS decompression during the chunked-read loop. Understanding this matters for any future patch that isn't a same-length literal substitution (i.e. any patch that changes the compressed stream's structure, which real code patches almost certainly will).
13. Identify the unidentified string at `0x2068df84` ("SEQTRAK\_" + padding, confirmed *not* the USB `iProduct` source per §10d) — possibly a Bluetooth device name.

14. **TOP PRIORITY — tap tempo: BUILT, offline-verified, awaiting a hardware test (§11d-11e; specification in §11d-11a), gestures (A) `page` + any synth pad, (B) `bpm+` + any synth pad (both, for handedness).** Work plan and unknowns U1–U6 are in §11d-11. First reads: `0x200bc8e8`, `0x200b9150`; then the synth-pad listener wiring and a tick source.
15. **Hardware experiment for U3** (does `set_param(mgr,0x29,…)` actually change the sequencer tempo, or only broadcast?) — cheapest first on-device test.
16. Examine the other unexplained members of the aggregate built by `FUN_2021e294`, and decide whether `FUN_2022f238` / `FUN_2022ddec` are text tables too (§11d-1 #2).
17. Find where an inbound Tempo SysEx (`30 40 76`) is consumed (U4): the engine parser returns "not handled"; the consumer of the forwarded buffer at `(this+0x58)+0x38` is unread.
18. Identify the `ah=01 am=10` rows (`0x13, 0x1d, 0x1f, 0x20`) routed through `FUN_200a870c`, (`master` is the **ALL** button; **ALL + BPM+ toggles the metronome** per the user — so `0x200bca18` / action `0x39` are presumably that toggle; not verified, not worth verifying).
19. Verify the copy routine `0x200407d4` argument semantics (`dst_end` vs length) and re-check the tail rows of the parameter table (§11d-3).

## 13. Tooling notes

**C recompressor (encoder + decoder, byte-exact vs. stock):** `lzss.c`, built this session — Okumura reference LZSS (binary-tree match finder for the encoder). See §10c for verification results. Build: `gcc -O2 -o lzss lzss.c`; `lzss d in.lz out.bin` / `lzss e in.bin out.lz`.

**Python LZSS decompressor** (core loop, Okumura-style, zero-filled window — same format, useful for quick one-off decoding without compiling):

```python
def unlzss(src, init=0x00):
    N, F, T = 4096, 18, 2
    buf = bytearray([init]) * N
    r = N - F
    out = bytearray()
    i = 0
    flags = 0
    n = len(src)
    while i < n:
        flags >>= 1
        if not (flags & 0x100):
            flags = src[i] | 0xFF00
            i += 1
            if i >= n:
                break
        if flags & 1:
            c = src[i]; i += 1
            out.append(c); buf[r] = c; r = (r + 1) & (N - 1)
        else:
            a, b = src[i], src[i+1]; i += 2
            pos = a | ((b & 0xF0) << 4)
            length = (b & 0x0F) + T + 1
            for k in range(length):
                c = buf[(pos + k) & (N - 1)]
                out.append(c); buf[r] = c; r = (r + 1) & (N - 1)
    return bytes(out)
```

Apply to the Program section starting at file offset `0x100104` in the original `.PGM`.

**Ghidra import:** Raw Binary, Language `ARM:LE:32:v7` (or similar v7 variant), Image Base `0x20040000`. Verify against the §4 vector-table landmark before trusting any cross-reference output.

**Session 4 helpers (Python, `capstone` + `unicorn`; `pip install capstone unicorn --break-system-packages`).** Name helper scripts anything *except* `dis.py`.

```python
BASE = 0x20040000                      # image load address; file offset = VA - BASE
def fo(va): return va - BASE
def ram2rom(a):                        # RAM alias -> ROM address (two boot-copied ranges)
    if 0x10000000 <= a < 0x105fdaf8: return a - 0x10000000 + 0x20090400
    if 0x105fdaf8 <= a < 0x10613b60: return a - 0x105fdaf8 + 0x2068def8
    return a
# patching: code seen at RAM address R lives at file offset  R - 0x10000000 + 0x50400
```

*Caller search that works for both address views:* decode every ARM `BL` (`(w & 0x0F000000) == 0x0B000000`, 24-bit signed offset `<< 2`, target = `pc + 8 + off`) **twice** — once with `pc = ROM address`, once with `pc = ROM - 0x20090400 + 0x10000000` — and match either the ROM or the RAM-alias target. Code in the boot-copied range executes (and is called) at the RAM alias, so a ROM-only search finds nothing.

*Recovering a runtime-built table by emulation (used for the `0x11128db0` parameter table):* map the whole image at `0x20040000` and zero RAM at `0x11000000`; set `LR` to a sentinel; start at the init function (`0x20194b4c`); in a code hook skip every `bl`/`blx` (`reg_write(PC, addr+4)`); add a lazy-map hook for unmapped accesses; stop at the sentinel or an instruction cap; then read the RAM range. For tables filled by `movw/movt` constants, a simple register-tracker over capstone output (record `r1`=key and the last `str` source at each `bl` to the insert helper) also works and reproduced all 128 entries of `FUN_2022e044`.

*Output files from session 4:* `seqtrak_param_table.csv` (all 290 rows: idx, ah, am, al, data_len, per-part flag).

---

*Last updated: session 4. Status: the flashing pipeline is proven on real hardware (§10). The tempo-change path is now traced end to end in the firmware: panel `bpm+`/`bpm-` controls (§11d-7) → listener `0x200bce24` → `on_button` `0x200bccc0` → hold/auto-repeat timers → `bump` `0x200bcba4` → **`set_param(mgr, 0x29, bpm)` at `0x200a8c50`**, where `0x29` is Tempo's row (`30 40 76`) in a 290-row runtime-built parameter table recovered by emulation (§11d-3). Session 3's conclusion (that the category-`0x61` tree holds Tempo) was wrong and is corrected in §11d-1; §8e's "static search is hopeless" conclusion was a missing-mirror artifact and is withdrawn. **No patch has been written.** Requested tap-tempo gestures: `page` + any synth pad, or `bpm+` + any synth pad (both); the `master` control is the hardware **ALL** button (ALL + BPM+ = metronome toggle, user-reported). §11d-11b/c record the BPM release/press behaviour and the timer system (tick `0x200b8c20`, `dt = mgr[2] = 10` ms; the manager runs as task #8 in the setup function at `0x200919b4…`). The tap-tempo behaviour is now fully specified in §11d-11a (8-tap rolling window, left pads = eighths, right pads = quarters, 2 s timeout or release, pads keep sounding). The tap-tempo patch (build 1) is written, emulator-tested (35 checks) and packaged as `tap-tempo/8Z33OS_.PGM` (§11d-11e), but has not been flashed. Top priority next: a hardware test of whether `set_param` changes the real tempo (U3).*
