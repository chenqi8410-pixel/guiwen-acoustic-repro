#!/usr/bin/env python3
"""Per-version analysis of Guiwen offline renders and public WAV loops. Contains no synthesis code.
usage: analyze.py --renders DIR --wavs DIR --out DIR --version v2.0|v2.1
Run compare.py afterwards for the before/after table and figures."""
import argparse, json, csv, hashlib, glob, os
import numpy as np
from scipy import signal
from scipy.io import wavfile

ap = argparse.ArgumentParser()
for a in ("renders", "wavs", "out", "version"): ap.add_argument("--" + a, required=True)
A = ap.parse_args(); SR = 48000; DATA = A.out; os.makedirs(DATA, exist_ok=True)
db = lambda p: 10 * np.log10(np.maximum(p, 1e-30))
def load(n):
    x = np.stack([np.fromfile(f"{A.renders}/{n}.ch{c}.f32", "f4") for c in (0, 1)])
    return x, json.load(open(f"{A.renders}/{n}.json"))
def welch(x):
    f, p = signal.welch(x, SR, window="hann", nperseg=16384, noverlap=8192, axis=-1)
    return f, p.mean(axis=0)
BANDS = [("lt110", 0, 110), ("110_400", 110, 400), ("400_650", 400, 650), ("650_1800", 650, 1800), ("1800_2000", 1800, 2000), ("gt2000", 2000, 24001)]
def stats(x):
    f, p = welch(x); tot = p.sum()
    d = {"rms_dbfs": float(db(np.mean(x.astype("f8") ** 2))), "peak_dbfs": float(20 * np.log10(max(np.abs(x).max(), 1e-12)))}
    for n, lo, hi in BANDS:
        e = p[(f >= lo) & (f < hi)].sum(); d["share_pct_" + n] = float(100 * e / tot); d["bandlevel_db_" + n] = float(db(e * (f[1] - f[0])))
    d["centroid_hz"] = float((f * p).sum() / tot); d["rolloff95_hz"] = float(f[np.searchsorted(np.cumsum(p), 0.95 * tot)])
    return d
def write_csv(name, rows):
    with open(f"{DATA}/{name}", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys())); w.writeheader()
        for r in rows: w.writerow({k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items()})
def windows(x, win):
    n = int(win * SR)
    for s in range(0, x.shape[1] - n + 1, n): yield (s + n / 2) / SR, x[:, s:s + n]
def rise_metric(x, t0, t1):
    """largest and 99.9th pct rise (dB) of 50 ms RMS (5 ms hop) over the preceding 80 ms minimum"""
    m = x[:, int(t0 * SR):int(t1 * SR)].astype("f8"); p = (m ** 2).mean(axis=0); n, h, k = 2400, 240, 16
    c = np.concatenate([[0], np.cumsum(p)]); e = db(np.maximum((c[n::h] - c[:-n:h]) / n, 1e-9))  # -90 dB floor
    r = e[k:] - np.lib.stride_tricks.sliding_window_view(e, k + 1).min(axis=1)
    return float(r.max()), float(np.percentile(r, 99.9)), float(t0 + (np.argmax(r) + k) * h / SR)

# ---------- per-condition summary (identical windows for every version) ----------
names = sorted(os.path.basename(p)[:-5] for p in glob.glob(A.renders + "/*.json"))
summ = []; psd = {}; logs = {}; raw = {}
for n in names:
    x, j = load(n); c = j["config"]; dur = c["seconds"]; body = x[:, 2 * SR:(dur - 30) * SR]
    d = {"condition": n, "mode": c["mode"], "seconds": dur, "tinnitus": c["tinnitus"], "siren_filters_bypassed": c["bypass"], "seed": c["seed"]}
    d.update(stats(body)); mx, p999, at = rise_metric(x, 2, dur - 30); d.update({"rise80ms_max_db": mx, "rise80ms_p999_db": p999, "rise_max_at_s": at})
    d["sha256_ch0"] = hashlib.sha256(x[0].tobytes()).hexdigest()[:16]
    summ.append(d); psd[n] = welch(body); logs[n] = j; del x, body
