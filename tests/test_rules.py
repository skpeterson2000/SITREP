"""The free path: stricter keyword sorting and the phrase-rule sentinels."""

import os
import tempfile
import unittest
from datetime import datetime, timezone

os.environ["SITREP_STATE"] = tempfile.mkdtemp(prefix="sitrep-test-")

from sitrep import config, sentinels, store, triage  # noqa: E402

HORMUZ = {"key": "hormuz_test", "title": "Strait of Hormuz closed", "kind": "news", "watch": "babylon",
          "rules": ["hormuz + closed|halt*|blockad*"], "exclude": ["threat*", "could", "warn*"], "min_sources": 2}


def item(i, title, source="bbc", summary=""):
    return {"id": i, "title": title, "summary": summary, "source": source, "url": "https://x/%d" % i}


class Sorting(unittest.TestCase):
    def setUp(self):
        self.watch, _ = config.watch()
        self.sources = [{"key": "bbc", "kind": "wire"}, {"key": "mins", "kind": "ministry"}]
        self.exclude = config.sorting().get("exclude", [])

    def sort(self, items):
        return triage.by_keywords(items, self.watch, self.sources, self.exclude)

    def test_headline_counts_body_alone_does_not(self):
        got = self.sort([item(1, "Missile strikes hit Kharkiv"),
                         item(2, "Parliament debates budget", summary="mentions war once")])
        self.assertIn("wars", got[1][0])
        self.assertGreaterEqual(got[1][1], 2)
        self.assertNotIn("wars", got[2][0])

    def test_two_body_keywords_file_at_weight_one(self):
        got = self.sort([item(3, "A long day in the region", summary="troops and missiles were seen")])
        self.assertEqual(got[3], (["wars"], 1))       # kept, but below what the digest shows

    def test_exclusions(self):
        got = self.sort([item(4, "Film review: a war epic"), item(5, "The culture war over school books"),
                         {"id": 6, "title": "Would a miracle convert an atheist?", "summary": "", "source": "mins",
                          "url": "https://ct/2026/09/miracle-book-review/"}])
        self.assertEqual(got[4], ([], 0))             # global: review
        self.assertNotIn("wars", got[5][0])           # wars' own: culture war
        self.assertEqual(got[6], ([], 0))             # 'review' in the web address

    def test_rule_parsing(self):
        groups = triage.parse_rule("hormuz + closed|halt*")
        self.assertTrue(triage.rule_matches(groups, "strait of hormuz closed to tankers"))
        self.assertTrue(triage.rule_matches(groups, "shipping halted in hormuz"))
        self.assertFalse(triage.rule_matches(groups, "hormuz traffic heavy"))
        self.assertTrue(triage.rule_matches(triage.parse_rule("u.s. + navy"), "u.s. navy moves in"))
        self.assertFalse(triage.rule_matches(triage.parse_rule("us + navy"), "russian navy"))   # no 'us' inside words


class RuleSentinel(unittest.TestCase):
    def add(self, title, source, url):
        store.add_items([{"title": title, "url": url, "summary": "", "source": source,
                          "published": datetime.now(timezone.utc)}], 1, [])

    def test_needs_two_outlets_and_ignores_threats(self):
        self.add("Iran threatens to close Strait of Hormuz", "bbc", "https://a/1")
        self.assertEqual(sentinels._check_news_by_rules([HORMUZ]), [])        # talk is not the event
        self.add("Strait of Hormuz closed to shipping", "bbc", "https://a/2")
        self.assertEqual(sentinels._check_news_by_rules([HORMUZ]), [])        # one outlet: watching
        self.add("Strait of Hormuz closed to all shipping, officials say", "aljazeera", "https://b/1")
        fired = sentinels._check_news_by_rules([HORMUZ])
        self.assertEqual(len(fired), 1)
        self.assertEqual(sorted(fired[0]["facts"]["outlets"]), ["Al Jazeera", "BBC World"])
        self.assertEqual(sentinels._check_news_by_rules([HORMUZ]), [])        # never twice


if __name__ == "__main__":
    unittest.main()
