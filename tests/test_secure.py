"""An encrypted P25 call says so in the now-playing line.

Scott, 2026-12-10: "When the communication is encrypted (certain medical
calls, etc.) report the communication as '[Caller ID]: secure
communications.' or something of the sort. That demonstrates that it's not
just the system having a moment, but that the communication is not
accessible in this instance." OP25 skips encrypted calls, so nothing of
them reaches the audio stream, and the line said "Quiet" through each.

Proves:

- /api/p25/secure gives the OP25 monitor's encrypted calls of the last
  two minutes, the unit's clock and the site OP25 is on; without OP25, a
  404.
- In a real browser, with the P25 audio switch on: an encrypted call
  going now shows as "<talkgroup>: secure communications", with its
  talkgroup number and the radio heard, after the site OP25 is on (as
  every line does: Scott, 2026-12-12), in the warning color; it does
  not turn the station down, since there is no sound to make room for;
  it stays the call's length and a hold more, then the line goes back to
  "Quiet" with the call's time as the last call. An encrypted call that
  was already over when the switch went on is not news, and is not shown.

It fails, rather than skips, when no Chromium or Chrome is on the machine.
"""

import json
import logging
import threading
import time
import urllib.error
import urllib.request

from _check import check, finish

import _browser
from sitrep import config, op25, server
from sitrep.events import Store

logging.disable(logging.CRITICAL)


def ch(tgid, tag, enc=0, src=0):
    return {"freq": 851012500, "tgid": tgid, "system": "Demo P25", "tag": tag, "srcaddr": src,
            "srctag": "", "encrypted": enc, "emergency": 0}


def answer(*chans):
    upd = {"json_type": "channel_update", "channels": [str(i) for i in range(len(chans))]}
    for i, c in enumerate(chans):
        upd[str(i)] = c
    # The site OP25 is on, which the now-playing line names: by its numbers,
    # with no site export here.
    return [{"json_type": "trunk_update", "1": {"top_line": "Site 5.18", "system": "MN ARMER", "rfid": 5, "stid": 18}},
            upd]


skew = {"s": 0.0}
script = []
mon = op25.Monitor("http://op25.test", Store(), clock=lambda: time.time() + skew["s"],
                   getter=lambda url: script.pop(0),
                   talkgroups=[{"tgid": 2001, "label": "North EMS Dispatch"}])


def poll(ans, at_skew=0.0):
    skew["s"] = at_skew
    script.append(ans)
    mon.poll()
    skew["s"] = 0.0


def serve(sources):
    port = _browser._free_port()
    httpd = server.SitrepServer(("127.0.0.1", port), Store(station=(46.6, -94.3)), sources, config.load(None))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d/" % port


httpd, base = serve([])
try:
    urllib.request.urlopen(base + "api/p25/secure", timeout=5)
    code = 200
except urllib.error.HTTPError as e:
    code = e.code
check("without OP25: no encrypted calls to give", code, 404)
httpd.shutdown()
httpd.server_close()

# One already over, 30 s ago: not news to a display switched on now.
poll(answer(ch(2002, "Old Ops", enc=1, src=5501)), at_skew=-30)
poll(answer(), at_skew=-29)
httpd, base = serve([mon])
got = json.loads(urllib.request.urlopen(base + "api/p25/secure", timeout=5).read())
check("/api/p25/secure: the encrypted calls lately, and the unit's clock",
      ([c["tgid"] for c in got["calls"]], abs(got["now"] - time.time()) < 2), ([2002], True))
check("  and the site OP25 is on, for the now-playing line", got.get("site"),
      {"id": "5.18", "system": "MN ARMER", "name": None, "county": None})

# An encrypted call going on while the page watches, for about 4 s. It
# starts once the page is asking: a page slow to load (Chromium on the Pi)
# joins a call partway through, and rightly shows only what is left of it.
stop = threading.Event()
asking = threading.Event()
real_secure = httpd.p25_secure


def secure_asked():
    asking.set()
    return real_secure()


httpd.p25_secure = secure_asked


def on_air():
    asking.wait(60)
    time.sleep(0.5)
    for _ in range(5):
        poll(answer(ch(2001, "North EMS", enc=1, src=4401)))
        time.sleep(0.8)
    while not stop.is_set():
        poll(answer())
        time.sleep(1.0)


PAGE = """
new Promise(async resolve => {
  const nap = (ms = 100) => new Promise(r => setTimeout(r, ms));
  for (let i = 0; i < 60 && !(settings && document.getElementById("nowplaying")); i++) await nap();
  const out = { seen: [] };
  nowSet(true);
  const bar = document.getElementById("nowplaying");
  const text = () => bar.querySelector(".np-tag").textContent;
  for (let i = 0; i < 100 && !/secure/.test(text()); i++) { out.seen.push(text()); await nap(); }
  out.secure = [bar.querySelector(".np-state").textContent, text(), bar.classList.contains("secure"),
                bar.classList.contains("on"), /^MN ARMER 5\.18 · TG 2001 · radio 4401 · /.test(bar.querySelector(".np-meta").textContent),
                stationBusy()];
  out.title = bar.title;
  const shown = Date.now();
  for (let i = 0; i < 200 && /secure/.test(text()); i++) { await nap(); }
  out.lasted_s = Math.round((Date.now() - shown) / 1000);
  out.after = [text(), bar.classList.contains("secure"), /^MN ARMER 5\.18 · last call /.test(bar.querySelector(".np-meta").textContent)];
  out.seen = [...new Set(out.seen)];
  resolve(JSON.stringify(out));
})
"""

check("chromium is on this machine", bool(_browser.available()), True)
if _browser.available():
    t = threading.Thread(target=on_air, daemon=True)
    t.start()
    try:
        got = json.loads(_browser.evaluate(base, PAGE, settle=0.5) or "{}")
    finally:
        stop.set()
        t.join(5)
        httpd.shutdown()
        httpd.server_close()
    check("an encrypted call: its talkgroup, said to be secure, in the warning color, the radio heard, the site first",
          (got.get("secure") or [])[:5], ["Secure", "North EMS Dispatch: secure communications", True, False, True])
    check("  the line's tooltip names the site", got.get("title"),
          "What the P25 audio is playing now, from MN ARMER site 5.18")
    check("  it does not turn the station down: no sound to make room for", (got.get("secure") or [None] * 6)[5], False)
    check("  shown for the call and a hold more, a few seconds, not a moment nor for ever",
          3 <= (got.get("lasted_s") or 0) <= 15, True)
    check("  then the line is quiet again, with the call as the last call", got.get("after"), ["Quiet", False, True])
    check("the one already over when the switch went on was not shown",
          any("Old Ops" in s for s in got.get("seen") or []), False)

finish()
