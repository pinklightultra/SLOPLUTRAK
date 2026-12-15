# Voice, sample-playback, and audio-engine integration

Static analysis of SEQTRAK OS 2.00.2 (Program image base `0x20040000`). Scratch artifacts local only
(`/tmp/opencode/agent_audio_voice/`). Confidence: **[STATIC]** instruction-level evidence, **[STATIC-INFERRED]** strong
inference, **[UNKNOWN]** unresolved.

## 1. Address model / code placement

Code executes mainly from boot-copied RAM aliases:

- Low-resident engine block: ROM `0x20060400..0x2007ECF8` → runtime `0x2F8..0x1EBF0`
  (e.g. ROM `0x20079B34` runs at `0x19A2C`; ROM `0x200681C8` at `0x80C0`).
- High main block: ROM `0x20090400..0x20693B60` → runtime `0x10000000..0x10613760`
  (e.g. ROM `0x202DCB74` runs at `0x124C774`).

Jump tables/function pointers across blocks hold runtime aliases; static caller searches must test both ROM and alias addresses.

## 2. Layers and main call graph

Two voice layers plus storage/driver boundaries:

- **High `sytg` player / AWM tone-generator control** (`sytg/player/dtg_player.c`, `dtg_keyboard.c`, `dtg_note*.c`,
  `dtg_awm_tg.c` around `0x20289xxx..0x202Dxxxx`): note/keyboard handling, wave/zone selection, voice allocation/stealing,
  pitch/rate calculation, high voice table.
- **Low-resident VTG/SWP70 control** (`vtg/*.c`, `sytg/tone_generator/dtg_dwav.c`, `dtg_dceq_2s3b.c`, ROM
  `0x20060400..0x2007ECF8`): voice setup, descriptor copy, sample lookup/cache, pitch/amp/filter/key-follow programming,
  SWP70 register writes.
- **Driver/SWP70/DSPX boundary**: driver callbacks `[driver+0x214]/[driver+0x218]`, SWP70 register accessors
  `0x20060400/1C/3C/5C`, DSPX09 firmware/parameter loader `0x203552D0` (see `12-dsp-swp70.md`).

Primary chain:

```
dtg_note_* (0x202D9F28 / 0x202D9B80)
  -> wave/zone selection 0x20290C0C / 0x2029143C -> 0x20290B44
  -> parser 0x202DCDD8 (0x8C zone) -> 0x202DCB74 (0x3C descriptors)
  -> voice allocation 0x202D50BC / 0x202904DC (high 128-entry voice table at ctx+0x8C)
  -> PLT 0x203C61D8 -> low trigger/setup 0x20074BF8 -> 0x20074B44
  -> 0x20079C60/64 -> 0x20079B34 -> 0x20079A58
       -> mode 5/6: 0x20079904; mode 4: 0x20079780
       -> 0x20079C68 sample lookup (0x2028F938 cache + 0x2028FC10 pointer)
  -> pitch/rate 0x20077F44 -> 0x20077B28
  -> amp/key/filter helpers (0x200791BC, 0x200763FC, ...)
  -> 0x2006BF18 add low voice to active list 0x11A9F3C4
low VTG update 0x20069020
  -> PLT 0x2007EC58 -> 0x202918E8 per-voice commit wrapper
  -> interface callbacks [voice+0xBC]+0x3C/+0x64/+0x98/+0x88
  -> PLT 0x203C66A0 -> 0x200681C8 wave commit
       -> [driver+0x214], [driver+0x218]
```

A second low trigger/setup entry `0x20074EAC` uses `0x20079C64` and a similar helper set.

## 3. Wave record parser: zone and descriptor structs

### Zone struct (`0x8C` bytes, built by `0x202DCDD8`)

| Offset | Size | Meaning |
| ---: | ---: | --- |
| `+0x00..+0x03` | 4×u8 | key low/high + velocity low/high (type 0/2) |
| `+0x04` | u8 | `~record+0x04` (`mvn`); consumer not found on playback path |
| `+0x05`/`+0x06` | 2×u8 | `record+0x05 >> 7` and `record+0x05 & 0x7F` |
| `+0x07` | u8 | `record+0x0A << 1` fine tune |
| `+0x08` | u16 | **corrected root note** = `record+0x08 + (0x40 − record+0x09)` |
| `+0x0A`/`+0x0B` | 2×u8 | sample-rate-derived coarse/fine pitch offsets, centered `0x40` |
| `+0x0C` | u32 | auxiliary 512-byte lookup-table pointer from `0x202DCAF4`/`0x20290B1C` |
| `+0x10` | u8 | `(record+0x07 != 0)` boolean |
| `+0x11` | u8 | zone type selector 0/1/2/3 |
| `+0x14` | `0x3C` | descriptor slot 0 |
| `+0x50` | `0x3C` | descriptor slot 1 (type-1/stereo-pair path) |

