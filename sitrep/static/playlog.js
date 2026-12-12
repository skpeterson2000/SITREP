"use strict";
// The P25 play log, drawn (Scott, 2026-12-11). The unit measures the day
// (sitrep/playlog.py, /api/p25/played?day=): by the hour, the conversations
// of two calls or more, kept whole or broken, and by what; and how far
// behind the air the calls played. Below, one hour talk group by talk
// group: each call twice, a thin bar where it was on the air and a thick one
// where it played, joined by a line whose lean is the delay. A broken
// conversation is drawn in the color of its cause, and the call that broke
// in is ringed. The table under it is the same breaks, in words.

const params = new URLSearchParams(location.search);
if (params.get("theme") === "light") document.documentElement.dataset.theme = "light";

const NS = "http://www.w3.org/2000/svg";
const LANE_H = 30, AXIS_H = 22;
const CAUSES = [                // a break by the reason the call that broke in played
  { key: "ahead", label: "a higher tier cut in", why: ["ahead"] },
  { key: "next", label: "the hold ran out", why: ["next"] },
  { key: "other", label: "other: 90 s limit, emergency, touched", why: ["overdue", "emergency", "asked", "loose", "conversation"] },
];
const WHY_WORDS = { emergency: "emergency", asked: "touched to play", overdue: "waited the 90 s limit",
                    conversation: "its conversation's next call", loose: "no talk group", ahead: "a higher tier",
                    next: "next in line" };
const causeOf = (why) => (CAUSES.find((c) => c.why.includes(why)) || CAUSES[2]).key;

const state = { day: null, display: null, got: null, hour: null, calls: [], timer: null, px: 4 };

const $ = (id) => document.getElementById(id);
function el(tag, attrs, parent) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
  if (parent) parent.appendChild(e);
  return e;
}
function h(tag, text, parent, cls) {
  const e = document.createElement(tag);
  if (text !== undefined && text !== null) e.textContent = text;
  if (cls) e.className = cls;
  if (parent) parent.appendChild(e);
  return e;
}
const pad = (n) => String(n).padStart(2, "0");
const hhmm = (t) => { const d = new Date(t * 1000); return pad(d.getHours()) + ":" + pad(d.getMinutes()); };
const hhmmss = (t) => { const d = new Date(t * 1000); return hhmm(t) + ":" + pad(d.getSeconds()); };
const secs = (x) => (x === null || x === undefined ? "–" : (Math.abs(x) < 10 ? x.toFixed(1) : Math.round(x)) + " s");
const dayStart = (day) => new Date(day + "T00:00:00").getTime() / 1000;

// --- the tooltip

const tip = $("tip");
function tipShow(ev, lines) {
  tip.replaceChildren();
  lines.forEach((l, i) => {
    const d = h("div", null, tip);
    if (i === 0) h("b", l, d); else if (Array.isArray(l)) { h("span", l[0] + " ", d, "m"); d.append(l[1]); } else d.textContent = l;
  });
  tip.hidden = false;
  const r = tip.getBoundingClientRect();
  tip.style.left = Math.min(ev.clientX + 14, innerWidth - r.width - 8) + "px";
  tip.style.top = Math.min(ev.clientY + 14, innerHeight - r.height - 8) + "px";
}
function tipHide() { tip.hidden = true; }

// --- loading

async function getJSON(url) {
  const r = await fetch(url, { cache: "no-store" });
  const got = await r.json();
  if (!r.ok) throw new Error(got.reason || "HTTP " + r.status);
  return got;
}

async function loadDays() {
  let got;
  try { got = await getJSON("api/p25/played"); } catch (e) { $("note").textContent = "No play log here: " + e.message; return; }
  const sel = $("day");
  sel.replaceChildren();
  for (const d of got.days) h("option", d, sel).value = d;
  if (!got.days.length) { $("note").textContent = "No calls played yet: the log starts with the first call a display plays."; return; }
  state.day = params.get("day") && got.days.includes(params.get("day")) ? params.get("day") : got.days[0];
  sel.value = state.day;
  await loadDay(true);
}

