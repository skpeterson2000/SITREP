"""File each new item under the watch points it bears on.

Claude does this when it is configured; otherwise keywords from watch.toml
do it, which is SITREP's normal, free path. Keyword sorting is held to rules
meant to keep it honest:

  - A keyword in the headline counts in full (weight 2, 3 with a second).
    A keyword only in the article text counts only when two different
    keywords of the same watch appear there (weight 1, kept but not shown).
  - Words that mark an item as not news for the watch (reviews, sport,
    anniversaries...) rule it out when they appear in the headline or the
    web address: [sorting] exclude in watch.toml, and a watch point's own
    exclude list for that watch point alone.
  - A source that speaks to a watch by its nature (sources.toml `watch`)
    files its items there at weight 2.

The digest shows only weight 2 and up, so the article-text matches wait in
the database without crowding the report.

The phrase rules the keyword sentinels use live here too, so a sentinel and
a watch point read a headline the same way.
"""

import re

from . import claude, config, store
from .logs import log

_NONWORD = re.compile(r"[^a-z0-9]+")


def _term(w):
    """One term as a regex: 'missile*' matches missile, missiles; 'u.s.' and
    'west bank' match as written, not inside other words."""
    w = w.lower().strip()
    if not w:
        return None
    if w.endswith("*"):
        return r"(?<![a-z0-9])" + re.escape(w[:-1]) + r"[a-z0-9]*"
    return r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])"


def _pattern(words):
    parts = [p for p in (_term(w) for w in words) if p]
    return re.compile("|".join(parts)) if parts else None


def parse_rule(rule):
    """'hormuz + closed|halted|blockad*' -> [pattern, pattern]: a headline
    matches when every group has at least one of its terms."""
    groups = [g.strip() for g in rule.split("+")]
    pats = [_pattern(g.split("|")) for g in groups if g]
    return [p for p in pats if p] or None


def rule_matches(groups, text):
    return all(p.search(text) for p in groups)


def _slug(url):
    """The words of a web address, for exclusions ('/book-review/' -> 'book review')."""
    return _NONWORD.sub(" ", (url or "").lower().split("?")[0])


def by_keywords(items, watch, sources, exclude=()):
    """{id: (watch_keys, weight)} under the rules above."""
    kinds = {s["key"]: s.get("kind", "wire") for s in sources}
    hints = {s["key"]: s.get("watch", []) for s in sources}
    global_ex = _pattern(exclude)
    compiled = [(w["key"], _pattern(w.get("keywords", [])), set(w.get("only_kinds", [])),
                 _pattern(w.get("exclude", []))) for w in watch]
    results = {}
    ruled_out = 0
    for it in items:
        title = it["title"].lower()
        body = (it["summary"] or "").lower()
        marks = title + " " + _slug(it.get("url"))
        if global_ex and global_ex.search(marks):
            ruled_out += 1
            log.debug("item %d ruled out (%s): %r", it["id"], global_ex.search(marks).group(0), it["title"][:70])
            results[it["id"]] = ([], 0)
            continue
        keys, weight, why = [], 0, []
        for key, pat, only, ex in compiled:
            if ex and ex.search(marks):
                continue
            hinted = key in hints.get(it["source"], [])
            in_title, in_body = set(), set()
            if pat and (not only or kinds.get(it["source"]) in only):
                in_title = {m.group(0) for m in pat.finditer(title)}
                in_body = {m.group(0) for m in pat.finditer(body)} - in_title
            w = 0
            if in_title:
                w = min(3, 1 + len(in_title))
            elif len(in_body) >= 2:
                w = 1
            if hinted:
                w = max(w, 2)
            if w:
                keys.append(key)
                weight = max(weight, w)
                why.append("%s:%d[%s%s%s]" % (key, w, ",".join(sorted(in_title)),
                                               "|" + ",".join(sorted(in_body)) if in_body and not in_title else "",
                                               "+source" if hinted else ""))
        if keys:
            log.debug("item %d filed %s: %r", it["id"], " ".join(why), it["title"][:70])
        results[it["id"]] = (keys, weight)
    if ruled_out:
        log.debug("%d items ruled out by the [sorting] exclude list", ruled_out)
    return results


def run(use_claude=True):
    """Sort every unsorted item. Returns (count, how) where how is 'claude',
    'keywords', or 'keywords (reason)' when Claude was wanted but failed."""
    items = store.unsorted()
    if not items:
        return 0, "nothing new"
    watch, _ = config.watch()
    sources = config.sources()
    exclude = config.sorting().get("exclude", [])
    how = "keywords"
    results = None
    if use_claude:
        results, reason = claude.triage(items, watch, sources)
        if results is None:
            how = "keywords (%s)" % reason
        else:
            how = "claude"
            missed = [i for i in items if i["id"] not in results]
            if missed:
                log.warning("claude left %d items unsorted; filing them by keyword", len(missed))
                results.update(by_keywords(missed, watch, sources, exclude))
    if results is None:
        results = by_keywords(items, watch, sources, exclude)
    store.set_sorted(results, "claude" if how == "claude" else "keywords")
    shown = sum(1 for keys, w in results.values() if keys and w >= 2)
    per = {}
    for keys, w in results.values():
        for k in keys:
            if w >= 2:
                per[k] = per.get(k, 0) + 1
    log.debug("filed per watch point (weight 2+): %s",
              ", ".join("%s %d" % kv for kv in sorted(per.items())) or "none")
    log.info("sorted %d items by %s; %d bear on a watch point", len(items), how, shown)
    return len(items), how
