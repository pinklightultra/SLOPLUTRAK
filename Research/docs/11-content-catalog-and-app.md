# Content package corpus and app observations

This note records format facts learned from a local research corpus of official SEQTRAK sound packages and expansion
projects, plus static inspection of the Windows app. The corpus was assembled for personal format research and is not
included in this repository. **Collection mechanics and client configuration are intentionally omitted** from this document.

**Confidence:** package layouts and counts below are **[FILES]** unless marked otherwise; firmware parser conclusions are
**[STATIC]** and live in `10-Y3S-spec.md`.

## 1. Sound-package corpus

A local corpus of **6,486 individual sound packages** was examined. The catalog `type` field maps as:

| Catalog `type` | Kind | Packages | With waveform + sample | Factory-wave/parameter only |
| --- | --- | ---: | ---: | ---: |
| 1 | Drum | 4,662 | 4,661 | 1 |
| 2 | Synth (AWM) | 366 | 298 | 68 |
| 3 | DX (FM) | 34 | 0 | 34 |
| 4 | Sampler | 1,424 | 1,424 | 0 |
| **Total** | | **6,486** | **6,383** | **103** |

File-set patterns observed across the corpus:

| Pattern | Count | Notes |
| --- | ---: | --- |
| `sound.bin/.xml` + `waveform0` + stereo `sample0/1` | 4,630 | Drum/Synth/Sampler packages |
| `sound.bin/.xml` + `waveform0` + mono `sample0` | 329 | mono Drum/Synth |
| `sound.bin/.xml` only | 103 | factory-wave-only patches (68 Synth, 34 DX, 1 Drum) |
| `element.bin/.xml` + `waveform0` + stereo `sample0/1` | 1,382 | Sampler packages use `element.*`, not `sound.*` |
| `element.bin/.xml` + `waveform0` + mono `sample0` | 42 | mono Sampler |

### Waveform/sample observations

* Every waveform file in the sample-bearing corpus (`6,383` files) has **two keybank records** (`waveform count = 2`), both
  with `channels = 2`, `rate = 44100`, `loop_switch = 1` (one-shot), and `loop_start = 0`.
* The waveform metadata files are highly reused: the 6,383 catalog `waveform0.bin` files collapse to only **128 unique
  SHA-256 hashes**, while the sample PCM differs per package.
* Across the corresponding 12,766 keybank records, the common metadata values are:
  - `+0x30 = 26463`, `+0x3C = 26464`: **6,254 packages**
  - remaining 129 packages use values matching the actual sample length (for example `47625/47626`, `592702/592703`).
  - Thus in most catalog packages **`+0x30`/`+0x3C` do not describe the sample file length**; the actual byte length is in
    `sample*.xml` `<DataSize>` and the file itself. Do not use `+0x3C` to derive sample length for catalog packages.
* The catalog XML often carries shared/placeholder content numbers:
  - waveform XML `<ContentNumber>` = `1260` in 6,254 packages (72 distinct values overall);
  - `sound.xml` `<ContentNumber>` = `4096` in 4,874 packages (112 distinct values overall);
  - `element.xml` `<ContentNumber>` = `512` in 1,381 packages (31 distinct values overall).
  The package UUIDs remain distinct; content numbers are reassigned on import. This is consistent with the import behaviour
  noted in `10-Y3S-spec.md` §8.
* XML still carries useful metadata (`Name`, `Tag1`, `Tag2`, `MainCategory`, `SubCategory`, `Commercial`, `Favorite`) and links
  `sampleK.xml` via `<WaveformNumber>` + `<KeybankNumber>` + `<DataSize>`.
* App-side static analysis shows these sample-bearing packages match the app's template-driven creation path (`CreateSound`/
  `CreateElement`/`CreateWaveform` fixed placeholder numbers and copied stock waveform template), while `.Y3P` project archives
  carry minimal XML, corrected waveform lengths, and locally renumbered/renamed/reordered content. See §3/§4.

## 2. Expansion project packs

A local corpus of **40 expansion project archives** (`.Y3P`) was also examined:

- 38 are catalog type 1 and 2 are catalog type 3. The two type-3 archives have the same structure as type-1 archives;
  catalog `type` is not an archive-format discriminant.
- Each archive contains flat-root numbered `waveformN.bin/.xml`, `sampleN.bin/.xml`, `soundN.bin/.xml`,
  optional `elementN.bin/.xml`, plus fixed-size `project.bin` (`0x10D001`) and `project.xml`.
- Extracted project content: **419 sound pairs, 236 element pairs, 569 `waveform*.bin` files and 1,102 `sample*.bin` files**
  across the 40 packs. Full structure/layout notes are in `10-Y3S-spec.md` §13.