async function loadDay(fresh) {
  let got;
  try { got = await getJSON("api/p25/played?day=" + state.day + "&calls=1"); } catch (e) { $("note").textContent = e.message; return; }
  state.got = got;
  const names = Object.keys(got.displays).sort((a, b) => got.displays[b].played - got.displays[a].played);
  const pick = $("display");
  pick.replaceChildren();
  for (const n of names) h("option", n + " (" + got.displays[n].played + " played)", pick).value = n;
  $("display-pick").hidden = names.length < 2;
  if (!names.includes(state.display)) state.display = names[0] || null;
  pick.value = state.display;
  const m = got.displays[state.display];
  state.calls = (got.calls || []).filter((c) => c.display === state.display);
  if (fresh || state.hour === null) {
    const now = new Date();
    const today = now.getFullYear() + "-" + pad(now.getMonth() + 1) + "-" + pad(now.getDate());
    const busiest = m ? m.hours.reduce((b, x, i) => (x.conversations > m.hours[b].conversations ? i : b), 0) : 0;
    const asked = Number(params.get("hour"));
    state.hour = params.get("hour") !== null && asked >= 0 && asked < 24 ? asked : state.day === today ? now.getHours() : busiest;
  }
  draw(fresh);
  clearTimeout(state.timer);
  const now = new Date();
  if (state.day === now.getFullYear() + "-" + pad(now.getMonth() + 1) + "-" + pad(now.getDate())) {
    state.timer = setTimeout(() => loadDay(false), 60000);       // today: the new calls, once a minute
  }
}

// --- drawing

function draw(fresh) {
  const m = state.got && state.got.displays[state.display];
  tiles(m);
  hourCharts(m);
  lanes(m, fresh);
  breaksTable(m);
}

function tiles(m) {
  const box = $("tiles");
  box.replaceChildren();
  if (!m) return;
  const tile = (k, v, s) => { const t = h("div", null, box, "tile"); h("div", k, t, "k"); h("div", v, t, "v"); if (s) h("div", s, t, "s"); };
  const whole = m.conversations - m.broken;
  tile("Calls played", String(m.played), hhmm(m.from) + " to " + hhmm(m.to));
  tile("Conversations kept whole", m.conversations ? Math.round(100 * whole / m.conversations) + "%" : "–",
       whole + " of " + m.conversations + " of two calls or more");
  const parts = CAUSES.map((c) => [c, c.why.reduce((n, w) => n + (m.broken_by[w] || 0), 0)]).filter(([, n]) => n);
  tile("Broken", String(m.broken), parts.map(([c, n]) => n + " " + c.label).join(", ") || "none");
  tile("Behind the air", secs(m.behind.median), "median; 95th percentile " + secs(m.behind.p95) + ", most " + secs(m.behind.most));
  if (m.saved || m.failed) tile("Not played live", String(m.saved + m.failed), m.saved + " saved, " + m.failed + " could not play");
}

function legend(box, items) {
  box.replaceChildren();
  for (const [color, label, cls] of items) {
    const s = h("span", null, box);
    const i = h("i", null, s, cls);
    i.style.background = color;
    s.append(label);
  }
}

