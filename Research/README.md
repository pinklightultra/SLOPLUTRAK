# SEQTRAK firmware research

Reverse-engineering notes for the Yamaha SEQTRAK OS (`8Z33OS_.PGM`, firmware V2.00), reorganized into topic-focused documents.

This repository is a working research reference, not a claim that every observation describes runtime behaviour. The source notes distinguish **confirmed**, **likely**, and **speculative** findings. Keep those labels attached to claims when quoting or extending this material.

## Current status

- The update container, LZSS compression, installer validation, and custom recompression pipeline are documented.
- A cosmetic firmware patch was accepted by real hardware, proving the decompress → patch → recompress → checksum → flash workflow.
- The BPM+/BPM− path is traced to the Tempo row in a runtime-built parameter table.
- Tap-tempo build 1 is implemented, offline-tested, and packaged in the original research notes; **it has not yet been flashed or hardware-tested**.
- The highest-value next experiment is to verify that `set_param(mgr, 0x29, bpm)` changes the actual sequencer tempo on hardware.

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
| [08 — Open questions](docs/08-open-questions.md) | Remaining investigations and next experiments |
| [09 — Tooling](docs/09-tooling.md) | LZSS code, Ghidra setup, address helpers, emulation workflow |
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