`0x202DCDD8` type handling: type 1 sets `+0x11=1` and builds only descriptor at `+0x50`; type 3 copies 16 bytes from `r3`
into header and sets `+0x11=3` (descriptor `+0x14`); type 0/2 copies record header, sets `+0x10`, builds descriptor `+0x14`,
and sets `+0x11=2` for type 2 else 0.

### Descriptor (`0x3C` bytes, built by `0x202DCB74`)

| Offset | Size | Field |
| ---: | ---: | --- |
| `+0x00` | u8 | `record+0x0D` format/mode |
| `+0x01` | u8 | `record+0x0E` branch selector (4/5/6 normal; others handled) |
| `+0x02` | u8 | `record+0x0C` |
| `+0x03` | u8 | loop switch (`record+0x0F`; forced 1 if computed end length zero in legacy modes) |
| `+0x04` | u8 | `record+0x10` |
| `+0x08` | u8 | source selector: 1 factory (`+0x0D==2`), 2 user (`+0x0D==2`), else 0 |
| `+0x0C` | u32 | sample lookup key |
| `+0x10` | u16 | sample start/intra-page offset |
| `+0x14` | u32 | loop start (record `+0x2C`, page-adjusted) |
| `+0x18` | u32 | `(end − aligned) >> 4` |
| `+0x1C` | u8 | `record+0x12` |
| `+0x1D` | u8 | `record+0x11` (mode 4 only) |
| `+0x1E..+0x28` | 6×u16 | mode-4 alternate fields `record+0x16..+0x20` |
| `+0x2A` | u16 | `record+0x14` |
| `+0x2C` | u8 | end low nibble `(end−aligned)&0xF` |
| `+0x30/+0x34/+0x38` | u32 | legacy modes 2/3 only |

**Factory key formula correction:** for factory records (`+0x13==0`, `+0x0D==2`), with `page = cache_manager[0]` (expected
`0x800`), `S=u32@+0x28`, `E=u32@+0x30`, `rem=S%page`, `aligned=S−rem`:

```
desc+0x0C key = record+0x34 + aligned/page
```

not `+ ((E−aligned)>>11)`. Also `desc+0x10=rem`, `desc+0x14=L−(aligned>>4)`,
`desc+0x18=(E−aligned)>>4`, `desc+0x2C=(E−aligned)&0xF`. For common `S=0`, key reduces to `+0x34`.

### Sample-rate table (`0x2060F98C`)

13 entries `[u8 coarse][u8 fine][u16 pad][u32 rate]` for rates `44100, 22050, 11025, 5513, 5512, 48000, 24000, 12000,
6000, 32000, 16000, 8000, 4000`. Parser stores `entry[0]/entry[1]` into zone `+0x0A/+0x0B` as pitch offsets relative to
`0x40` (e.g. 11025 Hz → `0x28,0x40` = −24 semitones vs 44100). Unmatched rates use soft-float double math (`0x20399E28` etc.,
44100.0 constant `0x40E58880`) to derive equivalent offsets.

## 4. High and low voice structures

### High `dtg_awm_tg` voice entry (`0x150` bytes)

Table at **`ctx+0x8C`**, 128 entries (`ctx=0x113C59D8`), initialized by `0x202DC9CC`; entry constructors `0x202DC9F0` /
`0x202DCA54` / `0x202DCA9C`.

- `+0x00` u16 voice/table ID; `+0x04` u16 secondary ID/index.
- `+0x08`, `+0x20`, `+0x21`, `+0x24..+0x30`, `+0x3C`, `+0x3D`, `+0x40..+0x52`: note/state/pitch staging; `0x20074B44`
  copies note/element params into `+0x40..+0x52`; `0x20077F44` stores pitch at `+0x52`.
- **Wave descriptor blocks:** channel 0 at `+0xC8..+0xDF`, channel 1 at `+0xE0..+0xF6`:

