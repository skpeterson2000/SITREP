// SITREP's P25 audio, shared by the display (index.html, with app.js) and
// the scanner page (scanner.html, with scanner.js): the calls from
// Switchboard played one after another, and the now-playing line.
//
// A classic script, loaded before the page's own: what it uses of the
// page's (settings, audio, monitor and monitorCtx, audioSet, picture, and
// the alert's turn: seqUntil, SEQ, OPENER) each page defines, the scanner
// with nothing to wait for.

// --- the P25 audio from Switchboard ---
// When this unit has Switchboard (settings.p25_feed), the P25 audio switch
// plays each call from it, as it ends, instead of the Icecast stream: the
// calls one after another through this display's own audio, with no lag
// behind the air but the call's own length (the stream ran some 16 s
// behind), and this display deciding what plays when (Scott, 2026-12-10:
// "When an alert is playing, we need to hold (cue) OP25 transmissions").
// So an alert's tone and voice take the next turn, between two calls, and
// the calls that end meanwhile wait for it, none lost. As Switchboard's
// house player and op25_meta did for the stream: a gap when the talkgroup
// changes (the unit's, set on the listening page), less the quiet already
// passed, cut to FEED.catchUpGapMs while calls are waiting; the agency's
// spoken name first when this display has not played that agency for its
// name_quiet_s. A call that waited more than FEED.heldS says so in the
// now-playing line. ?p25=stream plays the stream instead, where one is set.
//
// A conversation at a time (2026-12-11, P25-SEQUENCING-PLAN.md stage 2).
// Scott: "when multiple conversations happen at one time, it would be
// nicer if the conversation pieces were played together ... rather than
// clipping the displaced audio, recording it and playing it between
// conversations." On 2026-12-10, 28% of the conversations of two calls or
// more had another talk group's call played in their middle. So a talk
// group's calls within FEED.holdS of each other, on the air clock (one's
// end to the next one's start), are one conversation; while it is open,
// its calls play ahead of the other talk groups' (feedNext), and those
// wait until it has been quiet FEED.holdS, then play, the talk group whose
// oldest call started first going first. Nothing is dropped. A call passed
// over for FEED.passedS or more says how long in the now-playing line; one
// that has waited FEED.maxHoldS plays at the next call's end, however long
// the conversation runs.
//
// A call reaches the page only when it ends, so a reply still being said
// when the FEED.holdS ran out was not yet there to hold for: on the
// afternoon of 2026-12-11, 25 of the 37 conversations broken were broken
// that way. So while a conversation is open and other calls wait, the page
// asks its unit every FEED.airMs which talk groups are on the air
// (/api/p25/air, the OP25 monitor's last poll), and the hold lasts as long
// as the conversation's talk group is, when that call began within
// FEED.holdS of the last one's end: up to FEED.maxHoldS past it, as
// before. An answer FEED.airStaleMs old says nothing.
//
// In order of importance (stage 3). A call with OP25's emergency flag plays
// next, whatever conversation is open, and its talk group's becomes the
// open one. Otherwise, when a conversation closes, the waiting talk group
// that ranks first goes next: FEED.tiers, the operator's groups of words
// ([sources.op25] tiers), the first group with a word in the talk group's
// name ranking first, as OP25's Smart Colors are matched, and those in no
// group after; oldest first within a rank. The floor is not held for a
// lower rank's reply while a higher rank's call waits. The system's own
// priority level is not used: every call on ARMER read 4 on 2026-12-11.
//
// Busy days (stage 4). The unit watches for an incident: two or more talk
// groups each at several times their usual calls for the hour, together,
// for 10 minutes (sitrep/busy.py), and says which with each feed answer
// (FEED.incident). While it lasts its talk groups rank above every tier,
// and a call in the last rank outside it is deferred (feedDeferred): it
// waits behind every other call, past FEED.maxHoldS too, and plays when
// nothing else waits. A display never falls more than FEED.behindS behind
// the air: a call that has waited that long is not played live but saved
// (feedLate), and the list under the now-playing line has each, to play
// by touching it, for as long as Switchboard keeps its audio (FEED.savedS).
// An emergency is never saved; a call touched plays next.
const FEED = { waitS: 8, retryMs: 5000, namePauseS: 0.25, catchUpAt: 3, catchUpGapMs: 300, heldS: 30,
               holdS: 10, maxHoldS: 90, passedS: 5, tiers: [], incident: null, behindS: 600, savedS: 1800,
               onAir: {}, airMs: 1000, airStaleMs: 3000, wakeLevel: 1 / 8192 };

