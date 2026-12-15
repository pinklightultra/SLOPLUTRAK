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
| `+0x04` | u8 | bit-inverted (`mvn`) into zone `+0x04`; no consumer found in traced voice setup; semantics unresolved | `FF` (user/exp); factory mostly `FF` plus 53 values `0xA2..0xFE` | [STATIC] / [PRESET/CORPUS] / [UNKNOWN] |
| `+0x05` | u8 | split: bit 7 → zone `+0x05`; low 7 bits → zone `+0x06`. Low 7 bits are **pan-like**: `0x40` centre, `0x01` L, `0x7F` R in stereo pairs; bit 7 is 0 in all factory records | `40` | [STATIC-INFERRED] pan; bit 7 [UNKNOWN] |
| `+0x06` | u8 | not read by standard parser; reserved/unused | `00` user; `FF` factory | [STATIC] / [PRESET/CORPUS] |
| `+0x07` | u8 | boolean (`!=0`) → zone `+0x10`; if zero, `0x20079B34` sets bit 3 of element runtime flag `+0x21`; not loop switch; likely source/format flag | `0` user/exp; `1` factory | [STATIC] / [PRESET/CORPUS] / [UNKNOWN] |
| `+0x08` | u8 | root key (MIDI note) | `3C` (60) | [FILES] factory single-cycle waves: pitch matches this byte |
| `+0x09` | u8 | tuning offset relative to `0x40`; combined into root-note calculation | `40` | [STATIC] / [FILES] |
| `+0x0A` | u8 | fine/tuning value; stored as `value << 1` | `40` | [STATIC] |
| `+0x0B` | u8 | channels: 1 = mono, 2 = stereo | `01` / `02` | [FILES] (differs between mono and stereo patches) [STATIC] |
| `+0x0C` | u8 | sub `+0x02` → voice `+0xDA`; passed as stack arg to driver callback `[driver+0x214]`; meaning unresolved | `0` user/exp; factory mostly 0 plus 23 values up to ~`0x7F` | [STATIC] / [PRESET/CORPUS] / [UNKNOWN] |
| `+0x0D` | u8 | format/mode selector; value `2` selects sample-manager/loop path | `02` | [STATIC] |
| `+0x0E` | u8 | branch selector (jump table at `0x202DCC10`): `5/6` standard, `4` alternate, `2/3` legacy; all user/corpus records are `5`; factory has `4` (15,058) and `5` (4,807) | `05` | [STATIC] / [PRESET/CORPUS] |
| `+0x0F` | u8 | **loop switch** (1 = one-shot, 0 = loop; legacy `0x0E 2/3` forces 1 if transformed end is 0) | `01` | **[HW]** / [STATIC] |
| `+0x10` | u8 | standard branch → voice `+0xCE`; likely source/format flag; setup may force 1 for very short zones (`end+1 <= 0x80`) | `0` user/exp; `1` factory | [STATIC] / [PRESET/CORPUS] / [UNKNOWN] |
| `+0x11` | u8 | read only in mode `0x0E == 4`: sub `+0x1D` → voice `+0xD9` (high byte of signed 16-bit driver value); always 0 observed | `00` | [STATIC] / [PRESET/CORPUS] |
| `+0x12` | u8 | sub `+0x1C` → voice `+0xD8`; `0x200681C8` loads `ldrsh [voice+0xD8]` and passes as `r3` to driver callback `[driver+0x214]`; part of signed 16-bit value with `+0xD9` | `0` user/exp; factory `0..126` (50 values) | [STATIC] / [PRESET/CORPUS] / [UNKNOWN] |
| `+0x13` | u8 | **data-source selector:** `0` = factory, `1` = user | `01` | [STATIC] |
| `+0x14` (u16) | 2 B | standard `0x0E == 5/6`: sub `+0x2A` → voice `+0xDC`; always zero observed (reserved/padding/unknown) | `00 00` | [STATIC] / [PRESET/CORPUS] |
| `+0x16`–`+0x21` | 6×u16 | alternate `0x0E == 4` branch only: `+0x16/+0x18/+0x1A/+0x1C/+0x1E` and `+0x20` → voice `+0xDC..+0xE6` in mode-4 setup `0x20079780`; DSP meaning unresolved; not used by standard user records | `00 00 FF FF` | [STATIC] / [UNKNOWN] |
| `+0x22`–`+0x23` | 2 B | never read by parser/downstream; reserved sentinel/terminator | `FF FF` | [STATIC] / [PRESET/CORPUS] |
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

The Program-image wave parser is `0x202DCDD8` → `0x202DCB74` (producing a 0x8C-byte zone with two 0x3C-byte descriptors at
zone `+0x14`/`+0x50`), with voice setup in `0x20079904` (modes 5/6) or `0x20079780` (mode 4) and commit in `0x200681C8`.
The complete engine call graph and high/low voice structures are in `14-voice-sample-engine.md`. Key points:

- **Loop start** comes from `record+0x2C` → descriptor `+0x14` → high-voice wave descriptor block (`high_voice+0xC8` for
  channel 0 / `+0xE0` for channel 1) at `wave_desc+0x08` (`+0xD0`/`+0xE8`).
- **Playback/loop end** comes from `record+0x30`, split into `>> 4` and `& 0xF` → descriptor `+0x18`/`+0x2C` →
  high-voice wave descriptor `wave_desc+0x0C` (`end>>4`, `+0xD4`/`+0xEC`) and `wave_desc+0x11` (`end&0xF`, `+0xD9`/`+0xF1`).
- **`record+0x3C` is never loaded or tested** by the parser or standard voice setup.
- Therefore **shortening `+0x30` should shorten playback/loop end; changing only `+0x3C` should have no playback effect**
  **[STATIC-INFERRED]**. Audible confirmation is still pending.
- **Correction to earlier wording:** low VTG voice `+0xD0` is a **pointer to the high-voice wave descriptor block**, passed to
  driver callback `[driver+0x218](driver, mode, descriptor_ptr)`; `low_voice+0xD4/+0xD8` passed to `[driver+0x214]` are the
  computed pitch/phase fields from `0x20077F44`, not the raw loop end. Loop start/end live inside the pointed-to descriptor.
- For **user records** (`+0x13 == 1`), `record+0x38` is truncated to 16 bits and passed through `0x202DCB2C` → `0x2027F890`
  into a runtime content/storage lookup; `+0x34` is ignored. It is therefore a **content/sample handle, not a PCM checksum**.
- For **factory records** (`+0x13 == 0`), the parser builds the descriptor with `S = u32@+0x28`, `E = u32@+0x30`,
  `page = cache_manager[0]` (expected `0x800` samples), `rem = S % page`, `aligned = S − rem`:
  - `desc+0x0C` lookup key = `u32@+0x34 + aligned/page` (**correction:** not `+(E−aligned)>>11`);
  - `desc+0x10 = rem`, `desc+0x14 = u32@+0x2C − (aligned >> 4)`, `desc+0x18 = (E − aligned) >> 4`,
    `desc+0x2C = (E − aligned) & 0xF`;
  - source selector `desc+0x08 = 1` for factory, `2` for user with `+0x0D == 2`, otherwise `0`.
  For normal records `S = 0`, so the key reduces to `+0x34`. `0x20079C68` passes `(source, key, offset)` to sample-cache manager
  `0x2028F938`; its cache at `0x113D0268` (context `0x113C59D8 + 0xA890`) calls `0x2027EA58` on a miss, which reaches
  `0x2027E9D8` → `0x202957A4` → lower-device method `0x2029D288`. Low thunks resolve to SWP70/controller register accessors;
  no static mapping from `+0x34` to a physical device offset exists, and PCM is not present in the Program image (section 9).
