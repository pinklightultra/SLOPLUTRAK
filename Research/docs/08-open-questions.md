# Open questions and next steps

## Session 5 research handoff (current)

Use this section first. Detailed session 1–4 notes remain below for provenance; several of their items are now resolved.

### What changed in this pass

- **Corrected `sound.bin` geometry (`10-Y3S-spec.md` §6):** current layout is eight **143-byte (`0x8F`)** blocks at
  `0x15C + 0x8F*k`; older/project `0x89` variants use eight 141-byte (`0x8D`) blocks with wave u16 at `0x1E8 + 0x8D*k`.
  Full element-block map, AEG/PEG/FEG, level packing rule, common Sound area, and 512-byte `element.bin` layout are mapped.
- **Corrected preset/wave tables (`03-asset-tables.md`):** preset table starts at `0xFC0000` (the earlier `0xFBFFFF`
  "leading byte" was an off-by-one); wave DB header at ROM `0x20411568`, 2,025-entry offset table, 19,865 records, and
  auxiliary 512-byte pitch lookup tables are not PCM.
- **Keybank record semantics (`10-Y3S-spec.md` §4):** `+0x2C` loop start; `+0x30` playback/loop end; `+0x3C` never read by
  the parser/voice setup; `+0x38` is a low-16-bit user content/sample lookup handle (not a checksum); `+0x34` is the factory
  page key; `+0x13` selects factory/user; `+0x05` low 7 bits pan-like; `+0x14` zero and `+0x22/+0x23` `0xFFFF` unused sentinel;
  alternate mode-4 fields mapped.
- **Wave-number mapping (`10-Y3S-spec.md` §6/§8):** wave u16 is a plain numeric wave number; user ref = `ContentNumber & 0x1FFF`;
  Element Assign / Wave Select / probable Group are separate block-head bytes (`+0x05/+0x06/+0x07`).
- **Factory wave/PCM path:** header/accessor chain, runtime page-key/cache/storage path, optional updater `Wave` section
  documented; factory PCM confirmed absent from local artifacts and Program image.
- **Content corpus + app pipeline (`11-content-catalog-and-app.md`):** package/type/corpus stats, app `ContentFileManager`
  templates/placeholder explanation, `SendingProjectPreprocessor`, `ReplaceDuplicateUuids`, `.Y3S/.Y3P/.Y3F`, and native
  file-transfer SysEx framing/chunking mapped.
- **Expansion `.Y3P` format (`10-Y3S-spec.md` §13):** project XML/bin layout, slots, layout variants, overlap metrics.
- **Tempo/MIDI:** session-5 static trace resolves the live tempo property (`Model_PerformanceParameter+0xD8`, property ID 1),
  instruction-level setter/observer chain, immediate clock update (`60,000,000 / BPM` at `0x2013E8D8`), inbound Tempo SysEx
  chain, internal `set_param` source-1 loopback, and the CMS device-filter conflict (`MIDI Device Number` ID `0x1C` default
  `0x10 → 0x7F` accept-all; setter `0x201CA6D4` is live via `0x201A43F8`); see `07-tempo-and-tap-tempo.md` §11e. Hardware
  confirmation of audible tempo changes remains appropriate.
- **Complete SysEx dispatch (`05-midi-sysex.md` §11a):** engine parser vs CMS consumers, generic two-root handler trees +
  fallback submaps, handler vtable ABI, size/value decoders, owner-context getters, and model-property mapping recovered for
  204/205 generic rows; 290-row table coverage classified (205 generic + 48 special + 28 engine + 9 gap/mismatch).
- **DSPX09/SWP70 architecture (`12-dsp-swp70.md`):** three Program sections identified (DSPX firmware + two parameter scenes),
  resource lookup/loaders `0x203552D0`/`0x20355288`/`0x203550C8`, SWP70 register/memory map and low-RAM accessors, effect-type
  tables/algorithm module ranges, filter labels, and tone-generator modules mapped.
