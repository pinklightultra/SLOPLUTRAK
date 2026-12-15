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
- **Sample PCM:** bytes are packed using standard MIDI 7-bit packing (one MSB byte + seven low-7-bit payload bytes, 7→8
  expansion) and sent in receipt-driven chunks of at most **3,000 encoded bytes** per packet (sub-opcode `0x0A`). Chunk 0's
  body starts with a 2-byte big-endian 14-bit **KeybankNumber** (`Body[0]<<7 | Body[1]`) followed by the continuous encoded
  stream; chunk 0 body max 3000 (2-byte keybank + 2998 data), later chunks max 3000 data bytes. Total chunk count is
  `ceil((encodedDataSize + 2) / 3000)`; `b9/b10` carry the 14-bit waveform number.
- **Receive path:** on the PC side the native plugin validates checksum/frame fields, writes project/sound/element/waveform/sample
  files and reconstructs `sampleN.xml`; app-level `UpdateReceived*` then assigns UUIDs/content numbers. On the device side, the
  same frames are rebuilt into binary model/content records rather than XML/zip files (see §6).
- **Open details:** some app `ContentsSender` static selector bytes/rename opcode pairing (`b10=0` vs `b10=4`), content-backend
  RPC/sample-handle allocation, and `.Y3F` contents remain partially inferred/unresolved.

### Fragment framing and reassembly [STATIC]

Frames carry a 4-byte fragment header at frame `B+0x0B..B+0x0E` (two 14-bit values, hi7/lo7 each): bytes 0..1 = total chunk
count/ID, bytes 2..3 = zero-based chunk index. Reassembled body begins at `B+0x0F`. Device `0x20263AFC`:

- requires capacity `>= (index+1)*3000`;
- for index != 0 requires `index == state+0x1BE + 1`, same ID, same 3-byte command;
- copies body to `stateBuffer + index*3000`, updates `state+0x1BC` ID, `+0x1BE` index, `+0x1C0` length;
- returns `0` when `index+1 == total` (complete), `1` when more chunks expected, `10..13` on errors. Intermediate chunks are
  acknowledged with status 0; final chunk is dispatched.
- Single-packet frames use header `00 01 00 00` (id=1,index=0); multi-chunk project/sample frames use
  `(totalChunks, chunkIndex)`.

### Transfer body layouts [STATIC]

- **Send header `b8=2..5` → `0x20267BBC` / `0x20266860`:** body after fragment header:
  `+0..1` countA, `+2..3` countB, `+4..5` countC, `+6..9` 28-bit sampleCount (`b6<<21|b7<<14|b8<<7|b9`), then
  `+10+4*i` 28-bit sample DataSize for each sample. Requires body length `>= 10 + sampleCount*4`; checks model properties
  `0x2018C75C+0x1DC` ID 0x0C nonzero and `+0x2CC` ID 0 == 0 (else status errors 0x09/0x0B); allocates slots via
  `0x2026E024`, checks sample provider count, updates model wrapper `+0x26C`.
- **Project metadata `b8=6` → `0x20267840`/`0x2026590C`:** chunk 0 body has a `0xA2`-byte metadata header then three encoded
  blobs; later chunks continue blobs from body offset 0. Header: `+0x00..0x12` 19-byte packed UUID; `+0x13..0x16` 28-bit order;
  `+0x17..0x7A` 100 bytes (two 50-byte 7-bit strings name/tag); `+0x7B` flags; `+0x7C..0x91` 11×14-bit part refs;
  `+0x92..0xA1` 8×14-bit element refs; `+0xA2..` three concatenated encoded blobs (kinds 1, 9, 8). Blob encoded length =
  `(rawLen/7)*8 + (rawLen%7 ? rawLen%7 + 1 : 0)`. Parser checks remaining payload equals sum of encoded blob lengths, resolves
  14-bit refs through `0x202658BC`, calls `0x2019D9FC`, status via `0x20264BD4`.
- **Sound metadata `b8=7` → `0x20264C68`:** body `+0x00..0x12` UUID, `+0x13..0x16` 28-bit order, `+0x17..0x7A` 100-byte
  name/tag, `+0x7B/+0x7C` flags, `+0x7D..` encoded `sound.bin` (`0x700` raw → `0x800` encoded). Frame total `0x88E`, len14 `0x885`.