function hourCharts(m) {
  legend($("hour-legend"), [["var(--whole)", "kept whole"], ...CAUSES.map((c) => ["var(--" + c.key + ")", "broken: " + c.label])]);
  const bars = $("hourbars"), delay = $("hourdelay");
  bars.replaceChildren();
  delay.replaceChildren();
  const W = Math.max(600, bars.parentElement.clientWidth - 30), left = 34, colW = (W - left) / 24;
  const H = 140, top = 18, base = H - 18;        // room above the tallest for its count
  bars.setAttribute("width", W); bars.setAttribute("height", H);
  const DH = 70, dbase = DH - 18;
  delay.setAttribute("width", W); delay.setAttribute("height", DH);
  if (!m) return;
  const most = Math.max(1, ...m.hours.map((x) => x.conversations));
  const dmost = Math.max(1, ...m.hours.map((x) => x.p95 || 0));
  const y = (n) => base - (base - top) * n / most;
  const yd = (s) => dbase - (dbase - 6) * s / dmost;
  // the gridlines and axes, recessive
  for (const n of [0, Math.round(most / 2), most]) {
    el("line", { x1: left, x2: W, y1: y(n), y2: y(n), stroke: n ? "var(--grid)" : "var(--axis)" }, bars);
    el("text", { x: left - 6, y: y(n) + 4, "text-anchor": "end" }, bars).textContent = n;
  }
  for (const s of [0, Math.round(dmost)]) {
    el("line", { x1: left, x2: W, y1: yd(s), y2: yd(s), stroke: s ? "var(--grid)" : "var(--axis)" }, delay);
    el("text", { x: left - 6, y: yd(s) + 4, "text-anchor": "end" }, delay).textContent = s;
  }
  m.hours.forEach((hr, i) => {
    const x = left + i * colW, bw = Math.max(4, colW - 6), bx = x + (colW - bw) / 2;
    const g = el("g", { class: "col" + (i === state.hour ? " on" : "") }, bars);
    el("rect", { class: "hit", x, y: top - 4, width: colW, height: base - top + 4, fill: "transparent", rx: 3 }, g);
    const counts = CAUSES.map((c) => [c, c.why.reduce((n, w) => n + (hr.broken_by[w] || 0), 0)]);
    const broken = counts.reduce((n, [, k]) => n + k, 0);
    let at = base;
    const seg = (n, color) => {
      if (!n) return;
      const hgt = (base - top) * n / most;
      el("rect", { x: bx, y: at - hgt, width: bw, height: Math.max(1, hgt - 2), fill: color, rx: 2 }, g);
      at -= hgt;
    };
    seg(hr.conversations - broken, "var(--whole)");
    for (const [c, n] of counts) seg(n, "var(--" + c.key + ")");
    // the broken, said in figures: their slivers are thin on a good day
    if (broken) el("text", { x: x + colW / 2, y: at - 4, "text-anchor": "middle", class: "lbl" }, g).textContent = broken;
    if (i % 3 === 0 || colW > 40) el("text", { x: x + colW / 2, y: H - 4, "text-anchor": "middle" }, bars).textContent = pad(i);
    const lines = [pad(i) + ":00–" + pad(i) + ":59", ["calls played", String(hr.played)],
                   ["conversations", hr.conversations + ", " + (hr.conversations - broken) + " kept whole"]];
    for (const [c, n] of counts) if (n) lines.push(["broken, " + c.label, String(n)]);
    lines.push(["behind the air, 95%", secs(hr.p95)]);
    const over = (ev) => tipShow(ev, lines);
    g.addEventListener("mousemove", over);
    g.addEventListener("mouseleave", tipHide);
    g.addEventListener("click", () => { state.hour = i; draw(true); });
    // the delay, below, on its own axis
    const dg = el("g", { class: "col" + (i === state.hour ? " on" : "") }, delay);
    el("rect", { class: "hit", x, y: 0, width: colW, height: dbase, fill: "transparent", rx: 3 }, dg);
    if (hr.p95 !== null) el("rect", { x: bx, y: yd(hr.p95), width: bw, height: Math.max(1, dbase - yd(hr.p95)), fill: "var(--air)", rx: 2 }, dg);
    if (i % 3 === 0 || colW > 40) el("text", { x: x + colW / 2, y: DH - 4, "text-anchor": "middle" }, delay).textContent = pad(i);
    dg.addEventListener("mousemove", over);
    dg.addEventListener("mouseleave", tipHide);
    dg.addEventListener("click", () => { state.hour = i; draw(true); });
  });
}

