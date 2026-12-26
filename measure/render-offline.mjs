#!/usr/bin/env node
// Full-duration deterministic offline rendering harness for the Guiwen audio engine.
// Contains NO synthesis code. It bundles the (proprietary, not distributed) engine from
// --src <app root> in memory at run time and renders it with OfflineAudioContext under a
// virtual clock and a seeded Math.random. Output: raw float32 stereo + JSON event log.
//   node render-offline.mjs --src /path/to/app --out ./renders [--only name,name]
import { createServer } from "node:http";
import { readFileSync, createWriteStream, mkdirSync, writeFileSync, existsSync } from "node:fs";
import { join, resolve } from "node:path";
import { createRequire } from "node:module";

const require = createRequire(process.env.GW_MODULES ? join(process.env.GW_MODULES, "x.js") : import.meta.url);
const esbuild = require("esbuild");
const { chromium } = require("playwright-core");

const arg = (k, d) => { const i = process.argv.indexOf("--" + k); return i > 0 ? process.argv[i + 1] : d; };
const SRC = resolve(arg("src", "."));
const OUT = resolve(arg("out", "./renders"));
const ONLY = arg("only", "");
const CHROME = arg("chrome", "/usr/bin/google-chrome");
mkdirSync(OUT, { recursive: true });

const bundle = (await esbuild.build({
  entryPoints: [join(SRC, "lib/audio-engine.ts")], bundle: true, format: "iife",
  globalName: "GW", write: false, target: "es2022",
})).outputFiles[0].text;

