# UI / HMI architecture

Static analysis of SEQTRAK OS 2.00.2 (Program image base `0x20040000`). All findings **[STATIC]** unless marked
**[INFERRED]** or **[UNKNOWN]**. Scratch analysis is local only (`/tmp/opencode/agent_ui/`).

## 1. Correction: `0x203BA0A8`/`0x203B7A5C` are not UI code

The previous "display-label renderer / main dispatcher / LED driver callback" interpretation in `04-runtime-architecture.md`
§8a–8d was wrong. `0x203BA0A8` and `0x203B7A5C` are **C++ ABI demangler output routines**: they switch on an AST node
opcode and append C++ demangler vocabulary (`const`, `volatile`, `operator`, `sizeof`, `std::allocator`, etc.) into a
256-byte string buffer. The callback at `ctx+0x108` is the demangler output callback, not an LED flush. `0x203BA090`,
`0x203BADA8`, `0x203B5E60`, `0x203B5E1C`, `0x203B63C0`, `0x203B57E8`, `0x203B5EB0` are demangler tree/clone helpers,
not event dispatch siblings.

## 2. Panel structure and control tables

Panel object: size `0x1238`, class `0x20126DCC` (vtable `0x1033AEE0`), created by singleton `0x20128254`, stored at
`mgr[7]` (`mgr+0x1C`). It owns **two parallel trees**:

1. **Logical input controls** at `panel+0x74` — container `0x20125B74`, named `"button"`.
2. **HMI widget/LED/encoder/slider tree** at `panel+0x748..+0x1238`.

### Logical input-control container (`panel+0x74`)

Groups (`0x28`-byte control objects; group children arrays):

| Item | Container offset | Panel offset | Contents |
| --- | ---: | ---: | --- |
| `beat pad` group | `+0x2C` | `+0xA0` | array pointer `+0x58`/`+0xCC`, 16 children |
| `synth pad` group | `+0x88` | `+0xFC` | array pointer `+0xB4`/`+0x128`, 7 children |

Standalone controls (container offset; panel offset = container+0x74):

| Control | Container | Panel | Control | Container | Panel |
| --- | ---: | ---: | --- | ---: | ---: |
| `record` | `+0x60` | `+0xD4` | `sound1`–`sound4` | `+0x2EC/+0x314/+0x33C/+0x364` | `+0x360/+0x388/+0x3B0/+0x3D8` |
| `fx all` | `+0xBC` | `+0x130` | `fx` | `+0x38C` | `+0x400` |
| `fx single` | `+0xE4` | `+0x158` | `play` | `+0x3B4` | `+0x428` |
| `master` (hardware ALL) | `+0x10C` | `+0x180` | `page` | `+0x3DC` | `+0x450` |
| `kick..perc2` | `+0x134..+0x224` | `+0x1A8..+0x298` | `solo` | `+0x404` | `+0x478` |
| `synth1`, `syhtn2` (sic) | `+0x24C`, `+0x274` | `+0x2C0`, `+0x2E8` | `mute` | `+0x42C` | `+0x4A0` |
| `dx` | `+0x29C` | `+0x310` | `delete` | `+0x454` | `+0x4C8` |
| `sample` | `+0x2C4` | `+0x338` | `volume-`/`volume+` | `+0x47C/+0x4A4` | `+0x4F0/+0x518` |
| `octave` | `+0x4CC` | `+0x540` | `length` | `+0x4F4` | `+0x568` |
| `key` | `+0x51C` | `+0x590` | `scale` | `+0x544` | `+0x5B8` |
| `sampling` | `+0x56C` | `+0x5E0` | `undo redo` | `+0x594` | `+0x608` |
| `clear fx` | `+0x5BC` | `+0x630` | `bpm+` | `+0x5E4` | `+0x658` |
| `bpm-` | `+0x60C` | `+0x680` | `swing` | `+0x634` | `+0x6A8` |
| `project` | `+0x65C` | `+0x6D0` | `advance sound` | `+0x684` | `+0x6F8` |
| `advance fx` | `+0x6AC` | `+0x720` | | | |

### Widget / LED tree (panel offsets)

