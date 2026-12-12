"""S2 Underground: The Wire, and the dated incidents on its GhostMaps.

The Wire is S2's news brief, a few times a week, published as a podcast
whose RSS carries the written text. Each one opens with its precedence,
//ROUTINE// or //PRIORITY// (IMMEDIATE, URGENT and FLASH are the levels
above), then //BLUF: ...//, the bottom line up front. SITREP shows each
Wire of the last few days in the list with its BLUF: ROUTINE is info,
PRIORITY, IMMEDIATE and URGENT are severe, FLASH is extreme. A Wire has
no place, so it is Global and never on the map. Most Wires are ROUTINE;
PRIORITY comes about once a month, and in the feed's six years none has
been URGENT or FLASH. The precedence is read from the text, then the
title: of 38 PRIORITY Wires, 7 said so in the text only and 2 in the
title only.

The feed holds every episode since 2019, 8.5 MB, so it is fetched only when
it has changed (ETag) and read only as far as the newest few items.

GhostMaps is S2's set of KMZ files for ATAK. The Common Intelligence
Picture's 30-day pull, rebuilt by S2 every morning, mixes two kinds of
marker: dated incidents (attacks, strikes, industrial accidents) and
undated places S2 keeps whatever their age (sites, "safehouses", posts),
some with street addresses. SITREP takes the incidents only: a marker with
a readable date inside the window, whose type is not one of the places.
Each keeps S2's own map symbol from the KMZ. The pop-up text is read from
the attribute table in each marker's description and shown as plain text;
the description's HTML, which carries a script, is never shown.

S2 Underground's material is licensed CC BY-NC-SA 4.0, and each event
says whose it is.
"""

import html
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from urllib.parse import quote

from .. import icons as icon_store
from .. import timeparse
from ..events import Event

# feeds.buzzsprout.com only redirects here: asking here saves a connection.
WIRE_URL = "https://rss.buzzsprout.com/868255.rss"
CIP_PATH = ("ArcGIS Data for ATAK (KMZs)/Common Intelligence Picture/30-Day Pulls/"
            "S2Underground_Common_Intelligence_Picture_Last_30_Days.kmz")
CIP_URL = "https://raw.githubusercontent.com/s2underground/GhostMaps/main/" + quote(CIP_PATH)
CREDIT = "S2 Underground, CC BY-NC-SA 4.0"

PRECEDENCE = {"ROUTINE": 0, "PRIORITY": 3, "IMMEDIATE": 3, "URGENT": 3, "FLASH": 4}
PREC = re.compile(r"//\s*(ROUTINE|PRIORITY|IMMEDIATE|URGENT|FLASH)\s*//", re.I)
PREC_TITLE = re.compile(r"\b(PRIORITY|IMMEDIATE|URGENT|FLASH)\b", re.I)
BLUF = re.compile(r"//\s*BLUF:\s*(.*?)\s*//", re.S)
TAG = re.compile(r"<[^>]+>")
SPACE = re.compile(r"\s+")
ITEMS_READ = 20         # the feed is newest first; nothing further back is wanted

KML_MAX = 16 * 1024 * 1024
ROW = re.compile(r"<tr[^>]*>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*</tr>", re.S | re.I)
# The marker types S2 keeps as places, not events (their cip_filter.py),
# and the words that mark a place in a type's name.
PLACE_TYPES = {"protestdemonstrationsite", "historicmassdemonstrationsite",
               "historicmassdeomonstrationsite", "historicprotestsite"}
PLACE_WORDS = ("safehouse", "site", "facility", "post", "encampment", "zone",
               "installation", "tracker")
PLACE_LAYERS = ("domesticterroristorganizationtracker",)
DATE_FIELDS = ("date", "date of event", "dateofevent", "event date")
TYPE_FIELDS = ("attacktype", "installationtype", "event type", "crimetype", "industry")
NOTE_FIELDS = ("notes", "description", "summary")
CREDIT_FIELDS = ("reportcredit", "report credit")
LINK_FIELDS = ("research", "research1", "research 1", "research2", "research 2",
               "research3", "research 3", "research 4")
DATE_FORMATS = ("%m/%d/%Y", "%Y-%m-%d", "%m/%d/%y", "%m-%d-%Y")
NULL = {"", "<null>", "null", "none", "n/a"}


def _plain(text, limit=400):
    text = SPACE.sub(" ", html.unescape(TAG.sub(" ", text or ""))).strip()
    return text if len(text) <= limit else text[:limit - 1].rstrip() + "…"