| Channel-relative | Ch0/Ch1 absolute | Meaning |
| --- | --- | --- |
| `+0x00` | `+0xC8`/`+0xE0` | sample base pointer from `0x2028FC10` |
| `+0x04` | `+0xCC`/`+0xE4` | start offset (`desc+0x10`) |
| `+0x06` | `+0xCE`/`+0xE6` | `desc+0x04` (`record+0x10`) |
| `+0x07` | `+0xCF`/`+0xE7` | format/mode byte; set 1 for short-zone path |
| `+0x08` | `+0xD0`/`+0xE8` | **loop start** (`desc+0x14`) |
| `+0x0C` | `+0xD4`/`+0xEC` | **end >> 4** (`desc+0x18`) |
| `+0x10` | `+0xD8`/`+0xF0` | `record+0x12` |
| `+0x11` | `+0xD9`/`+0xF1` | **end low nibble** (`desc+0x2C`) |
| `+0x12` | `+0xDA`/`+0xF2` | `record+0x0C` |
| `+0x13` | `+0xDB`/`+0xF3` | loop switch boolean |
| `+0x14` | `+0xDC`/`+0xF4` | `record+0x14` |
| `+0x16` | `+0xDE`/`+0xF6` | cache handle returned by `0x2028F938` |

### Low VTG voice (`0x25C` bytes)

Global table at **`0x11A8C508`** (`+0x02` u16 count, first entry `0x11A8C510`, stride `0x25C`; accessor `0x2006C0BC(id)`).
Initialized by `0x2006BCB0` (called from high init `0x202915F8`), entries constructed `0x202916F0`.

| Offset | Size | Meaning |
| ---: | ---: | --- |
| `+0x00` | u16 | voice ID (table index) |
| `+0x04/+0x05` | 2×u8 | state/mode (ctor sets `+0x05=3`) |
| `+0x06` | u8 | set/cleared after pitch updates (`0x20068220`) |
| `+0x08` | u32 | dirty/update bitmask; bit `0x20000` = wave/pitch pending |
| `+0x21` | u8 | element runtime flags (bit 3 set when zone `+0x10==0`) |
| `+0x29` | u8 | auxiliary flag from zone/desc flags |
| `+0xA8` | u32 | wave/key scalar passed to driver callback/commit |
| `+0xBC` | u32 | high-level interface/callback table pointer used by `0x202918E8` |
| `+0xCC` | u8 | wave mode/branch (3 default; 8/1/6/9 from setup modes) |
| `+0xD0` | u32 | **pointer to high-voice wave descriptor block** (`high_voice+0xC8`) |
| `+0xD4` | u32 | computed pitch/phase value (`0x20077F44`/setters) |
| `+0xD8` | int16 | secondary pitch/phase component |
| `+0xDA` | u8 | byte passed to `[driver+0x214]`; cleared after pitch calc |
| `+0x254` | u32 | driver/interface object pointer |
| `+0x258` | u32 | global/manager context pointer |

### Setup/commit behavior and correction

- `0x20079904` (modes 5/6) and `0x20079780` (mode 4) fill the **high voice wave descriptor blocks** from descriptors, then
  store `low_voice+0xD0 = high_voice_entry + 0xC8` (`0x200799C4`/`0x2007986C`).
- Short-zone path `(end>>4)+1 <= 0x80` sets high `+0xCF=1` and computes pointer from auxiliary table/handle (`0x20079D04`).
- Mode dispatch `0x20079A58`: mode 0→low mode 3; 2→1; 4→6 (`0x20079780`); 5→9 (`0x20079904`); 6→8 (`0x20079904`); modes
  1/3 error. Zone type 1 (`0x20079B34`) handles two descriptors (idx 0/1) for stereo pair.
- **Commit `0x200681C8` actual calls:**
  ```
  [driver+0x214](driver, low_voice+0xCC [mode], u16 low_voice+0xD4 [pitch low],
                 int16 low_voice+0xD8 [pitch high], u32 low_voice+0xA8, u8 low_voice+0xDA)
  [driver+0x218](driver, low_voice+0xCC [mode], u32 low_voice+0xD0 [descriptor pointer])
  ```
  Earlier notes calling `+0xD0` raw loop start or `+0xD4` raw end were wrong: `+0xD0` is a descriptor pointer; loop
  start/end live inside that descriptor. `0x20068110` is a dirty-bit-gated `[driver+0x214]` path plus
  `[driver+0x224]`; `0x20068228` dispatches pending bits to `[driver+0x228..+0x274]`.

