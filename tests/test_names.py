"""The names the voices say: the pronunciation table and the Names page.

Scott, 2026-12-17: "Ryan needs to recognize and properly enunciate
Spanish words that are used in English and American names", and others,
"quite likely Anishinabe", "possibly Lakota, as well". No rule does
that; a table of names does, each judged by ear. Proves, with no voice
program and no network (the voice here is a stand-in that returns the
text it was given):

- The table that comes with SITREP holds Del Norte as Scott chose it by
  ear, with no hyphen, and it is said so wherever the name stands.
- A unit's own table wins over SITREP's, a respelling for one state is
  said only in that state's alerts, the longest name wins, and a bad line
  silences nothing else.
- The list of names to hear is whole: every name once, in a known group,
  with a state the voice knows.
- A name is said in an alert's line, as the table has it or as the
  respelling being tried; what is not a name is refused.
- A mark and a respelling are kept on the unit, used at once, and taken
  away again; the demo keeps nothing.
- Only a display that may change settings hears and changes names; a
  request from another site is refused.
- The page itself, when there is a Chromium: a name marked wrong with a
  respelling shows as this unit's own.
"""

import csv
import json
import socket
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))

from _check import check, finish  # noqa: E402
from sitrep import config, names, server, voice  # noqa: E402
from sitrep.events import Store  # noqa: E402

say = voice.spoken
voice.use_names(None)

check("the table that comes with SITREP: Del Norte as Scott chose it by ear, no hyphen in it",
      [(r["name"], r["say"], r["where"]) for r in voice.names()], [("Del Norte", "Del Norté", "sitrep")])
check("  said so in an alert, whatever its case, and not inside another word",
      [say({"title": "High Surf Advisory", "place": "Coastal Del Norte; Southwestern Humboldt", "states": ["CA"],
            "source": "nws"}), voice.for_the_ear("DEL  NORTE County"), voice.for_the_ear("Del Nortean")],
      ["High Surf Advisory. Coastal Del Norté; Southwestern Humboldt, in California", "Del Norté County",
       "Del Nortean"])
check("  every line of it is a name and a respelling the voice can be given",
      len(voice.read_names(voice.PRONOUNCE)),
      sum(1 for _ in csv.DictReader(voice.PRONOUNCE.open(encoding="utf-8", newline=""))))

tmp = Path(tempfile.mkdtemp(prefix="sitrep-names-"))
own = tmp / "own.csv"
own.write_text("name,say,state,note\n"
               "Del Norte,Del Nortay,,the unit's own\n"
               "Lac,Lack,,\n"
               "Lac qui Parle,Lack kee Parl,,\n"
               "Pierre,Peer,SD,the capital\n"
               "<b>,x,,not a name\n"
               "Nobody,,,no respelling\n"
               "Somewhere,Sumwhere,ZZ,no such state\n"
               "Doña Ana,Donya Anna,,\n", encoding="utf-8")
voice.use_names(own)
check("a unit's own table wins over SITREP's for the same name",
      voice.for_the_ear("Del Norte"), "Del Nortay")
check("  the longest name wins, and a name with a letter English lacks is found",
      [voice.for_the_ear("Lac qui Parle; Fond du Lac"), voice.for_the_ear("Doña Ana")],
      ["Lack kee Parl; Fond du Lack", "Donya Anna"])
check("  a respelling for one state is said only in that state's alerts",
      [say({"title": "Flood Watch", "place": "Pierre", "states": [st], "source": "nws"}) for st in ("SD", "LA")],
      ["Flood Watch. Peer, in South Dakota", "Flood Watch. Pierre, in Louisiana"])
check("  a line that is no name, has no respelling or names no state is passed over, the rest kept",
      sorted(r["name"] for r in voice.names()), ["Del Norte", "Doña Ana", "Lac", "Lac qui Parle", "Pierre"])
voice.use_names(tmp / "not-there.csv")
check("  a table that is not there is no table: SITREP's own still speaks",
      voice.for_the_ear("Del Norte"), "Del Norté")

rows = list(csv.DictReader(names.TO_HEAR.open(encoding="utf-8", newline="")))
keys = [voice._key(r["name"]) for r in rows]
check("the names to hear: each once, in a known group, with a state the voice knows, and each a name",
      (len(keys) == len(set(keys)), {r["group"] for r in rows} <= set(names.GROUPS),
       all(r["state"] in voice.STATES for r in rows), all(voice.NAME_OK.match(r["name"]) for r in rows),
       len(rows) > 300), (True, True, True, True, True))

