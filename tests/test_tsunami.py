"""The tsunami warning centers' bulletins, and the siren that opens a
tsunami alert.

Scott, 2026-12-18, having learned that SITREP had only the USGS's flag on
an earthquake and whatever the Weather Service sent for a US coast: "add
a tsunami.gov source for the warning centers' bulletins | also add a
tsunami siren as part of the alert."

Proves, on the two centers' feeds as tsunami.gov sent them on 2026-12-18
(tests/data), each holding an Information Statement, and on hand-made
entries for the levels that day did not have:

- Each feed's entry is read: placed at its earthquake, named for its
  level, the place as the center wrote it (the Pacific center's capitals
  as a name), the magnitude, the note and the center in its summary, the
  bulletin's text as its link.
- An Information Statement is info. A Warning is extreme, an Advisory and
  a Threat message severe, a Watch moderate, from the entry's Category or
  from the bulletin's own name when the Category is less; a cancellation
  or a final bulletin is info whatever else it is called.
- An earthquake's next bulletin at the same level is the same event; a
  Watch raised to a Warning is a new one.
- An entry with no time or no place is passed over, and the rest kept.
- The Pacific center's message for other nations has no entry in the
  feed (2026-12-18, a magnitude 7.2 in the Kuril Islands: SITREP showed
  nothing of its Threat message). The feed names the message's text,
  which is fetched once and read: the day's real first message is a
  Tsunami Threat, severe, and its final one info.
- One switch, sources.tsunami, builds both feeds, https both, and off
  builds neither. The demo has a saved copy of each.
- The voice says the level and the place.

And in a real page on the demo, with the Monitor on (Scott, the same
day: "we should add the siren for tornado and earthquakes too"):

- What gets the tsunami's siren: a center's bulletin at Watch and up, and
  the Weather Service's or NOAA Weather Radio's Tsunami Warning, Advisory
  or Watch. An Information Statement, an earthquake and a flood warning
  do not.
- A Tornado Warning or Emergency gets the steady siren in the Local or
  Regional ring or at a followed place, and the two notes farther off; a
  watch never.
- An earthquake gets its own sound at magnitude 5 and up in those rings,
  and at 7 and up anywhere.
- Each such visit opens with its sound, once, not the two notes; the
  sound's length is allowed for, so the voice and the P25 calls wait
  until it is over. Any other alert's visit still opens with the notes.
- A civil order to act now (evacuate, shelter in place, civil danger and
  the like) gets two notes in turn, high and low, in those rings or at a
  followed place; a missing child, a 911 outage and a test do not.
- Each of the four is on unless switched off in Settings ([sirens]); one
  switched off gets the two notes.
- Each sound is made without an error.
- Scott, of the voice that follows: "Perhaps we should run that as an
  alert siren, then Ryan, then the siren once again?" On a unit with a
  voice the same sound closes the alert, just after the last word, and
  the P25 calls and the visit wait for all three; a unit with no voice
  sounds it once; an alert with the notes has nothing after its voice.
- A touch of the map ends the visit and stops the sirens.

The page's part fails, rather than skips, when no Chromium or Chrome is
on the machine.
"""

import json
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from _check import check, finish

import _browser
from sitrep import catalog, config, demo, voice
from sitrep.events import Store, pinned
from sitrep.sources import tsunami

ROOT = Path(__file__).resolve().parent.parent
DATA = Path(__file__).resolve().parent / "data"

# --- the feeds as sent ---
n = tsunami.parse((DATA / "tsunami_ntwc_2026-12-18.xml").read_bytes(), source="ntwc")
p = tsunami.parse((DATA / "tsunami_ptwc_2026-12-18.xml").read_bytes(), source="ptwc")
check("NTWC: its one entry read", len(n), 1)
e = n[0]
check("  an Information Statement, info, a tsunami from the US center",
      (e.title, e.severity, e.kind, e.source), ("Tsunami Information Statement", 0, "tsunami", "ntwc"))
check("  placed at its earthquake, and named as the center wrote it",
      (e.points, e.place), ([(51.9, 178.2)], "45 miles NW of Amchitka, Alaska"))
check("  the magnitude, the note and the center",
      e.summary, "preliminary magnitude 5.5 (Mwp); There is NO tsunami danger from this earthquake; "
                 "National Tsunami Warning Center")
check("  its time is the bulletin's, 2026-12-16 21:21:21 UTC", int(e.time), 1797456081)
check("  its link is the bulletin's text",
      e.url, "https://www.tsunami.gov/events/PAAQ/2026/12/16/tq5plq/1/WEAK53/WEAK53.txt")