write_csv("condition_summary.csv", summ); S = {d["condition"]: d for d in summ}
f = psd["bridge_off"][0]; keep = (f >= 20) & (f <= 12000)
write_csv("psd_db.csv", [dict({"hz": float(f[i])}, **{n: float(db(psd[n][1][i])) for n in names if n.endswith(("_off", "_bypass", "_tin"))}) for i in np.nonzero(keep)[0]])

# ---------- siren band ----------
def peaking(f0, Q, G):
    Am = 10 ** (G / 40); w = 2 * np.pi * f0 / SR; al = np.sin(w) / (2 * Q)
    return [1 + al * Am, -2 * np.cos(w), 1 - al * Am], [1 + al / Am, -2 * np.cos(w), 1 - al / Am]
fa = np.geomspace(20, 20000, 4000); H = np.ones_like(fa, dtype=complex)
for p_ in [(920, 1.15, -7.5), (1480, 1.35, -6.5)]:
    b, a = peaking(*p_); H *= signal.freqz(b, a, worN=fa, fs=SR)[1]
Hdb = 20 * np.log10(np.abs(H)); write_csv("analytic_siren_response.csv", [{"hz": float(u), "gain_db": float(g)} for u, g in zip(fa, Hdb)])
meas = []
for tag in ["downshift", "nap", "deep", "bridge"]:
    u, pon = psd[tag + "_off"]; _, pby = psd[tag + "_bypass"]; m = (u >= 650) & (u <= 1800)
    r = db(pon) - db(pby); e = np.interp(u, fa, Hdb)
    meas.append({"mode": tag, "band650_1800_reduction_db": float(db(pby[m].sum()) - db(pon[m].sum())),
                 "total_level_change_db": S[tag + "_off"]["rms_dbfs"] - S[tag + "_bypass"]["rms_dbfs"],
                 "band110_400_change_db": S[tag + "_off"]["bandlevel_db_110_400"] - S[tag + "_bypass"]["bandlevel_db_110_400"],
                 "median_abs_dev_from_analytic_db_650_1800": float(np.median(np.abs(r[m] - e[m])))})
write_csv("siren_filter_in_chain.csv", meas)

# ---------- tinnitus layer: ON minus OFF, same seed ----------
write_csv("tinnitus_on_off.csv", [{"mode": t, **{"delta_" + k: S[t + "_tin"][k] - S[t + "_off"][k] for k in ["rms_dbfs", "peak_dbfs", "bandlevel_db_110_400", "bandlevel_db_650_1800", "bandlevel_db_gt2000", "centroid_hz"]}} for t in ["downshift", "nap", "deep", "bridge"]])
nz = list(csv.DictReader(open(f"{A.renders}/noise_seam.csv")))
pc = np.array([float(r["percentile"]) for r in nz]); jp = np.array([float(r["jump"]) for r in nz]); mx_ = np.array([float(r["max_step"]) for r in nz]); md = np.array([float(r["median_step"]) for r in nz])
noise = {"seeds": len(nz), "seeds_step_exceeds_all_interior": int((jp > mx_).sum()), "seeds_step_above_p999": int((pc > 99.9).sum()), "median_end_start_step": float(np.median(jp)), "median_interior_step": float(np.median(md)),
         "max_step_over_interior_max": float((jp / mx_).max()), "median_step_percentile": float(np.median(pc))}
write_csv("noise_seam.csv", [{k: float(v) for k, v in r.items()} for r in nz])

# ---------- downshift trajectory ----------
x, j = load("downshift_off"); pul = np.array(j["pulses"]); traj = []
def bpm_cmd(t):
    p = t / 720
    return 86 if p < .25 else 86 - (p - .25) / .3 * 18 if p < .55 else 68 - (p - .55) / .27 * 13 if p < .82 else 55
def envelope(m):
    e = np.abs(signal.sosfiltfilt(signal.butter(4, [40, 300], "bandpass", fs=SR, output="sos"), m))
    return signal.sosfiltfilt(signal.butter(2, 12, fs=SR, output="sos"), e)[::480]
