#!/usr/bin/env python3
"""v2.0 -> v2.1 -> v2.2 comparison table and figures from analyze.py / verify-routing.mjs / supplement.py outputs.
usage: compare.py [repro_root]"""
import sys, json, csv, os
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
ROOT = sys.argv[1] if len(sys.argv) > 1 else "."
V = ("v2.0", "v2.1", "v2.2"); FIG = f"{ROOT}/figures"; CMP = f"{ROOT}/data/comparison"
os.makedirs(FIG, exist_ok=True)
def read(p):
    with open(p) as f: return list(csv.DictReader(f))
def rows(v, n): return read(f"{ROOT}/data/{v}/{n}")
def col(v, n, k): return np.array([float(r[k]) for r in rows(v, n)])
J = {v: json.load(open(f"{ROOT}/data/{v}/summary.json")) for v in V}
RT = {v: json.load(open(f"{ROOT}/data/{v}/routing.json")) for v in V}
S = {v: {r["condition"]: r for r in rows(v, "condition_summary.csv")} for v in V}
P = {v: {r["phase"]: r for r in rows(v, "nap_phases.csv")} for v in V}
W = {v: {r["file"]: r for r in rows(v, "wav_loop_seams.csv")} for v in V}
T = {v: {r["mode"]: r for r in rows(v, "tinnitus_on_off.csv")} for v in V}
SUP = {(r["release"], r["probe"]): float(r["value"]) for r in read(f"{CMP}/supplementary_probes.csv")}
out = []
def add(item, metric, unit, f): out.append({"item": item, "metric": metric, "unit": unit, **{v: f(v) for v in V}})
r = lambda x, n=2: round(float(x), n)
for k, lab in [("ground_wav_86bpm_modulation_depth_pct", "ground-loop 86 BPM modulation depth"), ("ground_wav_median_beat_onset_step_db", "ground-loop median step at 86 BPM beat positions"), ("ground_wav_rise80ms_max_db", "ground-loop largest 80 ms rise")]:
    add("downshift", lab, "%" if "pct" in k else "dB", lambda v: r(J[v]["downshift"][k]))
for k in ["xfade_level_max_db", "rest_level_p99_db"]:
    add("downshift", "ground-loop " + k, "dB", lambda v: r(W[v]["downshift-ground"][k]))
for p in [p for (vv, p) in SUP if vv == "v2.0" and p.startswith("downshift")]:
    add("downshift", p, "r", lambda v: SUP[(v, p)])
for ph in P["v2.0"]:
    for k, u in [("rms_dbfs", "dBFS"), ("centroid_hz", "Hz"), ("lowpass_hz_median", "Hz"), ("share_pct_650_1800", "%")]:
        add("nap", f"{ph}: {k}", u, lambda v: r(P[v][ph][k]))
for ph in ("wake_780_870", "wake_874_894"):
    add("nap", f"{ph}: level re middle_120_780 of same release", "dB", lambda v: r(float(P[v][ph]["rms_dbfs"]) - float(P[v]["middle_120_780"]["rms_dbfs"])))
add("nap", "end region: largest 80 ms rise (ungated indicator)", "dB", lambda v: r(J[v]["nap"]["end_region_rise80ms_max_db"]))
for p in [p for (vv, p) in SUP if vv == "v2.0" and p.startswith("nap")]:
    add("nap", p, "", lambda v: SUP[(v, p)])
for m in ("downshift", "nap", "deep", "bridge"):
    add("tinnitus", f"{m}: RMS change, layer on vs off", "dB", lambda v: r(T[v][m]["delta_rms_dbfs"], 3))
    add("tinnitus", f"{m}: share above 2 kHz, layer on", "%", lambda v: r(S[v][m + "_tin"]["share_pct_gt2000"], 3))
    add("tinnitus", f"{m}: share 650-1800 Hz, layer on", "%", lambda v: r(S[v][m + "_tin"]["share_pct_650_1800"], 3))
for k in ["seeds", "seeds_step_exceeds_all_interior", "median_end_start_step", "median_interior_step", "max_step_over_interior_max"]:
    add("tinnitus", "noise buffer: " + k, "", lambda v: r(J[v]["noise_buffer"][k], 4))
