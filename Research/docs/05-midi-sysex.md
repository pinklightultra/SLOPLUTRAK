# MIDI and SysEx

## 9. Live hardware MIDI capture (user-provided, confirmed)

Real SysEx traffic captured from a running unit while pressing panel buttons. Genuinely new data — not present in the public MIDI Data List or in seqtrak-docs (which had explicitly left button-broadcast behavior untested).

- **Record button** broadcasts a clean, isolated message on every press/release edge: address `01 10 21`, value `01` on press, `00` on release. One message per edge, no noise. This is the cleanest observed signal of anything captured so far — a strong candidate trigger for any tap-tempo gesture, external or internal.
- **Tempo** (`30 40 76`, our documented address) fires live on real hardware when BPM− is pressed: captured sequence `0x5B→0x5A→0x59` (91→90→89), a clean one-step-per-press decrement, confirming the documented SysEx format end-to-end on real hardware.
- **Addresses `01 10 2D`, `01 10 2E`, `01 10 36`** also appear on both Page-press and BPM-press captures, with multi-byte payloads. These look like generic UI/display-state telemetry (possibly “active page index”) rather than anything button- or tempo-specific — noisy, deprioritized.
- The `01 10` block itself does **not** appear in the documented “Parameter Base Address” table (System/Bulk Control/Project Common/Project Track/Sound Common/.../SAMPLER Sample) — it's an undocumented address space, likely ephemeral/live transport-and-UI state rather than a saveable project parameter.

**Negative result, worth recording:** searched the full 64 MB image for both confirmed address triples (`01 10 21` and `30 40 76`) as contiguous literal bytes. Tempo: zero hits anywhere. Record: 4 hits, all confirmed false positives (coincidental matches inside real ARM32 instruction encodings in the early, non-Thumb part of the code region). Conclusion: the firmware does **not** store these wire-format addresses as contiguous byte triples. **Session 5 update:** the actual translation is a tree-based `(ah, am) → al` handler dispatch (§11a), not a flat single-byte ID table.

## 11. MIDI / SysEx protocol (external reference, confirmed)

From the official MIDI Data List PDF, independently corroborated by jaeggerr/seqtrak-docs (hardware-verified round trips):

- **Parameter Change:** `F0 43 1n 7F 1C 0C ah am al dd...dd F7`
- **Tempo** lives in the "Project Common" block: `ah=30 am=40 al=76`, 2 data bytes, 14-bit value split as 7-bit MSB/LSB (`value = (byte1<<7)|byte2`), range 5–300, default `00 78` = 120.
- Example, 120 BPM: `F0 43 10 7F 1C 0C 30 40 76 00 78 F7` — confirmed working on real hardware by a third party.
- Firmware code path now traced in full, session 2–3 — see §11b/§11c below.

### Firmware note — Tempo receive/emit paths and CMS device filter [STATIC]

- **Internal manager publishing** (`set_param(mgr, 0x29, bpm)`) writes through the embedded producer port at `mgr+0x3C` with
  default **source 1** (`stream_mms_sink`), goes through router `0x20135F84`, and bypasses the CMS device filter
  (`source == 1` is accepted immediately).
- **External MIDI input** uses the function `0x201126B4` / task `0x20091A28` (external MMS/I/O bridge) type-4 port bound to
  `stream_mms_sink` with default source byte **4**. It passes the CMS device filter at `0x201CD508`.
- **CMS device filter** byte is at `CMScontents+0x818` (`paramBlock+0x71C`), derived from **"MIDI Device Number"** property
  ID `0x1C` (`0x2018C6AC` group `+0x78`, descriptor table `0x104EF0D4`, default `0x10`). Selector table `0x103804E0` maps:
  - `0..15` → filter matches that device nibble
  - `0x10` → `0x7F` = accept all devices
  - `0x11` → `0xFF` = reject (unless parsed device byte is `0xFF`, which is always accepted)
  The filter setter `0x201CA6D4` is reached via `0x201A43F8` (tail branch at `0x201A4418`), triggered by observer
  `S+0xE0` (slot 2 `0x20197E9C` → `0x201C6900`) on property ID `0x1C` notification. Runtime settings reset
  `0x202586D8(P3, notify=1)` applies defaults; exact boot ordering vs. external MIDI arrival remains a dynamic check.
- Detailed Tempo chain and addresses: `07-tempo-and-tap-tempo.md` §11e.

## 11a. SysEx parameter dispatch architecture [STATIC]

Session 5 mapped the parameter dispatch tree and handler ABI. This supersedes the earlier assumption that wire addresses map
through a flat single-byte internal ID table.

### Two inbound consumers