function lanes(m, fresh) {
  const t0 = dayStart(state.day) + state.hour * 3600, t1 = t0 + 3600;
  const svg = $("lanes"), labels = $("lane-labels"), scroll = $("lane-scroll");
  const keep = scroll.scrollLeft;
  svg.replaceChildren();
  labels.replaceChildren();
  $("lanes-title").textContent = pad(state.hour) + ":00 to " + pad((state.hour + 1) % 24) + ":00";
  legend($("lane-legend"), [["var(--air)", "on the air", "air"], ["var(--whole)", "played"],
                            ...CAUSES.map((c) => ["var(--" + c.key + ")", "a broken conversation: " + c.label])]);
  const inHour = (c) => { const t = c.start !== undefined ? c.start : c.at; return t >= t0 && t < t1; };
  const calls = state.calls.filter(inHour);
  const breaks = m ? m.breaks.filter((b) => b.at >= t0 && b.at < t1) : [];
  $("lanes-sub").textContent = calls.length + " calls, " + breaks.length + " broken conversation" + (breaks.length === 1 ? "" : "s");
  $("lanes-empty").hidden = calls.length > 0;
  $("lanes-wrap").hidden = !calls.length;
  if (!calls.length) return;
  // each call's part in a break
  const inBreak = new Map(), cutBy = new Map();
  for (const b of breaks) {
    for (const id of b.calls) inBreak.set(id, b);
    cutBy.set(b.cut, b);
  }
  // lanes: the busiest talk group first
  const by = new Map();
  for (const c of calls) {
    const k = c.tg || "?";
    if (!by.has(k)) by.set(k, { tag: c.tag || "[" + k + "]", calls: [] });
    by.get(k).calls.push(c);
  }
  const rows = [...by.entries()].sort((a, b) => b[1].calls.length - a[1].calls.length);
  const W = 3600 * state.px + 40, H = AXIS_H + rows.length * LANE_H;
  svg.setAttribute("width", W); svg.setAttribute("height", H);
  const x = (t) => 10 + (t - t0) * state.px;
  h("div", null, labels, "axis");
  for (let s = 0; s <= 3600; s += 60) {
    const major = s % 300 === 0;
    el("line", { x1: x(t0 + s), x2: x(t0 + s), y1: major ? 4 : 14, y2: H, stroke: major ? "var(--axis)" : "var(--grid)" }, svg);
    if ((major || state.px >= 4) && s < 3600) el("text", { x: x(t0 + s) + 3, y: 13 }, svg).textContent = hhmm(t0 + s);
  }
  rows.forEach(([, row], r) => {
    const lab = h("div", null, labels);
    h("span", row.tag, lab, "n");
    h("span", String(row.calls.length), lab, "c");
    lab.title = row.tag + ": " + row.calls.length + " calls this hour";
    const y = AXIS_H + r * LANE_H;
    el("line", { x1: 0, x2: W, y1: y + LANE_H, y2: y + LANE_H, stroke: "var(--grid)" }, svg);
    for (const c of row.calls) {
      const g = el("g", { class: "call", "data-id": c.id }, svg);
      const ax = x(c.air), aw = Math.max(2, (c.end - c.air) * state.px);
      const b = inBreak.get(c.id), cut = cutBy.get(c.id);
      let color = "var(--whole)";
      if (b) color = "var(--" + causeOf(b.why) + ")";
      else if (cut) color = "var(--" + causeOf(cut.why) + ")";
      el("rect", { x: ax, y: y + 5, width: aw, height: 4, rx: 2, fill: "var(--air)", opacity: c.start !== undefined ? 0.8 : 0.35 }, g);
      if (c.start !== undefined) {
        el("line", { x1: x(c.end), y1: y + 9, x2: x(c.start), y2: y + 15, stroke: "var(--air)", "stroke-width": 1 }, g);
        const p = el("rect", { x: x(c.start), y: y + 15, width: Math.max(3, c.secs * state.px), height: 9, rx: 2, fill: color }, g);
        if (cut) { p.setAttribute("stroke", "var(--fg)"); p.setAttribute("stroke-width", 1.5); }
      } else {
        el("rect", { x: ax, y: y + 15, width: aw, height: 9, rx: 2, fill: "none", stroke: "var(--air)",
                     "stroke-dasharray": "3 2" }, g);
      }
      el("rect", { x: Math.min(ax, c.start !== undefined ? x(c.start) : ax) - 3, y: y + 2,
                   width: Math.max(aw, c.start !== undefined ? x(c.start) + c.secs * state.px - ax : aw) + 6, height: LANE_H - 4,
                   fill: "transparent" }, g);
      const lines = [row.tag, ["on the air", hhmmss(c.air) + ", " + secs(c.end - c.air)]];
      if (c.start !== undefined) {
        lines.push(["played", hhmmss(c.start) + ", " + secs(c.start - c.end) + " behind the air"]);
        lines.push(["why", WHY_WORDS[c.why] || c.why]);
      } else lines.push(c.saved ? "saved, not played live: it fell 10 min behind" : "could not be played: " + c.failed);
      if (b) lines.push(["its conversation", "broken by " + (b.cut_tag || "another call") + " (" + CAUSES.find((k) => k.key === causeOf(b.why)).label + ")"]);
      if (cut) lines.push(["broke in on", (cut.tag || "a conversation") + " (" + CAUSES.find((k) => k.key === causeOf(cut.why)).label + ")"]);
      if (c.emergency) lines.push("emergency flag");
      g.addEventListener("mousemove", (ev) => tipShow(ev, lines));
      g.addEventListener("mouseleave", tipHide);
    }
  });
  scroll.scrollLeft = fresh ? Math.max(0, x(calls.reduce((a, c) => Math.min(a, c.start !== undefined ? c.start : c.at), t1)) - 60) : keep;
}