- Recognised sample rates in the static table at ROM `0x2060F98C`: `44100, 22050, 11025, 5513, 5512, 48000, 24000, 12000,
  6000, 32000, 16000, 8000, 4000`. Each entry carries coarse/fine pitch-offset bytes centered at `0x40`; unmatched rates use a
  soft-float fallback.

### Catalog-corpus note [FILES]

In the 6,383 catalog sound packages of the local research corpus that contain sample data, every `waveform0.bin` had two records, both
`channels=2`, `rate=44100`, `loop_switch=1`, and `loop_start=0`. Also, **6,254 of the 6,383 packages stored `+0x30 = 26463`
and `+0x3C = 26464` even when the actual `sample*.bin` length was different**; their XML `<DataSize>` and file bytes carry the
real length. Do not use `+0x3C` in catalog packages to derive sample length. See `11-content-catalog-and-app.md`.

**App template explains the placeholder anomaly [APP/FILES]:** `ContentFileManager.CreateWaveform` copies
`StreamingAssets/Waveform/waveform.bin` verbatim and never recalculates its records. The stock template is 132 bytes:
`count=2`, both records `+0x13=1`, `+0x30=26463`, `+0x3C=26464`, with `+0x38=38704` (keybank 0) and `44900` (keybank 1).
Accordingly most app-created catalog packages carry exactly these values.

**Device import generates corrected project records [STATIC]:** in device CMS waveform metadata handler `0x2026504C`,
each decoded 64-byte keybank record is patched from the sample metadata map populated by `0x20267A34`:
`+0x0B = keybank count`, `+0x30 = (DataSize >> 1) − 1`, `+0x3C = DataSize >> 1`, and
`+0x38 = 16-bit sample handle` stored in the map (`inner_node+0x14`). Other keybank fields are preserved from the
transmitted waveform blob. This explains why project archives carry corrected lengths and varied `+0x38` handles while
app-created individual packages keep the stock-template placeholders. The upstream origin/allocator of the 16-bit sample
handle lies in the unresolved content-backend RPC.

---

## 5. `sampleK.bin`

* Signed 16-bit little-endian PCM, **mono, no header** [HW]. `n = DataSize ÷ 2`.
* The sample rate is not in the file; it comes from the record (`+0x24`).
* Largest sample file seen: 573,520 bytes (about 6.5 s at 44.1 kHz; it included a 112-byte WAV header). Maximum length is unknown.
* One file per keybank. `K` counts keybanks across the whole package (see section 8 for several waveforms).
* **App naming/writing [APP]:** embedded-waveform files are `waveform0.*`; standalone waveform files are `waveform.*`.
  Sample files use `sampleN.*`; `CreateSample` writes raw channel PCM from the supplied `WaveFile` without a WAV header.
  `sampleN.xml` root `SampleData` contains only `WaveformNumber`, `KeybankNumber`, and `DataSize` (PCM byte length).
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
| `+0x08`–`+0x6B` | **Name field**: 100-byte 7-bit encoded field (per app writer; up to 87 chars). Typical AWM names use up to seven 8-byte groups (`00` + up to 7 ASCII chars, ~46 chars seen), remaining bytes zero-padded | [APP]/[FILES] |
| `+0x6C` | zero/padding in AWM packages | [PRESET/CORPUS] |
| `+0x6D`–`+0x15B` | Common/part parameters (category bytes at `+0x6D`/`+0x6E`; Sound Common and effects start around `+0x6F`) | [STATIC-INFERRED]/[PRESET/CORPUS] see below |
| `+0x15C`–`+0x5D3` | **Eight element blocks**, 143 bytes (`0x8F`) each, starting at `0x15C` (current AWM layout) | [STATIC] see below |
| `+0x5D4` | varying tail byte (`0x07` in catalog sound packages, `0x00` in presets, sometimes `0xFF`) | [PRESET/CORPUS] |
| `+0x5D5`–`+0x6FF` | `FF` padding in catalog/AWM packages | [FILES] |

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

**Dispatch on block type [STATIC]/[PRESET/CORPUS]:** the first element block's type byte is at `0x15C + 4` (`block+0x04`):
`0x8B` = AWM/current sound layout, `0x89` = Sampler/older-style layout (also `element.bin`), `0x0E` = DX/FM. Do not assume
every `sound.bin` uses stride 143.

**Older/alternate layouts [FILES/PRESET]:** expansion project archives show three variants (see section 13):

* **Older compact 141-byte layout (block type `0x89`):** eight blocks of `0x8D` (`141`) bytes starting at `0x15C` (data through
  `0x5C4`, long `FF` starts at `0x5C5`; block type bytes at `0x15C+0x8D*k+4` read `0x89`). The wave u16 is at
  `0x1E8 + 0x8D * k`; for `k < 7` its high byte coincides with the next block's first byte (verified in project sound files, e.g.
  waves `0x1FB, 0x1FA, …`); unused value is `0x0000`. 146 project sound files use this variant. Exact overlap packing still
  needs hardware/tooling confirmation, but the wave-read formula is verified against source wave numbers.
* **Short/alternate layout:** data ends around `0x1E3` then `0xFF`; no recognizable eight-element wave table. 26 project sound
  files use it (23 match catalog type-3 DX packages, 2 unmatched, 1 type-2); likely a DX/FM voice representation **[INFERRED]**.

**The wave field [FILES] / [STATIC]:** in the current 143-byte layout it is a **u16 at `block_base(k) + 0x8C`**, i.e.
`0x1E8 + 0x8F * k`. In the older 141-byte layout it is at `0x1E8 + 0x8D * k`.

| Value | Meaning |
| --- | --- |
| `01 00` | element unused in current layout (`00 00` in older 141-byte layout) |
| factory wave number N, e.g. `8B 01` = 395 | preset waveform (Wave List number); `block+0x06` Wave Select = `0` |
| **`ContentNumber & 0x1FFF`** (i.e. `ContentNumber − 8192` when ≥ 8192) | user waveform shipped in package; `block+0x06` Wave Select = `1`; template ContentNumber `1260` stays `1260` (`0x04EC`) |

* **An element is "on" through the enable/wave fields.** In device-made files, the only bytes that differ between a used and
  unused element are the wave field (and enable/assign at `block+0x05`); element parameters otherwise default. The stored u16
  is the **plain numeric wave number**, not bit-packed with Element Assign: `block+0x05` is Element Assign (`41 ep00`, 1 for
  active / 0 unused), `block+0x06` is Wave Select (`41 ep01`, 0 preset / 1 user), `block+0x07` is probable Element Group
  (`41 ep02`), and SysEx `41 ep03/04` 12-bit wave number decodes to the same numeric value stored at `+0x8C`.
