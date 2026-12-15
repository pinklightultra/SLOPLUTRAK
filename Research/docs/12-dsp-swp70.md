# DSPX09, SWP70, and audio/effects architecture

Static analysis of SEQTRAK OS 2.00.2 (Program image load base `0x20040000`). Unless marked otherwise this is **[STATIC]**;
inferred roles are marked **[INFERRED]** and unresolved pieces **[UNRESOLVED]**.

Address notes: image VA = `0x20040000 + file_offset`; RAM mirror alias = image VA − `0x10090400`. Low-RAM aliases used by
the boot copy: `0x2F8 → 0x20060400`, `0x314 → 0x2006041C`, `0x334 → 0x2006043C`, `0x354 → 0x2006045C`.

## 1. Program sections 3–5: DSPX09 blobs

The 64 KB region `0x17B0000..0x17BFFFF` is three separate sections matching prologue records 3/4/5, not one blob:

| Section | File range | VA | Length | Resource key |
| --- | --- | --- | ---: | --- |
| 3 | `0x17B0000..0x17B3FFF` | `0x217F0000` | `0x4000` | id `0x18` / lookup `0x118` |
| 4 | `0x17B4000..0x17B4FFF` | `0x217F4000` | `0x1000` | id `0x19` / lookup `0x119` |
| 5 | `0x17B5000..0x17BFFFF` | `0x217F5000` | `0xB000` | id `0x1A` / lookup `0x11A` |

### Section 3 — `DSPX09 Firmware`

- Header at `+0x000`: ASCII `DSPX09 Firmware 2016Jan29115117 Ver. 1.0.0 ... Musical Instruments Technology Development Department.`
  NUL-terminated, zero-padded to `0x100`.
- `+0x100..+0x28FF`: exactly **2048 × 5-byte upload records** (`0x2800` bytes); remaining `0x2900..0x3FFF` is `0xFF`.
- Record format: `[u8 op][2 raw bytes field1][2 raw bytes field2]`. The loader assembles fields big-endian:
  `field1 = (b1<<8)|b2`, `field2 = (b3<<8)|b4`.
- These are not ARM code and have no ARM entry points. They are serialized writes to SWP70 command/mailbox word registers:
  `op → 0x16611`, `field1 → 0x16612`, `field2 → 0x16613`.
- Opcode distribution over the 2048 records: `0x00` 697, `0x06` 477, `0x01` 220, `0x05` 169, `0x03` 167, `0x04` 153,
  `0x02` 152, plus `0x10/0x18/0x20/0x28/0x30/0x38` (2–3 each). Semantic meanings remain unresolved.

### Sections 4 and 5 — `DSPX09 Parameter`

Both use the same layout:

- `+0x000..+0x0FF`: 0x100-byte ASCII header starting `DSPX09 Parameter`, date/time + `Ver.1.0.0`, then `SCN:` line:
  - section 4: `SCN:\x81\x9a221114_SP Optimized3`
  - section 5: `SCN:HPEQ v1.1`
  - labels `CMM:` (`+0x50`), `CHA:` (`+0xA0`), `CHB:` (`+0xC0`), `CHC:` (`+0xE0`), all empty.
- `+0x100..+0x8FF`: **0x800-byte payload = 1024 × 16-bit words**, read big-endian `(byte0<<8)|byte1`.
- `+0x900..section_end`: `0xFF` padding.
- Payloads differ in 160 bytes (`+0x33C..+0x805`), consistent with two parameter/scene variants; active-variant selection is
  not fully proven.

## 2. Resource lookup, loaders, update path

- Boot `0x2036ACD0` copies the 14×16-byte image section table from `0x20040080` into RAM `0x11AC9890` (stops at `0xFFFFFFFF`).
- `0x2036AC24(id)` scans it for u16 key `(flag<<8)|section_id`, so sections 3/4/5 resolve as lookup IDs `0x118/0x119/0x11A`,
  returning section VA from `+8`. A second range (`id & 0xFF00 == 0x200`) uses table `0x11AC9290` plus a `0x100` base offset.
- The three blobs are ordinary Program-image sections; there is **no separate DSPX09 update section** in `.PGM`. They update
  with the Program image (not the optional Wave section).