- **Installer/boot architecture (`01-firmware-container.md`, `06-flashing-pipeline.md` §10e–10g):** resolved inline
  decompression (`FUN_10002A6C` LZSS, `FUN_100029E4` boundary scanner, `FUN_1005879A` = memcpy), task entry `0x10000FE8`,
  type table correction (type-4 Wave `0x100647BC`), update modes/SysEx/text protocols, generic NOR-flash writer chain,
  Wave NDD storage path, boot/reset memory map, and Program embedded section-table IDs.
- **Task/module/IPC architecture (`04-runtime-architecture.md` §8i):** mapped TaskOwner/Module/EventHub layers, the
  **alternate task sets #1–#9 vs #10–#13** at `0x20091990`, named port/stream bindings, model-station fabric and lazy
  `Model_*` accessors, and corrected EBS-module identity for `0x2011B910`/`0x2011C1B4`.
- **Device CMS/content/storage (`11-content-catalog-and-app.md` §6):** device has no Y3S/Y3P/XML/zip parser; app converts to
  CMS binary frames. Mapped CMS type-0/type-2 dispatch, chunked metadata sub-opcodes 6 project/7 sound/8 element/9 waveform/10
  sample PCM, sample metadata map `0x20267A34`, and waveform handler `0x2026504C` patching `+0x0B/+0x30/+0x38/+0x3C`
  (resolves corrected project record/`+0x38` generation). NDD content service/vtables and low thunk resolution mapped;
  content-backend RPC and physical NDD layout remain open.
- **UI/HMI architecture (`13-ui-hmi.md`, correcting `04-runtime-architecture.md` §8a–8d):** `0x203BA0A8`/`0x203B7A5C` are
  C++ demangler output routines, not UI/LED. Real panel input-control tree, 63-control category map (0–25), parallel
  LED/encoder/slider widget tree, listener-list dispatch, style/state descriptors, gates, UI state/screen machine, and
  control→parameter-row mappings mapped.
- **Voice/sample engine (`14-voice-sample-engine.md`):** mapped high `sytg` player → low VTG/SWP70 control call graph,
  0x8C zone + 0x3C descriptor structs, high 0x150 voice entries (`ctx+0x8C`, 128 entries) and low 0x25C VTG voices
  (`0x11A8C508`), voice pool/stealing, sample-cache manager `ctx+0xA890`, pitch/rate calculation, and corrected commit/driver
  boundary (`low_voice+0xD0` is descriptor pointer passed to `[driver+0x218]`; `+0xD4/+0xD8` are pitch fields).
  Corrected factory key formula to `record+0x34 + aligned/page` (not `+(E−aligned)>>11`).
- **MIDI transport/file-transfer (`05-midi-sysex.md` §11c, `07-tempo-and-tap-tempo.md` §11e,
  `11-content-catalog-and-app.md` §5):** mapped router source/port routing and address filter, listener slots, internal vs
  external F8 clock injection, full clock object layout (`0x2013F07C`, 24-entry interval table, external sync fallback
  >1000 ms, FA/FB/FC transport), precise fragment framing/reassembly, transfer body layouts for project/sound/element/
  waveform/sample, `(01,21,00)` status ack protocol, and CMS `b8=0x10` content-attribute/remove/favorite/UUID opcodes.
- **Sequencer/project engine (`16-sequencer-project-engine.md`, `10-Y3S-spec.md` §13):** decoded PC project bit-scrambled
  Song/pattern region via 7-bit block codec; canonical 0x10D000 layout, 92-byte coded project name, Song header/scenes,
  11 track blocks + drum-kit nibble overlay, variable 9×0x5C5 + 1×0x1E3 + 1×0x5C5 sound slots, 8×0x75 element slots,
  11×6×0x4000 pattern region with `STrk` 128×70 step payloads and `NTrk`/`DTrk` VLQ event streams, plus playback/transport/
  mute-solo routing addresses.

### Highest-priority open questions

1. **Hardware validation of Y3S end/loop edits:** shorten `+0x30` (and separately `+0x3C`) in a known working patch, then
   import and listen. Static analysis predicts `+0x30` controls loop/playback end and `+0x3C` is ignored, but this needs
   [HW] confirmation (tests E/F).
