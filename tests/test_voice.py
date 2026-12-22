"""The monitor's voice: each alert it shows, its type and place, read aloud.

Scott, 2026-12-10: "have the alert type and location name read by the
system voice. Is it possible to add a bit of reverb to her voice?"

Proves:

- What is said: the title, then the place, written out for the ear. An
  earthquake is its magnitude and "earthquake", then where; a state's two
  letters are its name; compass points and kilometers are words; a list
  of forecast zones is its first three and how many more; a place already
  in the title is not said twice; and nothing runs past MAX_CHARS.
- Piper is run as a program on this unit with the text on its standard
  input (a stand-in Piper here), and its WAV comes back; a Piper that
  fails gives its reason, logged once, not once a visit. A clip is made
  once and kept, so the displays showing one alert make it once, and at
  most CACHE_CLIPS are kept. A Piper or a model that is not there says so.
- The alerts can have a voice model of their own (Scott, 2026-12-16: a
  male announcer for the alerts, so they are told from the P25
  announcements by ear): an alert is read in it and the P25 audio's
  opening line in the other, a clip is kept by its voice, and a model
  that is not there says so and leaves the alerts in the other.
- /api/say?key= answers with the clip for that event, as audio/wav; with
  no voice set up, or no such event, a 404 with the reason. /api/settings
  says whether there is one.
- In a real browser on the demo, with the stand-in Piper: a visit asks
  for its alert's voice as it starts; the tone waits for it, so the two
  come together; it plays after the tone, turns the station down for as
  long as it speaks, and stops when the visit is touched.

It fails, rather than skips, when no Chromium or Chrome is on the machine.
"""

import json
import logging
import os
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from _check import check, finish

import _browser
from sitrep import voice

ROOT = Path(__file__).resolve().parent.parent
TMP = Path(tempfile.mkdtemp(prefix="sitrep-voice-test-"))

# -- what is said --
say = voice.spoken
check("an NWS alert: its type, then its counties, the state's letters said as its name",
      say({"title": "Flood Warning", "place": "Attala, MS; Holmes, MS"}),
      "Flood Warning. Attala, Mississippi; Holmes, Mississippi")
check("  a long list of zones: the first three, and how many more",
      say({"title": "Wind Advisory", "place": "A; B; C; D; E"}), "Wind Advisory. A; B; C; and 2 more areas")
check("  and one more is one more area", say({"title": "Wind Advisory", "place": "A; B; C; D"}),
      "Wind Advisory. A; B; C; and 1 more area")
check("  slashes are pauses", say({"title": "Wind Advisory", "place": "Shoreline / Lynnwood / South Everett Area"}),
      "Wind Advisory. Shoreline, Lynnwood, South Everett Area")
# Scott, 2026-12-17: an alert that names no state is understood by those in
# its area; for anyone less sure of the map, the voice says the state, from
# the alert's own county codes. Every alert, the unit's own state too; one
# that names its state is left alone, its abbreviation said as the name.
check("an alert that names counties and no state: the state is said after them",
      say({"title": "Frost Advisory", "place": "Marion; Baxter; Fulton; Sharp; Randolph", "states": ["AR"],
           "source": "nws"}),
      "Frost Advisory. Marion; Baxter; Fulton; and 2 more areas, in Arkansas")
check("  across a border: both states", say({"title": "Frost Advisory", "place": "Benton; Carroll; Washington; Nowata",
                                           "states": ["AR", "OK"], "source": "nws"}),
      "Frost Advisory. Benton; Carroll; Washington; and 1 more area, in Arkansas and Oklahoma")
check("  three states, and past three how many more",
      [say({"title": "Frost Advisory", "place": "A; B", "states": st, "source": "nws"})
       for st in (["IA", "IL", "MO"], ["IA", "IL", "MO", "WI", "MN"])],
      ["Frost Advisory. A; B, in Iowa, Illinois and Missouri",
       "Frost Advisory. A; B, in Iowa, Illinois, Missouri and 2 more states"])
