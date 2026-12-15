# Yamaha SEQTRAK `.Y3S` content packages: format notes

Reverse-engineered from device-made and third-party `.Y3S` files plus the SEQTRAK 2.00.2 firmware image. This is
not an official spec. Everything is little-endian. Offsets are hexadecimal unless noted.

**Confidence tags used throughout**

| Tag | Meaning |
| --- | --- |
| **[HW]** | Confirmed on a real SEQTRAK by importing a patch and listening. |
| **[FILES]** | Seen consistently in several device-made files, not tested by changing it. |
| **[STATIC]** | Directly read from the SEQTRAK 2.00.2 Program image as ARM code/data; not tested on hardware. |
| **[STATIC-INFERRED]** | Follows from the static code but not independently verified on hardware. |
| **[INFERRED]** | Follows from the above or from the Yamaha docs, but not tested. |
| **[UNKNOWN]** | Present in the data; meaning not understood. |

---

## 1. Making a user waveform that loops (start here)

A `.Y3S` carries each user waveform as a `waveformN.bin` (a list of 64-byte *keybank records*) plus one raw
`sampleK.bin` of audio per keybank. **The loop lives in the record, not in the audio file.**

### The loop fields **[HW]**

All offsets are inside one 64-byte record (see section 4 for the full layout).

| Record offset | Size | One-shot (no loop) | Looping | Notes |
| --- | --- | --- | --- | --- |
| `+0x0F` | u8 | `01` | **`00`** | Loop switch: 1 = one-shot, 0 = loop. |
| `+0x2C` | u32 | `0` | **loop start ÷ 16** | Loop start in **16-sample blocks**. The loop runs from there to the end of the data. |
| `+0x30` | u32 | `n − 1` | `n − 1` | Index of the last sample. |
| `+0x3C` | u32 | `n` | `n` | Sample count. |
| `+0x34` | u32 | `0` | `0` | Variants that put a loop start here (B, D, and the third-party flight patch) did not give the working loop. Leave at 0. |

