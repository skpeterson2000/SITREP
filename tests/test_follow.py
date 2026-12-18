"""The world's worst on the bar by themselves, and following an event by
hand.

Scott, 2026-12-18, of a magnitude 7 east of Hokkaido that SITREP had in
its list and nowhere else: "I thought we'd added a flag on the meter
banner (bottom) that showed critical events? ... seems significant enough
to follow, to me. I see no mechanism to add those or remove those." The
bar had only ever held what was in the Local or Regional ring or near a
followed place. Agreed with him before it was built: an extreme event
anywhere gets a card by itself; Follow in any event's popup puts it on
the bar; an x on a card takes it off, the automatic ones too; kept on the
unit, so every display shows the same, until removed and not just for 24
hours.

Proves:

- The world's worst are kept in sight wherever they are: an extreme
  earthquake, volcano or disaster, and a tsunami Warning, Advisory or
  Threat. Not a magnitude 6, a tsunami Watch or statement, or the
  weather, however extreme. What is near says "near", as before.
- Followed, any event is kept in sight; one the picture does not have
  cannot be followed.
- A followed event stays after its feed drops it and after the day that
  ends any other, from the copy last seen, marked held; for a week, and
  then it goes.
- Stop following takes it off. One of the world's worst taken off stays
  off, and Follow puts it back. What is near cannot be taken off.
- All of it is kept in followed.json and is there after a restart; a
  file that cannot be read follows nothing and says so.
- The server takes it from any display, and refuses an event that is
  gone.

And in a real page, wide enough for the bar: the world's worst and a
followed event each have a card with an x, and a warning near the
station a card without one; the x takes the card off every display's
bar; Follow in a popup puts an event on it, and the popup then offers
Stop following; the radio's entries offer neither.

The page's part fails, rather than skips, when no Chromium or Chrome is
on the machine.
"""

import json
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

from _check import check, finish

import _browser
from sitrep import config, follow, server
from sitrep.events import FOLLOW_DAYS, Event, Store

HOME = (46.6, -94.3)
T0 = 1_797_600_000.0
DAY = 86400.0


def ev(eid, source="usgs", kind="quake", severity=4, at=(43.0, 147.0), title=None, time=T0, **more):
    return Event(id=eid, source=source, kind=kind, title=title or "M 7.1 - East of Hokkaido, Japan", time=time,
                 severity=severity, points=[at], **more)


def picture(store, now):
    return {e["key"]: (e["pin"], e["pinned"], e["followed"], e["held"]) for e in store.snapshot(now)}


store = Store(station=HOME)
store.replace("usgs", [ev("big"), ev("six", severity=3, title="M 6.2 - somewhere"),
                       ev("ende", severity=2, at=(-9.0, 121.0), title="M 5.9 - 76 km SSW of Ende, Indonesia"),
                       ev("near", severity=2, at=(46.7, -94.2), title="M 5.0 - here")], T0)
store.replace("gdacs", [ev("red", source="gdacs", kind="disaster", title="Red cyclone alert")], T0)
store.replace("usgs_volcano", [ev("vol", source="usgs_volcano", kind="volcano", at=(52.0, -176.0), title="Volcano: Warning / Red")], T0)
store.replace("ptwc", [ev("threat", source="ptwc", kind="tsunami", severity=3, title="Tsunami Threat"),
                       ev("watch", source="ptwc", kind="tsunami", severity=2, title="Tsunami Watch"),
                       ev("info", source="ptwc", kind="tsunami", severity=0, title="Tsunami Information Statement")], T0)
store.replace("nws", [ev("far", source="nws", kind="weather", at=(30.0, -90.0), title="Tornado Warning"),
                      ev("here", source="nws", kind="weather", severity=3, at=(46.5, -94.3), title="Blizzard Warning")], T0)
store.replace("wmo", [ev("w", source="wmo", kind="weather", at=(35.0, 139.0), title="Extreme warning")], T0)
p = picture(store, T0 + 60)
N = None
check("the world's worst are kept in sight wherever they are: an extreme earthquake, a red disaster, a volcano at "
      "Warning, a tsunami Threat",
      [p[k] for k in ("usgs:big", "gdacs:red", "usgs_volcano:vol", "ptwc:threat")], [("world", True, False, False)] * 4)
check("  not a magnitude 6, a tsunami Watch or statement, or the weather however extreme",
      [p[k] for k in ("usgs:six", "ptwc:watch", "ptwc:info", "nws:far", "wmo:w")], [(N, False, False, False)] * 5)
check("  what is near is kept as it was, and says near", [p[k] for k in ("usgs:near", "nws:here")],
      [("near", True, False, False)] * 2)