### Firmware loader

- `0x200907D4(flag)` builds a stack descriptor:
  - `+0x00 = 0x334` (read16 low alias `0x2006043C`)
  - `+0x04 = 0x2F8` (write16 `0x20060400`)
  - `+0x08 = 0x314` (offset-write16 `0x2006041C`)
  - `+0x0C = resource(0x118)` (Firmware)
  - `+0x10 = 0x0800` (2048 records)
  - `+0x14 = flag ? resource(0x11A) : NULL` (Parameter scene)
  - `+0x18 = 0x0400` (1024 words)
- Calls `0x203552D0(desc)`. Callers: `0x200919E0` (`flag=0`) and `0x20091C30` (`flag=1`) inside main init `0x20090E50`.
- `0x203552D0` checks the 16-byte magic `"DSPX09 Firmware "` (VA `0x20682E04`), installs callbacks in globals
  `0x11B28AB8` (read16), `0x11B28AC0` (write16), `0x11B28AB4` (offset-write16), defaulting to stubs at
  `0x203550BC/0x203550C0/0x203550C4`, sets `0x11B28ABC=0x400`, uses SWP70 word registers
  `0x30000`, `0x16600`, `0x16601`, `0x16610..0x16613`, polls status bits `0x800`/`0x80`, and streams the 2048 records
  via mailbox registers `0x16611/2/3`. If `desc+0x14 != NULL`, calls `0x20355288(0, 0x400, param_blob)`.

### Parameter loader

- `0x20355288(slot, count_words, blob)` returns if `blob == NULL`, checks first 16 bytes `"DSPX09 Parameter"` (VA `0x20682DF0`),
  then tail-calls `0x203550C8(0, 0x800, blob+0x100)`.
- `0x203550C8` writes the payload as big-endian 16-bit words to SWP70 word offsets **`0x16800..0x16BFF`** via offset-write
  callback `0x11B28AB4`, handshaking on `0x16600/0x16601`.
- Second caller `0x2012D61C` (function pointer stored at VA `0x203CB47C`) selects resource `0x119` when a flag byte is zero,
  otherwise `0x11A`, then calls `0x20355288(0, 0x400, blob)` at `0x2012D73C`. This confirms both parameter scenes are selectable
  at runtime; exact mode condition unresolved.

## 3. Low-level SWP70/MMIO access

- Runtime data template at file `0x55AA68` (VA `0x2059AA68`, RAM `0x1050A668`) is copied by low-RAM `0x20060480` to RAM
  `0x1134345C`; first word is base pointer **`0x80500000`**.
- Accessors use `struct = 0x1134345C + channel*0x50`, `base = *(u32*)struct` (`0x80500000`), then access `base + 2*word_index`:
  - `0x20060400` (`0x2F8`): write16(channel, word_index, value)
  - `0x2006041C` (`0x314`): write16 at `word_index + word_offset`
  - `0x2006043C` (`0x334`): read16(channel, word_index, out)
  - `0x2006045C` (`0x354`): read16 with offset
- High-level wrappers in `up_swp70_register_io.cpp` (`0x2028702C..0x20287304`) call them via Thumb/ARM veneers at
  `0x203C6240/0x203C62D8/0x203C64B4/0x203C6580/0x203C65C8/0x203C6700`. `0x202870C0` and `0x20287228` are polling loops
  with timeout/assert.
- Main-init accesses also touch `0x80560000` window (e.g. `0x200910B8` writes `0x8056001A/0x8056000C`).
- Other MMIO blocks:
  - `0x80002000`: control/IRQ-like block (`0x203548E8/0x20354900` toggle bit `0x20` at `+0x28`; `0x20354DF0` configures
    bits/status and installs callbacks at `0x11ACBB4/BB8/BBC/BC0`).
  - `0x80009000`: FIFO/command block (`0x203555E0`; `0x20355738` resets via `0x80000028` bit 0 and issues commands).
  - `0x80005004`: timer/counter used by delay/long-wait code (`0x20354960`).

## 4. Audio/DSP task and module framework

