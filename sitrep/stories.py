"""One headline a story, and the stories several stations carry first.

A station's feed, kept to its breaking news, still passes a singer's
house fire three states away and a recall over a fire risk (DESIGN.md,
"Breaking news from the stations"). What a second newsroom also reports
is far more often something that happened. The watchman's report already
worked that way: headlines that say the same thing in other words are one
story, and it counts the outlets that carry it, not the headlines. This
is that rule, for the display's news (Scott, 2026-12-30).

- Two headlines are one story when half or more of their words are the
  same (the words of three letters or more, less a few that say nothing:
  Jaccard overlap of 0.5, the watchman's figure). "Missing Maplewood teen
  found safe" and "Missing Maplewood teenager found safe" are one. Two
  newsrooms that word a story quite differently are not joined, and stay
  two headlines; that is a miss, never a wrong join.
- A story is shown once, as the headline that reported it first, with the
  other outlets that carry it named: "also WCCO". The same outlet twice is
  one outlet.
- A story two or more outlets carry goes above those only one does,
  newest first within each. Nothing is hidden: tried on the 19 headlines
  a unit held on 2026-12-30, hiding what one station alone reported left
  one headline, and took a squad car's crash and a missing man with the
  noise (Scott: "rank, don't hide").

Outlets are told apart by the feed's label, so one newsroom's two feeds
under one label are one outlet.
"""
import re

SAME_STORY = 0.5
_WORD = re.compile(r"[a-z0-9']{3,}")
_STOP = set("the and for with from that this after over into says said amid will has have are was were its their "
            "than more new not but who how what why when where about".split())


def words(title):
    return {w for w in _WORD.findall((title or "").lower()) if w not in _STOP}


def same(a, b):
    """Whether two sets of headline words tell one story."""
    return bool(a and b) and len(a & b) / len(a | b) >= SAME_STORY


def rank(events, labels):
    """The news among a picture's events, a row a story, best first.

    events are the picture's rows (dicts with key, source, title, time,
    new); labels is {source name: outlet label} for the news feeds. Each
    row returned is the story's first report with three more keys: "also",
    the other outlets that carry it, in the order they did; "outlets", how
    many carry it; and "new" true when any report of it is."""
    held = sorted((e for e in events if e["source"] in labels), key=lambda e: (e["time"], e["key"]))
    stories = []        # [{"words": [set, ...], "rows": [event, ...]}]
    for e in held:
        w = words(e["title"])
        for s in stories:
            if any(same(w, x) for x in s["words"]):
                s["words"].append(w)
                s["rows"].append(e)
                break
        else:
            stories.append({"words": [w], "rows": [e]})
    out = []
    for s in stories:
        first = dict(s["rows"][0])
        own = labels[first["source"]]
        also = []
        for e in s["rows"][1:]:
            who = labels[e["source"]]
            if who != own and who not in also:
                also.append(who)
        first["also"] = also
        first["outlets"] = 1 + len(also)
        first["new"] = any(e.get("new") for e in s["rows"])
        out.append(first)
    out.sort(key=lambda r: (r["outlets"] >= 2, r["time"]), reverse=True)
    return out