`n` is the number of 16-bit samples in `sampleK.bin` (that file's size in bytes ÷ 2).

To loop a sample from `T` seconds at sample rate `R`: `start = round(T × R)`, floor it to a multiple of 16, and write
`start ÷ 16` at `+0x2C`. Set `+0x0F` to `00`. Nothing else changes.

### Worked example **[HW]**

A one-shot gamelan hit (`n = 67136`, 44.1 kHz) with its record bytes from `+0x28`:

```
+0x28  00 00 00 00            (always 0 in user records)
+0x2C  00 00 00 00            loop start / 16  = 0
+0x30  3F 06 01 00            n - 1  = 67135
+0x34  00 00 00 00
+0x38  AC 4E 00 00            device-written value, see section 11
+0x3C  40 06 01 00            n      = 67136
```

and `+0x0F` = `01`. Looping it from 0.5 s: `0.5 × 44100 = 22050`, floored to 22048, `22048 ÷ 16 = 1378 = 0x562`.
Change `+0x0F` to `00` and `+0x2C` to `62 05 00 00`. Nothing else is touched. This patch looped when held on the device.

### Rules and gotchas

* **Loop start has 16-sample granularity [HW].** Any start that is not a multiple of 16 has to be floored (or rounded) first.
* **Loop end is stored in `+0x30` [STATIC-INFERRED].** The Program-image parser and voice-setup code derive the playback/loop end from `+0x30` and never read `+0x3C` (section 4 and section 10). Shortening `+0x30` should end the loop earlier; changing only `+0x3C` should have no playback effect. The device test has not yet been reported.
* **The audio file is raw PCM, not a WAV [HW].** A WAV `smpl` chunk is ignored. A third-party patch (`flight_edit01`) stored whole
  `.wav` files (header included) as the sample data. The device played the 112-byte header as audio and never saw its
  `smpl` loop. Strip the header before packaging.
* **One switch per keybank.** A stereo waveform has two records; set the flag and loop start identically in both.
* **Envelope still applies.** A loop only helps if the sound's amplitude envelope sustains (see section 6). A percussive
  envelope decays to silence regardless of the loop.

### Test log behind the table above

Four variants of one patch were built that differ only in record bytes (audio untouched), so any data-dependent field stays valid:

| Variant | `+0x0F` | `+0x2C` | `+0x34` | Result |
| --- | --- | --- | --- | --- |
| A | 0 | 0 | 0 | not the one reported as correct |
| B | 0 | 0 | 22050 | not the one reported as correct |
| **C** | **0** | **1378** | **0** | **loops [HW]: reported as the correct one** |
| D | 0 | 1378 | 22050 | not the one reported as correct |

Not yet reported: whether shortening `+0x30` (and/or `+0x3C`) changes where the loop ends (tests E and F).

---

## 2. Package layout

A `.Y3S` is an ordinary **zip** (deflate) containing **exactly one folder**. The folder name is the Sound's UUID.

```
3f7c3882-014b-9280-003a-748411073739/       <- Sound UUID
    sound.bin          1792 bytes            the Sound (section 6)
    sound.xml                                metadata (section 7)
    waveform0.bin      4 + 64 x keybanks     keybank records (section 4)
    waveform0.xml                            metadata
    sample0.bin        2 x n bytes           raw 16-bit PCM, one file per keybank (section 5)
    sample0.xml                              links the sample to its waveform + keybank
    (sample1.bin/.xml ... for a second keybank, i.e. the right channel of a stereo waveform)
```

* A Sound that uses only **factory** waves has no waveform or sample files at all: just `sound.bin` and `sound.xml` **[HW]**
  (example: a Soprano Sax edit that references factory wave 395).
* Entries in all three files seen are in alphabetical order (deflate-compressed). Whether the device cares is unknown.
* Importing the same UUIDs twice caused no collisions in practice, and numbers are reassigned on import (section 8).

---

## 3. `waveformN.bin`

```
+0x00  u32   keybank count (1 = mono, 2 = stereo)
+0x04  64-byte record x count
```

Total size is `4 + 64 × count` bytes (68 for mono, 132 for stereo) **[FILES]**.

---

## 4. The 64-byte keybank record

This is the same record layout the firmware keeps for its factory waves (section 9). Offsets are from the start of the
record (i.e. file offset `4 + 64k + offset`).

| Offset | Size | Field | Value in user records | Tag |
| --- | --- | --- | --- | --- |
| `+0x00` | u8 | key range low | `00` | [FILES] / used by parser [STATIC] |
| `+0x01` | u8 | key range high | `7F` | [FILES] / used by parser [STATIC] |
| `+0x02` | u8 | velocity range low | `01` | [FILES] / used by parser [STATIC] |
| `+0x03` | u8 | velocity range high | `7F` | [FILES] / used by parser [STATIC] |
| `+0x04` | u8 | read and bit-inverted into zone field; semantics unresolved | `FF` | [STATIC] / [UNKNOWN] |
| `+0x05` | u8 | split into bit 7 and 7-bit field; semantics unresolved | `40` / `00` | [STATIC] / [UNKNOWN] |
| `+0x06` | u8 | not read by the standard parser | | [STATIC] |
| `+0x07` | u8 | stored as a boolean (`!= 0`) | | [STATIC] |
| `+0x08` | u8 | root key (MIDI note) | `3C` (60) | [FILES] factory single-cycle waves: pitch matches this byte |
| `+0x09` | u8 | tuning offset relative to `0x40`; combined into root-note calculation | `40` | [STATIC] / [FILES] |
| `+0x0A` | u8 | fine/tuning value; stored as `value << 1` | `40` | [STATIC] |
| `+0x0B` | u8 | channels: 1 = mono, 2 = stereo | `01` / `02` | [FILES] (differs between mono and stereo patches) [STATIC] |
| `+0x0C` | u8 | passed to descriptor/voice and driver callback as a stack argument; meaning unresolved | `00` | [STATIC] / [UNKNOWN] |
| `+0x0D` | u8 | format/mode selector; value `2` selects the sample-manager/loop path | `02` | [STATIC] |
| `+0x0E` | u8 | format/loop-mode selector; normal user/factory records use `05`; values `2..6` select parser branches | `05` | [STATIC] |
| `+0x0F` | u8 | **loop switch** (1 = one-shot, 0 = loop) | `01` | **[HW]** / [STATIC] |
| `+0x10` | u8 | descriptor/zone/voice field; semantics unresolved | `00` | [STATIC] / [UNKNOWN] |
| `+0x11` | u8 | only read in the alternate `+0x0E == 4` branch | `00` | [STATIC] |
| `+0x12` | u8 | descriptor/zone/voice field; low byte of value passed to driver callback | `00` | [STATIC] / [UNKNOWN] |
| `+0x13` | u8 | **data-source selector:** `0` = factory, `1` = user | `01` | [STATIC] |
| `+0x14` (u16) | 2 B | descriptor/zone/voice field in standard `+0x0E == 5/6` records; semantics unresolved | `00 00` | [STATIC] / [UNKNOWN] |
| `+0x16`–`+0x21` | 6×u16 | only read in alternate `+0x0E == 4` branch | `00 00 FF FF` | [STATIC] / [UNKNOWN] |
| `+0x22`–`+0x23` | 2 B | never read in the standard path | | [STATIC] |
| `+0x24` | u32 | sample rate in Hz | `44100` | [HW] 44.1 kHz; other rates untested on device; rate table [STATIC] |
| `+0x28` | u32 | sample start offset: low nibble → descriptor, upper bits `>> 4` added to sample base | `0` | [STATIC] / [FILES] |
| `+0x2C` | u32 | **loop start, in 16-sample blocks** | `0` | **[HW]** / [STATIC] |
| `+0x30` | u32 | **playback/loop end index** (split into `>> 4` and `& 0xF`); effectively last sample `n − 1` | | [FILES] / [STATIC] |
| `+0x34` | u32 | **factory sample offset/key**, used only when `+0x13 == 0` | `0` in user records | [STATIC] |
| `+0x38` | u32 | **user sample/content lookup handle** (only low 16 bits used via `uxth`), used only when `+0x13 == 1` | differs per channel | [STATIC] (section 11) |
| `+0x3C` | u32 | sample-count metadata; **not read** by the Program-image parser/voice setup | | [FILES] / [STATIC] |

**Stereo [FILES]:** two records, identical except `+0x38`. Left channel is keybank 0 (`sample0.bin`) and right is keybank 1.
Both carry the same key and velocity ranges and `+0x0B = 02`.

**Relation of `+0x30` / `+0x3C` to the file [FILES]:** in a patch that stored a whole `.wav` file as its sample, `+0x30` was
`file size ÷ 2 − 1`, so the fields come from the byte length of the sample file, not from the audio's own length.

### Playback path and loop/end semantics [STATIC]

The Program-image wave parser is `0x202DCDD8` → `0x202DCB74`, with later voice setup in `0x20079904` and commit in `0x200681C8`.
Those routines show:

- **Loop start** comes from `record+0x2C` (`descriptor+0x14` → `voice+0xD0`, passed to driver callback `[driver+0x218]`).
- **Playback/loop end** comes from `record+0x30`, split into `>> 4` and `& 0xF` (`descriptor+0x18` / `+0x2C` → `voice+0xD4` / `+0xD9`,
  passed to driver callback `[driver+0x214]`).
- **`record+0x3C` is never loaded or tested** by the parser or standard voice setup.
- Therefore **shortening `+0x30` should shorten playback/loop end; changing only `+0x3C` should have no playback effect**
  **[STATIC-INFERRED]**. Audible confirmation is still pending.
- For **user records** (`+0x13 == 1`), `record+0x38` is truncated to 16 bits and passed through `0x202DCB2C` → `0x2027F890`
  into a runtime content/storage lookup; `+0x34` is ignored. It is therefore a **content/sample handle, not a PCM checksum**.
- For **factory records** (`+0x13 == 0`), the parser builds a `0x3C`-byte descriptor. With `S = u32@+0x28`, `E = u32@+0x30`,
  `aligned = S & ~0x7FF` (and `+0x0D == 2`):
  - `desc+0x0C` lookup key = `u32@+0x34 + ((E − aligned) >> 11)`;
  - `desc+0x10 = S & 0x7FF`, `desc+0x14 = u32@+0x2C − (aligned >> 4)`, `desc+0x18 = (E − aligned) >> 4`;
  - source selector `desc+0x08 = 1` for factory, `2` for user with `+0x0D == 2`, otherwise `0`.
  For normal records `S = 0`, so the key reduces to `+0x34`. `0x20079C68` passes `(source, key, offset)` to sample-cache manager
  `0x2028F938`; its cache at `0x113D0268` (context `0x113C59D8 + 0xA890`) calls `0x2027EA58` on a miss, which reaches
  `0x2027E9D8` → `0x202957A4` → base-device vtable `0x2029D288` (registers `0x78..0x7B` via unresolved low thunks). The storage
  stack looks NDD/block-device-like; no static mapping from `+0x34` to a physical device offset exists, and PCM is not present in
  the Program image (section 9).
- Recognised sample rates in the static table at ROM `0x2060F98C`: `44100, 22050, 11025, 5513, 5512, 48000, 24000, 12000,
  6000, 32000, 16000, 8000, 4000`.

### Catalog-corpus note [FILES]

In the 6,383 catalog sound packages of the local research corpus that contain sample data, every `waveform0.bin` had two records, both
`channels=2`, `rate=44100`, `loop_switch=1`, and `loop_start=0`. Also, **6,254 of the 6,383 packages stored `+0x30 = 26463`
and `+0x3C = 26464` even when the actual `sample*.bin` length was different**; their XML `<DataSize>` and file bytes carry the
real length. Do not use `+0x3C` in catalog packages to derive sample length. See `11-content-catalog-and-app.md`.

---

## 5. `sampleK.bin`

* Signed 16-bit little-endian PCM, **mono, no header** [HW]. `n = DataSize ÷ 2`.
* The sample rate is not in the file; it comes from the record (`+0x24`).
* Largest sample file seen: 573,520 bytes (about 6.5 s at 44.1 kHz; it included a 112-byte WAV header). Maximum length is unknown.
* One file per keybank. `K` counts keybanks across the whole package (see section 8 for several waveforms).
* `sampleK.xml` binds the file to its waveform:

```xml
<?xml version="1.0" encoding="UTF-8"?>
<SampleData>
  <WaveformNumber>8687</WaveformNumber>     <!-- ContentNumber of its waveform -->
  <KeybankNumber>0</KeybankNumber>          <!-- index of the record in waveformN.bin -->
  <DataSize>134272</DataSize>               <!-- byte length of the .bin = 2 x n -->
</SampleData>
```

---

## 6. `sound.bin` (1792 bytes)

| Range | Contents | Tag |
| --- | --- | --- |
| `+0x00`–`+0x07` | `00 00 00 00 00 00 01 51` in every file seen | [UNKNOWN] |
| `+0x08`–`+0x27` | **Name**: four 8-byte groups, each `00` followed by 7 ASCII characters, zero-padded | [FILES] 22 characters seen working |
| `+0x28`–`+0x15B` | Common/part parameters (effects, controllers, etc.) | [UNKNOWN] not decoded |
| `+0x15C`–`+0x5D3` | **Eight element blocks**, 143 bytes (`0x8F`) each, starting at `0x15C` (current layout) | [STATIC] see below |
| `+0x5D4`–`+0x6FF` | Tail / unused bytes; observed mostly `00`/`FF` depending on the preset | [FILES] |

Name example: `gamelan midhigh_edit01` is stored as `00 "gamelan"  00 " midhig"  00 "h_edit0"  00 "1"`.

### Element blocks

**Correction from static analysis of all 2,032 firmware presets and the app `sound.bin` [STATIC]:** the current element geometry is
**eight blocks of 143 bytes (`0x8F`)**, not seven blocks of 141 bytes. Element *k* (`k = 0..7`) starts at:

```
block_base(k) = 0x15C + 0x8F * k
```

The block bytes follow the SysEx `41 ep xx` address order for most fields, with 2-byte level fields compressed to one byte
and some reserved fields omitted/reordered. The earlier pattern observations (`40 00 40 40 00 00 7F 01 7F` at `+0x0B..+0x13`
and the envelope-velocity/key-follow sequence) still hold, but at the 143-byte stride.

**Older/alternate layouts [FILES]:** expansion project archives show three variants (see section 13):

* **Older compact 141-byte layout:** eight blocks of `0x8D` (`141`) bytes starting at `0x15D` (data through `0x5C4`, long `FF`
  starts at `0x5C5`). The wave u16 sits at `0x1E8 + 0x8D * k` (equivalently `block_base(k) + 0x8B`); unused element value is
  `0x0000` rather than `0x0001`. 146 project sound files use this variant. The earlier notes' `0x1E8 + 141*k` wave position
  was correct for this older layout; the mistake was describing it as seven blocks and using the wrong block base.
* **Short/alternate layout:** data ends around `0x1E3` then `0xFF`; no recognizable eight-element wave table. 26 project sound
  files use it (23 match catalog type-3 DX packages, 2 unmatched, 1 type-2); likely a DX/FM voice representation **[INFERRED]**.

**The wave field [FILES] / [STATIC]:** in the current 143-byte layout it is a **u16 at `block_base(k) + 0x8C`**, i.e.
`0x1E8 + 0x8F * k`. In the older 141-byte layout it is at `0x1E8 + 0x8D * k`.

| Value | Meaning |
| --- | --- |
| `01 00` | element unused |
| factory wave number, e.g. `8B 01` = 395 | preset waveform (Wave List number) |
| **`ContentNumber − 8192`** of a package waveform, e.g. 8687 − 8192 = 495 = `EF 01` | user waveform shipped in this package |

* **An element is "on" only through this field [FILES].** In every device-made file, the only bytes that differ between a used
  and an unused element are those two bytes. All other element parameters (note range 0–127, velocity 1–127, level,
  envelope) are identical defaults. So "several samples at once from any note" = fill the first *N* blocks with *N* wave numbers.
* How the stored u16 maps onto the SysEx fields Element Assign / Wave Select / Wave Number MSB/LSB is **not understood**: the u16 shares
  its high byte with what the SysEx table calls Element Assign.
* Factory and user references are **indistinguishable by bytes** (no flag in the block). The importer resolves them by
  context (section 8).

### Envelope [STATIC]

The amplitude, pitch, and filter envelopes are stored inside each element block. Offsets below are relative to `block_base(k)`
for the current **143-byte layout**; for element 0 add `0x15C`. The relative offsets have not been independently re-verified
for the older 141-byte layout.

**AEG (amp envelope):**

| Block offset | Absolute (element 0) | SysEx source | Field |
| --- | --- | --- | --- |
| `+0x21` | `0x17D` | `41 ep 33` | AEG Attack Time |
| `+0x22` | `0x17E` | `41 ep 34` | AEG Decay 1 Time |
| `+0x23` | `0x17F` | `41 ep 35` | AEG Decay 2 Time |
| `+0x24` | `0x180` | `41 ep 36` | Half Damper Time |
| `+0x25` | `0x181` | `41 ep 37` | AEG Release Time |
| `+0x26` | `0x182` | `41 ep 38` | AEG Init Level |
| `+0x27` | `0x183` | `41 ep 39` | AEG Attack Level |
| `+0x28` | `0x184` | `41 ep 3A` | AEG Decay 1 Level |
| `+0x29` | `0x185` | `41 ep 3B` | AEG Decay 2 Level |
| `+0x2A` | `0x186` | `41 ep 3D` | AEG Time Velocity Segment |
| `+0x2B` | `0x187` | `41 ep 3E` | AEG Time Velocity Sensitivity |
| `+0x2C` | `0x188` | `41 ep 3F` | AEG Time Key Follow Sensitivity |
| `+0x2D` | `0x189` | `41 ep 40` | AEG Time Key Follow Center Note |
| `+0x2E` | `0x18A` | `41 ep 4E` | AEG Time Key Follow Sensitivity Release Adjustment |

**PEG (pitch envelope):**

| Block offset | SysEx source | Field |
| --- | --- | --- |
| `+0x3F` | `41 ep 57` | PEG Hold Time |
| `+0x40` | `41 ep 58` | PEG Attack Time |
| `+0x41` | `41 ep 59` | PEG Decay 1 Time |
| `+0x42` | `41 ep 5A` | PEG Decay 2 Time |
| `+0x43` | `41 ep 5B` | PEG Release Time |
| `+0x44` | `41 ep 5C/5D` | PEG Hold Level (compressed to 1 byte) |
| `+0x45` | `41 ep 5E/5F` | PEG Attack Level |
| `+0x46` | `41 ep 60/61` | PEG Decay 1 Level |
| `+0x47` | `41 ep 62/63` | PEG Decay 2 Level |
| `+0x48` | `41 ep 64/65` | PEG Release Level |
| `+0x49` | `41 ep 66` | PEG Depth |
| `+0x4A` | `41 ep 67` | PEG Time Velocity Segment |
| `+0x4B` | `41 ep 68` | PEG Time Velocity Sensitivity |
| `+0x4C` | `41 ep 69` | PEG Depth Velocity Sensitivity |
| `+0x4D` | `41 ep 6A` | PEG Depth Velocity Sensitivity Curve |
| `+0x4E` | `41 ep 6B` | PEG Time Key Follow Sensitivity |
| `+0x4F` | `41 ep 6C` | PEG Time Key Follow Center Note |

**FEG (filter envelope; `42 ep` block begins at `+0x50`):**

| Block offset | SysEx source | Field |
| --- | --- | --- |
| `+0x58` | `42 ep 0E` | FEG Hold Time 0 |
| `+0x59` | `42 ep 0F` | FEG Attack Time 0 |
| `+0x5A` | `42 ep 10` | FEG Decay 1 Time 0 |
| `+0x5B` | `42 ep 11` | FEG Decay 2 Time 0 |
| `+0x5C` | `42 ep 12` | FEG Release Time 0 |
| `+0x5D` | `42 ep 13..14` | FEG Hold Level (1 byte) |
| `+0x5E` | `42 ep 15..16` | FEG Attack Level (1 byte) |
| `+0x5F` | `42 ep 17..18` | FEG Decay 1 Level (1 byte) |
| `+0x60` | `42 ep 19..1A` | FEG Decay 2 Level (1 byte) |
| `+0x61` | `42 ep 1B..1C` | FEG Release Level (1 byte) |
| `+0x62` | `42 ep 1D` | FEG Depth |
| `+0x63` | `42 ep 1E` | FEG Time Velocity Segment |
| `+0x64` | `42 ep 1F` | FEG Time Velocity Sensitivity |
| `+0x65` | `42 ep 20` | FEG Depth Velocity Sensitivity |
| `+0x66` | `42 ep 21` | FEG Depth Velocity Sensitivity Curve |
| `+0x67` | `42 ep 22` | FEG Time Key Follow Sensitivity |
| `+0x68` | `42 ep 23` | FEG Time Key Follow Center Note |

Verified against default-like element blocks: `+0x58..+0x68` reads `00 00 40 40 50 80 FF FF FF 80 68 04 40 40 02 40 18`,
matching the documented 42 ep FEG defaults. AEG levels appear to be stored directly as `0x00..0x7F`; PEG/FEG levels are
compressed to one byte with `0x80` as a centre/zero and `0xFF` as an upper extreme. The exact signed scaling of those
multi-byte level fields is still **[STATIC-INFERRED]**, not fully decoded.

---

## 7. XML files

All use `<Tag1>`/`<Tag2>` as free-text tags. `sound.xml` carries a UTF-8 BOM and `encoding="utf-8"`; the other two have no BOM
and `encoding="UTF-8"`.

```xml
<!-- sound.xml -->
<SoundData>
  <ContentNumber>4264</ContentNumber>
  <UUID>3f7c3882-014b-9280-003a-748411073739</UUID>   <!-- = the zip folder name -->
  <Order>53</Order>
  <Tag1 /> <Tag2 />
  <Commercial>false</Commercial>
  <Favorite>true</Favorite>
</SoundData>

<!-- waveform0.xml -->
<WaveformData>
  <ContentNumber>8687</ContentNumber>                  <!-- user waves are >= 8192 -->
  <UUID>40fe4b14-8e71-496e-ad90-033b0742291d</UUID>
  <Order>43</Order>
  <Tag1/> <Tag2/>
  <MainCategory>3</MainCategory>                       <!-- Wave List category indices; mapping not recorded here -->
  <SubCategory>10</SubCategory>
  <Commercial>true</Commercial>
</WaveformData>
```

Values seen: sound ContentNumbers 4248, 4263, 4264; waveform ContentNumbers 8687, 8721. Sound UUIDs share a `3f7c3882-` prefix;
waveform UUIDs look like random v4 UUIDs.

---

## 8. Numbering and import behaviour

* The wave reference inside `sound.bin` equals the waveform's `ContentNumber − 8192`. Both numbers have to agree inside the package
  (gamelan: 8687 / 495; flight: 8721 / 529) **[FILES]**.
* The device (or the app) assigns its own numbers on import: patches with identical UUIDs and clashing content numbers imported
  without collisions **[HW]**. seqtrak-docs notes a "SendingProjectPreprocessor" that rewrites content numbers inside binaries
  to match the target's inventory; it fits the behaviour but is not verified here.
* The samples belonging to a waveform are found through `sampleK.xml` (`WaveformNumber` + `KeybankNumber`).

### Several waveforms in one Sound **[INFERRED, untested]**

Nothing in the files seen shows more than one waveform. The consistent extension is:

* `waveform0.bin`, `waveform1.bin`, … each with its own `ContentNumber` (consecutive numbers work as a guess);
* sample files numbered with one running counter over all keybanks (`sample0`, `sample1`, …) in waveform order, each with its
  `WaveformNumber`/`KeybankNumber` in its XML;
* element *k* wave field = `ContentNumber_k − 8192`; the remaining elements `01 00`.

If an import fails, the sample-file naming is the first thing to check.

---

## 9. Relation to the factory wave table (firmware)

The record in section 4 is the firmware's own record. In the decompressed 2.00.2 Program image (load address `0x20040000`,
file offset = address − `0x20040000`):