check("  a county named for another state does not count as naming this one (Washington, in Arkansas)",
      say({"title": "Freeze Warning", "place": "Washington; Madison", "states": ["AR"], "source": "nws"}),
      "Freeze Warning. Washington; Madison, in Arkansas")
check("  one that names its state already is left as it is, by abbreviation or by name",
      [say({"title": "Flood Warning", "place": "Keokuk, IA", "states": ["IA"], "source": "nws"}),
       say({"title": "Wind Advisory", "place": "Foothills of the Northern Blue Mountains of Oregon", "states": ["OR"],
            "source": "nws"})],
      ["Flood Warning. Keokuk, Iowa", "Wind Advisory. Foothills of the Northern Blue Mountains of Oregon"])
check("  named only in an area nobody hears (past the first three): said",
      say({"title": "Special Weather Statement", "place": "Dalton Highway Summits; Delta Junction; Deltana; "
           "Eastern Alaska Range", "states": ["AK"], "source": "nws"}),
      "Special Weather Statement. Dalton Highway Summits; Delta Junction; Deltana; and 1 more area, in Alaska")
check("  one state named and one not: only the one not",
      say({"title": "Flood Watch", "place": "Fulton, AR; Ozark", "states": ["AR", "MO"], "source": "nws"}),
      "Flood Watch. Fulton, Arkansas; Ozark, in Missouri")
check("  an alert with no place at all: the state alone",
      say({"title": "Tornado Warning", "place": "", "states": ["MN"], "source": "nws"}), "Tornado Warning. In Minnesota")
check("  a marine zone, in no state, gets none added; its own abbreviation is said as the name",
      [say({"title": "Small Craft Advisory", "place": "Waters from Cape Mendocino to Pt. Arena CA out 10 nm",
            "states": [], "source": "nws"}),
       say({"title": "Gale Warning", "place": "Saxon Harbor WI to Grand Portage MN beyond 5NM", "source": "nws"})],
      ["Small Craft Advisory. Waters from Cape Mendocino to Pt. Arena California out 10 nautical miles",
       "Gale Warning. Saxon Harbor Wisconsin to Grand Portage Minnesota beyond 5 nautical miles"])
check("  a compass point before a name is still a compass point, and the state still said",
      say({"title": "Winter Storm Warning", "place": "NE Kenai Peninsula", "states": ["AK"], "source": "nws"}),
      "Winter Storm Warning. northeast Kenai Peninsula, in Alaska")
check("  what is not a weather alert is left alone: a talk group's MN is not spelled out",
      say({"title": "Sheriff Main: 1 call in 30 min", "place": "MN DOT yard", "source": "op25"}),
      "Sheriff Main: 1 call in 30 min. MN DOT yard")
long_place = "; ".join(["A zone with a very long name that goes on and on and on for as long as a zone's name can"] * 3)
said = say({"title": "Winter Weather Advisory", "place": long_place, "states": ["MN"], "source": "nws"})
check("  a line cut for length still ends with its state", (said.endswith(", in Minnesota"), len(said) <= voice.MAX_CHARS),
      (True, True))
from sitrep import geo  # noqa: E402
from sitrep.sources import nws  # noqa: E402
check("the states come from the alert's county codes: each once, in order, a whole-state code too, none for a marine zone",
      [geo.same_states(c) for c in (["005089", "005005", "040105"], ["027000"], ["057450"], None, ["abc"])],
      [["AR", "OK"], ["MN"], [], [], []])
# Found on RedwoodFalls, 2026-12-17: two land alerts of 507 (a Rip Current
# Statement, a Fire Weather Watch) came with zone codes and no SAME codes.
check("  with no county codes, the states come from the zone codes; a marine zone's letters are no state's",
      [geo.same_states(None, z) for z in (["MNZ001", "NDZ008"], ["FLZ141"], ["PZZ455", "ANZ150", "LSZ140", "GMZ555"],
                                          ["ARC005"], ["XXZ001", "MN", "MNX001"])],
      [["MN", "ND"], ["FL"], [], ["AR"], []])