- The 569 waveform files collapse to **567 unique SHA-256 hashes** (two duplicate pairs). Only 13/567 unique project
  waveform-bin hashes match individual-corpus waveform hashes—mostly because project records carry corrected file-derived
  lengths while most individual catalog packages have placeholder lengths. (Compared with the 298 sample-backed Synth packages
  alone, 563/567 are absent.)
- Project waveforms are 533 stereo and 36 mono. Their 1,102 keybank records all have `+0x30 = DataSize/2 − 1` and
  `+0x3C = DataSize/2`, unlike the individual-corpus placeholder anomaly.
- Project sounds overlap heavily with individual sounds: **303/419** project sound UUIDs occur in the individual corpus,
  116 are project-only; 244/303 matched sounds have a different XML ContentNumber, 268/303 a different Order, and only
  82/303 have byte-identical `sound.bin`. Sample PCM reuse is very high: 1,078/1,102 project sample files match individual
  sample hashes (1,035/1,059 unique hashes).
- `pack_contents` in catalog metadata is a roster/bundle list, not a zip manifest: across the 40 project archives it lists
  1,816 entries, of which only 493 sound/element UUIDs are in the zips; the other 1,323 are extra associated individual packages.
- The remaining **136 catalog entries are type-3 sound collections with no project archive**. They are metadata bundles solely:
  each lists 8–59 `pack_contents` (4,733 unique sound UUIDs total, all present in the individual corpus; 3,477 Drum,
  1,074 Sampler, 182 Synth, no DX). These UUIDs are disjoint from the 40 project packs' roster UUIDs and cover the remainder of
  the 6,486 individual packages. Presence of a project archive flag/file—not catalog `type`—determines whether a `.Y3P`
  project exists.

## 3. Stock app / template assets

Static inspection of the Windows app (Unity 2022.3 with IL2CPP and native plugins for firmware update, MIDI/file transfer,
and audio) shows that it ships stock template assets under its streaming assets:

| Asset | Size | Notes |
| --- | ---: | --- |
| `Sound/sound.bin` | 1,792 B | first element wave field at `0x1E8` = `1260` (`0x4EC`) |
| `Element/element.bin` | 512 B | wave field at `0x100` = `1260` (`0x4EC`) |
| `Waveform/waveform.bin` | 132 B | `count=2`; both records `+0x13=1`, `+0x30=26463`, `+0x3C=26464`; `+0x38 = 38704` (keybank 0), `44900` (keybank 1) |
| `Waveform/sample0.bin`, `sample1.bin` | 377,502 B each | stock template samples |

App `ContentFileManager.CreateSound` / `CreateElement` / `CreateWaveform` copy these templates verbatim and assign fixed
placeholder ContentNumbers: Sound `4096`, Element `512`, embedded waveform `1260`, standalone waveform `8192`. `CreateWaveform`
never recalculates keybank metadata, which directly explains the catalog-corpus placeholder values (`sound=4096`,
`element=512`, waveform `1260`, `+0x30=26463`/`+0x3C=26464`, fixed `+0x38` handles) rather than being a device-generated
anomaly. Album/package XMLs emitted by the app's `XmlSerializer` paths also look different from the minimal XMLs inside
`.Y3P` project archives.

These assets are clean layout references for the portable `sound.bin`/`element.bin`/`waveform.bin` structures documented in
`10-Y3S-spec.md`. Client configuration/collection mechanics are intentionally not reproduced here.

## 4. App content creation/import/export pipeline [APP]

- **Creation:** `ContentFileManager.CreateSound` / `CreateElement` copy the stock binary and write names via 7-bit packed
  fields (`sound.bin` offset `0x08` size 100; `element.bin` offset `0x04` size 95). `CreateSample` writes `sampleN.xml`
  (`WaveformNumber`, `KeybankNumber`, `DataSize`) plus raw channel PCM without WAV headers. `CreateWaveform` writes
  `waveform0.*` for sound/element-embedded waveforms and `waveform.*` for standalone waveforms.
- **XML parsing defaults:** `ContentData(XElement)` supplies defaults for missing ContentNumber/UUID/Order/Name/Tags/Commercial;
  `SoundData` parses MainCategory/SubCategory/Type/Favorite; `WaveformData` defaults MainCategory to 3; `ElementData` parses
  only SubCategory/Favorite and leaves MainCategory/Type at `0`, making `IsPreset` (`MainCategory == 0`) true for elements
  loaded through that ctor. `ProjectData` is deserialized via `XmlSerializer`.
- **Y3S import/backup:** `DeserializeY3SToContentData` extracts to `persistentDataPath/tmp`, requires one subdirectory and
  `sound.xml`/`element.xml`, reads the display name from the binary, and Sound categories from `sound.bin` offsets
  `0x6D`/`0x6E`. `LoadSoundData`/`LoadElementData` copy content into app directories and send via `ContentDataTransfer`.