- Main task entry `0x20090E50`; string `MainTask` at VA `0x203EB770` with pointer at `0x203EB684` → RAM alias `0x10000A50`.
  Nearby config strings `--audio-driver-pri=` (`0x203EB73C`) and `--audio-middle-pri=` (`0x203EB754`) imply separate
  audio driver/middle-layer task priorities **[INFERRED]**.
- Main init calls `0x20090844` 13 times (`0x200919B4..0x20091C28`). Each allocates a `0x54`-byte object, registers it via
  `0x2036D1A0` (slot table at `0x10613664`, fixed callback low `0x27D78` → ROM `0x20088178`), stores a factory/callback pointer
  (e.g. `0x2018C078`, `0x20131F3C`, `0x201126B4`, `0x2011B81C`, `0x2013116C`, `0x20108DC8`, `0x200A783C`, `0x2027B4E0`,
  plus alternate-branch entries), and inserts into global tree `0x11343424`. `0x20088178` looks up an object by ID and invokes
  its callback list. This is a task/service dispatch layer; exact mapping of every registered callback to subsystem is partial.
- Tone-generator/DSP code is concentrated in ARM block `0x20285D00..0x20355B00`:
  - `up_main.cpp`: constructor `0x20285D20` (built by `0x202853BC`, 0x280-byte object) supports up to 4 child objects via
    descriptor `[r1]`, creates 4 subobjects, calls bus assigner `0x202B629C`.
  - `up_swp70_lsi.cpp`: `0x20286BD8` / factory `0x20286CB8` creates channel objects from table `0x10612ABC` (0x30-byte
    entries, count at `0x1054F5C0`) and allocates subobjects sizes `0x3C`, `0x0C`, `0x1C`, `0x1C0`, optional `0x18C`.
  - `up_swp70_dsp_block.cpp`: `0x2034D258..0x2034EE9C`; e.g. `0x2034D314` accesses `0x14E10/0x14E11`, checks `0x14E00`.
  - `up_swp70_dsp_common.cpp`: `0x202B7CFC..0x202B8150` accesses `0x14E00` and loops over 0xE subentries.
  - `up_swp70_dsp_block_builder.cpp`: `0x202B6D00..0x202B7100` builds blocks, queries effect-type ID `0x16F`, stores at `+0xB0`.
  - `up_swp70_dsp_block_with_bypass.cpp`: `0x202B7360..0x202B7CAC` writes `0x14E12..` and bypass/process routing.
  - `up_swp70_dsp_resource_allocator.cpp`: `0x202B8300..0x202B9450` manages `+0x98`/`+0x9C` budgets/object tables.
  - `up_swp70_external_input_channel_selector.cpp`: `0x202B9810..0x202B9A20`;
    `up_swp70_external_output_channel_selector.cpp`: `0x202B9C90..0x202BA2C8`.
  - `rtg_if_message.cpp`: `0x202D4134` (copy helper) and `0x202D41C0+` (0x3B0-byte message builder, tags `0x68..0x6F`);
    `rtg_external_interface.cpp`: `0x2034F0A4..0x2034F22C` writes parameter blocks via mailbox registers
    `0x14E30/0x14E31/0x14E32`.

### SWP70 word register map observed

Word index `N` is byte offset `2*N` from `0x80500000`.

| Word register(s) | Byte offset | Observed use |
| ---: | ---: | --- |
| `0x14E00` | `0x29C00` | DSP-common status/control |
| `0x14E10/11/12` | `0x29C20..24` | DSP block control/data |
| `0x14E30/31/32` | `0x29C60..64` | external-interface block address/data mailbox |
| `0x16600/16601` | `0x2CC00/02` | firmware/parameter upload handshake |
| `0x16610..16613` | `0x2CC20..26` | loader control and 3-word record mailbox (`op/field1/field2`) |
| `0x16800..16BFF` | `0x2D000..2D7FE` | 1024-word Parameter payload destination |
| `0x16000..1621B` | `0x2C000..` | boot init table registers (list at ROM `0x1050A5E0`, file `0x55A9E0`) |
| `0x30000` / `0x35012..13` | `0x60000..` | boot register-init sequence `0x20060650` |

## 5. Effects architecture