check("  its id is the center's event and its level", e.id, "PAAQ-tq5plq-info")
check("PTWC: its entry read, the capitals as a name, no note where the center wrote none",
      [(x.id, x.title, x.severity, x.place, x.summary, x.points) for x in p],
      [("PHEB-26334002-info", "Tsunami Information Statement", 0, "Chiapas Mexico",
        "preliminary magnitude 6.8 (Mwp); Pacific Tsunami Warning Center", [(16.367, -93.758)])])

# --- the levels that day did not have ---
FEED = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom" xmlns:geo="http://www.w3.org/2003/01/geo/wgs84_pos#">
<id>urn:uuid:feed</id><title>%(name)s</title><updated>%(feed_time)s</updated>
%(entries)s
</feed>"""
ENTRY = """<entry><title>%(place)s</title><updated>%(time)s</updated>%(where)s
<summary type="xhtml"><div xmlns="http://www.w3.org/1999/xhtml"><strong>Category:</strong> %(category)s<br/>
<strong>Bulletin Issue Time: </strong> 2026.12.18 10:00:00 UTC <br/><strong>Preliminary Magnitude: </strong>8.1(Mwp)<br/>
<strong>Lat/Lon: </strong>55.000 / -158.000<br/><strong>Affected Region: </strong>%(place)s<br/>
<b>Note:</b> * A tsunami warning, advisory, or watch is in effect.<br/><strong>Definition: </strong>words
<a href="https://www.tsunami.gov/x">View bulletin</a></div></summary>
<id>urn:uuid:%(uuid)s</id>
<link rel="related" title="CapXML document" href="https://www.tsunami.gov/events/PAAQ/2026/12/18/%(event)s/%(number)s/WEAK51/PAAQCAP.xml" type="application/cap+xml" />
<link rel="alternate" title="Bulletin" href="https://www.tsunami.gov/events/PAAQ/2026/12/18/%(event)s/%(number)s/WEAK51/WEAK51.txt" type="application/xml" />
</entry>"""
WHERE = "<geo:lat>55.000</geo:lat><geo:long>-158.000</geo:long>"


def entry(**over):
    a = {"place": "75 miles S of Chignik, Alaska", "time": "2026-12-18T10:00:00Z", "where": WHERE,
         "category": "Information", "uuid": "e1", "event": "abc123", "number": "1"}
    a.update(over)
    return ENTRY % a


def feed(name, *entries, feed_time="2026-12-18T10:00:00Z"):
    return (FEED % {"name": name, "feed_time": feed_time, "entries": "\n".join(entries)}).encode()


def read(name, **over):
    got = tsunami.parse(feed(name, entry(**over)))
    return [(x.title, x.severity) for x in got]


check("a Warning is extreme", read("Tsunami Warning Number 1", category="Warning"), [("Tsunami Warning", 4)])
check("an Advisory is severe", read("Tsunami Advisory Number 2", category="Advisory"), [("Tsunami Advisory", 3)])
check("a Watch is moderate", read("Tsunami Watch Number 1", category="Watch"), [("Tsunami Watch", 2)])
check("the Pacific center's Threat message is severe, by the bulletin's name when its category is less",
      read("        TSUNAMI THREAT MESSAGE NUMBER   1        ", category="Information"), [("Tsunami Threat", 3)])
check("the category alone is enough", read("", category="Warning"), [("Tsunami Warning", 4)])
check("the higher of the two stands", read("Tsunami Warning Number 3", category="Watch"), [("Tsunami Warning", 4)])
check("a cancellation is info, whatever else it is called",
      (read("Tsunami Warning Cancellation", category="Warning"), read("Tsunami Advisory Number 4", category="Cancellation"),
       read("FINAL TSUNAMI THREAT MESSAGE", category="Information")),
      ([("Tsunami bulletin canceled", 0)],) * 3)
check("the definition's words (\"a tsunami warning, advisory, or watch\") and the note's raise nothing",
      read("Tsunami Information Statement Number 1"), [("Tsunami Information Statement", 0)])
check("a category nobody has seen is info, not a guess", read("", category="Seismic"), [("Tsunami Information Statement", 0)])

one = tsunami.parse(feed("Tsunami Watch Number 1", entry(category="Watch")))[0]
two = tsunami.parse(feed("Tsunami Watch Number 2", entry(category="Watch", number="2", uuid="e2",
                                                         time="2026-12-18T11:00:00Z"),
                         feed_time="2026-12-18T11:00:00Z"))[0]
up = tsunami.parse(feed("Tsunami Warning Number 3", entry(category="Warning", number="3", uuid="e3")))[0]
check("an earthquake's next bulletin at the same level is the same event, with the later time",
      (one.id, two.id, two.time - one.time), ("PAAQ-abc123-watch", "PAAQ-abc123-watch", 3600.0))
check("  a Watch raised to a Warning is a new one", up.id, "PAAQ-abc123-warning")

old = entry(event="old999", uuid="e0", time="2026-12-17T02:00:00Z", category="Information", place="OLD  PLACE")
both = tsunami.parse(feed("Tsunami Warning Number 1", entry(category="Warning"), old))
check("the bulletin's name is for the feed's newest entry only: an older earthquake beside it keeps its own level",
      [(x.id, x.severity, x.place) for x in both],
      [("PAAQ-abc123-warning", 4, "75 miles S of Chignik, Alaska"), ("PAAQ-old999-info", 0, "Old Place")])
bad = tsunami.parse(feed("Tsunami Warning Number 1", entry(where="", uuid="b1"), entry(time="soon", uuid="b2"),
                         entry(where="<geo:lat>north</geo:lat><geo:long>-158</geo:long>", uuid="b3"),
                         entry(category="Warning", uuid="good")))
check("an entry with no place, no time or a place that is not numbers is passed over, the rest kept",
      [(x.title, x.severity) for x in bad], [("Tsunami Warning", 4)])
check("a feed with no entry is none", tsunami.parse(feed("Tsunami Information Statement")), [])

# --- the Pacific center's message with no entry: 2026-12-18's, for the Kuril Islands ---
bare = (DATA / "tsunami_ptwc_2026-12-18_message2.xml").read_bytes()
TEXT = "https://www.tsunami.gov/events/PHEB/2026/12/18/26352001/2/WEPA40/WEPA40.txt"
check("a feed with no entry names its message's text", tsunami.bulletin_url(bare), TEXT)
check("  one with an entry needs none", tsunami.bulletin_url((DATA / "tsunami_ptwc_2026-12-18.xml").read_bytes()), None)
check("  read alone it is nothing, as it was on the day", tsunami.parse(bare, source="ptwc"), [])
msg1 = (DATA / "tsunami_ptwc_2026-12-18_WEPA40_1.txt").read_bytes()
msg2 = (DATA / "tsunami_ptwc_2026-12-18_WEPA40_2.txt").read_bytes()
th = tsunami.parse(bare + tsunami.MARK + msg1, source="ptwc")
check("with the first message's text: a Tsunami Threat, severe, at the earthquake, with what is forecast",
      [(x.id, x.title, x.severity, x.place, x.points, x.summary, x.url) for x in th],
      [("PHEB-26352001-threat", "Tsunami Threat", 3, "Kuril Islands", [(43.8, 147.7)],
        "preliminary magnitude 7.2; Based on the preliminary earthquake parameters, hazardous tsunami waves are "
        "possible for coasts located within 300 km of the earthquake epicenter; Pacific Tsunami Warning Center", TEXT)])
fin = tsunami.parse(bare + tsunami.MARK + msg2, source="ptwc")
check("  with the final message's: info, and it says the threat has passed",
      [(x.id, x.title, x.severity, x.summary) for x in fin],
      [("PHEB-26352001-info", "Tsunami bulletin canceled", 0,
        "preliminary magnitude 7.2; Based on all available data, the tsunami threat from this earthquake has now "
        "passed; Pacific Tsunami Warning Center")])
check("  south and west are below and left of zero",
      tsunami.parse(bare + tsunami.MARK + msg1.replace(b"43.8 NORTH  147.7 EAST", b"15.5 SOUTH  172.1 WEST"),
                    source="ptwc")[0].points, [(-15.5, -172.1)])
check("  a text that says no place is passed over", tsunami.parse(bare + tsunami.MARK + b"TSUNAMI MESSAGE", source="ptwc"), [])
asked = []


def fake(url, headers=None, **kw):
    asked.append(url)
    return msg1 if url.endswith(".txt") else bare if "PHEB" in url else (DATA / "tsunami_ntwc_2026-12-18_kuril.xml").read_bytes()


get = tsunami.with_bulletin(fake)
got3 = [tsunami.parse(get(tsunami.URLS["ptwc"]), source="ptwc") for _ in range(3)]
check("the source fetches the text with the feed, once for a message however often the feed is asked",
      ([x[0].title for x in got3], asked), (["Tsunami Threat"] * 3, [tsunami.URLS["ptwc"], TEXT] + [tsunami.URLS["ptwc"]] * 2))
del asked[:]
us = tsunami.parse(get(tsunami.URLS["ntwc"]), source="ntwc")
check("  and nothing more for a feed with an entry: the US center's statement for the same earthquake",
      ([(x.title, x.severity, x.place) for x in us], asked),
      ([("Tsunami Information Statement", 0, "near the Kuril Islands, Russia")], [tsunami.URLS["ntwc"]]))

# --- on the page's list and under the map ---
store = Store(station=(57.0, -158.0), local_km=400)
store.replace("ntwc", [up], up.time)
snap = store.snapshot(up.time)
check("a warning near the station is a hazard kept in sight", [(x["kind"], x["tier"], pinned(x)) for x in snap],
      [("tsunami", "local", True)])

# --- the catalog and the demo ---
cfg = config.load(None)
clock = demo.Clock()
st = Store(station=demo.STATION)
srcs = [s for s in catalog.build(cfg, st, getter=demo.getter, clock=clock) if s.name in tsunami.URLS]
check("one switch builds both centers' feeds, on unless turned off",
      [(s.name, s.label, s.url) for s in srcs],
      [("ntwc", "Tsunami US", "https://www.tsunami.gov/events/xml/PAAQAtom.xml"),
       ("ptwc", "Tsunami Pacific", "https://www.tsunami.gov/events/xml/PHEBAtom.xml")])
check("  the demo has a saved copy of each, read and current on its day",
      ([s.poll() for s in srcs], sorted((x["source"], x["title"], x["place"]) for x in st.snapshot(clock()))),
      ([True, True], [("ntwc", "Tsunami Information Statement", "45 miles NW of Amchitka, Alaska"),
                      ("ptwc", "Tsunami Information Statement", "Chiapas Mexico")]))
cfg["sources"]["tsunami"]["enabled"] = False
check("  off builds neither",
      [s.name for s in catalog.build(cfg, Store(), getter=demo.getter, clock=clock) if s.name in tsunami.URLS], [])
check("a feed of the operator's own cannot take a center's name", ("ntwc" in catalog.BUILTIN, "ptwc" in catalog.BUILTIN),
      (True, True))

# --- the voice ---
check("the voice says the level and the place",
      voice.spoken({"title": up.title, "place": up.place, "source": "ntwc", "kind": "tsunami"}),
      "Tsunami Warning. 75 miles south of Chignik, Alaska")

# --- the siren, in a real page ---
TMP = Path(tempfile.mkdtemp(prefix="sitrep-tsunami-test-"))
conf = TMP / "sitrep.toml"
conf.write_text("")
port = _browser._free_port()
proc = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo=web", "--demo-town", "Des Moines, IA",
                         "--port", str(port), "--config", str(conf)], cwd=str(ROOT),
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
base = "http://127.0.0.1:%d/" % port
for _ in range(100):
    try:
        urllib.request.urlopen(base + "api/events", timeout=1).read()
        break
    except OSError:
        time.sleep(0.2)

SIREN = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 100));
  const until = async (f, ms) => { const t = Date.now() + (ms || 15000); while (!f() && Date.now() < t) await nap(); return !!f(); };
  const extra = [];
  let wav = null;               // the unit's voice, when the test gives it one: two seconds of quiet
  const quiet = () => {
    const rate = 8000, n = rate * 2, b = new ArrayBuffer(44 + n * 2), d = new DataView(b);
    const put = (at, text) => { for (let i = 0; i < text.length; i++) d.setUint8(at + i, text.charCodeAt(i)); };
    put(0, "RIFF"); d.setUint32(4, 36 + n * 2, true); put(8, "WAVEfmt "); d.setUint32(16, 16, true);
    d.setUint16(20, 1, true); d.setUint16(22, 1, true); d.setUint32(24, rate, true); d.setUint32(28, rate * 2, true);
    d.setUint16(32, 2, true); d.setUint16(34, 16, true); put(36, "data"); d.setUint32(40, n * 2, true);
    return b;
  };
  const realFetch = window.fetch;
  window.fetch = async (u, o) => {
    const r = await realFetch(u, o);
    if (String(u).includes("api/say") && wav) return new Response(wav.slice(0), { status: 200, headers: { "Content-Type": "audio/wav" } });
    if (!String(u).includes("api/events") || !extra.length) return r;
    const j = await r.json();
    j.events = extra.concat(j.events);
    return new Response(JSON.stringify(j), { status: 200, headers: { "Content-Type": "application/json" } });
  };
  const out = {};
  setTimeout(() => { out.unfinished = true; resolve(JSON.stringify(out)); }, 50000);
  await until(() => picture && stationMarker && monitor.seen && settings, 30000);
  const t = (o) => tsunamiAlert(Object.assign({ source: "ntwc", kind: "tsunami", severity: 4, title: "Tsunami Warning" }, o));
  out.gets = [t({}), t({ severity: 3, title: "Tsunami Advisory" }), t({ severity: 3, title: "Tsunami Threat", source: "ptwc" }),
              t({ severity: 2, title: "Tsunami Watch" }),
              t({ source: "nws", kind: "weather", title: "Tsunami Warning" }),
              t({ source: "nws", kind: "weather", severity: 2, title: "Tsunami Advisory" }),
              t({ source: "songbird", kind: "alert", title: "Tsunami Watch" })];
  out.not = [t({ severity: 0, title: "Tsunami Information Statement" }), t({ severity: 0, title: "Tsunami bulletin canceled" }),
             t({ source: "usgs", kind: "quake", title: "M 8.1 - 75 km S of Chignik, Alaska" }),
             t({ source: "nws", kind: "weather", title: "Flood Warning" }),
             t({ source: "kx7", kind: "news", severity: 3, title: "Tsunami warning lifted for the coast" }),
             tsunamiAlert(null)];
  out.info = monitorCounts({ source: "ntwc", kind: "tsunami", severity: 0, lat: 1, lon: 2, tier: "global", near: [] });

  // Which sound: the rings and the levels.
  const snd = (o) => alertSound(Object.assign({ source: "nws", kind: "weather", severity: 4, tier: "local", near: [],
                                               title: "Tornado Warning" }, o));
  const here = [{ place: "Lake cabin", distance_km: 30, compass: "N" }];
  out.tornado = [snd({}), snd({ tier: "regional" }), snd({ tier: "national" }), snd({ tier: "global" }),
                 snd({ tier: "global", near: here }), snd({ source: "songbird", kind: "alert" }),
                 snd({ title: "Tornado Emergency" }), snd({ title: "Tornado Watch" }),
                 snd({ title: "Severe Thunderstorm Warning" }),
                 snd({ source: "kx7", kind: "news", title: "Tornado warning issued for the county" })];
  const qk = (o) => alertSound(Object.assign({ source: "usgs", kind: "quake", severity: 2, tier: "regional", near: [],
                                              title: "M 5.2 - somewhere" }, o));
  out.quakes = [qk({}), qk({ tier: "local" }), qk({ severity: 1 }), qk({ tier: "national" }), qk({ tier: "global", severity: 3 }),
                qk({ tier: "global", severity: 4 }), qk({ tier: "global", near: here }), qk({ source: "gdacs", kind: "disaster", severity: 4 })];
  // A civil order to act now, nearby (Scott, 2026-12-18: "add a tone for civil \"act now\" orders").
  const cv = (title, o) => alertSound(Object.assign({ source: "nws", kind: "weather", severity: 4, tier: "local", near: [], title }, o));
  out.civil = ["Evacuation Immediate", "Shelter In Place Warning", "Civil Danger Warning", "Civil Emergency Message",
               "Law Enforcement Warning", "Hazardous Materials Warning", "Nuclear Power Plant Warning",
               "Radiological Hazard Warning", "Fire Warning", "Emergency Action Notification"].map((t) => cv(t));
  out.civilWhere = [cv("Evacuation Immediate", { tier: "regional" }), cv("Evacuation Immediate", { source: "songbird", kind: "alert" }),
                    cv("Evacuation Immediate", { tier: "global", near: here }),
                    cv("Evacuation Immediate", { tier: "national" }), cv("Evacuation Immediate", { tier: "global" }),
                    cv("Evacuation ordered as fire warning issued", { source: "kx7", kind: "news" })];
  out.civilNot = ["Child Abduction Emergency", "911 Telephone Outage", "Blue Alert", "Local Area Emergency",
                  "Red Flag Warning", "Fire Weather Watch", "Required Weekly Test", "Flash Flood Warning",
                  "Administrative Message"].map((t) => cv(t));
  out.first = snd({ title: "Tsunami Warning", tier: "global" });
  // Each switched off in Settings gets the notes; the others keep their own.
  out.onAtStart = settings.sirens;
  const all = () => [snd({ title: "Tsunami Warning" }), snd({}), qk({}), cv("Shelter In Place Warning")];
  out.switched = [];
  for (const off of ["tsunami", "tornado", "quake", "civil"]) {
    settings.sirens = { tsunami: true, tornado: true, quake: true, civil: true, [off]: false };
    out.switched.push(all());
  }
  settings.sirens = { tsunami: true, tornado: true, quake: true, civil: true };

  monitor.visitMs = 1500;
  monitor.wxMs = 300;          // a weather alert's maps, quickly
  const made = [];
  for (const k of Object.keys(SOUNDS)) {
    const real = SOUNDS[k];
    SOUNDS[k] = (ctx, t0, dest) => { let err = ""; try { real(ctx, t0, dest); } catch (e) { err = String(e); } made.push([k, Math.round((t0 - ctx.currentTime) * 100) / 100, err, t0]); };
  }
  const like = picture.events.find(e => e.source === "nws" && e.lat !== null);
  let n = 0;
  const visit = async (over) => {
    const ev = Object.assign({}, like, { key: "t:" + (++n), kind: "weather", severity: 4, tier: "global", mark: null, new: true,
      pinned: false, near: [], counties: [], shape: [], figure: null, icon: "", time: picture.time, first_seen: picture.time,
      lat: 55, lon: -158 }, over);
    extra.length = 0;
    extra.push(ev);
    const c0 = monitor.chimes, s0 = monitor.sirens, m0 = made.length, k0 = monitor.closes;
    monitor.sounded = null;
    poll();
    await until(() => monitor.seen.has(ev.key));
    await until(() => monitor.visiting === ev.key, 8000);
    await until(() => monitor.sirens > s0 || monitor.chimes > c0, 12000);
    if (wav) await until(() => monitor.voice && monitor.voice.src, 5000);
    const got = { visiting: monitor.visiting === ev.key, sirens: monitor.sirens - s0, chimes: monitor.chimes - c0,
                  sounded: monitor.sounded, made: made.slice(m0), lead: leadS(ev.key), need: alertLengthMs(null),
                  heldFor: Math.round((seqUntil - Date.now()) / 1000), closes: monitor.closes - k0,
                  playing: monitor.sounds.length, voiceS: monitor.voice && monitor.voice.buf ? monitor.voice.buf.duration : null,
                  need: alertLengthMs(monitor.voice) };
    if (over.touch) {
      document.getElementById("map").dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
      await nap(200);
      got.touched = [monitor.visiting, monitor.sounds.length];
    }
    await until(() => monitor.visiting !== ev.key, 25000);
    got.ended = monitor.visiting !== ev.key;
    return got;
  };
  if ("__PART__" === "try") {
  // Settings' Try: the sound once on this display, Monitor off and the siren switched off.
  monitor.on = false;
  settings.sirens = { tsunami: false, tornado: false, quake: false, civil: false };
  const made = [];
  for (const k of Object.keys(SOUNDS)) { const f = SOUNDS[k]; SOUNDS[k] = (ctx, t0, dest) => { made.push(k); f(ctx, t0, dest); }; }
  document.getElementById("open-setup").click();
  await until(() => document.getElementById("setup").open);
  const b = (k) => document.querySelector('.siren-try[data-kind="' + k + '"]');
  const says = () => ["tsunami", "tornado", "quake", "civil"].map((k) => b(k).textContent);
  const tried = { buttons: says() };
  b("tornado").click(); await nap(200);
  tried.one = [made.slice(), says(), SIREN_TRY.kind];
  b("quake").click(); await nap(200);
  tried.next = [made.slice(), says(), SIREN_TRY.kind];
  b("quake").click(); await nap(200);
  tried.stopped = [made.slice(), says(), SIREN_TRY.kind];
  b("quake").click(); await nap(200);
  await until(() => !SIREN_TRY.kind, 6000);
  tried.ran = [says(), SIREN_TRY.kind];
  b("tsunami").click(); await nap(200);
  closeSetup(); await nap(100);
  document.getElementById("open-setup").click();
  await until(() => document.getElementById("setup").open);
  b("civil").click(); await nap(200);
  tried.civil = [made.slice(-1), says(), SIREN_TRY.kind];
  closeSetup(); await nap(100);
  tried.closed = [says(), SIREN_TRY.kind, SIREN_TRY.out];
  tried.kept = [settings.sirens, monitor.on];
  out.tried = tried;
  resolve(JSON.stringify(out));
  return;
  }
  if ("__PART__" === "voice") {
  // A unit with a voice: siren, voice, siren. And a touch stops them.
  settings.voice = true;
  wav = quiet();
  out.spoken = await visit({ source: "ntwc", kind: "tsunami", title: "Tsunami Warning", place: "75 miles S of Chignik, Alaska", lat: 56, lon: -157 });
  out.spokenFlood = await visit({ title: "Flash Flood Warning", place: "Somewhere, TX", lat: 33.1, lon: -103.2 });
  out.hand = await visit({ title: "Tornado Warning", place: "Polk, IA", tier: "local", lat: 30.4, lon: -100.6, touch: true });
  } else {
  out.warning = await visit({ source: "ntwc", kind: "tsunami", title: "Tsunami Warning", place: "75 miles S of Chignik, Alaska" });
  out.twister = await visit({ title: "Tornado Warning", place: "Polk, IA", tier: "local", lat: 30.1, lon: -100.2 });
  out.far = await visit({ title: "Tornado Warning", place: "Somewhere, TX", tier: "national", lat: 31.1, lon: -101.2 });
  out.quake = await visit({ source: "usgs", kind: "quake", title: "M 7.4 - 75 km S of Chignik, Alaska", lat: 54.5, lon: -158.5 });
  out.flood = await visit({ title: "Flash Flood Warning", place: "Somewhere, TX", lat: 32.1, lon: -102.2 });
  }
  out.constants = [SOUND_S, SIREN.gapS, VOICE.afterTone, SIREN.againS, VOICE.roomS];
  resolve(JSON.stringify(out));
})
"""
try:
    got = json.loads(_browser.evaluate(base + "?far=on&monitor=on", SIREN.replace("__PART__", "plain"), gesture=True) or "{}")
    # A page of its own for the unit with a voice: the visits are long.
    voiced = json.loads(_browser.evaluate(base + "?far=on&monitor=on", SIREN.replace("__PART__", "voice"), gesture=True) or "{}")
    tried = json.loads(_browser.evaluate(base + "?far=on", SIREN.replace("__PART__", "try"), gesture=True) or "{}").get("tried") or {}