| Widget group | Panel offset | Vtable / notes |
| --- | ---: | --- |
| `encoder` group | `+0x748` | vtable `0x1033A4D8`; 17 children (`master`…`fx`), first at `+0x774`, stride `0x28`, child vtable `0x1033A408` |
| `slider` group | `+0xA1C` | vtable `0x1033A7E8`; `slider1..3` at `+0xA48/+0xA70/+0xA98` (vtable `0x1033A648`); `sliderTouch1..3` at `+0xAC0/+0xAEC/+0xB18` (vtable `0x10339C28`, descriptor `0x105FDC9C`, stride `0x2C`); `sliderIc1..3` at `+0xB44/+0xB6C/+0xB94` (vtable `0x1033A718`) |
| `led` group | `+0xBBC` | vtable `0x1033AA80`; 12 subgroups (`master`…`sample`) at `+0xBE8`, stride `0x34`; subgroup vtable `0x10339078`, 3 LED leaves (vtable `0x10339EE0`) at `+0x2C`, count 3 at `+0x30`, descriptor `0x105FDCB4` |
| `beat pad` LED group | `+0xE58` | vtable `0x1033A888`; array `+0xE84`, count 16, leaf vtable `0x10339EE0` |
| `record` LED leaf | `+0xE8C` | vtable `0x10339EE0` |
| `synth pad` LED group | `+0xEB4` | vtable `0x1033A930`; array `+0xEE0`, count 7 |
| `indicator` group | `+0xEE8` | vtable `0x10339120`; array `+0xF14`, count 8, leaf vtable `0x10339D10` |
| `parameter` group | `+0xF1C` | vtable `0x1033A9D8`; array `+0xF48`, count 20 |
| `ebus` group | `+0xF50` | vtable `0x1033AE40`; `battery voltage` at `+0xF7C` (vtable `0x1033AD70`) + 15 status leaves stride `0x2C` at `+0xFA4..` (`error detect`, `power switch`, `battery charging`, `power supply`, `headphone plug`, `adInput plug`, `cpu mute`, `board version 0/1`, `pdc data role`, `pdc connect`, `pdc irq`, `pdc polarity`, `pdc overcurrent`, `ebus id`; vtable `0x10339C28`, descriptor `0x105FDC9C`) |

### Control object layout and listeners

Leaf control size `0x28` (some subclasses `0x2C`), ctor `0x20082BD4`:

- `+0x00` vtable; `+0x04` u16 style/default id (`0x105FC874`); `+0x06` u16 layout/parent id;
  `+0x08` style/state byte (`0x105FC8A4`), `+0x09` byte; `+0x0C` parent pointer; `+0x10` lazily allocated value/data
  buffer pointer; `+0x14` name string pointer; `+0x18` extra pointer; `+0x1C` flag byte; **`+0x20` listener-list circular
  head**; `+0x24` style/backend descriptor pointer; `+0x28` extra byte/subclass or vector cap for groups.
- Group/container ctor `0x20125968` (vtable `0x10339078`): child array at `+0x2C`, count at `+0x30`; add child via `0x200866CC`.
- Leaf vtable (`0x10339A58`/`0x10339B40`) key slots:
  - `+0x24` `0x200BDDA4` value-data pointer; `+0x28` `0x2011F134` value size 1; `+0x44` `0x20084E68` find root/ancestor
    with flag bit 4; `+0x48` `0x200BDEF0` count listeners; `+0x7C` `0x2008511C` read value buffer;
    `+0x90` `0x200BE1CC` alternate listener notify (event `0x11`); **`+0x94` `0x2011F9C4` primary listener-list dispatch**;
    `+0xA4` `0x2011FA6C` set value; `+0xA8` `0x2011FC0C` get byte value (held-state query);
    `+0xB4/+0xBC` `0x2011F510`/`0x2011F56C` increment/decrement/cycle via backend descriptor.
- Listener list dispatch `0x2011F9C4`: loops circular list at control `+0x20`; for each node
  `listener = *(node+8)`, calls `listener->vtable[2](listener, control, event_ptr, global_u16_0x105FC872)`.
- Listener object (`0x10` bytes): `+0` vtable (slot 2 callback), `+4` control pointer, `+8` handler/owner, `+0xC`
  parameter (direction/index). Node (`0x0C` bytes) `{next, prev, listener*}` inserted via `0x2039C724` into circular head.

### Style/backend descriptors and LED state model