- Parameter-schema strings at VA `0x20565F00..0x20565FC4` name the processing blocks: `blockA`, `blockB`, `chainParam8`,
  `voiceParam8`, `arpeggio`, `common`, `reverb`, `variation`, `masterEffect1..4`, `masterEq`, `parts`, `adInputPart`,
  `digitalInputPart`, `sampling Elements`.
- Related labels: `Rev Send`/`Var Send`/`Dry Level`/`Output Select` (`0x20566750..90`), `Master EQ`/4-band fields
  (`0x20566CC4..0x20566D74`), insertion slider params (`0x205669F0..0x20566A5C`), `Element Reverb/Variation Send Level`
  (`0x2057D4A8..0x2057D4E4`). These are metadata strings supporting the reverb/variation/insertion/master-EQ bus model.
- `up_base_effect_type_manager.cpp` (`0x202B66E0..0x202B6A80`):
  - Reverse maps at RAM `0x11AB98BC`, `0x11AB9BCC`.
  - Table A at RAM `0x1054DC4C` (file `0x59E04C`): **113 records × 0x30 bytes**, keyed by u16 effect-type ID (`0x21`, `0x0C`,
    `0x01`, `0x2E`, ...), records contain descriptor pointers (e.g. `0x1058DA3C`, `0x1058A418`, ...) with function pointers.
  - Table B at RAM `0x1054F17C` (file `0x59F97C`): **7 records × 0x82 bytes**, IDs `0x164, 0x170, 0x16B, 0x167, 0x168, 0x179, 0x177`.
  - Accessors: `0x202B67E4` exists, `0x202B6810` descriptor, `0x202B6850` byte, `0x202B6890` u16, `0x202B68CC/690C`
    bytes, `0x202B694C/69A0/69F4` parameter records.
- `up_abus_assigner.cpp` (`0x202B629C`, called from `up_main` at `0x20285F2C`): walks bus/port objects via vtable slots
  `+0x24/+0x28/+0x30/+0x34/+0x38`, builds a large stack connection table, assigns source/destination buses, enforces limits
  (`0x90` sources, `4` destinations). Role inferred from filename/call structure.
- Effect algorithm control modules (identified by `__FILE__` assertion strings, all ARM):
  - `u5l_rev.c` (`0x202E5ED8`, `0x202E6804`), `u5l_srev.c` (`0x202E9C70`), `u5l_srev2.c` (`0x202EBC50`)
  - `u5m_dflg.c` (`0x20300F80`), `u5m_dflt.c` (`0x20302308`), `u5m_dpha.c` (`0x203062B4`), `u5m_lofi.c` (`0x2030AE5C`),
    `u5m_ring.c` (`0x2031D284`, `0x2031D960`), `u5m_slic.c` (`0x203202E4`), `u5m_vflg.c` (`0x2032CB64`),
    `u5m_vtfl.c` (`0x2032DD68`, `0x2032E8CC`), `u5m_vtsph.c` (`0x20330A28`), `u5m_vtwh.c` (`0x20331E80`, `0x203324C0`,
    `0x20332C30`, `0x2033335C`)
  - `up_flt.cpp` (`0x20341354`, `0x203425D0`, `0x203426D4`, `0x20343298`, `0x203435E0`, `0x203436A4`),
    `up_lfo.c` (`0x20349F84`, `0x20349FAC`, `0x20349FC0`), `up_com.c` (`0x2033A4AC..0x2033B1E8`)
  - Algorithm modules: `up_algorithm_step96e_16leslie122.cpp` (`0x202BC494`),
    `up_algorithm_step96e_spiralizer_type_f.cpp` (`0x202C6108`), `up_algorithm_step96e_spiralizer_type_p.cpp` (`0x202C71F0`)
- These modules build parameter/coefficient tables and send them through the UEF/SWP70 interface (`[ctx+0x248]`/mailbox);
  actual sample mixing/filter execution lives in SWP70 DSP. Type-ID → effect-name/bus mapping is unresolved.

## 6. Filter types, tone generator, sample playback

