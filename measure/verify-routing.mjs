#!/usr/bin/env node
// Audio-graph routing and status-flag check (live AudioContext, a few seconds; no synthesis code).
//   node verify-routing.mjs --src /path/to/app --out routing.json
// Logs AudioNode.connect edges while the engine builds its graph, forces the fallback media-element
// path and the closing sound, and probes whether the safetyGuard flag reacts to a defeated filter.
import { createServer } from "node:http";
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { join, resolve } from "node:path";
import { createRequire } from "node:module";
const require = createRequire(process.env.GW_MODULES ? join(process.env.GW_MODULES, "x.js") : import.meta.url);
const esbuild = require("esbuild"); const { chromium } = require("playwright-core");
const arg = (k, d) => { const i = process.argv.indexOf("--" + k); return i > 0 ? process.argv[i + 1] : d; };
const SRC = resolve(arg("src", ".")), OUT = resolve(arg("out", "routing.json"));
const bundle = (await esbuild.build({ entryPoints: [join(SRC, "lib/audio-engine.ts")], bundle: true, format: "iife", globalName: "GW", write: false })).outputFiles[0].text;
const server = createServer((q, r) => {
  const p = new URL(q.url, "http://x").pathname;
  if (p === "/") { r.setHeader("content-type", "text/html"); return r.end("<!doctype html><body></body>"); }
  if (p === "/engine.js") { r.setHeader("content-type", "text/javascript"); return r.end(bundle); }
  const f = join(SRC, "public", p); if (p.startsWith("/audio/") && existsSync(f)) { r.setHeader("content-type", "audio/wav"); return r.end(readFileSync(f)); }
  r.statusCode = 404; r.end();
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const base = "http://127.0.0.1:" + server.address().port;
const browser = await chromium.launch({ executablePath: arg("chrome", "/usr/bin/google-chrome"), args: ["--autoplay-policy=no-user-gesture-required"] });
const page = await browser.newPage(); page.on("pageerror", (e) => console.error(e.message));
await page.goto(base + "/"); await page.addScriptTag({ url: base + "/engine.js" });
const result = await page.evaluate(async () => {
  const ids = new Map(); let n = 0; const edges = [];
  const label = (x) => {
    if (!ids.has(x)) ids.set(x, x.constructor.name + (x instanceof BiquadFilterNode ? "#" + (++n) : "#" + (++n)));
    return ids.get(x);
  };
  const nodes = [];
  const orig = AudioNode.prototype.connect;
  AudioNode.prototype.connect = function (to, ...rest) { if (to instanceof AudioNode) { edges.push([this, to]); } return orig.call(this, to, ...rest); };
  const name = (x) => x instanceof BiquadFilterNode && x.type === "peaking" ? "peaking" + Math.round(x.frequency.value) : x.constructor.name;
  const e = window.GW.getEngine(); e.unlockFromGesture("downshift"); const ctx = await e.ensureContext();
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  // does every path from node s to the destination pass through the 1480 Hz peaking filter?
  const reaches = (s, skip) => { const seen = new Set(); const st = [s]; while (st.length) { const u = st.pop(); if (u === ctx.destination) return true; if (seen.has(u)) continue; seen.add(u); for (const [a, b] of edges) if (a === u && b !== skip) st.push(b); } return false; };
  const peak2 = () => edges.map((x) => x[1]).find((x) => x instanceof BiquadFilterNode && x.type === "peaking" && Math.round(x.frequency.value) === 1480);
  const out = {};
  await e.play("downshift"); await wait(1500);
  const through = (node) => !reaches(node, peak2()) && reaches(node);
  const sources = () => [...new Set(edges.map((x) => x[0]).filter((x) => x instanceof MediaElementAudioSourceNode))];
  const byElement = (el) => (el ? sources().find((x) => x.mediaElement === el) : undefined);
  const unlock = byElement(e.htmlUnlock);
  out.unlock = { media_element_in_graph: !!unlock, all_paths_through_siren_filters: unlock ? through(unlock) : false };
  if (typeof e.startHtmlBackup === "function") { // backup media element (removed in v2.2)
    e.startHtmlBackup("downshift"); await wait(1500);
    const media = byElement(e.htmlBackup);
    out.fallback = { backup_path_exists: true, backup_element_created: !!e.htmlBackup, media_element_in_graph: !!media, element_volume: e.htmlBackup ? e.htmlBackup.volume : null,
      all_paths_through_siren_filters: media ? through(media) : false };
  } else out.fallback = { backup_path_exists: false, all_paths_through_siren_filters: null };
  await e.finishSession(false); e.htmlBackup && e.htmlBackup.pause();
  const b2 = edges.length; e.playSoftWake(); await wait(300);
  const oscs = edges.slice(b2).map((x) => x[0]).filter((x) => x instanceof OscillatorNode);
  out.chime = { oscillators: oscs.length, frequencies_hz: oscs.map((o) => +o.frequency.value.toFixed(1)), all_paths_through_siren_filters: oscs.length > 0 && oscs.every(through) };
  out.tinnitus = { gain_node_all_paths_through_siren_filters: through(e.tinnitusGain) };
  const flag = () => e.getRuntimeStatus().safetyGuard;
  out.safetyGuard = { normal: flag() };
  const a = e.sirenNotchA || e.sirenNotch1, b = e.sirenNotchB || e.sirenNotch2;
  const ga = a.gain.value, gb = b.gain.value;
  a.gain.value = 0; b.gain.value = 0; await wait(100); out.safetyGuard.with_both_filter_gains_0dB = flag();
  a.gain.value = ga; b.gain.value = gb; await wait(100); out.safetyGuard.after_gains_restored = flag();
  // an extra connection that bypasses both filters
  e.compressor.connect(ctx.destination); await wait(100); out.safetyGuard.with_parallel_bypass_added = flag();
  b.disconnect(); await wait(100); out.safetyGuard.with_filter_output_disconnected = flag();
  return out;
});
writeFileSync(OUT, JSON.stringify(result, null, 2)); console.log(JSON.stringify(result));
await browser.close(); server.close();