- **Element metadata `b8=8` → `0x20264E50`:** same header through `+0x7A`, `+0x7B..+0x7D` three flag bytes (type=2),
  `+0x7E..` encoded `element.bin` (`0x200` raw → `0x24A` encoded). Frame total `0x2D9`, len14 `0x2D0`.
- **Waveform metadata `b8=9` → `0x2026504C`:** same header through `+0x7A`, `+0x7B..+0x7D` flags, `+0x7E..` encoded
  `waveform.bin` (`0x84` raw → `0x97` encoded). Frame total/len14 per app body formula `0x86 + packedLen` / firmware consumes
  remaining body from `+0x7E`.

### Status ack and content-attribute opcodes [STATIC]

Device status/ack builder `0x20264BD4` → `0x201C93E0(b8=1,b9=0x21,b10=0,payload,8,...)`:

```
F0 43 0<dev> 7F 1C 00 0C 0C 01 21 00 <8-byte payload> <chk> F7
```

- Ack payload: `[0]` status mapped through table `0x20581B88` (0/1→0 success/more; 4..12→2..7; 16→0x0C; other→0x7F);
  `[1..3]` echo original header `b8,b9,b10`; `[4..5]` 14-bit current segment/chunk index; `[6..7]` parameter (often 0).
- App plugin `0x18000A040` filters this prefix, rejects `payload[0]!=0`, checks `payload[1..3]` against expected progress, and
  switches on echoed `b8` to advance project/sound/element/waveform/sample chunks.
- Same selector `(01,21,00)` is bidirectional: app `SendInfoAckMessage` payload `[result(0), address[0..2], packetIndex14, 0,0]`
  is handled by firmware `0x20264A58` (checks payload[0]==0, compares address with `state+0xC8..CA`, passes 14-bit index to
  `0x20264644`).

**Content attributes `b8=0x10` → `0x201CA7E8`:** `b9` selects kind: `0` project, `1` sound, `2` element, `3` waveform, `4`
type6 (unmapped). `b10` selects operation:

| b10 | Handler | Payload / effect |
| ---: | --- | --- |
| 0 | `0x2019DA54` | length `0x66`; 14-bit content number + 100-byte packed name → catalog entry `+0x1C`; sound/element also `0x2026F6AC` |
| 1 | `0x2019DAE4` | sequence of 6-byte records `{content# hi7/lo7, 4-byte 28-bit value}`; sets entry `+4` 28-bit field |
| 2 | `0x2019DBD4` | length `0x15`; 14-bit content number + 19-byte packed UUID → entry `+9..+0x1B` |
| 3 | `0x2019DC4C` | 3-byte records `{content# hi7/lo7, bool}`; favorite flags (sound entry `+0x80`, element `+0x82`) and project refs |
| 4 | `0x2019DF00` → `0x2026FE10` | length `0x66`; updates live/model name buffers (project copies `0x58`, sound `0x64`, element `0x58`); project branch checks current project property `0x1B` |

**Special type-0 selectors:** `01 40 00`→`0x201A320C` project remove cascade; `01 41 00`→`0x201A2A10` sound remove;
`01 42 00`→`0x201A2DE8` element remove; `01 43 00`→`0x2019EC6C` waveform remove; `01 21 00`→`0x20264A58` content-info ack;
`01 22 00`→`0x20262420` content-info/attribute request subtype (exact app method unmapped). App `ContentsSender` static selectors:
`+0x08` info ack `(01,21,00)`; `+0x10/+0x18` favorite `(10,01,03)/(10,02,03)`; `+0x20/+0x28/+0x30` removes `(01,40/41/42,00)`;
`+0x38/+0x40/+0x48` UUIDs `(10,00/01/02,02)`; rename/name operations use `b8=10` kinds with `b10=0` vs `b10=4` pairing partially
inferred. Content-info device→app responses use `b8` values `0x0B,0x0C,0x0D,0x0E,0x15`; app replies `SendInfoAckMessage` with
original `b8..b10`.

## 6. Device-side CMS receive and storage architecture [STATIC]

