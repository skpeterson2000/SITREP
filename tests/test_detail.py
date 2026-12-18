"""An alert's detail card: a card on the bar touched opens the map to the
alert and a card of its particulars, by its kind.

Scott, 2026-12-18: "when one clicks on an active alert's flag, that should
open the map to that region with the alert shown and a detailed card
informing users of the event's details (depth, duration, wind speeds, or
other pertinent information by alert type)."

Proves:

- Each source keeps an alert's particulars, in its own words: an
  earthquake's magnitude, depth, origin time, shaking, felt reports,
  PAGER level with what it means, tsunami flag and review; a weather
  alert's start and end, its WHAT, WHERE, WHEN and IMPACTS points (or a
  storm warning's hazard, source and impact, or its text when it has no
  points), its gusts, hail and tornado, what to do, and who issued it; a
  disaster's alert level, size and how long it has run; a tsunami
  message's level, magnitude, depth, evaluation, forecast and what to
  do, as the center wrote them; a volcano's two levels and synopsis.
- They are not in the picture every display polls; the unit answers for
  one event at a time, a followed one its feed has dropped too, and says
  so for one that is gone.

And in a real page, wide enough for the bar: a card touched opens the
detail card with those rows, times in the display's own, and no popup;
the map moves to the alert; an earthquake's shaking caption shows with
it; the card has the event's own buttons, and Follow there follows; its
x and Escape close it; Details in a popup opens the same card.

The page's part fails, rather than skips, when no Chromium or Chrome is
on the machine.
"""

import json
import threading
import urllib.error
import urllib.request

from _check import check, finish

import _browser
from sitrep import config, demo, server
from sitrep.events import Event, Store
from sitrep.sources import nws, rss, tsunami, usgs, volcano
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
T0 = 1_797_600_000.0


def rows(ev):
    return [(d["label"], d.get("text", d.get("time"))) for d in ev.details]


# --- an earthquake ---
q = usgs.parse(json.dumps({"features": [{"id": "us7000u727", "properties": {
    "mag": 7.1, "magType": "mww", "place": "East of Hokkaido, Japan", "time": T0 * 1000, "felt": 35, "cdi": 6.1,
    "mmi": 6.8, "alert": "yellow", "status": "reviewed", "tsunami": 1, "sig": 812,
    "title": "M 7.1 - East of Hokkaido, Japan"}, "geometry": {"coordinates": [147.7, 43.8, 80]}}]}))[0]
check("an earthquake: magnitude, depth, origin time, shaking, felt, PAGER and what it means, the tsunami flag, review",
      rows(q),
      [("Magnitude", "7.1 (mww)"), ("Depth", "80 km (50 mi)"), ("Origin time", T0),
       ("Strongest shaking", "intensity 6.8, estimated (Mercalli, USGS ShakeMap)"),
       ("Felt as", "intensity 6.1 at most, by people's reports"), ("Felt reports", "35"),
       ("PAGER", "yellow: some casualties and damage possible, a local response"),
       ("Tsunami", "flag set by the USGS: check the tsunami warning centers"),
       ("Significance", "812 on the USGS's scale (600 and up is a significant earthquake)"),
       ("Review", "reviewed by a seismologist")])
small = usgs.parse((demo.DIR / "usgs.json").read_bytes())[0]
check("  a small one says what it has and no more",
      [label for label, _ in rows(small)], ["Magnitude", "Depth", "Origin time", "Tsunami", "Significance", "Review"])

# --- a weather alert ---
props = {"event": "High Wind Warning", "onset": "2026-12-18T18:00:00-06:00", "ends": "2026-12-19T06:00:00-06:00",
         "expires": "2026-12-18T23:00:00-06:00", "senderName": "NWS Duluth MN", "urgency": "Expected", "certainty": "Likely",
         "description": "* WHAT...West winds 30 to 40 mph with gusts up to 65 mph.\n\n* WHERE...Crow Wing and Cass\n"
                        "Counties.\n\n* WHEN...From 6 PM this evening to 6 AM CST Saturday.\n\n* IMPACTS...Damaging winds "
                        "will blow down trees and power lines.",
         "instruction": "Remain in the lower levels of your home during the windstorm.",
         "parameters": {"maxWindGust": ["65 MPH"], "maxHailSize": ["1.00"], "hailThreat": ["RADAR INDICATED"]}}
