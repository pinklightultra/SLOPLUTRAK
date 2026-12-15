# Sequencer and project engine architecture

Static firmware + corpus analysis of SEQTRAK OS 2.00.2. Scratch artifacts local only. Confidence:
**[STATIC]** direct code/data evidence, **[FILES]** consistent across the 40 local `.Y3P` archives,
**[STATIC-INFERRED]** strong inference, **[UNKNOWN]** unresolved.

## 1. PC `project.bin` vs canonical in-RAM project buffer

The PC `.Y3P` `project.bin` is fixed size **`0x10D001`**. Regions:

- `0x0000..0x4DFF`: plaintext header/settings/slots.
- `0x4E00..0x10CFFF`: Song + pattern region **bit-scrambled in the file** (final byte `0x10D000` = `0xFF`).
- The canonical/decompressed project buffer is `0x10D000` bytes: `"Song"` at `+0x4E00`, pattern slots at `+0x5000`,
  sound slots at `+0xD68`, element slots at `+0x4901`.

**Codec:** not encryption/hash. The app uses the same 7-bit block permutation as fixed text fields:
`EncodeByteArrayTo7BitByteArray` / `Decode7BitArrayTo8BitArray` (8 bytes carry the high bits of the following 7 bytes as
a mask byte). App `SendingProjectPreprocessor` extracts:

- canonical sequence region (`0x108000` bytes, starts `STrk`):
  `Decode7BitArrayTo8BitArray(Skip(EncodeByteArrayTo7BitByteArray(project.bin, len*8/7+1), 0x5B6F))`
- canonical Song+patterns (`0x108200` bytes, starts `Song`):
  same pipeline with `Skip(..., 0x5925)`.

The trailing `62 00 0B` bytes near project names are encoded UTF-8 U+200B/control-like text, not an unknown binary blob.

**Firmware storage/access:** the Program image has no whole-file `.Y3P`/`project.bin` parser or serializer. It keeps the
canonical buffer in CMS content pools and mutates fields through dedicated accessors/mutators:

- `FUN_2026E28C(ctx,type,index,flag)`: type 1 = project base `[ctx+0x58]+0x1E4600+idx*0x10D000`; type 8 = `project+0x5000`;
  type 9 = `project+0x4E00`.
- `FUN_2026D2E0(ctx,project,track,pattern) = project + 0x5000 + (track*6 + pattern)*0x4000`.
- `FUN_2026D300(ctx,project) = project + 0x4E00`.

The app handles file bit-codec, content renumbering, waveform/drum patches and project XML; the device stores/mutates the
canonical buffer.

## 2. Canonical project layout (`0x10D000` bytes)

| Range | Meaning | Evidence |
| --- | --- | --- |
| `0x0000..0x0003` | constant `00 00 00 A8` | all 40 packs |
| `0x0004..0x005F` | project name, **92-byte fixed field**, 7-bit block codec, NUL padded (e.g. `PHASMA 1` + invisible chars) | corpus + app codec |
| `0x0060..0x0068` | zero | all 40 |
| `0x0069..0x006A` | **u16 LE tempo/BPM** (observed 83..172; high byte 0) | corpus; firmware consumer not located; live tempo model is authoritative |
| `0x006B` | constant `0x40` | all 40 |
| `0x006C..0x0073` | small setting bytes (`0x6C` `{61,77,7F}`, `0x6D` `{0,1}`, `0x6E` `{10,40}`, `0x6F=05`, `0x70/71` variable, `0x72` `40..4B`, `0x73=00`) | corpus; semantics partly unresolved |
| `0x0074..0x00AB` | **8×7 scale-note table** (56 bytes, rows of 7 MIDI notes; scale presets, some packs customize) | corpus |
| `0x00AC..0x0244` | **7 TLV records**: `u32 BE length` + payload; lengths always `61,62,60,60,60,60,18`; starts `0xAC,0xED,0x12F,0x16F,0x1AF,0x1EF,0x22F`; mostly u16 LE parameter arrays | corpus |
| `0x0245..0x0248` | **u32 BE trackCount = 11** | all 40 + firmware readers (`FUN_20270118` etc.) |
| `0x0249..0x024B` | zero | all 40 |
| `0x024C..0x0CD2` | **11 track blocks × `0xF5`** (headers + chord/scale tables + drum-kit overlay) | corpus + firmware |
| `0x0CD3..0x0D67` | tail/zero padding | corpus |
| `0x0D68..0x48FC` | variable sound slots + final element-waveform slot (`9 full + 1 short + 1 full`) | corpus + firmware |
| `0x48FD..0x4900` | `00 00 00 08` element count/header | corpus |
| `0x4901..0x4CA8` | **8 element slots × `0x75`** | corpus |
| `0x4CA9..0x4DFF` | `0xFF` padding | corpus |
| `0x4E00..0x4FFF` | **Song header** (0x200 bytes) | firmware |
| `0x5000..0x10CFFF` | **11 tracks × 6 patterns × `0x4000`** | firmware |