| Item | Address / file offset | Notes |
| --- | --- | --- |
| Wave DB header | ROM `0x20411568` / file `0x3D1568` | Header fields: `+0x00=0x10` offset-table base, `+0x04=0x1FB4` dir offset, `+0x08=0x175BC` records offset, `+0x0C=0x14DBFC` records-end offset [STATIC] |
| Offset table | ROM `0x20411578` (entry 1 at `0x2041157C`) | **2025 × u32** including entry 0; wave N's directory entry = `0x2041351C + table[N−1]`; accessor `0x20290AD0`, count `0x7E9` [STATIC] |
| Directory | `0x2041351C` | entries `u32 header = count \| flag << 16`, followed by `count` record ids (ids are consecutive) |
| Records | `0x20428B24` | **19,865** records × 64 bytes, ids `0..19864`, ending at `0x2055F164` (the last directory id sits in the four bytes at `0x20428B20`, just before the first record); accessor `0x20290B04` [STATIC] |
| Auxiliary lookup tables | `0x2055F164 + (hi − 1) * 512` | Selected by directory header high-u16 (`hi` in `1..10` for 18 waves, 0 for the rest); **512-byte pitch/lookup tables, not PCM**; accessor `0x20290B1C` [STATIC] |

Static session-5 findings added to the earlier layout work:

