"""The Settings dialog's rings are in the unit the operator chose.

The rings (Local, Regional, National) are kept in kilometers in
sitrep.toml, and the dialog showed and took them in kilometers whatever
"Distances in" said (Scott, 2026-12-30: "when the user selects miles,
the program still only recognizes km inputs for zone settings"). Proves,
in a real browser against a real settings file:

- With miles chosen the three rings are shown in miles and labeled so.
- Saved with nothing touched, nothing is written: 1,000 km is shown as
  621 miles, and 621 miles turned back would be 999 km, a change nobody
  made.
- A ring typed in miles is written to the file in kilometers, and the
  rings left alone are not rewritten.
- Choosing kilometers in the dialog turns the fields and their labels to
  kilometers at once, and choosing miles again turns them back, with a
  ring nobody typed in still exactly what the file holds.
- A ring typed with kilometers chosen is written as typed.
"""

import json
import shutil
import tempfile
import threading
import tomllib
from pathlib import Path

from _check import check, finish

import _browser
from sitrep import config, server, settings
from sitrep.events import Store

HERE = Path(__file__).resolve().parent.parent
tmp = Path(tempfile.mkdtemp())
path = tmp / "sitrep.toml"
path.write_text('[station]\nlat = 41.5868\nlon = -93.6250\n\n[display]\nunits = "mi"\nlocal_km = 150\n'
                'regional_km = 1000\nnational_km = 2500\n', encoding="utf-8")
ed = settings.Editor(path, HERE / "sitrep.example.toml")
port = _browser._free_port()
httpd = server.SitrepServer(("127.0.0.1", port), Store(station=(41.5868, -93.6250)), [], config.load(path),
                            editor=ed, restart=False)
threading.Thread(target=httpd.serve_forever, daemon=True).start()
base = "http://127.0.0.1:%d/" % port


def rings():
    d = tomllib.loads(path.read_text(encoding="utf-8"))["display"]
    return d["units"], d["local_km"], d["regional_km"], d["national_km"]


PAGE = """(async () => {
  const until = async (what) => { for (let i = 0; i < 100 && !what(); i++) await new Promise(r => setTimeout(r, 50)); };
  const v = (id) => document.getElementById(id).value;
  const shown = () => ({ rings: [v("s-local"), v("s-regional"), v("s-national")],
                        unit: [...document.querySelectorAll(".s-dist-unit")].map(s => s.textContent) });
  const type = (id, text) => { document.getElementById(id).value = text; };
  const choose = (unit) => { const s = document.getElementById("s-units"); s.value = unit;
                             s.dispatchEvent(new Event("change")); };
  const file = async () => (await (await fetch("api/config", { cache: "no-store" })).json()).values;
  const out = {};
  await until(() => typeof setup !== "undefined" && setup && setup.can_edit !== undefined);
  await openSetup(null);
  out.miles = shown();
  await saveSetup();
  out.untouched = await file();
  await openSetup(null);
  type("s-local", "100");
  await saveSetup();
  out.typed = await file();
  await openSetup(null);
  out.again = shown();
  choose("km");
  out.km = shown();
  choose("mi");
  out.back = shown();
  choose("km");
  type("s-national", "3000");
  await saveSetup();
  out.typedKm = await file();
  return JSON.stringify(out);
})()"""

if _browser.available():
    got = json.loads(_browser.evaluate(base, PAGE, width=1280, height=900) or "{}")
    pick = lambda v: None if v is None else [v["display.units"], v["display.local_km"], v["display.regional_km"],
                                             v["display.national_km"]]
    check("with miles chosen the rings are shown in miles, and labeled so",
          got.get("miles"), {"rings": ["93", "621", "1553"], "unit": ["miles", "miles", "miles"]})
    check("saved with nothing touched, the file's rings are as they were",
          pick(got.get("untouched")), ["mi", 150, 1000, 2500])
    check("a ring typed in miles is written in kilometers, the others left exactly alone",
          pick(got.get("typed")), ["mi", 161, 1000, 2500])
    check("and reads back as the miles typed", (got.get("again") or {}).get("rings"), ["100", "621", "1553"])
    check("choosing kilometers turns the fields and their labels to kilometers at once",
          got.get("km"), {"rings": ["161", "1000", "2500"], "unit": ["km", "km", "km"]})
    check("choosing miles again turns them back", got.get("back"),
          {"rings": ["100", "621", "1553"], "unit": ["miles", "miles", "miles"]})
    check("a ring typed with kilometers chosen is written as typed, with the choice",
          pick(got.get("typedKm")), ["km", 161, 1000, 3000])
    check("the file itself holds it", rings(), ("km", 161, 1000, 3000))
else:
    check("a browser to try the page in (chromium or chrome on PATH)", False, True)

httpd.shutdown()
shutil.rmtree(tmp, ignore_errors=True)
finish()