for k in ["lowpass_hz_min_after_5s", "lowpass_hz_max_after_5s", "lowpass_first_t_at_or_below_1200"]:
    add("anti-rumination", k, "", lambda v: r(J[v]["antirumination"][k]) if J[v]["antirumination"][k] == J[v]["antirumination"][k] else "never")
for k in ["rolloff95_hz", "centroid_hz"]:
    add("anti-rumination", k, "Hz", lambda v: r(S[v]["deep_off"][k]))
def yes(x): return "path removed" if x is None else x
add("routing", "backup media element through both siren filters", "bool", lambda v: yes(RT[v]["fallback"]["all_paths_through_siren_filters"]))
add("routing", "closing sound through both siren filters", "bool", lambda v: RT[v]["chime"]["all_paths_through_siren_filters"])
add("routing", "unlock media element through both siren filters", "bool", lambda v: RT[v]["unlock"]["all_paths_through_siren_filters"])
for k in ["normal", "with_both_filter_gains_0dB", "after_gains_restored", "with_parallel_bypass_added", "with_filter_output_disconnected"]:
    add("status flag", "safetyGuard " + k, "bool", lambda v: RT[v]["safetyGuard"][k])
for n in ("training-ground", "training-breath", "training-mask"):
    for k, u in [("seam_signed_step_db", "dB"), ("beat_signed_step_median_db", "dB"), ("first_beat_level_re_median_db", "dB"), ("second_diff_transient_ratio", "")]:
        add("training seams", f"{n}: {k}", u, lambda v: r(W[v][n][k], 3))
FRONT = [n for n in W["v2.0"] if n.split("-")[0] in ("anti", "downshift", "home", "tactical")]
add("loops", "12 original frontline files: highest seam level-step percentile", "pct", lambda v: r(max(float(W[v][n]["rms_step_percentile"]) for n in FRONT)))
add("loops", "12 original frontline files: highest second-difference ratio", "", lambda v: r(max(float(W[v][n]["second_diff_transient_ratio"]) for n in FRONT)))
add("loops", "12 original frontline files: highest crossfade-region level", "dB", lambda v: r(max(float(W[v][n]["xfade_level_max_db"]) for n in FRONT)))
add("loops", "downshift-breath seam sample-step percentile", "pct", lambda v: r(W[v]["downshift-breath"]["seam_jump_percentile"]))
add("loops", "all files: highest second-difference ratio", "", lambda v: r(max(float(x["second_diff_transient_ratio"]) for x in W[v].values())))
add("loops", "number of loop and unlock files", "count", lambda v: len(W[v]))
add("loops", "files changed relative to v2.0", "count", lambda v: sum(n not in W["v2.0"] or W["v2.0"][n]["sha256"] != x["sha256"] for n, x in W[v].items()))
for m in ("downshift", "nap", "deep", "bridge"):
    for k, u in [("rms_dbfs", "dBFS"), ("peak_dbfs", "dBFS"), ("centroid_hz", "Hz"), ("share_pct_650_1800", "%"), ("share_pct_gt2000", "%"), ("rise80ms_max_db", "dB")]:
        add("session", f"{m}: {k}", u, lambda v: r(S[v][m + "_off"][k], 4))
    add("session", f"{m}: siren filters, 650-1800 Hz reduction", "dB", lambda v: r([x for x in J[v]["siren_in_chain"] if x["mode"] == m][0]["band650_1800_reduction_db"]))