* Wave DB registration accessor: `0x202909F8` registers the DB from header pointer `0x10381168` (`0x20411568` ROM), called from
  `0x20235A8C` via thunk `0x2027DDB0`. Record selection uses `0x20290C0C` and `0x2029143C`; zone decode wrapper `0x20290B44`.
* Wave N = directory entry N, with entry 0 an internal looped-noise wave; Wave List names from seqtrak-docs `waves.csv`. Validated
  against hardware End Points of seven factory sampler waves and by stereo/mono name pairing across the whole list.
* A waveform is **multi-zone**: its entry lists many records (key/velocity ranges); stereo waves have twice as many.
* The firmware record uses the same fields as user records but fills them differently:
  * `+0x2C` = `w12` (16-sample blocks). `16 × w12` equals the hardware End Point + 1 for 5 of 7 factory sampler waves. Static parsing
    confirms this is the loop start; the same reading holds for factory waves.
  * `+0x30` is always `16m − 1` and is the playback/loop end field fed to the driver callback (§4). `+0x34` is the opaque factory
    sample key/offset (passed to the runtime sample loader when `+0x13 == 0`), not a loop position. `+0x38` and `+0x3C` are `FFFFFFFF`;
    `+0x3C` is not read by the standard parser.
  * One-shot-looking factory records have `+0x30 + 1 − 16·(+0x2C) = 16`; real loops have at least 80 (the documented minimum Loop Length).
    Single-cycle waveforms (`Saw Square`, `Digi 01`…) have `+0x2C = 0` and a length that is exactly one cycle at the root key.
  * The byte at `+0x0F` is 1 on 99.7% of the records that look one-shot, but a drum (wave 765, Timbale 1) reads 0, so it is not
    a clean "loop off" switch for factory waves.
  * One factory decode is **disputed**: the Sax 1 zone for note 69 decodes to a loop of just 80 samples, which does not match what
    is heard. Factory loop *ends* are therefore not established from audible checks.