| Descriptor | Vtable | Style table | States / use |
| --- | --- | --- | --- |
| `0x105FDBF8` | `0x1033B250` | `0x105FDC8C` | button states `{"up","down"}` (2, max 1) |
| `0x105FDC48` | `0x1033B380` | `0x105FDCA0` | indicator/multi-color states: `off, on red, on cyan, on white, dont use, blink red, blink cyan, blink white, false, true, ...` (12, max 11) |
| `0x105FDC9C` | `0x1033B4B0` | `0x105FDC38` | boolean `{"false","true"}` (2, max 1) |
| `0x105FDCB0` | `0x1033B2E8` | `0x105FDCB8` | parameter states `{"off","on","blink","up","down"}` (5, max 4) |
| `0x105FDCB4` | `0x1033B418` | `0x105FDCC8` | LED color/blink states: `off, on red, on green, on yellow, on blue, on magemta, on cyan, on white, dont use, blink red, blink green, blink yellow, blink blue, blink magemta, blink cyan, blink white` (declares 0x18/max 0x17; only 16 named entries visible — upper mapping unresolved) |

Backend vtables also provide max/min/default/step/name/clamp methods (`+0x48..+0x88`). Static descriptor init `0x2012F71C`
writes/registers descriptors via `0x2039B29C`. Controls use a discrete state/color enum in the value buffer; there is no
textual LED renderer. Actual low-level panel LED/button hardware mapping is still open.

## 3. Control categories, listeners, gates

`0x200B1CF8` builds static map `0x11002D4C` (guard `0x11002D38`, builder `0x200B1B68`) with **63 controls** mapped to
categories 0–25:

| Cat | Controls | Panel offsets |
| ---: | --- | --- |
| 0 | 16 `beat_pad[]` | base `*(panel+0xCC)`, k×0x28 |
| 1 | `record` | `+0xD4` |
| 2 | 7 `synth_pad[]` | base `*(panel+0x128)`, k×0x28 |
| 3 | `fx_all`, `fx_single` | `+0x130`, `+0x158` |
| 4 | `master`/ALL | `+0x180` |
| 5 | 11 tracks `kick..sample` | `+0x1A8..+0x338` |
| 6 | `sound1..4` | `+0x360..+0x3D8` |
| 7 | `fx` | `+0x400` |
| 8 | `play` | `+0x428` |
| 9 | `page` | `+0x450` |
| 10 | `solo` | `+0x478` |
| 11 | `mute` | `+0x4A0` |
| 12 | `delete` | `+0x4C8` |
| 13 | `volume-`/`volume+` | `+0x4F0`, `+0x518` |
| 14 | `octave` | `+0x540` |
| 15 | `length` | `+0x568` |
| 16 | `key` | `+0x590` |
| 17 | `scale` | `+0x5B8` |
| 18 | `sampling` | `+0x5E0` |
| 19 | `undo redo` | `+0x608` |
| 20 | `clear fx` | `+0x630` |
| 21 | `bpm+`/`bpm-` | `+0x658`, `+0x680` |
| 22 | `swing` | `+0x6A8` |
| 23 | `project` | `+0x6D0` |
| 24 | `advance sound` | `+0x6F8` |
| 25 | `advance fx` | `+0x720` |

Categories 26–32 are non-button (encoder/slider/parameter) paths; wiring partially unresolved.

Representative button callbacks → real handlers: cat0 `0x200D4758`→`0x200D4228`; cat1 `0x200C8B5C`→`0x200C8868`;
cat2 `0x200D6FD8`→`0x200D6DC8`; cat4 `0x200C376C`→`0x200C35B4`; cat5 `0x200C527C`→`0x200C5154`;
cat7 `0x200F21A0`→`0x200F1FB8`; cat8 `0x200BA490`→`0x200BA3C4`/`0x200B9F04`; cat9 `0x200D8B30`→`0x200D890C`;
cat10 `0x200C456C`→`0x200C3A94`; cat11 `0x200C46F4`/`0x200D4B70`; cat12 `0x200C4504`/`0x200D1A48`;
cat13 `0x200BB640`; cat14 `0x200DA4D8`; cat15 `0x200C449C`; cat16 `0x200DC198`; cat17 `0x200DB2FC`;
cat18 `0x200F7130`; cat19 `0x200EF520`; cat20 `0x200F32D0` (direct, `set_param(mgr,0x1A,1)`);
cat21 `0x200BCE24`→`0x200BCCC0`; cat22 `0x200DD5C0`; cat23 `0x200CBC38`→`0x200CBA60`;
cat24 `0x200ED618`→`0x200ED508`; cat25 `0x200EEA34`→`0x200EE9BC`; cat26 `0x200C49CC`; cat27 `0x200C54A8`;
cat28 `0x200E8354`; cat29 `0x200F1D20`; cat30–32 dynamic `0x200F5528` (`cat = 0x1E + listener[0xC]`, handler `0x200F53D4`).