**The device does not parse `.Y3S`/`.Y3P`/XML/zip.** A string/code scan of the Program image found no XML parser, zip/inflate
helpers, or `.Y3S/.Y3P/.Y3F` file paths on the CMS/storage path. The app/native plugin converts packages into fixed binary CMS
SysEx frames; the device reconstructs content records, waveform/keybank records, and sample PCM in its model/storage layer.
`Tag1`/`Tag2` strings appear to remain app/catalog metadata; the device stores compact category/flag bytes instead.

### CMS parser/dispatch frame types

`0x201CD508` → `0x201CD450` dispatches parsed `0x2021E620` events:

| Event type | Frame shape | Handler/dispatch |
| ---: | --- | --- |
| 0 | `F0 43 00 7F 1C <len14> 0C b8 b9 b10 <payload> <chk> F7` | `0x201CA730`: 24-bit `b8\|b9<<8\|b10<<16`; `b8=2..5` send headers `0x20262218`/`0x20267BBC` (project/sound/element/waveform); `b8=6..10` chunked metadata/sample PCM via `0x20262218`/`0x20267514`; `b8=0x10` subcommand switch; special `0x2101/0x2201/0x4001..0x4301` unload/delete handlers; fallback `0x20261C30` |
| 1 | parameter SysEx `F0 43 10 7F 1C 0C ah am al <data> F7` | `0x201CB644` (see `05-midi-sysex.md` §11a) |
| 2 | `F0 43 20 7F 1C 0C <cmd> <hi7> <lo7> ...` | `0x201CBFA0`: cmd 2..5 transfer requests; cmd 6..10/16..20/22 generic attribute/parameter route; cmd 11..15/21/23 content list/attribute queries |
| 3 | short `F0 43 30 7F 1C 0C b8 b9 b10 F7` | `0x201CD374` |
| 5/6/10 | `F0 43 73 01 ...` variants | long/identity-like messages |
| 7 | `F0 7E 7F 06 01 F7` | universal identity request |
| 8/9 | raw `F0 43 00/10 4C ...` fallbacks | fallback messages |

**Chunked metadata/PCM (`0x20263AFC` + `0x20267514`):** payload starts with total chunk count (2×7-bit), chunk index (2×7-bit),
then data; reassembled into `ctx+0x1B4` (3000-byte slots) with sequence/header checks. Final handler by `b8`:

| `b8` | Handler | Content |
| ---: | --- | --- |
| 6 | `0x2026590C` | Project metadata: 19-byte ID, 28-bit field, 100-byte name, flag byte, 11×u16 part sound numbers, 8×u16 element sample numbers, three trailing encoded blobs (kinds 1/9/8) |
| 7 | `0x20264C68` | Sound metadata: common fields + 2 category bytes at `+0x7B/+0x7C` + trailing encoded blob |
| 8 | `0x20264E50` | Element metadata: common fields + 3 bytes `+0x7B..+0x7D` (+ constant 2) + trailing blob |
| 9 | `0x2026504C` | Waveform metadata: common fields + 3 bytes; creates waveform binary and patches keybank records from sample metadata map |
| 10 | `0x202653E4` | Sample PCM chunk: keybank index + waveform ContentNumber, MIDI 7-bit unpack, handed to content model `+0x20` (`0x201A3718` → `0x20276608`, RPC opcode 8) |

**Device content metadata/serialization:** records carry `u16 ContentNumber`, a 4×7-bit 28-bit packed field, 100-byte name,
19-byte UUID/identity blob (16-byte GUID as `ceil(128/7)=19` 7-bit-safe septets, masked `&0x7F` during parsing), and
type/category bytes. Query commands 11–15/21/23 serialize these into records and chunk them in ≤3000-byte packets. The device
never parses textual UUID/XML forms. Type-2 transfer requests validate ContentNumbers against per-kind ranges (project index,
sound `[base,base+count)`, element range, waveform/sample via `0x2026D090`).

### Sample handle map and waveform-record patching

`0x20267A34` records sample metadata in a nested map:

- Outer map at `ctx+0x190`, keyed by waveform ContentNumber (`u16[ctx+0x1AA]`).
- Inner map at outer-node `+0x14`, keyed by keybank index (`u16[ctx+0x1AC]`).
- Inner node `+0x14` = **sample handle (`r5`)**, `+0x18` = **sample byte size / DataSize (`r6`)**.