# --- by hand ---
TMP = Path(tempfile.mkdtemp(prefix="sitrep-follow-test-"))
book = follow.Book(TMP / "followed.json", store)
check("an event is followed; one the picture does not have is not",
      (book.set("usgs:ende", True, T0 + 100), book.set("usgs:gone", True, T0 + 100)), (True, False))
check("  followed, it is kept in sight", picture(store, T0 + 120)["usgs:ende"], ("followed", True, True, False))
book.set("usgs:big", False, T0 + 130)
check("one of the world's worst taken off stays off", picture(store, T0 + 140)["usgs:big"], (N, False, False, False))
store.replace("usgs", [ev("big"), ev("ende", severity=2, at=(-9.0, 121.0), title="M 6.0 - 76 km SSW of Ende, Indonesia")],
              T0 + 200)
check("  through its feed's next fetch too", picture(store, T0 + 210)["usgs:big"], (N, False, False, False))
book.set("usgs:big", True, T0 + 220)
check("  and Follow puts it back, followed", picture(store, T0 + 230)["usgs:big"], ("followed", True, True, False))
book.set("usgs:big", False, T0 + 240)
check("  stop following an extreme one and it is the world's again, with its x",
      picture(store, T0 + 250)["usgs:big"], ("world", True, False, False))
book.set("nws:here", False, T0 + 260)
check("what is near cannot be taken off", picture(store, T0 + 270)["nws:here"], ("near", True, False, False))

# --- kept after its feed drops it ---
store.replace("usgs", [], T0 + 1.5 * DAY)
late = picture(store, T0 + 1.5 * DAY)
check("a followed event stays after its feed drops it and after its day, held; the others of that feed are gone",
      (late.get("usgs:ende"), "usgs:big" in late), (("followed", True, True, True), False))
row = [e for e in store.snapshot(T0 + 1.5 * DAY) if e["key"] == "usgs:ende"][0]
check("  shown from the copy last seen, the feed's later wording and all",
      (row["title"], row["lat"], row["lon"], row["tier"]), ("M 6.0 - 76 km SSW of Ende, Indonesia", -9.0, 121.0, "global"))

# --- across a restart ---
book.set("ptwc:threat", True, T0 + 2 * DAY)
book.set("gdacs:red", False, T0 + 2 * DAY)
kept = json.loads((TMP / "followed.json").read_text())
check("followed.json has what is followed, each with its event, and what was taken off",
      (sorted(kept["followed"]), kept["followed"]["usgs:ende"]["event"]["title"], sorted(kept["off"])),
      (["ptwc:threat", "usgs:ende"], "M 6.0 - 76 km SSW of Ende, Indonesia", ["gdacs:red", "nws:here"]))
again = Store(station=HOME)
follow.Book(TMP / "followed.json", again)
check("after a restart, before any feed has answered, the followed are there from the file",
      picture(again, T0 + 2 * DAY + 60),
      {"usgs:ende": ("followed", True, True, True), "ptwc:threat": ("followed", True, True, True)})
again.replace("gdacs", [ev("red", source="gdacs", kind="disaster", title="Red cyclone alert", time=T0 + 2 * DAY)], T0 + 2 * DAY + 90)
again.replace("ptwc", [ev("threat", source="ptwc", kind="tsunami", severity=3, title="Tsunami Threat", time=T0 + 2 * DAY)],
              T0 + 2 * DAY + 90)
after = picture(again, T0 + 2 * DAY + 120)
check("  once its feed answers a followed event is the feed's own again, and what was taken off is still off",
      (after["ptwc:threat"], after["gdacs:red"]), (("followed", True, True, False), (N, False, False, False)))
check("for %d days from when it was followed, and then it goes" % FOLLOW_DAYS,
      ("usgs:ende" in picture(again, T0 + 100 + FOLLOW_DAYS * DAY - 60),
       "usgs:ende" in picture(again, T0 + 100 + FOLLOW_DAYS * DAY + 60)), (True, False))
(TMP / "bad.json").write_text("{not json")
empty = Store(station=HOME)
follow.Book(TMP / "bad.json", empty)
check("a file that cannot be read follows nothing", empty.follows(), ({}, {}))
quiet = Store(station=HOME)
nothing = follow.Book(None, quiet)
quiet.replace("usgs", [ev("big")], T0)
check("a demo's book keeps nothing and still follows", (nothing.set("usgs:big", True, T0), list(TMP.glob("*.tmp"))), (True, []))

