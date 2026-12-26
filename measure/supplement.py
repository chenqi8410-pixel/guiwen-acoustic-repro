#!/usr/bin/env python3
"""Supplementary probes added after the v2.2 renders, applied identically to all three releases.
usage: supplement.py --renders v2.0=DIR v2.1=DIR v2.2=DIR --out data/comparison
(1) Tactical Nap closing sound: 80 ms level rise counted only where the later 50 ms window exceeds a level gate,
    and time from 900.0 s to within 20 dB and 3 dB of the chime's loudest 50 ms window.
(2) Downshift: 40-300 Hz envelope autocorrelation at control tempo lags, not only 55/86 BPM."""
import argparse, csv, os
import numpy as np
from scipy import signal
ap = argparse.ArgumentParser(); ap.add_argument("--renders", nargs=3, required=True); ap.add_argument("--out", required=True)
A = ap.parse_args(); SR = 48000; D = dict(a.split("=", 1) for a in A.renders)
def load(v, n): return np.stack([np.fromfile(f"{D[v]}/{n}.ch{c}.f32", "f4") for c in (0, 1)]).astype("f8")
def envelope(m):
    e = np.abs(signal.sosfiltfilt(signal.butter(4, [40, 300], "bandpass", fs=SR, output="sos"), m))
    return signal.sosfiltfilt(signal.butter(2, 12, fs=SR, output="sos"), e)[::480]
def env_ac(seg, bpm):  # same definition as analyze.py
    e = envelope(seg.mean(axis=0)); e = e - e.mean(); ac = signal.correlate(e, e, "full", "fft")[len(e) - 1:]; ac = ac / (len(e) - np.arange(len(e))); ac /= ac[0]
    lag = int(round(60 / bpm * 100)); return float(ac[lag - 2:lag + 3].max())
rows = []
for v in D:
    x = load(v, "nap_off"); ts = np.arange(897, 910.9, 0.01); n = int(.05 * SR)
    e = np.array([10 * np.log10(np.mean(x[:, int(t * SR):int(t * SR) + n] ** 2) + 1e-30) for t in ts]); r = e[8:] - e[:-8]
    for gate in (-60, -50, -40):
        rows.append({"release": v, "probe": f"nap end: largest 80 ms rise, later level above {gate} dBFS", "value": round(float(np.max(np.where(e[8:] > gate, r, -999))), 2), "unit": "dB"})
    os.makedirs(f"{A.out}/../{v}", exist_ok=True)
    with open(f"{A.out}/../{v}/nap_chime_50ms.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["t_s", "rms50ms_dbfs"]); w.writerows((round(float(t), 2), round(float(max(l, -100)), 2)) for t, l in zip(ts, e))
    k = ts >= 900.0; tt, ee = ts[k], e[k]
    for d in (20, 3):
        rows.append({"release": v, "probe": f"nap chime: time after 900 s to within {d} dB of its peak", "value": round(float(tt[np.argmax(ee > ee.max() - d)] - 900), 2), "unit": "s"})
    rows.append({"release": v, "probe": "nap: lowest 50 ms level between 899 and 901 s", "value": round(float(e[(ts >= 899) & (ts <= 901)].min()), 1), "unit": "dBFS"})
    x = load(v, "downshift_off")
    for a, b in ((0, 180), (600, 690)):
        for bpm in (55, 70, 86, 100, 120):
            rows.append({"release": v, "probe": f"downshift envelope autocorrelation, {a}-{b} s, lag of {bpm} BPM", "value": round(float(np.mean([env_ac(x[:, s * SR:(s + 10) * SR], bpm) for s in range(a, b, 10)])), 3), "unit": "r"})
with open(f"{A.out}/supplementary_probes.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
for r in rows: print(r["release"], r["probe"], r["value"])
