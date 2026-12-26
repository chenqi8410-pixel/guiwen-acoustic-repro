# Reproducibility package: verification of the Guiwen recovery-audio engine, v2.0, v2.1 and v2.2

Companion to: Qi Chen, "Acoustic safety by design, verified: iterative audit, remediation and re-verification ..." (manuscript, not yet submitted). Not yet published.

**This package contains measurement and analysis code, summary data and figures only. It contains no Guiwen synthesis source code, no audio files and no rendered audio.** The synthesis code is proprietary. License: **[to be chosen by the author before publication]**.

## Layout
- `measure/render-offline.mjs`: bundles one release from a local copy (`--src`, not distributed) in memory and renders 17 full sessions with OfflineAudioContext, a virtual clock and seeded Math.random (re-seeded after graph construction). `--noise 1`: 100-seed noise-buffer seam. `--incident 1`: the Post-Incident mode added in v2.2.
- `measure/verify-routing.mjs`: routing of backup, unlock, closing and noise paths; status-flag probes.
- `measure/analyze.py`: statistics for one release.
- `measure/supplement.py`: level-gated chime-onset probes and control-lag autocorrelation (added after the v2.2 renders, applied to all releases).
- `measure/compare.py`: three-release table and figures.
- `measure/wav_seams_only.py`: loop-seam analysis from WAV files alone.
- `data/v2.0`, `data/v2.1`, `data/v2.2`, `data/comparison`, `figures/` (PDF and 400 dpi PNG).

## Releases
v2.2 is commit 7b397af (service-worker cache `guiwen-v12`), 25 audio files. v2.0 and v2.1 had 22.

## Without the application source
The public site serves the current release only (`https://sound.wsarfire.com/audio/<name>.wav`). Digests of all releases are in `data/*/wav_loop_seams.csv`. All 25 live files matched the v2.2 digests on 2026-12-25; if the site is updated, digests will differ.

```bash
mkdir -p wavs
tail -n +2 data/v2.2/wav_loop_seams.csv | cut -d, -f1 | while read n; do curl -sf -o wavs/$n.wav https://sound.wsarfire.com/audio/$n.wav; done
python measure/wav_seams_only.py --wavs wavs --out seams_check.csv --version v2.2
python measure/compare.py .   # rebuilds the table and figures from data/
```

## Full reproduction (requires the application source of each release)
Node 24, Google Chrome 157.0.8103.78, Linux; numpy 2.5.5, scipy 1.18.1, matplotlib 3.11.2.
```bash
npm i esbuild playwright-core
pip install numpy==2.5.5 scipy==1.18.1 matplotlib==3.11.2
for V in v2.0 v2.1 v2.2; do
  SRC=/path/to/app-$V
  node measure/render-offline.mjs --src $SRC --out renders-$V            # several GB
  node measure/render-offline.mjs --src $SRC --out renders-$V --noise 1
  node measure/verify-routing.mjs --src $SRC --out data/$V/routing.json
  python measure/analyze.py --renders renders-$V --wavs $SRC/public/audio --out data/$V --version $V
done
python measure/supplement.py --renders v2.0=renders-v2.0 v2.1=renders-v2.1 v2.2=renders-v2.2 --out data/comparison
python measure/compare.py .
```
Run analyses one after another: each needs about 5.3 GB of memory. Set `GW_MODULES` if `node_modules` is elsewhere. `data/v2.2/post_incident_summary.csv` holds the statistics of the `--incident 1` renders (same definitions as `condition_summary.csv`; 80 ms rise computed on the steady part).

## Data dictionary (per release)
| File | Content |
|---|---|
| condition_summary.csv | level, band shares, centroid, roll-off, 80 ms rise, hash for 17 renders |
| psd_db.csv | power spectral densities |
| analytic_siren_response.csv, siren_filter_in_chain.csv | filter effect |
| downshift_trajectory.csv, downshift_ground_envelope.csv | tempo and envelope measures |
| nap_phases.csv, nap_trajectory.csv, nap_end_1s.csv, nap_chime_50ms.csv | Tactical Nap |
| antirumination_panning.csv, antirumination_lowpass.csv | panning and cut-off |
| tinnitus_on_off.csv, noise_seam.csv | noise layer |
| wav_loop_seams.csv | loop files and unlock tone |
| routing.json | routing and status-flag tests |
| summary.json | key numbers, same-seed residual, seed ranges |

`data/comparison/` holds `comparison_v20_v21_v22.csv/.json` and `supplementary_probes.csv`. All levels are digital (dBFS). No acoustic or human-subject measurements are included.
