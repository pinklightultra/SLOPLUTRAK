# SEQTRAK hardware validation test plan

Comprehensive hands-on test list for SEQTRAK OS 2.00.2 (verify actual unit firmware first). Derived from the session-5
static research. Use a copy of the unit projects/sounds and keep the stock PGM recovery file. Do not begin with firmware
flashing tests.

Legend:
- **Risk:** Low = read-only or normal user content; Med = imports/edits, recoverable; High = firmware/system/unknown state.
- **Static prediction:** what current research says should happen.
- **Result fields:** Pass / Fail / Partial / Blocked, actual behavior, screenshot/photo, recording file, exported Y3S diff.

## 0. Preflight / setup

| ID | Risk | Test | Expected / notes |
| --- | --- | --- | --- |
| P0.1 | Low | Record unit model, OS/firmware version, app version, OS build date | Confirm whether it matches OS 2.00.2 research target |
| P0.2 | Low | Back up all projects/sounds (`.Y3F` and individual `.Y3S` where possible) | Keep backups off-device |
| P0.3 | Low | Save untouched stock `.PGM` recovery file and note flash instructions | Never test firmware writes without recovery copy |
| P0.4 | Low | Establish clean audio capture path (line-in/interface or phone), fixed gain, no effects | Needed for A/B and preview calibration |
| P0.5 | Low | Create/choose dedicated blank test slots/tracks; label baseline vs variants | Avoid overwriting valuable user data |
| P0.6 | Low | Confirm USB data cable and Chromium browser/WebMIDI access | Used for MIDI/SysEx tests later |
| P0.7 | Low | Prepare synthetic 44.1 kHz tone/sample (provided test pack or own) | Avoid copyrighted sample dependence |

## 1. Read-only connectivity, MIDI, and UI capture

| ID | Risk | Test | Static prediction / expected |
| --- | --- | --- | --- |
| C01 | Low | Connect via USB; enumerate MIDI ports in OS/browser | Ports named `SEQTRAK` / `SEQTRAK_*`; browser WebMIDI permission works in Chromium |
| C02 | Low | Monitor MIDI while pressing Record press/release | `01 10 21` = 1 / 0 (parameter row 0x1E) |
| C03 | Low | Monitor Page press/release and compare captures | Rows `0x37`/`0x38`/`0xEC`/`0xFA` (addresses `01 10 2D/2E/36/39`) |
| C04 | Low | Monitor Play/Stop transport actions | Rows `0x1D` (`01 10 20`) and/or `0x2D` (`01 10 08`) |
| C05 | Low | Monitor mute/solo/delete/ALL actions | Mute emits row `0x14` (`01 10 17`); ALL snapshot emits row `0x34` (`01 10 2A`) |
| C06 | Low | Press ALL+BPM+ | Metronome/Click Switch toggle: row `0x25` (`00 00 25`), model System `+0x114` ID 1 |
| C07 | Low | Press Page+Project | Static prediction: sets System `+0xD2=3`, `set_param` row `0xE5` (`00 00 1D`) |
| C08 | Low | Monitor Key/Scale/Swing/Clear FX/Undo | Rows `0x2A`/`0x2B`/`0x28`/`0x1A`/`0x1C` |
| C09 | Low | Monitor Volume±, Octave, Advance Sound/FX | Volume row `0x30`; Octave per-part `0xF9`; Advance Sound row `0xF7` |
| C10 | Low | Test track buttons with/without ALL held | Track select/mute/solo snapshot behavior; live MIDI/UI state changes |
| C11 | Low | Test project button and screen/menu navigation | Record screen IDs/observed LED/UI state; compare with screen machine mapping |
| C12 | Low | Test `fx_all` / `fx_single` buttons | Category 3 wiring is unresolved statically; note whether listeners/gates fire |
| C13 | Low | Test encoders/sliders/parameter controls (categories 26–32) | Capture associated MIDI/state changes; currently partially unresolved |
| C14 | Low | Photograph/video all LED states/colors/blink patterns | Map descriptor state enums (`off/on/blink`, colors) to physical LEDs |
| C15 | Low | Send external Tempo SysEx `F0 43 10 7F 1C 0C 30 40 76 00 78 F7` with default settings | Expected accepted under accept-all default (`MIDI Device Number 0x10 → 0x7F`) |
| C16 | Low | Change `MIDI Device Number` to another value; resend Tempo SysEx | Expected reject if device nibble mismatch, accept when matching; confirm CMS filter |
| C17 | Low | Send MIDI realtime FA/FB/FC to unit | Expected transport start/stop via `0x20137D48`; note any state quirks |
| C18 | Low | Send external MIDI clock F8; stop clock | Expected external sync, then fallback to internal after >1000 ms; observe behavior |
| C19 | Low | Send internal vs external tempo changes during playback | Expected immediate clock period update via property-1 observer |
| C20 | Low | Test WebMIDI live parameter Set/Get (safe parameter first, e.g. Tempo) | Expected device applies and emits/updates; record exact frame/ack |
| C21 | Low | Sweep selected SysEx parameter rows from recovered table | Build coverage map for 9 unmatched/mismatch rows and `ah=01 am=10` block |
| C22 | Med | Exercise content-list/query SysEx via app/WebMIDI if feasible | Verify device response formats; capture frames |

