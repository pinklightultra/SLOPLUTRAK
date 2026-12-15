# SEQTRAK firmware research

Reverse-engineering notes for the Yamaha SEQTRAK OS (`8Z33OS_.PGM`, firmware V2.00), reorganized into topic-focused documents.

This repository is a working research reference, not a claim that every observation describes runtime behaviour. The source notes distinguish **confirmed**, **likely**, and **speculative** findings. Keep those labels attached to claims when quoting or extending this material.

## Current status

- The update container, LZSS compression, installer validation, and custom recompression pipeline are documented.
- A cosmetic firmware patch was accepted by real hardware, proving the decompress → patch → recompress → checksum → flash workflow.
- The BPM+/BPM− path is traced to the Tempo row in a runtime-built parameter table.
- Tap-tempo build 1 is implemented, offline-tested, and packaged in the original research notes. It is confirmed to work on real hardware.
- Session 5 static analysis corrected the Y3S `sound.bin` element geometry (eight 143-byte blocks) and mapped AEG/PEG/FEG
  envelope offsets; resolved the keybank `+0x2C/+0x30/+0x34/+0x38/+0x3C` roles; mapped the factory wave DB accessors and
  confirmed factory PCM is outside the Program image.
- A local research corpus of official content packages was analyzed for format variation (`11-content-catalog-and-app.md`);
  corpus/package files are not stored in this repository. `.Y3P` project structure, slot mapping, sound-layout variants and
  catalog overlap metrics are documented in `10-Y3S-spec.md` §13.
- Session 5 static trace resolved the live tempo model property (property ID 1 at `Model_PerformanceParameter+0xD8`),
  instruction-level observer/clock update (`60,000,000 / BPM` at `0x2013E8D8`), inbound Tempo SysEx chain, and the CMS
  device-filter behavior (`MIDI Device Number` → filter table). Hardware confirmation of audible tempo changes remains pending.
- Factory PCM is absent from local artifacts; runtime factory lookup is traced to a page-key/cache/block-device path, and the
  updater format is shown to support an optional `Wave` section (absent from the local stock `.PGM`).
- App-side static analysis mapped template-driven content creation, Y3S import/receive/update, `SendingProjectPreprocessor`,
  `.Y3S/.Y3P/.Y3F` handling, and the native file-transfer SysEx framing/chunking protocol (`11-content-catalog-and-app.md` §3–5).
- Full SysEx parameter dispatch trees/handler ABI and coverage are mapped in `05-midi-sysex.md` §11a; DSPX09/SWP70
  firmware/parameter loaders, register map, and effects/tone-generator module architecture are in `12-dsp-swp70.md`.
- Installer/boot decompression, update modes, NOR/NDD storage paths, task/module IPC topology, and alternate task sets are
  documented in `06-flashing-pipeline.md` §10e–10g and `04-runtime-architecture.md` §8i.
- Device-side CMS receive/metadata/sample-frame handlers and waveform-record generation are mapped in
  `11-content-catalog-and-app.md` §6; real panel/control/LED/UI-state architecture is in `13-ui-hmi.md` (replacing the
  earlier demangler-misidentified UI sections).
- High/low voice structures, zone/descriptor parsing, sample-cache/voice-pool/stealing paths, pitch calculation, and the
  corrected driver/commit boundary are documented in `14-voice-sample-engine.md`.
- MIDI router/address-filter/listener dispatch, clock/transport architecture, fragment/body layouts, status acks, and
  content-attribute opcodes are documented in `05-midi-sysex.md` §11c, `07-tempo-and-tap-tempo.md` §11e, and
  `11-content-catalog-and-app.md` §5.
- Sequencer/project architecture (`16-sequencer-project-engine.md`): PC project bit-scramble codec, canonical 0x10D000
  layout, Song/scenes, 11 track blocks/drum-kit overlay, variable sound/element slots, `STrk`/`NTrk`/`DTrk` pattern
  encodings, and playback/transport/mute routing are documented.

## Where to start

| Document | Contents |
| --- | --- |
| [01 — Firmware container and installer](docs/01-firmware-container.md) | Update-file structure, compression overview, installer architecture |
| [02 — Program image and memory map](docs/02-program-image.md) | ARM architecture, load address, sections, ROM/RAM aliases |
| [03 — Preset and waveform tables](docs/03-asset-tables.md) | Sound records, waveform metadata, indexing and unresolved sample pointers |
| [04 — Runtime architecture](docs/04-runtime-architecture.md) | UI dispatch, object construction, parameter access, runtime tables |
| [05 — MIDI and SysEx](docs/05-midi-sysex.md) | Parameter-change format, Tempo address, hardware captures |
| [06 — Firmware flashing pipeline](docs/06-flashing-pipeline.md) | Header fields, checksums, validation, recompression, proven test patch |
| [07 — Tempo and tap-tempo](docs/07-tempo-and-tap-tempo.md) | Session 2–4 trace, Tempo setter, gesture specification, patch implementation |
| [08 — Open questions](docs/08-open-questions.md) | Current research handoff, remaining investigations and next experiments |
| [09 — Tooling](docs/09-tooling.md) | LZSS code, Ghidra setup, address helpers, emulation workflow |
| [10 — Y3S content package format](docs/10-Y3S-spec.md) | Loop fields, keybank records, corrected element geometry and envelope map |
| [11 — Content package corpus and app observations](docs/11-content-catalog-and-app.md) | Package counts/types, file-set variations, corpus waveform anomalies |
| [12 — DSPX09, SWP70, and audio/effects](docs/12-dsp-swp70.md) | DSPX sections/loaders, SWP70 registers, effects architecture, tone-generator modules |
| [13 — UI/HMI architecture](docs/13-ui-hmi.md) | Panel controls, LED/widget tree, listeners, gates, UI state/screens, control-to-parameter map |
| [14 — Voice/sample engine](docs/14-voice-sample-engine.md) | High/low voice structs, zone/descriptor parsing, cache/storage, pitch/commit/driver boundary |
| [15 — Hardware validation test plan](docs/15-hardware-validation.md) | Comprehensive hands-on test list for sound import, format fields, MIDI/SysEx, UI, audio, projects |
| [16 — Sequencer and project engine](docs/16-sequencer-project-engine.md) | Project bit-codec/layout, Song/scenes, track blocks, STrk/NTrk/DTrk events, drum-kit/playback |
| [Research history](docs/research-history.md) | Superseded hypotheses and session findings retained for provenance |

## Confidence and provenance

The source notes use these confidence labels:

- **Confirmed** — supported by multiple independent pieces of evidence or a direct hardware test.
- **Likely** — strong circumstantial evidence, not independently verified.
- **Speculative** — plausible, but should be treated cautiously.

The notes also distinguish static firmware analysis, decompilation, external protocol documentation, and observations made on a physical unit. Static analysis describes the firmware image; it does not by itself prove runtime behaviour.

## Relationship to the protocol reference

The layout is inspired by [jaeggerr/seqtrak-docs](https://github.com/jaeggerr/seqtrak-docs), especially its README-led navigation and topic-oriented `docs/` directory. That repository is a separate, hardware-verified protocol reference; this project focuses on firmware reverse engineering and the tap-tempo patch investigation.

## Source organization

The original working notes were divided by subject. Historical investigations that were later corrected remain in [Research history](docs/research-history.md), with superseded claims explicitly marked in the source. Section labels from the original notes are retained inside documents where they are useful for cross-referencing.

