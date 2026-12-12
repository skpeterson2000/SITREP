# SITREP

SITREP by KC9SP is a rolling picture of what is happening in the world,
the region and around your station: earthquakes, weather warnings, space
weather, wildfires and storms, disasters, and the news and logistics feeds
you choose. A Raspberry Pi or any Linux box runs it, and any browser on
the same network is its screen: a wall display, a laptop, a phone.

Every event is ranked **Local**, **Regional**, **National** or **Global** by
its distance from your station, worked out on the unit. Your position is never sent
anywhere.

## What it does now

- A map with a marker for each event, colored and sized by severity
  (info, minor, moderate, severe, extreme), with Local, Regional and
  National rings around the station. Arrivals pulse for ten minutes.
  An alert that names counties (most NWS alerts, and NOAA Weather Radio's)
  has those counties shaded in its color when it is within the Regional
  ring or selected, so a statement for thirty-five counties shows as the
  thirty-five, from Census county outlines that ship with SITREP; a
  storm-based warning is drawn as its own polygon. A shaded alert has no
  dot over it, since the shading already shows where it is. An NWS alert
  that gives a figure shows it on a badge in the middle of its counties:
  gusts ("60 mph"), snow ("5–10 in"), hail, wind chill, a low or a heat
  index, in km/h, cm and °C when the display is set to km. Where badges
  would cover each other, the worst keeps its figure and the rest become
  dots beneath it.
- A list beside the map, filtered by tier. Severe and extreme events in
  the Local ring are pinned at the top, and so are moderate hazards there -
  weather, a quake, a volcano, a disaster, an incident - such as a Special
  Weather Statement for the station's own county, and a pinned alert says
  what it is about ("Light wintry mix may impact Wednesday morning
  commute"), not only its name; below them it runs newest first: a
  P25 talkgroup's entry goes back to the top with each call, and an alert
  that comes in between takes its place in line.
  Choosing a tier frames the map on it: Local, Regional and National fit
  their ring, Global shows the world, and All returns to the opening view.
  A tier takes in the nearer ones: Regional is everything within the
  Regional ring, the Local events included, on the map and in the list.
- The map's ground is dark by default: the look of ELMER's station clock,
  shaded relief taken down to half, dark-blue water, faint counties and
  heavier borders, drawn in the browser from public domain map files that
  ship with SITREP, so it needs no tile server and works with the internet
  down. Street switches to the configured tile server (OpenStreetMap).
- Weather radar, off until a display turns it on with the switch on the
  map: NOAA's National Weather Service mosaic while the view is in the US
  (the lower 48, Alaska, Hawaii, the Caribbean, Guam), and RainViewer's
  world composite elsewhere, with the picture's age beside the switch. Over
  the lower 48 it is painted by what is falling, rain in greens to reds
  and snow in blues, from the NWS's MRMS precipitation type. Each
  display remembers its choices, and its tab and where its map was left,
  across a restart or a reboot; `?map=street` and `?radar=on` set them
  from the address.
- Weather on the Dark map, roads on Street: the radar and the snow and
  ice are drawn on the Dark map only, which shows them best; on Street
  their switches are dimmed, and the map shows road conditions instead.
- Road conditions on the Street map: each state DOT's winter report of its
  highways, gathered by Iowa DOT, for Iowa, Minnesota, Wisconsin,
  Illinois, the Dakotas, Nebraska, Kansas and Missouri, colored by class
  from Seasonal to Impassable. Touch a road for its report: the stretch,
  the state's own words, and when it was made. The unit asks for the
  whole region, never the station's area.
- Snow cover and sea ice, off until a display turns them on: the US
  National Ice Center's analysis of the day, a faint white over the snow
  and the ice, a blue line at the snow's edge and a dashed pale cyan one
  at the ice's, all of the Northern Hemisphere. `?snow=on` sets it from the
  address.
- A remote monitor, off until a display turns it on: an alert that
  arrives off the map (severe and up anywhere, moderate within the
  Regional ring, any incident) is shown for 20 seconds with a soft tone,
  and then the map goes back to where it was left. What SITREP takes in
  as it starts, after a restart or a reboot, is not shown: only what
  arrives once it has cataloged its sources, and anything timed after it
  started. With `[voice]` set, each alert's type and place is read
  aloud after the tone, in Piper's voice with a little reverb, made on
  the unit. `?monitor=on` sets it from the address.
- A crawl along the bottom of the events at minor and above, the nearest
  ring first: switched off for now (2026-12-09), since the list beside the
  map says more and the scroll kept a Pi's browser busy; DESIGN.md says
  how to put it back.
- UTC and local clocks, the current planetary K index, and each source's
  health ("live", "stale", "down"). A source that fails keeps its last
  good picture up, marked stale, so a dead feed never looks like a quiet day.
- Sources, all free and needing no key:
  - USGS earthquakes, raised to USGS's PAGER level when that is higher
  - NWS warnings, watches and advisories, placed by polygon or by county
  - NOAA SWPC: Kp, and alerts on the G, S and R scales
  - USGS volcanoes: every US volcano above normal, by alert level and
    aviation color code
  - the Smithsonian/USGS Weekly Volcanic Activity Report, for the world;
    each report is shown for eight days, and none of it when the report
    has fallen behind
  - NASA EONET: wildfires, storms, volcanoes, ice
  - GDACS global disaster alerts
  - S2 Underground, when you switch them on in Settings: The Wire, its news
    brief, in the list with its BLUF and its precedence (ROUTINE info,
    PRIORITY and URGENT severe, FLASH extreme); and the dated incidents of
    the last two weeks from its GhostMaps Common Intelligence Picture, on
    the map with S2's own symbols. Its undated places are left out.
    CC BY-NC-SA 4.0
  - any RSS or Atom feed you list (news, logistics, agency notices). A
    local TV or radio station's feed can be kept to its breaking news:
    crashes, fires, closed roads, outages, storms, people missing, up to
    12 hours old, or to words of your own. News is not in the list of
    alerts: on a screen 1400 px wide or more it has a column of its own
    left of the map, each station's name hanging out beside its
    headline; narrower, a line along the bottom, one headline at a time
  - GhostNet traffic heard by your own JS8Call, through
    [GHOST](https://github.com/skpeterson2000/GHOST), when you switch it on:
    @GSTFLASH is shown as extreme, and a message is placed at the sender's grid
  - NOAA Weather Radio alerts heard over the air by your own SDR, through
    RAVEN keeping a watch on the strongest NOAA channel, when you switch it
    on: warnings with no internet at all, placed by county

- **A station to listen to**, when you set one up: an FM broadcaster, a
  weather channel or a repeater through RAVEN, recorded into a short
  rolling buffer on the unit, which any display can switch on from the map
  panel or the RAVEN window above the meters. Each display turns it down
  while it is playing a P25 call, and brings it back after. The window
  names the station by its RDS name, sets its volume on that display, and
  on the displays that may change settings, tunes it: a frequency and a
  mode, a step either way, or one of RAVEN's memory channels, with a
  squelch: Auto for FM, or a number of dB over the noise for AM, the
  air band's guard channel for one. Under the controls, the signal
  beside the sound: the station's S/N needle (with the receiver meters
  on) and a VU needle on its audio, which reads the station's own level
  whatever this display's volume. With `[listen] service` set, RAVEN
  runs only while a display plays the station: On starts it, and a
  minute after the last display turns it off, RAVEN stops and its dongle
  rests.
- **Receiver meters**, when you switch them on: small needles above the
  list, three to a row, each with the last minute's highest marked; on a
  screen 1400 px wide or more, in a bar under the map, so the list keeps
  the panel: the site's control channel in the middle, its other
  frequencies low on the left and high on the right, and the site named
  once at the bar's left. A frequency with a call on it lights up; one a
  running dongle reaches is shown unlit, its needle resting,
  "monitoring"; an alternate control channel is in "standby", drawn
  switched off and looking a little more worn the longer it goes unused;
  one no dongle reaches is dimmed, "no dongle" (read from
  OP25's config when SITREP runs beside OP25). Each
  RAVEN's shows how far the channel it is listening to stands above the
  noise, in dB across the channel's width: the station's (under the RAVEN
  window's controls, when the window is there), and the NOAA watch's when
  it runs on a RAVEN of its own. With GhostNet on, under
  them is what JS8Call has decoded in the last hour, with JS8Call's own
  SNR: a JS8 signal decodes well below the noise, so the needle can rest
  at 0 while stations are heard. OP25's, one for each of the site's
  frequencies, show the decode quality (MER) there: steady on the control
  channel, a voice channel's during a call, idle between, and "standby"
  on an alternate control channel. They are named for the tower site
  OP25 is on (Jenkins), from TowerWitch's RadioReference site export
  when it is on the unit, and follow a mobile unit from site to site. That needs a small change
  to OP25's multi_rx.py, in `docs/op25-mer.patch`, and the NOAA needle
  needs a RAVEN from 2026-12-10 or later.

- **Incidents entered by hand**, witnessed or received: a type, what
  happened, where (click the map, a grid square, or lat, lon), when, and
  how it is known. Kept on the unit, edited with a history, closed when
  done, and passed on to the net only through the Report dialog.
- **P25 activity from OP25** (boatbod's, or KC9SP's fork), when you switch
  it on: busy talkgroups, P25 emergency button presses, and a plain notice
  when everything heard is encrypted. With OP25's Icecast stream set
  (`sources.op25.stream_url`), each display also gets a P25 audio switch,
  off until pressed, playing each call just after it ends, with the
  talkgroup being heard named above the list. An encrypted call, which
  OP25 cannot play, is named there too, as "North EMS Dispatch: secure
  communications", so silence on a busy talkgroup is not taken for the
  system failing. Switching it on
  first says what is happening, in the unit's voice ("P25 audio on.
  Listening on 4 channels. The last call was ..."), which also wakes
  the speakers so the first calls are not missed. With Switchboard
  beside OP25, each call plays as soon as it ends, and the monitor's
  alerts take their turn between calls, the calls waiting for them. It
  plays a conversation at a time: while one talk group's exchange goes on,
  the other talk groups' calls wait and play after it, none dropped
  (`tools/replay_sequence.py` replays a day to show the cost). A call with
  OP25's emergency flag plays next; after it, the talk groups you rank
  first in `[sources.op25] tiers` (for instance Fire and EMS) go before the
  rest. With `[sources.op25] history` set to OP25's recordings folder, the
  unit learns each talk group's usual calls for each hour, and on a busy
  day, when several talk groups run well above their usual together, the
  list names them, they play first, and the routine talk groups wait. A
  display never falls more than 10 minutes behind the air: a call older
  than that is saved instead, listed under the now-playing line, and
  plays when you touch it. Each display logs what it played and why on
  its unit, and the Play log page (the header's link, on displays other
  than the kiosk) draws a day: each hour's conversations, kept whole or
  broken and by what, and one hour talk group by talk group, every call
  where it was on the air and where it played. The activity
  itself is metadata only: OP25 reports who keyed up, not what was said
  or where. The radio's entries stay in the list on every tab, so
  looking farther out never hides what is on the air round the station;
  the Radio tab shows the radio and the pinned warnings alone, and also
  OP25's own
  receiver: whether it is decoding the control channel and how fast, the
  site, the control frequency, the tuning error and when a call was last
  heard, so a quiet night can be told from a deaf receiver. When OP25
  answers but stops decoding, the P25 chip turns red and a warning naming
  what to check shows on every tab. Talkgroups are named as OP25 names them,
  from OP25's own tags files, with details and the encrypted flag from
  TowerWitch's RadioReference import, and placed by the county TowerWitch
  names; both are read again when they change. Each talkgroup's name in
  the list takes its color from OP25's Smart Colors (the `smart_colors`
  list in OP25's config), by OP25's own rule, so it is the same color on
  both pages.
- **A display that follows what the unit can hear.** With no radio source
  working it says WEB ONLY; a Radio tab appears when GhostNet, P25 or
  NOAA Weather Radio is set up; now and then one suggestion, drawn only from
  what is missing, each with its reason and dismissed with a press: a
  radio source to add only while the unit hears none, and on any unit
  what is wrong (a source down, the internet unreachable).
- **Settings from the page.** On this machine's display (or the ones in
  `settings.allow_from`), a Settings dialog sets the station position,
  the display, the public feeds, GhostNet, RAVEN (NOAA Weather Radio and
  its receiver meter), P25 (and its meters) and your own feeds, and a
  suggestion can open it at the right place. It edits only those lines of
  sitrep.toml, keeps its comments and a .bak, and SITREP restarts to take
  the change up. Opened from a suggestion, only that part can change and
  the map sets nothing, until you show all settings. Transmitting stays a
  hand edit.
- **Receive-only by default.** A receive-only unit never transmits: no
  Report button, no emergency switch, and RX ONLY on the bar. With an SDR
  dongle feeding JS8Call, it is a GhostNet listening post for anyone who
  may lawfully listen, with no transmitter at all.
- Reporting an event on GhostNet through GHOST, when you turn off
  receive-only and switch reporting on: a
  Report button on each event, on this machine's display only, showing the
  exact line before you press Send. Limits keep the net clear (each event
  once, a severity floor, a few an hour); the emergency switch lifts them
  for a set time and puts a banner on every display. Every report is sent
  by hand, and every one is logged.

## Running it

Python 3.11 or later, standard library only.

    ./sitrep.py --demo            # saved feeds from 2026-11-08, plus made-up GhostNet and P25
    ./sitrep.py --demo=web        # the same, web feeds only: what a unit with no radio sees
    cp sitrep.example.toml sitrep.toml   # set your station's lat/lon (or use Settings)
    ./sitrep.py                   # live feeds
    ./sitrep.py --receive-only    # never transmit, whatever sitrep.toml says
    ./sitrep.py --port 8096       # another port than sitrep.toml's (8095)
    ./sitrep.py --verbose         # debug lines in the log

Then open `http://<this machine>:8095/`. Add `?tier=local` to a display's
address to start it on one tier (otherwise it opens on the tab and view
it was left on), and `?theme=light` for a light page.

### Full screen, and on a touch screen

    ./launch.sh                   # this machine's SITREP, full screen; started if not running
    ./launch.sh --url http://192.168.1.139:8095/?radar=on   # another unit's
    ./launch.sh --windowed        # in a window with a close button
    ./launch.sh --install         # SITREP in the menu, with its icon, and on the desktop
    ./launch.sh --uninstall       # and gone again

`launch.sh` opens Chromium (or Chrome) full screen, with a profile of its
own, set for a finger: no pinch zoom of the page (the map keeps its own),
no swipe back, no menu on a long press, and under Wayland the on-screen
keyboard. The page gets an Exit button and no links out, since a window
opened from one would have no way back on a screen with no keyboard. On
any touch screen, launched or not, the switches and buttons are
fingertip-sized and a tap on a source chip says what its tooltip would.
When the launcher started SITREP, it stops it again when the window
closes. An address given to `--install` goes into the menu entry. The
icon is drawn by `tools/make_icon.py`.

## Tests

    for t in tests/test_*.py; do python3 "$t" >/dev/null || echo "FAIL $t"; done

The tests read the saved payloads in `sitrep/data/demo/` and never touch
the network. `tests/test_page.py` drives the page in a real headless
Chromium or Chrome, on the demo, clicking each tab as a person would
(`tests/_browser.py`, a small devtools client copied from ELMER's), and
`tests/test_audio.py` runs the P25 audio there against a stand-in Icecast. They fail, rather than skip,
when no browser is on the machine; a Pi kiosk already has Chromium.

## Not done yet

- NWS marine-zone alerts (small craft, gale) are listed but not on the map.
- Movements: aircraft from DarkStar, ships (AIS), ham spots.
- Local inputs: DarkStar, scanner logs.
- An armed relay of @GSTFLASH traffic under emergency operation. It is
  stubbed: it watches GhostNet and lists what it would have relayed, and it
  cannot send. DESIGN.md lists the questions to settle first.
- Offline street tiles (the dark map works offline already).