check("  and add to the county codes' states, each still once",
      geo.same_states(["027015"], ["MNZ001", "WIZ001"]), ["MN", "WI"])
zoned = json.dumps({"features": [{"properties": {
    "id": "z1", "event": "Fire Weather Watch", "severity": "Severe", "sent": "2026-12-17T00:00:00Z",
    "areaDesc": "Texas Panhandle Plains", "geocode": {"UGC": ["OKZ001", "OKZ002"]}}, "geometry": None}]})
zev = nws.parse(zoned)[0]
check("  an alert with zones and no county codes: its state is said (Texas the name of an Oklahoma zone or not)",
      (zev.states, say({"title": zev.title, "place": "Cimarron; Beaver", "states": zev.states, "source": "nws"})),
      (["OK"], "Fire Weather Watch. Cimarron; Beaver, in Oklahoma"))
# Found on RedwoodFalls, 2026-12-17: the alerts left with no state were for
# Guam and the Northern Mariana Islands, which the county table does not
# hold. Scott: "Teach the territories."
check("the territories, by county code and by zone code, and the island nations Guam's office warns for",
      [geo.same_states(["066010", "069100", "069120"]), geo.same_states(["072147", "078020"]),
       geo.same_states(["060050"]), geo.same_states(None, ["GUZ001", "MPZ001", "VIZ001", "ASZ001", "PRZ013"]),
       geo.same_states(["064005"], ["MHZ001", "PWZ001"])],
      [["GU", "MP"], ["PR", "VI"], ["AS"], ["GU", "MP", "VI", "AS", "PR"], ["FM", "MH", "PW"]])
check("  Guam named in the alert, the Northern Mariana Islands not: only they are added, with their \"the\"",
      say({"title": "Rip Current Statement", "place": "Guam; Rota; Tinian; Saipan", "states": ["GU", "MP"],
           "source": "nws"}),
      "Rip Current Statement. Guam; Rota; Tinian; and 1 more area, in the Northern Mariana Islands")
check("  Puerto Rico and the Virgin Islands together",
      say({"title": "Rip Current Statement", "place": "San Juan and Vicinity; Northeast; St. Thomas",
           "states": ["PR", "VI"], "source": "nws"}),
      "Rip Current Statement. San Juan and Vicinity; Northeast; St. Thomas, in Puerto Rico and the Virgin Islands")
check("  a place that names itself with no \"the\" is known all the same",
      say({"title": "High Surf Advisory", "place": "Northern Mariana Islands", "states": ["MP"], "source": "nws"}),
      "High Surf Advisory. Northern Mariana Islands")
check("  an island nation: Kosrae is in Micronesia",
      say({"title": "High Surf Advisory", "place": "Kosrae", "states": ["FM"], "source": "nws"}),
      "High Surf Advisory. Kosrae, in Micronesia")
check("  and FM elsewhere is still a road, not a country",
      voice.for_the_ear("Hwy 6, FM 1960"), "Highway 6, FM 1960")
body = json.dumps({"features": [{"properties": {
    "id": "x1", "event": "Tornado Warning", "severity": "Extreme", "sent": "2026-12-17T00:00:00Z",
    "areaDesc": "Brown; Redwood", "geocode": {"SAME": ["027015", "027127"]}},
    "geometry": {"type": "Polygon", "coordinates": [[[-95, 44], [-94, 44], [-94, 45], [-95, 44]]]}}]})
ev = nws.parse(body)[0]
check("  an alert drawn by its own polygon carries its states all the same", (ev.states, ev.counties), (["MN"], []))
check("  and its line", say({"title": ev.title, "place": ev.place, "states": ev.states, "source": "nws"}),
      "Tornado Warning. Brown; Redwood, in Minnesota")
