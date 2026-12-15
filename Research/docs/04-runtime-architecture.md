# Runtime architecture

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
2. Separately, `rtg_if_message.cpp`, `bluetooth_midi_adapter.cpp`, and the large `de-21mode-b-tg/src/{uef,ndd,rtg}/*.cpp` build-path cluster were found in the strings list. The `de-21mode-b-tg` source tree (file names like `up_swp70_dsp_block.cpp` — "SWP" is a real Yamaha tone-generator chip naming convention, e.g. SWP30/51/70) belongs to the tone-generator/DSP subsystem documented in `12-dsp-swp70.md`. Standard libstdc++ RTTI base-class name strings (`St10ctype_base`, `St8ios_base`, etc.) were also found, confirming genuine C++/libstdc++ use.

---

## 8i. Task, module, and stream/port IPC architecture (session 5) [STATIC]

The firmware is a C++/ARM mixed-mode system on eForce with three core layers: task owners, modules, and named
endpoints/ports/streams.

### Task and module layer

- **Task owner base** `0x20088030` (low alias `0x27C30`, vtable `0x10353ED8`): owns module vector (`+0x20..+0x28`),
  per-task EventHub/TaskContext at `+0x2C` (`0x20081438`, vtable `0x10353C30`), loop time `dt` at `+0x48`, task id at `+0x4C`,
  notify hook `+0x50 = 0x200908CC`; registers into global task-id→owner tree `0x11343424`.
- **Task creation wrapper** `0x20090844(A,B,C,D,E,entry)`: calls `0x2036D1A0` (task entry `0x27D78`, stack `B*4`), allocates
  `0x54` bytes, constructs owner base with loop period `D`, appends factory `entry`, starts task (`0x2036CFBC`/`0x2036D054`).
- **Shared task entry** `0x20088178` (low `0x27D78`) looks up owner by task id and calls owner loop `0x20087554`
  (low `0x27554`): runs EventHub setup, invokes owner entry/factory vector once, then loops draining events and calling each
  module's virtual `update()` until all return zero (real modules return 1 forever).
- **Module base** `0x200877A4` (low `0x273A4`, vtable `0x10353EC0`): `+4` owner, `+8` copied owner period, registers into
  owner module vector (`0x20087C08`); base `update()` `0x20087730` returns 0; caller `0x200877DC` invokes vtable slot 2.
- **EventHub/TaskContext** `0x20081438` (vtable `0x10353C30`): endpoint registries at `+0x04` (all) and `+0x10` (named),
  cross-task event ring at `+0x1C` (capacity `+0x20`, indexes `+0x24/+0x28`), event flags/state; global registries:
  `0x11343410` (eventflag id), `0x11343414` (TaskContext vector), `0x11343424` (task-id→owner tree).
- **Timers** are software timers ticked from Manager update `0x200A7DF0` via `0x200B8C20(mgr+0x20, mgr[2])`; task #8 is
  created with period `D=10`, giving the 10 ms manager/UI tick.

### The 13 task-creation calls and alternate boot branch

Main setup `0x20090E50` contains 13 `0x20090844` calls (`0x200919B4..0x20091C28`), but they are **not all active simultaneously**:

- Branch at `0x20091990` tests `[sp+0x34]` (derived from startup mode flags):
  - zero → creates **tasks #1–#9** (`0x200919B4..0x20091ADC`);
  - nonzero → jump `0x20091B94` creates **tasks #10–#13** (`0x20091BBC..0x20091C28`) then rejoins.
- The alternate group #10–#13 matches a **product-test** module set (Task #13 hosts `Port_ProductTestServer`).