const server = createServer((req, res) => {
  const url = new URL(req.url, "http://x");
  if (req.method === "PUT") {
    const ws = createWriteStream(join(OUT, url.pathname.slice(1)));
    req.pipe(ws); ws.on("finish", () => res.end("ok")); return;
  }
  if (url.pathname === "/") { res.setHeader("content-type", "text/html"); return res.end("<!doctype html><body></body>"); }
  if (url.pathname === "/engine.js") { res.setHeader("content-type", "text/javascript"); return res.end(bundle); }
  const f = join(SRC, "public", url.pathname);
  if (url.pathname.startsWith("/audio/") && existsSync(f)) return res.end(readFileSync(f));
  res.statusCode = 404; res.end();
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const base = "http://127.0.0.1:" + server.address().port;

// default tinnitus level 42; mix/depth are each mode's shipped defaults
const C = [];
const add = (name, mode, seconds, o = {}) => C.push({ name, mode, seconds, tinnitus: false, bypass: false, seed: 1, tail: 0, ...o });
for (const [tag, mode, seconds, extra] of [
  ["downshift", "downshift", 720, {}],
  ["nap", "tactical-nap", 900, { tail: 11, softWake: true }],
  ["deep", "anti-rumination", 1800, {}],
  ["bridge", "home-bridge", 300, {}],
]) {
  add(tag + "_off", mode, seconds, extra);
  add(tag + "_tin", mode, seconds, { ...extra, tinnitus: true });
  add(tag + "_bypass", mode, seconds, { ...extra, bypass: true });
}
add("bridge_rep", "home-bridge", 300);
for (const seed of [2, 3, 4, 5]) add("bridge_seed" + seed, "home-bridge", 300, { seed });

// --incident 1: render only the Post-Incident mode added in v2.2 (8 min default), same pipeline and seed
if (arg("incident", "")) {
  C.length = 0;
  add("incident_off", "post-incident", 480);
  add("incident_tin", "post-incident", 480, { tinnitus: true });
  add("incident_bypass", "post-incident", 480, { bypass: true });
}

async function session(cfg) {
  const realTimeout = window.setTimeout.bind(window);
  const tick = () => new Promise((r) => realTimeout(r, 0));
  // virtual clock
  let now = 0, seq = 0; const timers = new Map();
  const addT = (fn, ms, every) => { const id = ++seq; timers.set(id, { id, at: now + Math.max(0, ms || 0), fn, every }); return id; };
  window.setTimeout = (fn, ms) => addT(fn, ms, 0);
  window.setInterval = (fn, ms) => addT(fn, ms, Math.max(1, ms));
  window.clearTimeout = window.clearInterval = (id) => { timers.delete(id); };
  performance.now = () => now;
  const runDue = (t) => {
    for (;;) {
      let next = null;
      for (const x of timers.values()) if (x.at <= t && (!next || x.at < next.at || (x.at === next.at && x.id < next.id))) next = x;
      if (!next) break;
      now = next.at;
      if (next.every) next.at += next.every; else timers.delete(next.id);
      next.fn();
    }
    now = t;
  };
  let s = cfg.seed >>> 0;
  Math.random = () => { s += 0x6d2b79f5; let r = Math.imul(s ^ (s >>> 15), 1 | s); r ^= r + Math.imul(r ^ (r >>> 7), 61 | r); return ((r ^ (r >>> 14)) >>> 0) / 4294967296; };

  const SR = 48000, STEP = 0.025, total = cfg.seconds + cfg.tail;
  const ctx = new OfflineAudioContext(2, Math.ceil(total * SR), SR);
  window.AudioContext = function () { return ctx; };
  window.Audio = function () { const e = document.createElement("span"); e.play = () => Promise.resolve(); e.pause = () => {}; return e; };

  const engine = window.GW.getEngine();
  engine.ensureContextSync();
  // Re-seed after graph construction: versions draw different numbers of random values while building
  // their noise buffers, which would otherwise give each version a different reverberation response.
  s = (cfg.seed * 1000003 + 77) >>> 0;
  for (const l of ["ground", "breath", "mask"]) await engine.loadBuffer(ctx, cfg.mode, l);
  const notches = [engine.sirenNotchA || engine.sirenNotch1, engine.sirenNotchB || engine.sirenNotch2]; // v2.0 / v2.1 names
  if (cfg.bypass) for (const n of notches) n.gain.value = 0;
  const def = cfg.def;
  const log = { pulses: [], trace: [], onsets: [] };
  for (const n of ["spawnPulse", "spawnFelt", "spawnGuitar"]) {
    const orig = engine[n].bind(engine);
    engine[n] = (f, when, v) => { (n === "spawnPulse" ? log.pulses : log.onsets).push(+when.toFixed(4)); return orig(f, when, v); };
  }
  engine.setMix(def.mix); engine.setDepth(def.depth); engine.setTrainIntensity(46); engine.setTinnitusMask(cfg.tinnitus, 42);
  engine.play(cfg.mode);
  for (let i = 0; i < 6; i++) await tick();
  // replica of the UI session ticker (200 ms)
  let fade = false, done = false;
  const ticker = window.setInterval(() => {
    const el = now / 1000, left = Math.max(0, cfg.seconds - el);
    engine.setSessionCurve(el, cfg.seconds);
    if (left <= cfg.fadeAt && !fade) { fade = true; engine.fadeOutForTimer(left); }
    if (left <= 0 && !done) { done = true; window.clearInterval(ticker); engine.finishSession(!!cfg.softWake); }
  }, 200);
  let k = 1, nextTrace = 0;
  const arm = () => {
    const t = k * STEP;
    if (t >= total - 0.05) return;
    ctx.suspend(t).then(async () => {
      runDue(ctx.currentTime * 1000);
      await Promise.resolve();
      if (ctx.currentTime >= nextTrace) {
        nextTrace += 1;
        log.trace.push({ t: +ctx.currentTime.toFixed(3), depthHz: engine.depthFilter.frequency.value,
          wet: engine.wetGain.gain.value, hudBpm: engine.getSessionHud().bpm,
          pan: ["ground", "breath", "mask"].map((l) => engine.layers[l].panner.pan.value), wavReady: engine.wavReady,
          layerHz: ["ground", "breath", "mask"].map((l) => engine.layers[l].filter.frequency.value),
          layerGain: ["ground", "breath", "mask"].map((l) => engine.layers[l].gain.gain.value),
          airDb: engine.airEq.gain.value, tinGain: engine.tinnitusGain.gain.value, napWakeGain: engine.napWakeGain ? engine.napWakeGain.gain.value : null });
      }
      k += 1; arm(); ctx.resume();
    });
  };
  arm();
  const buf = await ctx.startRendering();
  for (const ch of [0, 1]) await fetch("/" + cfg.name + ".ch" + ch + ".f32", { method: "PUT", body: new Blob([buf.getChannelData(ch)]) });
  return log;
}

const browser = await chromium.launch({ executablePath: CHROME, args: ["--autoplay-policy=no-user-gesture-required"] });
const modesSrc = (await esbuild.build({ entryPoints: [join(SRC, "lib/modes.ts")], bundle: true, format: "iife", globalName: "M", write: false })).outputFiles[0].text;
const MODE_MAP = new Function(modesSrc + "; return M.MODE_MAP;")();
if (arg("noise", "")) { // loop-seam step of the 2-s tinnitus-mask noise buffer across seeds
  const page = await browser.newPage(); await page.goto(base + "/"); await page.addScriptTag({ url: base + "/engine.js" });
  const rows = await page.evaluate(() => {
    const out = [];
    for (let seed = 1; seed <= 100; seed++) {
      let s = seed;
      Math.random = () => { s += 0x6d2b79f5; let r = Math.imul(s ^ (s >>> 15), 1 | s); r ^= r + Math.imul(r ^ (r >>> 7), 61 | r); return ((r ^ (r >>> 14)) >>> 0) / 4294967296; };
      const ctx = new OfflineAudioContext(2, 128, 48000);
      window.AudioContext = function () { return ctx; };
      const e = new window.GW.RecoveryEngine(); e.ensureContextSync();
      const d = e.noiseBuffer.getChannelData(0);
      const diffs = []; for (let i = 1; i < d.length; i++) diffs.push(Math.abs(d[i] - d[i - 1]));
      diffs.sort((a, b) => a - b);
      const jump = Math.abs(d[0] - d[d.length - 1]);
      let lo = 0, hi = diffs.length; while (lo < hi) { const m = (lo + hi) >> 1; if (diffs[m] <= jump) lo = m + 1; else hi = m; }
      out.push({ seed, jump, median_step: diffs[diffs.length >> 1], max_step: diffs[diffs.length - 1], percentile: 100 * lo / diffs.length });
    }
    return out;
  });
  writeFileSync(join(OUT, "noise_seam.csv"), Object.keys(rows[0]).join(",") + "\n" + rows.map((r) => Object.values(r).join(",")).join("\n") + "\n");
  await page.close(); await browser.close(); server.close(); process.exit(0);
}
// timer fade-out lead time is read from the interface source of the version under test
const FADE_AT = Number(readFileSync(join(SRC, "components/RecoveryApp.tsx"), "utf8").match(/left <= (\d+) && !fadeArmed/)[1]);
console.log("fade lead (s):", FADE_AT);
for (const c of C) {
  if (ONLY && !ONLY.split(",").includes(c.name)) continue;
  const t0 = Date.now();
  const page = await browser.newPage();
  page.on("pageerror", (e) => console.error("pageerror", e.message));
  await page.goto(base + "/");
  await page.addScriptTag({ url: base + "/engine.js" });
  const def = { mix: MODE_MAP[c.mode].defaultMix, depth: MODE_MAP[c.mode].defaultDepth };
  c.fadeAt = FADE_AT;
  const log = await page.evaluate(session, { ...c, def });
  writeFileSync(join(OUT, c.name + ".json"), JSON.stringify({ config: c, chrome: browser.version(), ...log }));
  await page.close();
  console.log(c.name, c.seconds, "s rendered in", ((Date.now() - t0) / 1000).toFixed(1), "s; pulses", log.pulses.length);
}
await browser.close(); server.close();
