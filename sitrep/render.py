"""Render a SITREP record as a phone page (HTML) or Markdown.

Two depths from one record:
  brief  bottom line, what moved (anchor verse, a few lines, how to stand),
         prayer, the closing word. One calm page, for anyone.
  full   all of that, plus every passage with KJV and WEB where they part
         ways, the positions taken and their status, and every item cited.

Verses come from bible.py and responses from watch.toml at render time, so
an approved position shows as approved on old reports too.
"""

import html
import re
from datetime import datetime, timezone

from . import bible, config
from .logs import log

_SUPPLIED = re.compile(r"\[([^\]]+)\]")


def _local(iso):
    return datetime.fromisoformat(iso).astimezone() if iso else None


def _when(iso):
    d = _local(iso)
    return d.strftime("%a %d %b %Y, %H:%M %Z").strip() if d else "unknown"


def age(iso, now=None):
    if not iso:
        return "never"
    secs = ((now or datetime.now(timezone.utc)) - datetime.fromisoformat(iso)).total_seconds()
    if secs < 90:
        return "just now"
    if secs < 5400:
        return "%d min ago" % (secs // 60)
    if secs < 172800:
        return "%d hrs ago" % (secs // 3600)
    return "%d days ago" % (secs // 86400)


def _verse_html(ref, version="KJV"):
    t = bible.text(ref, version)
    if t is None:
        return '<span class="muted">(verse text not loaded: run --setup)</span>'
    t = html.escape(t)
    return _SUPPLIED.sub(r"<i>\1</i>", t) if version == "KJV" else t


def _verse_md(ref, version="KJV"):
    t = bible.text(ref, version)
    if t is None:
        return "_(verse text not loaded: run --setup)_"
    return _SUPPLIED.sub(r"_\1_", t) if version == "KJV" else t


_unknown_keys = set()


def _context(record):
    """Watch points, closing word and positions, as configured now. A record
    may name a watch point since removed from watch.toml; it is skipped with
    one warning rather than breaking every view of that SITREP."""
    watch, close = config.watch()
    points = {w["key"]: w for w in watch}
    for w in record.get("watch", []):
        if w["key"] not in points and w["key"] not in _unknown_keys:
            _unknown_keys.add(w["key"])
            log.warning("SITREP %s names watch point %r, which watch.toml no longer has; it is not shown",
                        record.get("identification", {}).get("report_number"), w["key"])
    return points, close, config.passages()


# ------------------------------------------------------------------ HTML

CSS = """
:root{--bg:#faf8f4;--fg:#1f1d1a;--muted:#6b665d;--rule:#e2ddd3;--card:#fff;--accent:#7a4e1d;--doing:#2f6b3a;
--quote:#f3efe6;--badge:#efe7d6;--warn:#8a5a00}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#171614;--fg:#ece8e1;--muted:#a39d92;
--rule:#34312c;--card:#201e1b;--accent:#d9a066;--doing:#8fc79a;--quote:#26231f;--badge:#3a3328;--warn:#e0b25a}}
:root[data-theme="dark"]{--bg:#171614;--fg:#ece8e1;--muted:#a39d92;--rule:#34312c;--card:#201e1b;--accent:#d9a066;
--doing:#8fc79a;--quote:#26231f;--badge:#3a3328;--warn:#e0b25a}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:17px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:680px;margin:0 auto;padding:16px 16px 48px}
header{border-bottom:2px solid var(--fg);padding-bottom:10px;margin-bottom:18px}
h1{font-size:1.5rem;margin:0;letter-spacing:.04em}
h2{font-size:1.05rem;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);margin:30px 0 8px;
border-bottom:1px solid var(--rule);padding-bottom:4px}
h3{font-size:1.15rem;margin:22px 0 6px}
.doing h3{color:var(--doing)}
.meta{color:var(--muted);font-size:.9rem}
.meta b{color:var(--fg)}
.badge{display:inline-block;background:var(--badge);border-radius:4px;padding:1px 7px;font-size:.78rem;
color:var(--fg);vertical-align:middle}
.badge.warn{color:var(--warn)}
.bottom{font-size:1.08rem;background:var(--card);border-left:4px solid var(--accent);padding:12px 14px;margin:0}
blockquote{margin:8px 0;padding:10px 14px;background:var(--quote);border-radius:6px;
font-family:Georgia,"Times New Roman",serif;font-size:1.02rem}
blockquote .ref{display:block;font-family:system-ui,sans-serif;font-size:.8rem;color:var(--muted);margin-top:4px}
.web{margin-top:6px;padding-top:6px;border-top:1px dashed var(--rule)}
.position{font-size:.92rem;margin:6px 0 0}
.gloss{font-size:.85rem;color:var(--muted);margin:4px 0 0}
ul{padding-left:20px;margin:6px 0}
li{margin:5px 0}
.src{color:var(--muted);font-size:.85rem}
a{color:var(--accent)}
.stand{margin:8px 0 0;padding:8px 12px;border-left:3px solid var(--doing);font-size:.98rem}
.stand b{color:var(--doing)}
.quiet{color:var(--muted);font-size:.95rem}
.muted{color:var(--muted)}
footer{margin-top:36px;border-top:1px solid var(--rule);padding-top:10px;color:var(--muted);font-size:.82rem}
nav a{margin-right:14px}
form{display:inline}
button{font:inherit;font-size:.85rem;background:var(--badge);color:var(--fg);border:1px solid var(--rule);
border-radius:5px;padding:3px 10px;cursor:pointer}
details summary{cursor:pointer;color:var(--muted);font-size:.9rem}
table.geo{border-collapse:collapse;width:100%;font-size:.9rem;margin:6px 0}
table.geo td,table.geo th{border-bottom:1px solid var(--rule);padding:4px 6px;text-align:left;vertical-align:top}
table.geo th{color:var(--muted);font-weight:600}
.flashbar{background:var(--badge);border-left:4px solid var(--warn);padding:8px 12px;margin:10px 0}
.flash header{border-bottom-color:var(--warn)}
.flash h1{color:var(--warn)}
"""


def _quote_html(ref, entry, full):
    e = html.escape
    out = ['<blockquote>', _verse_html(ref), '<span class="ref">%s (KJV)</span>' % e(bible.label(ref))]
    if entry and entry.get("kind") in ("translation", "text"):
        out.append('<div class="web">%s<span class="ref">%s (WEB)</span></div>' % (_verse_html(ref, "WEB"),
                                                                                    e(bible.label(ref))))
    out.append("</blockquote>")
    if entry:
        kind = entry.get("kind")
        if kind == "archaism":
            out.append('<p class="gloss">%s</p>' % e(entry["gloss"]))
        elif kind in ("translation", "text"):
            status = entry.get("status", "draft")
            badge = ('<span class="badge">approved%s</span>' % (" &middot; " + e(entry["by"]) if entry.get("by") else "")
                     if status == "approved" else '<span class="badge warn">%s</span>' % e(status))
            pos = entry.get("position", "")
            if not full:
                pos = pos.split(". ")[0].rstrip(".") + "."
            out.append('<p class="position"><b>Our reading:</b> %s %s</p>' % (e(pos), badge))
            if full:
                out.append('<p class="gloss">Where they differ: %s%s</p>' % (
                    e(entry.get("differs", "")), (" Original: " + e(entry["greek"])) if entry.get("greek") else ""))
    return "".join(out)


def _cite_html(record, ids, testimony=False):
    e = html.escape
    bits = []
    for iid in ids:
        it = record["items"].get(str(iid))
        if not it:
            continue
        tag = "testimony: " if testimony and it["kind"] == "ministry" else ""
        also = (", also " + ", ".join(e(a) for a in it["also"][:3])) if it["also"] else ""
        bits.append('<a href="%s">%s%s</a>%s' % (e(it["url"]), tag, e(it["source"]), also))
    return '<span class="src"> &mdash; %s</span>' % "; ".join(bits) if bits else ""


def html_page(record, full=False, notice=None, collection=None, flashes=None, page_alert=False):
    if record["identification"].get("report_type") == "flash":
        return flash_html(record, notice=notice, page_alert=page_alert)
    e = html.escape
    points, close, positions = _context(record)
    ident, timing = record["identification"], record["timing"]
    digest = record["mode"] != "claude"
    out = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           '<title>SITREP %d</title><style>%s</style></head><body><main>' % (ident["report_number"], CSS)]
    out.append('<header><h1>SITREP No. %d</h1><div class="meta">%s &middot; <b>As of %s</b> (%s)<br>'
               'Next SITREP due %s%s</div>' % (
                   ident["report_number"], e(ident["report_type"].title()), e(_when(timing["issued_at"])),
                   e(age(timing["issued_at"])), e(_when(timing["next_report_due"])),
                   ' &middot; <span class="badge warn">offline digest</span>' if digest else ""))
    out.append(_nav(flashes))
    if notice:
        out.append('<p class="badge">%s</p>' % e(notice))
    for f in flashes or []:
        out.append('<p class="flashbar"><a href="/report/%d"><b>FLASH</b> %s</a> &middot; %s</p>' % (
            f["number"], e(f["title"]), e(age(f["issued"]))))

    out.append('<h2>Bottom line</h2><p class="bottom">%s</p>' % e(record["bottom_line"]))
    if digest and record.get("mode_note"):
        out.append('<p class="meta">Not summarized: %s.</p>' % e(record["mode_note"]))

    for group, heading in (("doing", "What God is doing"), ("watch", "What we are watching")):
        rows = [w for w in record["watch"] if points.get(w["key"], {}).get("group") == group]
        moved = [w for w in rows if w["status"] == "moved"]
        quiet = [w for w in rows if w["status"] != "moved"]
        days = next((w.get("lookback_days") for w in moved if w.get("lookback_days")), None)
        out.append('<section class="%s"><h2>%s%s</h2>' % (group, heading, " &middot; past %d days" % days
                                                            if days else ""))
        for w in moved:
            p = points[w["key"]]
            out.append("<h3>%s</h3>" % e(p["title"]))
            out.append(_quote_html(p["anchor"], positions.get(p["anchor"]), full))
            out.append("<ul>")
            bullets = w["bullets"] if full else w["bullets"][:3]
            for b in bullets:
                if digest and b["item_ids"]:
                    it = record["items"].get(str(b["item_ids"][0]))
                    if it is None:
                        log.debug("SITREP %d: bullet cites item %s, not in the record",
                                  ident["report_number"], b["item_ids"][0])
                    text = '<a href="%s">%s</a>' % (e(it["url"]), e(b["text"])) if it else e(b["text"])
                    out.append("<li>%s%s</li>" % (text, _source_only(record, b["item_ids"], group == "doing")))
                else:
                    out.append("<li>%s%s</li>" % (e(b["text"]), _cite_html(record, b["item_ids"], group == "doing")))
            out.append("</ul>")
            out.append('<div class="stand"><b>How to stand.</b> %s<blockquote>%s<span class="ref">%s (KJV)</span>'
                       '</blockquote></div>' % (e(p["respond"]), _verse_html(p["respond_ref"]),
                                                e(bible.label(p["respond_ref"]))))
            if full:
                for ref in p.get("passages", []):
                    out.append(_quote_html(ref, positions.get(ref), True))
                cited = {i for b in w["bullets"] for i in b["item_ids"]}
                rest = [i for i in w["items"] if i not in cited and str(i) in record["items"]]
                if rest:
                    out.append("<details><summary>%d more items filed here</summary><ul>" % len(rest))
                    for iid in rest:
                        it = record["items"][str(iid)]
                        out.append('<li><a href="%s">%s</a>%s</li>' % (e(it["url"]), e(it["title"]),
                                                                      _source_only(record, [iid], group == "doing")))
                    out.append("</ul></details>")
        if quiet:
            out.append('<p class="quiet">No significant change: %s.</p>' % e(
                ", ".join(points[w["key"]]["title"] for w in quiet if w["key"] in points)))
        out.append("</section>")

    if record.get("measures"):
        out.append(_measures_html(record["measures"], full))
    if record.get("geology"):
        out.append(_geology_html(record["geology"], full))
    if record.get("seasons"):
        out.append(_seasons_html(record["seasons"], full))

    if record["prayer"]:
        prayers = record["prayer"] if full else record["prayer"][:6]
        out.append("<h2>Prayer</h2><ul>%s</ul>" % "".join("<li>%s</li>" % e(p) for p in prayers))

    out.append("<h2>%s</h2>" % e(close.get("title", "Look up")))
    for ref in close.get("refs", []):
        out.append(_quote_html(ref, positions.get(ref), full))
    if close.get("word"):
        out.append("<p>%s</p>" % e(close["word"]))

    col = collection or record.get("collection", {})
    fails = col.get("failures") or []
    out.append('<footer>News last collected %s%s. Period covered: %s to %s. '
               'Scripture: KJV and WEB, public domain (ebible.org). Positions marked draft await review.'
               '%s</footer></main></body></html>' % (
                   e(age(col.get("last_ok"))),
                   (" &middot; %d sources unreachable" % len(fails)) if fails else "",
                   e(_when(timing["period_start"])), e(_when(timing["period_end"])),
                   ("<details><summary>Unreachable sources</summary><ul>%s</ul></details>" % "".join(
                       "<li>%s</li>" % e(f) for f in fails)) if fails and full else ""))
    page = "".join(out)
    return page.replace("</main>", _alert_js() + "</main>", 1) if page_alert else page


DOMAIN_NAMES = {"economy": "Trade and money", "food": "Food and water", "heavens": "The heavens",
                "weather": "Storms and weather"}


def _notable(m):
    """Worth a line in the Brief: outside the usual run of its own history,
    or (for measures with no history) anything but quiet."""
    r = m.get("rank")
    if r is not None:
        return r >= 90 or r <= 10
    if m.get("key") == "scales":
        return m.get("value") != "R0 S0 G0"
    if m.get("key") == "tropical":
        return m.get("value") not in ("0", None)
    if m.get("key") == "flares":
        return "X-class" in (m.get("reading") or "")
    if m.get("key") == "kp":
        return m.get("reading") == "storm level"
    return False


def _measure_line(m):
    bits = [m["value"]]
    if m.get("detail"):
        bits.append(m["detail"])
    return "%s: %s%s" % (m["label"], "; ".join(bits), (". " + m["reading"][0].upper() + m["reading"][1:] + ".")
                         if m.get("reading") else ".")


def _stale(m):
    try:
        hours = (datetime.now(timezone.utc) - datetime.fromisoformat(m["fetched"])).total_seconds() / 3600
    except (KeyError, ValueError):
        return ""
    return " (fetched %s)" % age(m["fetched"]) if hours > 30 else ""


def _measures_html(measured, full):
    e = html.escape
    out = ['<section class="geo"><h2>The world, measured</h2>']
    shown = hidden = 0
    for domain, name in DOMAIN_NAMES.items():
        ms = measured.get(domain) or []
        pick = ms if full else [m for m in ms if _notable(m)]
        hidden += len(ms) - len(pick)
        if not pick:
            continue
        shown += len(pick)
        out.append("<h3>%s</h3><ul>" % e(name))
        for m in pick:
            out.append('<li>%s <span class="src">&mdash; <a href="%s">%s</a>, as of %s%s</span></li>' % (
                e(_measure_line(m)), e(m.get("url") or "#"), e(m.get("source", "")), e(str(m.get("as_of") or "?")),
                e(_stale(m))))
        out.append("</ul>")
    if not full and hidden:
        out.append('<p class="quiet">%s%d other measure%s within the usual run of %s own history; see the '
                   'Full report.</p>' % ("" if shown else "Nothing measured is out of the ordinary: ", hidden,
                                         "" if hidden == 1 else "s", "its" if hidden == 1 else "their"))
    out.append('<p class="meta">Each figure is ranked against its own past (&ldquo;higher than 85%% of days in the '
               'past 10 years&rdquo;). A rank says how unusual a value is, not why, and not what comes next.</p>'
               '</section>')
    return "".join(out)


def measures_md(measured, full=False):
    out = ["## The world, measured", ""]
    for domain, name in DOMAIN_NAMES.items():
        ms = [m for m in (measured.get(domain) or []) if full or _notable(m)]
        if ms:
            out += ["**%s**" % name, ""] + ["- %s (%s, %s)" % (_measure_line(m), m.get("source", ""),
                                                                m.get("as_of", "")) for m in ms] + [""]
    return "\n".join(out) + "\n"


def _feast_name(title):
    return title.replace("(CH\u2019\u2019M)", "(intermediate day)").replace("(CH''M)", "(intermediate day)")


def _when_day(iso_day):
    return datetime.fromisoformat(iso_day).strftime("%a %d %b")


def _seasons_html(s, full):
    e = html.escape
    out = ['<section class="seasons"><h2>Times and seasons</h2>']
    t = s["today"]
    if t.get("hebrew"):
        out.append("<p><b>Today:</b> %s%s.</p>" % (e(t["hebrew"]), (" &middot; " + e(", ".join(
            _feast_name(f) for f in t["feasts"]))) if t["feasts"] else ""))
    if s["upcoming"]:
        out.append("<ul>")
        for g in s["upcoming"]:
            span = _when_day(g["first"]) if g["first"] == g["last"] else "%s to %s" % (
                _when_day(g["first"]), _when_day(g["last"]))
            out.append("<li><b>%s</b>%s: %s <span class=\"src\">&mdash; %s</span></li>" % (
                e(g["english"]), " (now)" if g.get("now") else "", e(span), e(bible.label(g["ref"]))))
        out.append("</ul>")
    if s["new_moons"]:
        out.append('<p class="meta">New moons (Rosh Chodesh): %s.</p>' % e(", ".join(
            "%s %s" % (n["month"], _when_day(n["date"])) for n in s["new_moons"])))
    if full:
        out.append(_quote_html("COL 2:16-17", None, False))
    out.append('<p class="meta">For observation only. The feasts are a shadow of things to come; SITREP notes them '
               'and sets no dates by them. A Hebrew day begins at sunset.</p></section>')
    return "".join(out)


def seasons_md(s):
    out = ["## Times and seasons", ""]
    t = s["today"]
    if t.get("hebrew"):
        out.append("Today: %s%s." % (t["hebrew"], (" · " + ", ".join(_feast_name(f) for f in t["feasts"]))
                                     if t["feasts"] else ""))
    for g in s["upcoming"]:
        span = g["first"] if g["first"] == g["last"] else "%s to %s" % (g["first"], g["last"])
        out.append("- **%s**%s: %s (%s)" % (g["english"], " (now)" if g.get("now") else "", span,
                                           bible.label(g["ref"])))
    out.append("\n_For observation only; SITREP sets no dates by the feasts._\n")
    return "\n".join(out)


def _nav(flashes):
    return ('<nav class="meta"><a href="/">Brief</a><a href="/full">Full report</a>%s'
            '<form method="post" action="/refresh"><button>New SITREP</button></form></nav></header>'
            % ('<a href="/flash">Latest FLASH</a>' if flashes else ""))


def _alert_js():
    """The phone page's alert tone. Browsers allow sound only after a tap, so
    the page offers a button; then it checks /api/alert every 30 s and sounds
    for any FLASH newer than the last it knew."""
    return """<p class="meta"><button id="tone">Turn on alert tone</button></p><script>
(function(){var ctx=null,last=null,b=document.getElementById('tone');
function beep(){if(!ctx)return;for(var i=0;i<3;i++){var o=ctx.createOscillator(),g=ctx.createGain();
o.frequency.value=880;o.connect(g);g.connect(ctx.destination);var t=ctx.currentTime+i*0.9;
g.gain.setValueAtTime(0.3,t);g.gain.setValueAtTime(0,t+0.6);o.start(t);o.stop(t+0.6);}}
b.onclick=function(){try{ctx=new (window.AudioContext||window.webkitAudioContext)();b.textContent='Alert tone on';
beep();}catch(e){b.textContent='No sound available';}};
function check(){fetch('/api/alert').then(function(r){return r.json();}).then(function(d){
if(last!==null&&d.latest&&d.latest>last){beep();location.href='/report/'+d.latest;}
last=d.latest||0;}).catch(function(){});}
check();setInterval(check,30000);})();</script>"""


def _geology_html(g, full):
    e = html.escape
    out = ['<section class="geo"><h2>The earth, measured</h2>']
    w30, w365 = g["windows"][0], g["windows"][1]
    out.append('<p>Earthquakes of magnitude 6 and larger, worldwide, against every period of the same length '
               'since %s (USGS catalogue, aftershocks included):</p>' % g["catalog_from"])
    rows = g["windows"] if full else [w30, w365]
    out.append('<table class="geo"><tr><th></th><th>M6+</th><th>typical</th><th>M7+</th><th>typical</th>'
               '<th>reading</th></tr>')
    for w in rows:
        out.append('<tr><td>%s</td><td>%d</td><td>%s</td><td>%d</td><td>%s</td><td>%s</td></tr>' % (
            e(w["window"]), w["m6"], w["m6_typical"], w["m7"], w["m7_typical"], e(w["m6_label"])))
    out.append("</table>")
    if w365.get("largest"):
        big = w365["largest"]
        out.append('<p class="meta">Largest in the past 365 days: M%.1f, %s. Energy released over the year: '
                   '%s&times; a typical year (%s).</p>' % (big["mag"], e(big["place"]), w365["energy_ratio"],
                                                          e(w365["energy_label"])))
    notable = [a for a in g["arcs"] if a["label"] != "within the normal range"]
    arcs = g["arcs"] if full else notable
    if arcs:
        out.append('<p>%s</p><table class="geo"><tr><th>Arc (past 365 days)</th><th>M6+</th><th>typical</th>'
                   '<th>reading</th></tr>' % ("Ring of Fire, arc by arc:" if full else
                                              "Arcs outside their normal range:"))
        for a in arcs:
            out.append('<tr><td>%s</td><td>%d</td><td>%s</td><td>%s</td></tr>' % (
                e(a["arc"]), a["m6"], a["typical"], e(a["label"])))
        out.append("</table>")
    out.append('<p class="meta">%d%% of the past year&rsquo;s M6+ earthquakes were on the Ring of Fire. A reading '
               'is the rank among the same windows since %s: &ldquo;above the normal range&rdquo; is the top '
               'fifth, &ldquo;well above&rdquo; the top twentieth. Newest event in the catalogue: %s.</p></section>'
               % (g["ring_share_365"], g["catalog_from"], e(age(g["catalog_newest"]))))
    return "".join(out)


def geology_md(g, full=False):
    if not g:
        return ""
    out = ["## The earth, measured", "",
           "M6+ earthquakes worldwide against every same-length period since %s (USGS, aftershocks included):"
           % g["catalog_from"], "", "| | M6+ | typical | M7+ | typical | reading |", "|---|---|---|---|---|---|"]
    for w in (g["windows"] if full else g["windows"][:2]):
        out.append("| %s | %d | %s | %d | %s | %s |" % (w["window"], w["m6"], w["m6_typical"], w["m7"],
                                                        w["m7_typical"], w["m6_label"]))
    arcs = g["arcs"] if full else [a for a in g["arcs"] if a["label"] != "within the normal range"]
    if arcs:
        out += ["", "| Arc (past 365 days) | M6+ | typical | reading |", "|---|---|---|---|"]
        out += ["| %s | %d | %s | %s |" % (a["arc"], a["m6"], a["typical"], a["label"]) for a in arcs]
    return "\n".join(out) + "\n"


def flash_html(record, notice=None, page_alert=False):
    e = html.escape
    points, close, positions = _context(record)
    ident, timing = record["identification"], record["timing"]
    p = points.get(record.get("watch_key"))
    out = ['<!doctype html><html lang="en"><head><meta charset="utf-8">',
           '<meta name="viewport" content="width=device-width,initial-scale=1">',
           '<title>FLASH SITREP %d</title><style>%s</style></head><body><main class="flash">' % (
               ident["report_number"], CSS)]
    out.append('<header><h1>FLASH SITREP No. %d</h1><div class="meta"><b>%s</b><br>As of %s (%s)%s</div>' % (
        ident["report_number"], e(ident["incident_name"]), e(_when(timing["issued_at"])),
        e(age(timing["issued_at"])),
        ' &middot; <span class="badge warn">facts only</span>' if record["mode"] == "flash-facts" else ""))
    out.append(_nav([1]))
    if notice:
        out.append('<p class="badge">%s</p>' % e(notice))
    out.append('<h2>Bottom line</h2><p class="bottom">%s</p>' % e(record["bottom_line"]))
    out.append('<h2>The event</h2><table class="geo">%s</table>' % "".join(
        "<tr><td>%s</td><td>%s</td></tr>" % (e(k), e(v)) for k, v in record["facts"]))
    if record.get("event_url"):
        out.append('<p class="meta"><a href="%s">Official event page</a></p>' % e(record["event_url"]))
    if record.get("context"):
        out.append("<h2>Against the record</h2><ul>%s</ul>" % "".join(
            "<li>%s</li>" % e(c) for c in record["context"]))
    for key, heading in (("confirmed", "Confirmed"), ("unconfirmed", "Not yet confirmed"),
                         ("related", "Reports collected so far (headlines as published)")):
        if record.get(key):
            out.append("<h2>%s</h2><ul>%s</ul>" % (heading, "".join(
                "<li>%s%s</li>" % (e(b["text"]), _cite_html(record, b["item_ids"])) for b in record[key])))
    if p:
        out.append('<section class="watch"><h2>Watched under</h2><h3>%s</h3>' % e(p["title"]))
        out.append(_quote_html(p["anchor"], positions.get(p["anchor"]), False))
        out.append('<div class="stand"><b>How to stand.</b> %s<blockquote>%s<span class="ref">%s (KJV)</span>'
                   '</blockquote></div></section>' % (e(p["respond"]), _verse_html(p["respond_ref"]),
                                                      e(bible.label(p["respond_ref"]))))
    if record["prayer"]:
        out.append("<h2>Prayer</h2><ul>%s</ul>" % "".join("<li>%s</li>" % e(x) for x in record["prayer"]))
    out.append("<h2>%s</h2>" % e(close.get("title", "Look up")))
    for ref in close.get("refs", [])[:1]:
        out.append(_quote_html(ref, positions.get(ref), False))
    out.append('<footer>A FLASH SITREP covers one event. The regular SITREP continues; another FLASH may follow '
               'if the event develops.</footer>')
    out.append((_alert_js() if page_alert else "") + "</main></body></html>")
    return "".join(out)


def flash_md(record):
    points, close, positions = _context(record)
    ident, timing = record["identification"], record["timing"]
    p = points.get(record.get("watch_key"))
    out = ["# FLASH SITREP No. %d — %s" % (ident["report_number"], ident["incident_name"]),
           "As of %s (%s).%s" % (_when(timing["issued_at"]), age(timing["issued_at"]),
                                 " **Facts only.**" if record["mode"] == "flash-facts" else ""),
           "", "## Bottom line", "", record["bottom_line"], "", "## The event", ""]
    out += ["- **%s:** %s" % (k, v) for k, v in record["facts"]]
    if record.get("event_url"):
        out.append("- Official event page: %s" % record["event_url"])
    if record.get("context"):
        out += ["", "## Against the record", ""] + ["- " + c for c in record["context"]]
    for key, heading in (("confirmed", "Confirmed"), ("unconfirmed", "Not yet confirmed"),
                         ("related", "Reports collected so far (headlines as published)")):
        if record.get(key):
            out += ["", "## " + heading, ""]
            for b in record[key]:
                srcs = ["[%s](%s)" % (record["items"][str(i)]["source"], record["items"][str(i)]["url"])
                        for i in b["item_ids"] if str(i) in record["items"]]
                out.append("- %s%s" % (b["text"], (" — " + "; ".join(srcs)) if srcs else ""))
    if p:
        out += ["", "## Watched under: " + p["title"], "", _quote_md(p["anchor"], positions.get(p["anchor"]), False),
                "**How to stand.** " + p["respond"], "", _quote_md(p["respond_ref"], None, False)]
    if record["prayer"]:
        out += ["## Prayer", ""] + ["- " + x for x in record["prayer"]] + [""]
    out += ["## " + close.get("title", "Look up"), ""]
    out += [_quote_md(ref, positions.get(ref), False) for ref in close.get("refs", [])[:1]]
    return "\n".join(out)


def _source_only(record, ids, testimony=False):
    e = html.escape
    it = record["items"].get(str(ids[0])) if ids else None
    if not it:
        return ""
    tag = "testimony: " if testimony and it["kind"] == "ministry" else ""
    also = (", also " + ", ".join(e(a) for a in it["also"][:3])) if it["also"] else ""
    return '<span class="src"> &mdash; %s%s%s</span>' % (tag, e(it["source"]), also)


# -------------------------------------------------------------- Markdown

def _quote_md(ref, entry, full):
    out = ["> %s  \n> — %s (KJV)" % (_verse_md(ref), bible.label(ref))]
    if entry and entry.get("kind") in ("translation", "text"):
        out.append(">\n> %s  \n> — %s (WEB)" % (_verse_md(ref, "WEB"), bible.label(ref)))
        pos = entry.get("position", "")
        if not full:
            pos = pos.split(". ")[0].rstrip(".") + "."
        out.append("\n**Our reading:** %s _(%s)_" % (pos, entry.get("status", "draft")))
    elif entry and entry.get("kind") == "archaism":
        out.append("\n_%s_" % entry["gloss"])
    return "\n".join(out) + "\n"


def markdown(record, full=False):
    if record["identification"].get("report_type") == "flash":
        return flash_md(record)
    points, close, positions = _context(record)
    ident, timing = record["identification"], record["timing"]
    digest = record["mode"] != "claude"
    out = ["# SITREP No. %d — %s" % (ident["report_number"], ident["report_type"].title()),
           "As of %s (%s). Next SITREP due %s.%s" % (_when(timing["issued_at"]), age(timing["issued_at"]),
                                                     _when(timing["next_report_due"]),
                                                     " **Offline digest.**" if digest else ""),
           "", "## Bottom line", "", record["bottom_line"], ""]
    for group, heading in (("doing", "What God is doing"), ("watch", "What we are watching")):
        rows = [w for w in record["watch"] if points.get(w["key"], {}).get("group") == group]
        days = next((w.get("lookback_days") for w in rows if w["status"] == "moved" and w.get("lookback_days")),
                    None)
        out += ["## " + heading + (" (past %d days)" % days if days else ""), ""]
        for w in rows:
            if w["status"] != "moved":
                continue
            p = points[w["key"]]
            out += ["### " + p["title"], "", _quote_md(p["anchor"], positions.get(p["anchor"]), full)]
            for b in (w["bullets"] if full else w["bullets"][:3]):
                srcs = []
                for iid in b["item_ids"]:
                    it = record["items"].get(str(iid))
                    if it:
                        srcs.append("[%s%s](%s)" % ("testimony: " if group == "doing" and it["kind"] == "ministry" else "",
                                                    it["source"], it["url"]))
                out.append("- %s — %s" % (b["text"], "; ".join(srcs)))
            out += ["", "**How to stand.** " + p["respond"], "", _quote_md(p["respond_ref"], None, full)]
            if full:
                for ref in p.get("passages", []):
                    out.append(_quote_md(ref, positions.get(ref), True))
        quiet = [points[w["key"]]["title"] for w in rows if w["status"] != "moved" and w["key"] in points]
        if quiet:
            out += ["_No significant change: %s._" % ", ".join(quiet), ""]
    if record.get("measures"):
        out.append(measures_md(record["measures"], full))
    if record.get("geology"):
        out.append(geology_md(record["geology"], full))
    if record.get("seasons"):
        out.append(seasons_md(record["seasons"]))
    if record["prayer"]:
        out += ["## Prayer", ""] + ["- " + p for p in record["prayer"]] + [""]
    out += ["## " + close.get("title", "Look up"), ""]
    out += [_quote_md(ref, positions.get(ref), full) for ref in close.get("refs", [])]
    if close.get("word"):
        out += [close["word"], ""]
    return "\n".join(out)
