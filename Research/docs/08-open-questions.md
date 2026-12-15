# Open questions and next steps

## Session 5 research handoff (current)

Use this section first. Detailed session 1–4 notes remain below for provenance; several of their items are now resolved.

### What changed in this pass

- **Corrected `sound.bin` geometry (`10-Y3S-spec.md` §6):** eight element blocks of **143 bytes (`0x8F`)**, starting at
  `0x15C`; wave u16 at `block + 0x8C`. AEG/PEG/FEG field offsets are mapped (static analysis).
- **Corrected preset/wave tables (`03-asset-tables.md`):** preset table starts at `0xFC0000` (the earlier `0xFBFFFF`
  "leading byte" was an off-by-one); wave DB header is at ROM `0x20411568`, 2,025-entry offset table, 19,865 records, and
  auxiliary 512-byte pitch lookup tables are not PCM.
- **Keybank record semantics (`10-Y3S-spec.md` §4):** `+0x2C` loop start; `+0x30` playback/loop end; `+0x3C` never read by
  the parser/voice setup; `+0x38` is a low-16-bit user content/sample lookup handle (not a checksum); `+0x34` is the factory
  sample key/offset; `+0x13` selects factory/user data source.
- **Factory wave access path:** header/accessor chain and runtime sample-cache lookup identified; factory PCM confirmed
  absent from the Program image.
- **Content corpus format (`11-content-catalog-and-app.md`):** package/type counts, `sound.bin` vs `element.bin` layouts,
  all corpus waveforms stereo/44.1 kHz/one-shot, and the catalog `+0x30=26463`/`+0x3C=26464` metadata anomaly.
- **Tempo/MIDI:** session-5 static trace finds the live tempo property (`Model_PerformanceParameter+0xD8`, property ID 1),
  its clock consumer (`60,000,000 / BPM` at `0x2013E8D8`), and the inbound Tempo SysEx consumer chain
  (CMS parser → `0x201D903C` → property 1 → BPM-handler observer); see `07-tempo-and-tap-tempo.md` §11e. A static CMS
  device-filter conflict remains for external MIDI vs. the hardware-confirmed public behavior.

### Highest-priority open questions

1. **Hardware validation of Y3S end/loop edits:** shorten `+0x30` (and separately `+0x3C`) in a known working patch, then
   import and listen. Static analysis predicts `+0x30` controls loop/playback end and `+0x3C` is ignored, but this needs
   [HW] confirmation (tests E/F).
2. **Hardware validation of mapped envelopes:** edit AEG/PEG/FEG bytes at the documented offsets and verify audible changes;
   decode the exact signed scaling of compressed PEG/FEG level bytes.
3. **Import/storage layer outside the Program image:** where `.Y3S`/XML/ZIP extraction happens, how it assigns `+0x38`
   content handles, `+0x2C`/`+0x30` fields, and content numbers. The Program image only reads these values.
4. **Factory PCM location/format:** the runtime path is traced (`+0x34` page key with parser arithmetic → cache
   `0x2028F938`/`0x113D0268` → `0x2027EA58` → `0x2027E9D8` → `0x202957A4` → block-device vtable `0x2029D288`), but terminal
   low-level thunks/runtime RAM mappings are unresolved from the Program image alone. Local stock artifacts contain no factory
   PCM and no `Wave` updater section; the updater format does support an optional `Wave` section (`06-flashing-pipeline.md` §10a).
   Closing this needs a complete package with a Wave section or a device flash dump plus dynamic storage tracing. Do not keep
   searching the Program image for PCM.
5. **Remaining keybank fields:** semantic names for `+0x04`, `+0x05`, `+0x07`, `+0x0C`, `+0x10`, `+0x11`, `+0x12`, `+0x14`,
   `+0x22/+0x23`, and the alternate `+0x0E == 4` branch fields.
6. **Multiple waveforms per Sound:** test the proposed `waveform0/1`, sample counter, and eight-element-block layout on
   hardware; confirm whether sample file naming is as inferred.