## 3. Track blocks (`0x24C + 0xF5*t`, t=0..10)

- 18-byte per-track header `T(t)..T(t)+0x11`:
  - `+0 = 0xF1`
  - `+1 = 0x00` for tracks 0..8,10; **`0x01` only for track 9** in all 40 packs
  - `+2/+3` vary (level/pan-like; e.g. `6C 40`)
  - `+4=01,+5=7F,+6=00,+7=7F`; `+8` ~`0x40`; `+9..+0x11` variable/flags/powers of 2.
  - Exact meanings unresolved.
- Remaining `0xE0` bytes = **8 chunks × 28 bytes**, each 7×4-byte groups (look like 4-note chord/scale-degree tables; mostly
  identical across tracks/packs, some tracks differ).
- **Drum-kit nibble table [STATIC + app]:**
  - Firmware `FUN_202702B0(ctx, projectIdx, track, out[7])` reads 7 content numbers for a `DTrk` track;
    `FUN_202703AC(...)` writes them.
  - Offset: `0x25E + track*0xF9 + elem*0x1C` = `T(track)+0x12 + 4*track + elem*0x1C`, `track=0..6`, `elem=0..6`.
  - 4 bytes per element, one nibble per byte little-endian; each byte = `nibble + 0x24`; decode
    `sum((byte-0x24) << 4*i)`.
  - Only meaningful when track's first pattern tag is `DTrk`; in all-`STrk` tracks the same bytes hold note/chord data.
    `65de439c` all tracks 0..6 are DTrk; `85bebf05` only track 6 DTrk; decoded values match XML/content numbers.
- 3 trailing zero bytes `T+0xF2..T+0xF4`.

## 4. Sound slots (`0x0D68..0x48FC`) — corrected walk

Firmware `FUN_202704C4` walks variable slots:

- Full slot marker: u32 BE at slot start `== 0` and u16 BE at `slot+0x159 == 8` → size **`0x5C5`**.
- Other slot → size **`0x1E3`** (short variant).
- All 40 packs have:
  - **9 full slots** `k=0..8` at `0x0D68 + 0x5C5*k`, ending `0x4155`
  - **1 short slot** at `0x4155`, size `0x1E3`, ending `0x4338` (starts `00 00 00 01 00 00 01 51`; name e.g. `PHASMA 1 SYNTH LEAD 0`; opaque fields)
  - **1 final full slot** at `0x4338`, size `0x5C5`, ending `0x48FD` (empty name; holds the project element-waveform table)

**Correction:** earlier “10 contiguous `0x5C5` slots” is wrong.

Full slot layout:

- `+0x00` u32 BE `0`
- `+0x04` u32 BE `0x151`
- `+0x08..+0x1F` **24-byte 7-bit-coded name** (3 groups of 8, max 21 chars; e.g. `PHASMA 1 KICK 01`)
- `+0x159..+0x15A` u16 BE element count = 8
- 8 element records stride `0x8D`:
  - select/active byte at `slot+0x162 + elem*0x8D`
  - waveform number u16 LE at `slot+0x1E8 + elem*0x8D` (masked `&0x1FFF` on write; bit13 separately at `+0xECA+elem*0x8D`)
  - element 7 wave at `+0x5C3..+0x5C4`.
- Firmware refs: `FUN_202704C4` writes waveform/select; `FUN_202705D4` clears refs; `FUN_20270720` clears element refs;
  `FUN_20271AA4` remaps waveform refs; `FUN_20271E00` enumerates refs; `FUN_202707A0` content-pool cleanup.
- App project preprocessor patches sound-slot wave fields at `0x0F50 + slot*0x5C5` and element waveform table at
  `0x4520 + idx*0x8D` for idx 0..7. `0x4520 = 0x4338 + 0x1E8`, confirming the final full slot is the element-waveform table.
- App XML `PartXXSoundNumber` values are not stored verbatim as plain u16 in the header; app resolves chains/renumbers and
  patches waveform/drum fields. Persistence of Part numbers for non-DTrk tracks is unresolved.

## 5. Element slots (`0x4901 + 0x75*k`, k=0..7)

- `0x48FD..0x4900` = `00 00 00 08`.
- Each slot:
  - `+0x00` u32 BE `0x71` (113) length → total `4+113 = 0x75`
  - `+0x04..+0x1B` 24-byte 7-bit-coded name (e.g. `PHASMA 1 PERCUSSION 01`)
  - middle payload mostly zero
  - final 8 bytes `+0x6D..+0x74`: two u32 LE values (related IDs; semantics unresolved).