| # | Entry ROM (RAM alias) | Module / key content | Role |
| ---: | --- | --- | --- |
| 1 | `0x2026A6EC` (`101DA2EC`) | Options/init (`--init-on-boot`, `--disable-apo`, `--enable-apo`, `--init-settings`, `--disable-mcs`, `--disable-tg`); endpoint **`Port_ContentsService`** | System/boot & options/contents helper |
| 2 | `0x2018C078` (`100FBC78`) | CMS contents service `0x201A8A4C`; SysEx parser `0x201CA55C`; hub **`stream_cms_sink`**; client `stream_cms_source → stream_ioport_sink`; **`Port_ReceiveTgIrq`** | CMS / Contents Management Service |
| 3 | `0x20131F3C` (`100A1B3C`) | Engine/router objects; hub **`stream_mms_sink`**; clients `stream_mms-cms_source → stream_cms_sink`, `stream_mms-ioport_source → stream_ioport_sink`; `Port_mmsContentsService`; ModelStation `Port_MmsCoreModelStation` | MMS / MIDI router + engine |
| 4 | `0x201126B4` (`100822B4`) | HW init; `Port_IOPortMms → Port_Mms`; ModelStation `Port_IOPortCoreModelStation`; type-4 port → `stream_mms_sink`; `CallbackBridge` | IOPort / external MIDI & hardware IO |
| 5 | `0x2011B81C` (`1008B41C`) | Hubs `Port_Ebs`, `Port_EbsAdScan`; ModelStation `Port_EbsCoreModelStation`; `Port_EbsMms → Port_Mms` | EBS hub (variant 0) |
| 6 | `0x2013116C` (`100A0D6C`) | Hubs `Port_EbusReceive`, `Port_EbusReceiveAd`; clients `Port_EbsClient → Port_Ebs`, `Port_EbsAdScanClient → Port_EbsAdScan`, `Port_EbusReceiveClient → Port_EbusReceive`, `...ClientAd → ...ReceiveAd` | EBUS receive/client (variant 0) |
| 7 | `0x20108DC8` (`100789C8`) | Audio station; options `--noncache-adr=`, `--noncache-size=`, `--audio-driver-pri=`, `--audio-middle-pri=`; audio driver `0x2010D63C`; ModelStation `Port_AsCoreModelStation`; `Port_AsMms → Port_Mms`; `Port_AudioStation` | Audio Station module |
| 8 | `0x200A783C` (`1001743C`) | Manager/UI; `Port_MdsCoreModelStation`, `Port_MdsMms`, panel `mgr[7]`, TimerManager `mgr+0x20`, port `mgr+0x3C` type 1 → `stream_mms_sink`, BPM handler `mgr[0x23]` | Manager / UI controller |
| 9 | `0x2027B4E0` (`101EB0E0`) | Endpoint **`Port_StatApplication`** `0x2027D714`; per-`Model_*` wrappers; update returns 1 | StatApplication service (semantics uncertain) |
| 10 | `0x201126D8` (`100822D8`) | `mov r0,#0; bx lr`; owner with no module | Dummy/null entry |
| 11 | `0x2011B844` (`1008B444`) | EBS hub variant 1 (extra type-1 subobjects) | Alternate task set |
| 12 | `0x20131194` (`100A0D94`) | EBUS receive/client variant 1 | Alternate task set |
| 13 | `0x20091EE0` (`10001AE0`) | Endpoint `Port_ProductTestServer`; clients `Port_PTMidiSerialClient`, `Port_PTUsbDeviceClient`, `Port_PTTgDeviceClient`; panel/beat-pad/midi-mode interaction | Product-Test server |

