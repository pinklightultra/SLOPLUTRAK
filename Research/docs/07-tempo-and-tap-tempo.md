# Tempo and tap-tempo investigation

## 11d. Session 4 — Tempo path resolved: parameter table, BPM-button handler, tempo setter

**Net result (read this first).** The tempo-change code is found. A BPM+/BPM− press goes: panel button → listener callback `0x200bce24` → `on_button` `0x200bccc0` → (hold/auto-repeat timers) → `bump` `0x200bcba4`, which clamps and calls **`set_param(mgr, 0x29, bpm)` = `0x200a8c50`**. Index **`0x29` is Tempo's row (`30 40 76`, 2 data bytes) in a 290-row runtime-built parameter table**. The panel's controls (including `bpm+`, `bpm-`, `page`, `synth_pad` ×7) are fully identified. **No patch bytes have been written yet.** The remaining unknowns for a tap-tempo patch are listed in §11d-11.

Address convention: **ROM** addresses are file offsets + `0x20040000`. Code listed at `0x1xxxxxxx` is the RAM alias (§11d-2). Unless noted, every address below is given as ROM.

### 11d-1. Corrections to earlier sections (all supersede §8e / §8h / §11c where they conflict)

| # | Earlier claim | Corrected | Confidence |
| --- | --- | --- | --- |
| 1 | §11c: Tempo is registered at tree key `am=0x40`, value `0x10349D10`, in category `0x61` (member `+0x6b0`, `FUN_2022e044`) | `0x10349D10` is a **vtable address** (see 11d-3); Tempo is not in `FUN_2022e044`'s tree. **Session-5 refinement:** `FUN_2022e044` is a live 128-entry 8-bit **handler map** for `(ah=0, am=0x61)`, not purely a text-character table; at least rows `00 61 00/02` map to real model-property setters (`model+0x1A4`, IDs 3/6). | **confirmed** for keys `0x40`/`0x76`; whole-tree handler-map classification in `05-midi-sysex.md` §11a |
| 2 | §8h: `FUN_2022e044` = "Tempo's table" | Same as #1; `FUN_2022f238` is the sibling 128-entry handler map for `(ah=0, am=0x62)`, also live dispatch schema. | confirmed |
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
- **Tempo is not consumed by the engine parser** (`am=0x40 → 0xff`, return 1). The forwarded packet is consumed later by the CMS contents service — **resolved in session 5, see §11e**.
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
- Panel object = `mgr[7]` (singleton via `FUN_20128254`; **confirmed by the offset matches above**). Session-5 UI/HMI analysis
  documents the full input-control table, 63-control category map, parallel LED/widget tree, listener-list dispatch, UI-state
  block masks/gates (`0x200B05D4`, `0x200B0FD0`, `0x200B02D0`), and screen state machine in `13-ui-hmi.md`; ALL+BPM+ metronome
  toggle is confirmed statically as row `0x25` (`00 00 25`).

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
- **U4 — where an inbound Tempo SysEx (`30 40 76`) is consumed** (**resolved in session 5, §11e:** CMS parser → `0x201D903C` → `Model_PerformanceParameter` property 1; see also the unresolved external-MIDI device-filter conflict there). Useful as an alternative way to set tempo.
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

## 11e. Session 5 — live tempo property and clock consumer [STATIC]

This pass followed the **value path** rather than the parameter-index path and found the timing consumer of the
`Model_PerformanceParameter` tempo property.

- `FUN_2018C478` returns the `Model_PerformanceParameter` object. Its property wrapper at **`P+0xD8`** has vtable
  `0x1034C2E8` and the property name string `"param16"`. It is a generic 16-bit parameter object:
  - property ID selector is the u16 at wrapper **`+0x26`** (`P+0xFE` on the outer model object);
  - vtable slots **`+0xA4` = set** and **`+0xA8` = get**;
  - the setter wrapper is `0x2023A1A8` (generic annotated-property set path).
