# SEQTRAK tap-tempo PGM builder

A Python-only command-line tool that takes the **original stock SEQTRAK OS 2.00.2 `.PGM`**, decompresses it, applies the tap-tempo ARM patch, recompresses it, updates the PGM checksum/length fields, and writes a new PGM.

**It does not flash the instrument.** It never changes the input file and refuses to overwrite an existing output.

## Patch controls

Hold **PAGE** or **BPM+**, then tap the synth pads. The **LEFT** side pads (degrees 1, 4 and 5) are counted as eighth notes; the **RIGHT** side pads (2, 3, 6 and 7) are quarter notes.

Eight consecutive taps on the same side set the tempo. Further taps update it using the latest eight. Changing sides, releasing PAGE/BPM+, or waiting two seconds resets the sequence. Pads continue to sound normally so don't worry if it doesn't feel different.

## Requirements

- Python 3.9 or newer
- Internet connection for the one-time installation of `keystone-engine`
- Original stock SEQTRAK OS 2.00.2 `8Z33OS_.PGM`: Download it from [here.](https://usa.yamaha.com/support/updates/seqtrak-os-updater.html)

The LZSS encoder/decoder is implemented in Python. No C compiler is required.

## Install the virtual environment

Unzip this folder and open a terminal in it.

**Windows (PowerShell):**
```powershell
py -3 setup_venv.py
```

**macOS / Linux:**
```bash
python3 setup_venv.py
```

This creates `.venv/` and installs the dependency. You do not need to activate the environment.

## Build

Put your original PGM in this folder or pass its full path.

**Windows:**
```powershell
.venv\Scripts\python.exe build_tap_tempo.py "8Z33OS_.PGM"
```

**macOS / Linux:**
```bash
.venv/bin/python build_tap_tempo.py "8Z33OS_.PGM"
```

Default output: `8Z33OS_tap_tempo.PGM`, next to the input file.

Choose another output path:
```bash
.venv/bin/python build_tap_tempo.py "/path/to/8Z33OS_.PGM" -o "/path/to/SEQTRAK_tap_tempo.PGM"
```
(On Windows, replace `.venv/bin/python` with `.venv\Scripts\python.exe`.)

## Hardware install

To install the newly built patch on the hardware, you must have access to a USB drive that can plug into the Seqtrak. You can use a hub for this if you need to but Yamaha doesn't recommend it. Make sure the battery is charged.

To format the USB, plug it in while the Seqtrak is turned off. While holding down the **DX** knob and the **Undo/Redo** button, turn the Seqtrak on. This will erase everything on the USB.

Plug the USB into your computer and drag the `8Z33OS__tap_tempo.PGM` file onto it (no folders, just straight onto the drive). Rename it to `8Z33OS_.PGM`. Eject the drive and plug it back into the Seqtrak.

To flash the firmware, hold down the **Kick** knob and the **Bar length** button and turn the Seqtrak on. After a few seconds the top row of knobs will begin flashing green. The bottom row will light up as the install progresses; when it is done, the Seqtrak will reboot. If the LED column in the orange section lights up all red, the install has failed - check your filenames, and if it's not that then I probably can't help you.

## Checks performed

Before writing the output, the builder checks the PGM's declared length, decompresses the firmware and checks its `#8Z33` signature, and verifies the original instruction words at every patch site. It refuses to patch a different firmware layout. It then assembles the ARM hooks, recompresses and round-trip checks the program image, checks the first 0x400 compressed bytes against the stock installer prefix, and verifies the PGM checksum and length fields.

## Development / offline tests

The test suite does not need a stock PGM or a SEQTRAK. It builds a synthetic
firmware image and exercises the full container → decompress → patch →
recompress → validate path, plus LZSS round-trips and patch-safety checks.

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
```

(Windows venv created by `setup_venv.py`: `.venv\Scripts\python.exe -m pip install -r requirements-dev.txt`
then `.venv\Scripts\python.exe -m pytest -q`.)

Tests also run in GitHub Actions on every push and pull request.

## Important

- Keep the untouched stock PGM as your recovery copy.
- This tool creates an update file only; it does not connect to or flash the SEQTRAK.
- The patch targets the specific stock OS 2.00.2 image used to develop it. Do not use it on other firmware versions.
- The tap-tempo patch has since been confirmed working on hardware by the patch author. Flashing firmware always carries risk.