finally:
    proc.terminate()
    proc.wait(timeout=10)
T, F = True, False
check("the page's script ran to its end, both times", (got.get("unfinished"), voiced.get("unfinished")), (None, None))
check("what gets the siren: a center's Warning, Advisory, Threat and Watch; the Weather Service's and NOAA Weather "
      "Radio's Tsunami Warning, Advisory and Watch", got.get("gets"), [T] * 7)
check("  not an Information Statement, a cancellation, an earthquake, a flood warning, or a headline with the word",
      got.get("not"), [F] * 6)
check("  and the Monitor does not visit an Information Statement at all", got.get("info"), F)
N = None
check("a tornado: the siren for a Tornado Warning or Emergency in the Local or Regional ring or at a followed place, "
      "the Weather Service's or NOAA Weather Radio's; not one farther off, a watch, a thunderstorm or a headline",
      got.get("tornado"), ["tornado", "tornado", N, N, "tornado", "tornado", "tornado", N, N, N])
check("an earthquake: its sound at magnitude 5 and up in the Local or Regional ring or at a followed place, and at 7 "
      "and up anywhere; not a magnitude 4 nearby, a 5 or a 6 far off, or another source's",
      got.get("quakes"), ["quake", "quake", N, N, N, "quake", "quake", N])
check("a tsunami warning for a coast is a tsunami's sound whatever else", got.get("first"), "tsunami")
check("a civil order to act now, nearby: its own tone for each the Weather Service relays",
      got.get("civil"), ["civil"] * 10)