- **Tempo's property ID is `1`**, not parameter-table row `0x29`. At `0x201D903C` the code stores ID `1` at
  `wrapper+0x26` and calls the property setter; the BPM handler (`mgr[0x23]`) registers its observer `+0x38` on this same
  `Model_PerformanceParameter+0xD8` property (`+0x3C` is its observer on `FUN_2018C75C+0x78`, property `0x1D`).
- **Clock/timing consumer:** `0x2013E8D8` computes **`60,000,000 / BPM`** (constant `0x03938700` divided via `0x203998F0`)
  and stores the resulting period. It is called from `0x2013EAB4` and `0x2013EBB0`; nearby timing/state-machine code
  (`0x2013E978`, `0x2013EABC`, `0x2013ED00`) advances timing state and handles MIDI clock-style ticks (e.g. `0xF8`). The
  caller at `0x2013EA84..` fetches **`Model_PerformanceParameter` property 1 through the `+0xA8` getter** and passes the
  value into `0x2013E8D8`.
- **Interpretation [STATIC-INFERRED]:** property ID 1 on `Model_PerformanceParameter+0xD8` is the live tempo value consumed
  by the internal clock/timing subsystem, and the BPM handler's `+0x40` working value mirrors/observes that property.
  This supports the existing tap-tempo route through `bump` → `set_param(mgr, 0x29, …)`.

### Inbound Tempo SysEx consumer chain [STATIC, high confidence]

The previously unknown consumer (U4) was traced through the CMS contents service:

```
router 0x20135f84
  -> portA (stream_cms_sink)+0x38 -> 0x200875B4
  -> CMS endpoint stream_cms_sink -> 0x201A982C -> 0x201A4F1C -> 0x201CD508
```

- SysEx parser `0x2021E620` recognizes `F0 43 10 7F 1C 0C ah am al data… F7` as event type 1:
  - `event+1` = device nibble (`byte2 & 0x0F`; `0` for the standard `10` packet),
  - `event+4/+5/+6` = `ah/am/al` (`30/40/76`),
  - `event+8` = pointer to data bytes (`buf+9`).
- Dispatch: `0x201CD450` type 1 → `0x201CB644` → generic
  `0x20261388([contents+0xFC+0x72C], 0x30, 0x40, 0x76, dataPtr)`.
- Handler table: `(ah<<8|am)=0x3040` maps via the collection built by `0x20269670` to a submap built by `0x20212750`;
  `al=0x76` maps to a 4-byte stateless handler object with vtable `0x10341030` (ROM `0x203D1430`).
- Handler wrapper `0x201E3DD4` parses a 16-bit value; its size-validation slot (`0x201D29C0`) returns `2`, so the packet must
  contain exactly two data bytes followed by `F7` (validated by `0x20260A34`). It then calls **`0x201D903C`**.
- `0x201D903C` resolves the model through the handler owner context (`paramBlock+0x704`, getter `0x201A3798` →
  `0x2018C478`) to the global **`Model_PerformanceParameter`**, sets property ID `1` (`*(u16*)(model+0xFE)=1`), and calls
  the `param16` property setter slot `+0xA4` = `0x2023A1A8`.

**Observer notification chain — confirmed instruction-level [STATIC]:**

```
0x201D903C -> wrapper setter 0x2023A1A8
  -> context via slot+0x44 (0x20084E68) -> 0x2008533C
  -> 0x20242C04 / 0x2008517C -> 0x2023CEA8
  -> 0x203C6200 / 0x20085AB0 -> observer dispatch 0x2023E964 (slot+0x94)
```

- Parent-context flag `[parent+0x5C] & 1` is set to `1` by constructor `0x2024B0F4`, enabling notification.
- `0x2023E964` walks the observer list at `P+0xF8` (`wrapper+0x20`) and calls each observer's slot 2 with
  `(observer, wrapper, value_ptr, r3 = propertyID = 1)`.
- **BPM UI observer:** `mgr[0x23]` constructor `0x200BCF10` registers `handler+0x38` (vtable `0x10337758`) on the list.
  Slot 2 = `0x200BCEEC`: on `r3 == 1` it reads the u16 from `r2` and calls `0x200BCE94(handler, value)`, updating handler
  `+0x40`/`+0x48` and calling `apply` `0x200BCAC8` for UI refresh.