## 5. Voice allocation, polyphony, stealing

- **High voice pool** at `0x11ABE074` initialized by `0x202D4F78`:
  - pool at `0x11ABE07C`, capacity `0x80` (128); `0x202D4FE8` sets pool id `+0`, free count `+0x02` (128), ring size `+0x08`
    (128), free-ID ring at `+0x0A` (IDs 0..127, sentinel `0xFFFF`), ring head `+0x10C`, capacity `+0x10E`,
    stealing/bookkeeping container `+0x138` bytes at `+0x110`, callback pointer `+0x1484` → runtime `0x1057DD58` (ROM table
    `0x2060E158` → `0x202D5444`/`0x202D5448`).
- `0x202D50BC(pool,count,out)` pops free IDs; shortage threshold `count+15 >= free_count` triggers `0x202D55CC(pool+0x110,shortage)`.
- **Stealing** `0x202D55CC`: walks active voice list, scores candidates with `0x202D5384` (state, callback `[node+0x2C]`,
  table lookup `0x1057DD48` indexed by node byte `+5`, inverted age high 16 bits; lower score preferred), picks victim, calls
  pool vtable `+0`/`+4` (`0x202D5444` no-op, `0x202D5448` → `0x2028D11C(note,0x7E)`); `0x2028D438` reports freed voices.
- High voice table allocation `0x202904DC(ctx, ids[], count, out_ptrs[])` looks up entries via `0x202DC9F0` and initializes via
  `0x202DCA9C`; `0x2028E4C4` inserts into active linked list (`ctx+0x3A0/+0x3A4`). Low side `0x202916F0` constructs matching
  0x25C VTG slot. Bounded by 128 high entries/IDs (actual per-part limits not found as constants).
- Duplicate-note truncation in `0x202D9E3C` iterates notes, calls `[note+0xA0]`, and `0x2028DA10(note,index,0x5A)`.

## 6. Sample-cache manager and storage path

Global audio context `ctx=0x113C59D8` (`0x2029040C`):

- `0x20290474()` → ctx; `0x20290480()` → `ctx+0x8C` high voice table; `0x20290490()` → `ctx+0xA890 = 0x113D0268`
  sample-cache manager; `0x2029049C()` → `ctx+0x2C400+0x1A8`; `0x202902C4()` → `manager[0]` page/alignment size.
- Cache init `0x2028F864(manager)` zeroes `0x21D18` bytes; platform helper `0x2027EC64` fills 0x50-byte struct:
  `manager+0 = [sp+0x10]>>1` (expected `0x800` samples), `manager+4 = [sp+0x0C]` (factory base offset added by
  `0x2028FC10`), `manager+8 = ([sp+0x24]*[sp])>>5` (capacity). Per-channel tables for **256 channels**
  (`channel = 2*voice_id + keybank_idx`): state around `manager+0xF00C`/`0x12000`, ring byte `manager+0x1200C+channel`,
  slot count/table around `manager+0x2110C`; each channel ~12 cache slots.
- `0x20079C68` calls `0x2028F938(manager, voice_id, 2*voice_id+keybank, source, key, offset)`:
  searches per-channel `(source,key,offset)`, on hit returns u16 handle; on miss computes `offset/page` via `0x20399678`,
  adds to key, calls `0x2027EA58` → `0x2027E9D8` (locks `0x2027F2F8/304/334`, service `0x2027F3B4(0)`) → service vtable `+0x24`
  → `0x202957A4` (`ndd_wvctrl_ndf.cpp` path) → lower block-device vtable `+0x24` = `0x2029D288` (see
  `11-content-catalog-and-app.md` §6). Return stored at high voice `+0xDE` (ch0) / `+0xF6` (ch1).
- `0x2028FC10(manager, source, key)`: source 1 factory → `key + manager[4]`; source 2 user → `key`; else 0. Result stored at
  wave descriptor `+0xC8`/`+0xE0` sample base pointer. User handle resolution uses `0x202DCB2C` → `0x2027F890` →
  `0x2027F824` → `0x20294FBC`; requires result type 2, returns result `+8`.
