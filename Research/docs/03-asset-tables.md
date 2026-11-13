# Preset and waveform tables

## 6. Preset ("Sound") table

**Confirmed.** Fixed-size record array, same 1792-byte (`0x700`) layout as a `sound.bin` inside a user-exchange `.Y3S` file (see §9).

- Table location: file offset `0xfbffff` – `0x1338fff`, **2032 records**.
- Indexing: **1-indexed** — e.g. preset #1590 "Soprano Sax" is at array index 1589 (`table_start + 1589*0x700`).
- Record header: `FF 00×6 01 51 00` then the name, null-separated across short fixed fields (e.g. `"Soprano\0 Sax \0"`).
- A multi-element (AWM) voice references up to 4 waveform numbers at roughly 140-byte intervals within the record; for preset 1590 all 4 elements reference wave **395**.
- Firmware records appear to have **one extra leading byte** (likely a slot-valid flag) versus the portable `sound.bin` layout.

## 7. Waveform table

**Confirmed.** Fixed-size 64-byte records, same layout as `waveform0.bin` inside a `.Y3S` file.

- Table location: file offset `0x3e8b20` onward, **2031 records** found contiguously (documented Wave List has 2024 — the small excess may correspond to the two suspect "Recorded Sample" entries at the end of the documented list, or undocumented internal/test slots).
- Indexing: **1-indexed**, consistent with the preset table.
- Confirmed field: sample rate as a `u32` at relative offset `0x28` (verified `0xAC44` = 44100 for every record checked).
- Likely fields (not fully confirmed): `0x30`/`0x34`/`0x38` — candidate loop-start / loop-end / total-length (ascending order holds for wave 395, but not cleanly for wave 396 — treat with caution).
- Records contain **no embedded name strings** — wave names (e.g. "Soprano Sax1") exist only in Yamaha's external documentation/app, not in firmware. Looked for and ruled out.
- Each 64-byte record is metadata only — it does **not** contain the raw PCM. A pointer/offset to the actual sample data has not yet been located (see §10).