* **Factory PCM is not in the local artifacts [STATIC]:** no dense PCM region exists in the Program image (sections 6/7 are sparse
  `8Z33 FactorySet` metadata/parameter images with longest non-`FF` runs ~`0xF15` bytes; sections 3–5 are a 64 KB `DSPX09` blob);
  the app/plugin resources contain only user/demo waveform assets. The runtime path transforms `+0x34` into a page-oriented key
  `+0x34 + ((+0x30 − aligned(+0x28)) >> 11)` and passes it through cache `0x2028F938` → `0x2027EA58` → `0x202957A4` → storage/block
  device service `0x2029D288`; terminal low-level target thunks and runtime-populated RAM structures are not resolvable from the
  image. The 512-byte auxiliary tables are pitch lookup data, not PCM. User waves are raw 16-bit PCM.
* **Updater `Wave` section:** the updater container format supports a separate 128-byte-header `"Wave"` section (name at `+0x00`,
  payload length at `+0x7C`, type-4 Wave handler `0x10002164`, init `0x100022C4`; native updater plugin masks `Boot=1`, `Program=2`,
  `Wave=4` and managed update passes mask `6` = Program|Wave). The local stock `.PGM` contains only `Installer` and `Program`, so no
  Wave payload is available locally; a missing Wave section is normally skipped, not an error. See `06-flashing-pipeline.md` §10a.
  Extracting factory PCM locally would require a complete package that actually includes a Wave section or a device flash dump /
  dynamic storage trace.