## 2. Basic Y3S sound import / export round-trip

| ID | Risk | Test | Static prediction / expected |
| --- | --- | --- | --- |
| S01 | Low | Import `00_baseline_sustain.y3s` via app | Accepted; plays sustained synthetic tone |
| S02 | Low | Check sound name/category/order after import | Name from sound.bin/XML displays correctly; category mapping correct |
| S03 | Low | Back up/export imported sound back to `.Y3S`; diff all files | Observe what device/app rewrites: UUID/content numbers/order, name, waveform fields |
| S04 | Low | Diff waveform0.bin after round-trip | Device should patch `+0x0B` count, `+0x30 = DataSize/2−1`, `+0x3C = DataSize/2`, `+0x38` sample handle |
| S05 | Low | Check `+0x38` on exported record and re-import/export repeatedly | Record whether handle is stable, reused, or changes; test if arbitrary handle matters |
| S06 | Low | Import same `.Y3S` twice / duplicate UUID | App `ReplaceDuplicateUuids`/device behavior; check collision/renaming |
| S07 | Low | Import `.Y3S` with placeholder ContentNumber 4096/waveform 1260 (provided baseline) | Confirm device renumbers/accepts placeholder scheme |
| S08 | Low | Export an existing user sound, inspect its Y3S XML/binary, re-import unchanged | Round-trip byte comparison; baseline for custom tests |
| S09 | Low | Test sound import with mono sample package (1 keybank, sample0 only) | Confirm mono playback/pan/channels behavior |
| S10 | Low | Test stereo sample with different L/R content | Confirm both channels play; free-field stereo imaging |
| S11 | Low | Test import with long name / non-ASCII name / spaces | Check 100-byte 7-bit name field encoding/truncation |
| S12 | Low | Test Sampler `.Y3S` using `element.bin`/`element.xml` (512 bytes) | Confirm import/play; inspect wave field `+0x100`; note element XML MainCategory/name quirks |
| S13 | Low | Test element name lengths around 67/77 chars | Confirm suspected name reader truncation quirk from app analysis |
| S14 | Low | Test invalid/missing sample or malformed XML package | Expected reject behavior/error messages; do not corrupt unit state |

## 3. Waveform/keybank field validation