check("  in the Local or Regional ring, from NOAA Weather Radio too, and at a followed place; not farther off, "
      "and not a headline with the words", got.get("civilWhere"), ["civil", "civil", "civil", N, N, N])
check("  not a missing child, a 911 outage, a Blue Alert, a Local Area Emergency, a Red Flag Warning, a test or a flood",
      got.get("civilNot"), [N] * 9)
check("all four are on unless switched off (Scott: \"turn the sirens off, rather than on\")",
      got.get("onAtStart"), {"tsunami": True, "tornado": True, "quake": True, "civil": True})
check("  one switched off in Settings gets the two notes, and the others keep their own",
      got.get("switched"), [[N, "tornado", "quake", "civil"], ["tsunami", N, "quake", "civil"],
                            ["tsunami", "tornado", N, "civil"], ["tsunami", "tornado", "quake", N]])
lengths, gap, tone, again, room = got.get("constants") or [{}, 0, 0, 0, 0]


def opened(name, kind, label):
    v = got.get(name) or {}
    s_len = lengths.get(kind, 0)
    check(label, (v.get("visiting"), v.get("sirens"), v.get("chimes"), v.get("sounded")), (T, 1, 0, kind))
    check("  once only on a unit with no voice", (v.get("closes"), v.get("playing")), (0, 1))
    check("  made without an error, starting at once", [(x[0], x[1] <= 0.1, x[2]) for x in v.get("made") or []],
          [(kind, T, "")])
    check("  the voice waits until it is over: %.1f s and a breath, where the notes take %.2f" % (s_len, tone),
          (v.get("lead"), s_len >= 3, v.get("need", 0) >= (s_len + gap) * 1000), (round(s_len + gap, 6), T, T))
    check("  and the P25 calls are held that long (%s s to go just after it began)" % v.get("heldFor"),
          2 <= (v.get("heldFor") or 0) <= 30, T)
    check("  the visit ends in its own time", v.get("ended"), T)


