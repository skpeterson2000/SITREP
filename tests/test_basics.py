"""Quick checks that need no network: references, feeds, keyword sorting.

SITREP_STATE points at a temporary folder before sitrep is imported, so a
test can never touch the operator's real database or reports.
"""

import os
import tempfile
import unittest

os.environ["SITREP_STATE"] = tempfile.mkdtemp(prefix="sitrep-test-")

from sitrep import bible, config, feeds, triage  # noqa: E402


class References(unittest.TestCase):
    def test_parse_and_label(self):
        self.assertEqual(bible.parse("ACT 2:17-18"), ("ACT", 2, 17, 18))
        self.assertEqual(bible.label("ACT 2:17"), "Acts 2:17")
        self.assertEqual(bible.label("JUD 1:20-21"), "Jude 20-21")
        self.assertIsNone(bible.parse("XYZ 1:1"))

    def test_every_configured_reference_parses(self):
        watch, close = config.watch()
        refs = list(close.get("refs", []))
        for w in watch:
            refs += [w["anchor"], w["respond_ref"]] + w.get("passages", [])
        refs += list(config.passages())
        for ref in refs:
            self.assertIsNotNone(bible.parse(ref), ref)

    def test_missing_text_is_none_not_a_crash(self):
        self.assertIsNone(bible.text("JOH 3:16"))  # no Bible files in the test state


class Feeds(unittest.TestCase):
    RSS = b"""<?xml version="1.0"?><rss><channel>
      <item><title>Quake &amp; tsunami warning</title><link>https://x/1</link>
      <description>&lt;p&gt;A strong quake struck.&lt;/p&gt;</description>
      <pubDate>Wed, 30 Sep 2026 12:00:00 GMT</pubDate></item>
      <item><title></title><link>https://x/2</link></item></channel></rss>"""
    ATOM = b"""<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>M 6.1 - Chile</title>
      <link rel="alternate" href="https://usgs/1"/><updated>2026-09-30T10:00:00Z</updated></entry></feed>"""

    def test_rss(self):
        items = feeds.parse(self.RSS)
        self.assertEqual(len(items), 1)  # the untitled item is dropped
        self.assertEqual(items[0]["title"], "Quake & tsunami warning")
        self.assertEqual(items[0]["summary"], "A strong quake struck.")
        self.assertEqual(items[0]["published"].hour, 12)

    def test_atom(self):
        items = feeds.parse(self.ATOM)
        self.assertEqual(items[0]["url"], "https://usgs/1")


class Keywords(unittest.TestCase):
    def test_sorting(self):
        watch, _ = config.watch()
        sources = [{"key": "wire", "kind": "wire"}, {"key": "mins", "kind": "ministry", "watch": ["persecution"]}]
        items = [
            {"id": 1, "source": "wire", "title": "Earthquakes shake coast", "summary": ""},
            {"id": 2, "source": "wire", "title": "Village celebrates healing of a rift", "summary": ""},
            {"id": 3, "source": "mins", "title": "Church leaders meet", "summary": ""},
        ]
        got = triage.by_keywords(items, watch, sources)
        self.assertIn("earthquakes", got[1][0])
        self.assertNotIn("spirit", got[2][0])      # "healing" counts only on ministry sources
        self.assertIn("persecution", got[3][0])   # the source's own watch files it


if __name__ == "__main__":
    unittest.main()