- **Timing observer:** registered via `0x200D0A38` at `0x2013C83C`, vtable `0x1033B958`, slot 2 = `0x2013A1A8`. On
  `r3 == 1` it reads the clock object from `[observer+8]` and tail-calls `0x2013E8D8(clock, bpm)`.
- Additional property-1 reactions: another observer path (`vtable 0x1033F9A8`, slot 2 `0x20197E0C → 0x201C1B08`) checks model
  property `0x12` and calls `0x201AAC30`; manual notify loops exist at `0x201C851C` (property 1) and `0x201B1E98`
  (property 0). These are separate from the normal setter/CMS path and only partially characterized.

### Live clock object, sync, and transport [STATIC]

Clock object: ctor `0x2013F07C`, vtable `0x1033BC80`, size `0x160`; created in `0x201321BC` at module `+0x2C`, stored
`engine+0x4C`. Fields:

| Offset | Meaning |
| ---: | --- |
| `+0x10` | model root pointer |
| `+0x14` | transport state byte (0/1/2, init 1) |
| `+0x18` / `+0x1C` | internal / external timing accumulators |
| `+0x20` / `+0x24` | step/quotient output count / tick remainder |
| `+0x28` | BPM period in µs (`60,000,000 / BPM`) |
| `+0x2C` | fixed timing scale `0x1E0` (480) |
| `+0x30` | current F8 tick period |
| `+0x34` / `+0x3C` | timer / F8 timestamps (`0x20354950`) |
| `+0x38` | **external-clock-sync/active flag** |
| `+0x40` | external-clock timeout accumulator (ms) |
| `+0x44` | one-shot forced internal-advance flag |
| `+0x48` | current index in 24-entry interval ring |
| `+0x4C..+0xAB` | 24-entry per-MIDI-clock interval table (µs, `period/24` with remainder distributed) |
| `+0xB0..+0x13E` | 72-entry ushort timing table; `+0x140..+0x146` four ring indices; `+0x148..+0x154` accumulators/thresholds |
| `+0x158` | capped timeout/estimator window (`3000`) |

Functions:

- **`0x2013E8D8(clock,bpm)`** runs immediately on tempo property-1 notification: computes `60,000,000 / bpm` via `0x203998F0`,
  stores `+0x28`; if `+0x38 == 0` (internal mode) rebuilds the 24-entry interval table `+0x4C` and derived tables via
  `0x2013E84C`; if external mode (`+0x38 != 0`) returns after updating `+0x28` only. Running timing reads `+0x28` dynamically in
  `0x2013E6C8` (`ldr [r4,#0x28]` at `0x2013E6EC`).
- **`0x2013ECF8(clock,status)`** handles external realtime only for `0xF8`:
  - internal mode (`+0x38==0`): initializes `+0x3C/+0x40`, calls `0x2013EABC(clock,1)` (switch to external), optionally advances
    timing;
  - external mode (`+0x38!=0`): measures interval since `+0x3C`, writes `+0x4C[+0x48]`, updates `+0x30`/index mod 24; when
    `+0x158 > 2999` estimates external tempo over four rolling history groups and updates model property wrapper `+0x20C`;
    updates `+0x3C/+0x40`, calls `0x2013EABC(clock,1)` and optionally `0x2013E798`.
- **`0x2013EBB8(clock)`** called every 10 ms by task `0x20132140`: updates elapsed/`0x2013E6C8`; in state 1, internal mode
  advances accumulator by `elapsed*24000` using current period `+0x30` and calls `0x2013E798` at period boundaries; external mode
  falls back to internal timing if no `F8` for **>1000 ms** (`0x2013EABC(clock,0)` loads internal Tempo property and calls
  `0x2013E8D8`), resets `+0x18`; increments `+0x158` up to 3000 and clears `+0x44`.
