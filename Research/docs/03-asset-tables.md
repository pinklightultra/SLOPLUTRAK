# Preset and waveform tables

## 6. Preset ("Sound") table

**Confirmed.** Fixed-size record array, same 1792-byte (`0x700`) layout as a `sound.bin` inside a user-exchange `.Y3S` file (see §9).

- Table location: file offset **`0xFC0000`** – `0x1338FFF`, **2032 records**. Earlier notes used `0xFBFFFF` and inferred an extra leading
  firmware byte; that was an off-by-one: the table starts at `0xFC0000`, and record 0 has the same layout as the app/portable
  `sound.bin` [STATIC].
- Indexing: **1-indexed** — e.g. preset #1590 "Soprano Sax" is at array index 1589 (`table_start + 1589*0x700`).
- Record header: `00 00 00 00 00 00 01 51` then the name, null-separated across short fixed fields (e.g. `"Soprano\0 Sax \0"`).
- A multi-element (AWM) voice uses **eight 143-byte (`0x8F`) element blocks** starting at `0x15C`; each block's wave u16 is at
  `block + 0x8C` (`0x1E8 + 0x8F * k`). For preset 1590, the used elements reference wave **395**. The earlier "roughly 140-byte
  intervals / seven elements" reading was a by-product of the off-by-one and is superseded; older project sound files with element
  block type `0x89` instead use eight 141-byte (`0x8D`) blocks with wave u16 at `0x1E8 + 0x8D*k`. See `10-Y3S-spec.md` §6 for the
  corrected geometry, full block map, and mapped AEG/PEG/FEG offsets [STATIC]/[PRESET/CORPUS].

## 7. Waveform table

**Confirmed.** Fixed-size 64-byte records, same layout as `waveform0.bin` inside a `.Y3S` file.

- Wave DB header: ROM `0x20411568` (file offset `0x3D1568`) [STATIC]:
  - `+0x00 = 0x10` — offset-table base
  - `+0x04 = 0x1FB4` — directory offset
  - `+0x08 = 0x175BC` — records offset
  - `+0x0C = 0x14DBFC` — records-end offset
- Offset table: ROM `0x20411578` (entry 1 at `0x2041157C`), **2025 × u32** including entry 0; wave N's directory entry =
  `0x2041351C + table[N−1]`. Accessor `0x20290AD0`, table count `0x7E9` [STATIC].
- Directory: ROM `0x2041351C`; entries are `u32 header = count | high_u16 << 16`, followed by `count` record ids (ids are consecutive).
- Records: ROM `0x20428B24` (file offset `0x3E8B24`), **19,865 records × 64 bytes** (`ids 0..19864`), ending at `0x2055F164`.
  Accessor `0x20290B04`. Earlier notes started at `0x3E8B20` and counted 2,031; the four bytes at `0x20428B20` are the last directory id,
  not the first record [STATIC].
- Auxiliary tables: directory header high-u16 selects a **512-byte pitch/lookup table** at
  `0x2055F164 + (high_u16 − 1) * 512` (`high_u16` is `1..10` for 18 waves, 0 for the rest). These are **not PCM**. Accessor
  `0x20290B1C` [STATIC].
- Indexing: **1-indexed**, consistent with the preset table; entry 0 is an internal looped-noise wave.
- Record fields are the same as `.Y3S` waveform records; see `10-Y3S-spec.md` §4 for the full parser-verified map:
  - `+0x24` u32 sample rate (44100 Hz in every record checked) [STATIC]/[FILES]
  - `+0x2C` u32 loop start in 16-sample blocks [STATIC]
  - `+0x30` u32 playback/loop end index (`>> 4` and `& 0xF` split) [STATIC]
  - `+0x34` u32 factory page-oriented lookup key, adjusted by parser arithmetic (used when `+0x13 == 0`) [STATIC]
  - `+0x38` / `+0x3C` are `FFFFFFFF` in factory records; `+0x3C` is not read by the standard parser [STATIC]
- **Factory lookup key transformation [STATIC]:** parser `0x202DCB74` builds a `0x3C`-byte descriptor. For factory records
  (`+0x13 == 0`, `+0x0D == 2`), with `S = u32@+0x28`, `E = u32@+0x30`, `page = cache_manager[0]` (expected `0x800` samples),
  `rem = S % page`, `aligned = S − rem`:
  - `desc+0x0C` lookup key = `u32@+0x34 + aligned/page` (**correction:** earlier `((E−aligned)>>11)` was wrong)
  - `desc+0x10` = `rem`; `desc+0x14` = `u32@+0x2C − (aligned >> 4)`; `desc+0x18` = `(E − aligned) >> 4`;
    `desc+0x2C` = `(E − aligned) & 0xF`
  - source selector `desc+0x08` = `1` for factory, `2` for user when `+0x0D == 2`, else `0`.
  For normal records `S = 0`, so the key reduces to `+0x34`.
- **Runtime cache/storage path [STATIC]:** `0x20079C68` calls `0x2028F938(manager, voice, channel, source, key, offset)`. The cache
  at `0x113D0268` (global context `0x113C59D8 + 0xA890`) keys entries by `(source, page key, intra-page offset)`. On a miss it calls
  `0x2027EA58` → `0x2027E9D8` → service method `0x202957A4` → lower-device vtable slot `+0x24` = **`0x2029D288`** (device object
  vptr `0x103540F0`/ROM `0x203E44F0`; `0x2029D288` is a method, not a vtable base). It tests/writes registers `0x78..0x7B` of the
  storage controller through lower methods `+0x74/+0x68/+0x6C/+0x78`. Low thunks resolve via the low-address alias window:
  `0x203C64B4 → 0x20060400` write16, `0x203C6700 → 0x2006043C` read16, `0x203C65C8 → 0x20060508` status/read32, `0x203C6450 →
  0x200806DC` RPC wrapper. Controller config at ROM `0x2059AA68` (file `0x55AA68`) is copied to RAM `0x1134345C`, yielding MMIO
  base `0x80500000` and status window `0x8056xxxx` (same controller window as Installer `0x8056A0xx`). The image contains an
  NDD/storage stack (`ndd_wvctrl_ndf.cpp`, NDD allocator tables); physical mapping from `+0x34`/logical page keys to flash
  partitions remains runtime-initialized/unresolved (`11-content-catalog-and-app.md` §6).
- Records contain **no embedded name strings** — wave names (e.g. "Soprano Sax1") exist only in Yamaha's external documentation/app,
  not in firmware. Looked for and ruled out.
- Each 64-byte record is metadata only — it does **not** contain the raw PCM. Static analysis shows factory records resolve through the
  page-key/cache/block-storage path above; the factory PCM is not stored in the Program image, and local stock artifacts contain no
  factory PCM container (see `10-Y3S-spec.md` §9 and `08-open-questions.md`).

Static extraction artifacts from the Program image (record metadata only) were generated during this research pass; they are not
committed here because they are derived from copyrighted firmware.