* Factory and user wave numbers are separate fields from the `+0x06` selector in observed presets/packages, though the numeric
  range can overlap (factory 1..2025 vs user references above/around it).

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
matching the documented 42 ep FEG defaults.

**Level encoding rule [PRESET/CORPUS]:** for SysEx fields whose 2-byte range is MSB `00–01`, LSB `00–7F`, the element block
stores the 8-bit value directly:

```
stored_byte = (MSB << 7) | LSB      # 0..255
```

Thus SysEx `01 00` → `0x80`, `01 7F` → `0xFF`, `01 20` → `0xA0`. AEG times/levels at `+0x21..+0x2E` are direct 7-bit values
`0x00..0x7F` (AEG levels at `+0x26..+0x29` max `0x7F`). PEG/FEG level bytes (`PEG +0x44..+0x48`, `FEG +0x5D..+0x61`) are
8-bit **signed-centred** values: `0x80` = 0/centre, `0xFF` = +127, `0x00` = −128. Documented display ranges imply nominal
±4800 cent for PEG (≈37.5 cent/LSB) and ±9600 cent for FEG (≈75 cent/LSB) **[STATIC-INFERRED]**; the display scaling was not
independently traced. No separate firmware conversion routine exists in the Program image because the portable files already
store the combined byte and SysEx merely splits/recombines it.

### Full element block map (143-byte layout) [STATIC]/[PRESET/CORPUS]

Block offsets relative to `0x15C + 0x8F*k`. Entries marked likely/probable are inferred from default-pattern and parameter-table
matching rather than an exhaustive firmware map.

| Off | Field | Source/evidence |
| --- | --- | --- |
| `+0x00` | element/container flag (`0x08` for block 0 in AWM sound.bin; `0` other blocks/element.bin) | [UNKNOWN] |
| `+0x01..+0x03` | reserved zero in AWM | [PRESET/CORPUS] |
| `+0x04` | element format/type tag: `0x8B` AWM sound, `0x89` Sampler/old-style, `0x0E` DX/FM | [PRESET/CORPUS] |
| `+0x05` | Element Assign / enable (`41 ep00`): 1 active, 0 unused | [STATIC-INFERRED] |
| `+0x06` | Wave Select (`41 ep01`): 0 factory/preset, 1 user | [PRESET/CORPUS] |
| `+0x07` | probable Element Group Number (`41 ep02`) | [STATIC-INFERRED] |
| `+0x08` | constant flag `0x01` in sound/element | [UNKNOWN] |
| `+0x09` | container/source flag (`1` AWM sound, `0` element.bin) | [UNKNOWN] |
| `+0x0A` | probable Trigger/Gate Mode (`41 ep08`) | [STATIC-INFERRED] |
| `+0x0B` | Pan (`41 ep0B`, default `0x40`) | [PRESET/CORPUS] |
| `+0x0C` | Random Pan Depth (`41 ep0C`, default 0) | [PRESET/CORPUS] |
| `+0x0D` | Alternate Pan Depth (`41 ep0D`, default `0x40`) | [PRESET/CORPUS] |
| `+0x0E` | Scaling Pan Depth (`41 ep0E`, default `0x40`) | [PRESET/CORPUS] |
| `+0x0F` | XA Control (`41 ep0F`, 0..7) | [PRESET/CORPUS] |
| `+0x10` | Note Limit Low (`41 ep10`, default 0) | [PRESET/CORPUS] |
| `+0x11` | Note Limit High (`41 ep11`, default `0x7F`) | [PRESET/CORPUS] |
| `+0x12` | Velocity Limit Low (`41 ep12`, default 1) | [PRESET/CORPUS] |
| `+0x13` | Velocity Limit High (`41 ep13`, default `0x7F`) | [PRESET/CORPUS] |
| `+0x14` | Velocity Cross Fade (`41 ep14`, default 0) | [PRESET/CORPUS] |
| `+0x15` | Key On Delay (`41 ep15`) | [PRESET/CORPUS] |
| `+0x16` | Key On Delay Tempo Sync (`41 ep16`) | [PRESET/CORPUS] |
| `+0x17..+0x18` | unknown constants `7F 7F` in AWM | [UNKNOWN] |
| `+0x19` | Insertion Effect Switch (`41 ep18`, default 1) | [PRESET/CORPUS] |
| `+0x1A` | Output Select (`41 ep19`, default 0) | [PRESET/CORPUS] |
| `+0x1B` | Key On Delay Tempo (`41 ep2B`, default `0x0B`) | [PRESET/CORPUS] |
| `+0x1C` | Half Damper Switch (`41 ep2C`) | [PRESET/CORPUS] |
| `+0x1D` | Element Level (`41 ep2E`; template `0x7F`) | [PRESET/CORPUS] |
| `+0x1E` | Level Velocity Sensitivity (`41 ep2F`, default `0x54`) | [PRESET/CORPUS] |
| `+0x1F` | Level Velocity Offset (`41 ep30`, default 0) | [PRESET/CORPUS] |
| `+0x20` | Level Sens Key Curve (`41 ep31`, default 3) | [PRESET/CORPUS] |
| `+0x21..+0x2E` | AEG times/levels/velocity/key-follow (`41 ep33..40` + `ep4E` reordered) | [STATIC] confirmed |
| `+0x2F..+0x32` | Level Scaling Breakpoints 1..4 (`41 ep41..44`, default `24 30 3C 48`) | [PRESET/CORPUS] |
| `+0x33..+0x36` | Level Scaling Offsets 1..4 (`41 ep45..4C`, compressed, default `0x80`) | [PRESET/CORPUS] |
| `+0x37` | Level Key Follow Sensitivity (`41 ep4D`, default `0x40`) | [PRESET/CORPUS] |
| `+0x38` | Coarse Tune (`41 ep4F`, default `0x40`) | [PRESET/CORPUS] |
| `+0x39` | Fine Tune (`41 ep50`, default `0x40`) | [PRESET/CORPUS] |
| `+0x3A` | Pitch Velocity Sensitivity (`41 ep51`, default `0x40`) | [PRESET/CORPUS] |
| `+0x3B` | Random Pitch Depth (`41 ep53`, default 0) | [PRESET/CORPUS] |
| `+0x3C` | Pitch Key Follow Sensitivity (`41 ep54`, default `0x60`) | [PRESET/CORPUS] |
| `+0x3D` | Pitch Key Follow Center Note (`41 ep55`, default `0x3C`) | [PRESET/CORPUS] |
| `+0x3E` | Pitch Fine Scaling Sensitivity (`41 ep56`, default `0x40`) | [PRESET/CORPUS] |
| `+0x3F..+0x4F` | PEG times, levels, depth, velocity/key-follow (`41 ep57..6C`) | [STATIC] confirmed |
| `+0x50` | Filter Type (`42 ep00`, default 4) | [PRESET/CORPUS] |
| `+0x51` | Filter Cutoff (`42 ep01/02`, compressed, default `0xA0`) | [PRESET/CORPUS] |
| `+0x52` | Cutoff Velocity Sensitivity (`42 ep03`, default `0x40`) | [PRESET/CORPUS] |
| `+0x53` | Filter Resonance/Width (`42 ep05`, default 0) | [PRESET/CORPUS] |
| `+0x54` | Resonance Velocity Sensitivity (`42 ep06`, default `0x40`) | [PRESET/CORPUS] |
| `+0x55` | HPF Cutoff (`42 ep07/08`, compressed, default 0) | [PRESET/CORPUS] |
| `+0x56` | Distance (`42 ep0A/0B`, compressed, default `0x80`) | [PRESET/CORPUS] |
| `+0x57` | Filter Gain (`42 ep0C/0D`, compressed, default `0xE6`) | [PRESET/CORPUS] |
| `+0x58..+0x68` | FEG fields (`42 ep0E..23`) | [STATIC] confirmed |
| `+0x69..+0x6C` | Filter Cutoff Scaling Breakpoints 1..4 (`42 ep24..27`, default `24 30 3C 48`) | [PRESET/CORPUS] |
| `+0x6D..+0x70` | Filter Cutoff Scaling Offsets 1..4 (`42 ep28..2F`, compressed, default `0x80`) | [PRESET/CORPUS] |
| `+0x71` | Filter Cutoff Key Follow Sensitivity (`42 ep30`, default `0x4A`) | [PRESET/CORPUS] |
| `+0x72` | HPF Cutoff Key Follow Sensitivity (`42 ep31`, default `0x40`) | [PRESET/CORPUS] |
| `+0x73` | EQ Type (`42 ep32`, default 0) | [PRESET/CORPUS] |
| `+0x74` | EQ Q (`42 ep33`, default 0) | [PRESET/CORPUS] |
| `+0x75` | EQ1 Frequency (`42 ep34/35`, compressed, default `0x36`) | [PRESET/CORPUS] |
| `+0x76` | EQ1 Gain (`42 ep36`, default `0x40`) | [PRESET/CORPUS] |
| `+0x77` | EQ2 Frequency (`42 ep37/38`, compressed, default `0xE7`) | [PRESET/CORPUS] |
| `+0x78` | EQ2 Gain (`42 ep39`, default `0x40`) | [PRESET/CORPUS] |
| `+0x79` | LFO Wave (`42 ep3A`, default 1) | [PRESET/CORPUS] |
| `+0x7A` | LFO Key On Sync (`42 ep3B`, default 1) | [PRESET/CORPUS] |
| `+0x7B` | LFO Key On Delay (`42 ep3C`, default 0) | [PRESET/CORPUS] |
| `+0x7C` | LFO Speed (`42 ep3D`, default `0x26`) | [PRESET/CORPUS] |
| `+0x7D..+0x80` | LFO AMod / PMod / FMod / Fade In (`42 ep3E..41`) | [PRESET/CORPUS] |
| `+0x81` | Common LFO Phase Offset (`42 ep43`, default 0) | [PRESET/CORPUS] |
| `+0x82..+0x84` | probable per-box enable/switch bytes (mostly `01`) | [STATIC-INFERRED] |
| `+0x85..+0x87` | Common LFO Box1/2/3 Depth Ratio (`42 ep44..46`, default `0x7F`) | [PRESET/CORPUS] |
| `+0x88..+0x8B` | reserved zero in AWM | [PRESET/CORPUS] |
| `+0x8C` (u16) | Wave Number (see above) | [PRESET/CORPUS] |
| `+0x8E` | trailing `0x00` in current 143-byte blocks | [PRESET/CORPUS] |