Behind router `0x20135F84` there are two independent inbound consumers:

1. **Engine raw parser `0x20147F0C`** (via `0x20136028`), pre-parsed by `0x20145F4C` with raw-packet handler tables at
   `0x1035D948`/`DA18`/`DA9C`/`DD60`/`DF60` etc. It owns much of the Song/performance domain (`ah=70..77`, `22..27`, parts
   of `30/31/41/48/49`). If it returns `0` (handled), the router stops there.
2. **CMS contents-service path:** `0x2021E620` parser → event type 1 → device filter `0x201CD508` → `0x201CD450` →
   `0x201CB644` special cases → generic tree dispatch `0x20261388`. Only packets not consumed by the engine parser reach
   this path (e.g. Tempo `30 40 76`, because the engine prefilter returns `0xFF` for `30 40`).

`0x201CB644` handles dedicated branches before the generic tree: `ah=0x01` (`am` high nibble `0x10` → al switch
`0x201CAA34`; explicit `01 30/31/32/33/34`), `ah=0x18` → `0x201CB45C`, exact-address specials (`16 00`, `64 00 06`,
`00 60 06`, `00 86 00`, `00 61/62 ...` with multi-byte splitter `0x201CB594`).

### Generic dispatch tree

`0x20261388(this, ah, am, al, data_ptr)` resolves handlers through a dispatch aggregate:

- key = `(ah << 8) | am`; value = 8-bit collection keyed by `al`;
- **Root A** at `aggregate+0x64`, built by `0x20269670` (282 keys);
- **Root B** at `aggregate+0x3E4`, built by `0x20269B0C` (255 keys);
- fallback 16-bit tree at `aggregate+0x0C` for `(ah=0,am=0x00/0x60/0x61/0x62)` built by
  `0x2022D778` (45), `0x2022DDEC` (16), `0x2022E044` (128), `0x2022F238` (128).
- **Correction to §11d-1:** `0x2022E044`/`0x2022F238` are live 8-bit handler maps under `00 61`/`00 62`, not pure
  text tables; at least `00 61 00/02` map to real model-property setters (`model+0x1A4`, IDs 3/6).

Emulation of these builders recovered 1,769 inserts / 812 unique vtables / 20,464 tree entries.

### Handler vtable ABI / value decoding

| Vtable byte offset | Slot | Role |
| --- | --- | --- |
| `+0x00`/`+0x04` | 0/1 | destructors |
| `+0x08` | 2 | **inbound wrapper**: parse value, call setter slot 6, return ack/result |
| `+0x0C` | 3 | read/get formatting helper |
| `+0x10` | 4 | query/response helper |
| `+0x14` | 5 | **size validator** (all 31 unique validators return constant 1 or 2) |
| `+0x18` | 6 | **setter**: resolve model through owner context, write embedded property wrapper(s) |
| `+0x1C` | 7 | **getter**: mirrors setter |

Size validation then `0x20260A34(data_ptr,len)` verifies `F7` sits exactly at `len`. Data decoder `0x202608A4` supports
mode 0 (7-bit MSB-first groups, `shift=7`, `mask=0x7F`) and mode 2 (`shift=8`, `mask=0x7F`) via table `0x104F1764`.
Of 205 generic matched rows: 149 distinct handler vtables; 129 rows use 2-byte mode-0 wrapper `0x201E3DD4`, 42 use 1-byte
wrapper `0x201E3C90`, 6 use 2-byte mode-2 wrapper `0x201E50D0`, 28 use one-off wrappers.

### Model property writes

Owner context is `paramBlock+0x704`, vtable `0x1033EB58`; getter slots map to model fields:

| Owner vtable offset | Getter | Returns |
| --- | --- | --- |
| `+0x08` | `0x201A3798` | `[owner+4]` (`paramBlock+0x708`) |
| `+0x0C` | `0x201A37A0` | `[owner+8]` |
| `+0x10` | `0x201A37A8` | `[owner+0xC]` |
| `+0x14` | `0x201A37B0` | `[owner+0x10]` |
| `+0x18` | `0x201A37B8` | `[owner+0x14]` (model used by `0x201CB644`) |

Dynamic emulation of slot 6/7 resolved **204/205** generic rows: 147 write embedded model properties directly (owner getter
`+0x08`); 14 use owner getter `+0x14` (System/global blocks); 43 go through subobject selectors (`model+0x678` for `30 50`,
`model+0x8E0` for `31 10`/`31 20`); 1 (`41 00 08`) uses indexed table `model+0xA0`. Tempo `30 40 76` writes model `+0xD8`
property ID 1 as documented in `07-tempo-and-tap-tempo.md` §11e. Per-row maps were produced locally as scratch metadata only
(not committed).