d = nws.details(props)
check("a weather alert: when it starts and ends, its points, its gusts and hail, what to do, how sure, who issued it",
      [(x["label"], x.get("text", x.get("time"))) for x in d],
      [("Starts", 1797638400.0), ("Ends", 1797681600.0),
       ("What", "West winds 30 to 40 mph with gusts up to 65 mph."), ("Where", "Crow Wing and Cass Counties."),
       ("When", "From 6 PM this evening to 6 AM CST Saturday."),
       ("Impacts", "Damaging winds will blow down trees and power lines."),
       ("Wind gusts", "65 mph"), ("Hail", "up to 1.00 in (radar indicated)"),
       ("What to do", "Remain in the lower levels of your home during the windstorm."),
       ("Urgency", "expected, likely"), ("Issued by", "NWS Duluth MN")])
storm = nws.details({"description": "At 512 PM CST, a severe thunderstorm was located near Brainerd.\n\nHAZARD...60 mph wind "
                                    "gusts and quarter size hail.\n\nSOURCE...Radar indicated.\n\nIMPACT...Hail damage to "
                                    "vehicles is expected.", "expires": "2026-12-18T23:00:00Z",
                     "parameters": {"tornadoDetection": ["POSSIBLE"], "thunderstormDamageThreat": ["CONSIDERABLE"]}})
check("  a storm warning: its hazard, who saw it and its impact, the tornado and the damage threat; Expires when no end",
      [(x["label"], x.get("text", x.get("time"))) for x in storm],
      [("Expires", 1797634800.0), ("Hazard", "60 mph wind gusts and quarter size hail."), ("Seen by", "Radar indicated."),
       ("Impact", "Hail damage to vehicles is expected."), ("Tornado", "possible"), ("Damage threat", "considerable")])
real = nws.parse((DATA / "nws_alerts_text_2026-12-08.json").read_bytes())
check("  one with no points gives its text, from the Weather Service's saved alerts",
      [(x["label"], str(x.get("text", ""))[:60]) for x in real[0].details if x["label"] in ("Details", "Issued by")],
      [("Details", "Strong winds with gusts of up to 50 to 60 mph will occur in "), ("Issued by", "NWS Spokane WA")])
check("  every saved alert has some", all(e.details for e in real), True)

# --- a disaster, a tsunami message, a volcano ---
g = rss.parse_gdacs((demo.DIR / "gdacs.xml").read_bytes())
check("a disaster: GDACS's alert level and what it measures, its size, when it began",
      rows(g[0])[:3], [("Alert level", "Green: GDACS's estimate of the harm, not of the event's size"),
                       ("Size", "Magnitude 5.9M, Depth:10km"), ("Began", 1794093426.0)])
long = [e for e in g if any(x["label"] == "Duration so far" for x in e.details)]
check("  one that has run a while says how long", (len(long) > 0, rss._span(3 * 86400), rss._span(7200), rss._span(20 * 86400)),
      (True, "3 days", "2 hours", "3 weeks"))
msg = tsunami.parse((DATA / "tsunami_ptwc_2026-12-18_message2.xml").read_bytes() + tsunami.MARK
                    + (DATA / "tsunami_ptwc_2026-12-18_WEPA40_1.txt").read_bytes(), source="ptwc")[0]
t = dict(rows(msg))
check("a tsunami message: its level, magnitude, depth, and the center's forecast in its own words",
      (t["Level"], t["Magnitude"], t["Depth"], t["Forecast"]),
      ("Tsunami Threat", "7.2, preliminary", "65 km / 40 miles",
       "HAZARDOUS TSUNAMI WAVES FROM THIS EARTHQUAKE ARE POSSIBLE WITHIN 300 KM OF THE EPICENTER ALONG THE COASTS OF JAPAN."))
check("  and its evaluation and what to do", ("HAZARDOUS TSUNAMI WAVES ARE POSSIBLE" in t["Evaluation"],
                                             t["What to do"].startswith("GOVERNMENT AGENCIES RESPONSIBLE")), (True, True))