7. **Tempo / tap-tempo follow-ups:** the live tempo property (`+0xD8`, property ID 1), clock consumer, and inbound Tempo
   parser/dispatch to that property are mapped statically (`07-tempo-and-tap-tempo.md` §11e). Still open: confirm the
   property-setter observer callback path at instruction level; determine whether the live clock immediately re-schedules on
   mid-playback tempo changes; resolve the CMS device-filter conflict between static `source=4` behavior and the
   hardware-confirmed external Tempo SysEx case; final hardware confirmation of the property-level behavior (U3).
8. **Limits and rates:** test non-44.1 kHz sample rates, max sample length, max waveforms/samples per package; static rate
   table lists `44100, 22050, 11025, 5513, 5512, 48000, 24000, 12000, 6000, 32000, 16000, 8000, 4000`.
9. **App packaging/import rules:** statically inspect the Windows app's non-secret packing/import logic for content-number
   rewriting and XML handling (acquisition/auth details intentionally omitted).
10. **Expansion `.Y3P` project format:** basic structure is decoded (`10-Y3S-spec.md` §13), but remain open: post-name
    header blob `0x04..0x5F`, full settings block `0x60..0xD67`, arrangement/pattern region `0x4E00..0x10D000`, source/cause
    of old 141-byte vs current 143-byte sound layouts and project slot repacking, DX/FM short-record format, element-slot
    semantics, external ContentNumber resolution, `+0x38` derivation in project records, and whether hardware accepts a
    template-preserved project with edited name/tempo/slots.

### Working rules for new agents

- Read `10-Y3S-spec.md` §4/§6 before editing any `sound.bin`/`waveform*.bin`; the 141-byte/7-element model is obsolete.
- Label static findings `[STATIC]` / `[STATIC-INFERRED]`; do not upgrade them to `[HW]` without a device test.
- Do not commit firmware, catalog packages, samples, or downloaded copyrighted content to this repository.
- Do not include catalog acquisition credentials/endpoints or downloader instructions in research notes.

---

## 12. Open questions / next steps (session 1–4 log)