- **`0x2013EABC(clock,flag)`**: if `+0x38 != flag`, writes model property `0x12` (`0x2018C75C+0x1DC`) to flag; when switching
  to 0 also reads `Model_PerformanceParameter` property 1 via `+0xD8` getter and calls `0x2013E8D8`; sets `+0x38=flag`; notifies
  observers at `clock+4..+8` slot `+0x1C(obs,flag)`.
- **`0x2013E798(clock,ticks)`** advances tick/step arithmetic, rotates observers at `clock+4..+8`, notifies timing observers.
- **`0x2013E978(clock,newstate)`** handles state `+0x14` transitions/model property `0x12`; caller indirect/not directly found.
- Transport helpers `0x2013E978`/`0x2013EABC` also fetch property 1 and call `0x2013E8D8` at `0x2013EAB4`/`0x2013EBB0`.

**External transport `FA/FB/FC`:** `0x20137D48(engine,status,forward_to_5c,source_filter_flag)`:
if `source_filter_flag !=0` and `[engine+0x366]!=0` drops (special `FC` checks `+0x459`/`+0x367`); `FA/FB` start parser
`0x20142270(*(engine+0x50),0)` and set engine property `0x1D=1`; `FC` stops parser `0x20146558` and sets property `0x1D=0`;
other statuses including `F8` forward to CMS-sink `engine+0x58` and optionally `engine+0x5C`; `F8` with `engine+0x450!=0`
uses property `0x38`/counter `engine+0x454` for delayed auto-start (exact names inferred). Internal sequencer `F8` is injected
through this same `0x20137D48` path by object `0x2014BD00`/method `0x2014B2F0`, not the external `0x2013ECF8` handler.

Thus a mid-playback tempo change updates timing state immediately and the next tick uses the new period; no stop/restart
event is required **[STATIC]**. Audible timing, clock state 0/1/2 meanings, external-clock-loss behavior, and boot ordering
vs external MIDI still need hardware/runtime confirmation.

### CMS device-filter conflict — resolved statically [STATIC]

The filter byte is absolute `CMScontents+0x818` (equivalently `paramBlock+0x71C` in `0x201CD508`), initialized to `0xFF` by
`0x201CA55C`. `0x201CD508` applies it after parsing and before dispatch:

- `source == 1` → accepted immediately.
- Else if parsed device byte == `0xFF` → accepted.
- Else filter value:
  - `0x7F` = accept all devices,
  - `0xFF` = reject with error 3,
  - `0..0x0F` = device nibble must match, else error 4.

**Correction:** setter `0x201CA6D4` is **not** dead. `0x201A43F8` tail-branches to it at `0x201A4418` (after adding
`B+0xFC`). Selector table at `0x103804E0` maps selectors `0..0x11` to `{0x00..0x0F, 0x7F, 0xFF}`.

- Trigger source: service object `S` (0x148 bytes, factory `0x2018C078`, ctor `0x2019AAF0`) has observer `S+0xE0` built in
  `0x2019A63C`, vtable `0x1033FCC0`. Its slot 2 `0x20197E9C` invokes slot `+0x14` = `0x201C6900`; for `r3 == 0x1C`,
  `0x201C6900` calls `0x201A43F8([obs+4]=B, byte_value)`.
- That observer is registered on `P3+0x78`, where `P3 = 0x2018C6AC(B)` (size `0x318`, ctor `0x20257BF0`, vtable `0x10351B00`,
  property descriptor table `0x104EF0D4`). Descriptor ID `0x1C` is **`"MIDI Device Number"`** with default byte at
  descriptor `+0xB` = **`0x10`**.
- Runtime reset/init `0x202586D8(P3, notify=1)` loops all property IDs in group `+0x78` (`0..0x1D`), reads each descriptor
  default via slot `+0xF0`, and calls generic property setter `0x2008533C` with the notify flag. Runtime callers passing
  `notify=1` include `0x201BD960` and `0x201BDB5C`; the model constructor calls it with `notify=0`.

