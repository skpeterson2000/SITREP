// The scanner page: SITREP's P25 calls on a port of their own ([scanner]
// port, 8096), for anyone on the network to watch and hear from a phone or
// a laptop. Scott, 2026-12-12: "a port users could use to view and/or hear
// the feed. If they can do both at one, that's most ideal."
//
// Watching needs nothing pressed: the site, the now-playing line and the
// calls lately, each as it ends. Hearing starts with Listen, since a
// browser plays nothing until somebody presses something; the calls then
// play as the display plays them (p25.js): one after another, a
// conversation at a time, the urgent first. A call in the list plays next
// when touched.
//
// What p25.js uses of a page's own, defined here for a page with no map,
// no alerts and no station: nothing is ever waiting for the floor.

let settings = null;
let picture = null;             // no map: the now-playing line takes no event's color
const audio = { el: new Audio(), on: false };
const monitor = { ctx: null };
const SEQ = { gapMs: 0, tickMs: 250 };
const OPENER = { until: 0 };
let seqUntil = 0;

// The calls lately, from the feed: SCAN.most of them, newest first. One
// older than Switchboard keeps (FEED.savedS) can no longer be played.
const SCAN = { most: 40, waitS: 8, retryMs: 5000 };
const watch = { after: null, boot: null, calls: [], offset: 0, failing: null };

function monitorCtx() {
  if (!monitor.ctx) {
    const C = window.AudioContext || window.webkitAudioContext;
    if (C) monitor.ctx = new C();
  }
  return monitor.ctx;
}

// p25.js turns the sound off this way when the browser will not play.
function audioSet(on) {
  audio.on = on;
  if (!on) feedStop();
  listenDraw();
}

async function listenSet(on) {
  if (on) {
    await feedStart();
    audio.on = feed.on;
    if (feed.on) p25Volume(volume());
  } else {
    feedStop();
    audio.on = false;
    audioSay("");
  }
  listenDraw();
  callsDraw();
}

function listenDraw() {
  const b = document.getElementById("sc-listen");
  b.textContent = audio.on ? "Stop" : "Listen";
  b.setAttribute("aria-pressed", String(audio.on));
}

function volume() {
  return Number(document.querySelector("#sc-vol input").value) / 100;
}

// Who this is: the site OP25 is on, from the now-playing line's own
// asking (nowSite, p25.js), and the station's name.
function headDraw() {
  const site = nowSite();
  const s = np.site || {};
  document.getElementById("sc-site").textContent = site.name;
  const where = [s.name ? [s.system, s.id ? "site " + s.id : ""].filter(Boolean).join(" ") : "",
                 s.county ? s.county + " County" : "",
                 settings && settings.station_name ? "heard at " + settings.station_name : ""].filter(Boolean);
  document.getElementById("sc-where").textContent = where.join(" · ");
  document.title = "Scanner" + (site.name ? " · " + site.name : "");
}

async function watchLoop() {
  for (;;) {
    let got;
    try {
      const wait = watch.after === null ? 0 : SCAN.waitS;
      const r = await fetch("api/p25/feed?after=" + (watch.after || 0) + "&wait=" + wait, { cache: "no-store" });
      got = await r.json();
      if (!r.ok) throw new Error(got.reason || "HTTP " + r.status);
    } catch (e) {
      watch.failing = String(e.message || e);
      callsDraw();
      await new Promise((res) => setTimeout(res, SCAN.retryMs));
      continue;
    }
    watch.failing = null;
    watch.offset = Date.now() - got.now * 1000;
    if (watch.after !== null && got.boot !== watch.boot) {
      // A Switchboard that started again numbers from 1: ask for all it holds.
      watch.boot = got.boot;
      watch.after = 0;
      continue;
    }
    watch.boot = got.boot;
    const known = new Set(watch.calls.map(callKey));
    const fresh = (got.clips || []).filter((rec) => !known.has(callKey(rec)));
    if (fresh.length) {
      watch.calls = watch.calls.concat(fresh).sort((a, b) => a.end - b.end).slice(-SCAN.most);
      // Watching, not hearing: the line says when the last call was.
      if (!feed.on) { np.ended = Math.max(np.ended, fresh[fresh.length - 1].end * 1000 + watch.offset); nowDraw(); }
    }
    watch.after = got.seq;
    callsDraw();
  }
}