with open(f"{CMP}/comparison_v20_v21_v22.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
json.dump(out, open(f"{CMP}/comparison_v20_v21_v22.json", "w"), indent=1)

# ---------- figures (double-column width) ----------
plt.rcParams.update({"font.size": 8, "font.family": "DejaVu Sans", "axes.grid": True, "grid.alpha": .3, "lines.linewidth": 1.1, "savefig.dpi": 400, "legend.fontsize": 7, "axes.titlesize": 8.5})
ST = {"v2.0": dict(color="0.55", ls="--"), "v2.1": dict(color="#D55E00", ls=":"), "v2.2": dict(color="#0072B2", ls="-")}
BAR = {"v2.0": "0.72", "v2.1": "#D55E00", "v2.2": "#0072B2"}
NAMES = {"downshift": "Downshift", "nap": "Tactical Nap", "deep": "Anti-Rumination", "bridge": "Bridge"}
def save(fig, n): fig.tight_layout(); fig.savefig(f"{FIG}/{n}.png"); fig.savefig(f"{FIG}/{n}.pdf"); plt.close(fig)
def bars(a, labels, f):
    X = np.arange(len(labels))
    for k, v in enumerate(V): a.bar(X + (k - 1) * .27, [f(v, i) for i in range(len(labels))], .27, color=BAR[v], label=v)
    a.set_xticks(X); a.set_xticklabels(labels)

fig = plt.figure(figsize=(7.2, 6.6)); g = fig.add_gridspec(3, 2)
ax = fig.add_subplot(g[0, :]); ax.semilogx(col("v2.0", "analytic_siren_response.csv", "hz"), col("v2.0", "analytic_siren_response.csv", "gain_db"), "k", label="analytical (same filters in all releases)")
for v, mk in zip(V, ["o", "x", "+"]):
    u = col(v, "psd_db.csv", "hz"); d = col(v, "psd_db.csv", "bridge_off") - col(v, "psd_db.csv", "bridge_bypass"); i = np.unique(np.searchsorted(u, np.geomspace(60, 6000, 36)))
    ax.semilogx(u[i], d[i], mk, ms=4, mfc="none", color=ST[v]["color"], label=f"in chain, Bridge, {v}")
ax.axvspan(650, 1800, color="0.9", zorder=0); ax.set_xlim(40, 10000); ax.set_ylim(-14, 2); ax.set_ylabel("Filter gain (dB)"); ax.legend(); ax.set_title("Siren-band filters")
for i, (m, lab) in enumerate(NAMES.items()):
    a = fig.add_subplot(g[1 + i // 2, i % 2])
    for v in V: a.semilogx(col(v, "psd_db.csv", "hz"), col(v, "psd_db.csv", m + "_off"), lw=.7, label=v, **ST[v])
    a.axvspan(650, 1800, color="0.9", zorder=0); a.set_xlim(30, 8000); a.set_ylim(-145, -15); a.set_title(lab); a.set_ylabel("PSD (dBFS/Hz)")
    if i >= 2: a.set_xlabel("Frequency (Hz)")
    if i == 0: a.legend()
save(fig, "fig1_frequency_response")

fig, ax = plt.subplots(3, 1, figsize=(7.2, 6.2))
for v in V: ax[0].plot(col(v, "downshift_ground_envelope.csv", "t_s") - 5, col(v, "downshift_ground_envelope.csv", "envelope"), lw=.8, label=v, **ST[v])
ax[0].axvline(5, color="0.3", lw=.6, ls=":"); ax[0].set_xlabel("Time in looped ground file (s); dotted line = loop boundary"); ax[0].set_ylabel("40-300 Hz envelope"); ax[0].legend(ncol=3); ax[0].set_title("Post-Call Downshift: ground loop")
bpms = (55, 70, 86, 100, 120)
for a, (lo, hi) in zip(ax[1:], [(0, 180), (600, 690)]):
    bars(a, [f"{b} BPM" for b in bpms], lambda v, i: SUP[(v, f"downshift envelope autocorrelation, {lo}-{hi} s, lag of {bpms[i]} BPM")])
    a.set_ylabel("Envelope\nautocorrelation"); a.set_title(f"Session, {lo}-{hi} s: autocorrelation at tempo lags"); a.set_ylim(-.12, .75)
ax[1].legend(ncol=3)
save(fig, "fig2_downshift_v20_v22")

fig = plt.figure(figsize=(7.2, 7.4)); g = fig.add_gridspec(4, 2)
for row, (k, lab) in enumerate([("session_lowpass_hz", "Session low-pass (Hz)"), ("centroid_hz", "Centroid (Hz)"), ("rms_dbfs", "RMS, 10 s (dBFS)")]):
    a = fig.add_subplot(g[row, :])
    for v in V: a.plot(col(v, "nap_trajectory.csv", "t_s") / 60, col(v, "nap_trajectory.csv", k), label=v, **ST[v])
    a.set_ylabel(lab)
    if row == 0: a.legend(ncol=3); a.set_title("Tactical Nap, 15 min")
    if row == 2: a.set_xlabel("Session time (min)")
a = fig.add_subplot(g[3, 0]); ph = ["opening_90_120", "middle_120_780", "wake_850_870", "wake_874_894"]
bars(a, ["90-120 s", "120-780 s", "850-870 s", "874-894 s"], lambda v, i: float(P[v][ph[i]]["share_pct_650_1800"])); a.set_ylabel("Energy at 650-1800 Hz (%)"); a.set_title("Siren-band share by phase")
a = fig.add_subplot(g[3, 1])
for v in V: a.plot(col(v, "nap_chime_50ms.csv", "t_s"), col(v, "nap_chime_50ms.csv", "rms50ms_dbfs"), label=v, **ST[v])
a.axvline(900, color="0.4", lw=.6, ls=":"); a.set_xlim(897, 911); a.set_ylim(-100, -10); a.set_xlabel("Session time (s)"); a.set_ylabel("RMS, 50 ms (dBFS)"); a.set_title("Fade and closing chime")
save(fig, "fig3_nap_v20_v22")

fig, ax = plt.subplots(2, 1, figsize=(7.2, 4.2), sharex=True)
for v in V:
    ax[0].plot(col(v, "antirumination_lowpass.csv", "t_s") / 60, col(v, "antirumination_lowpass.csv", "session_lowpass_hz"), label=v, **ST[v])
    ax[1].plot(col(v, "antirumination_panning.csv", "t_s") / 60, col(v, "antirumination_panning.csv", "centroid_hz"), lw=.6, label=v, **ST[v])
ax[0].axhline(1200, color="0.3", ls=":", lw=.8); ax[0].set_ylabel("Session low-pass (Hz)"); ax[0].set_ylim(900, 1900); ax[0].legend(ncol=3); ax[0].set_title("Anti-Rumination Sleep, 30 min (v2.1 and v2.2 coincide)"); ax[1].set_ylabel("Centroid (Hz)"); ax[1].set_xlabel("Session time (min)")
save(fig, "fig4_antirumination_v20_v22")

fig, ax = plt.subplots(2, 2, figsize=(7.2, 5.2))
tr = ["training-ground", "training-breath", "training-mask"]
a = ax[0, 0]; bars(a, ["ground", "breath", "mask"], lambda v, i: float(W[v][tr[i]]["first_beat_level_re_median_db"])); a.set_ylabel("First beat re other beats (dB)"); a.set_title("Training loops: first-beat level"); a.legend()
a = ax[0, 1]; bars(a, ["ground", "breath", "mask"], lambda v, i: float(W[v][tr[i]]["second_diff_transient_ratio"])); a.set_ylabel("Second-difference ratio"); a.set_title("Training loops: seam transient")
ms = list(NAMES)
a = ax[1, 0]; bars(a, ["Downshift", "Nap", "Anti-Rum.", "Bridge"], lambda v, i: float(T[v][ms[i]]["delta_rms_dbfs"])); a.axhline(1.7, color="k", ls=":", lw=.8); a.set_ylabel("RMS change, layer on (dB)"); a.set_title("Tinnitus layer (dotted: intended 1.7 dB)")
a = ax[1, 1]; bars(a, ["Downshift", "Nap", "Anti-Rum.", "Bridge"], lambda v, i: float(S[v][ms[i] + "_tin"]["share_pct_gt2000"])); a.axhline(1, color="k", ls=":", lw=.8); a.set_ylabel("Energy above 2 kHz (%)"); a.set_title("Share above 2 kHz, layer on (dotted: 1%)")
save(fig, "fig5_loops_tinnitus_v20_v22")
print(len(out), "comparison rows")