### Sampler `element.bin` / `element.xml` [APP/FILES]

Sampler packages (catalog type 4) use `element.bin`/`element.xml` instead of `sound.bin`/`sound.xml`:

| Aspect | `sound.bin` | `element.bin` |
| --- | --- | --- |
| Size | 1,792 bytes | **512 bytes** |
| Template source | `StreamingAssets/Sound/sound.bin` | `StreamingAssets/Element/element.bin` |
| Name field | 7-bit encoded, 100 bytes at offset `0x08` | 7-bit encoded, 95-byte field at offset `0x04` |
| Name writer/truncation | up to 87 chars, 100-byte encoding | up to 77 chars, 95-byte encoding |
| Name reader quirk | copies 100 bytes, decodes size 100 | copies 88 bytes at `0x04` but decodes only `0x4D` (77) bytes (≈67 ASCII chars), then truncates to 77 chars |
| Category bytes | at file offsets `0x6D` / `0x6E` | none |
| Wave reference | first element wave field at `0x1E8` | single wave field **u16 at `0x100`** |
| XML root / parser | `<SoundData>`: ContentData + MainCategory/SubCategory/Type/Favorite | `<ElementData>`: ContentData + SubCategory/Favorite only; **ignores MainCategory/Type** |

The element XML reader leaving `MainCategory=0` makes `ElementData.IsPreset` (`MainCategory == 0`) true for elements loaded
through that ctor even if the XML contains a MainCategory/Type; writer output and reader defaults are asymmetric. Hardware/UI
effect is not runtime-verified.

**`element.bin` 512-byte layout [PRESET/CORPUS] (all 1,424 catalog files are 512 bytes):**

| Range | Contents |
| --- | --- |
| `+0x000..+0x003` | constant header/tag `00 00 00 71` |
| `+0x004..+0x062` | name field: 95-byte 7-bit encoded field (per app writer; typical names use 7 × 8-byte `00`+7-ASCII groups, rest zero-padded) |
| `+0x063..+0x06C` | zeros/reserved (rare bytes at `+0x69..+0x6A` in 3 files) |
| `+0x06D..+0x073` | opaque 7-byte header; default `FF FF FF 00 50 AC 00` in 1,380/1,424 files (44 variants; semantics unresolved) |
| `+0x074..+0x101` | **one element block** using the same relative field offsets as a `sound.bin` element block (type byte at file `0x78` = `0x89`; wave u16 at file **`0x100`**) |
| `+0x102..+0x1FF` | `FF` padding (element block logical bytes 0..0x8D; block `+0x8E` is padding `FF`) |

The single element block has type byte `0x89`, block `+0x00 = 0x00`, and differs in flag bytes `+0x09`/`+0x0A` from typical
AWM `sound.bin` blocks (`00`/`00` vs `01`/`00–01`). There is no sound-common area or 8-element wrapper.

### Common Sound area mappings [STATIC-INFERRED]/[PRESET/CORPUS]

Common/part fields in `sound.bin` begin around `+0x6D` (not `+0x28`); `+0x6D`/`+0x6E` are Sound category bytes used by the app.
The following SysEx (`31 1p`, `31 4p`, etc.) mappings are inferred from defaults/reference tables and useful for editors;
effects/insertion `+0xC4..+0x13A` and ARP tail `+0x144..+0x15B` are only partially audited.