def env_ac(seg, bpm):
    e = envelope(seg.mean(axis=0)); e = e - e.mean(); ac = signal.correlate(e, e, "full", "fft")[len(e) - 1:]; ac = ac / (len(e) - np.arange(len(e))); ac /= ac[0]
    lag = int(round(60 / bpm * 100)); return float(ac[lag - 2:lag + 3].max())
for t, seg in windows(x, 10):
    ivs = np.diff(pul[(pul >= t - 5) & (pul < t + 5)]); s = stats(seg)
    traj.append({"t_s": t, "commanded_bpm": float(bpm_cmd(t)), "scheduled_pulse_bpm": float(60 / np.median(ivs)) if len(ivs) else float("nan"),
                 "centroid_hz": s["centroid_hz"], "rms_dbfs": s["rms_dbfs"], "env_autocorr_at_86bpm": env_ac(seg, 86), "env_autocorr_at_commanded": env_ac(seg, bpm_cmd(t))})
write_csv("downshift_trajectory.csv", traj); del x
def seg_mean(k, a, b): return float(np.mean([r[k] for r in traj if a <= r["t_s"] < b]))
down = {f"ac_{lab}_{a}_{b}": seg_mean(k, a, b) for a, b in [(0, 180), (600, 690)] for lab, k in [("86", "env_autocorr_at_86bpm"), ("cmd", "env_autocorr_at_commanded")]}

# ---------- downshift ground loop file ----------
sr, d = wavfile.read(f"{A.wavs}/downshift-ground.wav"); m = d.astype("f8").mean(axis=1) / 32768; beat = 60 / 86
e = envelope(m); t = np.arange(len(e)) / 100; sel = t >= 0.9
down["ground_wav_86bpm_modulation_depth_pct"] = float(100 * 2 * np.abs(np.mean((e[sel] - e[sel].mean()) * np.exp(-2j * np.pi * (86 / 60) * t[sel]))) / e[sel].mean())
n = int(.05 * sr); steps = []
for k in range(2, 14):
    i = int(round(k * beat * sr)); steps.append(float(db(np.mean(m[i:i + n] ** 2)) - db(np.mean(m[i - n:i] ** 2))))
down["ground_wav_median_beat_onset_step_db"] = float(np.median(steps))
mx, p999, at = rise_metric(np.stack([np.tile(m, 3)] * 2), 0, 30); down["ground_wav_rise80ms_max_db"] = mx

el = envelope(np.tile(m, 2))
write_csv("downshift_ground_envelope.csv", [{"t_s": i / 100, "envelope": float(v)} for i, v in enumerate(el[500:1500], start=500)])

# ---------- tactical nap ----------
x, j = load("nap_off"); nap = []; tr = {round(r["t"]): r for r in j["trace"]}
for t, seg in windows(x, 10):
    s = stats(seg); r = tr.get(int(t), {})
    nap.append({"t_s": t, "centroid_hz": s["centroid_hz"], "rms_dbfs": s["rms_dbfs"], "share_pct_650_1800": s["share_pct_650_1800"], "share_pct_gt2000": s["share_pct_gt2000"], "session_lowpass_hz": float(r.get("depthHz", float("nan")))})
write_csv("nap_trajectory.csv", nap)
phases = []
for nm, a, b in [("opening_2_120", 2, 120), ("opening_90_120", 90, 120), ("middle_120_780", 120, 780), ("wake_780_870", 780, 870), ("wake_850_870", 850, 870), ("wake_874_894", 874, 894), ("last6_894_900", 894, 900), ("chime_900_911", 900, 911)]:
    sg = x[:, a * SR:b * SR]; s = stats(sg); hz = [r["depthHz"] for r in j["trace"] if a <= r["t"] < b]; on = [o for o in j["onsets"] if a <= o < b]
    phases.append({"phase": nm, "rms_dbfs": s["rms_dbfs"], "peak_dbfs": s["peak_dbfs"], "centroid_hz": s["centroid_hz"], "share_pct_110_400": s["share_pct_110_400"], "share_pct_650_1800": s["share_pct_650_1800"],
                   "share_pct_gt2000": s["share_pct_gt2000"], "bandlevel_db_400_650": s["bandlevel_db_400_650"], "lowpass_hz_median": float(np.median(hz)) if hz else float("nan"),
                   "median_note_gap_s": float(np.median(np.diff(on))) if len(on) > 2 else float("nan")})