- **Received-content placement:** `UpdateReceivedSound`/`UpdateReceivedElement`/`UpdateReceivedWaveform` locate the zero-UUID
  or matching ContentNumber directory, move it to `<root>/<received UUID>` and rewrite `<UUID>`; waveform update forces
  `<MainCategory>3`. `UpdateReceivedProject` rewrites UUID/name/CompatibleVersion/CreatedDate and gives new UUIDs to element XMLs
  with ContentNumber `>1479`.
- **Duplicate UUID fix before bulk backup:** `ReplaceDuplicateUuids` operates on user sounds (`ContentNumber >= 4096`,
  `SubCategory != 15`) and elements (`!IsPreset`); groups by UUID, keeps the first, assigns new Guids to later duplicates,
  sends device attribute UUID updates, and delays 10 ms between them.
- **Project send preprocessing:** `SendingProjectPreprocessor` works in `Projects/Tmp`: deletes Element 8, renumbers user
  sounds from `0x1800` and elements from `0x600`, remaps/deletes chains already present on the device using content-attribute
  maps, patches `project.bin` waveform/drum-kit fields, renames content files sequentially, and zeroes sound/element `<Order>`.
  Full offsets and rules are in `10-Y3S-spec.md` §8/§13.
- **File extensions/PC project handling:** `.Y3S` single sound/element backup; `.Y3P` project zip (flat project directory,
  exported with `ZipFile.CreateFromDirectory`, imported by extracting to `Projects/tmp`, deserializing `project.xml`, moving to
  `Projects/<UUID>`); `.Y3F` full user-content backup.

## 5. Native `FileTransferOverMidiPlugin` protocol [NATIVE]

The Windows native file-transfer plugin implements a receipt-driven SysEx streaming protocol:

- **API types:** `FTOMPluginSendFiles(type, number, dir, soundCount, elementCount, waveformCount, sampleCount)` with
  `0=project`, `1=sound`, `2=element`, `3=waveform`; matching receive/cancel/callback APIs exist.
- **Request frame (app→device):** 10 bytes:
  ```
  F0 43 20 7F 1C 0C [type] [num_hi7] [num_lo7] F7
  ```
  with request type mapping project `0→2`, sound `1→3`, element `2→4`, waveform `3→5`.
- **Send header:** starts `F0 43 00 7F 1C` + two 7-bit length bytes + `0C` + type byte (`2..5`), ContentNumber as two 7-bit
  bytes, `00 01 00 00`, sound/element/waveform count pairs, sample count as four 7-bit bytes, then each sample's XML
  `<DataSize>` as four 7-bit bytes (28-bit). Header length is `0x1B + 4*sampleCount`; checksum is two's-complement modulo 128
  over command/data bytes from the command byte through the sample-size table, followed by `F7`.
- **Metadata:** XML is read with Windows XmlLite; filename rules map to `project.ext`, unnumbered `sound/element/waveform.ext`
  for the current type, numbered `soundN/elementN/waveformN.ext` otherwise, and `sampleN.ext`. Metadata packets use sub-opcodes
  such as `7`, `8`, `9` for ContentNumber/UUID/Name/Order/Tags/categories/waveform-number/keybank/DataSize.
- **Sample PCM:** bytes are packed using standard MIDI 7-bit packing (one MSB byte + seven low-7-bit payload bytes, 7→8 expansion)
  and sent in receipt-driven chunks of at most **3,000 encoded bytes** per packet (sub-opcode `0x0A`), with total chunk count,
  chunk index, waveform number/keybank fields on the first chunk, modulo-128 checksum and `F7`.
- **Receive path:** validates checksum/frame fields, writes project/sound/element/waveform/sample XML and binaries, decodes
  7-bit-packed PCM back to raw bytes, and reconstructs `sampleN.xml` (`WaveformNumber`, `KeybankNumber`, `DataSize`). App-level
  `UpdateReceived*` then assigns UUIDs/content numbers.
- **Open details:** exact field-by-field offsets of native metadata frames, complete device content-attribute request/response
  payloads, and `.Y3F` contents were not fully enumerated.

## 6. What this corpus is useful for

* Regression-testing a Y3S/sound parser against real-world variation (mono/stereo, `sound.bin` vs `element.bin`, expansion
  projects, XML fields).
* Confirming which record bytes are populated in real packages versus the firmware parser's expectations.
* Cross-checking the corrected **eight 143-byte element blocks** and envelope offsets in `10-Y3S-spec.md` §6.
* Understanding app-side generation/import/transfer behavior and distinguishing app-template placeholders from device/project
  outputs.
* Investigating the remaining `+0x38` project-handle generator and content-number rewriting/device attribute behavior.
