"""Geology arithmetic, sentinel matching and the offline push queue.

SITREP_STATE points at a temporary folder before sitrep is imported, so no
test touches the real database, catalogue or alert queue.
"""

import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone

os.environ["SITREP_STATE"] = tempfile.mkdtemp(prefix="sitrep-test-")

from sitrep import alert, config, geology, sentinels, store  # noqa: E402


class Arcs(unittest.TestCase):
    def test_known_places(self):
        arcs = config.arcs()
        self.assertEqual(geology.arc_of(38.3, 142.4, arcs)[0], "japan")          # Tohoku 2011
        self.assertEqual(geology.arc_of(-36.1, -72.9, arcs)[0], "andes")         # Maule 2010
        self.assertEqual(geology.arc_of(51.5, -178.0, arcs)[0], "alaska")        # across the date line
        self.assertEqual(geology.arc_of(-21.0, -175.0, arcs)[0], "tonga")
        self.assertIsNone(geology.arc_of(37.2, 37.0, arcs)[0])                   # Turkey 2023: not the Ring

    def test_rank_and_label(self):
        self.assertEqual(geology._rank(5, [1, 2, 3, 4]), 100)
        self.assertEqual(geology._rank(0, [1, 2, 3, 4]), 0)
        self.assertEqual(geology._label(50), "within the normal range")
        self.assertEqual(geology._label(96), "well above the normal range")
        self.assertEqual(geology._label(10), "below the normal range")

    def test_energy_scale(self):
        # One magnitude step is ~31.6 times the energy.
        self.assertAlmostEqual(geology.energy(8.0) / geology.energy(7.0), 10 ** 1.5)


class Matching(unittest.TestCase):
    def quake(self, mag, lat, lon, pager=None):
        return {"id": "t%s" % mag, "mag": mag, "place": "somewhere", "time": datetime.now(timezone.utc),
                "lat": lat, "lon": lon, "depth": 20, "pager": pager, "tsunami": False, "url": "", "felt": None,
                "mmi": None, "magtype": "mww", "status": "automatic"}

    def test_ring_sentinel(self):
        sen = {"key": "r", "min_mag": 7.5, "ring_of_fire": True}
        arcs = config.arcs()
        hits = list(sentinels._quake_events(sen, [self.quake(7.6, 38.0, 142.0), self.quake(7.6, 37.2, 37.0),
                                                  self.quake(7.4, 38.0, 142.0)], arcs))
        self.assertEqual(len(hits), 1)                 # only the large one on the Ring
        self.assertEqual(hits[0]["facts"]["arc_key"], "japan")

    def test_pager_sentinel(self):
        sen = {"key": "p", "min_mag": 5.5, "pager": ["orange", "red"]}
        hits = list(sentinels._quake_events(sen, [self.quake(6.0, 0, 0, "orange"), self.quake(6.0, 0, 0, "green"),
                                                  self.quake(5.0, 0, 0, "red")], config.arcs()))
        self.assertEqual([h["facts"]["pager"] for h in hits], ["orange"])

    def test_freshness(self):
        now = datetime.now(timezone.utc)
        self.assertTrue(sentinels._fresh(now - timedelta(hours=1), 3))
        self.assertFalse(sentinels._fresh(now - timedelta(hours=5), 3))
        self.assertFalse(sentinels._fresh(None, 3))

    def test_configured_sentinels_load(self):
        keys = {s["key"] for s in config.sentinels()}
        self.assertIn("quake_ring_75", keys)
        self.assertIn("tsunami", keys)


class PushQueue(unittest.TestCase):
    def test_offline_push_waits_then_expires(self):
        cfg = {"server": "http://127.0.0.1:9", "topic": "sitrep-test", "priority": "urgent", "retry_hours": 24}
        self.assertEqual(alert.push("Test", "body", None, cfg), "queued")   # nothing listens on port 9
        pending = store.pending_pushes()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["tries"], 1)
        old = dict(cfg, retry_hours=0)
        alert.flush(old)                                                    # past its time: dropped
        self.assertEqual(store.pending_pushes(), [])


if __name__ == "__main__":
    unittest.main()