write_csv("nap_phases.csv", phases)
mx, p999, at = rise_metric(x, 770, 910.9)
sec = [float(db(np.mean(x[:, i * SR:(i + 1) * SR].astype("f8") ** 2))) for i in range(765, 911)]
write_csv("nap_end_1s.csv", [{"t_s": 765 + i + .5, "rms_dbfs": v} for i, v in enumerate(sec)])
napx = {"end_region_rise80ms_max_db": mx, "end_region_rise_at_s": at}
del x

# ---------- anti-rumination ----------
x, j = load("deep_off"); pan = []
for t, seg in windows(x, 2):
    l, r = seg[0].astype("f8"), seg[1].astype("f8"); u, p = welch(seg)
    pan.append({"t_s": t, "ild_db_L_minus_R": float(db(np.mean(l ** 2)) - db(np.mean(r ** 2))), "interchannel_corr": float(np.corrcoef(l, r)[0, 1]),
                "share_pct_gt2000": float(100 * p[u >= 2000].sum() / p.sum()), "rms_dbfs": float(db(np.mean(seg.astype("f8") ** 2))), "centroid_hz": float((u * p).sum() / p.sum())})
write_csv("antirumination_panning.csv", pan); del x
core = [r for r in pan if 4 <= r["t_s"] <= 1770]; ild = np.array([r["ild_db_L_minus_R"] for r in core])
u, P = signal.periodogram(ild - ild.mean(), 0.5, nfft=1 << 16); o = signal.find_peaks(P)[0]; o = o[np.argsort(P[o])][::-1][:2]
lp = [(r["t"], r["depthHz"]) for r in j["trace"]]
write_csv("antirumination_lowpass.csv", [{"t_s": a, "session_lowpass_hz": b} for a, b in lp])
deep = {"ild_min_db": float(ild.min()), "ild_max_db": float(ild.max()), "ild_abs_p95_db": float(np.percentile(np.abs(ild), 95)), "ild_dominant_periods_s": [float(1 / u[k]) for k in o],
        "corr_median": float(np.median([r["interchannel_corr"] for r in core])), "gt2000_share_max_pct": float(max(r["share_pct_gt2000"] for r in core)),
        "lowpass_hz_min_after_5s": float(min(b for a, b in lp if a > 5)), "lowpass_hz_max_after_5s": float(max(b for a, b in lp if a > 5)), "lowpass_hz_max_all": float(max(b for a, b in lp)),
        "lowpass_first_t_at_or_below_1200": float(next((a for a, b in lp if b <= 1200), float("nan")))}

# ---------- seeds / determinism ----------
res = []
for c in (0, 1):
    a_ = np.fromfile(f"{A.renders}/bridge_off.ch{c}.f32", "f4").astype("f8"); b_ = np.fromfile(f"{A.renders}/bridge_rep.ch{c}.f32", "f4").astype("f8")
    res.append(float(db(np.mean((a_ - b_) ** 2) / np.mean(a_ ** 2))))
seeds = [S["bridge_off"]] + [S[f"bridge_seed{k}"] for k in (2, 3, 4, 5)]
rep = {"same_seed_residual_db": res, "seed_range": {k: [float(min(s[k] for s in seeds)), float(max(s[k] for s in seeds))] for k in ["rms_dbfs", "centroid_hz", "share_pct_650_1800", "share_pct_gt2000"]}}

