# MIDI and SysEx

## 9. Live hardware MIDI capture (user-provided, confirmed)

Real SysEx traffic captured from a running unit while pressing panel buttons. Genuinely new data — not present in the public MIDI Data List or in seqtrak-docs (which had explicitly left button-broadcast behavior untested).

- **Record button** broadcasts a clean, isolated message on every press/release edge: address `01 10 21`, value `01` on press, `00` on release. One message per edge, no noise. This is the cleanest observed signal of anything captured so far — a strong candidate trigger for any tap-tempo gesture, external or internal.
- **Tempo** (`30 40 76`, our documented address) fires live on real hardware when BPM− is pressed: captured sequence `0x5B→0x5A→0x59` (91→90→89), a clean one-step-per-press decrement, confirming the documented SysEx format end-to-end on real hardware.
- **Addresses `01 10 2D`, `01 10 2E`, `01 10 36`** also appear on both Page-press and BPM-press captures, with multi-byte payloads. These look like generic UI/display-state telemetry (possibly “active page index”) rather than anything button- or tempo-specific — noisy, deprioritized.
- The `01 10` block itself does **not** appear in the documented “Parameter Base Address” table (System/Bulk Control/Project Common/Project Track/Sound Common/.../SAMPLER Sample) — it's an undocumented address space, likely ephemeral/live transport-and-UI state rather than a saveable project parameter.

**Negative result, worth recording:** searched the full 64 MB image for both confirmed address triples (`01 10 21` and `30 40 76`) as contiguous literal bytes. Tempo: zero hits anywhere. Record: 4 hits, all confirmed false positives (coincidental matches inside real ARM32 instruction encodings in the early, non-Thumb part of the code region). Conclusion: the firmware does **not** store these wire-format addresses as contiguous byte triples; the big dispatchers (§8a/8b) key on a compact single-byte internal ID (0–75ish), so there must be a translation step between wire address and internal ID that isn't a simple 3-byte table — possibly split fields (block ID as one unit, offset as another) or a computed mapping rather than a flat lookup. 2-byte block-ID searches (`01 10`, `30 40` in both byte orders) were tried and are far too common (hundreds to thousands of hits) to isolate anything without a better-constrained search. Not pursued further for now.

## 11. MIDI / SysEx protocol (external reference, confirmed)

From the official MIDI Data List PDF, independently corroborated by jaeggerr/seqtrak-docs (hardware-verified round trips):

- **Parameter Change:** `F0 43 1n 7F 1C 0C ah am al dd...dd F7`
- **Tempo** lives in the "Project Common" block: `ah=30 am=40 al=76`, 2 data bytes, 14-bit value split as 7-bit MSB/LSB (`value = (byte1<<7)|byte2`), range 5–300, default `00 78` = 120.
- Example, 120 BPM: `F0 43 10 7F 1C 0C 30 40 76 00 78 F7` — confirmed working on real hardware by a third party.
- Firmware code path now traced in full, session 2–3 — see §11b/§11c below.

### Firmware note — Tempo receive/emit paths and CMS device filter [STATIC]

- **Internal manager publishing** (`set_param(mgr, 0x29, bpm)`) writes through the embedded producer port at `mgr+0x3C` with
  default **source 1** (`stream_mms_sink`), goes through router `0x20135F84`, and bypasses the CMS device filter
  (`source == 1` is accepted immediately).
- **External MIDI input** uses the function `0x201126B4` / task `0x20091A28` (external MMS/I/O bridge) type-4 port bound to
  `stream_mms_sink` with default source byte **4**. It passes the CMS device filter at `0x201CD508`.
- **CMS device filter** byte is at `CMScontents+0x818` (`paramBlock+0x71C`), derived from **"MIDI Device Number"** property
  ID `0x1C` (`0x2018C6AC` group `+0x78`, descriptor table `0x104EF0D4`, default `0x10`). Selector table `0x103804E0` maps:
  - `0..15` → filter matches that device nibble
  - `0x10` → `0x7F` = accept all devices
  - `0x11` → `0xFF` = reject (unless parsed device byte is `0xFF`, which is always accepted)
  The filter setter `0x201CA6D4` is reached via `0x201A43F8` (tail branch at `0x201A4418`), triggered by observer
  `S+0xE0` (slot 2 `0x20197E9C` → `0x201C6900`) on property ID `0x1C` notification. Runtime settings reset
  `0x202586D8(P3, notify=1)` applies defaults; exact boot ordering vs. external MIDI arrival remains a dynamic check.
- Detailed Tempo chain and addresses: `07-tempo-and-tap-tempo.md` §11e.
