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

- `Sound/sound.bin`
- `Waveform/waveform.bin`
- `Waveform/sample0.bin`, `Waveform/sample1.bin`

These are useful as clean layout references for the portable `sound.bin`/`waveform.bin` structures documented in
`10-Y3S-spec.md`. The app also implements the catalog-side packaging/import rules and content-number assignment; those
rules are not present in the Program image (see `10-Y3S-spec.md` §10). Client configuration and transport details are
intentionally not reproduced here.

## 4. What this corpus is useful for

* Regression-testing a Y3S/sound parser against real-world variation (mono/stereo, `sound.bin` vs `element.bin`, expansion
  projects, XML fields).
* Confirming which record bytes are populated in real packages versus the firmware parser's expectations.
* Cross-checking the corrected **eight 143-byte element blocks** and envelope offsets in `10-Y3S-spec.md` §6.
* Investigating how the app/importer assigns `+0x38` content handles and content numbers, which is still outside the Program
  image.