| ID | Risk | Test | Static prediction / expected |
| --- | --- | --- | --- |
| W01 | Low | Toggle loop switch `+0x0F` 0 vs 1 on looped sample | 0 = loop, 1 = one-shot (hardware-confirmed earlier) |
| W02 | Low | Set loop start `+0x2C` to 0 vs nonzero 16-sample block | Loops from new start; 16-sample granularity |
| W03 | Med | Test shortened loop end `+0x30` | Static prediction: end comes from `+0x30`; note CMS import handler overwrites it from sample length — design method to avoid/observe overwrite |
| W04 | Med | Vary only `+0x3C` | Static prediction: ignored by playback; also overwritten on CMS import |
| W05 | Low | Vary key range low/high `+0x00/+0x01` | Zones respond only within range |
| W06 | Low | Vary velocity range low/high `+0x02/+0x03` | Velocity response/gating matches ranges |
| W07 | Low | Root key `+0x08` variations | Pitch shifts relative to root note |
| W08 | Low | Tuning offset `+0x09` and fine `+0x0A` variations | Pitch/tuning changes; root key formula `+0x08+(0x40−+0x09)` |
| W09 | Low | Pan-like field `+0x05` low 7 bits (`0x01/0x40/0x7F`) | Expected left/center/right stereo placement |
| W10 | Low | Exploratory: `+0x04`, bit7 `+0x05`, `+0x06`, `+0x07`, `+0x10` | Record any audible behavior; many unresolved statically |
| W11 | Low | Vary `+0x13` user/factory selector with matching selectors | Expect source lookup differences/failure if mismatched |
| W12 | Low | Test sample rates: 44100, 48000, 32000, 22050, 11025, 8000, 5512 Hz | Confirm pitch/rate table and playback; record unsupported values |
| W13 | Low | Test odd rate not in table (e.g. 38000) | Soft-float fallback pitch; record actual pitch/behavior |
| W14 | Low | Test very short sample/zones near `end+1 <= 0x80` | Short-zone path flag behavior; check clicks/pitch |
| W15 | Low | Test maximum/large sample length (within memory) | Record limits/failures; no crash |
| W16 | Low | Test mode `+0x0D`/`+0x0E` variations (05 standard, 04 alternate, 02/03 legacy) | Confirm normal user record only mode5; legacy may be unsupported |
| W17 | Med | Type `0x89` 141-byte-stride project sound | Verify overlap wave-u16 packing and import/play behavior |
| W18 | Low | Test waveform keybank record export of +0x30/+0x3C/+0x38 from device | Confirm exact device patch behavior on import/export |

## 4. Element block / synthesis parameter validation

Use synthetic sustained tone or existing controlled patch; vary one field per test.

### AEG
| ID | Risk | Test | Expected |
| --- | --- | --- | --- |
| A01 | Low | AEG Attack Time `block+0x21` (fast vs slow) | Audible attack speed change |
| A02 | Low | AEG Decay1/Decay2 times `+0x22/+0x23` | Audible decay shaping |
| A03 | Low | Half Damper Time `+0x24` | Verify effect (if applicable to synth path) |
| A04 | Low | AEG Release Time `+0x25` (short vs long) | Audible release tail change |
| A05 | Low | AEG Init/Attack/Decay1/Decay2 Levels `+0x26..+0x29` | Output level/contour changes; 7-bit direct values |
| A06 | Low | AEG Time Velocity Segment/Sens `+0x2A/+0x2B` at low/high velocity | Envelope timing changes with velocity |
| A07 | Low | AEG Time Key Follow/Center `+0x2C/+0x2D`, Release Adjustment `+0x2E` | Envelope timing changes across keys/release |

### PEG
| ID | Risk | Test | Expected |
| --- | --- | --- | --- |
| P01 | Low | PEG Hold/Attack/Decay1/Decay2/Release times `+0x3F..+0x43` | Audible pitch contour changes |
| P02 | Low | PEG levels `+0x44..+0x48` (−/center/+ values 0x00/0x80/0xFF) | Pitch offset magnitude/direction; test signed centre scaling and nominal ±4800c |
| P03 | Low | PEG Depth `+0x49` | Pitch envelope range changes |
| P04 | Low | PEG Time Velocity/Key Follow/Depth Sens `+0x4A..+0x4F` | Velocity/key-dependent pitch envelope behavior |