2. **Hardware validation of mapped envelopes/common fields:** edit AEG/PEG/FEG and common volume/filter/pitch fields at the
   documented offsets and verify audible changes; packing rule is resolved (`(MSB<<7)|LSB`, signed-centred PEG/FEG levels),
   but nominal cent scaling and older 141-byte relative offsets need confirmation.
3. **App/device content layer:** app-side creation/import/export and `SendingProjectPreprocessor` are mapped; device CMS
   receive/metadata/sample handlers and waveform-record generation are mapped (`11-content-catalog-and-app.md` §6). Remaining
   gaps: content-backend RPC/server behind `0x200806DC`/`0x200827B0` (sample-handle allocator + stored content blobs), exact
   device content-attribute request/response semantics, exact native metadata-frame field offsets, `.Y3F` full-backup contents,
   whether project.bin is parsed or stored opaquely in backend blobs, and hardware effect of element XML/name-parser quirks.
4. **Factory PCM / physical NDD storage:** runtime path is traced (`+0x34` page-key transform → cache
   `0x2028F938`/`0x113D0268` → `0x2027EA58` → `0x2027E9D8` → `0x202957A4` → lower-device method `0x2029D288` at vtable slot
   `+0x24`); low thunks now resolve via alias mapping (`0x20060400`/`0x2006043C`/`0x20060508`), controller config gives MMIO
   base `0x80500000` / status `0x8056xxxx`. Still unresolved: physical NDD logical-page→flash partition mapping, controller
   register semantics, content-backend RPC, and physical medium. Local stock artifacts contain no factory PCM and no `Wave`
   updater section; the updater format supports an optional `Wave` section (`06-flashing-pipeline.md` §10a). Closing needs a
   complete package with a Wave section or a device flash dump plus dynamic storage trace. Do not keep searching the Program
   image for PCM.
5. **Remaining keybank field semantics:** bit 7 of `+0x05`; exact meanings of source/format flags `+0x07`/`+0x10`; `+0x04`;
   driver option `+0x0C` and signed-value component `+0x12`; mode-4 fields `+0x11/+0x16..+0x21`. Downstream driver callback
   implementation is the main blocker.
6. **Multiple waveforms per Sound:** test proposed `waveform0/1`, sample counter, and element-block layout on hardware;
   confirm whether sample file naming is as inferred.
7. **Tempo / tap-tempo follow-ups:** live tempo property, instruction-level observer chain, immediate clock update,
   inbound Tempo parser/dispatch, external source-4 port identity, and CMS device-filter behavior are statically mapped
   (`07-tempo-and-tap-tempo.md` §11e). Still open: hardware confirmation of audible/sequencer tempo behavior (U3), dynamic
   check of boot/settings reset ordering relative to external MIDI arrival, and partially characterized secondary property-1
   consumer/manual-notify handlers (`0x201C1B08 → 0x201AAC30`, `0x201C8208`, `0x201B193C`).
8. **Limits and rates:** test non-44.1 kHz sample rates, max sample length, max waveforms/samples per package; static rate
   table lists `44100, 22050, 11025, 5513, 5512, 48000, 24000, 12000, 6000, 32000, 16000, 8000, 4000`.
9. **App packaging/import rules:** largely resolved (see `11-content-catalog-and-app.md` §4/§5); remaining app quirks listed
   under item 3 / `10-Y3S-spec.md` §10.
10. **Expansion `.Y3P` project format:** structure mostly decoded (`10-Y3S-spec.md` §13, `16-sequencer-project-engine.md`).
    Remaining open: `0x6C..0x73` settings semantics; whether `project+0x69` BPM feeds live tempo; 7 TLV records/8×7 scale
    semantics; track header/chord-body roles; short `0x1E3` sound slot fields; element-slot tail IDs; F0 subtype
    normalization/timing grid details; 141-byte type-`0x89` overlap confirmation; 143-byte slot repacking cause; external
    ContentNumber resolution; `+0x38` project-record handling; hardware acceptance of edited Song/pattern/template projects.