function callKey(rec) {
  return rec.id + "@" + rec.air;
}

function clock(t) {
  return new Date(t * 1000 + watch.offset).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" });
}

function callsDraw() {
  const list = document.getElementById("sc-calls");
  const now = (Date.now() - watch.offset) / 1000;
  const playing = feed.playing ? callKey(feed.playing.rec) : "";
  const calls = watch.calls.slice().reverse();
  document.getElementById("sc-empty").hidden = !!calls.length;
  document.getElementById("sc-empty").textContent = watch.failing ? "Not reaching the calls: " + watch.failing + "; asking again"
    : "No calls yet.";
  if (watch.failing) document.getElementById("sc-empty").hidden = false;
  const key = calls.map(callKey).join(",") + "|" + playing + "|" + Math.floor(now / 60);
  if (list.dataset.key === key) return;
  list.dataset.key = key;
  list.replaceChildren(...calls.map((rec) => {
    const li = document.createElement("li");
    li.classList.toggle("playing", callKey(rec) === playing);
    li.classList.toggle("emergency", !!rec.emergency);
    const b = document.createElement("button");
    b.type = "button";
    const gone = now - rec.end >= FEED.savedS;
    b.disabled = gone;
    b.title = gone ? "Older than the unit keeps: it can no longer be played" : "Play this call next";
    const part = (cls, text) => { const s = document.createElement("span"); s.className = cls; s.textContent = text; return s; };
    b.append(part("c-time", clock(rec.air)),
             part("c-tag", rec.tag || (rec.tgid ? "Talkgroup " + rec.tgid : rec.channel || "Unknown talkgroup")),
             part("c-len", Math.round(rec.secs || 0) + " s"),
             part("c-note", [rec.tgid ? "TG " + rec.tgid : "", rec.emergency ? "emergency" : "",
                             callKey(rec) === playing ? "playing" : ""].filter(Boolean).join(" · ")));
    b.addEventListener("click", () => callPlay(rec));
    li.append(b);
    return li;
  }));
}

// A call touched: it plays next, after the one playing; with the sound
// off, the touch is the press that turns it on.
async function callPlay(rec) {
  if (!feed.on) await listenSet(true);
  if (feed.on) feedQueue(rec, true);
}

async function start() {
  try {
    settings = await (await fetch("api/settings", { cache: "no-store" })).json();
  } catch (e) {
    settings = { p25_feed: true, p25_tiers: [], op25_stream: "", station_name: "" };
  }
  FEED.tiers = settings.p25_tiers || [];
  const vol = document.querySelector("#sc-vol input");
  try { vol.value = localStorage.getItem("sitrep-scanner-volume") || vol.value; } catch (e) { /* none kept */ }
  vol.addEventListener("input", () => {
    p25Volume(volume());
    try { localStorage.setItem("sitrep-scanner-volume", vol.value); } catch (e) { /* not kept */ }
  });
  document.getElementById("sc-listen").addEventListener("click", () => listenSet(!audio.on));
  document.querySelector("#p25saved .ps-head").addEventListener("click", () =>
    document.getElementById("p25saved").classList.toggle("open"));
  listenDraw();
  nowSet(true);                 // the line, and the site and the encrypted calls with it
  headDraw();
  // The list marks the call playing as it starts: drawn again only when
  // something in it changed.
  setInterval(callsDraw, 250);
  setInterval(headDraw, 1000);
  watchLoop();
}

start();