v = volcano.parse_hans((demo.DIR / "volcano.json").read_bytes(), demo.SAVED_AT)[0]
check("a volcano: the two levels, each said whom it is for, the observatory and the synopsis",
      [(label, text) for label, text in rows(v) if label != "Notice issued"],
      [("Alert level", "Watch, for people on the ground"), ("Aviation color", "Orange, for aircraft"),
       ("Observatory", "Alaska Volcano Observatory"),
       ("Synopsis", "Slow eruption of lava within the summit crater continues.")])

# --- the unit answers for one event at a time ---
store = Store(station=(46.6, -94.3))
wx = Event(id="wind", source="nws", kind="weather", title="High Wind Warning", time=T0, severity=3,
           points=[(46.5, -94.3)], place="Crow Wing; Cass", summary="West winds 30 to 40 mph", expires=T0 + 40000,
           counties=["27035"], details=d, figure={"what": "gust", "value": 65})
plain = Event(id="plain", source="gdacs", kind="disaster", title="Red flood alert", time=T0, severity=4, points=[(10.0, 20.0)],
              summary="A flood with nothing more said")
store.replace("usgs", [q], T0)
store.replace("nws", [wx], T0)
store.replace("gdacs", [plain], T0)
snap = store.snapshot(T0 + 60)
check("the picture every display polls does not carry the particulars", any("details" in e for e in snap), False)
check("  the store answers for one event, and None for one it does not have",
      (store.detail("usgs:us7000u727")[0], store.detail("usgs:gone")), ({"label": "Magnitude", "text": "7.1 (mww)"}, None))
store.follow("usgs:us7000u727", T0 + 70)
store.replace("usgs", [], T0 + 80)
check("  a followed event its feed has dropped still has them", len(store.detail("usgs:us7000u727")), 10)
store.replace("usgs", [q], T0 + 90)
store.unfollow("usgs:us7000u727", T0 + 95)

port = _browser._free_port()
httpd = server.SitrepServer(("127.0.0.1", port), store, [], config.load(None), clock=lambda: T0 + 600)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d/" % port