check("an earthquake: its magnitude, then where, in words",
      say({"title": "M 5.1 - 121 km WNW of Hihifo, Tonga", "place": "121 km WNW of Hihifo, Tonga"}),
      "Magnitude 5.1 earthquake. 121 kilometers west-northwest of Hihifo, Tonga")
check("  where from the title when the place is empty",
      say({"title": "M 4.6 - 30 km S of Kimbe, Papua New Guinea", "place": ""}),
      "Magnitude 4.6 earthquake. 30 kilometers south of Kimbe, Papua New Guinea")
check("a place already in the title is not said twice",
      say({"title": "Ukraine war strike: Cherkasy Bridge", "place": "Cherkasy Bridge"}),
      "Ukraine war strike: Cherkasy Bridge")
check("a name Piper says wrong is respelled for it: Del Norte, as Scott says it, whatever its case",
      [say({"title": "High Wind Warning", "place": "Del Norte; Humboldt, CA"}),
       voice.for_the_ear("DEL NORTE County"), voice.for_the_ear("Del Nortean")],
      ["High Wind Warning. Del Norté; Humboldt, California", "Del Norté County", "Del Nortean"])
check("a compass point before a word is said: NW Kenai Peninsula, and the rest",
      [say({"title": "Winter Storm Watch", "place": "NW Kenai Peninsula; Skilak Lake"}),
       say({"title": "Winter Weather Advisory", "place": "Southern Kachemak Bay; SW Kenai Peninsula"}),
       voice.for_the_ear("WNW Cook County"), voice.for_the_ear("Omaha, NE"), voice.for_the_ear("Gate NE"),
       voice.for_the_ear("N Main")],
      ["Winter Storm Watch. northwest Kenai Peninsula; Skilak Lake",
       "Winter Weather Advisory. Southern Kachemak Bay; southwest Kenai Peninsula",
       "west-northwest Cook County", "Omaha, Nebraska", "Gate NE", "N Main"])
check("  marine distances: out to 20 NM is nautical miles",
      voice.for_the_ear("S of Cape Lookout NC to Surf City NC out to 20 NM"),
      "south of Cape Lookout NC to Surf City NC out to 20 nautical miles")
check("  and as the marine zones say them only: NM is New Mexico too",
      [voice.for_the_ear(x) for x in ("Waters from 20 to 60 NM", "Beyond 20 NM", "Albuquerque, NM",
                                      "Route 66 NM", "Hwy 70, NM")],
      ["Waters from 20 to 60 nautical miles", "Beyond 20 nautical miles", "Albuquerque, New Mexico",
       "Route 66 NM", "Highway 70, New Mexico"])
check("no place: the title alone", say({"title": "Tropical Cyclone Kaani", "place": ""}), "Tropical Cyclone Kaani")
check("street words written out", say({"title": "Road closed", "place": "Demo Rd at 3rd Ave, Cass Co."}),
      "Road closed. Demo Road at 3rd Avenue, Cass County")
check("two capitals that are not a state stay as they are",
      say({"title": "Volcano: Watch / Orange", "place": "Mount X, ZZ"}), "Volcano: Watch, Orange. Mount X, ZZ")
check("never longer than MAX_CHARS, cut at a word",
      len(say({"title": "Special Weather Statement", "place": "; ".join(["Area number %d" % i for i in range(3)]) + " " +
               "word " * 80})) <= voice.MAX_CHARS, True)


# -- Piper, and the clips --
class Lines(logging.Handler):
    def __init__(self):
        super().__init__()
        self.lines = []

    def emit(self, record):
        self.lines.append((record.levelname, record.getMessage()))


lines = Lines()
logging.getLogger("sitrep.voice").addHandler(lines)
logging.getLogger("sitrep.voice").setLevel(logging.INFO)
logging.getLogger("sitrep.voice").propagate = False

