# SITREP

A watchman's situation report for the remnant: it watches the news, files
what matters under the watch points of the Olivet Discourse and the Epistles,
sets each beside its Scripture and the way to stand, and keeps the latest
SITREP readable on a phone, online or not.

The research and schema this grew from are the numbered files in this folder
(`00_repo_README.md` through `08_universal_sitrep_template.docx`).

## Run it

```sh
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt     # Windows
python sitrep.py --setup      # download the KJV and WEB (once, ~10 MB)
python sitrep.py --now        # collect, sort, issue, print the Brief
python sitrep.py --show --full
python sitrep.py --serve      # http://localhost:8080/  (Brief, Full, New SITREP button)
python sitrep.py --status
```

SITREP's normal path is free: headlines exactly as published, filed by
keyword under strict rules (a keyword must be in the headline; reviews,
sport and anniversaries are ruled out by `[sorting] exclude` in
`watch.toml`), with no summary written. Everything measured, the calendar
and the sentinels work without any paid service. Optionally, with an
`ANTHROPIC_API_KEY`, Claude sorts the items and writes the bottom line, the bullets and the prayer
points, held to the rules in `sitrep/claude.py` (cite every line, keep every
"reportedly", no prophecy claims or dates, no villains, no Scripture of its
own). Model: `claude-opus-5-5`, or set `SITREP_MODEL`. Refused requests fall
back to another model on the server (the `fallbacks` parameter).

## The earth, measured

`python sitrep.py --geology` prints earthquake frequency and intensity
against the record: M6+ and M7+ counts over the last 30 days, 365 days and
the year so far, each ranked among every same-length period since 2000, and
the Ring of Fire arc by arc. It works from a local copy of the USGS
catalogue (M6+ since 2000, ~1 MB in `data/geology/`, topped up every 6 hours
when online), so the figures are there offline. Every regular SITREP carries
the same figures in "The earth, measured". Aftershocks are counted; the
catalogue is not declustered.

## The world, measured

`python sitrep.py --measures` prints the other measured domains, each ranked
against its own history ("higher than 97% of days in the past 10 years"):

| Domain | Measures | Source |
| --- | --- | --- |
| Trade and money | Brent crude, US dollar index, VIX, US inflation, 10-year yield | FRED (St. Louis Fed) |
| Food and water | world food prices, wheat, US land in drought | IMF via FRED, US Drought Monitor |
| The heavens | NOAA R/S/G scales, Kp, solar flares, sunspot cycle | NOAA Space Weather Prediction Center |
| Storms and weather | US tornado reports vs the 1991-2020 average, active tropical cyclones | NOAA SPC, National Hurricane Center |

The Brief shows only what is outside the usual run of its own history; the
Full report shows everything. Each measure is cached in `data/measures/` on
its own schedule (space weather every 15 minutes, prices twice a day), so
the last values stand offline. Tornado reports are preliminary and include
duplicates, so they run above the confirmed average they are set against;
the report says so.

**Times and seasons.** Today's Hebrew date, the feasts of Leviticus 23 (and
Dedication and Purim) in the coming weeks, and the new moons, from Hebcal,
cached thirteen months ahead. For observation only: SITREP sets no dates by
the feasts.

## Sentinels and alerts

`sitrep/sentinels.toml` lists the events that should not wait: an M7.5+ on
the Ring of Fire, any M8+, a USGS PAGER orange/red loss alert, a tsunami
warning, a GDACS red alert, severe space weather, and news events (Hormuz,
the Temple Mount, a bank failure, a famine declaration and others). News
sentinels use phrase rules on headlines, such as
`hormuz + closed|halted|blockad*`; wording that only talks of the event
("threatens", "could", "warns") rules a headline out, and a sentinel fires
only when two independent outlets carry the story within six hours. The server checks the
measured ones every 5 minutes. When one fires:

1. it is recorded, so it never alerts twice;
2. the alert sounds on the channels in `settings.toml` (buzzer and push by
   default; speaker and phone page available);
3. a **FLASH SITREP** is issued for that one event: the official
   measurements, where it stands against the record, what is confirmed and
   what is not yet, its watch point and how to stand.

`--sentinels` checks once; `--test-alert` sounds every channel;
`--simulate` issues a FLASH from last year's largest Ring of Fire quake,
marked SIMULATED (`--quiet` for no alert).

**Buzzer.** An active 3-5 V buzzer between GPIO18 (physical pin 12) and
ground (pin 14); change `[alert.buzzer] pin` for another. On the Pi:
`.venv/bin/pip install gpiozero lgpio`.

**Push.** Install the ntfy app on the phone, subscribe to a long,
unguessable topic, and put the same topic in `data/settings.toml`:

```toml
[alert.push]
topic = "sitrep-your-long-random-words"
```

An alert raised offline waits in the database and is sent when the network
returns (marked "delayed"), for up to 24 hours.

## What you edit

| File | What it holds |
| --- | --- |
| `sitrep/sources.toml` | the feeds |
| `sitrep/watch.toml` | the twelve watch points: anchor verse, passages, how to stand, prayer, keywords |
| `sitrep/passages.toml` | where KJV and WEB part ways, and the position taken (`draft` until approved) |
| `sitrep/sentinels.toml` | the sentinel events that alert and issue a FLASH SITREP |
| `sitrep/geology.toml` | the Ring of Fire arcs, as latitude/longitude boxes |
| `sitrep/settings.toml` | alert channels, buzzer pin, ntfy topic, polling and baseline settings |

Copy any of them to `data/` to override the packaged copy on one machine.

## On a Raspberry Pi

Pi OS Bookworm (Python 3.11) or later. Clone to `~/SITREP`, then:

```sh
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python sitrep.py --setup
sed -e "s#__DIR__#$PWD#g" -e "s#__USER__#$USER#g" systemd/sitrep.service | sudo tee /etc/systemd/system/sitrep.service
echo "ANTHROPIC_API_KEY=sk-ant-..." > data/sitrep.env && chmod 600 data/sitrep.env   # optional
sudo systemctl enable --now sitrep
```

It collects every hour and issues a SITREP every 12 hours (`--every`,
`--issue-every`). Away from Wi-Fi, set the Pi up as a hotspot
(`nmcli device wifi hotspot ...`) and open `http://10.42.0.1:8080/` on the
phone; the page shows the last SITREP and how old it is. A Pi has no
battery clock, so offline its time is only as good as its last network sync.

Logs: `data/sitrep.log`. Reports: `data/reports/sitrep_NNN_<type>.{json,md,html}`.
Tests: `python -m unittest discover tests`.