def _local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


# --- The Wire ---

def wire_items(body, limit=ITEMS_READ):
    """The newest items as dicts of their child elements' text, reading the
    feed only as far as it must."""
    out = []
    for _, el in ET.iterparse(io.BytesIO(body), events=("end",)):
        if _local(el.tag) != "item":
            continue
        item = {}
        for c in el:
            tag = _local(c.tag)
            if tag == "enclosure":
                item.setdefault(tag, c.get("url", ""))
            else:
                item.setdefault(tag, "".join(c.itertext()).strip())
        out.append(item)
        el.clear()
        if len(out) >= limit:
            break
    return out


def precedence(title, text):
    """The Wire's precedence as a word, from its text, else its title."""
    m = PREC.search(text or "")
    if m:
        return m.group(1).upper()
    m = PREC_TITLE.search(title or "")
    return m.group(1).upper() if m else "ROUTINE"


def episode_page(item):
    """The episode's web page: the item's link, else Buzzsprout's page,
    which is the audio's address without .mp3."""
    link = item.get("link", "")
    if link.startswith(("https://", "http://")):
        return link
    audio = item.get("enclosure", "")
    if re.match(r"^https://www\.buzzsprout\.com/\d+/episodes/[\w-]+\.mp3$", audio):
        return audio[:-4]
    return ""


def parse_wire(body, now, days=4):
    """Each Wire of the last `days` days, newest first. Four days keeps
    Friday's up until Monday's arrives."""
    out = []
    for item in wire_items(body):
        title = _plain(item.get("title"), 200)
        if not title.lower().startswith("the wire"):
            continue            # S2's other episodes: Intel Updates, interviews
        t = timeparse.any_time(item.get("pubDate"))
        if t is None or now - t > days * 86400:
            continue
        text = _plain(item.get("description") or item.get("encoded"), 4000)
        prec = precedence(title, text)
        m = BLUF.search(text)
        bluf = _plain(m.group(1), 400) if m else _plain(text, 300)
        guid = item.get("guid") or item.get("link") or title
        out.append(Event(
            id=re.sub(r"[^A-Za-z0-9_.-]", "", guid)[-40:] or str(int(t)),
            source="s2_wire",
            kind="news",
            title="%s: %s" % (title, prec),
            time=t,
            severity=PRECEDENCE.get(prec, 0),
            summary="BLUF: %s (%s)" % (bluf, CREDIT),
            url=episode_page(item),
            tier_hint="global",
            expires=t + days * 86400,
        ))
    out.sort(key=lambda e: e.time, reverse=True)
    return out


# --- GhostMaps: the Common Intelligence Picture ---

def _fields(description):
    """The attribute table ArcGIS writes into a marker's description, as
    {lower-case name: plain text}, leaving out the empty ones."""
    out = {}
    for k, v in ROW.findall(description or ""):
        # ArcGIS runs the layer's name into the first row's: keep the last line.
        key = _plain(html.unescape(TAG.sub(" ", k)).replace("\r", "\n").split("\n")[-1], 80)
        val = _plain(v, 600)
        if key and val.lower() not in NULL:
            out.setdefault(key.lower(), val)
    return out


def _first(fields, names):
    for n in names:
        if fields.get(n):
            return fields[n]
    return ""


def _date(text):
    """A marker's date as noon UTC that day (S2 gives a date, rarely a time,
    and never a zone), or None."""
    text = (text or "").strip().split(" ")[0]
    for fmt in DATE_FORMATS:
        try:
            d = datetime.strptime(text, fmt)
        except ValueError:
            continue
        return d.replace(hour=12, tzinfo=timezone.utc).timestamp()
    return None


def is_place(kind, layer=""):
    k = re.sub(r"[^a-z]", "", (kind or "").lower())
    if k in PLACE_TYPES or re.sub(r"[^a-z]", "", (layer or "").lower()) in PLACE_LAYERS:
        return True
    return any(w in k for w in PLACE_WORDS)


def _words(kind):
    """'UkraineWarStrike' as 'Ukraine war strike'; 'IED' and 'Small Arms
    Attack' stay as they are, and a stray capital ('AErospace') goes."""
    if not kind or " " in kind or kind.isupper():
        return kind
    if re.fullmatch(r"(?:[A-Z][a-z]+|[A-Z]{2,}(?=[A-Z][a-z]|$))+", kind):
        words = re.findall(r"[A-Z][a-z]+|[A-Z]{2,}(?=[A-Z][a-z]|$)", kind)
        return " ".join([words[0]] + [w if w.isupper() else w.lower() for w in words[1:]])
    return kind[0] + kind[1:].lower()