# A stand-in Piper: reads the text, takes 0.8 s, as the Pi's takes 2 to 4,
# and writes a WAV of a 440 Hz tone, 0.6 s (longer for a longer text), to
# --output_file; "fail" in the text fails.
PIPER = TMP / "piper"
PIPER.write_text("""#!%s
import math, os, struct, sys, time, wave
text = sys.stdin.read()
time.sleep(0.8)
if "fail" in text:
    sys.stderr.write("[error] the model would not load\\n")
    sys.exit(1)
out = sys.argv[sys.argv.index("--output_file") + 1]
with open(__file__ + ".models", "a") as f:
    f.write(os.path.basename(sys.argv[sys.argv.index("--model") + 1]) + "\\n")
n = int(22050 * (0.6 + 0.01 * len(text)))
with wave.open(out, "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)
    w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i * 2 * math.pi * 440 / 22050))) for i in range(n)))
""" % sys.executable)
PIPER.chmod(PIPER.stat().st_mode | stat.S_IEXEC)
MODEL = TMP / "en_US-lessac-medium.onnx"
MODEL.write_bytes(b"not really a model")

v = voice.Voice(PIPER, MODEL)
check("Piper and its model both there: nothing in the way", v.problem(), "")
check("  missing Piper, or missing model, says which",
      (voice.Voice(TMP / "nope", MODEL).problem().startswith("no Piper at"),
       voice.Voice(PIPER, TMP / "nope.onnx").problem().startswith("no voice model at")), (True, True))
clip = v.wav("Flood Warning. Attala, Mississippi")
check("Piper run with the text: a WAV back", clip[:4] + clip[8:12], b"RIFFWAVE")
runs = []
counted = voice.Voice(PIPER, MODEL, runner=lambda p, m, t: runs.append(t) or b"RIFF" + t.encode())
counted.wav("one")
counted.wav("one")
check("a clip is made once and kept", runs, ["one"])
saved = voice.CACHE_CLIPS
voice.CACHE_CLIPS = 3
for t in ("two", "three", "four"):
    counted.wav(t)
counted.wav("one")
check("  at most CACHE_CLIPS kept, the oldest let go first", runs, ["one", "two", "three", "four", "one"])
voice.CACHE_CLIPS = saved
# The alerts' own voice.
ALERT = TMP / "en_US-ryan-medium.onnx"
ALERT.write_bytes(b"not really a model")
used = []
two = voice.Voice(PIPER, MODEL, runner=lambda p, m, t: used.append((m.name, t)) or b"RIFF" + m.name.encode(),
                  alert=ALERT)
check("an alert's own voice model, there: nothing in the way", (two.problem(), two.alert_problem()), ("", ""))
check("  an alert is read in it, and the P25 line in the other",
      (two.wav("Flood Warning", alert=True)[4:], two.wav("One channel listening")[4:]),
      (b"en_US-ryan-medium.onnx", b"en_US-lessac-medium.onnx"))
two.wav("Flood Warning", alert=True)
two.wav("Flood Warning")
check("  a clip is kept by its voice: the same words in each are two clips, each made once", used,
      [("en_US-ryan-medium.onnx", "Flood Warning"), ("en_US-lessac-medium.onnx", "One channel listening"),
       ("en_US-lessac-medium.onnx", "Flood Warning")])
gone = voice.Voice(PIPER, MODEL, runner=lambda p, m, t: b"RIFF" + m.name.encode(), alert=TMP / "nope.onnx")
check("  one that is not there says so, the voice still speaks, and the alerts are read in the other",
      (gone.problem(), gone.alert_problem().startswith("no voice model at"), gone.wav("Flood Warning", alert=True)[4:]),
      ("", True, b"en_US-lessac-medium.onnx"))
def old_piper(p, m, t):
    if m.name.startswith("en_US-ryan"):
        raise voice.VoiceError("Piper could not say it: Phonemes must be one codepoint")
    return b"RIFF" + m.name.encode()


