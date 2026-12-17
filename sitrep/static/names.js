"use strict";
// The Names page (Scott, 2026-12-17): a voice made for English says some
// names wrong, and no rule finds them, so someone who knows the names
// listens. The unit says each name in an alert's line (/api/names/say),
// as its pronunciation table has it or with a respelling being tried, and
// keeps what the listener made of it (POST /api/names; sitrep/names.py).
// Only for the displays that may change settings.

const params = new URLSearchParams(location.search);
if (params.get("theme") === "light") document.documentElement.dataset.theme = "light";

const $ = (id) => document.getElementById(id);
function h(tag, text, parent, cls) {
  const e = document.createElement(tag);
  if (text !== undefined && text !== null) e.textContent = text;
  if (cls) e.className = cls;
  if (parent) parent.appendChild(e);
  return e;
}

const state = { got: null, open: null, audio: null, url: null, playing: null };
const keyOf = (n) => n.name.toLowerCase();

function fail(text) {
  $("error").textContent = text || "";
  $("error").hidden = !text;
}

function stop() {
  if (state.audio) { state.audio.pause(); state.audio = null; }
  if (state.url) { URL.revokeObjectURL(state.url); state.url = null; }
  if (state.playing) { state.playing.classList.remove("playing"); state.playing = null; }
}

// Say a name: as the table has it (say undefined), or as `say`.
async function hear(n, row, say) {
  stop();
  fail("");
  const q = new URLSearchParams({ name: n.name, state: n.state || "", voice: $("voice").value });
  if (say !== undefined) q.set("say", say);
  try {
    const r = await fetch("api/names/say?" + q, { cache: "no-store" });
    if (!r.ok) {
      const why = await r.json().catch(() => ({}));
      throw new Error(why.reason || "the unit answered " + r.status);
    }
    state.url = URL.createObjectURL(await r.blob());
    state.audio = new Audio(state.url);
    state.playing = row;
    row.classList.add("playing");
    state.audio.onended = stop;
    await state.audio.play();
  } catch (e) {
    stop();
    fail("Could not say " + n.name + ": " + e.message);
  }
}

async function keep(n, mark, say) {
  fail("");
  try {
    const r = await fetch("api/names", { method: "POST", headers: { "Content-Type": "application/json" },
                                         body: JSON.stringify({ name: n.name, mark, say: say || "" }) });
    const got = await r.json();
    if (!r.ok) throw new Error(got.error || "the unit answered " + r.status);
    if (state.open === keyOf(n)) state.open = null;
    state.got = got;
    draw();
  } catch (e) {
    fail("Could not keep " + n.name + ": " + e.message);
  }
}

const WHERE = { sitrep: "comes with SITREP", unit: "this unit's own" };

function rowFor(n, parent) {
  const row = h("div", null, parent, "row" + (n.mark ? " " + n.mark : ""));
  const play = h("button", "▶ Hear", row);
  play.title = "Hear it as an alert would say it now";
  play.onclick = () => hear(n, row);
  const name = h("span", n.name, row, "name");
  if (n.state) h("small", n.state, name);
  const as = h("span", null, row, "as");
  if (n.say) {
    as.append("said as ");
    h("b", n.say, as);
    as.append(" (" + (WHERE[n.where] || n.where) + ")");
  }
  h("span", n.mark === "right" ? "✓ right" : n.mark === "wrong" ? "✗ wrong" : "", row, "mark");
  const can = state.got.keeps;
  const right = h("button", "Right", row);
  right.disabled = !can;
  right.onclick = () => keep(n, "right", "");
  const wrong = h("button", n.mark === "wrong" ? "Change" : "Wrong", row);
  wrong.disabled = !can;
  wrong.onclick = () => { state.open = state.open === keyOf(n) ? null : keyOf(n); draw(); };
  if (n.mark) {
    const clear = h("button", "Clear", row);
    clear.title = "Not yet heard: takes away the mark, and this unit's own respelling";
    clear.onclick = () => keep(n, "", "");
  }
  if (state.open === keyOf(n)) {
    const box = h("div", null, row, "try");
    const input = h("input", null, box);
    input.type = "text";
    input.maxLength = 60;
    input.value = n.where === "unit" ? n.say : (n.say || n.name);
    input.setAttribute("aria-label", "How " + n.name + " sounds");
    const tryIt = h("button", "▶ Hear this", box);
    tryIt.onclick = () => hear(n, row, input.value.trim());
    const plain = h("button", "▶ As written", box);
    plain.onclick = () => hear(n, row, n.name);
    const save = h("button", "Keep this", box, "on");
    save.onclick = () => keep(n, "wrong", input.value.trim());
    input.onkeydown = (e) => { if (e.key === "Enter") tryIt.click(); };
    h("span", "Spell it as it sounds, in letters: \"Mill Lacks\", \"Del Norté\". An accent can move the stress; "
      + "a hyphen can put a stop in the name.", box, "hint");
    setTimeout(() => input.focus(), 0);
  }
}

function draw() {
  const got = state.got, show = $("show").value, wrap = $("groups");
  wrap.textContent = "";
  $("why").hidden = !got.why;
  $("why").textContent = got.why || "";
  if (!got.may) { $("count").textContent = ""; return; }
  $("voice-pick").hidden = (got.voices || []).length < 2;
  if (!got.keeps && !got.why) {
    $("why").hidden = false;
    $("why").textContent = "The demo keeps nothing: names can be heard here, not marked.";
  }
  const heard = got.names.filter((n) => n.mark).length;
  $("count").textContent = heard + " of " + got.names.length + " heard, "
    + got.names.filter((n) => n.mark === "wrong").length + " wrong";
  for (const g of got.groups) {
    const all = got.names.filter((n) => n.group === g.key);
    const rows = all.filter((n) => show === "all" || (show === "todo" ? !n.mark : n.mark === show)
                                   || state.open === keyOf(n));
    if (!rows.length) continue;
    const sec = h("section", null, wrap);
    const head = h("h2", g.label + " ", sec);
    h("span", rows.length === all.length ? String(all.length) : rows.length + " of " + all.length, head);
    for (const n of rows) rowFor(n, sec);
  }
  if (!wrap.children.length) h("p", "No names to show here.", wrap, "why");
}

async function load() {
  try {
    state.got = await (await fetch("api/names", { cache: "no-store" })).json();
    draw();
  } catch (e) {
    fail("Could not reach the unit: " + e.message);
  }
}

$("show").onchange = draw;
load();