- Filter labels at VA `0x2056196C..0x20561A05` (18 strings, in order): `LPF24D`, `LPF24A`, `LPF18`, `LPF18s`, `LPF12+HPF12`,
  `LPF6+HPF12`, `HPF24D`, `HPF12`, `BPF12D`, `BPFw`, `BPF6`, `BEF12`, `BEF6`, `DualLPF`, `DualHPF`, `DualBPF`, `DualBEF`,
  `LPF12+BPF6`.
- EQ labels at `0x20561944..0x20561969`: `2-band`, `P.EQ`, `Boost6`, `Boost12`, `Boost18`.
- Pointer arrays: 18 pointers at VA `0x20691E30..0x20691E78`; EQ labels at `0x20690E94..`. Numeric Y3S `Filter Type` byte →
  table-index mapping is not proven (likely sequential but not confirmed).
- `vtg_*` tone-generator/element code around `0x20065F00..0x20072400`:
  - `vtg_main.c` (`0x2006BF2C`, `0x2006C0D8`), `vtg_ch_lfoe.c` (`0x20065F60`), `vtg_ch_peg_1seg.c`
    (`0x20066FC0..0x20067B90`), `vtg_ch_wave.c` (`0x200689D4`), `vtg_ctrl.c` (`0x200691A0`, `0x20069730`, `0x200697D4`),
    `vtg_sp70_kon.c` (`0x2006EFF0`), `vtg_sp70_lfo.c` (`0x2006F8C4`, `0x2006F954`), `vtg_sp70_wav.c` (`0x20071984`),
    `vtg_swp.c` (`0x2007231C`).
  - These program SWP70 per-channel word registers via low-RAM callbacks, e.g. `0x200718E0` writes word indices `0x5E00`
    and `0x5F00` via offset-write16.
- `sytg` note/player code: `dtg_player.c` (`0x2028EBB8`, `0x2028EBEC`, `0x2028EC0C`), `dtg_keyboard.c`
  (`0x20289C2C`, `0x2028A8B0`), `dtg_note_drum.c` (`0x2028AE08`), `dtg_note_fm.c` (`0x2028AFE8`, `0x2028B324`),
  `dtg_note_sa.c` (`0x2028C934`), `dtg_note.c` (`0x2028DF00`), `dtg_dwav.c` (`0x20079B20`, `0x20079C04`, `0x20079C4C`),
  `dtg_dceq_2s3b.c` (`0x2007D9C8`, `0x2007DAD0`).
  - `dtg_awm_tg.c` path string exists at RAM `0x1057F0D4` (file `0x5CF4D4`), no direct movw/movt reference found; likely
    indirect or dead.
- AWM2 8-element layout is documented in `10-Y3S-spec.md`; static code confirms separate AWM/Sampler/FM/drum note handlers
  (`dtg_note_*`) and per-element setup in `vtg_*`, but a single element mixer and the 8-element → SWP70 channel mapping
  remain unresolved.
- Sample playback integration: sample-cache manager `0x2028F938` uses hash/index cache tables at `0xF000`/`0x12000` offsets;
  `ndd_wvctrl_ndf.cpp` assert at `0x202B0EF4` sits near wave-control/sample-address code; `vtg_sp70_wav.c` (`0x20071984`,
  `0x20071710`, `0x20071504`) programs wave word registers `0x5E00`/`0x5F00`.
- `up_flt.cpp` / `up_lfo.c` / `up_com.c` contain fixed-point sample-rate helpers (32k/44.1k/48k comparisons, Q-format math),
  likely effect/parameter utilities rather than AWM2 element filter.

## 7. Open blockers

- DSPX09 upload record `op`/field semantics and parameter-scene format (requires SWP70/DSPX09 ISA or hardware trace).
- Exact Parameter section 4 vs 5 selection condition (`0x2012D61C` flag).
- Effect-type ID → effect name/bus mapping and bus assignment graph runtime confirmation.
- Numeric Y3S filter-type byte → filter label/index mapping.
- 8-element AWM2 → SWP70 channel/register mapping and sample playback mixing pipeline.
- Stripped binary/mixed ARM/Thumb indirect calls and missing dynamic SWP70 register trace.

*Scratch analysis files are local only (`/tmp/opencode/agent_dspx/`), not committed. No copyrighted firmware/blob bytes are reproduced here.*