def _killed(fields):
    """Everyone the marker counts as killed, on any side."""
    n = 0
    for k, v in fields.items():
        if k.replace(" ", "").endswith("killed"):
            try:
                n += max(0, int(float(v)))
            except ValueError:
                pass
    return n


def _styles(root, z):
    """Each style id's icon: the PNG's name inside the KMZ."""
    names = set(z.namelist())
    out = {}
    for el in root.iter():
        if _local(el.tag) != "Style" or not el.get("id"):
            continue
        href = ""
        for c in el.iter():
            if _local(c.tag) == "href":
                href = (c.text or "").strip()
                break
        if href in names:
            info = z.getinfo(href)
            if info.file_size <= icon_store.MAX_BYTES:
                out[el.get("id")] = href
    return out


def parse_cip(body, now, days=14, icons=None):
    """The dated incidents of the last `days` days from S2's 30-day KMZ."""
    icons = icon_store.STORE if icons is None else icons
    z = zipfile.ZipFile(io.BytesIO(body))
    kml = next((i for i in z.infolist() if i.filename.lower().endswith(".kml")), None)
    if kml is None or kml.file_size > KML_MAX:
        raise ValueError("no doc.kml of a sane size in the KMZ")
    root = ET.fromstring(z.read(kml))
    styles = _styles(root, z)
    icon_urls = {}
    out = []
    for folder_name, pm in _placemarks(root):
        try:
            ev = _incident(pm, folder_name, now, days)
        except (ValueError, TypeError, IndexError):
            continue            # one bad marker is skipped, never raised
        if ev is None:
            continue
        style = _child_text(pm, "styleUrl").lstrip("#")
        href = styles.get(style)
        if href:
            if href not in icon_urls:
                icon_urls[href] = icons.url(z.read(href))
            ev.icon = icon_urls[href]
        out.append(ev)
    out.sort(key=lambda e: e.time, reverse=True)
    return out


def _child_text(el, name):
    for c in el:
        if _local(c.tag) == name:
            return (c.text or "").strip()
    return ""


def _placemarks(root, folder=""):
    """Every Placemark, with the name of the Folder it sits in."""
    for c in root:
        tag = _local(c.tag)
        if tag == "Placemark":
            yield folder, c
        elif tag in ("Document", "Folder", "kml"):
            yield from _placemarks(c, _child_text(c, "name") if tag == "Folder" else folder)


def _incident(pm, layer, now, days):
    name = _child_text(pm, "name")
    fields = _fields(_child_text(pm, "description"))
    kind = _first(fields, TYPE_FIELDS) or name
    if is_place(kind, layer) or is_place(name, layer):
        return None
    t = _date(_first(fields, DATE_FIELDS))
    if t is None or now - t > days * 86400 or t - now > 86400:
        return None
    point = None
    for el in pm.iter():
        if _local(el.tag) == "coordinates":
            lon, lat = (el.text or "").strip().split()[0].split(",")[:2]
            point = (float(lat), float(lon))
            break
    if point is None or not (-90 <= point[0] <= 90 and -180 <= point[1] <= 180):
        return None
    what = _words(kind)
    if name and name != kind and re.sub(r"\W", "", name.lower()) != re.sub(r"\W", "", kind.lower()):
        what = "%s: %s" % (_words(name), what)
    killed = _killed(fields)
    note = _first(fields, NOTE_FIELDS)
    parts = [note + ("" if not note or note[-1] in ".!?" else ".")]
    if killed:
        parts.append("%d killed." % killed)
    credit = _first(fields, CREDIT_FIELDS)
    parts.append("Reported by %s via %s." % (credit, CREDIT) if credit else "Via %s." % CREDIT)
    link = ""
    for n in LINK_FIELDS:
        v = fields.get(n, "")
        if v.startswith(("https://", "http://")):
            link = v.split()[0]
            break
    return Event(
        id=pm.get("id") or "%s-%.4f-%.4f-%d" % (kind, point[0], point[1], t),
        source="s2_cip",
        kind="conflict",
        title=_plain(what, 120),
        time=t,
        severity=3 if killed else 2,
        points=[point],
        summary=_plain(" ".join(p for p in parts if p), 600),
        place=_plain(fields.get("geolocationnotes") or fields.get("fullstreetaddress", ""), 200),
        url=link,
        expires=t + days * 86400,
    )