1. ~~Does any button/panel press broadcast over MIDI at all?~~ **Answered (§9): yes.** Record and BPM± both confirmed live.
2. ~~Trace `FUN_203b5e60` and `FUN_203ba090`~~ **Done (§8c/8d): both confirmed generic tree/event utilities, not tempo-specific.**
3. ~~Find the caller of `FUN_2011c1b4` / `FUN_2011b910`~~ **Done (§8f): fully traced, both callers found (ARM-mode bug fixed). Dead end for going further up this chain — `FUN_2011b81c`/`FUN_2011b844` are themselves unreachable statically.**
4. ~~Find the caller(s) of `FUN_2022e044`; find other callers of `FUN_201c8fa8`; check neighboring entries for pattern consistency.~~ **All resolved across sessions 1–3 — see §8h/§11b/§11c.** **Session 4 update:** `0x10349D10` is a text-accessor vtable (§11d-3); the Tempo chain is resolved differently, via the parameter table and the BPM handler (§11d). Current top priority: §11d-11.
5. **Corrected by session 3 (§11b/§11c), not a hard boundary after all:** `0x10000000`–`0x1FFFFFFF` is on-chip SRAM/TCM, but the specific range `0x10000000–0x105fdaf8` is a plain ROM→RAM boot copy (source ROM `0x20090400`) and **is statically readable** via `ROM = RAM - 0x10000000 + 0x20090400` — proven correct against already-decompiled code. Code relocated here for execution speed was never actually unreadable, just at a different address than expected. Still genuinely unreadable: the zero-filled `0x11000000+` BSS region (no ROM source exists), and any data a registration/constructor call *writes* into this copied range after boot (its post-boot state isn't in ROM, only whatever placeholder was there at copy time).
6. Panel-control name table (`0x3ad52c`), `Port_Ebs*` strings, the `"Tempo"` display string, `sysExParam`, `bluetooth_midi_adapter.cpp`, `rtg_if_message.cpp`, and the MIDI-blocked strings are all confirmed to have **zero static cross-references** in *both* ARM and Thumb mode, full-image — per §8e, this was considered closed in session 3, but **session 4 withdrew that** (§11d-1 #4): with the RAM mirror loaded in Ghidra these strings and tables *are* statically referenced.
7. **Find the pointer from a 64-byte wave record to its actual PCM data** — **session 5 update:** factory records resolve through opaque `+0x34` keys into runtime sample-cache manager `0x2028F938` → `0x2027EA58`; PCM is confirmed absent from the Program image. External storage/format remains open (`10-Y3S-spec.md` §9).
8. **Confirm or refute the loop-point field guesses** — **session 5 update:** static parser shows `+0x2C` = loop start, `+0x30` = playback/loop end, `+0x3C` never read, `+0x38` = low-16-bit user content handle, `+0x34` = factory key. Hardware test E/F for shortening `+0x30` is still pending (`10-Y3S-spec.md` §4/§10).
9. ~~Installer checksum/validation beyond the Boot-only helper~~ **Answered (§10): fully traced and confirmed on real hardware. Checksum is a little-endian uint32 at header `+0x40`, equal to the sum of all decompressed bytes mod 2³².**
10. **Ghidra jump-table recovery is a known dead end** (§8f) — confirmed via external research to be a structural Ghidra limitation (JumpBasic path-meld algorithm), not a settings fix. Don't spend time looking for a Ghidra option to fix it.
11. **[Tempo-set function: FOUND (§11d-8). Button handler for BPM±: FOUND. Still open: the synth-pad event hook and a time source — see §11d-11.]** *Original item:* find the tempo-set function and the button-event dispatcher, toward a tap-tempo patch. The flashing pipeline is now proven end-to-end (§10), so this is the actual goal going forward. BPM− is confirmed (§9) to produce clean one-step Tempo SysEx on real hardware, so a setter function exists and is reachable from the panel-button handler — find it, then find where button events are dispatched (a long-press or an otherwise-unused combo is the likely hook point for a tap gesture), then a tick/timer source for measuring inter-tap intervals.
12. Not yet traced: `FUN_10002a6c` / `FUN_1005879a` in the installer (§10b) — one of these likely performs the inline LZSS decompression during the chunked-read loop. Understanding this matters for any future patch that isn't a same-length literal substitution (i.e. any patch that changes the compressed stream's structure, which real code patches almost certainly will).
13. Identify the unidentified string at `0x2068df84` ("SEQTRAK\_" + padding, confirmed *not* the USB `iProduct` source per §10d) — possibly a Bluetooth device name.

14. **TOP PRIORITY — tap tempo: BUILT, offline-verified, awaiting a hardware test (§11d-11e; specification in §11d-11a), gestures (A) `page` + any synth pad, (B) `bpm+` + any synth pad (both, for handedness).** Work plan and unknowns U1–U6 are in §11d-11. First reads: `0x200bc8e8`, `0x200b9150`; then the synth-pad listener wiring and a tick source.
15. **Hardware experiment for U3** (does `set_param(mgr,0x29,…)` actually change the sequencer tempo, or only broadcast?) — cheapest first on-device test.
16. Examine the other unexplained members of the aggregate built by `FUN_2021e294`, and decide whether `FUN_2022f238` / `FUN_2022ddec` are text tables too (§11d-1 #2).
17. Find where an inbound Tempo SysEx (`30 40 76`) is consumed (U4) — **session 5 update:** traced to the CMS contents service parser/dispatch → `0x201D903C` → `Model_PerformanceParameter` property ID 1 (`07-tempo-and-tap-tempo.md` §11e). A CMS device-filter conflict for external MIDI remains open.
18. Identify the `ah=01 am=10` rows (`0x13, 0x1d, 0x1f, 0x20`) routed through `FUN_200a870c`, (`master` is the **ALL** button; **ALL + BPM+ toggles the metronome** per the user — so `0x200bca18` / action `0x39` are presumably that toggle; not verified, not worth verifying).
19. Verify the copy routine `0x200407d4` argument semantics (`dst_end` vs length) and re-check the tail rows of the parameter table (§11d-3).