// While the calls are on, the sound is kept awake between them. A browser
// closes its sound output after a few seconds of nothing but silence, the
// unit's HDMI output then sleeps, and the screen's speakers let go of the
// sound: the next call woke all three and lost its first word to them
// (Scott, 2026-12-12; on the OP25 Pi the output slept 5 s after each
// call). A steady level FEED.wakeLevel of full scale, about 78 dB down,
// is not silence to any of them and is heard by nobody.
function feedWake(ctx) {
  const buf = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate);
  buf.getChannelData(0).fill(FEED.wakeLevel);
  const s = ctx.createBufferSource();
  s.buffer = buf;
  s.loop = true;
  s.connect(ctx.destination);
  s.start();
  return s;
}
const feed = { on: false, gen: 0, after: null, boot: null, offset: 0, newest: 0, queue: [], playing: null,
               srcs: [], gain: null, wake: null, timer: null, lastEnd: 0, lastTg: null, heard: new Map(),
               played: 0, named: 0, skipped: 0, failing: null, rebooted: false, conv: null, saved: [],
               airAt: 0 };
let seqWant = null;             // the visit whose alert is ready and waiting for the floor

function feedMode() {
  if (!settings || !settings.p25_feed) return false;
  return !(settings.op25_stream && new URLSearchParams(location.search).get("p25") === "stream");
}

// --- this display's mixer ---
// How loud this display plays each kind of sound, as the Mixer in the
// top bar sets them (app.js setupMixer): `all` over everything, and one
// each for the alerts' tones and voice, the P25 calls and the station.
// Each is 0 to 1 and all are 1 until a display moves one, so a page
// without a Mixer (scanner.html) plays as it always did. Everything
// made with Web Audio leaves through mixOut(ctx), a gain at `all`; an
// audio element has `all` in its own volume.
const mix = { all: 1, alerts: 1, p25: 1, station: 1, level: 1, outs: new Map() };

function mixOut(ctx) {
  let g = mix.outs.get(ctx);
  if (!g) {
    g = ctx.createGain();
    g.gain.value = mix.all;
    g.connect(ctx.destination);
    mix.outs.set(ctx, g);
  }
  return g;
}

// A new level for `all`, on every context that is still open.
function mixAll(v) {
  mix.all = v;
  for (const [ctx, g] of mix.outs) {
    if (ctx.state === "closed") mix.outs.delete(ctx);
    else g.gain.value = v;
  }
}

// The P25 audio at v of its own level: what turns it down under an
// alert, or scanner.html's slider. The mixer's levels go on top.
function p25Volume(v) {
  mix.level = v;
  audio.el.volume = Math.min(1, Math.max(0, v * mix.p25 * mix.all));
  if (feed.gain) feed.gain.gain.value = v * mix.p25;
}

async function feedStart() {
  feedStop();
  nowReset();
  const ctx = monitorCtx();
  if (ctx && ctx.state === "suspended") { try { await ctx.resume(); } catch (e) { /* said below */ } }
  if (!ctx || ctx.state !== "running") {
    // Blocked until somebody presses something on this page, as the stream is.
    audioSet(false);
    for (const r of document.querySelectorAll('input[name="mapctl-audio"]')) r.checked = r.value === "off";
    audioSay(ctx ? "Audio: this browser plays only after a press; press On" : "Audio: this browser cannot play the calls");
    return;
  }
  feed.on = true;
  feed.gen += 1;
  feed.after = null;
  feed.gain = ctx.createGain();
  feed.gain.gain.value = mix.level * mix.p25;
  feed.gain.connect(mixOut(ctx));
  feed.wake = feedWake(ctx);
  audioSay("Audio: P25, each call as it ends");
  feedLoop(feed.gen);
  feedAirLoop(feed.gen);
}

// While a conversation is open and another talk group's call waits, which
// talk groups are on the air, every FEED.airMs: the hold lasts while the
// conversation's reply is still being said (feedNext). Asked of this unit
// only, from its memory; at no other time.
async function feedAirLoop(gen) {
  while (feed.on && gen === feed.gen) {
    const now = (Date.now() - feed.offset) / 1000;
    const c = feed.conv;
    if (c && c.tg && now < c.end + FEED.maxHoldS && feed.queue.some((it) => it.rec.tgid !== c.tg)) {
      try {
        const r = await fetch("api/p25/air", { cache: "no-store" });
        const got = await r.json();
        if (r.ok && got.tgs) { FEED.onAir = got.tgs; feed.airAt = Date.now(); }
      } catch (e) { /* none said: it goes stale, and the hold is FEED.holdS */ }
      if (gen !== feed.gen) return;
      if (!feed.playing) feedPump();
    }
    await new Promise((res) => setTimeout(res, FEED.airMs));
  }
}

function feedStop() {
  feed.on = false;
  feed.gen += 1;
  clearTimeout(feed.timer);
  feed.timer = null;
  for (const s of feed.srcs) { try { s.onended = null; s.stop(); } catch (e) { /* not started */ } }
  feed.srcs = [];
  if (feed.gain) { try { feed.gain.disconnect(); } catch (e) { /* gone */ } }
  feed.gain = null;
  if (feed.wake) { try { feed.wake.stop(); feed.wake.disconnect(); } catch (e) { /* gone */ } }
  feed.wake = null;
  feed.queue = [];
  feed.playing = null;
  feed.conv = null;
  feed.saved = [];
  FEED.onAir = {};
  savedDraw();
}