### Filter/FEG/EQ/LFO
| ID | Risk | Test | Expected |
| --- | --- | --- | --- |
| F01 | Low | Filter Type `+0x50` values 0..17 | Identify numeric byte → 18 filter labels (`LPF24D`…`LPF12+BPF6`) mapping by ear/spectrum |
| F02 | Low | Filter Cutoff `+0x51` low/mid/high | Audible brightness/sweep; `0xFF` open, low dark |
| F03 | Low | Cutoff Velocity Sens `+0x52`, Resonance/Width `+0x53`, Res Vel Sens `+0x54` | Expected filter dynamics |
| F04 | Low | HPF Cutoff `+0x55`, Distance `+0x56`, Filter Gain `+0x57` | Expected HPF/distance/gain effects |
| F05 | Low | FEG Hold/Attack/Decay/Release times `+0x58..+0x5C` | Filter envelope shapes |
| F06 | Low | FEG levels `+0x5D..+0x61` values 0x00/0x80/0xFF | Signed-centred behavior, nominal ±9600c on cutoff |
| F07 | Low | FEG Depth `+0x62`, Time/Depth Velocity/Key Follow `+0x63..+0x68` | Envelope amount/response |
| F08 | Low | Filter Cutoff Scaling Breakpoints/Offsets/Key Follow `+0x69..+0x72` | Key-dependent cutoff |
| F09 | Low | EQ Type/Q/Freq/Gain `+0x73..+0x78` | Audible EQ bands/boost/EQ types |
| F10 | Low | LFO Wave/Sync/Delay/Speed/AMod/PMod/FMod/Fade `+0x79..+0x80` | Modulation speed/depth/type; compare with UI |
| F11 | Low | Common LFO phase/box ratios `+0x81..+0x87` | Modulation behavior; check `0x82..0x84` enable bytes |
| F12 | Low | Element Level `+0x1D`, Pan `+0x0B`, velocity level `+0x1E..+0x20`, key ranges `+0x10..+0x13` | Confirm amplitude/pan/velocity limits |
| F13 | Low | Velocity crossfade/key-on delay `+0x14..+0x16`, `+0x1B`, insertion switch `+0x19`, output select `+0x1A` | Expected delay/output routing behavior |
| F14 | Low | Level scaling breakpoints/offsets/key follow `+0x2F..+0x37` | Level varies by key/velocity |
| F15 | Low | Coarse/Fine tune `+0x38/+0x39`, pitch vel/random/key follow `+0x3A..+0x3E` | Pitch changes; determine exact coarse/fine step scale |

### Common Sound parameters
| ID | Risk | Test | Expected |
| --- | --- | --- | --- |
| Q01 | Low | Common Volume `+0x7C` and Pan `+0x7D` | Clear volume/pan changes |
| Q02 | Low | Note Shift `+0x82`, pitch bend ranges `+0x78/+0x79`, detune `+0x7E` | Expected pitch changes |
| Q03 | Low | Portamento switch/time/mode `+0x83..+0x86` | Legato glide behavior |
| Q04 | Low | Mono/Poly `+0x87` and probable trigger/gate `+0x88` | Polyphony/mode changes |
| Q05 | Low | Common AEG `+0x8A..+0x8D`, Common FEG `+0x8E..+0x92`, Common filter `+0x93/+0x94` | Verify mapping and audible behavior |
| Q06 | Low | 3-band EQ `+0x95..+0x9B`, 2-band EQ `+0x13B..+0x143` | Verify tones/bands |
| Q07 | Low | Common LFO `+0xA0..+0xC3` | Verify LFO/step behavior |
| Q08 | Low | Effects/insertion `+0xC4..+0x13A`, ARP tail `+0x144..+0x15B` | Record behavior; currently partially/unmapped |
| Q09 | Low | Category bytes `+0x6D/+0x6E` and name encoding/limits | Verify sound category/display |
| Q10 | Low | Reverb send/Variation send/Dry level `+0x7F..+0x81` | Verify effects sends |

## 5. Multi-waveform, multi-element, and package edge cases

| ID | Risk | Test | Expected |
| --- | --- | --- | --- |
| M01 | Med | Package with `waveform0.bin` + `waveform1.bin`, `sample0..3` | Test inferred multiple-waveform file naming/order; likely untested area |
| M02 | Med | Sound with 2 active elements referencing 2 local waveforms | Confirm element wave refs/Send ordering/import behavior |
| M03 | Med | Sound with all 8 elements active | Confirm 8-element geometry and CPU/polyphony behavior |
| M04 | Low | Stereo pair with different L/R samples/pan | Confirm channel-1 descriptor/driver path |
| M05 | Low | Mono vs stereo package edge cases (missing sample1, mismatched XML) | Expected rejection or mono fallback; log error |
| M06 | Med | Multiple sounds in one `.Y3P` project using local waveforms | Validate project preprocessor/import/renumber/rename behavior |
| M07 | Med | Duplicate UUIDs/content numbers across imported items | Check device/app reassignment/duplicate handling |
| M08 | Med | Expansion project `.Y3P` import with bundled waveforms | Validate Part01..10/Element1..8 references and sound layout variants |
| M09 | Med | Template-preserved `.Y3P` edited name/tempo/slot | Check whether device accepts without project.bin pattern changes; tempo byte `0x69` test |
| M10 | Med | Type-89/141-byte project sound and 143-byte project sound | Compare project slot repacking and playback |
| M11 | Med | DX/FM short-layout sound in project | Confirm project import/play; layout unknown |