lines.lines.clear()
newer = voice.Voice(PIPER, MODEL, runner=old_piper, alert=ALERT)
check("  one that is there but this Piper cannot use: the alert is read in the other, not left silent",
      [newer.wav("Flood Warning", alert=True)[4:], newer.wav("Wind Advisory", alert=True)[4:]],
      [b"en_US-lessac-medium.onnx"] * 2)
check("    and the log says why, once",
      [(lvl, "Phonemes must be one codepoint with en_US-ryan-medium.onnx" in m) for lvl, m in lines.lines],
      [("WARNING", True)])
check("  none named: one voice for both",
      (v.alert, v.alert_problem(), counted.wav("one", alert=True) == counted.wav("one")), (None, "", True))
lines.lines.clear()
errors = []
for _ in range(3):
    try:
        v.wav("please fail %d" % _)
    except voice.VoiceError as e:
        errors.append(str(e))
check("a Piper that fails: its reason, not a raise of anything else",
      (len(errors), errors[0] if errors else ""), (3, "Piper could not say it: [error] the model would not load"))
check("  logged once, not once a visit; and once when it speaks again",
      ([lvl for lvl, _ in lines.lines], v.wav("fine now")[:4], [lvl for lvl, _ in lines.lines]),
      (["WARNING"], b"RIFF", ["WARNING", "INFO"]))

# -- the server --
cfg_file = TMP / "sitrep.toml"
cfg_file.write_text('[voice]\npiper = "%s"\nmodel = "%s"\n' % (PIPER.as_posix(), MODEL.as_posix()))


def start(conf):
    port = _browser._free_port()
    proc = subprocess.Popen([sys.executable, str(ROOT / "sitrep.py"), "--demo=web", "--demo-town", "Des Moines, IA", "--port", str(port),
                             "--config", str(conf)], cwd=str(ROOT), stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL)
    base = "http://127.0.0.1:%d/" % port
    for _ in range(100):
        try:
            urllib.request.urlopen(base + "api/events", timeout=1).read()
            break
        except OSError:
            time.sleep(0.2)
    return proc, base


def fetch(url):
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return r.status, r.headers.get("Content-Type"), r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers.get("Content-Type"), e.read()


proc, base = start(cfg_file)
try:
    settings = json.loads(fetch(base + "api/settings")[2])
    events = json.loads(fetch(base + "api/events")[2])["events"]
    key = next(e["key"] for e in events if e["source"] == "nws")
    code, ctype, body = fetch(base + "api/say?key=" + urllib.request.quote(key))
    check("/api/settings says there is a voice", settings.get("voice"), True)
    check("/api/say: the event's clip, as audio/wav", (code, ctype, body[:4]), (200, "audio/wav", b"RIFF"))
    code, _, body = fetch(base + "api/say?key=nws:no-such-thing")
    check("  no such event: a 404 with the reason", (code, json.loads(body)["reason"]), (404, "no such event"))
finally:
    proc.terminate()
    proc.wait(timeout=10)
# The alerts' own voice, through the server: the stand-in Piper writes down the model it was run with.
ran = Path(str(PIPER) + ".models")
both = TMP / "both.toml"
both.write_text('[voice]\npiper = "%s"\nmodel = "%s"\nalert_model = "%s"\n'
                % (PIPER.as_posix(), MODEL.as_posix(), ALERT.as_posix()))
proc3, base3 = start(both)
try:
    ran.write_text("")
    code = fetch(base3 + "api/say?key=" + urllib.request.quote(key))[0]
    after_alert = ran.read_text().split()
    code2 = fetch(base3 + "api/say?what=p25")[0]
    check("with [voice] alert_model, /api/say reads an alert in it",
          (code, after_alert), (200, ["en_US-ryan-medium.onnx"]))
    check("  and the P25 audio's opening line in the other",
          (code2, ran.read_text().split()[1:]), (200, ["en_US-lessac-medium.onnx"]))
finally:
    proc3.terminate()
    proc3.wait(timeout=10)