def get(path):
    try:
        with urllib.request.urlopen(BASE + path, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


code, body = get("api/detail?key=nws:wind")
check("the unit answers a display with them", (code, body.get("ok"), [x["label"] for x in body.get("details", [])][:3]),
      (200, True, ["Starts", "Ends", "What"]))
check("  and says so for an event that is gone", get("api/detail?key=nws:gone"),
      (404, {"ok": False, "reason": "that event is no longer in the picture"}))

PAGE = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 100));
  const until = async (f, ms) => { const t = Date.now() + (ms || 15000); while (!f() && Date.now() < t) await nap(); return !!f(); };
  const out = {};
  setTimeout(() => { out.unfinished = true; resolve(JSON.stringify(out)); }, 45000);
  await until(() => typeof picture !== "undefined" && picture && document.querySelectorAll(".pins button.pin").length >= 3, 30000);
  const box = () => document.getElementById("detail");
  const shown = () => !!box() && !box().hidden;
  const read = () => Array.from(box().querySelectorAll(".d-row")).map(r => [r.querySelector(".d-label").textContent, r.querySelector(".d-text").textContent]);
  const popupOpen = () => !!(map._popup && map.hasLayer(map._popup));
  const card = (k) => document.querySelector('.pins button.pin[data-key="' + k + '"]');
  out.before = shown();
  const c0 = map.getCenter();
  // The weather alert's card.
  card("nws:wind").click();
  await until(() => shown() && read().some(r => r[0] === "What"));
  await nap(1500);
  const c1 = map.getCenter();
  out.wx = { title: box().querySelector(".d-title").textContent, rows: read().map(r => r[0]),
             what: (read().find(r => r[0] === "What") || [])[1], starts: (read().find(r => r[0] === "Starts") || [])[1],
             expect: whenText(1797638400), popup: popupOpen(), selected: selected,
             moved: Math.abs(c1.lat - 46.5) < 3 && Math.abs(c1.lng + 94.3) < 6, sel: card("nws:wind").classList.contains("sel") };
  // Another opened in its place: the earthquake, with its caption.
  card("usgs:us7000u727").click();
  await until(() => shown() && read().some(r => r[0] === "Depth"));
  await nap(1500);
  const c2 = map.getCenter();
  out.quake = { title: box().querySelector(".d-title").textContent, depth: (read().find(r => r[0] === "Depth") || [])[1],
                pager: (read().find(r => r[0] === "PAGER") || [])[1], popup: popupOpen(),
                moved: Math.abs(c2.lat - 43.8) < 4 && Math.abs(c2.lng - 147.7) < 8,
                caption: await until(() => { const q = document.getElementById("quake-cap"); return q && !q.hidden; }, 6000),
                buttons: Array.from(box().querySelectorAll(".d-acts button")).map(b => b.textContent) };
  // The x closes it, and the caption goes with it.
  box().querySelector(".d-close").click();
  await nap(400);
  out.closed = [shown(), document.getElementById("quake-cap").hidden];
  // One with no particulars: what the picture has of it. Follow, in the card.
  card("gdacs:plain").click();
  await until(() => shown() && read().some(r => r[0] === "Summary"));
  out.plain = read();
  Array.from(box().querySelectorAll(".d-acts button")).find(b => b.textContent === "Take off the bar").click();
  await until(() => !picture.events.find(e => e.key === "gdacs:plain").pinned);
  await until(() => Array.from(box().querySelectorAll(".d-acts button")).some(b => b.textContent === "Follow"));
  out.took = [shown(), Array.from(box().querySelectorAll(".d-acts button")).map(b => b.textContent)];
  document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", bubbles: true }));
  await nap(200);
  out.escape = shown();
  // Details, in a popup.
  const p = popup(picture.events.find(e => e.key === "nws:wind"));
  const dbtn = Array.from(p.querySelectorAll("button")).find(b => b.textContent === "Details");
  out.popupHas = !!dbtn;
  dbtn.click();
  await until(() => shown() && read().some(r => r[0] === "What"));
  out.fromPopup = [shown(), box().querySelector(".d-title").textContent];
  out.radio = Array.from(popup({ key: "op25:1", source: "op25", kind: "radio", title: "A call", lat: null, lon: null,
                                 severity: 0, time: picture.time, distance_km: null, near: [] }).querySelectorAll("button"))
                   .map(b => b.textContent);
  resolve(JSON.stringify(out));
})
"""
got = json.loads(_browser.evaluate(BASE, PAGE, 1920, 1080) or "{}")
T, F = True, False
check("the page's script ran to its end", got.get("unfinished"), None)
check("no card until a flag is touched", got.get("before"), F)
w = got.get("wx") or {}
check("a weather alert's flag touched: its detail card, with the place, its particulars in order, and the gust",
      (w.get("title"), w.get("rows")),
      ("High Wind Warning", ["Place", "Starts", "Ends", "What", "Where", "When", "Impacts", "Wind gusts", "Hail",
                             "What to do", "Urgency", "Issued by"]))
check("  in the Weather Service's words, its times in the display's own",
      (w.get("what"), w.get("starts") == w.get("expect"), bool(w.get("starts"))),
      ("West winds 30 to 40 mph with gusts up to 65 mph.", T, T))
check("  the map has moved to it, its flag is marked, and no popup stands over the card",
      (w.get("moved"), w.get("sel"), w.get("selected"), w.get("popup")), (T, T, "nws:wind", F))
k = got.get("quake") or {}
check("an earthquake's flag: its card takes the other's place, with depth and PAGER, the map moved to it",
      (k.get("title"), k.get("depth"), k.get("pager"), k.get("moved"), k.get("popup")),
      ("M 7.1 - East of Hokkaido, Japan", "80 km (50 mi)", "yellow: some casualties and damage possible, a local response", T, F))
check("  its shaking caption shows with the card, and the card has the event's own button",
      (k.get("caption"), k.get("buttons")), (T, ["Take off the bar"]))
check("the x closes it, and the caption with it", got.get("closed"), [F, T])
check("an event whose source gave no particulars shows what the picture has of it",
      got.get("plain"), [["Summary", "A flood with nothing more said"]])
check("  Take off the bar, in the card, takes it off; the card stays and then offers Follow",
      got.get("took"), [T, ["Follow"]])
check("Escape closes it", got.get("escape"), F)
check("Details in a popup opens the same card", (got.get("popupHas"), got.get("fromPopup")), (T, [T, "High Wind Warning"]))
check("  the radio's entries have no Details", got.get("radio"), [])
httpd.shutdown()
finish()
