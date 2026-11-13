#!/usr/bin/env python3
"""Create a local Python virtual environment and install dependencies."""
from pathlib import Path
import subprocess, sys, venv
root = Path(__file__).resolve().parent
env = root / ".venv"
venv.EnvBuilder(with_pip=True).create(env)
python = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
subprocess.check_call([str(python), "-m", "pip", "install", "--upgrade", "pip"])
subprocess.check_call([str(python), "-m", "pip", "install", "-r", str(root / "requirements.txt")])
print("\nReady. See README.md for the command to build your PGM.")