empty = TMP / "empty.toml"
empty.write_text("")
proc2, base2 = start(empty)
try:
    code, _, body = fetch(base2 + "api/say?key=x")
    check("no voice set up: none in the settings, and /api/say says so",
          (json.loads(fetch(base2 + "api/settings")[2]).get("voice"), code, json.loads(body)["reason"]),
          (False, 404, "no voice is set up"))
finally:
    proc2.terminate()
    proc2.wait(timeout=10)

# -- in a real browser --
VISIT = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 250));
  const extra = [];
  const asked = [];
  const realFetch = window.fetch;
  window.fetch = async (u, o) => {
    if (String(u).includes("api/say")) asked.push(String(u));
    const r = await realFetch(u, o);
    if (!String(u).includes("api/events") || !extra.length) return r;
    const j = await r.json();
    j.events = extra.concat(j.events);
    return new Response(JSON.stringify(j), { status: 200, headers: { "Content-Type": "application/json" } });
  };
  for (let i = 0; i < 60 && !(picture && stationMarker && monitor.seen && settings); i++) await nap();
  const realChime = chime;
  let toneAt = null, readyAtTone = null;
  chime = () => { toneAt = Date.now(); readyAtTone = !!(monitor.voice && monitor.voice.buf); realChime(); };
  document.querySelector('#tiers button[data-tier="regional"]').click();     // Seattle off the map
  await nap(1500);
  monitor.visitMs = 6000;
  const base = picture.events.find(e => e.source === "nws" && e.lat !== null);
  extra.push(Object.assign({}, base, {
    key: base.key, severity: 4, tier: "national", lat: 47.6, lon: -122.3, mark: null, counties: [], shape: [],
    figure: null, icon: "", new: true, pinned: false, time: picture.time, first_seen: picture.time }));
  // The demo's own copy of that alert is shown as it is: a key the server knows.
  monitor.seen.delete(base.key);
  for (let i = 0; i < 40 && !monitor.visiting; i++) await nap();
  const out = { voice: settings.voice, visiting: monitor.visiting === base.key };
  const visitAt = Date.now();
  for (let i = 0; i < 40 && !(monitor.voice && monitor.voice.src); i++) await nap();
  const v = monitor.voice || {};
  out.asked = asked.map(u => decodeURIComponent(u.split("key=")[1] || ""));
  out.played = [!!v.src, monitor.spoken, monitor.chimes, v.failed];
  out.after_tone = v.after !== null && v.after !== undefined;
  out.tone_waited = [readyAtTone, toneAt !== null && toneAt - visitAt > 500];
  out.length = v.buf ? Math.round(v.buf.duration * 10) / 10 : null;
  out.ducked = duckUntil - Date.now() > 1600;
  document.getElementById("map").dispatchEvent(new PointerEvent("pointerdown", { bubbles: true }));
  await nap(300);
  out.touched = [monitor.voice, monitor.visiting];
  out.key = base.key;
  resolve(JSON.stringify(out));
})
"""

check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
    proc, base = start(cfg_file)
    try:
        got = json.loads(_browser.evaluate(base + "?far=on&monitor=on", VISIT, gesture=True) or "{}")
    finally:
        proc.terminate()
        proc.wait(timeout=10)
    check("a visit asks this unit for its alert's voice as it starts",
          (got.get("voice"), got.get("visiting"), got.get("asked")), (True, True, [got.get("key")]))
    check("  the tone waits for it, so the two come together", got.get("tone_waited"), [True, True])
    check("  and plays it once, after the tone", (got.get("played"), got.get("after_tone")), ([True, 1, 1, None], True))
    check("  the clip whole (%s s)" % got.get("length"), (got.get("length") or 0) > 0.6, True)
    check("  the station turned down for as long as it speaks", got.get("ducked"), True)
    check("  touched mid-visit: the voice stops with the visit", got.get("touched"), [None, None])

if os.name == "posix":
    import shutil
    shutil.rmtree(TMP, ignore_errors=True)
finish()
