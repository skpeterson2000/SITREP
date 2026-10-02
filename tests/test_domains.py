"""Measures, the calendar and the space sentinel, without the network."""

import json
import os
import tempfile
import unittest
from datetime import date

os.environ["SITREP_STATE"] = tempfile.mkdtemp(prefix="sitrep-test-")

from sitrep import config, measures, paths, render, seasons, sentinels  # noqa: E402


class Readings(unittest.TestCase):
    def test_reading_wording(self):
        self.assertEqual(measures._reading(85, "days", "in the past 10 years"),
                         "higher than 85% of days in the past 10 years")
        self.assertEqual(measures._reading(20, "days", "in the past 10 years"),
                         "lower than 80% of days in the past 10 years")
        self.assertEqual(measures._reading(100, "days", "in the past 10 years"), "the highest in the past 10 years")
        self.assertTrue(measures._reading(0, "days", "x").startswith("the lowest"))

    def test_notable(self):
        self.assertTrue(render._notable({"rank": 97}))
        self.assertFalse(render._notable({"rank": 60}))
        self.assertFalse(render._notable({"key": "scales", "value": "R0 S0 G0", "rank": None}))
        self.assertTrue(render._notable({"key": "scales", "value": "R0 S0 G3", "rank": None}))


class Calendar(unittest.TestCase):
    def test_snapshot_from_cache(self):
        items = [
            {"title": "19 Tishrei 5787", "date": "2026-09-30", "category": "hebdate", "hdate": "19 Tishrei 5787"},
            {"title": "Sukkot V (CH’’M)", "date": "2026-09-30", "category": "holiday"},
            {"title": "Sukkot VI (CH’’M)", "date": "2026-10-01", "category": "holiday"},
            {"title": "Erev Sukkot", "date": "2026-09-25", "category": "holiday"},
            {"title": "Shmini Atzeret", "date": "2026-10-03", "category": "holiday"},
            {"title": "Rosh Chodesh Cheshvan", "date": "2026-10-11", "category": "roshchodesh"},
            {"title": "Rosh Chodesh Cheshvan", "date": "2026-10-12", "category": "roshchodesh"},
        ]
        (paths.ensure("seasons") / "hebcal.json").write_text(
            json.dumps({"start": "2026-09-23", "end": "2027-10-28", "items": items}), encoding="utf-8")
        s = seasons.snapshot(date(2026, 9, 30))
        self.assertEqual(s["today"]["hebrew"], "19 Tishrei 5787")
        self.assertEqual(s["upcoming"][0]["english"], "Feast of Tabernacles")
        self.assertTrue(s["upcoming"][0]["now"])
        self.assertEqual(s["upcoming"][0]["last"], "2026-10-01")
        self.assertEqual(len(s["new_moons"]), 1)          # two-day Rosh Chodesh is one new moon
        self.assertIn("intermediate day", render._feast_name(s["today"]["feasts"][0]))


class Space(unittest.TestCase):
    def test_space_sentinel(self):
        sen = {"key": "space", "min_levels": {"G": 4, "S": 4, "R": 4}}
        quiet = {"levels": {"R": 1, "S": 0, "G": 3}, "url": ""}
        storm = {"levels": {"R": 1, "S": 0, "G": 4}, "url": "", "value": "R1 S0 G4"}
        self.assertEqual(list(sentinels._space_events(sen, quiet)), [])
        hits = list(sentinels._space_events(sen, storm))
        self.assertEqual(len(hits), 1)
        self.assertIn("G4", hits[0]["key"])

    def test_new_watch_points_and_sentinels_load(self):
        keys = {w["key"] for w in config.watch()[0]}
        self.assertTrue({"babylon", "heavens", "weather"} <= keys)
        self.assertIn("space_severe", {s["key"] for s in config.sentinels()})


if __name__ == "__main__":
    unittest.main()