# --- the server, and the page ---
live = Store(station=HOME)
now = [T0 + 600]
live.replace("usgs", [ev("big"), ev("ende", severity=2, at=(-9.0, 121.0), title="M 5.9 - 76 km SSW of Ende, Indonesia")], T0)
live.replace("nws", [ev("here", source="nws", kind="weather", severity=3, at=(46.5, -94.3), title="Blizzard Warning",
                        expires=T0 + DAY)], T0)
port = _browser._free_port()
httpd = server.SitrepServer(("127.0.0.1", port), live, [], config.load(None), clock=lambda: now[0],
                            follows=follow.Book(TMP / "served.json", live))
threading.Thread(target=httpd.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d/" % port


def post(obj):
    req = urllib.request.Request(BASE + "api/follow", data=json.dumps(obj).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


check("the server follows an event for any display", post({"key": "usgs:ende", "on": True}), (200, {"ok": True}))
check("  and refuses one that is gone", post({"key": "usgs:gone", "on": True})[0], 409)
check("  it is in the picture every display is sent, and in the file",
      (picture(live, now[0])["usgs:ende"], sorted(json.loads((TMP / "served.json").read_text())["followed"])),
      (("followed", True, True, False), ["usgs:ende"]))
check("  stopped the same way", (post({"key": "usgs:ende", "on": False}), picture(live, now[0])["usgs:ende"]),
      ((200, {"ok": True}), (N, False, False, False)))

PAGE = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 100));
  const until = async (f, ms) => { const t = Date.now() + (ms || 15000); while (!f() && Date.now() < t) await nap(); return !!f(); };
  const out = {};
  setTimeout(() => { out.unfinished = true; resolve(JSON.stringify(out)); }, 45000);
  await until(() => typeof picture !== "undefined" && picture && document.querySelectorAll(".pins .pin").length >= 2, 30000);
  const cards = () => Array.from(document.querySelectorAll(".pins .pin")).map(c =>
    [c.dataset.key, !!c.querySelector(".unpin"), Array.from(c.querySelectorAll(".badge.fol")).map(b => b.textContent).join()]).sort();
  const find = (k) => picture.events.find(e => e.key === k);
  const button = (k) => { const b = followButton(find(k)); return b ? b.textContent : null; };
  out.start = cards();
  out.offers = [button("usgs:big"), button("usgs:ende"), button("nws:here"),
                followButton({ key: "op25:1", source: "op25", kind: "radio", lat: null, lon: null }) === null];
  // Follow, from the popup's button.
  followButton(find("usgs:ende")).click();
  await until(() => find("usgs:ende") && find("usgs:ende").followed);
  await until(() => cards().length === 3);
  out.followed = cards();
  out.then = button("usgs:ende");
  // The x on the world's worst, and it does not open the entry.
  const before = selected;
  document.querySelector('.pins .pin[data-key="usgs:big"] .unpin').click();
  await until(() => cards().length === 2);
  out.taken = [cards(), selected === before, button("usgs:big")];
  // The x on the followed one.
  document.querySelector('.pins .pin[data-key="usgs:ende"] .unpin').click();
  await until(() => cards().length === 1);
  out.stopped = [cards(), button("usgs:ende")];
  // And Follow brings the big one back.
  followButton(find("usgs:big")).click();
  await until(() => cards().length === 2);
  out.back = cards();
  resolve(JSON.stringify(out));
})
"""
got = json.loads(_browser.evaluate(BASE, PAGE, 1920, 1080) or "{}")
check("the page's script ran to its end", got.get("unfinished"), None)
check("on the bar: the world's worst with an x, the warning near the station without one",
      got.get("start"), [["nws:here", False, ""], ["usgs:big", True, ""]])
check("  a popup offers to take the world's worst off, to follow anything else, nothing for what is near or the radio",
      got.get("offers"), ["Take off the bar", "Follow", None, True])
check("Follow in a popup puts the event on the bar, marked followed, with an x",
      got.get("followed"), [["nws:here", False, ""], ["usgs:big", True, ""], ["usgs:ende", True, "followed"]])
check("  and its popup then offers to stop", got.get("then"), "Stop following")
check("the x takes the world's worst off without opening it, and its popup then offers Follow",
      got.get("taken"), [[["nws:here", False, ""], ["usgs:ende", True, "followed"]], True, "Follow"])
check("the x on a followed one stops following it", got.get("stopped"), [[["nws:here", False, ""]], "Follow"])
check("Follow brings the one taken off back, as followed",
      got.get("back"), [["nws:here", False, ""], ["usgs:big", True, "followed"]])
check("  and the unit has it for the next display",
      {k: v for k, v in picture(live, now[0]).items() if v[1]},
      {"nws:here": ("near", True, False, False), "usgs:big": ("followed", True, True, False)})
httpd.shutdown()
finish()