Common button callback shape: `pressed = (event_byte==1)`; if `0x200B05D4(mgr,cat,pressed) != 0` swallow; else
`0x200B0FD0(mgr,cat)` then tail-call real handler. No `0x200B05D4` caller for category 3 was found; likely alternate route.

### Gate semantics

- `0x200B2E10(uiState,cat≤0x20)` returns per-category input-block byte `uiState+0x174+cat`.
- `0x200B05D4(mgr,cat,pressed)`: if block byte 0 → returns 0 (allowed); if blocked+release → returns 1; if blocked+press →
  calls `0x200B057C(mgr)` (checks UI flags 3/4/5; if set, shows popup `0x200AB28C(mgr,7,...)`+`0x200AE0F0` and switches
  screen to `0x29`) and returns 1 (swallow).
- `0x200B0FD0(mgr,cat)`: cat ignored; if current screen `mgr+0x150 == 0x22`, calls `0x200B0F74(mgr,0)` to compute fallback
  screen (`0x200AB074`), exits screen 0x22, cleans screen state.
- `0x200B1CF8(mgr,control)`: map control→category; if block byte nonzero return 0; else call control `vtbl[0xA8]` get byte and
  return `byte != 0` (reads value via `vtbl[0x44]` ancestor + `vtbl[0x7C]` copy).
- `0x200B21F8(mgr,n≤10)`: track-button held query (table `0x11002CF0`); `0x200B22C4(mgr)`: any beat pad held.
- `0x200B02D0(mgr,screen_id)`: if `0x200AAFAAC(mgr)` true (UI active and state flags permit), valid screen IDs
  `0x23..0x3B` (35–59): popup `0x200AB28C(mgr,7,...)`+`0x200AE0F0`, then `0x200AFD98(mgr,id,1,0)`. `0x200B057C`
  blocked-press path enters screen `0x29`.

## 4. UI state object and screen machine

UI state object at `mgr+0x78`, ctor `0x200B4590`, size `0x1A4`:

- `+0x00` init byte; `+0x04..+0x2B` state block; `+0x2C` mgr; `+0x30` model; `+0x34` `mgr[5]` transport/recorder-like;
  `+0x38` panel; `+0x3C..+0x68` 12 observer bindings on model properties (System/Additional/Performance/Contents/11-track
  properties).
- `+0x6C..+0x13E`: **210-byte UI context table** IDs `0x00–0xD1`.
- `+0x13F..+0x173`: **53 UI flags** IDs `0x00–0x34`.
- `+0x174..+0x194`: **33 input-category block bytes** cats `0x00–0x20`.
- `+0x195..+0x1A2`: 14-byte extra state; `+0x1A3` flag.

Accessors: `0x200B2D00(uiState,id≤0xD2)` context byte; `0x200B2D50` indexed context; `0x200B2DD4(flag≤0x34)`;
`0x200B2E10(cat≤0x20)` block mask; `0x200B2DE8/DFC` compare mode bytes `+0x79/+0x7A`; central context setter/transition
dispatcher `0x200B5058(uiState,id,value,extra)` (jump table for IDs `0..0xD2`); state-change helper `0x200B7664`.

Manager screen fields: `mgr+0x150` current screen ID, `+0x151` previous/return, `+0x152` saved/rollback, `+0x178` popup
value owner (`0x200AB278` tests it), `+0x17C/+0x180` popup value payload, `+0x184` popup timer, `+0x188..+0x194` popup
functor; `mgr+0x19A` model phase; `mgr+0x150` mirrored into `0x2018C75C(model)+0x78` property ID `0x18` (UI/screen telemetry).

Screen functions: `0x200AFD98(mgr,id,flag3,flag4)` central switch for IDs `8..0x3B` (updates screen/prev/saved, stops/starts
UI timers, per-screen cleanup/setup, model property write/SysEx); `0x200AFB94` per-screen init; `0x200AB074` fallback screen
computation; `0x200B0F74`; `0x200B08E4`/`0x200AFE88` cleanup/return; `0x200B02D0` direct screen 35–59.

## 5. Control actions and SysEx parameter rows