| Offset | Field | Notes |
| ---: | --- | --- |
| `+0x6F..+0x74` | `31 1p00..05`: AEG Decay/Release Offset, Carrier Attack/Decay Offset, Mod Amount Offset, Freq Ratio Offset, Feedback Offset | all default `0x40` |
| `+0x78` | `31 1p10` Pitch Bend Range Upper | default `0x42` |
| `+0x79` | `31 1p11` Pitch Bend Range Lower | default `0x3E` |
| `+0x7A/+0x7B` | `31 1p12/13` Velocity Sense Depth/Offset | default `0x40` |
| `+0x7C` | `31 1p14` **Volume** | default `0x64` |
| `+0x7D` | `31 1p15` **Pan** | default `0x40` |
| `+0x7E` | `31 1p17` Detune, nibble-packed `(MSB<<4)\|LSB` | inferred |
| `+0x7F` | `31 1p19` Reverb Send | |
| `+0x80` | `31 1p1A` Variation Send | |
| `+0x81` | `31 1p1B` Dry Level | default `0x7F` |
| `+0x82` | `31 1p1C` **Note Shift** | default `0x40` |
| `+0x83` | `31 1p1E` Portamento Switch | default 0 |
| `+0x84` | `31 1p1F` Portamento Time | default `0x40` |
| `+0x85` | `31 1p20` Portamento Mode | default 1 |
| `+0x86` | `31 1p21` Portamento Time Mode | range 0..3, default 0 |
| `+0x87` | probable `31 1p23` **Mono/Poly Mode** | range 0..2, default 1 |
| `+0x88` | probable `31 1p0D` **Trigger/Gate Mode** (reordered) | range 0..2; factory synth 2, drums/imported samples 0 |
| `+0x89` | `31 1p2B` Element Pan on/off | default 1 |
| `+0x8A..+0x8D` | `31 1p2C..2F` **Common AEG Attack/Decay/Sustain/Release** | |
| `+0x8E..+0x92` | `31 1p30..34` **Common FEG Attack/Decay/Sustain/Release/Depth** | |
| `+0x93/+0x94` | `31 1p36/37` **Common Filter Cutoff / Resonance** | |
| `+0x95..+0x9B` | `31 1p39..43` 3-band EQ low/mid/high freq/gain/Q | frequencies compressed 8-bit |
| `+0xA0..+0xC3` | Common LFO (`31 4p`) | probable mapping: Phase `+A0`, Wave `+A1`, Speed `+A2`, Tempo Speed `+A3`, Tempo Sync `+A4`, Delay `+A5`, Fade In `+A6`, Hold `+A7`, Fade Out `+A8`, Key On Reset `+A9`, Play Mode `+AA`, Box1 Dest/Depth `+AB/AC`, Box2 `+AD/AE`, Box3 `+AF/B0`, User Wave Total Step `+B1`, Slope `+B2`, Step1..16 `+B3..+C2`, Random Speed Depth `+C3` |
| `+0x13B..+0x143` | `31 1p45..4F` 2-band EQ block | defaults match `03 66 40 01 04 90 40 01 40` |
| `+0x144..+0x15B` | probable ARP (`31 5p`) tail | partially unresolved |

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

**App XML parsing/defaults [APP]:**

- `ContentData(XElement)`: `ContentNumber` UInt16 default `0`; missing `UUID` → `Guid.NewGuid()`, else `Guid.Parse`; `Order`
  UInt32 default `0`; missing `Name` → `""`; missing `Tag1`/`Tag2` → `null`; `Commercial` true only when string equals `"true"`
  case-insensitively (default false).
- `SoundData`: parses `MainCategory`, `SubCategory`, `Type`, `Favorite`; `IsPreset = ContentNumber < 4096`.
- `WaveformData`: parses `MainCategory` (default **3** when absent), `SubCategory`, `Favorite`; `IsPreset = ContentNumber < 8192`.
- `ElementData`: parses **only** `SubCategory` and `Favorite`; `MainCategory` and `Type` remain CLR defaults (`0`), so
  `IsPreset = (MainCategory == 0)` is true when loaded through this ctor. Writer-serialized XML may still contain
  `<MainCategory>`/`<Type>` (reader/writer asymmetry).
- `ProjectData` is deserialized via `XmlSerializer.Deserialize` in `ProjectManagementPresenter.DeserializeProjectData`.

**File extensions [APP]:** `.Y3P` = project zip (flat root); `.Y3S` = single sound/element backup; `.Y3F` = full user-content
backup. Project export uses `ZipFile.CreateFromDirectory` on the project directory (contents at zip root); import extracts to
`Projects/tmp`, deserializes `project.xml`, then moves to `Projects/<project UUID>`.

---

## 8. Numbering and import behaviour

* The wave reference inside `sound.bin` / `element.bin` equals the waveform's `ContentNumber & 0x1FFF` (i.e. `ContentNumber − 8192`
  for user ContentNumbers ≥ 8192; the template ContentNumber `1260` stays `1260`), with block `+0x06` Wave Select = `1`. Both numbers
  have to agree inside the package (gamelan: 8687 / 495; flight: 8721 / 529) **[FILES]**. Factory refs store the factory wave number
  directly with Wave Select `0` **[PRESET/CORPUS]**.
* The device (or the app) assigns its own numbers on import: patches with identical UUIDs and clashing content numbers imported
  without collisions **[HW]**.
* The samples belonging to a waveform are found through `sampleK.xml` (`WaveformNumber` + `KeybankNumber`).

### App creation defaults [APP/FILES]

`ContentFileManager` creates new content from stock templates and fixed placeholder numbers:

| Object | Creation method | Fixed values |
| --- | --- | --- |
| Sound | `CreateSound` | `SoundData.ContentNumber = 4096` (`0x1000`); embedded waveform ContentNumber `1260` (`0x4EC`); copies `StreamingAssets/Sound/sound.bin`; writes name via 100-byte 7-bit field |
| Element | `CreateElement` | `ElementData.ContentNumber = 512` (`0x200`); embedded waveform ContentNumber `1260`; copies `StreamingAssets/Element/element.bin`; writes name via 95-byte 7-bit field |
| Waveform | `CreateWaveform` | standalone ContentNumber `8192` (`0x2000`); copies `StreamingAssets/Waveform/waveform.bin` verbatim; embedded files `waveform0.*`, standalone `waveform.*` |
| Sample | `CreateSample` | writes `sampleN.xml` (`WaveformNumber`, `KeybankNumber`, `DataSize`) and raw `sampleN.bin` from channel PCM |

These exactly match the common catalog placeholders (sound 4096, element 512, waveform 1260) and the stock waveform-record
values `+0x30=26463` / `+0x3C=26464` / `+0x38=38704,44900` (§4). The stock `sound.bin`/`element.bin` templates already contain
waveform reference `1260` at sound `+0x1E8` and element `+0x100`.

### App import/receive/export handling [APP]

- `ContentFileImportModel.DeserializeY3SToContentData` extracts a `.Y3S` zip to `persistentDataPath/tmp`, requires one inner
  subdirectory, looks for `sound.xml` or `element.xml`, reads the display name from `sound.bin` offset `0x08` (100-byte 7-bit field)
  or `element.bin` offset `0x04` (95-byte field), and reads Sound category bytes from `sound.bin` offsets `0x6D`/`0x6E`.
