# Tooling notes

## 13. Tooling notes

**C recompressor (encoder + decoder, byte-exact vs. stock):** `lzss.c`, built this session — Okumura reference LZSS (binary-tree match finder for the encoder). See §10c for verification results. Build: `gcc -O2 -o lzss lzss.c`; `lzss d in.lz out.bin` / `lzss e in.bin out.lz`.

**Python LZSS decompressor** (core loop, Okumura-style, zero-filled window — same format, useful for quick one-off decoding without compiling):

```python
def unlzss(src, init=0x00):
    N, F, T = 4096, 18, 2
    buf = bytearray([init]) * N
    r = N - F
    out = bytearray()
    i = 0
    flags = 0
    n = len(src)
    while i < n:
        flags >>= 1
        if not (flags & 0x100):
            flags = src[i] | 0xFF00
            i += 1
            if i >= n:
                break
        if flags & 1:
            c = src[i]; i += 1
            out.append(c); buf[r] = c; r = (r + 1) & (N - 1)
        else:
            a, b = src[i], src[i+1]; i += 2
            pos = a | ((b & 0xF0) << 4)
            length = (b & 0x0F) + T + 1
            for k in range(length):
                c = buf[(pos + k) & (N - 1)]
                out.append(c); buf[r] = c; r = (r + 1) & (N - 1)
    return bytes(out)
```

Apply to the Program section starting at file offset `0x100104` in the original `.PGM`.

**Ghidra import:** Raw Binary, Language `ARM:LE:32:v7` (or similar v7 variant), Image Base `0x20040000`. Verify against the §4 vector-table landmark before trusting any cross-reference output.

**Session 4 helpers (Python, `capstone` + `unicorn`; `pip install capstone unicorn --break-system-packages`).** Name helper scripts anything *except* `dis.py`.

```python
BASE = 0x20040000                      # image load address; file offset = VA - BASE
def fo(va): return va - BASE
def ram2rom(a):                        # RAM alias -> ROM address (two boot-copied ranges)
    if 0x10000000 <= a < 0x105fdaf8: return a - 0x10000000 + 0x20090400
    if 0x105fdaf8 <= a < 0x10613b60: return a - 0x105fdaf8 + 0x2068def8
    return a
# patching: code seen at RAM address R lives at file offset  R - 0x10000000 + 0x50400
```

*Caller search that works for both address views:* decode every ARM `BL` (`(w & 0x0F000000) == 0x0B000000`, 24-bit signed offset `<< 2`, target = `pc + 8 + off`) **twice** — once with `pc = ROM address`, once with `pc = ROM - 0x20090400 + 0x10000000` — and match either the ROM or the RAM-alias target. Code in the boot-copied range executes (and is called) at the RAM alias, so a ROM-only search finds nothing.

*Recovering a runtime-built table by emulation (used for the `0x11128db0` parameter table):* map the whole image at `0x20040000` and zero RAM at `0x11000000`; set `LR` to a sentinel; start at the init function (`0x20194b4c`); in a code hook skip every `bl`/`blx` (`reg_write(PC, addr+4)`); add a lazy-map hook for unmapped accesses; stop at the sentinel or an instruction cap; then read the RAM range. For tables filled by `movw/movt` constants, a simple register-tracker over capstone output (record `r1`=key and the last `str` source at each `bl` to the insert helper) also works and reproduced all 128 entries of `FUN_2022e044`.

*Output files from session 4:* `seqtrak_param_table.csv` (all 290 rows: idx, ah, am, al, data_len, per-part flag).

---

*Last updated: session 4. Status: the flashing pipeline is proven on real hardware (§10). The tempo-change path is now traced end to end in the firmware: panel `bpm+`/`bpm-` controls (§11d-7) → listener `0x200bce24` → `on_button` `0x200bccc0` → hold/auto-repeat timers → `bump` `0x200bcba4` → **`set_param(mgr, 0x29, bpm)` at `0x200a8c50`**, where `0x29` is Tempo's row (`30 40 76`) in a 290-row runtime-built parameter table recovered by emulation (§11d-3). Session 3's conclusion (that the category-`0x61` tree holds Tempo) was wrong and is corrected in §11d-1; §8e's "static search is hopeless" conclusion was a missing-mirror artifact and is withdrawn. **No patch has been written.** Requested tap-tempo gestures: `page` + any synth pad, or `bpm+` + any synth pad (both); the `master` control is the hardware **ALL** button (ALL + BPM+ = metronome toggle, user-reported). §11d-11b/c record the BPM release/press behaviour and the timer system (tick `0x200b8c20`, `dt = mgr[2] = 10` ms; the manager runs as task #8 in the setup function at `0x200919b4…`). The tap-tempo behaviour is now fully specified in §11d-11a (8-tap rolling window, left pads = eighths, right pads = quarters, 2 s timeout or release, pads keep sounding). The tap-tempo patch (build 1) is written, emulator-tested (35 checks) and packaged as `tap-tempo/8Z33OS_.PGM` (§11d-11e), but has not been flashed. Top priority next: a hardware test of whether `set_param` changes the real tempo (U3).*