11. **Type-`0x89` 141-byte project layout:** confirm reliable read/write formula (block bases `0x15C + 0x8D*k`, wave u16 at
    `0x1E8 + 0x8D*k`, high byte coinciding with next block byte 0 for `k<7`) via edited projects/tools and hardware playback.
12. **SysEx dispatch gaps (`05-midi-sysex.md` §11a):** resolve the 9 table rows not matched by inbound paths (`01 20 00`,
    `16 00 03/04/05`, `64 00 07`, `23/27/73/74` with `am=0x70`); classify all 42 `ah=01 am=10` al-switch handlers; verify
    engine-parser vs CMS source-dependent overlap (`30/31/41/48/49` blocks) with full-router emulation or hardware.
13. **DSP/SWP70 open questions (`12-dsp-swp70.md`):** decode DSPX09 upload record op/field semantics; determine Parameter
    scene 4 vs 5 selection condition (`0x2012D61C` flag); map effect-type IDs → effect names/buses and runtime bus assignment;
    prove numeric Y3S `Filter Type` byte → filter label/index mapping; map 8 AWM2 elements to SWP70 channels/registers and
    sample-playback mixing pipeline. Requires SWP70/DSPX09 ISA info or hardware/dynamic register trace.
14. **Installer/boot open questions (`06-flashing-pipeline.md` §10g):** off-by-4 discrepancy in protocol `FUN_10000C2C`
    `'U'` length accounting; purpose of skip region `[0x22C00000,0x24000000)` when version comparator true; physical medium
    behind NDD Wave storage; exact meaning of `0x8056A002`/`0x8056A008` bit 12; mapping reboot modes `0/4/7/8` to plugin
    Loader/Updater/Normal labels; origin/init of retained mode byte `0x0003FE00`; Boot section structure (absent from stock);
    NOR CFI geometry/vendor IDs.
15. **Task/IPC open questions (`04-runtime-architecture.md` §8i):** locate hosts/activation for `Port_Mms`,
    `Port_CoreModelStation`, `Port_ErsCoreModelStation`, `stream_ioport_sink`, `Port_UiAudioStation`, `Port_spiIrqRx`; complete
    Task #4 internal port inventory; map remaining `stream_ebus-*`/`stream_mds_source`/`stream_ioport_source`/`stream_testpgm_sink`
    bindings; distinguish variant 0 vs 1 task sets; clarify `Port_StatApplication` and per-`Model_*` wrapper semantics.
16. **Device content backend / NDD physical layout (`11-content-catalog-and-app.md` §6):** resolve content-backend RPC server
    behind `0x200806DC`/`0x200827B0` and sample-handle (`+0x38`) allocator; map logical NDD page/content keys to physical
    flash partitions; decode controller config block `0x2059AA68` and register semantics `0x78..0x7B`; determine physical
    medium and whether project.bin/encoded project blobs (kinds 1/8/9) are parsed or stored opaquely; map type-2 content-query
    commands 11–15/21/23 to specific dictionaries and decode 28-bit metadata field.
17. **UI/HMI open questions (`13-ui-hmi.md`):** find actual low-level panel I/O/GPIO/LED hardware mapping (do **not** treat
    `0x203BA0A8`/`0x203B7A5C` as LED/UI — they are C++ demangler output routines); map category 3 (`fx_all`/`fx_single`) and
    categories 26–32 encoder/slider/parameter wiring; exhaustively decode `0x200B5058` ~210-ID transition table and
    per-screen `0x200AFD98`/`0x200B08E4` switches; verify alternate BPM/ALL/Page+Project branches and leaf control
    value-buffer initialization/binding.
18. **Voice/sample engine open questions (`14-voice-sample-engine.md`):** identify concrete driver object/table behind low
    voice `+0x254` and exact `[driver+0x214]`/`[driver+0x218]` semantics; decode low voice `+0xA8`/`+0xDA` and full mode-byte
    enumeration; confirm stereo/two-descriptor channel-1 path and zone-array routing; byte-exact cache-manager layout and runtime
    `manager[0]`/`manager[4]` values; tie low VTG update loop to a specific RTOS task/IRQ; decode DSPX09 upload transport
    callbacks behind `0x203550BC/C0/C4/C8`.