- `SoundDataImportModel.LoadSoundData` / `ElementDataImportModel.LoadElementData` copy content into app content directories,
  then transmit via `ContentDataTransfer.SendSound`/`SendElement`. `GetSoundInfo`/`GetElementInfo` count `waveform*.xml` and
  `sample*.xml` files in the directory.
- `ContentFileManager.UpdateReceivedSound` / `UpdateReceivedElement` / `UpdateReceivedWaveform`: look for the zero-UUID directory
  first, otherwise scan XMLs for a matching `<ContentNumber>`; move the directory to `<root>/<received UUID>` and rewrite `<UUID>`.
  `UpdateReceivedWaveform` also forces `<MainCategory>3`. `UpdateReceivedProject` rewrites project UUID/name/CompatibleVersion/
  CreatedDate and assigns new UUIDs to received element XMLs whose ContentNumber is `> 1479` (`0x5C7`).
- **Duplicate UUID fix before bulk export:** `SoundDataExportModel.ReplaceDuplicateUuids` selects user sounds with
  `ContentNumber >= 4096` and `SubCategory != 15` (Favorite); `ElementDataExportModel` selects `!ElementData.IsPreset`. Grouping
  by UUID, the first item keeps the UUID and each later duplicate gets a new `Guid`, logged and sent to the device with an
  attribute-UUID message followed by a 10 ms delay.

### `SendingProjectPreprocessor` — confirmed [APP]

During project send (`MIDI.ProjectSender.SendProjectTask`), the app queries device sound/element attribute dictionaries and
preprocesses a flat workspace (`Projects/Tmp`) before native transfer:

1. Copies project files flat to workspace; `DeleteElement8` removes the Element 8 sample chain referenced by
   `<Element8SampleNumber>`.
2. `ReplaceUserContentNumber`:
   - User sound chains (`ContentNumber > 0xFFF`) are renumbered starting at **`0x1800`**, rewriting sound XML
     `<ContentNumber>` and matching `project.xml` `<PartNN>SoundNumber` tags (and drum-kit table nibbles in `project.bin`).
   - User element chains (`ContentNumber > 0x1FF`) are renumbered starting at **`0x600`**, rewriting element XML and
     `<ElementN>SampleNumber` tags.
3. `DeleteWorkSpaceFilesFromUuidList`: compares workspace chain UUIDs with device attribute maps. If a chain UUID already exists
   on the device, project references are remapped to the device's existing ContentNumber and the redundant local chain is deleted.
   Waveform numbers are read from `sound.bin` offset **`0x1E8`** (u16 LE) or `element.bin` offset **`0x100`** (u16 LE); failure
   returns `0xFFFF` and deletes the chain directory.
4. `project.bin` patching (`UpdateProjectData`, u16 LE writes):
   - embedded sound-slot waveform field: **`0x0F50 + slot * 0x5C5`** (= slot base `0x0D68 + slot*0x5C5` + sound field `0x1E8`),
     applied for matched part indices `< 9`;
   - separate element waveform table: **`0x4520 + elementIndex * 0x8D`** for matched element indices `< 7`;
   - drum-kit nibble table: **`0x25E + partIndex * 0xF9 + elementIndex * 0x1C`**, four bytes each storing one nibble as
     `nibble + 0x24` (little-endian nibble order); associated sound-slot drum-element wave fields at
     `0x0F50 + trackIndex*0x5C5 + drumElementIndex*0x8D`. Finding drum-kit refs scans project sequence data obtained via
     7-bit-encode / skip `0x5B6F` / decode.
5. Sequential renames: content files matching `sound`/`element`/`waveform`/`sample` are grouped by stem with digits removed and
   renamed `<stem><0..n-1>.<ext>`; sound/element XML `<Order>` is set to `0`.

### Several waveforms in one Sound **[INFERRED, untested]**

The app counts `waveform*.xml` and `sample*.xml`, and project sounds contain multiple active elements, but no corpus sound
references more than one bundled local waveform. The consistent extension is:

* `waveform0.bin`, `waveform1.bin`, … each with its own `ContentNumber` (consecutive numbers work as a guess);
* sample files numbered with one running counter over all keybanks (`sample0`, `sample1`, …) in waveform order, each with its
  `WaveformNumber`/`KeybankNumber` in its XML;
* element *k* wave field = `ContentNumber_k & 0x1FFF` with block `+0x06` Wave Select = `1`; unused elements use `01 00` (current layout).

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
  `8Z33 FactorySet` metadata/parameter images with longest non-`FF` runs ~`0xF15` bytes; sections 3–5 are DSPX09 firmware/parameter
  sections, see `12-dsp-swp70.md`); the app/plugin resources contain only user/demo waveform assets. The runtime path transforms
  `+0x34` into a page-oriented key `+0x34 + ((+0x30 − aligned(+0x28)) >> 11)` and passes it through cache `0x2028F938` →
  `0x2027EA58` → `0x202957A4` → lower-device vtable slot `+0x24` (`0x2029D288`; device object vptr `0x103540F0`/ROM
  `0x203E44F0`, not a vtable base). The previously unresolved low thunks resolve via the low-address alias window:
  `0x203C64B4 → 0x20060400` write16, `0x203C6700 → 0x2006043C` read16, `0x203C65C8 → 0x20060508` status/read32,
  `0x203C6450 → 0x200806DC` RPC wrapper. Controller config at ROM `0x2059AA68` (file `0x55AA68`) is copied to RAM
  `0x1134345C`, giving MMIO base `0x80500000` and status window `0x8056xxxx` (matching Installer `0x8056A0xx`). Physical NDD
  page→flash mapping remains runtime-initialized/unresolved. The 512-byte auxiliary tables are pitch lookup data, not PCM.
  User waves are raw 16-bit PCM. SWP70/DSPX09 resource/loader/register interface: `12-dsp-swp70.md`.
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
2. **`+0x38`:** resolved as a **user content/sample lookup handle**, not a checksum (§4, §11). App-created catalog packages use fixed
   stock-template handles `38704`/`44900` because `CreateWaveform` copies the template verbatim; during CMS import the device
   handler `0x2026504C` overwrites `+0x38` with the sample handle from the sample-metadata map (`0x20267A34`). What remains open is
   the content-backend RPC that allocates/stores that 16-bit handle and whether an arbitrary handle is rejected on import.
3. **Several waveforms** in one Sound: sample file naming and the corrected **eight element blocks** (§6). The old 141-byte/7-element
   model was wrong; 141-byte blocks do exist as an **older eight-block variant** (block type `0x89`). Whether the importer accepts
   multiple local waveform files in one Sound is still untested (project sounds show multiple active elements, mostly factory refs, but
   no sound in the project corpus references more than one bundled local waveform).
4. **Envelope bytes:** AEG/PEG/FEG offsets are mapped for the current 143-byte layout (§6, [STATIC]); the one-byte packing rule
   `(MSB<<7)|LSB` and signed-centred PEG/FEG level interpretation are resolved [PRESET/CORPUS]. Hardware audible validation and
   relative offsets for the older 141-byte layout still need confirmation.