---

## 10. Open questions

1. **Loop end:** static code shows the playback end comes from `+0x30` and `+0x3C` is never read (§4). Audible confirmation of shortening
   `+0x30` (tests E and F) is still pending.
2. **`+0x38`:** resolved as a **user content/sample lookup handle**, not a checksum (§4, §11). What remains open is the exact generator /
   storage table on the importer side, and whether an arbitrary/incorrect handle is rejected on import.
3. **Several waveforms** in one Sound: sample file naming and the corrected **eight element blocks** (§6). The old 141-byte/7-element
   model was wrong; 141-byte blocks do exist as an **older eight-block variant**. Whether the importer accepts multiple local waveform
   files in one Sound is still untested (project sounds show multiple active elements, mostly factory refs, but no sound in the
   project corpus references more than one bundled local waveform).
4. **Envelope bytes:** AEG/PEG/FEG offsets are mapped for the current 143-byte layout (§6, [STATIC]); exact signed scaling of
   compressed PEG/FEG levels remains inferred, and relative offsets for the older 141-byte layout need separate verification.
5. **Semantics of remaining keybank fields:** `+0x04`, `+0x05`, `+0x07`, `+0x0C`, `+0x10`, `+0x11`, `+0x12`, `+0x14`, `+0x22/+0x23`, and the
   alternate `+0x0E == 4` branch fields are read but not yet semantically named.
6. **Limits:** maximum sample length, accepted sample rates beyond 44.1 kHz, maximum samples per package. The static rate table lists
   accepted rate values (`44100, 22050, 11025, 5513, 5512, 48000, 24000, 12000, 6000, 32000, 16000, 8000, 4000`), but device behavior
   for non-44.1 kHz data is untested.
