# SITREP

SITREP by KC9SP is a situation display: a map and a list of what is
happening around your station, in your region, across the country and in
the world, beside what your own radios are hearing. It runs on a Raspberry
Pi or any Linux machine, and any browser on the same network is its screen.

Every event is ranked **Local**, **Regional**, **National** or **Global** by
its distance from your station (150, 1,000 and 2,500 km by default). The
distance is worked out on the unit, and your position is never sent anywhere.

## What it shows

- **A map.** Each event is a marker colored by severity, with rings for
  the tiers. An alert that names counties shades them, and a storm warning
  draws its own polygon. There are two grounds:
  - **Dark**, the default, is drawn from map files that ship with SITREP,
    so it works with no internet. The weather radar, the clouds, the
    forecast temperature (the NWS's in the US, Environment Canada's
    beyond it), the forecast wind and the snow and ice cover are drawn on
    it, each switched on by the display. With Rotate on, a display shows
    the radar, the clouds, the temperature and the wind in turn, and a
    touch holds it. The
    roads map joins the turn while a winter or flood alert, or a covered
    highway, is in the Regional ring.
  - **Street** uses a tile server (OpenStreetMap). It shows the state DOTs'
    winter road conditions; touch a road for its report.
- **A list** beside the map, filtered by tier, newest first. Severe
  warnings near the station are pinned: on a wide screen in the bar under
  the map, either side of the meters, on a narrower one at the top of the
  list. So are the world's worst (a magnitude 7, a tsunami warning) and
  any event you follow from its popup; an ✕ on the card takes it off.
  A card touched opens the map to the alert and a detail card: depth and
  shaking for an earthquake, times, impacts, gusts and hail for a weather
  alert, the forecast for a tsunami.
- **Typhoons and cyclones too**: the storms of the western Pacific, the
  Indian Ocean and the South Pacific, from the Joint Typhoon Warning
  Center, each with its forecast track, its wind field now and
  forecast, its danger swath, where tropical-storm winds could be
  found as it passes, where it has been, and the newest satellite fix
  of its center between warnings.
- **A hurricane's forecast**: each tropical storm's track and cone from
  the National Hurricane Center, drawn on the map, with where it has
  been and its wind field:
  how far the tropical-storm and hurricane winds reach now and at each
  forecast point, the
  hurricane, tropical storm and storm surge watches and warnings on the
  coast, and its storm surge forecast along each stretch of coast and bay.
  Zoomed in on that coast, the Hurricane Center's flooding map shows
  where the water could go, block by block. A storm
  whose cone or wind takes in the station, or a place you follow, is
  pinned.
- **News** from the RSS feeds you choose, in a column of its own on a
  wide screen, or one headline at a time along the bottom of a narrower
  one.
- **A remote monitor**, off until switched on: an alert that arrives off
  the map is shown for 20 seconds with a tone, and read aloud if a voice is
  set up. A tsunami, a tornado warning nearby, a strong earthquake and
  a civil order to act now (evacuate, shelter in place) each open with
  a sound of their own in place of the tone. A weather
  alert is shown with its maps in turn: radar, clouds, wind or
  temperature, as its kind calls for. Ignore and Monitor off are on the
  map while it shows, and a storm's later alerts can be ignored.
- **Weather alerts told apart on the map.** Each alert in the Regional
  ring is filled in the color of its kind of weather (snow and ice,
  flood, wind, thunderstorm and the rest, eight in all), outlined in its
  severity's color, with a heavy line for a warning, a dashed one for a
  watch and a thin one for an advisory. A symbol marks the kind too, and
  a key on the map names the colors in use.
- **Your own weather first.** While a watch or warning is in effect
  inside the Regional ring, the weather alerts farther off are set
  aside, off the map and out of the list, until the area is clear or
  you ask to see them.
- **A Mixer** on the bar: how loud this display plays the alerts, the
  P25 calls and the Receiver (the radio tuned through SongBird), and all
  of them together. Each display
  keeps its own.
- **Each source's health** on the bar: live, stale or down. A source that
  fails keeps its last picture, marked stale.
- **The radio**, when you have it: GhostNet messages, NOAA Weather Radio
  alerts heard over the air, P25 activity and its audio, a station to
  listen to, and receiver meters.
- **Incidents you enter by hand**, kept on the unit with their history.

## What it can listen to

The public feeds need no key and are on by default:

| Source | What it adds |
| --- | --- |
| USGS | earthquakes |
| NOAA's tsunami warning centers (tsunami.gov) | tsunami warnings, advisories, watches and information statements |
| NWS | warnings, watches and advisories |
| Joint Typhoon Warning Center | typhoons of the western Pacific and tropical cyclones of the Indian Ocean and South Pacific, each with its forecast track, danger swath, wind field, past track and newest satellite fix |
| National Hurricane Center | tropical depressions, storms and hurricanes, each with its forecast track and cone, its past track, its wind field now and forecast, its coastal watches and warnings and its storm surge forecast |
| NOAA SWPC | the K index, and space weather alerts |
| USGS volcanoes, Smithsonian GVP | volcanoes above normal, US and world |
| NASA EONET, GDACS | wildfires, storms and disasters |
| NOAA nowCOAST, NWS MRMS, RainViewer | the radar, when a display turns it on |
| NOAA nowCOAST (GOES), NWS NDFD | the clouds and the forecast temperature, when a display shows them |
| Environment and Climate Change Canada (MSC GeoMet) | the forecast temperature beyond the US, and the forecast wind, when a display shows them |
| National Ice Center (NSIDC) | snow and ice, when a display turns it on |
| Iowa DOT | road conditions on the Street map, for Iowa, Minnesota, Wisconsin, Illinois, the Dakotas, Nebraska, Kansas and Missouri |

S2 Underground's news brief and incident map are there too, off by
default, and SITREP can keep a copy of every map S2 publishes in
GhostMaps. Any RSS or Atom feed can be added, and a local station's feed
can be kept to its breaking news.

Your own receivers, each off until you set it up:

| Program | What it adds | Setting |
| --- | --- | --- |
| [GHOST](https://github.com/skpeterson2000/GHOST) with JS8Call | GhostNet traffic, placed by grid | `[sources.ghost]` |
| SongBird | NOAA Weather Radio alerts with no internet, a station to listen to, and its signal meter, from a SongBird found on the network or this unit's own | `[sources.songbird]`, `[listen]`, `[songbird]` |
| OP25 (boatbod's, or KC9SP's fork) | P25 talk groups, emergency presses, encrypted calls, and a meter for each of the site's frequencies | `[sources.op25]` |
| Switchboard, beside OP25 | each P25 call's audio, played a conversation at a time in order of importance, on the display and on the scanner page | `[sources.op25] switchboard` |
| Switchboard's dongle scheduler, on the same Pi | its suggestions to calibrate a dongle, on the P25 meters: answered on the unit's own screen, and flagged to it from any other | `[sources.op25] dongles` |
| TowerWitch | talk group details and the tower site's name; where the unit is now, so the station and Local move with it on field operations | `[talkgroup_sources]`, `[position]` |
| Piper | the monitor's voice | `[voice]` |

The P25 meters need a small change to OP25's `multi_rx.py`, in
`docs/op25-mer.patch`.

## Running it

Python 3.11 or later, and nothing else: SITREP uses only the standard
library.

    ./sitrep.py --demo            # saved feeds and a made-up radio, no network
    ./sitrep.py --demo=web        # saved feeds only: a unit with no radio
    ./sitrep.py --demo --demo-town "Austin, MN"   # the demo at that town
    cp sitrep.example.toml sitrep.toml   # then set your station's lat and lon
    ./sitrep.py                   # live

The demo stands at a town picked at random at each start, from Pine City,
MN to New York, NY, and the bar names it; it never uses the station in
sitrep.toml. `--demo-town` names one, or `"Des Moines, IA"`, the saved
day's own place.

Then open `http://<this machine>:8095/`. Other options: `--config FILE`,
`--port N`, `--receive-only` and `--verbose`.

    ./sitrep.py --install         # run it as a service of this user, from now on

`--install` writes a systemd user unit (no root) with the `--config` and
`--port` given, starts it and checks that it answers, and says whether it
will start at boot: it does where the desktop logs the user in by itself,
as a Pi that boots to its screen does. `--uninstall` stops and removes it.

With a Switchboard, anyone on the network can also watch and hear the P25
calls from a phone or a laptop at `http://<this machine>:8096/`: the site,
what is on the air, the calls lately, and a Listen button. Only that page
is served there, nothing else of SITREP. `[scanner] port` moves it, or 0
turns it off.

A display can be set from its address: `?tier=local`, `?map=street`,
`?radar=on`, `?snow=on`, `?clouds=on`, `?temps=on`, `?rotate=on`, `?monitor=on`, `?reach=regional`,
`?audio=on` and `?theme=light`.
Otherwise each display remembers how it was left.

### Full screen and touch screens

    ./launch.sh                   # this machine's SITREP, full screen; started if not running
    ./launch.sh --url http://<other unit>:8095/    # another unit's
    ./launch.sh --windowed        # in a window
    ./launch.sh --wait            # at login, where SITREP is a service: wait for it, start none
    ./launch.sh --install         # in the menu and on the desktop (--uninstall to remove)
    ./launch.sh --autostart       # full screen at every login, waiting as --wait does
                                  # (--no-autostart to stop)

On a unit that boots to its screen, `./sitrep.py --install` and then
`./launch.sh --autostart --url "http://localhost:8095/?tier=regional&radar=on"`
(whatever view the screen should open on) bring the whole display back
by themselves after a power cut.

`launch.sh` opens Chromium or Chrome with settings for a finger: no pinch
zoom of the page, no swipe back, and an Exit button in place of links out. On the unit's own screen Exit
shuts SITREP down, and the SongBird it runs, until SITREP is opened again.
It keeps a browser profile of its own, and an update to the browser cannot
put its welcome, sign-in or "what's new" pages in front of the display.

### Updates

A few times a day SITREP asks GitHub whether `main` has changes this unit
does not. When it has, every display shows **Update: N changes** on the
bar, with the list of what changed. At a display that may change settings,
**Update now** fetches them, tries the new SITREP and starts again with
it, and **Go back** returns to the one before. It never overwrites a file
changed on the unit: it says why and what to run instead. `[updates]` in
`sitrep.toml`, or the switch in Settings, turns the check off.

### Places you follow, and the world's weather

Besides its own position a unit can follow up to twelve places: a lake
home, family far off, a student abroad. What happens near one is shown
under its name, pinned and read aloud as the unit's own area is. Add them
in Settings, by a town and state, a ZIP code, a park's name, a county or
a position, or as `[[places]]`. A place never leaves the unit: the towns,
ZIP codes and parks are looked up in lists that ship with SITREP.

`[sources.landslides]`, off until switched on, adds the world's deadly
landslides from the last three days' headlines (a Google News search):
one event a country, with the deaths the headlines give.

`[sources.wmo]`, off until switched on, adds the world's official weather
warnings from the World Meteorological Organization: the severe ones
everywhere, and all of a followed place's country. They come with their
area in words, so they sit at the middle of their country on the map.

### Names the voice says

With a voice set up (`[voice]`), alerts are read aloud. A voice made for
English says some names wrong, so SITREP keeps a table of names respelled
for the voice alone, `sitrep/data/pronounce.csv`, and a unit adds its own
by ear on the Names page, opened from Settings. See the guide.

### Adding SongBird and OP25

The receivers SITREP listens to are programs of their own. On Debian,
Ubuntu or Raspberry Pi OS, `suite/setup.sh` says which are on the unit
and offers the rest; `launch.sh --install` offers it at the end.

    suite/setup.sh                        # what is here, and what to add
    suite/install-songbird.sh [--rtl]        # SongBird: packages, ~/SongBird, its doctor, boot service, menu icon
    suite/install-op25.sh --source boatbod   # boatbod's OP25 as published, built with his install.sh
    suite/install-op25.sh --source kc9sp     # the suite's: boatbod's at Switchboard's commit, its patch and services
    suite/install-dump1090.sh / install-dump978.sh   # the aircraft decoders, for DarkStar

Each asks before every step and says the command; `--dry-run` shows them
all and runs none, and `--yes` answers yes. Run again, they bring what is
there up to date and leave alone a checkout with changes of its own.
SongBird and Switchboard are private repositories: the unit needs a GitHub
sign-in that may read them (`gh auth login`, then `gh auth setup-git`).
SongBird was called RAVEN until 2026-12-30: on a unit that has `~/RAVEN`,
`install-songbird.sh` moves the folder and its service to the new name on
one answer, and SITREP reads a sitrep.toml that still says `[sources.raven]`.
The Icecast password is never handled by the scripts: the suite's OP25
waits to start until it is set in armer.json and op25.liq. The same
`suite/` folder ships with DarkStar.

### On Windows

SITREP runs on Windows too, as a server and a display. OP25, SongBird and
GhostNet stay on their own Pis, reached over the network.

- **The portable zip**, made with `python3 tools/build_windows_zip.py`:
  SITREP with Python's embeddable build, nothing to install. Unzip it
  anywhere and double-click `sitrep.cmd`.
- **install.ps1**, in a checkout or the zip:
  `powershell -ExecutionPolicy Bypass -File install.ps1` finds Python 3.11
  or newer (and offers it through winget), builds `SITREP.exe` with
  SITREP's icon, and offers SITREP on the Start Menu and the desktop.
  `-Remove` takes them away again.

Either way SITREP opens in the browser (`./sitrep.py --open` does the same
anywhere); started again while it runs, it opens the one running.
`tools/make_icon.py` draws the icon, the PNGs and `sitrep.ico`.

## Settings

Everything is in `sitrep.toml`; `sitrep.example.toml` explains each line.
The Settings dialog changes most of it from the page: the station, the
display, the feeds and the radio sources. It edits only those lines, keeps
your comments and a `.bak`, and restarts SITREP to take them up. It opens
only on the machine's own screen, or on the addresses in `[settings]
allow_from`.

SITREP is **receive-only** by default: no Report button, and RX ONLY on
the bar. Reporting an event on GhostNet through GHOST is switched on by
editing `sitrep.toml` by hand, never from the page, and every report is
sent by a person pressing Send.

What SITREP keeps (incidents, the report log, P25 history, the last snow
and road data) is in `state/` beside `sitrep.py`.

## What leaves the unit

Fetches carry a generic User-Agent and nothing about the station. The
feeds that cover an area are asked for the whole of it, never the area
round the station. The radar, the clouds, the temperature, the snow and
ice, the street tiles and the road conditions are fetched only while a
display is showing them, and an earthquake's shaking map only when one
is visited or opened.
DESIGN.md's *What leaves a unit* lists every address.

## Tests

    for t in tests/test_*.py; do python3 "$t" >/dev/null || echo "FAIL $t"; done

Each test prints its checks and fails loudly. They use saved payloads
and never touch the network. Several drive a real headless Chromium or
Chrome, and fail rather than skip when none is installed.

## Not done yet

- NWS marine zone alerts are listed but not on the map.
- Landslides come from the news' headlines, with `[sources.landslides]`
  on: one in a country the headlines do not name is missed, and it sits
  at the middle of its country, not where it fell. No agency's feed
  reports one within days.
- A tropical storm's forecasts have been proved on archived storms and
  not yet on a live one: SITREP has its center, track and cone, where its wind is now and is forecast to
  be, the watches and warnings on the coast for wind and for
  surge, and how high the surge may be on each stretch of it. The watches and warnings are
  drawn, not named place by place, and how fast the storm moves is not
  given. The feed has been checked against
  the Hurricane Center's sample and two archived storms, not yet a live
  one. Typhoons and cyclones west of the date line are the Joint
  Typhoon Warning Center's, read from archived copies of four storms'
  files and not yet a live one; they have a track, a wind field and a
  danger swath, and no watches, warnings or surge, which are each
  country's own to give. A storm's past track is the forecasters'
  working one, which they revise after the season. JTWC's own 3-hour
  position update is a picture and is linked, not read; the newer
  position on the map is a satellite fix.
- A tsunami bulletin is placed at its earthquake; the coasts it warns are
  not read from it. A Warning, an Advisory and a Watch have not yet been
  checked against a real bulletin; a Threat message has.
- A world weather warning's outline on the map: it is shown at the middle
  of its country. A followed place found by a town's name.
- Aircraft from DarkStar, ships (AIS) and ham spots.
- An armed relay of GhostNet FLASH traffic. It is stubbed: it lists what
  it would relay and cannot send.
- Street tiles offline (the Dark map already works offline).

## More

- **USER-GUIDE.md**: for the person in front of the screen. What each
  part means, making it show what matters where you are, and what a unit
  can do with a receiver or two added, with pictures from the demo.
  `tools/guideshots.py` takes them again after a change.
- **DESIGN.md**: the reasons behind each decision, and the measurements
  they rest on.
- **P25-SEQUENCING-PLAN.md**, in the repository (the Windows zip leaves the
  planning notes out): how the P25 calls are ordered.

## License

SITREP is free software under the GNU General Public License, version 3
or later (LICENSE). Copyright 2026 Scott Peterson (KC9SP). NOTICE says
what the license does not cover: Leaflet, the map data, the demo's saved
government feeds, and the Python in the Windows zip.
