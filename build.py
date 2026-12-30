#!/usr/bin/env python3
import subprocess, sys
cmd=[sys.executable,"-m","PyInstaller","--noconfirm","--onefile","--windowed","--name","puppy-cutout","--collect-all","cutoutcore","puppy_cutout.py"]
print("Running:"," ".join(cmd)); raise SystemExit(subprocess.call(cmd))