5. **Remaining keybank field semantics:** bit 7 of `+0x05`; exact source/format flag meanings of `+0x07`/`+0x10`; `+0x04`; driver
   meaning of `+0x0C`/`+0x12`/mode-4 fields `+0x11/+0x16..+0x21`; `+0x14` is always zero observed, `+0x22/+0x23` are never read
   (`0xFFFF` sentinel). Downstream driver callback meaning is the main blocker.
6. **Limits:** maximum sample length, accepted sample rates beyond 44.1 kHz, maximum samples per package. The static rate table lists
   accepted rate values (`44100, 22050, 11025, 5513, 5512, 48000, 24000, 12000, 6000, 32000, 16000, 8000, 4000`), but device behavior
   for non-44.1 kHz data is untested.
7. **Stored element head:** **resolved [PRESET/CORPUS]:** the wave u16 is the plain numeric wave number, separate from Element
   Assign (`block+0x05`), Wave Select (`block+0x06`) and probable Group (`block+0x07`); user ref = `ContentNumber & 0x1FFF`.
   What remains open is hardware confirmation for unusual combinations.
8. **App/device import/storage layer:** app-side creation, Y3S/XML/ZIP import, received-content updates, duplicate-UUID fixing and
   `SendingProjectPreprocessor` are mapped (§8; `11-content-catalog-and-app.md` §4/§5); device-side CMS receive/metadata/sample
   handlers and waveform-record generation are mapped (`11-content-catalog-and-app.md` §6). The device has **no XML/zip/Y3S/Y3P
   parser** — the app converts to binary CMS frames. Remaining gaps: content-backend RPC/server behind `0x200806DC`/`0x200827B0`
   (sample-handle allocator and stored content blobs), device content-attribute request/response semantics, exact native
   metadata-frame field offsets, `.Y3F` contents, and hardware impact of element XML/name quirks.
9. **`.Y3P` project format (§13, `16-sequencer-project-engine.md`):** canonical layout, name/bit codec, Song scenes, 11×6 pattern
   slots, `STrk`/`NTrk`/`DTrk` event/step encodings, track blocks/drum-kit overlay and sound/element slot framing are decoded.
   Remaining unknowns: `0x6C..0x73` settings meanings, whether `project+0x69` BPM feeds live tempo on device, 7 TLV records and
   8×7 scale semantics, track header/chord-body roles, short sound slot fields, element slot tail IDs, exact F0 subtype
   normalization/timing grid details.
10. **Project sound-layout variants:** cause of old 141-byte vs current 143-byte element-block variants and the repacking of
    143-byte sounds into `project.bin` full slots; short `0x1E3` sound-file/short-slot variant fields; whether project slot
    repacking is a serializer conversion or stale data. The Program image has no whole-project parser/serializer and stores the
    canonical `0x10D000` buffer in content pools; app handles the file bit-codec.
11. **Project external references:** some project XMLs reference sound/element ContentNumbers not present in the archive (likely
    factory/external installed content); resolution rules are unknown.
12. **Minimal project generation:** whether hardware accepts a template-preserved project with edited name/tempo/slots/Song
    scenes/patterns; app preprocessing can patch waveform/drum references, but full pattern edits/roundtrip need hardware tests.
13. **App-side quirks:** verify effect of `ElementData(XElement)` ignoring `<MainCategory>`/`<Type>`, the element name reader
    decoding only `0x4D` bytes (≈67 ASCII chars) after writing up to 77, `.Y3F` full-backup contents, and native metadata-frame
    field layouts / device content-attribute request-response semantics.
14. **Type-`0x89` 141-byte project layout:** the overlapping wave-u16/next-block-byte packing observed in expansion project
    `soundN.bin` files needs confirmation with edited projects/tools and hardware playback before relying on it; dispatch on
    block type (`0x8B` = 143-byte stride, `0x89` = 141-byte stride observed).

---

## 11. About `+0x38`

In the gamelan record it is `0x4EAC` (20140); in the two channels of a stereo patch it was 36072 and 53005 for audio that differs by about one least-significant
bit between channels, so it was never a smooth statistic. Candidates ruled out on the raw 16-bit PCM: sum of int16 or bytes mod 65536, XOR of
16-bit words, CRC-16 (CCITT, ARC/ANSI, Kermit and similar variants, with common init/xor values), CRC-32 low/high half, Adler-32 low/high half,
peak, RMS, mean magnitude, sum of squares. Static analysis explains why: for user records (`+0x13 == 1`), the **low 16 bits are a
content/sample lookup handle** passed to `0x202DCB2C` → `0x2027F890` (`0x2027F824` → `0x20294FBC` NDD content service); the high
16 bits are discarded. App-created catalog packages copy stock template handles `38704`/`44900` unchanged. **Device-side generation
resolved:** during CMS waveform metadata import, handler `0x2026504C` overwrites `+0x38` with the 16-bit sample handle stored by
`0x20267A34` in the sample metadata map (`inner_node+0x14`), and also patches `+0x0B/+0x30/+0x3C` from the sample byte count
(`DataSize/2−1`, `DataSize/2`). The upstream allocator that assigns that handle lives in the content-backend RPC behind
`0x200806DC`/`0x200827B0` and remains unresolved. In firmware records `+0x38` is `FFFFFFFF`.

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

PC `project.bin` is fixed-size `0x10D001` bytes. `0x0000..0x4DFF` is plaintext header/settings/slots; the
`0x4E00..0x10CFFF` Song+pattern region is **bit-scrambled** in the file and decoded by the app's 7-bit block codec
(one mask/high-bit byte + seven low-7 payload bytes per 8-byte group): `Skip(...,0x5B6F)` for the canonical 0x108000
sequence region and `Skip(...,0x5925)` for the 0x108200 Song+pattern region. Full canonical-format details are in
**`16-sequencer-project-engine.md`**.

Canonical in-RAM buffer is `0x10D000` bytes:

| Range | Contents | Confidence |
| --- | --- | --- |
| `0x0000`–`0x0003` | constant `00 00 00 A8` | [FILES] |
| `0x0004`–`0x005F` | project **name field, 92 bytes**, 7-bit block codec (same codec as text fields), NUL padded; trailing E2 80 8B-like encoded chars are U+200B text | [FILES]/[APP] |
| `0x0060`–`0x0068` | zero | [FILES] |
| `0x0069`–`0x006A` | **u16 LE tempo/BPM** (observed 83..172); firmware consumer not located — live performance model is authoritative | [FILES]/[STATIC-INFERRED] |
| `0x006B`–`0x0073` | small settings bytes (`0x6B=0x40`, variable fields `0x6C..0x72`, `0x73=0`) | [FILES]; semantics partly unresolved |
| `0x0074`–`0x00AB` | **8×7 scale-note table** (56 bytes, MIDI-note rows) | [FILES] |
| `0x00AC`–`0x0244` | **7 TLV records**: `u32 BE length` + payload; lengths `61,62,60,60,60,60,18`; mostly u16 LE parameter arrays | [FILES] |
| `0x0245`–`0x0248` | **u32 BE trackCount = 11** | [FILES]/firmware |
| `0x024C`–`0x0CD2` | **11 track blocks × `0xF5`** (header, 8×28-byte chord/scale bodies, drum-kit nibble overlay at `0x25E + track*0xF9 + elem*0x1C`, `nibble+0x24`) | [FILES]/firmware |
| `0x0D68`–`0x48FC` | **variable sound slots: 9×`0x5C5` + 1 short `0x1E3` + 1 final `0x5C5`** (final full slot holds project element-waveform table at `0x4520 + idx*0x8D`) | [FILES]/firmware |
| `0x48FD`–`0x4900` | `00 00 00 08` element count/header | [FILES] |
| `0x4901`–`0x4CA8` | **8 element slots × `0x75`** (`u32 BE 0x71` length + 113-byte payload; 24-byte coded name at `+4`; tail IDs `+0x6D..0x74`) | [FILES] |
| `0x4CA9`–`0x4DFF` | `0xFF` padding | [FILES] |
| `0x4E00`–`0x4FFF` | **Song header** (`"Song"`, length, scene count, 24-byte scene records with pattern indices/masks) | firmware |
| `0x5000`–`0x10CFFF` | **11 tracks × 6 patterns × `0x4000`** (`STrk`/`DTrk`/`NTrk`, PPQ 480; event/step encodings in doc 16) | firmware |

**Correction:** the earlier “10 contiguous `0x5C5` slots” and “unknown 0x4E00 region” descriptions are superseded. Sound-slot
walk is variable per firmware `FUN_202704C4` (full when slot dword 0 == 0 and `slot+0x159` u16 BE == 8; otherwise short `0x1E3`).
Name fields use the 8-byte block codec, not custom partial masks; trailing `62 00 0B` bytes are encoded text characters.
For older 141-byte-element `sound.bin` files, the `0x5C5` project slot is byte-identical to `sound.bin[0:0x5C5]`; 143-byte
sounds are stored in a repacked form (serializer/stale-data cause still partly unresolved).

### Project sound/waveform pairing

- Sound files inside projects use the three layout variants described in section 6: old/compact 141-byte (146 sounds), current
  143-byte (247), short/DX-like (~`0x1E3`, 26).
- Project-local wave references follow the same rule: **wave XML ContentNumber & 0x1FFF** at the element wave field, with block
  Wave Select `+0x06 = 1` (verified for 334 refs across 212+ sounds; all local ContentNumbers ≥ 8192 so equal to `CN−8192`). 595 refs
  are in `1..8191` with Wave Select `0`, likely factory/external wave numbers.
- All 569 project waveform files: **533 stereo** (`count=2`, 132 bytes, `+0x0B=02`) and **36 mono** (`count=1`, 68 bytes,
  `+0x0B=01`); 1,102 total keybanks/samples. Sample numbering runs in `(waveformN index, keybank)` order in all 40 packs;
  `sampleK.xml` ContentNumber/keybank/DataSize links are complete and consistent.
- All 1,102 project keybank records have rate `44100`, `+0x0F=1` one-shot, `+0x13=1` user, `+0x2C=0`, `+0x34=0`, and **correct
  file-derived lengths**: `+0x30 = DataSize/2 − 1`, `+0x3C = DataSize/2`. This differs from the placeholder `26463/26464` seen in
  most individual catalog packages (`11-content-catalog-and-app.md`), explaining why only 13 of 567 unique project waveform-bin
  hashes match individual catalog waveform bins.
- `+0x38` takes 158 distinct values across 1,102 records; stereo left/right always differ, and the same waveform gets a different
  value in project vs. individual packages. Device CMS import handler `0x2026504C` assigns it from the sample handle in the
  sample-metadata map (`0x20267A34`); the upstream handle allocator remains in the unresolved content-backend RPC.

### Relationship to individual packages

Across the 419 project sounds, 303/419 UUIDs occur in the individual corpus and 116 are project-only (9 packs; 51 in `BLANKFOR.MS`).
Matched sounds are renumbered/reordered/renamed locally: 244/303 have a different XML ContentNumber, 268/303 a different Order, and
only 82/303 have byte-identical `sound.bin`. Sample PCM is heavily reused: 1,078/1,102 sample files match corpus hashes
(1,035/1,059 unique hashes). Project XML `pack_contents` metadata is a roster/bundle list, not an archive manifest: 1,816 roster
entries across the 40 packs contain only 493 sound/element UUIDs present in the archives, while the rest are extra individual
packages associated with the pack.

### Generation/modification notes

Template editing is feasible while preserving a valid project layout:

- Keep `project.bin` exactly `0x10D001` bytes; preserve `0x60..0x4DFF` and the scrambled Song/pattern region unless deliberately
  copying/modifying a valid template. Header dword `00 00 00 A8`, 92-byte coded name at `0x04`, tempo u16 LE at `0x69`
  (inferred), variable sound slots `9×0x5C5 + 1×0x1E3 + 1×0x5C5`, element slots `8×0x75`.
- `project.xml` `PartkkSoundNumber` should match the desired local sound XML ContentNumber; app preprocessing handles content
  renumbering, slot waveform patches (`0x0F50 + slot*0x5C5`, element table `0x4520 + idx*0x8D`), and drum-kit nibbles.
- For custom packages: waveform ContentNumber ≥ 8192, sound element wave field = ContentNumber & 0x1FFF, sample XML
  `WaveformNumber` = waveform ContentNumber, sample numbering in `(waveform index, keybank)` order, and `+0x30 = DataSize/2−1`,
  `+0x3C = DataSize/2` for project-style records.
- Song/pattern region canonical encodings (`Song` scenes, `STrk` 128×70 steps, `NTrk`/`DTrk` VLQ events, drum-kit overlay) are
  documented in `16-sequencer-project-engine.md`; the PC file stores that region bit-scrambled via the 7-bit block codec.
- App-side project send preprocessing is confirmed (§8): it deletes Element 8, renumbers user sounds from `0x1800` and elements
  from `0x600`, remaps/deletes chains already present on the device, patches `project.bin` sound-slot waveform fields
  (`0x0F50 + slot*0x5C5`), element waveform table (`0x4520 + idx*0x8D`) and drum-kit nibble table
  (`0x25E + part*0xF9 + elem*0x1C`), sequentially renames files, and zeroes sound/element `<Order>`.
- PC `.Y3P` export simply zips the flat project directory via `ZipFile.CreateFromDirectory`; import extracts to `Projects/tmp`,
  deserializes `project.xml`, and moves to `Projects/<project UUID>`.
- Building a project completely from scratch is not yet validated: the header region, full settings block, pattern schema,
  element-slot semantics, `+0x38` derivation, external reference resolution, layout-variant selection, and DX short format remain
  unknown. Safest path is template editing plus hardware testing.

The two type-3 archives with project files (`HARD TECHNO 1`, `80KIDZ`) have exactly the same XML/binary structure as type-1
archives; catalog `type` does not imply a different archive format. The other 136 type-3 catalog entries are metadata bundles of
individual sounds (no project archive); see `11-content-catalog-and-app.md`.