- Project element-waveform patch table is at `0x4520 + idx*0x8D`, not in these `0x75` slots. App `DeleteElement8` removes the
  Element 8 chain.

## 6. Song header (`0x4E00`, `0x200` bytes)

Reader chain `FUN_2014BFD4` → `FUN_2016E9CC` → `FUN_2016E8CC` (magic check) → `FUN_2016E78C`; writer `FUN_2016EB60` via
`FUN_2013FA28`.

- `+0x00` tag `"Song"`
- `+0x04` u32 BE data length from `+0x08`
- `+0x08` flag byte (0 in all 40)
- `+0x09` scene count `N`
- Then `N` scene records: `u16 BE recLen` (normally `0x0018`, >=0x18 required) + 24-byte scene payload; bytes beyond 0x18 skipped.
- Stale scenes beyond N exist in some packs; firmware reads only first N.

24-byte scene payload:

- `+0` scene length override: 0 = auto max pattern length across tracks; >0 explicit bars clamped `0x80` (`FUN_2014905C`/`8F10`)
- `+1..+11` 11 per-track pattern indices (0..5)
- `+12` global scene flag → engine parameter row `0x54` (`FUN_20142B3C`)
- `+13..+23` 11 per-track masks: bit0 → engine row `0x101` (`0` or `0x7D`, `FUN_20142B90`);
  bits1..7 → per-element mute bits via `FUN_20142BA0` (rows `0x51`/`0x121`).
- Song/scene engine vector at engine `+0x1FA0`; element size `0x18`; helpers `FUN_20141BA4` append, `FUN_20141EEC` flags,
  `FUN_20141EFC` scenes pointer.

## 7. Pattern region (`0x5000..0x10CFFF`)

11 tracks × 6 patterns, slot `0x4000`, pointer `FUN_2026D2E0`.

- Slot header: `+0x00` 4-byte tag `"STrk"` / `"DTrk"` / `"NTrk"` (tag table `0x10380490`); `+0x04` u32 BE section length
  from `+0x08`; `+0x08` u16 BE PPQ = `0x01E0` (480); `+0x0A` data.
- Track-type mapping: tracks 0..6 can be S/N/D; tracks 7..10 fixed from table `0x1037D27C`:
  `01 01 01 01 01 01 01 02 02 04 05` (7,8 NTrk; 9 type4; 10 type5). Corpus: tracks 0..6 mostly STrk except `65de439c` all
  DTrk and `85bebf05` track6 DTrk; tracks 7..10 NTrk. Residual/stale data after `FF 2F`/declared section ignored.

### NTrk / DTrk event stream

Parser `FUN_2016D2B8`, byte/status parser `FUN_2016CBF0`:

- Event = `[VLQ delta ticks][event bytes]`; VLQ 7-bit big-endian continuation; running status stored at object `+0x14`
  (omitted when next byte <0x80; status >=0x80 updates running status).
- Event lengths incl. status (verified over 960 chunks / 32,673 corpus events, no parse errors):
  - `0x91` **6 bytes**: `91 note vel b3 durHi durLo` (18,409 events; e.g. `91 31 64 00 02 3F`)
  - `0xB0` **3 bytes**: `B0 cc val` (4,970 events; CC/internal mappings via `0x1037C618`, `0x1035E2B0/2E0`, `FUN_2014E640`)
  - `0xE0` **3 bytes**: `E0 xx yy` (2 corpus events; normalized engine kind 0x41)
  - `0xF0` **6 bytes**: `F0 subtype d1 d2 d3 d4` (8,332 events; subtypes `'0','1','A','B','H','I'`; corpus uses `'1'` 7,378,
    `'B'` 768, `'A'` 186; normalized kinds `0x30/31/32/40/48/B0` via tables)
  - `0xFF` **2 bytes**: `FF 2F` end marker (one per chunk).
  - Parser also knows `0x80/0x90/0xA0` (len 3), `0xB1/0xB2` (~4); none in corpus. `0xC0/0xD0` error.
- VLQ deltas 0..15359 ticks; 65% divisible by 120 (16th at PPQ480), 24% by 60 (32nd), confirming tick units.
- Engine event object is 40 bytes (`FUN_201577B8`/`FUN_2014E640`): `+0..0x17` timing, `+0x18` kind/status, `+0x1A` param index,
  `+0x1B/+0x1C` STrk payload bitfield, `+0x20` duration/id, `+0x24` MIDI status, `+0x25` data1, `+0x26` data2, `+0x27` data3.

### STrk step stream

Parser `FUN_2016D7AC`:

- At `+0x0A` u16 BE step count (corpus always `0x0080` = 128).
- Records: u16 BE `payloadLen >= 0x46` (70) + payload; extra bytes beyond 70 skipped. Corpus: 1,632 chunks, 208,896 steps.
- 70-byte payload:
  - `[0]` note/trigger (0xFF = no trigger; 17,276 triggered mostly note 60)
  - `[1]` velocity (1..127; mostly 100)
  - `[2]` aux byte
  - `[3]` timing offset/substep (mostly 0/60)
  - `[4]` bitfield bits0..2 → event `+0x1B`; bits3..7 → event `+0x1C`
  - `[5..6]` u16 BE duration/gate (event `+0x20`; values 60, `0x4377`, ...)
  - `[7..17]` 11 one-byte parameter values (0xFF=unset), parameter types `0x1035E32C[0..10]` =
    `[0,1,2,3,13,4,10,11,9,8,7]`
  - `[18..69]` 26 `(hi,lo)` pairs (hi=0xFF unset), value `hi*128+lo`, types `[21..46]`; CC map `0x1037C618`, masks
    `0x1037C648`, UID triple tables `0x1037C588`/`0x1037C5C8`; observed used types include 0..3, 45→CC74, 46→CC71.
- `FUN_2014E640` normalizes generated events into engine types/rows.

## 8. Playback / transport / routing / mute-solo

- **Project load:** `FUN_20142480` → `FUN_2014BEB8` loads 11×6 patterns via `FUN_2016DF4C`; `FUN_2014BFD4` loads Song;
  `FUN_2013FA28` writes Song/pattern state back via `FUN_2016EB60`.
- **Pattern scheduler/player:**
  - track/pattern engine object created `FUN_2014C758`, player vtable `0x203CCB80`; tick `0x2016B8F4`, start `0x2016B344`,
    seek `0x2016A0B4`, rewind `0x2016A270`, stop `0x2016A1FC`, step reset `0x2016AD98`.
  - 16th boundary `0x2016B83C` divides tick by 120 with PPQ480; loop wrap `0x2016B780`; 11-track loop `0x2016AB1C`;
    track class vtable `0x203CC998`, seek `0x201697D0`.
  - Swing/groove `0x201644F4` divides by 100, table `0x1037C304`, 12-byte grid entries.
- **Tempo/clock:** live tempo property `Model_PerformanceParameter+0xD8` ID 1; clock period `0x2013E8D8`; MIDI clock sender
  `0x2014B0FC` (FA/FC/F8); transport controller `0x2014211C`; engine param setter `0x20136668`; row 0x1D status
  `0x201428F8`, row 0x33 reset `0x2014290C`. `project+0x69` tempo not proven to feed clock directly; live model authoritative.
- **Routing/mute-solo:** Song scene +12 global flag → row 0x54; scene +13..+23 masks bit0 → row 0x101 (0 or 0x7D), bits1..7 →
  element mute bits via `0x20142BA0` (rows 0x51/0x121). Track/part type tables `0x1037D27C` and `0x1037C584`. Track-block header
  fields likely mixer/routing but exact mapping unresolved.

## 9. Project save/load/roundtrip

- Firmware does not parse/write PC `.Y3P`/`project.bin` whole file; it stores canonical `0x10D000` buffer in CMS content pools
  and mutates fields via accessors.
- Song roundtrip reader `FUN_2016E8CC`/`FUN_2016E78C`, writer `FUN_2016EB60`; patterns parsed into engine track/event structures
  (`FUN_2016DDA8`/`D2B8`/`D7AC`) and loaded from 11×6 slots. `FUN_2013FA28` can serialize Song back through stream wrapper
  (vtable `0x103539E8`; write primitives `FUN_202756A8`/`C0`/`DC`; read primitives `FUN_2027534C/398/408`).
- Field mutators: `FUN_202704C4` waveform, `FUN_202705D4`/`FUN_20270720` clear refs, `FUN_202702B0`/`FUN_202703AC` drum-kit
  content numbers, `FUN_20271AA4`/`FUN_20271E00` waveform remap/enum, `FUN_2026590C`/`FUN_2019DF98` received-content fixups.
- App roundtrip decodes 7-bit bit-scrambled Song/patterns, preprocesses XML/content, patches waveform/drum fields, re-encodes
  `0x10D001` file. `ReplaceUserSoundContentNumber`/`ReplaceUserElementContentNumber` use `0x5B6F` decode path for sequence scans.

## 10. Open / inferred items

- `0x6C..0x72` settings meanings; `0x69` BPM role on device (only inferred from corpus).
- Track header fields/routing/mute and 8×7 chord bodies.
- Short sound slot internal fields; final 8 bytes of element slots.
- Exact semantics of 7 TLV records and 8×7 scale table.
- `0xF0` subtype `'1'/'A'/'B'` exact engine-parameter normalization; timing quantization/swing grid details.
- Persistence of Part numbers for non-DTrk tracks and exact project.bin serialization path.