- Cache release/cleanup `0x2028FC54`/`0x2028FD34` called during note teardown.

## 7. Pitch, tuning, root key, loop/end

- Stored values: corrected root key zone `+0x08`; fine tune zone `+0x07 = record+0x0A<<1`; rate offsets zone `+0x0A/+0x0B`;
  start/loop/end record `+0x28/+0x2C/+0x30`; `record+0x3C` never read.
- Pitch `0x20077F44(high_voice, ctx1, ctx2, zone, stack_arg)` combines root key, fine tune, rate offsets, high fields
  `+0x40..+0x43`, note fields `r2+0x3F/+0x40/+0x41/+0x53`, and lookup tables `0x1057DEC0` (signed log/exp-like),
  `0x1057DFC0`, `0x1057E040`. Stores high `+0x52` pitch value, calls `0x20077B28` to combine contributions/frequency table,
  gets low VTG voice, writes low `+0xD4` = result, `+0xD8=0`, calls `0x20068220(low+0xD4)` to clear `+0xDA`.
- Secondary helper `0x20077CCC` (PLT `0x203C64DC`) computes 16-bit pitch/frequency from note/range fields `r2+0x51/+0x52`
  and tables `0x10524B48`/`0x1052538C`.
- Runtime loop/end/start are in high voice descriptor blocks; low voice `+0xD0` pointer passed to `[driver+0x218]` and
  `+0xD4/+0xD8` pitch fields passed to `[driver+0x214]`. ARM code does no interpolation/filter loop; that is downstream in
  driver/SWP70 DSP.

## 8. Active voice update, audio init, DSPX integration

- High audio/VTG init `0x202915F8` (called from `0x202897C0`) initializes low VTG (`0x203C6378` → `0x2006BCB0` config
  `0x11A8C4CC`), audio context/cache/voice table (`0x2029040C`), and many subsystem initializers (`0x202D56AC`, `0x20288F48`,
  ...). `0x202915C0` registers callbacks at `0x11A8C4D0/D4`.
- Low VTG active list: `0x2006BF18` checks low `+0x05==3`, enqueues via `0x200695D8(0x11A9F3C4,low_voice)` and calls
  `0x20069A9C`. `0x20069020` iterates batch and calls `0x202918E8` per voice through `0x2007EC58`; teardown `0x20068FA8` →
  `0x202919D0` through `0x2007EB80`.
- `0x202918E8` reads driver `[voice+0x254]` and interface `[voice+0xBC]`, calls interface callbacks `+0x3C/+0x64/+0x98/+0x88`,
  then runs veneers and finally `0x200681C8`. `0x202919D0` calls `[iface+0x40]/+0x9C`.
- Low-resident block veneers: `0x203C61D8` → `0x20074BF8`; `0x203C64DC` → `0x20077CCC`; `0x203C66A0` → `0x200681C8`;
  `0x203C67AC` etc.
- DSPX09 firmware/parameter upload `0x203552D0` and sections `0x118/0x119/0x11A` are documented in `12-dsp-swp70.md`;
  called from `0x200907E0`/`0x2012D73C`. Direct SWP70 register wrappers `0x20060400/1C/3C/5C` access base table `0x1134345C`
  with `index*0x50` stride and `u16` at `base+offset`; `0x20060508/588` read/write status/counter regs.
- Audio task-priority strings `--audio-driver-pri=`, `--audio-middle-pri=`, and ports `Port_UiAudioStation`/`Port_AudioStation`
  exist (`04-runtime-architecture.md` §8i); exact scheduler/IRQ wiring to VTG update loop not statically closed.

## 9. Open gaps

1. Concrete driver object implementation/table behind low voice `+0x254` (callbacks `+0x214/+0x218` semantics).
2. Exact meaning of low voice `+0xA8`, `+0xDA`, and full mode-byte enumeration.
3. Stereo/two-descriptor channel-1 path and zone-array indexing/driver routing.
4. Byte-exact cache manager geometry/overlapping field map; runtime `manager[0]`/`manager[4]` values.
5. Physical NDD storage mapping/controller config behind `0x2029D288`/SWP70 wrappers (cross-ref `11-content-catalog-and-app.md` §6).
6. RTOS task/IRQ execution context for `0x20069020` update loop and DSPX09 upload callbacks.
7. DSPX09 transport/hardware target behind callbacks `0x203550BC/C0/C4/C8`.