# ---------- WAV loop seams ----------
def seam(path):
    sr, d = wavfile.read(path); x = d.astype("f8") / 32768; name = os.path.basename(path)[:-4]; L = len(x)
    train = name.startswith("training")
    fade = 0.0 if name == "unlock" else (max(0.35, 60 / 132) if A.version != "v2.0" else 0.018) if train else 0.9 if name.startswith("post-incident") else 0.85
    jump = np.abs(x[0] - x[-1]); diffs = np.abs(np.diff(x, axis=0)); y = np.concatenate([x, x]); n = int(.02 * sr)
    def step(i): return np.abs(db((y[i - n:i] ** 2).mean(axis=0) + 1e-20) - db((y[i:i + n] ** 2).mean(axis=0) + 1e-20)).max()
    steps = np.array([step(i) for i in np.arange(n, L - n, int(.005 * sr))]); s0 = step(L)
    N, H_ = 1024, 256; w = np.hanning(N); m = y.mean(axis=1)
    def flux(i):
        a = np.abs(np.fft.rfft(m[i - N:i] * w)); b = np.abs(np.fft.rfft(m[i:i + N] * w)); return float(np.linalg.norm(b - a) / (np.linalg.norm(a) + 1e-12))
    fl = np.array([flux(i) for i in range(N, L - N, H_)]); f0 = flux(L)
    d2 = np.abs(np.diff(y, 2, axis=0)).max(axis=1); trans = d2[L - 3:L + 2].max() / (np.percentile(d2[:L - 4], 99.9) + 1e-12)
    wn = int(.05 * sr); lev = np.array([db((x[i:i + wn] ** 2).mean() + 1e-20) for i in range(0, L - wn + 1, wn)]); nf = int(round(fade * sr / wn)); ref = np.median(lev[nf:])
    out = {"file": name, "duration_s": L / sr, "crossfade_s": float(fade), "seam_jump_fs": float(jump.max()), "seam_jump_percentile": float(100 * (diffs.max(axis=1) <= jump.max()).mean()),
           "rms_step_20ms_db": float(s0), "rms_step_percentile": float(100 * (steps <= s0).mean()), "spectral_flux_seam": f0, "spectral_flux_percentile": float(100 * (fl <= f0).mean()),
           "second_diff_transient_ratio": float(trans),
           "xfade_level_max_db": float((lev[:nf] - ref).max()) if nf else float("nan"), "xfade_level_min_db": float((lev[:nf] - ref).min()) if nf else float("nan"),
           "rest_level_p1_db": float(np.percentile(lev[nf:], 1) - ref), "rest_level_p99_db": float(np.percentile(lev[nf:], 99) - ref),
           "seam_signed_step_db": float("nan"), "beat_signed_step_median_db": float("nan"), "beat_signed_step_max_db": float("nan"), "first_beat_level_re_median_db": float("nan"), "other_beats_max_abs_dev_db": float("nan"),
           "sha256": hashlib.sha256(open(path, "rb").read()).hexdigest()}
    if train:  # compare the loop point with the other 23 beat onsets (132 BPM)
        bt = 60 / 132 * sr
        sg = lambda i: float(db((y[i:i + n] ** 2).mean()) - db((y[i - n:i] ** 2).mean()))
        others = [sg(int(round(k * bt))) for k in range(1, 24)]
        lv = np.array([db((x[int(round(k * bt)):int(round((k + 1) * bt))] ** 2).mean()) for k in range(24)]); med = np.median(lv[1:])
        out.update({"seam_signed_step_db": sg(L), "beat_signed_step_median_db": float(np.median(others)), "beat_signed_step_max_db": float(max(others)),
                    "first_beat_level_re_median_db": float(lv[0] - med), "other_beats_max_abs_dev_db": float(np.abs(lv[1:] - med).max())})
    return out
seams = [seam(p) for p in sorted(glob.glob(A.wavs + "/*.wav"))]; write_csv("wav_loop_seams.csv", seams)
json.dump({"version": A.version, "chrome": logs["bridge_off"]["chrome"], "downshift": down, "nap": napx, "nap_phases": phases, "antirumination": deep,
           "noise_buffer": noise, "determinism": rep, "siren_in_chain": meas}, open(f"{DATA}/summary.json", "w"), indent=2)
print("done", A.version)