7. **Stored element head:** how the wave u16 relates to Element Assign / Wave Select / Wave Number remains unresolved.
8. **Import/storage layer:** Y3S/XML/ZIP import and the assignment of `+0x38` / `+0x2C` / `+0x30` are not in the Program image; they live
   in the app/device storage layer.
9. **`.Y3P` project format (§13):** meaning of the post-name header region (`0x04..0x5F` in older serializers), fixed project settings
   block `0x60..0xD67` (tempo at `0x69` is inferred), and the arrangement/pattern region `0x4E00..0x10D000` are undecoded.
10. **Project sound-layout variants:** cause of old 141-byte vs current 143-byte element-block variants and the `project.bin` slot
    repacking; exact element-slot semantics; DX/FM short-record format (~`0x1E3` bytes).
11. **Project external references:** some project XMLs reference sound/element ContentNumbers not present in the archive (likely
    factory/external installed content); resolution rules are unknown.
12. **Minimal project generation:** whether hardware accepts a template-preserved project with edited name/tempo/slots, and whether
    a valid pattern/arrangement region is required.

---

## 11. About `+0x38`

In the gamelan record it is `0x4EAC` (20140); in the two channels of a stereo patch it was 36072 and 53005 for audio that differs by about one least-significant
bit between channels, so it was never a smooth statistic. Candidates ruled out on the raw 16-bit PCM: sum of int16 or bytes mod 65536, XOR of
16-bit words, CRC-16 (CCITT, ARC/ANSI, Kermit and similar variants, with common init/xor values), CRC-32 low/high half, Adler-32 low/high half,
peak, RMS, mean magnitude, sum of squares. Static analysis explains why: for user records (`+0x13 == 1`), the **low 16 bits are a
content/sample lookup handle** passed to `0x202DCB2C` → `0x2027F890`; the high 16 bits are discarded. Generation of that handle was not
found in the Program image. In firmware records `+0x38` is `FFFFFFFF`.

---

## 12. Sources and files examined

* **Third-party patch:** `flight_edit01.Y3S`: stereo, whole WAV files stored as sample data, with a hand-added loop that the device did not honour.
* **Device-made:** `gamelan_midhigh_edit01.Y3S` (mono one-shot, clean record) and `Soprano_Sax_edit01.Y3S` (Sound-only, factory wave 395).
* **Firmware:** SEQTRAK 2.00.2 Program image (decompressed); session-5 static parser/voice-setup analysis (`0x202DCDD8`, `0x202DCB74`,
  `0x20079904`, `0x200681C8`, factory wave DB accessors `0x202909F8`..`0x2029143C`).
* **Catalog corpus:** 6,383 sample-bearing sound packages and 40 expansion `.Y3P` project packs from the local research corpus; see `11-content-catalog-and-app.md`.
* **Reference docs:** `jaeggerr/seqtrak-docs` (SysEx parameter table, Wave List) and TweakTrak (`tweaktrak.ibiza.dev`) for the element parameter groups.
* Loop variants A–D (section 1) were produced by editing only record bytes of the gamelan patch and importing each on a unit.

---

## 13. `.Y3P` expansion project archives [FILES]

The 40 local expansion project archives are flat-root zips (no enclosing folder). Every archive contains a fixed-size
`project.bin` of **1,101,825 bytes (`0x10D001`)**, a `project.xml` (~1.2–1.3 KB), and numbered records:

| Record | Files | Count across 40 packs | Notes |
| --- | --- | ---: | --- |
| project | `project.bin`, `project.xml` | 2 per pack | always present |
| sound | `soundN.bin/.xml` | 419 pairs | N contiguous from 0; 6–51 per pack |
| element | `elementN.bin/.xml` | 236 pairs | N contiguous; 0–7 per pack; absent in 2 packs |
| waveform | `waveformN.bin/.xml` | 569 pairs | N contiguous; 7–55 per pack |
| sample | `sampleK.bin/.xml` | 1,102 pairs | K contiguous; exactly one per keybank |

### `project.xml`

All 40 use UTF-8 BOM + `encoding="utf-8"` (other XMLs in the archive use `encoding="UTF-8"` without BOM). Fields:
`UUID`, `Order`, `Tag1`, `Tag2`, `Commercial` (always `false`), `Part01SoundNumber`…`Part11SoundNumber`,
`Element1SampleNumber`…`Element8SampleNumber`, `Name`, `CompatibleVersion`, `CreatedDate`.

- `Part01..Part10SoundNumber` are **local sound XML `ContentNumber` values**, mapped in order to Part slots 1–10
  (Part 11 is always `0`).
- `Element1..Element7SampleNumber` reference local element XML ContentNumbers; `Element8SampleNumber` is `0` (12 packs) or
  `16383` (28 packs), i.e. a none/end sentinel.
- Nine packs reference external sound/element ContentNumbers not present in the archive (46 unique values); none match local
  individual-package XML ContentNumbers either. Likely factory/external installed content **[UNKNOWN]**.
- `CompatibleVersion` is 1 (32 packs) or 0 (8). Names often carry trailing zero-width-space/control-like characters.
- Project UUID is separate from the catalog `pack_id` and was not found in `project.bin`.

### `project.bin`