## 6. Project / arrangement / sequencer tests

| ID | Risk | Test | Expected |
| --- | --- | --- | --- |
| R01 | Low | Create/edit patterns, tracks, swing, tempo, record, play; export project; inspect project.bin diffs | Identify pattern/event encoding and settings fields |
| R02 | Med | Import edited `.Y3P` with modified `project.xml` Part/Element refs | Verify slot mapping and references |
| R03 | Med | Modify project.bin tempo byte `0x69` only and re-import | Test inferred song tempo field |
| R04 | Med | Reorder/rename parts in project XML | Verify project update/preprocessing behavior |
| R05 | Med | Edit project.bin arrangement region `0x4E00..` | High-risk/unknown; only after good backups; document failure/success |
| R06 | Low | Export/import round-trip unchanged project | Confirm exact preservation/re-serialization of project.bin |
| R07 | Low | Test external content references in project XML (ContentNumbers not in archive) | Determine resolution/failure behavior |
| R08 | Low | Round-trip project name with 92-byte 7-bit block codec / U+200B-like characters | Verify export/import preserves or normalizes coded name/control chars |
| R09 | Med | Inspect/export project after editing 9 full + 1 short + final full sound-slot layout | Confirm variable slot walk and short-slot behavior; do not overwrite final element-waveform slot |
| R10 | Low | Inspect 8 element slots (`0x75` each, length `0x71`) and tail IDs | Verify names, lengths, and whether tail IDs affect references |
| R11 | Low | Compare track-block headers and drum-kit nibble table for DTrk vs STrk projects | Confirm track 0..6 DTrk content-number nibble decoding and STrk overlap behavior |
| R12 | Low | Edit Song scene pattern indices/masks and scene-length override; re-import | Verify scenes, pattern selection, mute/mask behavior on playback |
| R13 | Low | Create/edit STrk 128-step patterns and NTrk/DTrk events; export/import | Verify 70-byte step payload fields, event lengths, PPQ480 quantization, swing |
| R14 | Low | Modify `project.bin` `0x69` tempo u16 vs live device tempo; export/re-import | Determine whether stored tempo feeds live model or is only project metadata |
| R15 | Med | Export project with custom pattern/arrangement and compare canonical vs PC bit-scrambled region | Confirm app 7-bit block codec roundtrip and firmware canonical-buffer behavior |

## 7. MIDI/SysEx protocol and content-attribute tests

| ID | Risk | Test | Expected |
| --- | --- | --- | --- |
| X01 | Low | Send/receive SysEx parameter rows from recovered 290-row table | Verify handler coverage and ack behavior; target 9 unmatched rows |
| X02 | Low | Test `ah=01 am=10` block rows 0..41 | Classify special al-switch handlers/behavior |
| X03 | Low | Test overlap blocks `30/31/41/48/49` from external MIDI source vs internal/app | Confirm engine parser vs CMS routing order |
| X04 | Low | Exercise `b8=0x10` attribute ops: rename, favorite, UUID, 28-bit order, remove content | Verify device catalog/UI updates; test `01 22 00`/`type6` unknown behavior |
| X05 | Low | Transfer sound/element/waveform via app while capturing MIDI frames | Verify fragment header/body/ack protocol and field offsets |
| X06 | Low | Capture sample chunk transfer with >1 chunk (large sample) | Verify totalChunks/chunkIndex/3000-byte reassembly/keybank chunk0 logic |
| X07 | Low | Interrupt/cancel transfer mid-stream / send bad checksum/out-of-order chunk | Verify error codes/ack status/recovery |
| X08 | Low | Send content-info/query commands 11–15/21/23 via app | Observe returned lists/record format |
| X09 | Low | Test file transfer start/complete for project and all content types | Observe device status/error codes and UI |
| X10 | Low | Test external MIDI filter properties All Midi/Reset/Blocked (if accessible via SysEx/controller) | Verify which messages are dropped |
| X11 | Low | Test internal clock vs external F8 timing/bar alignment | Record timing drift/alignment behavior |
| X12 | Low | Test transport auto-start behavior (`engine+0x450` flags) with MIDI clock | Observe delayed start; document semantics |