opened("warning", "tsunami", "a tsunami warning's visit opens with its siren, once, and not the two notes")
opened("twister", "tornado", "a tornado warning near the station opens with the steady siren")
opened("quake", "quake", "a magnitude 7 anywhere opens with the earthquake's sound")
for name, what in (("far", "a tornado warning in the National ring"), ("flood", "a flash flood warning")):
    v = got.get(name) or {}
    check("%s still opens with the two notes, and no siren" % what,
          (v.get("visiting"), v.get("sirens"), v.get("chimes"), v.get("sounded"), v.get("lead"), v.get("made")),
          (T, 0, 1, N, tone, []))
sp = voiced.get("spoken") or {}
dur = sp.get("voiceS") or 0
check("on a unit with a voice: the siren, the voice, and the siren once again",
      (sp.get("sirens"), sp.get("chimes"), sp.get("closes"), [x[0] for x in sp.get("made") or []], sp.get("playing")),
      (1, 0, 1, ["tsunami", "tsunami"], 2))
starts = sorted(x[3] for x in sp.get("made") or []) + [0, 0]
check("  the second %.1f s after the voice's last word (it began %.2f s after the first; the voice is %.1f s)"
      % (again, starts[1] - starts[0], dur),
      abs((starts[1] - starts[0]) - (lengths.get("tsunami", 0) + gap + dur + again)) < 0.6, T)