- `set_param(mgr,idx,value)` thunk `0x200A8C50` (`idx≤0xE9`) / per-part `0x200A8C5C` map through 290-row table at `0x11128DB0`.
- **Page** (cat 9, handler `mgr[0x28]`, ctor `0x200D8B9C`, `on_page` `0x200D890C`): project+page branch sets System class property
  `0x2018C6AC+0xD2=3`, calls `set_param(mgr,0xE5,...)`; normal press reads/clamps page index, calls `0x200A90D0`, emits per-part
  `0x200A8C5C(mgr,0xEC,part,value)`; observed rows `0x37` (`01 10 2D`, len2), `0x38` (`01 10 2E`, len1), `0xEC`
  (`01 10 36`, per-part), `0xFA` (`01 10 39`, per-part).
- **Record** (cat 1, `0x200C8868`): release/press paths set transport/model flags and emit `set_param(mgr,0x1E,0/1)`
  (row `0x1E` = `01 10 21`, matching hardware capture `01 10 21 00/01`); calls `set_param(mgr,0x26,...)` (row `0x26` = `00 00 1F`)
  in ALL/project branch; screen 41 via `0x200B02D0(0x29)` on certain mode.
- **Play** (cat 8, `0x200BA3C4`/`0x200B9F04`): uses transport `mgr[5]`, calls `set_param(mgr,0x1D,...)` (row `0x1D` = `01 10 20`)
  and `set_param(mgr,0x2D,...)` (row `0x2D` = `01 10 08`); starts/stops timers.
- **ALL/master** (cat 4, `0x200C35B4`): per-track snapshot array at handler `+0x193..+0x19D`; release emits per-track values via
  `0x200B5764(...0x65,track,value,0)` and calls `set_param(mgr,0x34,value)` (row `0x34` = `01 10 2A`). **ALL+BPM+ metronome:**
  confirmed in BPM `on_button` `0x200BCCC0`: if ALL (`panel+0x180`) held and dir>0 & UI flag5==0 → `0x200BCA18` toggles System
  `Click Switch` via `set_param(mgr,0x25,newval)` (row `0x25` = `00 00 25`), updating model `0x2018C6AC+0x114` ID1 and popup;
  flag5!=0 branch opens screen 57 (`0x200B02D0(0x39)`).
- **Track buttons** (cat 5, `0x200C5154`): index 0..10; press/release selects/edits tracks, updates snapshots/mute/solo state via
  `0x200C2620`/`0x200C28C8`/`0x200C28F0`; opens track screen `0x23` in some branches; interacts with ALL held.
- **Project** (cat 23, `0x200CBA60`): maps UI flags/context to screen/state transitions via `0x200B5058`; updates model
  `0x2018C75C+0x174` property ID `0x41`; opens screen 57/31/31 variants; Page+Project branch noted above.
- **Advance Sound** (`0x200ED508`) uses per-part emitter `set_param_part(mgr,0xF7,current,value)` (row `0xF7` = `01 10 30`);
  **Advance FX** (`0x200EE9BC`) popup/state cleanup. Other controls: `key` row `0x2A` (`30 40 7F`), `scale` `0x2B`
  (`30 40 7E`), `swing` `0x28` (`30 40 7C`), `undo redo` `0x1C` (`01 10 1F`), `clear fx` `0x1A` (`01 10 1D`), `volume±`
  row `0x30` (`00 00 01`), `octave` per-part `0xF9`; mute/solo/delete manipulate per-track state and row `0x14` (`01 10 17`).
- Categories 26–32 (encoder/slider/parameter): callbacks partially mapped (`0x200C49CC`, `0x200C54A8`, `0x200E8354`,
  `0x200F1D20`, dynamic `0x200F5528`), but exact physical widget-to-category wiring unresolved.

## 6. Open items

1. Actual low-level panel I/O / GPIO / LED driver mapping: no direct hardware flush path found; descriptors/state enums are
   identified, but how widget values reach physical LEDs/buttons is open. Do not use `0x203BA0A8` as an LED flush.
2. Category 3 (`fx_all`/`fx_single`) listener/gate wiring.
3. Categories 26–32 exact control/event bindings and listener layouts.
4. Full `0x200B5058` 210-ID transition table and per-screen `0x200AFD98`/`0x200B08E4` switch cases only sampled.
5. Alternate branches in BPM `on_button`, ALL snapshot branches, Page+Project target-screen mapping.
6. Leaf control value-buffer initialization/binding through low-RAM UI framework.