### 290-row parameter-table coverage

| Bucket | Rows | Inbound path |
| --- | ---: | --- |
| Generic CMS tree | 205 | 191 via Root A; 14 via fallback (`00 00`, `00 60`, `00 61`) |
| `ah=01 am=10` block | 42 | `0x201CB644` → `0x201CAA34` al-jump-table; per-part `am&0xF` selects part |
| `01 31/32/33/34` | 5 | explicit branches in `0x201CB644` |
| `18 00` | 1 | `0x201CB45C` (row `18 00 05` toggles track property at track+0x68, ID 9) |
| `71 xx`/`77 xx` | 28 | engine raw parser `0x20145F4C` prefilter → raw handlers |
| `23/27/73/74` with `am=0x70` | 4 | prefilter returns `0xFF`, no CMS tree key — **inbound gap / likely telemetry/outbound** |
| `01 20 00` | 1 | no handler found — **unresolved gap** |
| `16 00 03/04/05` | 3 | special branch checks `al=0/1/2` — **table/dispatch mismatch** |
| `64 00 07` | 1 | special branch checks `64 00 06` — **mismatch/gap** |

Per-part rows `0xEA..0x121` are emitter ranges; do not assume every row is a simple single-byte field (`41 00 08`,
`18 00 05` are special). Blocks `30/31/41/48/49` appear in both engine parser and CMS paths; source-dependent ordering
(`source 1/4` vs others) should be verified by full-router emulation or hardware.

### Outbound vs inbound

- Manager thunk `0x200A8C50` (`idx <= 0xE9` → `0x200A870C`, 60 callers) and per-part emitter `0x200A8C5C`
  (`idx 0xEA..0x121`, 22 callers) notify observer `mgr+0xF0` (vtable `0x10337368`); its phase-4 encoder `0x200A84EC`
  reads the 290-row runtime table at BSS `0x11128DB0`, adds part/group nibble to `am`, builds
  `F0 43 10 7F 1C 0C ah am al data… F7`, and writes to `mgr+0x3C`. Outbound manager path covers all 290 rows uniformly.
- Low-level builders: `0x20136078` (raw address, len ≤ 0x14-0xB), `0x20136218` (table idx ≤ 0xE9, zero data, 2 callers),
  `0x20136370` (table idx ≤ 0x121, per-part + 7-bit value packing, 8 callers), `0x201361B4` (idx `0x120/0x121` helper),
  plus raw-domain event emitters.
- Inbound acceptance is **not 1:1** with the 290-row table: only 205 generic + 48 special + 28 engine = 281/290 currently
  accounted for, with 9 mismatches/gaps as tabulated above.

**Open caveats:** unresolved 9 rows; engine-vs-CMS source-dependent overlap; individual classification of the 42
`01 10` al-switch handlers (mostly direct model/UI-state mutations); per-row property map artifacts are local scratch
metadata only.

## 11b. Button/UI controls to parameter rows [STATIC]

Panel/button handler analysis (`13-ui-hmi.md`) associates UI actions with parameter-table rows/SysEx addresses:

| Control/action | Handler | Parameter row / address |
| --- | --- | --- |
| Record press/release | `0x200C8868` (cat 1) | row `0x1E` = `01 10 21` (values 1/0; matches live hardware capture) |
| Record ALL/project branch | same | row `0x26` = `00 00 1F` |
| Play/transport | `0x200BA3C4`/`0x200B9F04` (cat 8) | rows `0x1D` (`01 10 20`) and `0x2D` (`01 10 08`) |
| ALL/master snapshot release | `0x200C35B4` (cat 4) | row `0x34` = `01 10 2A`; per-track values via `0x200B5764` arg `0x65` |
| ALL + BPM+ metronome toggle | BPM `0x200BCCC0` | System `Click Switch` row `0x25` = `00 00 25`; model `0x2018C6AC+0x114` ID 1 |
| Page press/release | `0x200D890C` (cat 9) | rows `0x37` (`01 10 2D`), `0x38` (`01 10 2E`), `0xEC` (`01 10 36` per-part), `0xFA` (`01 10 39` per-part) |
| Page + Project | `0x200D890C` | sets model `0x2018C6AC+0xD2=3`; `set_param(mgr,0xE5,...)` (row `0xE5` = `00 00 1D`) |
| Key / Scale / Swing | cats 16/17/22 | rows `0x2A` = `30 40 7F`, `0x2B` = `30 40 7E`, `0x28` = `30 40 7C` |
| Undo/redo / Clear FX | cats 19/20 | rows `0x1C` = `01 10 1F`, `0x1A` = `01 10 1D` |
| Volume± / Octave | cats 13/14 | row `0x30` = `00 00 01`; octave per-part `0xF9` |
| Mute/Solo/Delete | cats 10–12 | mute emits row `0x14` = `01 10 17`; others mutate per-track UI/model state |
| Advance Sound | `0x200ED508` (cat 24) | per-part row `0xF7` = `01 10 30` |