**Result:** after a runtime settings reset/load, ID `0x1C` default `0x10` maps through `0x103804E0[0x10]` to **`0x7F` =
accept-all devices**, not `0xFF`. Selecting device number `0..15` sets the filter to that low nibble; selector `0x11` maps to
`0xFF` (reject). Therefore an external `source=4` standard Tempo packet with device nibble `0` is accepted under the
default/accept-all setting or device 0, and rejected only when the configured MIDI Device Number excludes it. Exact runtime
ordering of the settings load relative to external MIDI arrival remains `[STATIC-INFERRED]` and warrants a dynamic check.

### Type-4 external port identity [STATIC]

- Task setup entry: `0x100822B4` = ROM **`0x201126B4`** (task configured at `0x20091A28`, 10 ms period). Factory `0x201126B4`
  allocates the `0x1C` object constructed by `0x20112904` (vtable `0x10339630`).
- Constructor calls `0x201146EC`; that constructs the type-4 port at `0x20114C24`, vtable `0x10339788`, default source byte
  `+0x2C = 4`, stored via global `0x1101F9AC` (mirrored to `0x11021A00`).
- Port name method `0x20114314` copies global string `0x1101F990`, initialized at `0x20116464` to **`"stream_mms_sink"`**.
  Binding occurs at `0x2011486C` via `0x203C6208`/`0x20086CA0`/`0x20081038`.
- A separate `CallbackBridge` object is bound nearby at `0x20114828` using global `0x1101F9A0`; do not conflate it with the
  type-4 port binding.
- Router-side receiver for this stream is the listener with vtable `0x1033BC38` (ctor `0x2013D93C`), whose SysEx slot
  `0x2013D8B4` calls router `0x20135F84`.

The binary has no human-readable module label; functionally this is an external MMS/I/O bridge task.

### Internal `set_param` path and correction to port wording [STATIC, high confidence]

- Correction: **`mgr+0x3C` is the embedded producer port** (vtable `0x103372C8`), not the property setter. The manager
  observer/property-setter object is at **`mgr+0xF0`** (vtable `0x10337368`); its field `+8` points to `mgr+0x3C`.
- Manager ctor `0x200AC1E4` constructs `mgr+0x3C` via `0x203C62A8`, sets vtable `0x103372C8`, sets port default source
  `[mgr+0x68] = 1`, and binds it using global string `0x11002D3C`, initialized at `0x200B2804` from literal `0x1035BF2C` =
  `"stream_mms_sink"`.
- `set_param(mgr,0x29,bpm)` (`0x200A8C50 → 0x200A870C`) notifies manager observer `mgr+0xF0`; its case-4 encoder
  (`0x200A84EC`; helper `0x200A83F4`) builds `F0 43 10 7F 1C 0C 30 40 76 …` and writes to `mgr+0x3C` via
  `0x203C6460` = `0x200875B4`. With source argument 0, the publisher uses default source = `1`.
- Path: `mgr+0x3C` (`stream_mms_sink`, source 1) → listener `0x2013D8B4` → router `0x20135F84` → source-1 path bypasses the
  address filter and is forwarded to `stream_cms_sink` → CMS endpoint `0x201A982C → 0x201A4F1C → 0x201CD508` (`source==1`
  accepted immediately) → `0x201CD450 → 0x201CB644 → 0x20261388` → handler `0x201E3DD4 → 0x201D903C` → property 1 →
  clock/BPM observers.

This strongly supports `set_param` updating the same authoritative tempo property through the CMS loopback, not merely
broadcasting SysEx; hardware confirmation of U3 remains appropriate **[HW]**. The earlier parameter-table row `0x29` remains
the outbound/manager addressing row; property ID `1` is the inner model property namespace.

**Remaining uncertainty:** hardware confirmation of U3/audible timing behavior; runtime boot ordering of the settings
`0x202586D8(P3,1)` relative to external MIDI; exact human-readable module/task label (absent from the binary); secondary
property-1 consumer `0x201C1B08 → 0x201AAC30` and manual-notify switch handlers (`0x201C8208`, `0x201B193C`) only partially
characterized.