**Correction to §8f / §11d-11b:** the objects built by `0x2011B910` / `0x2011C1B4` (and `0x20129348`/`0x20129628`) are part of
the **EBS service module** (Task #5/#11) hosting `Port_Ebs`/`Port_EbsAdScan`/`Port_EbsCoreModelStation`, not track/part
builders. `FUN_2011B81C`/`0x2011B844` are task entry wrappers.

### NamedEndpoint / Port / Stream IPC

- **NamedEndpoint base** `0x20080598` (vtable `0x10353C10`): `+4` TaskContext, `+8` target/peer endpoint, `+0x18` std::string
  name, `+0x24` auxiliary; registers in owning TaskContext all-endpoint vector via `0x2008203C`.
- **Port base** `0x20086C6C` (vtable `0x10353E78`): inherits the above; `+0x2C` **source/type byte** (observed 1 manager,
  2/3 MMS router ports, 4 external MIDI IOPort, 5 CMS port, 0 default/internal); `+0x2E` u16 feature/event gate mask;
  `+0x30` per-channel state table (allocated `0x820` = 16 channels × `0x82` on first bind by `0x20086CA0`);
  `+0x34..+0x37` scratch bytes; `+0x38` optional message/scratch pointer.
- Port vtable slots: 2 registration helper `0x2009B9DC`; 3 default target/service **name getter**; 4 MIDI message dispatcher
  `0x200867C0` (jump table `0x200867D8`, status `0x80..0xFE`); 5–15 MIDI event virtual handlers; default handlers no-op.
- **Activation/registry:** `0x200805EC` gets default name via slot 3 and appends to TaskContext named-endpoint vector
  (`+0x10..+0x18`) via `0x20081F90`. Lookup `0x2008176C(name)` scans global TaskContext vector `0x11343414` and matches endpoint
  names (`0x200816A8(ctx,name)`).
- **Bind:** `0x20081038(port,target,local)` (wrapper `0x20086CA0`) resolves target or uses vtable slot 3 when target empty,
  stores target at `+8`, local name at `+0x18` or auto-generates via `0x20080C14`, notifies target through `0x200827B0`.
- **Send:** `0x200806DC(port,status,args...)` returns 2 if unbound, else calls broker `0x200827B0(ctx,source_port,target_port,
  flags 5/7,status,args...)`.
- **Broker `0x200827B0`:** same TaskContext → synchronous `0x20082A10` → `0x20080940(target_port,...)`;
  different TaskContext → builds 5-word (`0x14`-byte) record and enqueues via `0x200817D8` (10-retry/yield
  `0x200818C4`/`0x2008095C`) into target EventHub ring; target drains via `0x2008153C`/`0x20081524`.
- **MIDI dispatch `0x200867C0`:** parses status byte, checks port feature mask `+0x2E`, calls virtual slots 5–15; emit helpers
  use `0x200806DC` and default source from `port+0x2C` when source arg is 0 (matches source 1/2/3/4 in router docs).

### Named topology / Model station fabric

- **Model station fabric:** `Model` station ctor `0x2018C388` (vtable `0x1033E368`) connects to hub
  `Port_CoreModelStation` (`[0x105FEA9C]`); station names: Manager `Port_MdsCoreModelStation`, MMS `Port_MmsCoreModelStation`,
  AS `Port_AsCoreModelStation`, IOPort `Port_IOPortCoreModelStation`, EBS `Port_EbsCoreModelStation`; also
  `Port_ErsCoreModelStation` exists (host unresolved).
- **Model lazy accessors:**
  | Accessor | Field | Model | Object ctor / size |
  | --- | ---: | --- | --- |
  | `0x2018C478` | `+0x30` | `Model_PerformanceParameter` | `0x2024C448`, `0x96C` |
  | `0x2018C528` | `+0x34` | `Model_AwmParameter` | `0x20254B48`, `0xD0` |
  | `0x2018C5EC` | `+0x38` | `Model_FmParameter` | `0x20255F38`, `0x15C` |
  | `0x2018C6AC` | `+0x3C` | `Model_SystemParameter` | `0x20257BF0`, `0x318` |
  | `0x2018C75C` | `+0x40` | `Model_AdditionalParameter` | `0x2025E678`, `0x454` |
  Names `Model_ContentsService`, `Model_PanelParameter`, `Model_Mms` also exist.
- **MMS sub-endpoint binder `0x201706BC`** binds to hub `Port_Mms` (`[0x105FDD8C]`) with local names:
  Manager `Port_MdsMms`, IOPort `Port_IOPortMms`, AS `Port_AsMms`, EBS `Port_EbsMms` (host of `Port_Mms` unresolved).
- **Stream names and hosts:**
  - `stream_mms_sink` — Task #3 hub `0x20132370`; clients: Manager `mgr+0x3C` type 1 (`0x200AC600`), Task #4 type-4 port
    (`0x2011486C`) and its internal creators.
  - `stream_cms_sink` — Task #2 hub `0x2019ADBC`; Task #3 type-2 port binds as `stream_mms-cms_source` (`0x20132284`).
  - `stream_ioport_sink` — target of Task #2 type-5 port (`stream_cms_source`, lazy bind `0x201987DC`) and Task #3 type-3 port
    (`stream_mms-ioport_source`, lazy bind `0x201321B0`); host activation not found.
  - Remaining names `stream_ebus-ioport_source`, `stream_ebus-cms_source`, `stream_ebus-testpgm_source`, `stream_mds_source`,
    `stream_ioport_source`, `stream_testpgm_sink` exist in static string tables but binding sites not located.

**Addendum to §11e:** Task #2 hosts `stream_cms_sink`; Task #3 hosts `stream_mms_sink`; Manager type-1 port and Task #4 type-4
port both bind `stream_mms_sink`; CMS client is type 5 bound to `stream_ioport_sink` with local name `stream_cms_source`.
Names `Port_ContentsService`, `Port_mmsContentsService`, `Port_CmsContentsService`, `Model_ContentsService`,
`Port_ReceiveTgIrq` all trace to the contents/CMS subsystem.

**Open gaps:** host/activation for `Port_Mms`, `Port_CoreModelStation`, `Port_ErsCoreModelStation`, `stream_ioport_sink`,
`Port_UiAudioStation`, `Port_spiIrqRx`; full Task #4 internal port inventory; bindings for remaining `stream_ebus-*` etc.;
variant 0 vs 1 distinction (extra subobjects, likely product-test group); semantics of `Port_StatApplication`/`Model_*` wrapper.
