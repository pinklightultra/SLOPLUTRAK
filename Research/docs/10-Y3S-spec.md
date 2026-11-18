# Yamaha SEQTRAK `.Y3S` content packages: format notes

Reverse-engineered from device-made and third-party `.Y3S` files plus the SEQTRAK 2.00.2 firmware image. This is
not an official spec. Everything is little-endian. Offsets are hexadecimal unless noted.

**Confidence tags used throughout**

| Tag | Meaning |
| --- | --- |
| **[HW]** | Confirmed on a real SEQTRAK by importing a patch and listening. |
| **[FILES]** | Seen consistently in several device-made files, not tested by changing it. |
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
* **Loop end is not stored [UNKNOWN].** The only variant that worked looped from the start point to the end of the data.
  Whether `+0x30` (or `+0x3C`) acts as a loop end if shortened is untested (see section 10).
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
| `+0x00` | u8 | key range low | `00` | [FILES] |
| `+0x01` | u8 | key range high | `7F` | [FILES] |
| `+0x02` | u8 | velocity range low | `01` | [FILES] |
| `+0x03` | u8 | velocity range high | `7F` | [FILES] |
| `+0x04`–`+0x07` | 4 B | unknown | `FF 40 00 00` | [UNKNOWN] |
| `+0x08` | u8 | root key (MIDI note) | `3C` (60) | [FILES] factory single-cycle waves: pitch matches this byte |
| `+0x09`, `+0x0A` | 2×u8 | unknown (`40`,`40` = centre values) | `40 40` | [UNKNOWN] |
| `+0x0B` | u8 | channels: 1 = mono, 2 = stereo | `01` / `02` | [FILES] (differs between mono and stereo patches) |
| `+0x0C` | u8 | unknown | `00` | [UNKNOWN] |
| `+0x0D`, `+0x0E` | 2×u8 | unknown | `02 05` | [UNKNOWN] |
| `+0x0F` | u8 | **loop switch** (1 = one-shot, 0 = loop) | `01` | **[HW]** |
| `+0x10`–`+0x13` | 4 B | unknown | `00 00 00 01` | [UNKNOWN] |
| `+0x14`–`+0x1F` | 12 B | zero | | [FILES] |
| `+0x20`–`+0x23` | 4 B | unknown | `00 00 FF FF` | [UNKNOWN] |
| `+0x24` | u32 | sample rate in Hz | `44100` | [HW] 44.1 kHz; other rates untested on device |
| `+0x28` | u32 | zero | `0` | [FILES] |
| `+0x2C` | u32 | **loop start, in 16-sample blocks** | `0` | **[HW]** |
| `+0x30` | u32 | index of last sample (`n − 1`) | | [FILES] |
| `+0x34` | u32 | unknown; 0 in device-made user records | `0` | [UNKNOWN] |
| `+0x38` | u32 | device-written value, differs per channel | | [UNKNOWN] (section 11) |
| `+0x3C` | u32 | sample count `n` | | [FILES] |

**Stereo [FILES]:** two records, identical except `+0x38`. Left channel is keybank 0 (`sample0.bin`) and right is keybank 1.
Both carry the same key and velocity ranges and `+0x0B = 02`.

**Relation of `+0x30` / `+0x3C` to the file [FILES]:** in a patch that stored a whole `.wav` file as its sample, `+0x30` was
`file size ÷ 2 − 1`, so the fields come from the byte length of the sample file, not from the audio's own length.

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
| `+0x28`–`+0x1E7` | Common/part parameters (effects, controllers, etc.) | [UNKNOWN] not decoded |
| `+0x1E8` … | **Element blocks**, 141 bytes each, 7 used | see below |
| `+0x5C4`–`+0x650` | 8th element block, `FF`-filled in every file seen | [FILES] |

Name example: `gamelan midhigh_edit01` is stored as `00 "gamelan"  00 " midhig"  00 "h_edit0"  00 "1"`.

### Element blocks

A Sound has up to 8 elements (Yamaha docs); `sound.bin` stores **7**. Element *k* (k = 0…6) starts at
`0x1E9 + 141 × k` and its bytes follow the SysEx `41 ep xx` address order for most fields: that is the layout in the
seqtrak-docs parameter table (Note Limit Low/High, Velocity Limit Low/High, Pan, the amp-envelope times and levels, and so on).
Checked by pattern, not exhaustively: `40 00 40 40 00 00 7F 01 7F` appears at block offsets `+0x0B…+0x13`
(pan, random pan, alternate pan, scaling pan, XA control, note limit 0–127, velocity limit 1–127) in all seven blocks of
every file, and `04 40 40 18` at `+0x3D…+0x40` (consistent with the envelope velocity-segment and key-follow entries).

**The wave field [FILES]:** a **u16 at `0x1E8 + 141 × k`**, i.e. the last byte before the block plus the block's first byte.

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

### Envelope