async function feedLoop(gen) {
  while (feed.on && gen === feed.gen) {
    let got;
    try {
      const wait = feed.after === null ? 0 : FEED.waitS;
      const r = await fetch("api/p25/feed?after=" + (feed.after || 0) + "&wait=" + wait, { cache: "no-store" });
      got = await r.json();
      if (!r.ok) throw new Error(got.reason || "HTTP " + r.status);
    } catch (e) {
      if (gen !== feed.gen) return;
      feed.failing = String(e.message || e);
      audioSay("Audio: " + feed.failing + "; asking again");
      nowDraw();
      await new Promise((res) => setTimeout(res, FEED.retryMs));
      continue;
    }
    if (gen !== feed.gen) return;
    if (feed.failing) { feed.failing = null; audioSay("Audio: P25, each call as it ends"); nowDraw(); }
    feed.offset = Date.now() - got.now * 1000;      // this display's clock less the unit's
    FEED.incident = got.busy && Array.isArray(got.busy.tgs) ? { tgs: got.busy.tgs.map(String), since: got.busy.since } : null;
    const clips = got.clips || [];
    if (feed.after === null) {
      // Switched on: the calls already over are not news.
      feed.newest = clips.length ? clips[clips.length - 1].end : 0;
    } else if (got.boot !== feed.boot) {
      // A Switchboard that restarted numbers again from 1, so "after N" may
      // have passed over its new calls: ask again for all it holds, and
      // take what ended after the newest this display has had.
      feed.boot = got.boot;
      feed.after = 0;
      feed.rebooted = true;
      continue;
    } else {
      // Otherwise in the feed's order, which is the order the calls were
      // described: two channels ending together may come either way.
      for (const rec of clips) {
        if (feed.rebooted && rec.end <= feed.newest) continue;
        feedQueue(rec);
        feed.newest = Math.max(feed.newest, rec.end);
      }
      feed.rebooted = false;
    }
    feed.boot = got.boot;
    feed.after = got.seq;
  }
}