check("  and the P25 calls and the visit wait for all of it",
      sp.get("need", 0) >= (lengths.get("tsunami", 0) * 2 + gap + dur + again) * 1000, T)
fl = voiced.get("spokenFlood") or {}
check("  any other alert is the notes and the voice, with no siren after",
      (fl.get("chimes"), fl.get("sirens"), fl.get("closes"), fl.get("made")), (1, 0, 0, []))
hd = voiced.get("hand") or {}
check("a touch of the map ends the visit and stops the sirens, the one sounding and the one to come",
      (hd.get("playing"), hd.get("touched")), (2, [N, 0]))
# --- Settings' Try beside each siren (Scott, 2026-12-18) ---
TRY3 = ["Try", "Try", "Try", "Try"]
check("Settings has a Try beside each of the four sirens", tried.get("buttons"), TRY3)
check("  Try plays that siren and no other, with the Monitor off and the siren switched off, and reads Stop",
      tried.get("one"), [["tornado"], ["Try", "Stop", "Try", "Try"], "tornado"])
check("  another Try stops the one before and plays its own",
      tried.get("next"), [["tornado", "quake"], ["Try", "Try", "Stop", "Try"], "quake"])
check("  Stop stops it and plays nothing", tried.get("stopped"), [["tornado", "quake"], TRY3, None])
check("  left alone it runs out and the button reads Try again", tried.get("ran"), [TRY3, None])
check("  closing Settings stops it", tried.get("closed"), [TRY3, None, None])
check("  and trying changes no switch", tried.get("kept"),
      [{"tsunami": False, "tornado": False, "quake": False, "civil": False}, False])
check("  the civil tone's Try plays the civil tone", tried.get("civil"), [["civil"], ["Try", "Try", "Try", "Stop"], "civil"])
finish()