The panel has 63 controls mapped to categories 0–25 plus non-button categories 26–32; gates use UI-state block mask
`uiState+0x174+cat` (`0x200B2D10`/`0x200B1CF8`). Full control offsets/handlers: `13-ui-hmi.md`.

## 11c. Router, address filter, and listener dispatch [STATIC]

Router entry: `0x20135F84(engine, buf, len, source, force_forward)`.

- `source == 4` (external type-4 input) first calls address filter `0x20135EB0(engine,buf,len)`; nonzero drops.
- If `force_forward == 0`, calls engine parser `0x20147F0C(*(engine+0x50),buf,len,source)`; return `0` = consumed.
- Routing:
  - unhandled or `force_forward`: posts to `*(engine+0x58)` (source-2 port, vtable `0x1033B878`, bound
    `stream_cms_sink` ↔ `stream_mms-cms_source`), then also to `*(engine+0x5c)` (source-3 port, vtable `0x1033B8C0`,
    bound `stream_ioport_sink` ↔ `stream_mms-ioport_source`) if `source != 4`;
  - parser-consumed and `source != 4`: posts only to `*(engine+0x5c)`;
  - parser-consumed external (`source == 4`): no forwarding.
- External type-4 port: object `0x20114C24`, vtable `0x10339788`, default source `+0x2C = 4`, name `stream_mms_sink`.

**Listener dispatch:** listener vtable `0x1033BC38` (ctor `0x2013D93C`) has 16 populated slots:

- `+0x30` (`0x2013D8B4`): SysEx → router `0x20135F84`.
- `+0x38` (`0x2013D914`): realtime/transport; `0xFA/0xFB/0xFC` → `0x20137D48(engine,status,0,1)`, all other status bytes
  → clock `0x2013ECF8(listener+0x40,status)`.
- Other slots wrap engine helpers `0x2013A978`, `0x20135BE4`, `0x2013B738`, `0x2013BA04`, `0x20135D68`, `0x20135D6C`,
  `0x2013AC34`.

**Address filter `0x20135EB0`:**

- Returns nonzero to drop. If `len>1 && buf[1]!=0x43` → return 0 (not filtered).
- If `[engine+0x366] != 0`, drops qualifying short/Yamaha messages.
- Filter entries are 6 bytes `{pat[0..2], mask[0..2]}` at `engine+0x368..0x36C`.
- Match applies to `buf[6..8]` with OR-wildcard test `(pat|mask)==(mask|byte)`, only when `len<=2` or
  (`len>2 && buf[2]==0x10`).
- Config observer vtable `0x1033BAF8` slot 2 = `0x2013A82C` on model wrapper `+0x29C` (`receiveMidiBlockedParam`,
  strings near `0x2058017C`):
  - ID `0` (“All Midi”) sets `engine+0x366 = (*value != 0)`;
  - ID `1` (“Reset All Midi Blocked”) clears `0x2013A82C` entries;
  - ID `2` (“Receive SystemExclusive Blocked”) calls `0x2013A6A8(engine,u32 value)`, appending a packed 6-byte
    pattern/mask entry.

**Internal vs external clock injection:**

- External MIDI realtime `0xF8` goes to clock handler `0x2013ECF8(listener+0x40,0xF8)`.
- Internal sequencer clock object created by `0x2014BD00` (module `+0x24`, engine `+0x54`, vtable `0x1033BCA0`): periodic
  method `0x2014B46C` calls `0x2014B2F0`, which injects virtual `F8` via
  `0x20137D48(engine,0xF8,derived_flag,*(u8*)(obj+0x5D))` (`derived_flag = obj+0x5C ? (obj+0x5B ^ 1) : 0`). The periodic
  caller of `0x2014B46C` was not isolated. Internal F8 is thus routed through the transport/forwarding path, not the
  external clock-object F8 handler.

Clock layout/transport details: `07-tempo-and-tap-tempo.md` §11e. Device content-transfer frame layouts and attribute opcodes:
`11-content-catalog-and-app.md` §5/§6.

**Open/caveat:** exact clock state meanings, audible timing/beat alignment, external clock loss timeout, boot ordering
of settings reset vs external MIDI, and periodic caller of `0x2014B46C` remain unverified.