## 8. Audio engine, polyphony, performance, and preview calibration

| ID | Risk | Test | Expected |
| --- | --- | --- | --- |
| A01 | Low | Play 1 note, then polyphonic chords, fast repeats | Record voice count/stealing behavior; audible voice stealing |
| A02 | Low | Play many notes >128 voices / rapid retriggers | Verify 128-entry high pool/voice pool exhaustion behavior |
| A03 | Low | Test long samples and sample cache/loop/repeated triggering | Check cache/load latency, glitches, sample-handle reuse |
| A04 | Low | Test loops with non-loop-aligned endpoints/short loops | Check interpolation/click/loop behavior |
| A05 | Low | Test all filter types with noise/sweep and record spectrum | Map numeric type byte/index to tonal behavior |
| A06 | Low | Test effects: reverb, variation, master effects 1–4, master EQ, insertion | Map effect type IDs/names to audible results; record EQs/degrees |
| A07 | Low | Test LFO AM/PM/FM and sync/delay/fade | Compare against UI parameter values |
| A08 | Low | Capture recordings of baseline tone at known pitch/velocity/envelope | Use for WebAudio preview calibration |
| A09 | Low | Test stereo pan/width/distance/HPF/gain and common tone | Compare stereo imaging/frequency response |
| A10 | Low | Test sample-rate conversion/pitch accuracy across notes/keys | Measure pitch error/fine tune/root key formulas |
| A11 | Low | Test arpeggiator/ARP tail region behavior | Map ARP parameters if accessible |

## 9. Advanced / higher-risk tests (only after initial phases)

| ID | Risk | Test | Notes |
| --- | --- | --- | --- |
| H01 | Med | Test project.bin repacking with 143-byte sound vs old 141-byte sound | Need backups; inspect exported project diff |
| H02 | Med | Test external MIDI clock loss/timeout boundary (~1000 ms) | Observational; verify fallback/state transitions |
| H03 | Med | Test `MIDI Device Number` reset/default boot ordering vs external MIDI arrival | Boot with incoming MIDI or send immediately; observe filter behavior |
| H04 | Med | Test SysEx removal operations (`01 40..43 00`) on test content | Destructive to content; use backups |
| H05 | High | Firmware flashing recovery workflow | Only after capturing stock PGM and understanding risk |
| H06 | High | Installer optional `Wave` section / NDD storage path | Needs a complete Wave package or flash dump; do not attempt casually |
| H07 | High | Dynamic tracing/debug of content backend/NDD/SWP70 | Specialized; only if pursuing factory PCM/bit-exact engine |

## 10. Minimal first session (recommended order)

If time is short, run these first and stop/report on any surprise:

1. P0.1–P0.6 preflight/backup.
2. C01–C07 basic MIDI/UI captures.
3. C15–C17 Tempo SysEx + filter + transport.
4. S01–S05 baseline sound import, playback, export/diff.
5. A01/A04/A05 + F02 + Q01 (AEG attack/release, filter cutoff, volume/pan) from test variations.
6. W01/W02 (loop switch/start), W05–W09 (key/vel/root/tune/pan).
7. S08/S09/S12 (user sound roundtrip, mono, Sampler element).
8. Record all outcomes and exported `.Y3S` diffs; then plan next batch based on results.

## 11. Logging template

For each test record:

- Test ID / date / firmware version / app version
- Input file/package or SysEx frame (hex)
- Static prediction
- Actual result: Pass / Fail / Partial / Blocked
- Audible description (and recording filename)
- MIDI capture / screenshot / LED video filename
- Exported file diff (which bytes changed)
- Any crash/error code/device state
- Notes / follow-up action