Waveform handler `0x2026504C` decodes the transmitted waveform blob, then for each keybank patches the 64-byte record at
`4 + 0x40*index`:

- `+0x0B` = keybank/sample count
- `+0x30` = `(DataSize >> 1) − 1`
- `+0x38` = 16-bit sample handle from `inner_node+0x14`
- `+0x3C` = `DataSize >> 1`

Other keybank fields are preserved from the incoming blob. This explains the corrected lengths and varied `+0x38` handles in
project archives versus fixed template placeholders in app-created individual packages. The upstream allocator/meaning of the
sample handle lies in the content-backend RPC and remains unresolved.

### NDD content/storage stack and RPC

- **`0x113434D8`** is the NDD content-storage service singleton (not the CMS parser): slots of stride `0x24`, embedded object
  `base+idx*0x24+4`, spinlock `0x113434F8`; lazy ctor `0x20294CBC` (`ndd.cpp`).
- Service object vtable `0x10354058` (ROM `0x203E4458`); inner device object at `0x11AB72AC+idx*0x0C` with lower vptr
  `0x103540F0` (ROM `0x203E44F0`).
- Lower-device methods: `+0x20` `0x2029D810`, `+0x24` **`0x2029D288`**, `+0x68/+0x6C` test/clear register `0x64`, `+0x74` write
  register, `+0x78` read register, `+0x7C` status/counter, `+0x80` `0x2029CCF4`.
- `0x2029D288` tests `reg 0x7B`, computes `FUN_202B112C(param2,0x10,7) | 0x3000`, and writes registers `0x78..0x7B`; it is a
  virtual method at lower vtable slot `+0x24`, not a vtable base.
- **`0x2027F890(handle16,out)`** → `0x2027F824` → `0x20294FBC(service,handle16,out)`: returns type byte `(attr>>5)&7` and derived
  values; wave parser `0x202DCB2C` requires type 2 and uses `out+8` as sample key. This confirms `+0x38` is a content/sample lookup
  handle.
- Content model object at `CMScontents+0xB10` (`paramBlock+0xA14`), vtable `0x203CEE20`; RPC wrappers call
  `0x203C6450 → 0x200806DC → 0x200827B0` with opcodes including 3,5,6,7,8,9,0xB,0xD,0x1F,0x20 (sample buffer op8, sample count
  op7, content/permission ops). The server/target implementation behind this RPC and the sample-handle allocator are not resolved
  from the Program image.
- **Project files:** no fixed `project.bin` (`0x10D001`) serializer/parser exists in the Program image by string/constant search.
  Device project persistence receives project metadata (`b8=6`, `0x2026590C`) plus encoded blobs (kinds 1/9/8); whether the
  backend parses `project.bin` or stores it opaquely is unresolved.
- **Physical storage:** low thunks resolve to `0x20060400/0x20060508/0x2006043C`; controller config at ROM `0x2059AA68` (file
  `0x55AA68`) copied to RAM `0x1134345C` supplies MMIO base `0x80500000` and status window `0x8056xxxx` (same controller family as
  Installer `0x8056A0xx`). NDD source paths/strings include `ndd_sda_adrs_tbl.cpp`, `ndd_sda_file_tbl.cpp`, `ndd_ndvc.cpp`,
  `ndd_wvctrl_ndf.cpp`, plus allocation/ECC/bad-block tables. Mapping logical NDD page/content keys to physical flash partitions
  and exact controller register semantics remain unresolved.

## 7. What this corpus is useful for

* Regression-testing a Y3S/sound parser against real-world variation (mono/stereo, `sound.bin` vs `element.bin`, expansion
  projects, XML fields).
* Confirming which record bytes are populated in real packages versus the firmware parser's expectations.
* Cross-checking the corrected **eight 143-byte element blocks** and envelope offsets in `10-Y3S-spec.md` §6.
* Understanding app-side generation/import/transfer behavior and distinguishing app-template placeholders from device/project
  outputs.
* Investigating the remaining content-backend RPC/sample-handle allocator and physical NDD/flash mapping.