The amplitude envelope is part of each element block (attack/decay/release times and levels). The device UI exposes
only **attack and decay** for editing; sustain and release cannot be changed from the device. The simplest way to get a
sustaining patch is to start from a template Sound whose envelope sustains. The exact byte offsets of the envelope
fields inside the block have not been mapped.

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

| Item | Address | Notes |
| --- | --- | --- |
| Offset table | `0x2041157C` | 2024 × u32; wave N's directory entry = `0x2041351C + table[N−1]` |
| Directory | `0x2041351C` | entries `u32 header = count \| flag << 16`, followed by `count` record ids (ids are consecutive) |
| Records | `0x20428B24` | **19,865** records × 64 bytes (the last directory id sits in the four bytes at `0x20428B20`, just before the first record) |

* Wave N = directory entry N, with entry 0 an internal looped-noise wave; Wave List names from seqtrak-docs `waves.csv`. Validated
  against hardware End Points of seven factory sampler waves and by stereo/mono name pairing across the whole list.
* A waveform is **multi-zone**: its entry lists many records (key/velocity ranges); stereo waves have twice as many.
* The firmware record uses the same fields as user records but fills them differently:
  * `+0x2C` = `w12` (16-sample blocks). `16 × w12` equals the hardware End Point + 1 for 5 of 7 factory sampler waves. Because user
    records confirm that this field is the **loop start**, the same reading very probably holds for factory waves.
  * `+0x30` is always `16m − 1`. `+0x34` is a 17-bit value, **[UNKNOWN]**, and does not look like a sample position. `+0x38` and `+0x3C`
    are `FFFFFFFF`.
  * One-shot-looking factory records have `+0x30 + 1 − 16·(+0x2C) = 16`; real loops have at least 80 (the documented minimum Loop Length).
    Single-cycle waveforms (`Saw Square`, `Digi 01`…) have `+0x2C = 0` and a length that is exactly one cycle at the root key.
  * The byte at `+0x0F` is 1 on 99.7% of the records that look one-shot, but a drum (wave 765, Timbale 1) reads 0, so it is not
    a clean "loop off" switch for factory waves.
  * One factory decode is **disputed**: the Sax 1 zone for note 69 decodes to a loop of just 80 samples, which does not match what
    is heard. Factory loop *ends* are therefore not established.
* The factory PCM is not in this image (about 84% of it is `0xFF` filler), and its stored format is unknown. User waves are raw 16-bit PCM.

---

## 10. Open questions

1. **Loop end:** does shortening `+0x30` and/or `+0x3C` end the loop early? (Tests E and F were built but not reported.)
2. **`+0x38`:** device-written, differs between left and right of the same audio. Not a sum, XOR, CRC-16 (common variants), Adler or CRC-32 of the
   file, nor a simple statistic of the samples. The generator copies a template value; whether a wrong value is rejected on import is unknown.
3. **Several waveforms** in one Sound: sample file naming and the 7-versus-8 element limit (section 8).
4. **Envelope bytes:** offsets of attack/decay/sustain/release inside an element block, to allow envelope presets.
5. **Meaning of `+0x04`–`+0x0A`, `+0x0C`–`+0x0E`, `+0x10`–`+0x13`, `+0x20`–`+0x23`** and the factory-only values (`+0x34`, the 0–47 byte at `+0x12`).
6. **Limits:** maximum sample length, accepted sample rates beyond 44.1 kHz, maximum samples per package.
7. **Stored element head:** how the wave u16 relates to Element Assign / Wave Select / Wave Number.

---

## 11. About `+0x38`

In the gamelan record it is `0x4EAC` (20140); in the two channels of a stereo patch it was 36072 and 53005 for audio that differs by about one least-significant
bit between channels, so it is not a smooth statistic. Candidates ruled out on the raw 16-bit PCM: sum of int16 or bytes mod 65536, XOR of
16-bit words, CRC-16 (CCITT, ARC/ANSI, Kermit and similar variants, with common init/xor values), CRC-32 low/high half, Adler-32 low/high half,
peak, RMS, mean magnitude, sum of squares. In firmware records it is `FFFFFFFF`.

---

## 12. Sources and files examined

* **Third-party patch:** `flight_edit01.Y3S`: stereo, whole WAV files stored as sample data, with a hand-added loop that the device did not honour.
* **Device-made:** `gamelan_midhigh_edit01.Y3S` (mono one-shot, clean record) and `Soprano_Sax_edit01.Y3S` (Sound-only, factory wave 395).
* **Firmware:** SEQTRAK 2.00.2 Program image (decompressed).
* **Reference docs:** `jaeggerr/seqtrak-docs` (SysEx parameter table, Wave List) and TweakTrak (`tweaktrak.ibiza.dev`) for the element parameter groups.
* Loop variants A–D (section 1) were produced by editing only record bytes of the gamelan patch and importing each on a unit.