19. **MIDI transport/file-transfer open questions (`05-midi-sysex.md` §11c, `07-tempo-and-tap-tempo.md` §11e):** hardware/runtime
    verification of clock state meanings, external clock-loss timeout, audible timing/bar alignment, boot ordering vs external
    MIDI; isolate periodic caller of internal scheduler method `0x2014B46C`; bind engine flags `+0x450/+0x454/+0x459` to
    semantics (`Startup Count`/sync/transport); map `(01,22,00)` handler `0x20262420` and content kind `type6`; resolve app
    `ContentsSender` static selector exact bytes and `b10=0` vs `b10=4` rename/name pairing.
20. **Sequencer/project open questions (`16-sequencer-project-engine.md`):** decode project setting fields `0x6C..0x73`, 7 TLV
    records and 8×7 scale table; map track header/routing/mute fields and chord-body semantics; inspect short sound slot fields,
    element tail IDs, and Part-number persistence on non-DTrk tracks; verify `0xF0` subtype normalization/timing grid/swing;
    confirm Song/pattern canonical vs PC file bit-codec roundtrip; determine whether `project+0x69` BPM reaches live tempo model;
    decode exact whole-project serialization path (firmware stores canonical buffer in content pools).

### Working rules for new agents

- Read `10-Y3S-spec.md` §4/§6 before editing any `sound.bin`/`waveform*.bin`; the 141-byte/7-element model is obsolete.
- Label static findings `[STATIC]` / `[STATIC-INFERRED]`; do not upgrade them to `[HW]` without a device test.
- Do not commit firmware, catalog packages, samples, or downloaded copyrighted content to this repository.
- Do not include catalog acquisition credentials/endpoints or downloader instructions in research notes.
- Hands-on hardware validation checklist and logging template: `15-hardware-validation.md`.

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
12. ~~Not yet traced: `FUN_10002a6c` / `FUN_1005879a` in the installer (§10b)~~ **Resolved session 5:** `FUN_10002A6C` is the inline LZSS decoder, `FUN_100029E4` the complete-flag-group boundary scanner, and `FUN_1005879A` a Thumb `memcpy`; see `06-flashing-pipeline.md` §10e.
13. Identify the unidentified string at `0x2068df84` ("SEQTRAK\_" + padding, confirmed *not* the USB `iProduct` source per §10d) — possibly a Bluetooth device name.

14. **TOP PRIORITY — tap tempo: BUILT, offline-verified, awaiting a hardware test (§11d-11e; specification in §11d-11a), gestures (A) `page` + any synth pad, (B) `bpm+` + any synth pad (both, for handedness).** Work plan and unknowns U1–U6 are in §11d-11. First reads: `0x200bc8e8`, `0x200b9150`; then the synth-pad listener wiring and a tick source.
15. **Hardware experiment for U3** (does `set_param(mgr,0x29,…)` actually change the sequencer tempo, or only broadcast?) — cheapest first on-device test.
16. Examine the other unexplained members of the aggregate built by `FUN_2021e294`, and decide whether `FUN_2022f238` / `FUN_2022ddec` are text tables too (§11d-1 #2).
17. Find where an inbound Tempo SysEx (`30 40 76`) is consumed (U4) — **session 5 update:** traced to the CMS contents service parser/dispatch → `0x201D903C` → `Model_PerformanceParameter` property ID 1 (`07-tempo-and-tap-tempo.md` §11e). A CMS device-filter conflict for external MIDI remains open.
18. Identify the `ah=01 am=10` rows (`0x13, 0x1d, 0x1f, 0x20`) routed through `FUN_200a870c`, (`master` is the **ALL** button; **ALL + BPM+ toggles the metronome** per the user — so `0x200bca18` / action `0x39` are presumably that toggle; not verified, not worth verifying).
19. Verify the copy routine `0x200407d4` argument semantics (`dst_end` vs length) and re-check the tail rows of the parameter table (§11d-3).