book = names.Names(tmp / "state", clock=lambda: 1797530400.0)     # midday of 2026-12-17, wherever the test runs
check("a name is said in an alert's line: as the table has it, as a respelling tried, and as written",
      [book.line("Mille Lacs", "MN"), book.line("Mille Lacs", "MN", "Mill Lacks"), book.line("Del Norte", "CA"),
       book.line("Del Norte", "CA", "Del Norte"), book.line("  Mille   Lacs ", "")],
      ["Frost Advisory. Mille Lacs, in Minnesota", "Frost Advisory. Mill Lacks, in Minnesota",
       "Frost Advisory. Del Norté, in California", "Frost Advisory. Del Norte, in California",
       "Frost Advisory. Mille Lacs"])


def refused(f, *a):
    try:
        f(*a)
    except names.Refused as e:
        return str(e)[:22]
    return None


check("  what is not a name is not said: no marks a voice program might take for its own, no long text",
      [refused(book.line, "<speak>", "MN") is not None, refused(book.line, "Anoka", "MN", "x" * 61) is not None,
       refused(book.line, "Anoka", "MN", "[[ a ]]") is not None, refused(book.line, "", "MN") is not None],
      [True, True, True, True])

book.save("Mille Lacs", "wrong", "Mill Lacks", "192.168.1.20")
book.save("Anoka", "right")
listing = {n["name"]: n for n in book.listing()["names"]}
check("a mark and a respelling are kept, and shown with where the respelling is from",
      [(listing[n]["mark"], listing[n]["say"], listing[n]["where"]) for n in ("Mille Lacs", "Anoka", "Del Norte",
                                                                             "Aitkin")],
      [("wrong", "Mill Lacks", "unit"), ("right", "", ""), ("", "Del Norté", "sitrep"), ("", "", "")])
check("  and used at once, in any alert",
      say({"title": "Winter Storm Warning", "place": "North Mille Lacs; Kanabec", "states": ["MN"], "source": "nws"}),
      "Winter Storm Warning. North Mill Lacks; Kanabec, in Minnesota")
kept = list(csv.DictReader((tmp / "state" / "pronounce.csv").open(encoding="utf-8", newline="")))
check("  the unit's own table says who chose it and when",
      [(r["name"], r["say"], r["note"]) for r in kept],
      [("Mille Lacs", "Mill Lacks", "heard and chosen on the Names page, 2026-12-17, from 192.168.1.20")])
check("  another Names over the same folder, as after a restart, has them still",
      [n["mark"] for n in names.Names(tmp / "state").listing()["names"] if n["name"] in ("Mille Lacs", "Anoka")],
      ["right", "wrong"])
book.save("Del Norte", "wrong", "Del Nortay")
check("  the unit's own respelling of a name SITREP has wins, and Clear gives SITREP's back",
      (voice.for_the_ear("Del Norte"), book.save("Del Norte", ""), voice.for_the_ear("Del Norte"))[::2],
      ("Del Nortay", "Del Norté"))
book.save("Mille Lacs", "right")
check("  marked right after all: the unit's respelling is taken away",
      (voice.for_the_ear("Mille Lacs"), [r["name"] for r in voice.read_names(tmp / "state" / "pronounce.csv")]),
      ("Mille Lacs", []))
check("  refused: a mark that is none, a respelling with no wrong, a respelling that is no name",
      [refused(book.save, "Anoka", "maybe") is not None, refused(book.save, "Anoka", "right", "Uh Noka") is not None,
       refused(book.save, "Anoka", "wrong", "<x>") is not None], [True, True, True])
demo = names.Names(None)
check("the demo keeps nothing, and still says a name",
      (refused(demo.save, "Anoka", "right"), demo.listing()["keeps"], demo.line("Anoka", "MN")),
      ("the demo keeps nothing", False, "Frost Advisory. Anoka, in Minnesota"))


# --- the server ---

class Stand:
    """A voice that returns what it was given, and in which voice."""
    alert = Path("ryan")

    def alert_problem(self):
        return ""

    def wav(self, text, alert=False):
        return (("alert: " if alert else "first: ") + text).encode()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def serve(allow=None, speaker=Stand(), book=None):
    cfg = config.load(None)
    if allow is not None:
        cfg["settings"]["allow_from"] = allow
    httpd = server.SitrepServer(("127.0.0.1", free_port()), Store(), [], cfg, voice=speaker, names=book)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, "http://127.0.0.1:%d" % httpd.server_address[1]


def ask(url, body=None, headers=None):
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(),
                                 headers=dict({"Content-Type": "application/json"} if body is not None else {},
                                              **(headers or {})))
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


book = names.Names(tmp / "served")
httpd, base = serve(book=book)
code, body = ask(base + "/api/names")
got = json.loads(body)
check("the unit's own display is given the names, and told there are two voices",
      (code, got["may"], got["voice"], got["voices"], got["keeps"], len(got["names"]) > 300),
      (200, True, True, ["alert", "first"], True, True))