// Each call is fetched and decoded as it comes, so it is ready to play the
// moment its turn comes; its agency's name with it.
function feedQueue(rec, asked) {
  const item = { rec, buf: null, name: null, failed: null, ready: false, endAt: rec.end * 1000 + feed.offset,
                 asked: !!asked };
  feed.queue.push(item);
  const ctx = monitor.ctx;
  const load = async (url) => {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) throw new Error(((await r.json().catch(() => ({}))).reason) || "HTTP " + r.status);
    return ctx.decodeAudioData(await r.arrayBuffer());
  };
  Promise.all([
    load("api/p25/" + rec.clip.replace(/^api\//, "")),
    rec.name ? load("api/p25/" + rec.name.replace(/^api\//, "")).catch(() => null) : null,
  ]).then(([buf, name]) => { item.buf = buf; item.name = name; })
    .catch((e) => { item.failed = String(e.message || e); })
    .finally(() => { item.ready = true; feedPump(); });
  if (!feed.playing) feedPump();
  return item;
}

// The alert has the floor: ready and waiting for it, or sounding, and a
// moment after.
function alertHolds() {
  return seqWant !== null || Date.now() < seqUntil + SEQ.gapMs || Date.now() < OPENER.until;
}

// Which waiting call plays next: {i, until}. queue: the calls waiting, in
// the order they came; conv: the conversation playing, {tg, end}, end the
// air time its last call ended, on the unit's clock, or null; now: the
// unit's clock, seconds. i is -1 when nothing is to play yet, and then
// until, if not null, is when to look again: the open conversation's talk
// group may still answer. A call whose audio is not in yet is chosen all
// the same, and waited for, so the order does not depend on downloads.
function feedNext(queue, conv, now) {
  if (!queue.length) return { i: -1, until: null };
  const all = queue.map((it, i) => ({ it, i }));
  const oldest = (list) => list.reduce((a, b) => (b.it.rec.air < a.it.rec.air ? b : a));
  const urgent = all.filter((x) => x.it.rec.emergency);
  if (urgent.length) return { i: oldest(urgent).i, until: null, why: "emergency" };
  const asked = all.filter((x) => x.it.asked);
  if (asked.length) return { i: asked[0].i, until: null, why: "asked" };
  const overdue = all.filter((x) => (!conv || x.it.rec.tgid !== conv.tg) && now - x.it.rec.end >= FEED.maxHoldS &&
                                    !feedDeferred(x.it.rec));
  if (overdue.length) return { i: oldest(overdue).i, until: null, why: "overdue" };
  let ahead = false;
  if (conv && conv.tg) {
    const others = all.filter((x) => x.it.rec.tgid !== conv.tg);
    const mine = all.filter((x) => x.it.rec.tgid === conv.tg && x.it.rec.air - conv.end <= FEED.holdS);
    if (mine.length) return { i: oldest(mine).i, until: null, why: "conversation" };
    // A call with no talk group belongs to no conversation: it is not held.
    const loose = others.filter((x) => !x.it.rec.tgid);
    if (loose.length) return { i: oldest(loose).i, until: null, why: "loose" };
    const above = others.some((x) => feedRank(x.it.rec) < (conv.rank === undefined ? FEED.tiers.length : conv.rank));
    // Its reply still being said: held while it is, up to FEED.maxHoldS.
    const since = (FEED.onAir || {})[conv.tg];
    const live = since !== undefined && since - conv.end <= FEED.holdS && now < conv.end + FEED.maxHoldS;
    if (others.length && !above && now < conv.end + FEED.holdS) return { i: -1, until: conv.end + FEED.holdS };
    if (others.length && !above && live) return { i: -1, until: now + FEED.airMs / 1000 };
    // A higher rank cutting in on a conversation that would have been held.
    ahead = others.length > 0 && above && (now < conv.end + FEED.holdS || live);
  }
  const best = Math.min(...all.map((x) => feedRank(x.it.rec)));
  return { i: oldest(all.filter((x) => feedRank(x.it.rec) === best)).i, until: null, why: ahead ? "ahead" : "next" };
}

// A call's rank in FEED.tiers: the first group with a word in its talk
// group's name, 0 first; one in no group, or with no name, after them all.
// A talk group in the incident under way ranks -1, above every tier.
function feedRank(rec) {
  if (FEED.incident && rec.tgid && FEED.incident.tgs.includes(String(rec.tgid))) return -1;
  const name = String(rec.tag || rec.title || "").toLowerCase();
  if (!name) return FEED.tiers.length;
  const i = FEED.tiers.findIndex((g) => g.some((w) => name.includes(w)));
  return i < 0 ? FEED.tiers.length : i;
}

// During an incident, a call in the last rank, outside it, is routine: it
// waits behind every other call, the 90 s limit too. With no tiers set
// there is no routine rank, and nothing is deferred.
function feedDeferred(rec) {
  return !!(FEED.incident && FEED.tiers.length && feedRank(rec) === FEED.tiers.length);
}

// The waiting calls that have fallen FEED.behindS behind the air, by their
// place in the queue, last first, to be saved and not played: never an
// emergency, nor a call touched to play.
function feedLate(queue, now) {
  const out = [];
  queue.forEach((it, i) => { if (!it.rec.emergency && !it.asked && now - it.rec.end >= FEED.behindS) out.unshift(i); });
  return out;
}

function feedPump() {
  clearTimeout(feed.timer);
  feed.timer = null;
  if (!feed.on || feed.playing) return;
  for (const gone of feed.queue.filter((it) => it.ready && it.failed)) {
    feed.queue.splice(feed.queue.indexOf(gone), 1);
    feed.skipped += 1;
    playLogAdd(gone.rec, { failed: gone.failed, at: (Date.now() - feed.offset) / 1000 });
    audioSay("Audio: a call at " + new Date(gone.endAt).toLocaleTimeString() + " could not be played (" +
             gone.failed + "); " + feed.skipped + " so far");
  }
  const now = (Date.now() - feed.offset) / 1000;
  if (Date.now() - feed.airAt > FEED.airStaleMs) FEED.onAir = {};
  const late = feedLate(feed.queue, now);
  for (const i of late) {
    const rec = feed.queue.splice(i, 1)[0].rec;
    feed.saved.push(rec);
    playLogAdd(rec, { saved: true, at: now });
  }
  if (late.length) {
    feed.saved.sort((a, b) => a.air - b.air);
    audioSay("Audio: P25, " + feed.saved.length + " call" + (feed.saved.length === 1 ? "" : "s") +
             " more than " + FEED.behindS / 60 + " min behind the air saved, not played");
  }
  if (late.length || feed.saved.length) savedDraw(now);
  const pick = feedNext(feed.queue, feed.conv, now);
  if (pick.i < 0) {
    if (pick.until !== null) feed.timer = setTimeout(feedPump, Math.max(50, (pick.until - now) * 1000));
    return;
  }
  const next = feed.queue[pick.i];
  if (!next.ready) return;      // its audio is on its way; feedQueue pumps again when it is in
  if (alertHolds()) { feed.timer = setTimeout(feedPump, SEQ.tickMs); return; }
  const tg = next.rec.tgid || null;
  let gapMs = 0;
  if (tg && feed.lastTg && tg !== feed.lastTg) {
    gapMs = (next.rec.gap === null || next.rec.gap === undefined ? 1.5 : next.rec.gap) * 1000;
    if (feed.queue.length > FEED.catchUpAt) gapMs = Math.min(gapMs, FEED.catchUpGapMs);
  }
  const wait = feed.lastEnd + gapMs - Date.now();
  if (wait > 0) { feed.timer = setTimeout(feedPump, wait); return; }
  for (let j = 0; j < pick.i; j++) feed.queue[j].passed = true;
  feedPlay(feed.queue.splice(pick.i, 1)[0], pick.why);
}

// The calls saved, not played live, under the now-playing line: the
// newest first, each to play by touching it, while Switchboard keeps its
// audio. Drawn again only when the list changes.
function savedDraw(now) {
  const box = document.getElementById("p25saved");
  if (!box) return;
  now = now === undefined ? (Date.now() - feed.offset) / 1000 : now;
  feed.saved = feed.saved.filter((r) => now - r.end < FEED.savedS);
  const key = feed.saved.map((r) => r.id || r.air).join(",");
  if (box.dataset.key === key) return;
  box.dataset.key = key;
  box.hidden = !feed.saved.length;
  if (!feed.saved.length) box.classList.remove("open");
  const n = feed.saved.length;
  box.querySelector(".ps-head").textContent = n + " call" + (n === 1 ? "" : "s") + " saved, not played: more than " +
    FEED.behindS / 60 + " min behind the air";
  box.querySelector("ol").replaceChildren(...feed.saved.slice().reverse().map((r) => {
    const li = document.createElement("li");
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = new Date(r.air * 1000 + feed.offset).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", second: "2-digit" }) +
      "  " + (r.tag || r.title || "TG " + r.tgid) + " · " + Math.round(r.secs || 0) + " s";
    b.addEventListener("click", () => feedAsk(r));
    li.append(b);
    return li;
  }));
}

// A saved call touched: it plays next, after the call playing.
function feedAsk(rec) {
  if (!feed.on) return;
  feed.saved = feed.saved.filter((r) => r !== rec);
  savedDraw();
  feedQueue(rec, true);
}

// The play log (sitrep/playlog.py): each call this display played, when
// its sound started by the unit's clock and why feedNext chose it, and
// each it saved or could not play, sent to its own unit every
// PLAYLOG.everyMs or PLAYLOG.batch calls, so the sequencing can be
// measured as it played, not only replayed. A unit that keeps no log says
// so once, and nothing more is sent. Kept here, PLAYLOG.most at most, while
// the unit cannot be reached.
const PLAYLOG = { everyMs: 10000, batch: 40, most: 400 };
const playlog = { calls: [], timer: null, off: false, display: null };

function playlogDisplay() {
  if (playlog.display) return playlog.display;
  try {
    playlog.display = localStorage.getItem("sitrep-display");
    if (!playlog.display) {
      playlog.display = Math.random().toString(36).slice(2, 10) || "display";
      localStorage.setItem("sitrep-display", playlog.display);
    }
  } catch (e) { playlog.display = "display"; }
  return playlog.display;
}

function playLogAdd(rec, what) {
  if (playlog.off) return;
  playlog.calls.push(Object.assign({ id: rec.id, tg: rec.tgid ? String(rec.tgid) : "", tag: String(rec.tag || rec.title || ""),
                                     air: rec.air, end: rec.end, emergency: !!rec.emergency }, what));
  if (playlog.calls.length > PLAYLOG.most) playlog.calls.splice(0, playlog.calls.length - PLAYLOG.most);
  if (playlog.calls.length >= PLAYLOG.batch) playLogFlush();
  else if (!playlog.timer) playlog.timer = setTimeout(playLogFlush, PLAYLOG.everyMs);
}

async function playLogFlush() {
  clearTimeout(playlog.timer);
  playlog.timer = null;
  if (!playlog.calls.length || playlog.off) return;
  const calls = playlog.calls.splice(0, PLAYLOG.batch);
  try {
    const r = await fetch("api/p25/played", { method: "POST", headers: { "Content-Type": "application/json" },
                                              body: JSON.stringify({ display: playlogDisplay(), calls }), keepalive: true });
    if (r.status === 404) { playlog.off = true; playlog.calls = []; return; }
    if (!r.ok) throw new Error("HTTP " + r.status);
  } catch (e) {
    playlog.calls.unshift(...calls);
    if (playlog.calls.length > PLAYLOG.most) playlog.calls.splice(0, playlog.calls.length - PLAYLOG.most);
  }
  if (playlog.calls.length && !playlog.timer) playlog.timer = setTimeout(playLogFlush, PLAYLOG.everyMs);
}
addEventListener("pagehide", () => { playLogFlush(); });

function feedPlay(item, why) {
  const ctx = monitor.ctx;
  const rec = item.rec;
  const quiet = (rec.name_quiet_s || 120) * 1000;
  const named = item.name && Date.now() - (feed.heard.get(rec.name) || -Infinity) >= quiet;
  let at = ctx.currentTime + 0.05;
  const play = (buf, when) => {
    const s = ctx.createBufferSource();
    s.buffer = buf;
    s.connect(feed.gain);
    s.start(when);
    feed.srcs.push(s);
    return s;
  };
  feed.srcs = [];
  if (named) { play(item.name, at); at += item.name.duration + FEED.namePauseS; feed.named += 1; }
  const src = play(item.buf, at);
  const length = at - ctx.currentTime + item.buf.duration;
  playLogAdd(rec, { start: (Date.now() - feed.offset) / 1000 + (at - ctx.currentTime), secs: item.buf.duration,
                 why: why || "next" });
  feed.playing = item;
  // Its conversation is the one open now. A call with no talk group leaves
  // the open one as it was.
  if (rec.tgid) {
    feed.conv = { tg: rec.tgid, end: feed.conv && feed.conv.tg === rec.tgid ? Math.max(feed.conv.end, rec.end) : rec.end,
                  rank: feedRank(rec) };
  }
  item.heldS = Math.max(0, (Date.now() - item.endAt) / 1000);
  np.held = item.heldS >= FEED.heldS || (item.passed && item.heldS >= FEED.passedS) ? Math.round(item.heldS) : 0;
  nowShow(rec.title || (rec.tgid ? "[" + rec.tgid + "] " : "[?] ") + (rec.tag || rec.channel || ""));
  const done = () => {
    if (feed.playing !== item) return;
    feed.playing = null;
    feed.srcs = [];
    feed.played += 1;
    feed.lastEnd = Date.now();
    if (rec.tgid) feed.lastTg = rec.tgid;
    if (rec.name) feed.heard.set(rec.name, feed.lastEnd);
    if (!feed.queue.length) { np.held = 0; nowShow("[idle]"); }
    feedPump();
  };
  src.onended = done;
  // A context that stops moving (a display asleep) does not stall the line for ever.
  setTimeout(done, (length + 2) * 1000);
}

// --- what the audio is playing now ---
// The stream's title is the talkgroup of the call going out at Icecast's
// live edge (op25_meta.py sets it as each call starts to play). This
// display hears the stream some seconds behind that edge, so a title is
// shown only after that lag: the same way OP25's own listening page does it.

const np = { poll: null, tick: null, last: null, pending: [], shown: null, since: 0, ended: 0, held: 0, site: null,
             securePoll: null, secure: null, secureSeen: null, secureGone: false };

// Encrypted calls: OP25 skips them, so nothing of them reaches the stream
// and the line would say "Quiet" through each. SITREP's OP25 monitor sees
// them (api/p25/secure), and each is put in the line's queue at the time
// this display would have heard it, as "<talkgroup>: secure communications",
// so a listener knows a call was there and could not be heard, and that
// the system is not having a moment (Scott, 2026-12-10). It shows for the
// call's length and SECURE_HOLD_MS more, and it does not turn the station
// down: there is no sound to make room for.
const SECURE_HOLD_MS = 3000;
const SECURE_MIN_MS = 5000;


function nowSet(on) {
  clearInterval(np.poll);
  clearInterval(np.tick);
  clearInterval(np.securePoll);
  const bar = document.getElementById("nowplaying");
  bar.hidden = !on;
  if (!on) { nowReset(); return; }
  if (!feedMode()) np.poll = setInterval(nowPoll, 1000);
  np.tick = setInterval(() => {
    while (np.pending.length && np.pending[0].at <= Date.now()) {
      const p = np.pending.shift();
      if (p.secure) secureShow(p.secure);
      else nowShow(p.raw);
    }
    nowDraw();
  }, 250);
  if (!np.secureGone) np.securePoll = setInterval(securePoll, 2000);
  if (!feedMode()) nowPoll();
  securePoll();
  nowDraw();
}

async function securePoll() {
  if (document.hidden || np.secureGone) return;
  let got;
  try {
    const r = await fetch("api/p25/secure", { cache: "no-store" });
    if (r.status === 404) { np.secureGone = true; clearInterval(np.securePoll); return; }
    got = await r.json();
  } catch (e) {
    return;
  }
  if (JSON.stringify(got.site || null) !== JSON.stringify(np.site)) { np.site = got.site || null; nowDraw(); }
  const offset = Date.now() - got.now * 1000;   // this display's clock less the unit's
  const lag = listenLag() * 1000;
  const first = np.secureSeen === null;
  np.secureSeen = np.secureSeen || new Map();
  for (const c of got.calls || []) {
    const key = c.tgid + "@" + c.start;
    const endAt = c.end * 1000 + offset + lag;
    const known = np.secureSeen.get(key);
    if (known) {
      // Still going: it lasts longer than first thought.
      known.until = Math.max(known.until, endAt + SECURE_HOLD_MS);
      known.units = c.units;
      continue;
    }
    // Switched on partway: the calls already over are not news.
    if (first && !c.going) { np.secureSeen.set(key, { until: 0 }); continue; }
    const at = c.start * 1000 + offset + lag;
    const sec = { key, tgid: c.tgid, name: c.name, units: c.units,
                  until: Math.max(at + SECURE_MIN_MS, endAt + SECURE_HOLD_MS) };
    np.secureSeen.set(key, sec);
    const i = np.pending.findIndex((p) => p.at > at);
    np.pending.splice(i < 0 ? np.pending.length : i, 0, { at, secure: sec });
  }
  for (const [key, sec] of np.secureSeen) {
    if (sec.until < Date.now() - 600000) np.secureSeen.delete(key);
  }
}

function secureShow(sec) {
  np.secure = sec;
  np.secureSince = Date.now();
  nowDraw();
}

function nowReset() {
  np.last = null;
  np.pending = [];
  np.shown = null;
  np.secure = null;
  np.secureSeen = null;
}

// Icecast's status, from the stream's own server: a neighbor on this network.
async function nowPoll() {
  let u;
  try { u = new URL(settings.op25_stream); } catch (e) { return; }
  try {
    const r = await fetch(u.origin + "/status-json.xsl", { cache: "no-store" });
    const st = (await r.json()).icestats;
    const src = Array.isArray(st.source) ? st.source : (st.source ? [st.source] : []);
    const m = src.find((x) => (x.listenurl || "").endsWith(u.pathname));
    if (m) nowTitle(m.title || "");
  } catch (e) {
    // The audio's own line says when the stream is down.
  }
}

// How far behind Icecast's live edge this display is hearing, in seconds.
// Icecast sends a new listener a burst at once (64 KB, some 16 s at
// 32 kbps), so playing starts that far back, and further by however long
// the player took to start or has stalled since: the burst, plus the time
// since connecting, less what has been played. The browser's own buffered
// range shows only the couple of seconds it has read ahead (2.3 s on the
// kiosk, against 16 s heard), which put the now-playing line 14 s ahead
// of the audio (2026-12-09). Until
// the burst is measured, that buffered range is all there is.
function listenLag() {
  if (feedMode() || audio.el.paused) return 0;      // the feed plays each call as it ends
  if (audio.burstS !== null && audio.startedAt) {
    return Math.max(0, audio.burstS + (Date.now() - audio.startedAt) / 1000 - audio.el.currentTime);
  }
  const b = audio.el.buffered;
  if (!b.length) return 0;
  return Math.max(0, b.end(b.length - 1) - audio.el.currentTime);
}

// The burst, measured: the stream opened a second time for a moment, as
// the player connects (Icecast allows any page to read it). What comes in
// the first BURST_WINDOW_MS after the first byte, less that long of
// real-time trickle, at the bitrate the MP3 frames give, is the burst in
// seconds of audio. The player's own connection gets the same burst. On
// the unit itself the burst comes at once; across the network it came in
// over 0.5-0.7 s (2026-12-09), so a 400 ms window counted 6 s of a 15.5 s
// burst, and a display elsewhere showed each call, and turned the station
// down for it, some 10 s early: as it was received, not as it played.
const BURST_WINDOW_MS = 1500;
async function measureBurst(started) {
  const ctl = new AbortController();
  const stop = setTimeout(() => ctl.abort(), 5000);
  try {
    const sep = settings.op25_stream.includes("?") ? "&" : "?";
    const r = await fetch(settings.op25_stream + sep + "burst=" + Date.now(), { cache: "no-store", signal: ctl.signal });
    const reader = r.body.getReader();
    let n = 0, first = 0;
    const head = [];
    while (!first || Date.now() - first < BURST_WINDOW_MS) {
      const { value, done } = await reader.read();
      if (done) break;
      if (!first) first = Date.now();
      n += value.length;
      if (head.length < 8192) head.push(...value.slice(0, 8192 - head.length));
    }
    const kbps = mp3Kbps(head);
    if (kbps && audio.startedAt === started) {
      audio.burstS = Math.max(0, n * 8 / (kbps * 1000) - (Date.now() - first) / 1000);
    }
  } catch (e) {
    // Left unmeasured: the buffered range stands in.
  } finally {
    clearTimeout(stop);
    ctl.abort();
  }
}

// The bitrate of an MP3 stream, in kbps, from the first two frame headers
// that follow each other; null when there are none.
function mp3Kbps(b) {
  const L3 = { 3: [0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320],
               2: [0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160] };
  const RATES = { 3: [44100, 48000, 32000], 2: [22050, 24000, 16000], 0: [11025, 12000, 8000] };
  const frame = (i) => {
    if (i + 4 > b.length || b[i] !== 0xff || (b[i + 1] & 0xe0) !== 0xe0) return null;
    const ver = (b[i + 1] >> 3) & 3, layer = (b[i + 1] >> 1) & 3;
    const bi = b[i + 2] >> 4, si = (b[i + 2] >> 2) & 3, pad = (b[i + 2] >> 1) & 1;
    if (ver === 1 || layer !== 1 || bi === 0 || bi === 15 || si === 3) return null;
    const kbps = L3[ver === 3 ? 3 : 2][bi];
    const len = Math.floor((ver === 3 ? 144 : 72) * kbps * 1000 / RATES[ver][si]) + pad;
    return { kbps, len };
  };
  for (let i = 0; i + 4 <= b.length; i++) {
    const f = frame(i);
    if (f && f.len > 4) {
      const g = frame(i + f.len);
      if (g && g.kbps === f.kbps) return f.kbps;
    }
  }
  return null;
}

function nowTitle(raw) {
  if (raw === np.last) return;
  np.last = raw;
  const lag = listenLag();
  if (lag < 0.3) { np.pending = np.pending.filter((p) => p.secure); nowShow(raw); return; }
  np.pending.push({ at: Date.now() + lag * 1000, raw });
}

// "[38601] Law Main 1  Brainerd  Baxter Police", or "[idle]" between calls.
function parseStreamTitle(raw) {
  const s = (raw || "").replace(/\+/g, " ").trim();
  if (!s || /^\[idle\]$/i.test(s)) return null;
  const m = s.match(/^\[([^\]]*)\]\s*(.*)$/);
  if (!m) return { tgid: "", tag: s };
  const tgid = /^\d+$/.test(m[1]) ? m[1] : "";
  return { tgid, tag: m[2].replace(/\s{2,}/g, " · ") || (tgid ? "Talkgroup " + tgid : "Unknown talkgroup") };
}

function nowShow(raw) {
  if (np.shown && !parseStreamTitle(raw)) np.ended = Date.now();
  np.shown = parseStreamTitle(raw);
  np.since = Date.now();
  nowDraw();
}

// The site OP25 is on, named in the now-playing line with each call: the
// tower's name from TowerWitch's site export (Jenkins), or the system and
// the site's numbers (Scott, 2026-12-12: the name belongs "in or near the
// scanner window"). With its system, numbers and county in the tooltip.
function nowSite() {
  const s = np.site;
  if (!s) return { name: "", about: "" };
  const name = s.name || [s.system, s.id].filter(Boolean).join(" ");
  const about = (s.system || "P25") + (s.id ? " site " + s.id : "") +
    (s.name ? ", " + s.name + (s.county ? " (" + s.county + " County)" : "") : "");
  return { name, about };
}

function nowDraw() {
  const bar = document.getElementById("nowplaying");
  if (bar.hidden) return;
  const q = (s) => bar.querySelector(s);
  const site = nowSite();
  const at = (text) => [site.name, text].filter(Boolean).join(" · ");
  bar.title = "What the P25 audio is playing now" + (site.about ? ", from " + site.about : "");
  const c = np.shown;
  const ev = c && c.tgid && picture ? picture.events.find((e) => e.key === "op25:tg-" + c.tgid) : null;
  const sec = !c && np.secure && Date.now() < np.secure.until ? np.secure : null;
  if (np.secure && !sec && !c) { np.ended = Math.max(np.ended, np.secure.until - SECURE_HOLD_MS); np.secure = null; }
  bar.classList.toggle("on", !!c);
  bar.classList.toggle("secure", !!sec);
  bar.style.setProperty("--np", (ev && ev.color) || "");
  bar.dataset.key = ev ? ev.key : "";
  if (sec) {
    const s = Math.round((Date.now() - np.secureSince) / 1000);
    q(".np-state").textContent = "Secure";
    q(".np-tag").textContent = sec.name + ": secure communications";
    q(".np-meta").textContent = at("TG " + sec.tgid + (sec.units && sec.units.length ? " · radio " + sec.units[sec.units.length - 1] : "")
      + " · " + (s >= 60 ? Math.floor(s / 60) + "m " : "") + (s % 60) + "s");
  } else if (c) {
    const s = Math.round((Date.now() - np.since) / 1000);
    q(".np-state").textContent = "On air";
    q(".np-tag").textContent = c.tag;
    q(".np-meta").textContent = at((c.tgid ? "TG " + c.tgid + " · " : "") + (s >= 60 ? Math.floor(s / 60) + "m " : "") + (s % 60) + "s"
      + (np.held ? " · held " + (np.held >= 60 ? Math.floor(np.held / 60) + "m " : "") + (np.held % 60) + "s" : ""));
  } else if (feed.on && feed.failing) {
    // The calls cannot be reached: said where the calls are shown, not hidden.
    q(".np-state").textContent = "Audio";
    q(".np-tag").textContent = "Not reaching the calls";
    q(".np-meta").textContent = feed.failing + "; asking again";
  } else {
    q(".np-state").textContent = "Audio";
    q(".np-tag").textContent = np.last === null && !np.ended ? "Listening…" : "Quiet";
    q(".np-meta").textContent = at(np.ended ? "last call " + new Date(np.ended).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "");
  }
}

function audioSay(text) {
  const say = document.getElementById("audio-say");
  if (say) say.textContent = text;
}