| Range | Contents | Confidence |
| --- | --- | --- |
| `0x0000`–`0x0003` | constant `00 00 00 A8` header/version-like dword | [FILES] |
| `0x0004`–`0x005F` | variable project name encoding; older packs also have trailing bytes (`62 00 0B` triplets), newer ones zero-pad to `0x60` | name codec [FILES]; blob [UNKNOWN] |
| `0x0060`–`0x0D67` | mostly fixed project-setting block, sparse non-zero fields; byte at `0x69` is 83–172 and strongly suggests BPM | [FILES]/[INFERRED] tempo |
| `0x0D68 + 0x5C5*k`, `k=0..9` | **10 sound/part slots**, each 1,477 (`0x5C5`) bytes, in `Part01..Part10` order; each begins with a `sound.bin`-style header/name and mostly matches the corresponding `soundN.bin` | [FILES] |
| `0x4901 + 0x75*k`, `k=0..7` | **8 element slots**, each 117 (`0x75`) bytes, beginning `00 00 00 71` + element name; matches corresponding `elementN.bin` prefix | [FILES] |
| `0x4CA9`–`0x4DFF` | `0xFF` padding in inspected example | [FILES] |
| `0x4E00`–`~0x10D000` | sparse sequencer/pattern/arrangement data with `0xFF`; not decoded | [UNKNOWN] |

Name encoding uses chunks of up to 7 ASCII characters in 8-byte groups. Full 7-char chunks have leading `0x00`. In older packs,
partial tail chunks use leading mask `(1 << (7 - r)) - 1` followed by `r` chars (`PHASMA 1` → `00 "PHASMA "` + `3F "1"`);
some newer packs instead write `00` + NUL-padded tail. The bytes immediately following the name in older packs are undecoded.

For older 141-byte-element `sound.bin` files, the `0x5C5` project slot is byte-identical to `sound.bin[0:0x5C5]`. For 143-byte
sounds, `project.bin` stores a differing/repacked form (e.g. `159d752a` differs from `sound0.bin` at `0x160` and all element
blocks); whether this is a serializer conversion or stale voice data is **[UNKNOWN]**.

### Project sound/waveform pairing

- Sound files inside projects use the three layout variants described in section 6: old/compact 141-byte (146 sounds), current
  143-byte (247), short/DX-like (~`0x1E3`, 26).
- Project-local wave references follow the same rule: **wave XML ContentNumber − 8192** at the element wave field (verified for
  334 refs across 212+ sounds). 595 refs are in `1..8191`, likely factory/external wave numbers.
- All 569 project waveform files: **533 stereo** (`count=2`, 132 bytes, `+0x0B=02`) and **36 mono** (`count=1`, 68 bytes,
  `+0x0B=01`); 1,102 total keybanks/samples. Sample numbering runs in `(waveformN index, keybank)` order in all 40 packs;
  `sampleK.xml` ContentNumber/keybank/DataSize links are complete and consistent.
- All 1,102 project keybank records have rate `44100`, `+0x0F=1` one-shot, `+0x13=1` user, `+0x2C=0`, `+0x34=0`, and **correct
  file-derived lengths**: `+0x30 = DataSize/2 − 1`, `+0x3C = DataSize/2`. This differs from the placeholder `26463/26464` seen in
  most individual catalog packages (`11-content-catalog-and-app.md`), explaining why only 13 of 567 unique project waveform-bin
  hashes match individual catalog waveform bins.
- `+0x38` takes 158 distinct values across 1,102 records; stereo left/right always differ, and the same waveform gets a different
  value in project vs. individual packages. This is consistent with an importer/project-assigned content handle; the generator is
  still unknown.

### Relationship to individual packages

Across the 419 project sounds, 303/419 UUIDs occur in the individual corpus and 116 are project-only (9 packs; 51 in `BLANKFOR.MS`).
Matched sounds are renumbered/reordered/renamed locally: 244/303 have a different XML ContentNumber, 268/303 a different Order, and
only 82/303 have byte-identical `sound.bin`. Sample PCM is heavily reused: 1,078/1,102 sample files match corpus hashes
(1,035/1,059 unique hashes). Project XML `pack_contents` metadata is a roster/bundle list, not an archive manifest: 1,816 roster
entries across the 40 packs contain only 493 sound/element UUIDs present in the archives, while the rest are extra individual
packages associated with the pack.

### Generation/modification notes

Template editing is feasible while preserving a valid project layout:

- Keep `project.bin` exactly `0x10D001` bytes; preserve `0x60..0xD67` and the pattern region unless deliberately copying a valid
  template. Header dword `00 00 00 A8`, name at `0x04`, tempo byte at `0x69`.
- `project.xml` `PartkkSoundNumber` should match the desired local sound XML ContentNumber, and `project.bin` slot `0x0D68 + 0x5C5*(k-1)`
  should contain the matching sound record; similarly for element XML ContentNumbers and slots `0x4901 + 0x75*(k-1)`.
- For custom packages: waveform ContentNumber ≥ 8192, sound element wave field = ContentNumber − 8192, sample XML
  `WaveformNumber` = waveform ContentNumber, sample numbering in `(waveform index, keybank)` order, and `+0x30 = DataSize/2−1`,
  `+0x3C = DataSize/2` for project-style records.
- Building a project completely from scratch is not yet validated: the header region, full settings block, pattern schema,
  element-slot semantics, `+0x38` derivation, external reference resolution, layout-variant selection, and DX short format remain
  unknown. Safest path is template editing plus hardware testing.

The two type-3 archives with project files (`HARD TECHNO 1`, `80KIDZ`) have exactly the same XML/binary structure as type-1
archives; catalog `type` does not imply a different archive format. The other 136 type-3 catalog entries are metadata bundles of
individual sounds (no project archive); see `11-content-catalog-and-app.md`.