check("  a name said: the alerts' voice unless the first is asked for, the table's respelling or the one tried",
      [ask(base + "/api/names/say?name=Del%20Norte&state=CA")[1].decode(),
       ask(base + "/api/names/say?name=Del%20Norte&state=CA&say=Del%20Nort&voice=first")[1].decode()],
      ["alert: Frost Advisory. Del Norté, in California", "first: Frost Advisory. Del Nort, in California"])
check("  what is not a name is refused, not said",
      ask(base + "/api/names/say?name=%3Cspeak%3E")[0], 400)
code, body = ask(base + "/api/names", {"name": "Wabasha", "mark": "wrong", "say": "Wah buh shaw"})
check("  a respelling sent is kept, and the answer is the list with it in",
      (code, [(n["mark"], n["say"], n["where"]) for n in json.loads(body)["names"] if n["name"] == "Wabasha"]),
      (200, [("wrong", "Wah buh shaw", "unit")]))
check("  a request from another site's page is refused, and nothing kept",
      (ask(base + "/api/names", {"name": "Anoka", "mark": "right"}, {"Origin": "http://elsewhere.example"})[0],
       [n["mark"] for n in book.listing()["names"] if n["name"] == "Anoka"]), (403, [""]))
check("  a bad mark is said to be one", ask(base + "/api/names", {"name": "Anoka", "mark": "perhaps"})[0], 400)
httpd.shutdown()

httpd, base2 = serve(allow=["10.9.9.9"], book=book)
check("a display that may not change settings: no names, nothing said, nothing kept",
      (json.loads(ask(base2 + "/api/names")[1])["may"], ask(base2 + "/api/names/say?name=Anoka")[0],
       ask(base2 + "/api/names", {"name": "Anoka", "mark": "right"})[0]), (False, 403, 403))
httpd.shutdown()
httpd, base3 = serve(speaker=None, book=book)
got = json.loads(ask(base3 + "/api/names")[1])
check("a unit with no voice: the names are listed, and it says why none can be heard",
      (got["may"], got["voice"], "no voice" in got["why"], ask(base3 + "/api/names/say?name=Anoka")[0]),
      (True, False, True, 404))
httpd.shutdown()
httpd, base4 = serve(book=None)
check("a SITREP built with no list of names says so",
      (json.loads(ask(base4 + "/api/names")[1])["may"], ask(base4 + "/api/names/say?name=Anoka")[0]), (False, 403))
httpd.shutdown()


# --- the page ---

import _browser  # noqa: E402

if not _browser.available():
    print("skipped: no Chromium here, so the Names page is not looked at")
else:
    book = names.Names(tmp / "page")
    httpd, base = serve(book=book)
    LOOK = """
new Promise(async resolve => {
  const nap = ms => new Promise(r => setTimeout(r, ms || 150));
  const rows = () => [...document.querySelectorAll(".row")];
  for (let i = 0; i < 60 && !rows().length; i++) await nap();
  const row = name => rows().find(r => r.querySelector(".name").firstChild.textContent === name);
  const btn = (r, t) => [...r.querySelectorAll("button")].find(b => b.textContent.includes(t));
  const out = { count: document.getElementById("count").textContent,
                groups: [...document.querySelectorAll("h2")].map(e => e.firstChild.textContent.trim()).length,
                links: document.querySelectorAll("main a").length,
                voices: !document.getElementById("voice-pick").hidden };
  btn(row("Kandiyohi"), "Wrong").click();
  await nap();
  const input = row("Kandiyohi").querySelector("input");
  out.starts = input.value;
  input.value = "Kandy yo high";
  btn(row("Kandiyohi"), "Keep this").click();
  for (let i = 0; i < 40 && row("Kandiyohi"); i++) await nap();
  out.gone = !row("Kandiyohi");
  const show = document.getElementById("show");
  show.value = "wrong"; show.onchange();
  await nap();
  out.wrong = rows().map(r => r.innerText.replace(/\\s+/g, " "));
  out.count2 = document.getElementById("count").textContent;
  resolve(JSON.stringify(out));
})
"""
    seen = json.loads(_browser.evaluate(base + "/names.html", LOOK, 1000, 800) or "{}")
    check("the page: the names in their groups, both voices to choose from, no link out of the unit",
          (seen.get("count"), seen.get("groups"), seen.get("links"), seen.get("voices")),
          ("0 of 410 heard, 0 wrong", 5, 0, True))
    check("  a name marked wrong opens with its own spelling, and kept, leaves the not-yet-heard",
          (seen.get("starts"), seen.get("gone")), ("Kandiyohi", True))
    check("  and is shown among the wrong with its respelling, this unit's own",
          (seen.get("wrong"), seen.get("count2")),
          (["▶ Hear KandiyohiMN said as Kandy yo high (this unit's own) ✗ wrong Right Change Clear"],
           "1 of 410 heard, 1 wrong"))
    check("  the unit kept it", voice.for_the_ear("Kandiyohi County"), "Kandy yo high County")
    httpd.shutdown()

voice.use_names(None)
finish()