function scrollToBreak(b) {
  const t0 = dayStart(state.day) + state.hour * 3600;
  const scroll = $("lane-scroll");
  scroll.scrollLeft = Math.max(0, 10 + (b.at - t0) * state.px - 120);
  for (const id of [b.cut, ...b.calls]) {
    const bar = document.querySelector('#lanes g[data-id="' + CSS.escape(id) + '"] > rect:nth-of-type(2)');
    if (bar) { bar.classList.remove("flash"); void bar.getBoundingClientRect(); bar.classList.add("flash"); }
  }
}

function nextBreak() {
  const m = state.got && state.got.displays[state.display];
  if (!m || !m.breaks.length) return;
  const t0 = dayStart(state.day) + state.hour * 3600;
  const scroll = $("lane-scroll");
  const seen = t0 + (scroll.scrollLeft + 130) / state.px;
  const later = m.breaks.filter((b) => b.at > seen).sort((a, b) => a.at - b.at);
  const b = later[0] || m.breaks.slice().sort((a, b) => a.at - b.at)[0];
  const hr = new Date(b.at * 1000).getHours();
  if (hr !== state.hour) { state.hour = hr; draw(false); }
  scrollToBreak(b);
}

function breaksTable(m) {
  const body = $("breaks");
  body.replaceChildren();
  $("breaks-sub").textContent = m ? m.broken + " of " + m.conversations : "";
  if (!m) return;
  for (const b of m.breaks.slice().sort((a, b) => a.at - b.at)) {
    const tr = h("tr", null, body);
    h("td", hhmmss(b.at), tr, "num");
    h("td", b.tag || "[" + b.tg + "]", tr);
    h("td", String(b.calls.length), tr, "num");
    h("td", b.cut_tag || "", tr);
    const why = h("td", null, tr);
    const sw = h("span", null, why, "sw");
    sw.style.background = "var(--" + causeOf(b.why) + ")";
    why.append(CAUSES.find((c) => c.key === causeOf(b.why)).label + (causeOf(b.why) === "other" ? " (" + (WHY_WORDS[b.why] || b.why) + ")" : ""));
    tr.addEventListener("click", () => {
      state.hour = new Date(b.at * 1000).getHours();
      draw(false);
      $("lane-scroll").scrollIntoView({ behavior: "smooth", block: "center" });
      scrollToBreak(b);
    });
  }
}

$("day").addEventListener("change", (e) => { state.day = e.target.value; loadDay(true); });
$("display").addEventListener("change", (e) => { state.display = e.target.value; draw(true); });
$("prev-hour").addEventListener("click", () => { state.hour = (state.hour + 23) % 24; draw(true); });
$("next-hour").addEventListener("click", () => { state.hour = (state.hour + 1) % 24; draw(true); });
$("next-break").addEventListener("click", nextBreak);
$("zoom").value = String(state.px);
$("zoom").addEventListener("change", (e) => {
  const scroll = $("lane-scroll"), mid = (scroll.scrollLeft + scroll.clientWidth / 2 - 10) / state.px;
  state.px = Number(e.target.value);
  lanes(state.got && state.got.displays[state.display], false);
  scroll.scrollLeft = Math.max(0, 10 + mid * state.px - scroll.clientWidth / 2);
});
addEventListener("resize", () => { if (state.got) hourCharts(state.got.displays[state.display]); });
loadDays();
