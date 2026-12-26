#!/usr/bin/env python3
"""Run only the loop-seam analysis (no synthesis code or renders needed).
usage: wav_seams_only.py --wavs DIR --out FILE --version v2.0|v2.1"""
import argparse, csv, glob, hashlib, os, pathlib
import numpy as np
from scipy.io import wavfile
ap = argparse.ArgumentParser()
for a in ("wavs", "out", "version"): ap.add_argument("--" + a, required=True)
A = ap.parse_args()
src = (pathlib.Path(__file__).parent / "analyze.py").read_text()
db = lambda p: 10 * np.log10(np.maximum(p, 1e-30))
exec(src[src.index("def seam(path):"):src.index("seams = [seam(p)")])  # same function as the full analysis
rows = [seam(p) for p in sorted(glob.glob(A.wavs + "/*.wav"))]
with open(A.out, "w", newline="") as f:
    w = csv.DictWriter(f, rows[0].keys()); w.writeheader(); w.writerows({k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items()} for r in rows)
print(len(rows), "files ->", A.out)
