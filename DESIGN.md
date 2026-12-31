# SITREP design notes

The reasoning behind the decisions. When this and the code disagree, the
code is right and this file has a bug.

## Shape

A server using only the Python standard library, a TOML settings file,
and a browser as the screen: the same shape as DarkStar and ELMER, so one
Pi can run any of them and one set of habits covers all three. The page
polls `/api/events` every five seconds, because polling recovers by itself
when a display's Wi-Fi drops and returns.

Each source is a URL, a parser and an interval, run on its own thread. A
parser is a pure function from bytes to Events, so the tests feed it saved
payloads. Each fetch returns that source's whole current set, so the store
replaces a source's events wholesale on a good fetch and keeps the last
good set on a bad one.

A failed fetch is tried again after a minute, because one failure is
most often a dropped connection: on 2026-12-10 S2's feed was reset on
half of the day's restarts and came back on the next try every time,
but the next try came twice the interval later, and the chip was red
for half an hour. Two failures in a row wait twice the interval, and
three or more four times, so a dead service is not hammered.

The internet coming back wakes them. On 2026-12-15 RedwoodFalls was
without it from 10:20 to about 12:38; the weather alerts were through at
12:41, but the news feeds, asleep for four times their half hour, stayed
stale until 13:05. So the first source out on the internet to get through
after a failure asks every other source still waiting out a failure to
fetch now, a second apart. One that fails again goes back to its own,
longer wait, and a source woken this way wakes nobody in turn, so a dead
service is asked once more and not once per source. A source on this unit
or this network (SongBird, GhostNet) answering again says nothing about the
internet and wakes nobody. At startup
the sources begin two seconds apart rather than all in the same second,
so twenty connections do not open at once over a Pi's wifi.

## Tiers

Local, Regional, National and Global are distances from the station
(150 km, 1,000 km and 2,500 km by default), never a guess from the text. An event with several
points is ranked by the one nearest the station: a warning covering twenty
counties is Local if one of them is. A tropical cyclone whose forecast
cone or wind field takes in the station is Local wherever its center is (Tropical
storms and hurricanes, below). An event with no position takes its
source's tier: Global for space weather and wire news, whatever the
operator set for a feed.

National is a distance too, not a border. A border would need a map of
every country on the unit and would still be the wrong size: the lower 48
are 4,500 km across and Belgium is 300, and a station in Europe wants the
continent more than its own country. 2,500 km takes in the lower 48 from
the middle of the US and most of Europe from its middle; a station in
Russia, China, Canada or Australia sets it wider.

Choosing a tier frames the map on it: Local, Regional and National fit
their ring around the station, Global shows the world, All goes back to
the opening view (the station at zoom 4), and Radio leaves the map alone,
since what a radio hears can be next door or a continent away.

Each display keeps its tab and where its map was left, the center and the
zoom, in the browser's own storage, saved as the map comes to rest and as
a tab is chosen (Scott, 2026-12-09). A reload, a restart of SITREP or a
reboot of the unit opens where the person in front of it left it; before,
every restart put a kiosk back on All at the opening view. `?tier=` in the
address still opens that tab, framed as choosing it frames it, and a saved
view that does not read is ignored.

The choice of view is also the display's biggest cost on a Pi. On the
OP25 Pi on 2026-12-09, the All tab (about 600 rows) at the continent view
held its browser at about 42% of a core, at rest; the Regional tab, zoomed
in, at 10%.

A tier's tab takes in the nearer tiers, on the map, in the list and in
its count: Regional is everything within the Regional ring (Scott,
2026-12-08). Each tab held only its own band, so the Regional map framed
the station's own counties and left out the Special Weather Statement
over them, which was Local. Global, the last ring, so holds what All
does, and differs only in framing the world.

## Field operations: the station where TowerWitch says

The station's position is a setting, typed once, and a unit that goes out
for the day is not there. Scott set a place 44 miles off in TowerWitch on
2026-12-30 and looked at SITREP: "I anticipated the unit believing it was
out on field operations until it restarted - but my location dot is at
home." TowerWitch was saying where it was; SITREP had no way to hear a
position from anything.

TowerWitch broadcasts a small packet on the local network every 25
seconds (UDP port 12345, the one ELMER hears), with its position whenever
that is its own: its GPS receiver's, or a place its operator set by hand.
`sitrep/position.py` listens for it.

- **While TowerWitch gives a place, the station is there.** The store's
  station is moved, and since tiers and distances are worked out when the
  picture is asked for, Local, Regional and National follow at the next
  poll, with nothing fetched again or restarted. The dot and the rings
  move; the map goes with a jump of 5 km or more (a place set by hand)
  and is left alone for a receiver's creep along a road.
- **The bar says so.** Where the station's name stands it says "Field:"
  and the place's name, in the caution color, with how far that is from
  the station's own position on its title and on the dot. A place within
  a kilometer of the station's own is the station said more exactly: it
  is followed and not called away.
- **sitrep.toml is never changed by it.** The station's own position is
  what SITREP starts with, so a restart is at home until TowerWitch
  speaks. The packet says where TowerWitch's position comes from, and
  "none" is TowerWitch with no position at all (it was closed and opened
  again, and starts at the unit's location): the station goes back at
  once. Silence changes nothing, and neither does a packet with no place
  from a TowerWitch that has only borrowed one (its receiver lost its fix
  and it took ELMER's word): a unit in a tunnel has not gone home. The
  last place of TowerWitch's own stands, as the last thing known.
- **TowerWitch says it every 25 seconds now.** The packet went out only
  when TowerWitch rebuilt its tower table, which is when its position
  changed: a place set by hand was said once, and a SITREP started later
  never heard it. TowerWitch sends on a timer since 2026-12-30, and at
  once when a place is set or let go.
- **Only a TowerWitch on this machine is believed, by default.** The
  packet is anybody's to send, and one that moved the dot would move what
  the operator is told is local. `[position] from` names another Pi's
  address for a unit whose TowerWitch is elsewhere, or "any".
- **The port is shared** with ELMER (`SO_REUSEADDR` on both), and a port
  that cannot be had is a line in the log and a try every minute, never a
  stop.
- **Nothing is sent.** The packet is heard and not answered, and the
  position goes where the station's own goes: to this unit's displays.

What does not follow: the state a talk group with no county is placed in
is still the one the station's own position is in, read once at the
start. The demo stands at its own town and listens to nobody.

Proved by `tests/test_position.py`.

## The list's order

Newest first, by each event's own time: when it was issued, or for a P25
talkgroup when its last call ended, so its entry goes back to the top with
each call and an alert that comes in between takes its place in line
(Scott's choice, 2026-12-08). It was local first, then by severity; that
kept a talkgroup's entry wherever its tier put it, and a call could be
heard with its entry out of sight. Severity still shows in every entry's
stripe and badge, on the map, and in the crawl when it is on, which
takes minor and above. And a severe or extreme event inside the Local
ring is pinned above everything else, newest first, marked "pinned", for as long as it is live
(Scott, 2026-12-08): steady radio traffic must not push a tornado warning
for the station's own county out of sight.

That line was too high. The same night, Grand Forks's Special Weather
Statement - a light wintry mix for the morning commute, with Wadena and
Hubbard counties in it, 53 km from Pequot Lakes - was the only Local alert
in the country, and ELMER's clock showed it while SITREP did not: it is
moderate, so it sank under every P25 call since 3:31 PM, and the crawl,
newest first from anywhere, was filled with small craft advisories, the
statement 198th of 442. So a moderate event inside the Local ring is
pinned too when it is a hazard to the people round the station - weather,
a NOAA radio alert, a quake, a volcano, a hazard, a disaster, an incident
(`events.HAZARD_KINDS`) - and not a P25 call or the news. The server
decides (`events.pinned`, sent as each event's `pinned`), so the rule is
tested where it is made.

Then the Regional ring too (Scott, 2026-12-12, once the pinned had their
own place beside the meters: "move the Regional advisories to the flanks
too"). On the OP25 Pi that evening nothing was Local, and a Special
Weather Statement 90 km out and two Winter Weather Advisories at 124 and
169 km sat in the list among the P25 calls. The same rule, a ring wider:
severe and up, or moderate and a hazard, inside Regional; nothing
farther out. On a unit with the default 1000 km Regional ring that is
more cards, which the bar's "+N more" holds.

A pinned alert's row gives its summary, the NWS's own line on what it is
about, under its name (Scott, 2026-12-09): "Special Weather Statement" and
a list of counties said nothing of what the statement was for. Other rows
keep to the name, the badges and the place, so the list stays short.

### The pinned warnings, in the bar under the map on a wide screen

2026-12-12. Scott: "I was thinking it might be useful to move the pinned
warnings down there to help the feed stay clean and clear of clutter."
The pinned last for hours, and the list is what just happened: on the
demo, its three held the top half of the panel above the first radio
call, and on a stormy night a dozen would push the radio off the panel.

- On a screen wide enough for the bar under the map (1400 px and up,
  `RAIL`, the meters' rule), the pinned are cards in the bar, and leave
  the list, which is then the timeline alone. The bar is shown while
  something is pinned, as it is while the meters are.
- Worst first, then newest: the row is read at a glance, and the worst
  thing is the first thing read. Each card gives the title, the
  severity, the distance, the age, the source, and the NWS's summary
  (or the place) on one line, cut with an ellipsis; the whole is in its
  tooltip and its popup.
- On every tab, as the radio is in the list: choosing National to look
  farther out must not hide a tornado warning for the station's own
  county. The Radio tab's list is then the radio alone.
- A card touched is an entry touched (`select`): the map flies to it.
  Its popup opened too, until 2026-12-18, when the detail card took its
  place ("An alert's detail card", below). The monitor's visit marks the
  card as it does a row.
- More than fit: the last card is "+N more", which shows every one, the
  bar growing to hold them, until "Fewer".
- Narrower, there is no bar (the meters are in the panel), and the
  pinned stay at the top of the list, as before.
- Built again only when what it shows changes, not on every poll.

The same evening: "splitting that row with the meters on it into 3
fields, with the meters in the center one and the standing alerts
flanking it on both sides." So the bar is three fields (a grid, the
sides `minmax(0, 1fr)`): the meters in the middle, as wide as they need,
the control channel still the middle of the bar, and the warnings either
side, two short cards stacked a side, two lines each, so the bar keeps
the meters' height. The worst two head either side, left then right.
On the OP25 Pi's kiosk the meters took 1,036 of its 1,920 px, leaving
about 410 a side. Where they leave less than 260 a side (the SongBird
needles and a calibration card beside the P25 meters, as in the radio
demo, whose meters fill 1,920), the warnings stand above the meters
instead, the row in two halves read left to right, and the meters under
it the whole width, as the first row was. The choice is made again when
the meters change (a card in or out, the calibration card, the JS8Call
line) or the bar's width does, not on every poll.

### The world's worst, and following an event

2026-12-18. A magnitude 7.1 east of Hokkaido was in the list, extreme,
and nowhere else, and Scott: "I thought we'd added a flag on the meter
banner (bottom) that showed critical events? ... seems significant
enough to follow, to me. I see no mechanism to add those or remove
those." Nothing had been lost: the bar had only ever held what was in the
Local or Regional ring, or near a followed place, and there had never
been a way to put a thing there by hand. Agreed with him before it was
built:

- **By themselves, the world's worst** (`events.world`): beyond the
  Regional ring, an extreme earthquake (magnitude 7, or PAGER red),
  volcano or disaster (GDACS red), and a tsunami Warning, Advisory or
  Threat. Not the weather: the country has an extreme warning somewhere
  most days and the world's are two hundred an hour.
- **For days, not the one** (2026-12-19). The day after, Scott: "I think
  there was a 7.4 in Japan today? Nothing on the program about it." It
  was the same earthquake (Japan's agency gave it 7.4, the USGS 7.1),
  and it was gone: the USGS's day feed lets an earthquake go 24 hours
  after it struck, and an event with no end of its own is dropped after
  `display.max_age_hours`, a day. That was known when the bar was built
  and only Follow was given a longer life; one of the world's worst
  should not need a hand to outlast the day. Now a severe earthquake
  (magnitude 6, or PAGER orange) is shown for two days from when it
  struck and an extreme one (magnitude 7, or PAGER red) for a week
  (`usgs.LASTS`), and beside an hour or day feed the USGS's week of
  magnitude 4.5 and up is fetched every half hour for its magnitude 6
  and up that the shorter feed has let go (`usgs.with_week`). The x
  still takes one off the bar. The two lengths are Claude's.
- **By hand**: Follow, in any event's popup but the radio's, keeps it in
  sight for a week (`events.FOLLOW_DAYS`), even after its feed drops it:
  the USGS's day feed forgets an earthquake after 24 hours. It is then
  shown from the copy last seen, its card saying "no longer in its
  feed". "Until removed" was the agreement; the week is so that a kiosk
  nobody tends does not fill with last month's.
- **Off**: an x on the card. It stops following, or takes one of the
  world's worst off, which then stays off; Follow in its popup puts it
  back. A warning for the station's own rings has no x: it leaves when
  it ends, and one display must not be able to hide a tornado warning
  from the others.
- **The unit's, not the display's** (`sitrep/follow.py`): every display
  shows the same, kept in `followed.json` in the state folder across a
  restart. Any display may follow or stop: it is a choice of what to
  keep in sight and changes nothing else.
- Each event in the picture says why it is kept: `pin` is "near",
  "followed" or "world". On the bar what is near comes first, then the
  rest, the worst first within each. On a narrow screen, with no bar,
  they are at the top of the list as the pinned are.

### An alert's detail card

2026-12-18. Scott: "when one clicks on an active alert's flag, that
should open the map to that region with the alert shown and a detailed
card informing users of the event's details (depth, duration, wind
speeds, or other pertinent information by alert type)." A card on the
bar had done what an entry in the list does: the map flew to the
alert's mark and its popup opened, with a title and one line.

- **The map** flies to the alert: to the whole of its area when it has
  one (its counties or its own outline), with room left for the card,
  else to its mark.
- **The card** opens on the map's left in place of the popup: the title
  and severity, the place, and then what its source gave of it, by its
  kind (`Event.details`, rows of a label and a text or a time, written
  by each source's parser):
  - an earthquake: magnitude and its type, depth, origin time, the
    strongest shaking and what people reported, felt reports, the PAGER
    level with what it means, the tsunami flag, the USGS's significance,
    and whether a seismologist has reviewed it. The shaking caption and
    the ShakeMap's lines show with the card as they do with the popup.
  - a weather alert: when it starts and ends, the Weather Service's
    WHAT, WHERE, WHEN and IMPACTS points, or a storm warning's hazard,
    who saw it and its impact, or its text when it has no points; the
    gusts, hail, tornado and damage threat it names; what to do; how
    urgent and how sure; and the office that issued it.
  - a tsunami bulletin: its level, magnitude and depth, the center's
    evaluation, forecast and recommended actions in its own capitals
    (put in sentence case its "KURIL ISLANDS" lost theirs), and who it
    is for.
  - a disaster (GDACS): the alert level and that it measures harm, the
    size, the people affected, when it began and how long it has run.
  - a volcano: the ground level and the aviation color, each said whom
    it is for, the observatory and its synopsis.
  - a world weather warning, a NOAA Weather Radio alert, a natural event
    from orbit: what each carries. Anything else: its summary.
  Times are in the display's own time, with the zone. Under them, the
  event's own buttons, as its popup has: Follow or the x's work, Source,
  Edit incident, Report.
- **Asked for when opened** (`/api/detail`, `Store.detail`), not sent in
  the picture every display polls: six hundred weather alerts' points
  and instructions would make that several times its size on a Pi.
  Nothing is fetched from outside for it: the unit already has them.
- **Details**, in any event's popup, opens the same card, so it is
  reached from the list and the map too. The radio's entries have none.
- It closes by its x, by Escape, when another is opened, and when the
  Monitor shows an alert of its own.

The crawl runs the nearest ring first - Local, Regional, National, Global -
newest first within each, at the display's floor, 25 long (`events.crawl`;
the server sends its order as `crawl`, by key). The country's alerts still
fill what the station's own leave.

The ticker that ran it along the bottom is switched off (Scott,
2026-12-09), commented out in `index.html` with the Settings dialog's
"Ticker from", and kept for a use that may come: the list beside the map
says more, and a click on the map more again. It also kept the browser
busy. In a headless Chromium on the dev box, drawing the Pi's live picture
at 1920 by 1080, the page took 65 to 79% of a core with the ticker
scrolling, 76% with it slowed to under a third of its speed, and 3%
without it, radar on and every marker drawn. A scroll costs its frames,
not its speed. To put it back, uncomment the footer and the
"Ticker from" in `index.html` and its line in `SETUP_INPUTS` in `app.js`.

News from the stations' feeds has a column of its own left of the map
on a wide screen, and on a narrower one a line along the bottom that
steps instead of scrolling ("The news line", below).

## The map's ground and the radar

The dark map is ELMER's station clock's (its regional map), drawn in the
browser by `static/darkmap.js` on Leaflet's grid, tile by tile in Web
Mercator: Natural Earth's shaded relief at half brightness, the sea and
lakes a dark blue that is not the radar's, rivers, faint US counties, state
lines and heavier national borders. The files are ELMER's, copied into
`static/maps/` (5 MB, and the county outlines below): Natural Earth and the US Census's cartographic
boundaries, all public domain. It is the default because events and radar
are what the eye should go to, and because it needs nothing from outside:
a unit with no internet still has a map. Its weakness is close in: the
relief is about 10 km a pixel and there are no place names, which is what
Street, the tile server, is for.

The radar and the snow and ice are drawn on the Dark map only (Scott,
2026-12-11: "hold the radar screen for a map that shows it better (the
dark theme does this well)"). Over street tiles the radar's greens and the
snow's faint white were lost among the roads and parks. On Street their
rows are dimmed and their switches cannot be pressed; a display keeps its
choice, and both come back with Dark. Nothing is asked for either while a
display is on Street. Street draws the road conditions instead (below).

The radar is off until a display turns it on, and each display remembers
that, so a fetch happens only because somebody asked for it. Two sources,
one at a time so their colors never mix:

- NOAA nowCOAST, the NWS base reflectivity mosaic, while three quarters of
  the view or more lies in one of its five regions. The unit asks for the
  whole region in Web Mercator (the lower 48 at 4000 by 2612), so the
  request names the region and never the station, exactly as ELMER does;
  the region's capabilities say when the newest picture was made, and one
  already held is not asked for again. At most every five minutes.
- RainViewer elsewhere: the world's national radars composited into
  tiles, free for personal and educational use with credit, to zoom 7 and
  no faster than 100 requests a minute from one address. The page asks the
  unit for tiles and the unit asks RainViewer, keeping 400 and holding
  itself to 90 a minute. RainViewer sees which tiles are viewed, as a tile
  server does.

The page says which source it is showing and how old the picture is, and
the drawing is SITREP's, not an official product. A failure keeps the
last picture and its time, and leaves a line in the log.

### Rain and snow on the radar

Over the lower 48 the radar is painted by what is falling (Scott,
2026-12-09): rain in greens, yellows and reds, snow in blues, the way most
people expect a radar to look. nowCOAST's reflectivity has one scale for
everything, so snow and rain looked alike, and its weakest echoes are
cyan and blue, which read as snow.

The type is the NWS's MRMS surface precipitation type, a 1 km picture
every two minutes from opengeo.ncep.noaa.gov, the server behind
radar.weather.gov. With each new reflectivity picture the unit asks for
the type picture nearest its time (within five minutes), for the same box
at the same size, so the two line up pixel for pixel. The browser paints:
nowCOAST's legend gives each of its colors a dBZ, and the type picture
says rain or snow for each pixel. On a Pi 5 that takes about 0.4 s every
five minutes. A failure costs the colors, never the radar: the picture is
then shown as it comes, and the log says why.

MRMS's picture has no legend (its key comes back blank), so its colors
were read against what airports reported falling under them
(`tools/ptype_check.py`, 2,693 METARs, 2026-12-09):

| Color | Airports under it with something falling | Taken as |
|---|---|---|
| dark blue | rain 24 of 24, 5 to 14 C | rain |
| grey | snow 4 of 4, -8 to -1 C | snow |
| cyan | rain 2 of 2; dry airports -0.3 to 7 C | rain (MRMS's cold rain) |
| red | none that day | hail, painted as rain by strength |

`tests/test_ptype.py` checks the page's key against those airports, kept
in `tests/data/`. The check should be run again on days of mixed weather.
MRMS says rain, snow or hail; it does not say freezing rain or sleet, so
the map does not either. About a third of the echo has no type, nearly
all of it under 20 dBZ, echo MRMS judges does not reach the ground; it is
drawn a faint grey, as nowCOAST draws its weakest. And about half the
airports reporting light rain or snow that night were under no echo at
all: precipitation too light for the radar to see.

Outside the lower 48 nothing changes: Alaska, Hawaii, the Caribbean and
Guam come as nowCOAST draws them, and RainViewer's world composite shows
snow in a paler blue of its own.

### Snow and ice

Snow cover and sea ice (Scott, 2026-12-09) are a third switch on the map,
off until a display turns it on, like the radar. They come from the US
National Ice Center's daily analysis, IMS, which NSIDC keeps as dataset
G02156: the whole Northern Hemisphere on a 24 km polar stereographic grid,
each cell open water, bare land, ice or snow. Analysts draw it once a day
from satellites of several kinds and reports on the ground, so it has no
holes where there was cloud, as a single satellite's snow picture does.
The day's file is a gzipped text file of about 28 KB, posted about 14:10
UTC.

The unit draws three things from it (`sitrep/snowice.py`, about a tenth
of a second on the dev box):

- a faint white fill over the snow and the ice, a picture in Web Mercator
  from the equator to 85 degrees north, so it lies straight on the map.
  A line alone did not say which side the snow was on, and in the
  mountains of the West it was a scribble of small loops;
- the snow line, a solid sky blue (#2ab3f7), where snow-covered land
  meets bare land. It was white until 2026-12-09, the same white as the
  fill under it; the blue is the one the Pi's OP25 gives Brainerd Baxter
  Police;
- the ice edge, a dashed pale cyan, where ice meets open water. The
  dashes and the paler color keep it apart from the snow line where the
  two meet along a frozen coast.

The lines follow the edges of the grid's cells, the steps smoothed and
thinned to what shows; patches smaller than about 190 km of edge are left
to the fill. They sit in their own pane, over the ground and under the
radar and the events. The grid's geometry is NSIDC's (Ims24km.gpd): a
sphere of 6371.2 km, true at 60 N, 80 W straight down, 23,684.997 m a
cell. A cell's corner lands within 0.16 degrees of where NSIDC's table of
corners puts it, under a cell.

The page asks the unit once an hour while the switch is on, and the unit
asks NSIDC for the year's listing at most once an hour, and for a day's
file only when the listing names one newer than the one held. In the
first days of January it looks in last year's listing too. The same file
goes to everyone. The panel names the Ice Center and the day; the drawing
is SITREP's, not the Ice Center's product. A failure keeps the day held,
says so beside the switch, leaves a line in the log, and is not tried
again for ten minutes. The day's file is kept in the state folder
(`state/snowice/`, the one file), and a unit that starts again draws it
at once, before NSIDC is asked: on 2026-12-11 NSIDC answered HTTP 500 to
everything from midday, and each restart of the kiosk that afternoon,
with the day held only in memory, left its map with no snow line. The
demo has a saved day, November 7.

### Road conditions, on the Street map

Scott, 2026-12-11: "add road conditions to the street map ... The
ability to click and see road conditions in an instant would be a nice
feature." Street is drawn whenever a display shows it, with no switch of
its own: Street is the roads map, as Dark is the weather map.

The source is two public ArcGIS layers of Iowa DOT's, CC BY 4.0, with no
key: "Winter Road Conditions - Midwest Region", each state DOT's own
report for Minnesota, Wisconsin, Illinois, the Dakotas, Nebraska, Kansas
and Missouri, and "Iowa 511 Winter Road Conditions" for Iowa, which the
Midwest layer leaves out. MnDOT publishes no keyless feed of its own that
could be found (511mn.org has none documented; Wisconsin's and the other
511 APIs need a key), and Iowa DOT gathers the neighbors' reports for its
own map. Both layers grade a highway segment in the same five classes,
drawn in the publisher's colors: Seasonal (normal for the season, green),
Partially Covered (blue), Completely Covered (magenta), Travel Not Advised
(purple) and Impassable (red). On 2026-12-11 there were about 8,000
segments; Minnesota's 882 each name their stretch ("MN 89, between MN 11
and Canadian Border"), carry MnDOT's own words for it ("Damp Pavement With
Slick Spots") and link to the segment's page on 511mn.org. About 1,000,
nearly all Kansas's, carried no class, and are left out rather than guessed
at, as are the ones marked inactive. A report marked stale is drawn, and
its popup says the state has not refreshed it lately. The layers are kept
from October 15 to April 15, updated every 10 minutes; out of season a
report can be old, and the popup gives each one's time.

The unit asks for the whole of both layers (`sitrep/roads.py`), never the
area round the station: a box round it would say roughly where the station
is. That is about 480 KB on the wire, in pages of 2,000, at most every 10
minutes and only while a display shows Street, on a thread of its own so
the page that asked is answered at once with what is held. A failure keeps
the reports held, with their times, says so on the map, leaves a line in
the log, and is not tried again for 5 minutes. The reports are kept in the
state folder (`state/roads/`), so a start with ArcGIS down still draws
them.

The page asks its unit only for its view and a quarter round it, and again
when the view leaves that, or every 5 minutes; zoomed out past 7, only the
segments worse than Seasonal, so a Pi's browser is never asked to draw all
8,000. A seasonal road is a thin faint green, so a bad stretch stands out.
The roads have their own pane, over the alerts' county shading, since a
winter storm warning's counties are where the roads matter most, and under
the events. Touching a road opens its report from what the page already
holds, nothing more is asked: the route, the stretch, the class, the
state's words, when and by whom, and the state's page for it (not on the
kiosk, which has no way back from a link). A line a few pixels wide is
hard to hit with a finger, so each is drawn twice: once to be seen, and
once 16 pixels wide and invisible, to be touched. The demo has the real
reports of 2026-12-11 round Des Moines, all Seasonal that day, their times
moved back to the demo's.

### Clouds, temperature and wind

Scott, 2026-12-12: "a temperature map that shows a visual overlay of
temperature variations, a cloud cover map that shows the clouds and
types as an overlay." Two more switches on the Dark map, off until a
display turns them on, and the second and third of the maps a display
shows in turn (below). Both are asked for whole (`sitrep/overlays.py`):
the same box, -130 to -60 and 20 to 60 degrees, at the same size, 2000
by 1572, in Web Mercator, so they lie straight on the map, line up pixel
for pixel, and a request names the box and nothing about the station.
Public domain, both. The box reached 50.5 N, the top of the clouds'
picture, until 2026-12-13, when the temperature went into Canada
(below).

- **Clouds**: nowCOAST's `goes_longwave_imagery`, GOES-East and West's
  band 14 (11.2 um) composite, a picture every five minutes, the radar's
  service. Asked about at most every 5 minutes, fetched only when
  nowCOAST has a newer one. nowCOAST draws it white for cold and black
  for warm; it is asked for as JPEG, about 190 KB where PNG is 1.16 MB,
  since the page reads its grey levels and nothing else. The composite
  stops at 50.55 N, which covers a 300 km Regional ring round central
  Minnesota (to about 49.3 N) but not Canada beyond it. North of that the
  picture nowCOAST sends is black, warm ground, so no cloud is drawn
  there: the clouds end at 50.5 N, as they always did.
- **Temperature**: the National Digital Forecast Database's air
  temperature, 2.5 km, from the NWS's map service
  (`mapservices.weather.noaa.gov`, `NDFD/NDFD_temp`). Its 0 to 24 hour
  mosaic lists the hours the newest forecast holds (layer 3's
  footprints); the unit picks the hour valid nearest now and asks for
  that one picture (`time=`), PNG, about 550 KB, at most every 30
  minutes, and again only for a nearer hour or a newer forecast. Its
  first hour is often two or three ahead of the clock (at 23:20 UTC on
  2026-12-12 the newest forecast, issued 23:00, began at 02:00), so the
  map says "forecast for 8 PM", never "now". The NWS draws it in a fixed
  scale, a color a degree Fahrenheit from -30 to 108 (its legend, read
  2026-12-12, is in `overlays.js`), which is how the page reads the
  temperature back out of the picture.

Infrared alone cannot tell a low cloud from cold ground. On a December
night a clear field of snow in Minnesota is as cold to the satellite as
a deck of stratus, and a fixed grey for "cloud" painted the whole state.
So the page paints the clouds from both pictures: a pixel is cloud where
the infrared is colder than the air there by a margin. The grey of clear
ground at each air temperature was read off the two pictures of
2026-12-12 23:15 UTC over the lower 48: the darkest tenth of the
infrared's pixels at each 5 F of the forecast (`IR_CLEAR`: 146 at 0 F,
118 at 20, 85 at 40, 71 at 60, 62 at 80). The margin is 18 grey levels,
more in the cold (a quarter level a degree below 40 F), because clear
snow under a still night sky runs colder than the air two meters above
it. Where the forecast has no temperature (the sea, Canada, Mexico), the
nearest it has is used, filled outward on a grid of 8 pixels. Without
the temperature picture at all, a fixed stand-in (clear ground at about
25 F) is used and the map says the clouds are a rough guess. The cost,
honestly: fog and stratus about as warm as the ground under them are not
told from it, and are not drawn.

Scott, 2026-12-16: "I'd like the cloud screen to appear more volumetric
if possible." The three paints alone were flat, a colored stain on the
map. The infrared's grey is how cold a top is, which is how high it
stands, so the page lights it as a map lights hills (`RELIEF`,
`paintClouds`): the grey, smoothed two pixels each way so the relief
follows the clouds and not JPEG's blocks, is the height; the sun is low
in the northwest, a hillshade's convention, so a slope rising to the
southeast is painted up to a third brighter and one falling as much as
half darker; and anything up to seven pixels toward the sun that stands
higher than a pixel by more than five grey levels a pixel shades it,
darker the taller, black on clear ground at up to about a quarter
opacity. The kind's color and how opaque a cloud is are as before, so
the key still reads. The light is the map's, the same day and night,
not the real sun's, and the heights are exaggerated: a pixel is about
4 km and a storm's top 12. It costs about as much again as the flat
paint did (on the development machine 180 ms against 90 for the whole
picture), once for each new picture, every five minutes at most.

Scott, the same day, with the relief on a unit's screen: "perhaps we
should add a slider in settings to adjust it to the user's taste?"
`[display] cloud_relief`, a percent from 0 to 200, 100 as first drawn,
and **Cloud relief** in the Settings dialog. It multiplies the lighting,
the shading and the shadows' darkness; 0 skips the relief altogether and
paints the clouds flat, as they were before. Taste is set by eye, and a
save restarts SITREP, so the slider does not wait for the save: let go,
it paints the clouds on the map behind the dialog again at that strength
(the layer's key carries the strength, so this is the ordinary redraw),
and closing the dialog without saving puts them back. It is the unit's
setting, not a display's, like the rotation's.

#### Beyond the US: Environment Canada's temperature

Scott, 2026-12-13: "is no temperature data available for Canada, or do
they really exist in a vacuum?" The NWS's forecast is the US's alone.
Environment and Climate Change Canada publishes its models through MSC
GeoMet (`geo.weather.gc.ca`), free and with no key. Its 2.5 km model
(HRDPS) stops on a curve through the middle of the US, so it could not
fill the box; its 10 km one (RDPS) covers the whole of it, Canada,
Mexico and the sea, every hour four days out. Scott chose, of two ways:
the NWS's in the US, as fine as before, and RDPS only where the NWS's
picture is empty, over replacing the NWS's with RDPS everywhere, which
would have had no seam but been coarser in the US.

GeoMet draws its pictures only in its own styles, which step 5 C, and
refused a style sent with the request (an SLD: one with the NWS's 140
colors was too long for an address, and a short grey ramp was ignored,
2026-12-13). So the unit asks its coverage service (WCS) for numbers: a
TIFF of 32-bit floats in degrees C, on a 0.2 degree grid over the box
(350 by 200, about 15 by 22 km at 46 N), 280 KB, read with the standard
library (`read_tiff`). RDPS's own 10 km would be 1.4 MB a fetch; 0.2
degrees is ample for a fill beyond the border. The unit asks for the
hour the NWS's picture is for, so the two meet as one forecast hour (the
NWS's nearest hour is often two or three ahead of the clock, and a fill
two hours off showed). It goes to the page as JSON, tenths of a degree
as 16-bit whole numbers in base64, and the page blends between grid
points and paints each empty pixel in the NWS's color for its degree
Fahrenheit (`fillTemps`), so one key reads both. The clouds then have a
real air temperature over Canada too, where before they took the
nearest US one. On 2026-12-13 at 7 PM the border close up showed no
seam.

#### Wind

Scott, 2026-12-13: "The maps should include a wind map." RDPS's wind 10 m
above the ground, from the same service the same way: two grids, the
speed (m/s) and the direction it blows from (degrees true; GeoMet's own
arrows at 47 N 100 W pointed east where the grid said 262). The unit
turns them into the wind's east and north parts, so the page can blend
between grid points without the direction wrapping at north. The page
draws its own arrows, one every 46 screen pixels, again after each move:
GeoMet's arrow picture, stretched over the box, would be a few huge
blurred arrows at a Local zoom, and its styles key the wind in km/h or
knots, never mph. Each arrow points the way the wind blows and is
colored by its speed in six bands of the display's units; a ring is
calm. Asked for at the hour nearest now, at most every 30 minutes, and
fetched again only for a new hour: 560 KB an hour while a display shows
it. In the turn after the temperature.

Scott, 2026-12-16: "I like the looks of the wind map, but I'd like to
animate it so it shows the different wind speeds represented by the
speed of the reported wind in an area." The arrows stay, and over them
streaks drift (`WIND_FLOW`, `WindLayer._step`): a few hundred points,
one for about every 2,600 square pixels and 900 at most, each moved on
every frame by the wind where it stands, 4.9 screen pixels a second for
each m/s (10 mph is 22 pixels a second, 40 mph is 88), with a white tail
0.3 s of its travel long. The pace is tied to the screen and not to the
ground, so it reads the same at any zoom: it compares one wind with
another, and says nothing of how long air takes to cross the map. A
streak lives 2.5 to 5 seconds, fades in and out, and starts again
somewhere else when it is done, leaves the screen, or reaches calm
(under 0.45 m/s, the arrows' ring), no forecast, or the map's panel or
caption. The wind is sampled once for each view on a 24-pixel grid, not
at every streak every frame.

It is built to spare a Pi, which a redraw on every frame has cost
before (the pulse, below): 15 frames a second, not 60; no fading
trails, which are a whole-screen blend a frame; each frame is one wipe
of the canvas and three strokes, the streaks sorted by how faded they
are. Nothing runs while the wind map is not shown, while the page is
hidden, or during a zoom. Headless on the development machine at 1920
by 1080, the browser took 10.9% of a core with the streaks and 3.5%
with the arrows alone. `[display] wind_motion = false`, or **The wind
map in motion** in Settings, leaves the arrows still.

Environment Canada's data is under the Open Government Licence - Canada,
which asks for its words in the credit, and the map's credit line says
them.

The kind of cloud is the grey alone, which is how cold its top is: below
148 (warmer than about -20 C) low, from 148 to 203 middle, above 203
(colder than about -40 C) high, cirrus and the tops of storms. These are
the usual rough bands of cloud-top temperature, not a cloud-type
product. The paint blends across each boundary over 30 levels, because a
deck lying right at one otherwise came out as a patchwork of JPEG's
8-pixel blocks. Painting takes about 170 ms on the dev box's i7 for the
whole picture, once per new picture, every five minutes at most.

The temperature is drawn as the NWS sends it, at 0.55 over the Dark
map, with a key from -20 to 100 F (in Celsius on a unit set to
kilometers). The panes go ground, temperature, snow, clouds, radar, so
the two can be shown together, though the rotation shows each alone.

The demo has the two pictures of 2026-12-12 (about 450 KB: the infrared
as a greyscale JPEG at quality 60, the temperature as a PNG of its own
93 colors, every pixel as sent), timed to the demo's clock.

### The maps in turn

Scott, 2026-12-12: "add a few more maps, and have the unit sequence
through them", and then "something that is flexible and adapts to
situations in addition to a few 'standard' maps that provide awareness."
This is the standard part, stage 1: a display with Rotate on (the
panel's switch, or `?rotate=on`) shows the radar, then the clouds alone,
then the temperature alone, each for 20 seconds, on the Dark map where it
is. Which maps, and how long, are the unit's (`[rotation]`, in Settings),
whether to rotate is each display's: a kiosk rotates and a laptop on the
same unit does not. Stage 2 is the roads map, which joins the turn while
something calls for it and leaves when it clears (below).

The rotation changes the layers, never the view. The operator chose that
area; flying the map about costs the Pi its frames (the All tab at
continent zoom ran its browser at 38% of a core against 7% for Regional),
and the view saved for the next start would be whatever was up at the
time. The radar map turns the radar on whether or not the panel's switch
is, with the snow as the panel has it; the clouds and temperature maps
show only themselves. Off, the panel's switches are what show again. Each
map's picture is painted once and kept while the turn goes round
(`radarShow`, `overShow`): the first version threw it away at every
change and fetched and painted it anew, the lower 48's radar (4000
pixels wide, 146 ms on the i7) once a minute, and the OP25 Pi's kiosk
browser averaged 41% of a core over a minute that evening, against 11%
before, with the station playing too.

A person comes first. A touch, a scroll or a key holds the rotation for a
minute, so what they were looking at stays; so do the monitor showing an
alert, an event's popup open, and any dialog; Hold holds it until Go on.
Scott, 2026-12-22: "if a user fails to reach the machine in time to hold a
particular screen, how do they navigate back to it?" The caption has a
button back and one on (‹ ›, either side of "2 of 4"), which show the map
before or the next in the turn as it stands and hold it as Hold does,
until Go on. Two buttons, not a name for each map: six names would wrap to
a second row of fingertip-sized buttons across a 7-inch screen's map, and
any map is at most three presses away. With one map in the turn there are
none.
A hidden page does not turn. On Street the rotation does not run, and
says so: its maps are the Dark map's. The caption at the top of the map
says which map, how old by SITREP's clock (the demo's runs on a saved
day), its place in the turn, and the key, and is there whenever clouds or
temperature are shown, rotating or not.

Stage 2, the roads map. Scott: "when there is a pertinent road condition
alert, warning, watch, or the like within the region of the station, it
should be included in the cycle." Two things call for it, either one:

- an NWS alert inside the Regional ring (tier local or regional) whose
  title begins with one of the road alerts (`ROAD_ALERTS` in
  `overlays.js`): Blizzard, Winter Storm and Ice Storm Warnings, the
  Winter Storm Watch, the Winter Weather, Freezing Rain, Freezing
  Drizzle, Freezing Fog and Dense Fog Advisories, the Snow Squall and
  Lake Effect Snow Warnings, and the Flash Flood Warning. The NWS has no
  "road" alerts of its own; these are the ones whose warning is, in
  effect, about driving. A Frost Advisory or a Flood Warning on a river
  is not.
- a highway inside the Regional ring that the state DOT reports
  Completely Covered or worse, on a report it has kept fresh. That is
  what catches the morning after the storm, when the alerts have expired
  and the roads have not.

The Regional ring and not the Local, since a driver's trip runs that far
and a storm coming arrives from there; the operator sizes the ring. The
roads map comes up at the next turn when it joins, rather than after the
rest have had their turn, then goes first in each turn and stays twice
the seconds, since it carries news and the standard maps do not. The
caption says what brought it in, nearest alert first, and how many
stretches are covered or worse. Nothing is fetched to decide but what
the unit already has: the alerts are on the page, and the roads are the
unit's own answer, asked of it every 5 minutes zoomed out
(`roadsWatch`), so it answers with only the roads not seasonal, a few
kilobytes. The unit's fetch from the DOTs is the one Street uses, the
whole region, at most every 10 minutes; it now runs also while a display
rotates with `rotation.roads` on, so What leaves a unit says so.

The map draws the road conditions on the Dark map, in the same pane and
colors as Street, and keeps the view like every map in the turn; at
regional zoom only the roads worse than seasonal come back, which is
what the map is for. `rotation.roads` (on by default) turns it off for a
unit that never wants it; with `map.roads` off it never joins.

## Severity

One scale for every source, 0 to 4: info, minor, moderate, severe,
extreme. Each source's own scale maps onto it:

| Source | Mapping |
|---|---|
| USGS | M4 minor, M5 moderate, M6 severe, M7 extreme; PAGER yellow, orange or red raises it |
| Tsunami centers | Warning extreme; Advisory and Threat message severe; Watch moderate; Information Statement and a cancellation info |
| NWS | its own Minor, Moderate, Severe, Extreme |
| NHC | by the storm's wind: 64 knots and up (a hurricane) extreme, 34 (a tropical storm) severe, less moderate |
| SWPC | NOAA scale level 1 to 4; level 5 is shown as extreme |
| GDACS | green minor, orange severe, red extreme; the level is the color of the title, not a word in it |
| EONET | storms, volcanoes, floods moderate; others minor |
| USGS volcanoes | the higher of: ADVISORY or YELLOW minor, WATCH or ORANGE moderate, RED severe, WARNING extreme |
| GVP weekly | new eruptive activity moderate, continuing activity minor |
| S2 Wire | ROUTINE info, PRIORITY and URGENT severe, FLASH extreme |
| S2 incidents | moderate; severe when the marker counts anyone killed |
| RSS | the feed's configured severity, info by default |

Color is never alone: every badge says the word too. A weather alert's
area has a second color, its kind of weather, with a symbol beside it
for the same reason (NWS placement, below).

GDACS writes its alert level as the first word of every title: "Green
earthquake (Magnitude 6M, Depth:186.875km) in Argentina". Down the feed
panel that read "Green ... Green ... Green", "as though that means
something to the reader" (Scott, 2026-12-30). The word comes off the
title (`rss.gdacs_title`) and the level is the color of the title's
letters instead, in the list and in the feed panel: "Recoloring the font
communicates multiple things simultaneously, and prevents adding clutter
to a busy screen." The color is still not alone. The entry's badge says
the severity the level maps to, the detail card says "Alert level:
Green", and the title says it to a pointer. A title GDACS begins some
other way ("Drought is on going in ...") is left as it wrote it.

## NWS placement

Most NWS alerts (323 of 339 on 2026-11-07) arrive with no polygon, only
SAME county codes. `sitrep/data/counties.csv` puts each county at its
Census internal point; `tools/build_counties.py` builds it from the
public-domain 2024 Gazetteer. It ships with the program and is never
fetched. Marine zones are not in it, so marine alerts are listed but not
placed; shipping the NWS marine-zone centroids is the next fix.

An alert placed by county also carries the counties' FIPS codes
(`counties` in the snapshot), and the page shades them, each county's
outline in the alert's severity color, so a statement for thirty-five
counties shows as the thirty-five and not one dot (Scott, 2026-12-08). SongBird's alerts, placed by the same table, are shaded too.
The outlines are `static/maps/county-areas.json` (440 KB), built by
`tools/build_county_areas.py` from the Census's 2024 cartographic
boundaries at 1:20m, public domain and the same vintage as the
Gazetteer's points, so every county an alert is placed by has its
outline (Connecticut by planning region, as both have it). The page
fetches it from the unit the first time an alert wants it. Only the
alerts within the Regional ring are shaded, and whichever one is
selected: on a given evening the NWS has several hundred out across the
country, and shading every county under all of them would bury the map
and load a Pi. Zones are not counties - the NWS splits Polk County, MN,
into West and East Polk - so a split county is shaded whole.

The kind of weather. Scott, 2026-12-22: "advisory types should be
distinguished by color and strength", and of the color: "so the map has
the tell at a glance from across the room", with "a small key on the map
indicating the color's significance". Until then an alert's area was its
severity's color and nothing more, so a Winter Storm Warning, a Flood
Warning and a High Wind Warning in the ring were the same orange, told
apart only by opening them. Now:

- The fill is the kind, one of eight (`HAZARDS` in `app.js`, the colors
  `--haz-*` in `style.css`): thunderstorm and tornado, snow and ice,
  flood, wind, heat and cold, fire weather, fog smoke and dust, coast and
  water. Eight, not the NWS's own hazard colors: it has over a hundred,
  which nobody knows at a glance.
- The kind is by the words of the alert's name, the first kind in the
  table with a word in it. The order is what makes a Wind Chill Warning
  heat and cold and not wind, a Coastal Flood Advisory the coast's and a
  Freezing Fog Advisory fog. It is worked out on the page, from the
  title, so NOAA Weather Radio's alerts heard by SongBird, which carry the
  same names, get it too, and nothing in the snapshot changed. Only the
  NWS's alerts: a world weather warning or a headline with "flood" in it
  has none.
- Strength keeps the severity's color, which is the one color scale every
  source shares: on the outline, and on the badge. Warning, watch or
  advisory, the last word of the name, is how the outline is drawn: 2.5
  px, 2 px dashed, 1 px, and the fill 0.42, 0.3 and 0.22 opaque. The
  NWS's severity field blurs the three (a watch and a warning can carry the same
  severity), and the line does not.
- A symbol for each kind, drawn here (16 by 16, no font to be missing on
  a Pi), on a badge of the severity's color in the middle of the area,
  before the figure where there is one, and on the list's and popup's
  badge. This takes back part of 2026-12-09's "no dot over a shaded
  alert": the badge is how the kind is read without color.
- The key (`hazardKey`), at the foot of the map on the left, lists the
  kinds shaded now and no others, and is hidden with none: eight rows
  every day would be a legend nobody reads, and two rows on a day with
  two kinds is the whole lesson. It stands above the storm surge key
  when both are up.
- An alert of no kind (a Special Weather Statement, a Hazardous Weather
  Outlook) is as all were before: its severity's color, faint, no badge.

A storm-based warning (tornado, severe thunderstorm, flash flood, a
river's flood warning) comes with its own polygon, and that is drawn
instead, by the same rule (Scott, 2026-12-09): `shape` in the snapshot,
its rings as [lat, lon] to about 10 m (`geo.geometry_rings`). An info
alert is neither shaded nor drawn: NOAA Weather Radio's weekly test, heard
by SongBird, would otherwise paint the station's own county every Wednesday.

A shaded alert has no dot (Scott, 2026-12-09): a dot over the shading
said nothing the shading did not, and the shading is clicked for the
alert's popup instead, or chosen in the list. Any alert's marker, dot or
badge, is at `mark` in the snapshot: of its points, the one nearest their
middle (`Store._mark`), so it sits among its counties and in one of them.
It used to sit on whichever county was nearest the station, at the edge
of the shading; that county still sets the alert's distance and its ring.

An alert with a number shows the number: "a number inside the circle
representing the warning" (Scott). `nws.figure` reads it. The feed gives
it as a field only for thunderstorms (`maxWindGust`, `maxHailSize`), so
for the rest it comes from the forecaster's words:
- the highest gust, in "gusts up to 60 mph" and "gusting as high as 30
  to 40 mph";
- the largest snow range, in "total snow accumulations of 5 to 10 inches",
  numbers in words included;
- the coldest wind chill or temperature, for cold, frost and freeze alerts
  ("as low as 35 below zero" is -35);
- a heat index.

Words that match none of these give no figure, never a guess: "low
temperatures in the middle 30s" is none, and so are knots. On the night of
2026-12-09, every wind alert in the country gave a gust and every winter
alert its snow, but Grand Forks's wintry mix gave nothing. The figure is
in the display's units on a badge of the severity's color. Zoomed out on
the country, a dozen high wind warnings in Wyoming made one pile of
labels, so a badge that would cover another gives way: the worse alert
keeps its figure (the larger figure, between equals), and the other
shrinks to a dot of its color beneath it. It is still clicked, with its
figure in its tooltip, and the check is done again at each zoom.

An alert's summary is a line of the NWS's own words on what it is about
(`nws.gist`), as ELMER's station clock has it, copied from ELMER's
`wxalerts.py` (the two share no code): the feed's `headline` is
boilerplate, "Special Weather Statement issued December 8 at 3:31PM CST by
NWS Grand Forks ND", which said nothing a statement is about. In order:
the forecaster's NWSheadline unless it only repeats the event and its
times, the "* WHAT..." bullet, a storm warning's "HAZARD..." line, the
description's first sentence past a product code; 160 characters at most.
Headlines come in capitals and are put in sentence case, with the days,
the months ("May" only before a date), the hours, zones of time, road
numbers and the names the NWS writes mid-sentence in the feed or as an
alert's counties given their capitals back. Nothing more is asked: it is
in the alert already fetched.

## Tsunami bulletins

2026-12-18. Scott, having missed an earthquake and asked what SITREP had
for tsunamis: "add a tsunami.gov source for the warning centers'
bulletins | also add a tsunami siren as part of the alert." Until then a
tsunami reached SITREP three ways, none of them the bulletin: the USGS's
flag on an earthquake, which is not a warning; the Weather Service's
alert for a US coast; and SongBird, hearing one on NOAA Weather Radio. A
Pacific-wide threat to another nation's coast came by none of them.

- **The source** (`sitrep/sources/tsunami.py`). The National Tsunami
  Warning Center (the US and Canadian coasts but Hawaii's) and the
  Pacific Tsunami Warning Center (Hawaii, the territories, the Pacific
  and the Caribbean) each publish an Atom feed of their latest bulletin
  at tsunami.gov. One switch, `sources.tsunami`, on to start with, asks
  both every two minutes. They share the earthquakes' chip on the bar,
  "Quakes 3", whose title names each of the three and its state: a chip
  of their own took the bar to a third row on a 1024 by 600 screen. An event's kind is `tsunami`, a hazard kept in sight
  like a quake or a volcano.
- **Placed at the earthquake.** An entry gives the epicenter, not the
  coasts warned, so the bulletin's ring is how far the earthquake is from
  the station. A unit on a coast will see a warning for its own shore as
  Global if the earthquake is across the ocean, and the Monitor's reach
  set under Global passes over it. The coast's own alert, from the
  Weather Service, is placed on the coast and is the one that reads
  Local there. Reading the bulletin's text for the coasts it names is not
  done.
- **Levels.** The table under Severity. An Information Statement, which
  most often says there is no tsunami danger from an earthquake, is info:
  in the list, never in the crawl, never visited. The level is the higher
  of the entry's Category and the bulletin's own name (the feed's title),
  because the Pacific center's Threat messages for other nations may be
  filed under a lesser category; a cancellation or a final bulletin is
  info whatever else it is called. The event's id is the center's own
  event and the level, so the hourly bulletins of one warning are one
  event and a Watch raised to a Warning is new.
- **A message with no entry.** Found the day it was built: a magnitude
  7.2 in the Kuril Islands, the Pacific center's Tsunami Threat Message
  at 13:03 UTC (hazardous waves possible within 300 km), and SITREP
  showed nothing of it. The center's messages for the other nations of
  the Pacific (WEPA40) are a feed with a header and no entry; the level,
  the place and the forecast are only in the message's text. So for a
  feed with no entry the text is fetched too, once for each message
  (`with_bulletin`), and read: its headline for the level ("PTWC TSUNAMI
  THREAT MESSAGE", "PTWC FINAL TSUNAMI THREAT MESSAGE"), its
  coordinates, location and magnitude, and the evaluation's last point
  as what is forecast.
- **Not yet seen for real.** The Threat message and its final one are
  proved on that day's real messages. A Warning, an Advisory and a Watch
  are read by the centers' published names for them and proved on
  hand-made entries. The first real one should be saved into
  `tests/data` and the reading checked against it.
- **The sirens** (`sitrep/static/app.js`, `alertSound` and `SOUNDS`).
  Scott asked for the tsunami's first and then, the same day, "we should
  add the siren for tornado and earthquakes too", and then "add a tone
  for civil \"act now\" orders". Four alerts open their
  visit by the Monitor with a sound of their own in place of the two
  notes, each different so the ear knows which before the voice says:
  - *Tsunami*, a wail, wound up and let fall twice, 5.2 s: a bulletin at
    Watch and up, and the Weather Service's or NOAA Weather Radio's
    Tsunami Warning, Advisory or Watch. Wherever it is.
  - *Tornado*, a steady note, wound up and held, 5 s: the Weather
    Service's or NOAA Weather Radio's Tornado Warning or Tornado
    Emergency in the Local or Regional ring, or at a place the unit
    follows. A watch never, and a warning farther off keeps the two
    notes.
  - *Earthquake*, a low rumble under three falling notes, 3.4 s: the
    USGS's at magnitude 5 and up in the Local or Regional ring or at a
    followed place, and at magnitude 7 and up (or PAGER red) anywhere.
  - *A civil order to act now*, two steady notes in turn, high then low,
    four times, 4 s: Evacuation Immediate, Shelter In Place Warning,
    Civil Danger Warning, Civil Emergency Message, Law Enforcement
    Warning, Hazardous Materials Warning, Nuclear Power Plant Warning,
    Radiological Hazard Warning, Fire Warning and the national Emergency
    Action Notification, from the Weather Service or NOAA Weather Radio,
    in the Local or Regional ring or at a followed place. They are the
    orders that tell people to leave, stay in or keep clear. Not a Child
    Abduction Emergency, a Blue Alert, a 911 Telephone Outage or a Local
    Area Emergency, which ask nothing so urgent of the people hearing
    it, and not a Red Flag Warning, which is weather. The high-low is the
    sound some sheriffs' cars use for an evacuation, and it is not the
    Emergency Alert System's own attention signal (853 and 960 Hz
    together), which nobody may imitate. The list is Claude's, not yet
    Scott's word.
  The limits are Claude's, offered to Scott with the build, not yet his
  word: a unit takes in the whole country's alerts and the world's
  earthquakes, the country has dozens of tornado warnings on a spring
  evening and the world a magnitude 6 every two or three days, and a
  siren that sounds for all of them says nothing when it sounds for the
  one overhead. Each is on unless switched off (Scott, 2026-12-18:
  "use the buttons (in settings) to turn the sirens off, rather than
  on"): four switches under Sirens in Settings, `[sirens]` in
  sitrep.toml, the unit's and so every display's; one switched off gets
  the two notes. Try, beside each switch (Scott, 2026-12-18: "add a
  button in Settings to try each siren"), plays that sound once on the
  display it was pressed at, with the Monitor off or the siren switched
  off as well as on: a sound nobody has heard before the day it sounds
  tells them nothing. It reads Stop while it sounds; another Try, or
  Settings closing, stops it, and it changes no switch. Siren, voice, siren (Scott, of the voice that follows:
  "Perhaps we should run that as an alert siren, then Ryan, then the
  siren once again?"): on a unit with a voice the same sound closes the
  alert, 0.6 s after the last word; a unit with no voice sounds it once;
  a touch, Ignore or Monitor off ends the visit and stops the sound with
  it. The voice follows each sound as it follows the tone, and
  each waits its turn behind the P25 traffic the same way; the wait and
  the visit both allow for its length. They are made on the display, not
  recordings: the sirens are two sawtooth notes a minor third apart, as
  a two-rotor siren's are, through a low-pass filter, at the alerts' own
  level (`[voice] alert_level`). The tone everywhere else is "a tone,
  not a buzzer"; these are sirens because Scott asked for them. Like
  every sound of the Monitor's they are silent until a display turns the
  Monitor on.

## Tropical storms and hurricanes

Scott, 2026-12-20, having asked whether SITREP monitored tropical storms
and been told it had them only at second hand - the Weather Service's
watches and warnings once a storm neared a US coast, and a marker from
GDACS or EONET before that, with nothing of where the storm was headed:
"add an NHC feed with the forecast track and cone". And the same day,
of the first thing listed as not done: "add the wind field", and then
"add the storm surge", "add the coastal watches and warnings", "add the
storm surge watches and warnings", "add the forecast wind radii", "add
the potential storm surge flooding map" and "add the storm's past
track".

`sitrep/sources/nhc.py`. The National Hurricane Center's list of the
storms it is writing advisories on, `CurrentStorms.json`, is one small
file for the Atlantic and the eastern and central Pacific (the Central
Pacific Hurricane Center's storms are in it). It gives each storm's
center, its highest sustained wind in knots, its pressure and heading,
and the address of each of its products. Two of them are the forecast,
a KMZ each: the track, the center's forecast position at 12 to 120 hours
with a time and a wind at each, and the cone. Both are NHC's own
geometry. SITREP computes neither: the cone's width is set from the
last five years' forecast errors and changes each season, and a cone
drawn here from a table would go quietly wrong.

- **One event a storm**, at its center, kind `weather`, under its ATCF
  number (`al142024`), which it keeps for its whole life. The number is
  the id so that a storm followed by hand stays one event as it
  strengthens; the cost is that an upgrade from tropical storm to
  hurricane is not "new" and is not announced again.
- **Fetched once an advisory.** The list is asked for every ten minutes.
  The KMZ files are fetched when the list names an advisory SITREP
  has not read, about every six hours a storm, and kept in memory until
  the next (`with_graphics`). One that cannot be had leaves the storm on
  the map with the last advisory's forecast, or with none, a line in the
  log, and another try at the next poll. Only an https address at
  nhc.noaa.gov is fetched, whatever the list names.
- **Times need no time zone.** A forecast point's time is written on the
  advisory's own clock ("7:00 AM CDT"), and the advisory's on the same
  clock in the same file. The list gives the advisory's time in UTC, so a
  point is placed by how long after its advisory it is. A table of zones
  is used only for a point written in another zone than its advisory,
  across a clock change.
- **The cone is thinned.** As sent it has a corner every 3 km, 2,388 of
  them for Milton's five days; a corner nearer than 0.05 degrees to the
  last one kept is dropped, which leaves about 300 and moves the outline
  less than a pixel until the map is zoomed to a county. A storm is then
  about 7 KB of the picture every display polls.
- **The wind field is NHC's too**, a third KMZ the list names
  ("initial wind extent"), fetched with the other two: an outline each
  for 34, 50 and 64 knots at the advisory's hour, 361 corners apiece,
  thinned to about 45. How far each reaches is measured from the outline
  and rounded to the five nautical miles NHC gives its radii in, then
  written as the public advisory writes it: Milton's come out as that
  advisory's own "30 miles (45 km)" and "80 miles (130 km)". A
  depression's file is still sent, its one outline 361 copies of the
  center; an outline that encloses nothing, or is not round the storm's
  center, is dropped (`wind_field`). A storm with all three is then
  about 10 KB of the picture.
- **The forecast wind radii** are the list's `forecastWindRadiiGIS`,
  a KMZ of the same three outlines for each forecast position. They
  carry no hour, which is why they were first left out: only "34", "50",
  "64". But they come a set to a position, weakest wind first, and each
  set is round its position, so a set is given to the forecast point
  its innermost outline holds (`forecast_radii`); a set that holds none
  is dropped, not guessed at. Each outline is four exact quarter
  circles, so what is kept is four numbers a wind, the reach to the
  northeast, southeast, southwest and northwest in nautical miles, and
  the page draws the arcs. For Milton that is the forecast advisory's
  own table at all eight positions, every wind and every quarter
  (`tests/test_nhc.py`), and under a kilobyte.
- **The coastal watches and warnings** are the list's
  `windWatchesWarnings`, a small KMZ of lines from one of NHC's
  breakpoints to the next, each named Hurricane Warning, Hurricane
  Watch, Tropical Storm Warning or Tropical Storm Watch. A line named
  anything else is left out. They are on any country's coast (Milton's
  had Yucatan's, Franklin's Hispaniola's), where the Weather Service's
  alerts, which shade the US counties, say nothing. The file gives no
  place names, only the lines; the advisory's text has the names and is
  not read, so the card says which kinds are in effect, with NHC's
  sentence for each, and the map says where.
- **The storm surge watch and warning** are the list's
  `stormSurgeWatchWarningGIS`: not lines but the land at risk, outlines
  on the Weather Service's 2.5 km grid, named Storm Surge Warning or
  Storm Surge Watch, a bare KML of 70 KB. An outline's stair-steps are
  thinned away (755 corners to about 140, `parse_surge_warnings`) and
  its holes dropped, which leaves the strip of coast; one of Milton's
  five warning outlines, a single grid cell, is too small to survive
  it. **This field has never been seen filled in**: it is null in NHC's
  sample and was null for every storm on the day this was written. Its
  shape is from NHC's reference for the file, which gives the address
  under `kmlFile`, and the file proved on is Milton's from NHC's archive
  (`/gis/wsurge/forecasts/`). If the live list names it otherwise, the
  storm is shown without it and nothing else is lost.
- **The storm surge is the peak surge forecast**, the list's
  `peakSurgeKML`, there only while a storm threatens a US coast: each
  stretch of coast a line of a few points just offshore, each bay its
  shoreline, each named with its height, "Tampa Bay...10-15 ft". It is
  the list the public advisory prints, and Milton's nine highest areas
  are that advisory's own (`tests/test_nhc.py`). The name is what is
  read: the three files looked at (the sample, Nine of 2023, Milton)
  write the description two ways and the name one.
- **The surge file is big and is cut down at once.** It is a bare KML,
  not a KMZ, at `/gis/peakSurge/`, 2.3 MB for Milton, and NHC's server
  does not compress it: 2 MB a storm an advisory, four times a day,
  which a unit on a phone's data will notice. Nearly all of it is the
  bays' shorelines, 20,194 corners to the St. Johns River. Each outline
  is thinned to forty corners or fewer as soon as it is read
  (`parse_surge`), and only that is kept or handed on: about 10 KB,
  which makes a storm with a surge forecast and all its warnings about
  30 KB of the picture.
  A bay drawn from forty corners is rough, and the guide says so; it
  marks which water is meant.
- **Where it has been is the best track**, the list's `bestTrackGIS`,
  a KMZ at `/gis/best_track/`: the center's position every six hours
  since NHC first followed the storm, as a disturbance or a low before
  it had a number, each with its hour, its wind and NHC's code for what
  it was (`LO`, `TD`, `TS`, `HU`, `EX`). The file also has the wind's
  reach at each of those hours as outlines, which is most of its 70 to
  250 KB and is not read (`parse_past`). What is kept is five numbers a
  position, no more than a month of them, and only those before the
  advisory's own hour (`past_track`). The list gives this file no
  advisory number, so it is fetched again when the list says the file
  was written anew, its `fileUpdateTime`. **What the file holds partway
  through a storm has not been seen**: NHC keeps only the finished one,
  and the one proved on is Gert's of 2023, all 67 positions of its
  life, cut here to the thirteen before the sample's advisory. These
  are working positions while a storm is active, revised after the
  season, and the popup and the card say so. The past track makes no
  storm a place's own: it is where the storm is not.
- **Read by its Placemark blocks, not as XML.** The files' descriptions
  are HTML, not all of it well formed, and a parser that refuses the
  whole file for one stray tag would cost the forecast.
- **The speed it moves at is left out.** The list's `movementSpeed` has
  no unit written beside it, and the four storms of NHC's sample do not
  agree with their advisories on one (two fit miles an hour, one fits
  neither). The heading is given, in words and degrees.
- **Nothing was active when this was written.** It is proved on NHC's
  published sample of the list, on the files of an advisory of that
  sample still on NHC's server (Gert, 2023), and on Hurricane Milton's
  advisory 12 of 2024-10-08 (`tests/test_nhc.py`). The classification
  `PTC` is post-tropical and `PC` the potential tropical cyclone: the
  sample's PTC is Hilary over Idaho, "Post-Tropical Cyclone Hilary" in
  that hour's advisory. The first live storm is the first real proof.

The past track is a thinner, fainter line back from the marker, with a
small dot at each position in the color of the storm's strength then,
hollow where NHC's code is not a tropical cyclone's. It is drawn as
vector dots, not markers: a storm three weeks old has 80 of them. The
detail card's view of a storm (`select`) is its forecast still; the
group's bounds leave the past track out, or a storm that formed off
Africa would open on the whole Atlantic.

**On the map** (`drawTracks` in app.js). The storm's own marker is its
wind on a badge, in the display's units, rounded to five as NHC rounds
it. The cone is shaded and dashed in the storm's color, the track a line
from the marker through the forecast points, and each point a disc with
NHC's own letter - D, S, H, M - in the color of that strength, hollow
where the storm is post-tropical. They are drawn for every storm the tab
shows, not only those in the Regional ring as an alert's counties are:
there are seldom more than a few, and a storm five days out is the
reason to have the feed. A point's popup gives its time and wind; the
cone's is the storm's. The wind field is three solid shapes round the
center, the widest first and each stronger one over it, in the colors
of a depression's, a storm's and a hurricane's points; its popup gives
the wind exactly (39, 58, 74 mph: the thresholds, not rounded to five)
and how far it reaches.

The watches and warnings and the surge run along the same line, NHC's
breakpoints, and a coast is often under a hurricane watch and a tropical
storm warning at once. NHC's own picture answers the second: the
hurricane's line is wide and translucent, the tropical storm's narrow
and over it. SITREP draws them so, in NHC's colors (red, pink, blue,
yellow), and puts the surge down the middle as a thin line edged in
black, so three things on one coast are a band, a narrower band and a
core. The surge's watch and warning are shaded under all of it, in NHC's
lilac and magenta. Since only the topmost can be touched, a touch on any of them
opens one popup for the spot (`coastAt`): every warning whose line
passes within 12 pixels, the surge watch or warning the spot is in, and
the surge of each stretch that passes, or of the bay the spot is in. The watches and warnings do not decide whose
storm it is, for the surge's reason: the Weather Service's alerts pin
the US counties, and the cone and the wind field cover the rest.

The surge is a line for each stretch of coast and an outline for
each bay, colored by its height as NHC's own map colors them: to 3 feet
blue, over 3 yellow, over 6 orange, over 9 red, over 12 purple. (The
steps are read off the three files' own colors.) The lowest is drawn
first, so the highest is on top where two meet. Heights are feet, or
meters where the display is metric.

**What the surge height means** is NHC's sentence, kept: above ground,
and the water "could reach the following heights above ground somewhere
in the indicated areas if the peak surge occurs at the time of high
tide". It is in the coast's popup and on the card. The surge does not decide
whose storm it is, as the cone and the wind do: it is a coast's hazard,
not a distance's, and the Weather Service's storm surge watches and
warnings already shade and pin the counties it is for.

**What the wind field means** is said in its popup and on the card as
the cone's meaning is: each outline is the farthest that wind reaches in
each quarter of the storm, so it overstates, and not every place inside
has that wind. It is the advisory's hour, not the forecast.

**The forecast wind field** is drawn round a forecast point only while
that point's popup is open (`radiiField`), dashed where the present one
is solid. All of them at once would be eight shapes up to 500 miles
across, one over another along the track, and would read as a swath the
wind will cover, which twelve-hour steps do not show. One at a time is
the question an operator has: how big is it when it gets here. The popup
is lifted to the field's northern edge so that it does not cover it, and
says that the field is where the wind would be if the center is at the
point. The forecast radii do not decide whose storm it is: the cone
already does, for the same days.

**What the cone means** is said wherever the cone can be touched: in its
popup, in each point's, and on the detail card. NHC's own words for it
are that the center stays inside about 60 to 70 percent of the time, and
that the storm's effects reach well outside. A display that drew the
cone and left that out would teach the one thing NHC most wants untaught,
that outside the cone is safe.

**The cone decides whose storm it is.** A storm is placed and measured
at its center, so its distance and bearing are true. But a station
inside the cone has the storm as Local whatever that distance
(`Store._place`), which pins it and brings the Monitor to it; and a
followed place inside the cone is near it (`places.near`). The wind
field does the same (`places.storm_rings`): it reaches outside the cone,
which at the storm itself is no wider than a point, and a place in it
has the storm already. The cone is
the Hurricane Center saying the center may pass over that spot within
five days, which is what a ring round the station was standing in for.
Outside the cone the storm takes its tier from its distance, like
anything else. It is not one of the world's worst (`WORLD_KINDS`): those
are kept in sight by themselves, and a hurricane in mid-ocean with no one
of the unit's in its cone is in the list and on the map, and can be
followed by hand.

**The flooding map** (`sitrep/surgemap.py`, `drawFloodMaps` in app.js)
is NHC's Potential Storm Surge Flooding Map: the depth of water above
ground the surge could bring, at 30 m a cell, in four steps (more than
1, 3, 6 and 9 feet), with the intertidal zone and leveed areas gray.
NHC offers it as a GeoTIFF of the whole coast, 40 to 55 MB an advisory.
A unit on a phone's data cannot take 200 MB a day, and has no use for a
coast nobody is looking at, so SITREP never downloads it. The list says
only that a storm has one and which of NHC's bins it is filed under
("AT4"); the page asks this unit for the map tiles in its view, and this
unit asks NOAA's map service
(`mapservices.weather.noaa.gov/tropical/.../NHC_tropical_weather/MapServer`,
the host the temperature map comes from) for the picture of each tile's
box, as the radar's world tiles are had.

- **Nothing is asked for until someone zooms in on that coast.** The
  layer is asked for from zoom 8 in, where a tile is a county or two and
  the cells can be read, and only inside the box of the storm's own
  surge forecast and warnings. A wall display on the Regional view in
  Iowa asks for nothing, all season.
- **The layer's number is looked up**, once a day, from the service's
  list of its layers ("Image_TMask_AT4", the picture with the tidal
  mask, which is the one NHC shows). It is 107 today and is not written
  down anywhere.
- **Refused before NOAA is asked**: a bin no live storm has a map for, a
  zoom outside 8 to 13, an address that is not a tile. A tile is kept
  for its advisory, and no more than 240 are asked for in a minute.
- **It is shown by itself, with no switch.** A storm with a flooding map
  is the occasion for it, and a switch nobody knew to press would hide
  it from the person who needs it. While it is in sight its key is on
  the map with what it means, and the rough shapes that stand for the
  surge from far off (the bays, the warning's shading) stop being filled
  in, so that they do not cover it.
- **What it means is NHC's**: a reasonable worst case, the depth with a
  1 in 10 chance of being exceeded at each place (its metadata: "the 10
  percent exceedance values from P-Surge"), a general guideline, and
  "always follow evacuation and other instructions from your local
  emergency management officials". The key says so in fewer words.
- **Not proved live.** On 2026-12-20 the service's layers were there and
  answered an empty picture: no storm. The request's shape, the layers'
  names and the legend's colors are the service's own that day; the
  demo's tiles are cut from NHC's archived GeoTIFF of Milton's advisory
  12, in those colors, by `tools/surgemapdemo.py` (Pillow and numpy, on
  the machine that makes the demo, never on a unit). Whether the live
  picture looks as the demo's does is for the first storm to say.

**The bar.** The feed shares the Weather Service's chip, "Weather 2"
("Weather 3" with the typhoons' feed, below), as
the tsunami centers share the earthquakes': the bar had no room for
another.

**The demo** has Milton, advisory 12: NHC's track, cone, wind, warnings and
surge files as sent (the surge's zipped, to keep it under a megabyte), and the list set out from that advisory's figures, since NHC keeps
no old list (`sitrep/demo.py`). Where it had been is cut from the best
track NHC keeps now, the fifteen positions up to 00:00 UTC that day:
NHC's after the season, since it does not keep that night's working
ones. A demo standing in Orlando or Lake
Panasoffkee is inside the cone.

**Typhoons and cyclones.** Scott, 2026-12-20, of the last thing listed
here as not done: "add the western Pacific and Indian Ocean storms".
`sitrep/sources/jtwc.py`.

- **Whose.** West of the date line each sea has its own center (Tokyo,
  New Delhi, La Reunion, Australia's three, Fiji), each with its own
  files, its own wind average and its own names for a storm's strength.
  The Joint Typhoon Warning Center, the US Navy's and Air Force's,
  writes on all of those seas in one form, in one-minute winds as the
  Hurricane Center does, and its work is the US government's. So it is
  the one source, and a typhoon and a hurricane read alike on the
  screen. The cost: JTWC is nobody's official warning center, and the
  card says so. A country's own warnings, where SITREP has them, are in
  the world's weather warnings (WMO).
- **What is read.** JTWC's feed, 2 KB, every ten minutes: three
  paragraphs of HTML, each storm a heading over the addresses of its
  products. For each storm west of the date line or south of the
  equator, two files, once a warning (`with_files`): its data file
  (`wp3026.tcw`, 10 KB), the warning as a table, and its overlay
  (`wp3026.kmz`, 450 KB, most of it JTWC's emblem), for the danger
  swath's outline alone. The eastern and central Pacific's storms are
  in the feed too and are left to the Hurricane Center, which has more
  on each. A formation alert is not a storm yet and is not read.
- **The data file and not the bulletin.** The same numbers are in the
  warning's text, in sentences across 150 lines. The data file has them
  a position to a line, `T012 155N 1563E 135 R064 040 NE QD ...`, and
  it is what JTWC publishes for programs to read.
- **No cone.** JTWC draws none. What its graphic shades is the "34 knot
  danger swath": where winds of that strength could be found, from the
  forecast track, the storm's forecast size and JTWC's past track
  errors. It is drawn in the cone's place, dotted where the cone is
  dashed, and named for what it is; the cone's sentence, that it says
  nothing of the storm's size, is not said of it, being untrue of it.
  The method is as the Navy and NOAA describe it; JTWC's own page for
  it would not answer a program on 2026-12-20. A station or followed
  place inside the swath has the storm as its own, as inside a cone.
- **The wind field is computed** from the table's radii, a quarter
  circle a quarter, where the Hurricane Center's is its own outline:
  the outline is nothing but those four numbers, as JTWC's overlay
  shows. JTWC gives its radii over open water only, and the card says
  so.
- **Its own names.** "Super Typhoon", "Tropical Cyclone": the title is
  JTWC's heading. A forecast point is a typhoon (T) from 64 knots in
  the western Pacific, a super typhoon from 130, and a tropical cyclone
  (C) from 34 everywhere else; no category, since JTWC gives none.
  Severity is by the wind, the same thresholds as a hurricane's.
- **Where it has been is in the data file**, under `//` after the
  remarks: a line every six hours since JTWC first followed the storm,
  `3026102518 133N1639E  80`, repeated once for each wind its radii
  were given for and read once. It costs no fetch. A position has a
  wind and no code for what the storm was, so each is named by its wind
  as JTWC names a forecast point, and none is drawn hollow.
- **The newer position is a satellite fix, not JTWC's update.** Scott,
  2026-12-20: "add JTWC's three-hourly position updates". JTWC's "3
  hour position update" is its forecasters' composite of every sensor,
  and it is published as a picture only, a map with the position
  printed in its title (`wp25262715.gif`), and for some storms only.
  Reading a position out of a picture's lettering was offered and not
  chosen: one sample to build on, and a misread digit moves a typhoon.
  What is text is the satellite fix bulletin (`wp3026fix.txt`, under
  1 KB), which the feed names for most storms: where an analyst put the
  center on one satellite's picture, about every three hours, as
  lettered lines, "B. 28/0830Z", "C. 15.21N", "D. 158.38E", "E.
  ONE/GK2A". Scott chose that. It is marked as a fix: a white ring off
  the storm's marker on a dashed line, and the popup and card say it is
  one reading of one picture and not the position JTWC warns on. The
  marker, the wind field and the forecast stay the warning's, since
  they are all of that hour. A fix is shown only if it is this storm's
  by its number, newer than the warning's position by no more than
  twelve hours, and within 700 km of it (`parse`). The bulletin gives a
  day and no month; it is the day nearest the warning's (`_near`). The
  feed does not say when a bulletin changes, so it is asked for every
  half hour a storm. Where the feed does have the update picture, the
  card says so with its hour, from the picture's address, and links to
  it: a card row may now carry an https address (`detailDraw`).
- **The position is three hours old** when a warning is issued: the
  table's first line is the synoptic hour's. The card gives both times.
- **One event a storm**, under its data file's name (`wp3026`). GDACS
  marks the same storms, and both markers show, as for a hurricane.
- **Proved on archived copies** of the feed and of four storms' files
  of 2026, from the Internet Archive: nothing was active the day it was
  written. The southern hemisphere's paragraph of the feed has not been
  seen with a storm in it; its storms' data files have.

**The demo** has JTWC's feed of 2026-10-28 with its two storms, Super
Typhoon In-fa east of the Marianas and Tropical Cyclone Arnab on
India's coast, the data files' dates moved to the demo's day and the
overlays without their pictures, and each storm's fix bulletin of that
hour, its hours moved too and the analyst's name left off.

Not done: reading JTWC's 3-hour position update, a picture; the official centers' own forecasts.

## Landslides, from the headlines

Scott, 2026-12-18, the day after a mudslide in Peru's Andes killed 21:
"we missed the landslides in South America yesterday", and then "add a
world news feed for landslides". No agency's feed has them within days:
EONET's landslide category stays empty, GDACS has no landslide type, and
ReliefWeb's reports come a week or more behind. Of the news feeds tried
that day (the BBC's and Al Jazeera's world feeds, ReliefWeb, the UN's, a
Google News search), only the search had Peru's, and it had it a hundred
times over: 70 of its 100 headlines were that one event, and a few were
"a landslide victory".

So `sources/landslides.py` does not show headlines. It folds them into
one event a country:

- A headline counts when it names a landslide, mudslide, rockslide or
  debris flow, and harm to people (dead, killed, buried, missing), and
  one country, by its name or its people's ("Peru", "Peruvian"; the
  country after "in" when it names two). One about an old slide (a
  month's name, an anniversary, a court case) does not count: on the
  day, three outlets carried Nepal's count of 4,627 for a mudslide in
  August.
- The deaths are the highest figure two headlines agree on, or the
  highest any gives when no two agree: the toll rises through the day
  and the old headlines stay in the search. The card says "by the
  headlines", with how many headlines from how many outlets, because the
  figure is the press's and not an agency's.
- One outlet alone makes an event only when its headline gives a figure,
  and not when the figure is 100 or more, or when all it has is a "toll".
  On 2026-12-19 the search gave a new date to "World: Devastating
  Ethiopia landslide death toll up to 229" (NewVision.co.ug), which is
  the Gofa landslides of July 2024, and it stood on the map as extreme.
  Nothing in the headline says it is old, but a toll is a later report,
  and a real one has other outlets with it. The cost: a real one that
  great waits for its second outlet.
- The event sits at the middle of its country and its detail card says
  so. A headline gives nothing better.
- Severity by the deaths: 100 and up extreme, and so one of the world's
  worst on the bar; 10 and up severe; any moderate; none given minor.
  The limits are Claude's, not yet Scott's word.

An empty answer is not "no landslides". The search now and then answers
with a feed of no items at all (two in six from RedwoodFalls on
2026-12-18, and the unit's first fetch drew one, so its map had none).
The source asks again after five seconds, up to three times in all, and
three empty answers are a failed fetch: the last good set stands and the
chip says stale.

What it misses: a slide in a country the headlines do not name ("Cebu
City"), and anything the English-language press does not carry. What it
still lets in: an old one that two outlets' headlines bring back at once.

Off until switched on, in Settings or `[sources.landslides]`, as the
WMO's warnings are and for the same reason: Google offers its news feeds
for personal, non-commercial use, and an operator decides whether a
unit's use is that. With GDACS on as well the two share one chip on the
bar, "Disasters 2".

## Volcanoes

EONET and GDACS list volcanoes only when an eruption is big enough for
them, and on 2026-11-08 neither held one while USGS had Great Sitkin at
WATCH/ORANGE. So volcanoes have their own sources. USGS's list of
elevated US volcanoes is the live one; an event's id carries its alert
level and color, so a volcano raised a level is new again. The
Smithsonian/USGS weekly report covers the world but is a weekly summary:
each item is shown for eight days after its report, and when the report
falls behind (its newest was 24 days old on 2026-11-08), SITREP shows none
of it rather than old eruptions as current, and logs why. A source's chip
counts only the events on screen, so it never claims what the page does
not show.

## Incidents entered by hand

Some incidents are witnessed, or come by phone or at the door, and no feed
will ever carry them. The + Incident form takes a type from a fixed list,
what happened, where, when it was seen (now by default), a severity, and
how it is known: witnessed, or received from someone, who must be named.
Where is a click on the map (the form is not modal, so the map stays
live), a grid square, or lat, lon; it may be left blank. An incident is
ranked by distance like any event, or Local when unplaced.

It stays on the map until closed, or until two weeks pass untouched.
`state/incidents.json` keeps every incident, open or closed, and every
change with what it was before. The file is written whole and swapped in,
and one that cannot be read is moved aside with the time in its name and
never overwritten. Only displays in `incidents.allow_from` may enter, and
the same own-page checks as reporting apply. Entering sends nothing:
passing an incident on is the Report dialog, which suggests the line and
ends it WITNESSED or PER whoever it came from.

## P25

OP25's web terminal answers its own page's `update` request with a
`channel_update`: per receiver, the talkgroup, its tag, the system, the
transmitting radio's id, and the encrypted and emergency flags
(`tk_p25.py`, `get_status`, the same in boatbod's OP25 and KC9SP's fork).
SITREP asks for that every three seconds and joins what it sees into
calls: a talkgroup silent eight seconds has ended its call. It never asks
for the call log, which OP25 empties for whoever reads it, so OP25's own
page would lose it.

Talkgroup names come from the same places OP25 and TowerWitch keep them
(`sitrep/talkgroups.py`), so a call reads the same in OP25's log,
TowerWitch and SITREP. OP25's tags files, found through the
`tgid_tags_file` in each config in OP25's apps folder and in `trunk.tsv`,
give the names: OP25's live tag first, as its logs show it. TowerWitch's
`data/talkgroups.json` (its RadioReference import, `talkgroup_store.py`)
gives description, agency, category and RadioReference's encrypted flag;
a talkgroup RadioReference lists twice keeps the first, with the second
noted. Neither says where a talkgroup serves, so a county named in
TowerWitch's agency or description ("Crow Wing County") places it at that
county's internal point in the station's own state, marked "inferred from
TowerWitch". `[[talkgroups]]` in sitrep.toml is the operator's word over
both. Each file is read again when it changes (checked once a minute), a
missing one is noted once in the log, and one that cannot be read keeps
the last directory. On 2026-11-08 the KC9SP OP25 fork's `armer-tags.tsv`
gave 5,156 talkgroups.

What it shows: one line per busy talkgroup ("Fire Dispatch: 6 calls in 30
min"), placed where the directory places it; a
severe event for each P25 emergency flag, naming the units on the call;
and the share of calls that were encrypted. When five or more calls in
the window were all encrypted, the P25 chip turns to "encrypted", the
Radio tab says so in words, and a suggestion names it.

An encrypted call in the now-playing line (2026-12-10). OP25 on the Pi
skips encrypted calls (`crypt_behavior` 2), so nothing of them reaches
the audio stream, and the line said "Quiet" through each. Scott: report
it as "'[Caller ID]: secure communications.' or something of the sort.
That demonstrates that it's not just the system having a moment, but
that the communication is not accessible in this instance."

- The OP25 monitor already sees each call's encrypted flag in its 3 s
  poll. `/api/p25/secure` gives the encrypted calls of the last two
  minutes, named as the list names the talkgroup, with the radios heard,
  when each started and was last heard, and the unit's clock.
- A display with the P25 audio switch on asks for it every 2 s, and puts
  each call in the line's queue at the time it would have heard it: the
  call's start on the unit's clock, moved to the display's, plus how far
  behind the stream's live edge the display is hearing. So it comes in
  its place among the calls that do play, not 16 s ahead of them.
- It shows "North EMS Dispatch: secure communications", the talkgroup
  number and the last radio heard, in the warning color, for the call's
  length and 3 s more (5 s at least), then the line is quiet again with
  it as the last call. A call that plays takes the line over.
- It does not turn the station down: there is no sound to make room for.
- A call already over when the switch goes on is not news, and is not
  shown. A call shorter than the monitor's 3 s poll may not be seen at
  all; the list's counts have the same limit.

OP25's receiver. A quiet night and a deaf receiver look the same from
the calls alone: no calls. The same answer also carries a
`trunk_update`, whose top line counts the control channel messages
decoded ("tsbks") beside the site, NAC and control frequency, and each
receiver's tuning error in the `channel_update`. SITREP times that count
on its own clock, so the two machines need not agree. While it rises,
the Radio tab says "decoding" and the rate, with the site, control
frequency, tuning error and when a call was last heard. When OP25 still
answers but the count has not risen for 20 seconds, OP25 is following
no calls at all: the P25 chip turns red ("no-control"), the warning
shows on every tab, not just Radio, and a suggestion names what to
check, tuning first. That was the failure on the KC9SP unit on
2026-12-07: an RTL dongle at 0 ppm drifted about 4 kHz on a cold night
and lost the 858 MHz control channel while OP25 looked fine. A tuning
error of 3 kHz or more is marked "far off". A count that falls means
OP25 started again, and counts as decoding. An OP25 whose answer has
no count is never called deaf, only "running".

OP25's Smart Colors color a talkgroup on OP25's own page: a list of
keyword groups in the terminal section of its config, the first group with
a keyword in the talkgroup's name giving the color, case ignored. SITREP
reads the same list from OP25's apps folder (`talkgroup_sources.op25_apps`)
and colors a P25 entry's title in the list by the same rule, so an operator
who has learned OP25's colors reads SITREP's the same way. The folder can
hold several configs; the one most recently changed that has a list is
used, and the log names it. Only the list is colored, not the map, where
color is severity, and not the white popup, where light colors would not
read. A color must be a #hex or a color name to reach the page.

What it cannot show: what was said, where, or what kind of incident.
That is in the audio. Reading it would mean transcribing speech, which is
heavy for a Pi and a dependency SITREP does not have; it would need its
own plan before any code.

The audio itself can be heard, though, at the operator's choice
(2026-12-08). With `sources.op25.stream_url` set to OP25's Icecast stream,
each display gets a P25 audio switch on the map's control, off until it is
pressed and remembered by each display. The display plays the stream
itself; SITREP's server never records the audio or reads it (from
Switchboard, below, it passes each call on to the display that asked,
keeping nothing).
The stream gives each call whole, just after it ends, so the audio runs a
few seconds behind the activity on the screen. That is chosen: a steady
delay that keeps calls whole and in order serves a display better than
real time, and OP25's own page is there when seconds matter. A stalled or
broken stream is connected again, fresh each time. A browser that will
not play until somebody presses something puts the switch back to Off and
says so; a kiosk started with `--autoplay-policy=no-user-gesture-required`
picks the audio up again by itself after a restart.

When the switch is turned on, and when a display opens with it on, the
display first says what is happening, in Piper's voice, made on the unit
(`/api/say?what=p25`): "P25 audio on. Listening on 4 channels. The last
call was Cass County Law Dispatch 1, 2 minutes ago." - from Switchboard's
status at that moment - or "P25 audio on, but the calls cannot be reached
right now", or, for a display playing the stream, that each call plays a
few seconds after it ends. It gives the speakers something to wake on - a
TV's HDMI input, an amplifier gone to sleep - so the first calls are not
missed (Scott, 2026-12-09), and it says something true while it does. It
replaced a recorded primer, "Public service communications" (Scott,
2026-12-10: "I would rather have Piper do all the voicing, and we can
adapt the information to what's actually happening, rather than a generic
'it's working on something!' file"). Once each time the audio is switched
on: not on a reconnect, and never before a call; a clip cued before each
call after a quiet minute walked on their beginnings. The stream connects
once the line has been said; from Switchboard, the feed starts at once and
its calls wait for the line as they wait for an alert. A line that cannot
be had in 8 s, or a unit with no voice, holds nothing back. It is in the
display's own speaker only, never in the stream.

The listening lag is measured. Icecast sends a new listener a burst at
once (64 KB on the OP25 Pi, 16.5 s at 32 kbps), so the display starts
that far behind the live edge, and further by however long the player
takes to start or stalls. As the player connects, the page opens the
stream a second time for a second and a half, counts what arrives, less
that long of real-time trickle, and reads the bitrate from the MP3 frames
(Icecast lets any page read the stream); the lag is then that burst, plus
the time since connecting, less what has been played. The browser's own
buffered range shows only what it has read ahead, 2.3 s on the kiosk
against 16 s heard: measured that way, the now-playing line changed some
14 s before the audio did (2026-12-09). The window was 400 ms at first.
On the unit itself the burst arrives at once, but across the network it
came in over 0.5 to 0.7 s, so a display elsewhere counted 6 s of a 15.5 s
burst. It showed each call, and turned its station down for it, some
10 s early, as the call was received rather than as it played.

While the switch is on, the top of the list names the call being heard:
its talkgroup in OP25's Smart Color, its number and how long it has
played, or "Quiet" and when the last call ended. Pressing it goes to that
talkgroup's entry. The name comes from the stream's title on Icecast's
status page, which op25_meta.py sets as each call starts to play (measured
2026-12-08: the sound begins 0.2 to 1.5 s after the title). The display
hears the stream some seconds behind Icecast's live edge, so a title is
shown only after that lag, the difference between what the browser has
downloaded and what it is playing: the same way OP25's listening page
does it. Without it, a whole call could play with no word of where it came
from, since the talkgroup's entry in the list arrives from OP25 when the
call is on the air, well before it is heard.

Passing P25 traffic on is the operator's own words. The Report dialog
suggests nothing for a P25 event. 47 CFR 97.113(e) bars an amateur
station from retransmitting signals from non-amateur stations, and
47 USC 605 limits divulging radio communications not meant for the
public. A report in the operator's own words about what they know is
neither, but what is said is the operator's call.

## What the display shows depends on what the unit hears

`sitrep/awareness.py` reads the sources' states each poll. With no radio
source working (GhostNet, P25, or NOAA Weather Radio through SongBird), the
unit is web-only: the bar says WEB ONLY. A Radio tab appears when a radio source is configured, with a line
saying when one is down or hears only encrypted traffic.

The radio's entries (GhostNet, P25, SongBird) stay in the list whatever tab
is chosen, in their place by time (Scott, 2026-12-08): they are what is
happening round the station now, and choosing Regional or National to
look farther out took them away. The map still frames the tab's own ring,
and each tab's count is what its ring takes in. The Radio tab is the radio
and the warnings that are immediately pertinent - those pinned, inside the
Regional ring and severe, or moderate and a hazard - on the map and in the
list, and its count is what it shows. Now and then,
one suggestion: a minute after the page opens and then every twenty
minutes, shown for two minutes, one at a time, each with why it would
help. "Not now" puts it away for a day and "Don't show this again" for
good, per browser; `display.hints = false` turns them all off. On a
display that may change settings, a suggestion the Settings dialog can act
on (station, feeds, GhostNet, NOAA Weather Radio, P25) also offers "Set it
here", which opens the dialog at that part.
Suggestions come only from what is missing (no station position, no local
feed, no GhostNet, no NOAA Weather Radio, no P25, a source down, P25 all encrypted), so a unit
with everything set up shows none. They are offers, not tasks. A radio
source to add is offered only to a web-only unit: on 2026-12-11 the P25
kiosk, with its NOAA watch switched off on purpose (the dongle went to
OP25) and no GhostNet, put up "add SongBird" or "add GHOST" for two minutes
in every twenty, which nobody there could act on. Scott: "Useful
suggestions are good, time wasters that fill the screen are a
boondoggle." A unit already hearing a radio source has chosen what it
listens to; what is wrong (a source down, OP25 deaf or all encrypted,
the internet unreachable, no position) is still said on every unit.

## Settings from the page

Most of what a suggestion asks for (a station position, a local feed,
GhostNet or P25 switched on) used to mean opening sitrep.toml in an
editor, which is out of reach on a kiosk Pi. The Settings dialog
(`sitrep/settings.py`, on the bar of a display in `settings.allow_from`,
this machine by default) changes the station (a map click, grid square or
lat, lon), the display, which public feeds are on, the GhostNet and P25
links, and the operator's own `[[feeds]]`.

It never reaches `station.receive_only`, `[report]`, any `allow_from` or
`[server]`. Receive-only is a hard switch above everything that could
transmit, and a page that could turn it off, or widen who may use the
page, would undo it; those are hand edits in the file, as before. A field
the server does not list is refused, whatever a request names.

sitrep.toml stays the one place settings live, written for a person to
read. Nothing in the standard library writes TOML, and writing the file
whole would drop its comments, so a save edits the text: a key's own line
is rewritten and keeps its trailing comment; a key the file lacks goes in
under its table (beneath the commented-out example, when there is one); a
feed is a `[[feeds]]` block added or removed whole (`sitrep/tomledit.py`).
A save is all or nothing. The new text must read back with tomllib, give
back every changed value as asked, and load and build its sources, before
anything is written; a file in a shape a line edit cannot safely change
(an inline table, a key set twice) is refused untouched, naming what to
edit by hand. The old file is kept as `sitrep.toml.bak` and the new one
swapped in whole. The first save on a unit with no sitrep.toml starts
from sitrep.example.toml, so the new file carries every explanation.

Feed changes name the feed they mean, so a feed list that changed on
disk while the dialog was open is refused rather than guessed at. Adding a
feed is a new fetch from the station, as in *What leaves a unit*; the
dialog says so beside the button.

Then SITREP starts itself again (`os.execv`: the same program, arguments
and process id, so a service manager sees nothing stop) and reads the file
as at any start. First it stops taking requests and waits for the ones
already being answered, up to 15 seconds: longer than a report's post to
GHOST, so a report that went out is always in the report log, and an
incident being saved is saved. A client that stalls is not waited on past
that, and the log says so. Stopping with Ctrl-C waits the same way. One way in for every setting is simpler than working out
which can change live. Every display notices that the server started
again and reloads, so a wall display takes up new units and distances
too. The demo writes nothing and shows no Settings button.

The rings are kept in kilometers in sitrep.toml and shown in the dialog
in the unit chosen beside them. Until 2026-12-30 they were kilometers
whatever was chosen (Scott: "when the user selects miles, the program
still only recognizes km inputs for zone settings"). The labels say the
unit, and changing the choice turns the numbers at once. A ring nobody
typed in is saved as the kilometers it was filled from, not turned back
from the miles shown: 1,000 km is shown as 621 miles, and 621 miles is
999 km, a change nobody made. Proved by `tests/test_settings_units.py`.

### Opened from a suggestion: locked to that part

2026-12-09. Scott set SongBird up from a suggestion's "Set it here", and two
stray taps on the map while the dialog was open moved the station's
position 400 km into North Dakota and switched on a source he had not
meant to: the dialog is not modal, so the map can set the position. "Perhaps
we should lock the other fields when accessing through a prompted button?"
Now, opened from a suggestion, every other part of the dialog is locked
(a disabled fieldset, dimmed), a line says so, and a click on the map moves
nothing unless the suggestion is about the station's position. "Show all
settings" unlocks the rest. Opened from the bar, all of it is open, as
before.

## Breaking news from the stations

A local TV or radio station is often first with what is happening nearby:
a crash closing the highway, a fire, a standoff, an outage, a child
missing. Its RSS feed is mostly something else. On 2026-12-09, ten
feeds from nine Minnesota newsrooms (WCCO, FOX 9's two, KSTP, KARE 11,
the Brainerd Dispatch, Lakeland PBS, WDIO, Northern News Now and KTTC)
held 225 headlines from the last two days. About 20 were about something
happening; the rest were sports, court cases, politics, recipes and
gift guides. A situation display listing all 225 would bury the 20.

So a `[[feeds]]` block may keep only some of its items
(`sitrep/sources/rss.py`):

- `breaking = true` keeps the headlines holding one of SITREP's
  breaking-news words (`rss.BREAKING`): crash, rollover, hit-and-run,
  fire, blaze, explosion, evacuate, missing, Amber Alert, shooting,
  standoff, lockdown, killed, injured, closed, detour, outage, without
  power, boil water, gas leak, hazmat, spill, derail, tornado, flood,
  blizzard, storm, rescue, search and a few more. "Breaking" and
  "developing" are not among them: in a headline they are more often
  "breaking a 168-year record" (KCTV5, the same day) than breaking news.
  On those 225 headlines it kept 21. It passed over every sports, court
  and political story, and kept a few that are far away (a singer's house
  fire in Massachusetts) or not urgent (a vehicle recall over a fire
  risk).
- `words = ["Nisswa", "Hwy 371"]` keeps the headlines holding one of the
  operator's own words, with or without `breaking`.
- `max_age_hours = 12` keeps only items younger than that, and takes each
  off the display when it reaches that age. The stations keep items in
  their feeds for one to two days, and WCCO and FOX 9 keep a few for
  months.

The words are whole words, case aside: "fire" keeps "barn fire" and not
"fired coach", and "fire" does not keep "cease-fire", since a hyphen
joins words. A `*` at the end takes any ending ("crash*" keeps
"crashes"). Only the headline is read. A summary mentions too much in
passing: a story about a hockey game can say a player is injured.
The filter comes before a feed's limit of 40 items, so the few kept
items are not crowded out by the many others.

The Settings dialog adds a feed as breaking news with a box, which writes
`breaking = true` and `max_age_hours = 12`. A shift is about how long a
crash or a closed road stays news. The words are a hand edit in
sitrep.toml.

### One headline a story, and what several stations carry first

2026-12-30. The breaking-news words still pass what is not happening
here, and Scott remembered a rule against that: "a filter on the News
feed to require multiple sources reporting the same incident to alleviate
the false positive problem". It had been built for the watchman's report
and stayed with that program when the two were split: headlines that say
the same thing in other words are one story, the outlets that carry it
are counted, and an alert there waits for enough of them. The display
showed each station's headline by itself.

The same rule, tried on what a unit held that morning (19 headlines from
nine feeds, 17 stories): one story was carried by two stations. Hiding
the rest would have left one headline on the screen. It would have taken
the noise (a film's subject dying in Ireland, a dog scam in Georgia, New
Year's Day errands) and with it a squad car's crash in Waite Park and a
man missing from St. Cloud, each from one station. Two more stories were
carried by two stations in words too different to join (a shooting in St.
Paul; a fire in Madison). Scott: "rank, don't hide".

So (`sitrep/stories.py`, applied to the picture in `server.picture`):

- **One headline a story.** Two headlines are one story when half or
  more of their words are the same (words of three letters or more, less
  a few that say nothing; the watchman's figure, 0.5). The row is the
  first report, and it names the other outlets: "also KARE 11" under the
  headline in the column, "also reported by" in the dialog, "+1" by the
  station's name on the line.
- **What several outlets carry goes first**, newest first, then what one
  does, newest first. Nothing is hidden.
- **One station's alone is dimmed**, on a unit with more than one news
  feed. With one feed every story is alone, and none is dimmed.
- **An outlet is a feed's label**, so one newsroom's two feeds under one
  label do not corroborate each other, and neither does a station
  repeating itself.
- **A story is NEW when any report of it is**, so a second station taking
  up an old story brings it back to notice.

Two newsrooms that word a story quite differently stay two headlines.
That is a miss, never a wrong join, and with nothing hidden a miss costs
a place in the order and no more. The figure is the watchman's and has
not been tuned on the stations' headlines. Proved by
`tests/test_stories.py`.

### The news collated: a tree a story

2026-12-30, later the same day. Scott: "Can we get the program to
collate the news feed - to sort so that updates to a previous story are
filed and tracked under a tree that allows a reader to gain a full grasp
on the situation being viewed without perusing the headlines and hoping
to not miss something significant?" The half-the-words rule above had
joined one pair of that day's 19 headlines. The shooting in St. Paul was
three headlines from three stations over six hours, and the fire in
Madison two; each read as a separate story. This replaces "the row is
the first report" and "never a wrong join" above; the rest stands.

- **Word forms are one word, and a rare word counts for more.** Shot and
  shooting, blaze and fire, teen and teenager, ten and 10 (a short table
  in `stories.py`, and plain endings taken off). Each word is weighed by
  how few of the headlines held have it. Two headlines are one story
  when they share two words at least and the weighed share of the
  shorter one's words is 0.4 or more (`LINK`). On that day's headlines
  the three right joins scored 0.66, 0.49 and 0.48 and the best wrong
  one, the Madison fire with an arson arrest in Rochester, 0.28. That is
  one day's sample and a thin margin.
- **An address, or a subject's name.** Scott: "We can add address
  matching or name of the subject matching - those are both public and
  frequently used in human thinking to associate facts." Both are read
  from the headline and the feed's summary. A street, a highway or a
  neighborhood in both reports lowers the bar to 0.25. A name in both
  (two or three capitalized words running that are not a town in the
  gazetteer, a state, or a newsroom's stock phrase) joins them when they
  share one more word. An address's own words do not count as the
  story's: a crash on Highway 30 and a council's vote on a Highway 30
  bridge are one road and two stories. A headline in Title Case names
  nobody, since every word of it is capitalized. The summaries are not
  used for the words: stations pad them with their own boilerplate, and
  tried, they joined a fire to a shooting.
- **A story's row is its newest report**, so the latest is what is
  read first, with what is under it: "3 reports · 3 outlets · since
  06:27". Pressed, the news window shows the tree: every report, oldest
  first, with its station, its time, its own words and its link.
- **A story stays open three days after its last report** (`OPEN_S`).
  The feeds drop a headline after their own hours, 12 on this unit, so
  tomorrow's follow-up would have had nothing to be filed under. The
  reports are kept in `stories.json` in the state folder and read back
  at a restart. A story is shown while a feed still holds one of its
  reports, and then with all of them.
- **Not this story.** This rule can file a report under the wrong story,
  as the first could not: two shootings in one town in one week share
  most of their words. Each report in a tree has a control that takes it
  out. It becomes a story of its own and is not filed there again, which
  is remembered across restarts. Any display may press it, as any may
  follow an event. There is no control yet to put one back, or to file a
  report under a story by hand.

Everything is worked out on the unit from what the feeds published.
Nothing is sent anywhere, and `stories.json` holds headlines and nothing
of the operator's. How rare a word is depends on what is held, so a unit
with one feed and five headlines weighs every word about alike; the two
shared words and the 0.4 still apply. Proved by `tests/test_storytree.py`.

### The panel goes to the alert being shown

2026-12-30. Scott: "when a flood warning arrives after the alerts tab
closes, it is posting it to the OP25 feed. It should re-open the alerts
tab to the correct tab to show the reason for the alert, while showing it
on the map. This is the same behavior that should happen when a user
clicks on a specific alert in the tab, when following one type or
another." The panel had put itself away, or was on another feed, and the
warning was only in the list at the right, among the radio's calls.

- **An event pressed** in the list, in the pinned row or on the map
  takes the panel to that event's feed, open, with the event's row
  marked and brought into view (`feedFollow`, called from `select`).
  From the Quakes world map that leaves the world for the event's own
  map; a quake pressed goes to Quakes and the world, and does not fly in.
- **An alert the monitor shows** does the same, before the visit notes
  the view to go back to. When the visit ends by itself the panel is put
  back as it was, on its feed, put away if it had been. A touch during
  the visit leaves the panel where the visit put it.
- **An alert the monitor would count but does not visit** (the monitor
  is off, or the alert is already in view) brings back a panel that had
  put itself away, on that alert's feed. A panel open on another feed is
  left: somebody may be reading it. One put away by hand stays away.

Proved by `tests/test_feedfollow.py`.

### The feed panel: the chips are buttons

2026-12-30. Scott: "I'd like to give the news bar more functions and
features. First, I'd like it to dynamically display the selected field -
as selected from the monitoring ellipses (they can become buttons), so if
a user selects Quakes ... the feed would show the user an information
panel pertaining specifically to those, and the feed would follow the
selection. Users should be able to tell which feed they're following
through multiple methods: 1.) the selected ellipse becomes highlighted in
an active feed color, and it's permissible to assign a unique color to
various feed types (weather, natural disaster, etc); and, 2.) the feed
panel can carry a label informing readers at a glance which feed they're
viewing. I'd like to add a control in the upper right corner of the feed
panel to select between automatically collapsing (after a period of
inactivity in the feed, denoting all's quiet) and remaining on the
screen. The map would fill the space abandoned by the collapsing side
panel."

The news column is that panel (`drawNews`, `feedColumn` in app.js; all of
it is the page's, and SITREP sends nothing new).

- **A chip is a button.** Pressed, it is the feed the panel follows. A
  chip that stands for several sources (Weather, News) lists them all. A
  radio chip still opens the Radio tab too. News is followed until
  another is chosen, so a display nobody has touched is as it was.
- **Which feed, three ways.** The chip is lit in its kind's color; the
  panel's tag names the feed in that color; the panel's top edge carries
  it. The colors (`FEED_KINDS`): weather blue, earthquakes, tsunami,
  volcanoes and other disasters orange, space weather violet, the radios
  teal, S2 pink, news near white, anything else gray. None is the green,
  amber or red of a chip's dot, which stays the feed's own health. The
  lit chip is not set in bold: on a 1024-pixel screen that widened the
  bar to a third row.
- **What it lists.** The feed's events, newest first, with the distance
  and bearing where the news has the station's name, the age under it,
  the place under the title, a stripe in the severity's color, and NEW as
  in the list. An entry pressed is `select()`, as its entry in the list
  is. News is listed as its stories (above). Forty rows at most, with a
  line saying how many more are in the list: a kiosk Pi pays for every
  row. Rebuilt only when what it shows has changed.
- **All quiet.** An empty feed says "All quiet: nothing from Quakes right
  now", and that the feed is stale or down when it is.
- **Stays open, or hides when quiet.** The control at the upper right.
  Hiding: ten minutes (`FEED_QUIET_MS`) with nothing arrived in the feed
  (by when SITREP first had it; what was there when SITREP started is not
  an arrival) and no touch of the panel or its chip. The map takes the
  room. The chip stays lit, ringed with dashes. An arrival or the chip
  brings it back.
- **By hand.** The lit chip of an open panel puts it away; again brings
  it back. One put away by hand stays so until the chip is pressed, or,
  when it hides by itself, until something arrives.
- **Kept by the display** (`localStorage`, `sitrep-feedpanel`), and set
  from the address with `?feed=` (the chip's name) and `?feedhide=auto`
  or `stay`.
- **Narrow screens** have no panel. The line along the bottom follows the
  chosen feed, tagged with its name in its color.

Staying open is the default: a panel that came and went on a display
nobody had set would be a surprise. Proved by `tests/test_feedpanel.py`.


Weather is listed nearest first (2026-12-31). Newest first, a unit that
holds the country's alerts (746 that morning) headed its Weather panel
with advisories for the Aleutians and the California coast while slick
roads 33 miles away were far below the forty rows shown. An alert near a
place the unit follows counts by its distance from that place. Every
other feed stays newest first: for earthquakes and the radio, when is
the point.
### The Quakes feed takes the map to the world

Scott, 2026-12-30: "when a user selects Quakes, the map should switch to
the global view (zoomed to include as little overlap as possible, and we
can re-size the map screen to accommodate (if needed)). The quakes
should be represented on the map with their corresponding alert color,
and current activity can flash or blink (maybe a progression from flash
to blink to steady?) to indicate timeliness of the area in review."

- **The view.** While the Quakes panel is open on a wide screen the map
  is the whole world once: the zoom is the one at which the world is
  exactly as wide as the map (a zoom between Leaflet's whole steps, 2.13
  on a 1920 pixel screen with the panel open), centered on Greenwich and
  20 degrees north. No part of the world is drawn twice, and the map did
  not have to be resized. The poles are cut off, where there is little
  to see.
- **What is on it.** Every event the feed holds, wherever it is, and
  nothing else: the tab's ring does not apply to this map. The list at
  the right keeps to its tab, and the pinned row is as it was.
- **Color.** Each earthquake is a dot in its severity's color, as on
  every map. The severity is the magnitude's, raised to the USGS's PAGER
  level when that is higher, so the color is already the alert's.
- **Timeliness.** A dot beats by how long ago the earthquake struck, not
  by when SITREP heard of it: under one hour it flashes (changing every
  0.4 s), under six hours it blinks slowly (every 1.6 s), and older it
  is steady. The panel says so in a line under its head, so the
  thresholds are printed where they are used. The beats run on the one
  blink timer, by flipping a class, never a CSS animation (see "New").
- **Coming back.** The view the person had is kept when the world comes
  up and restored when another chip is pressed or the panel is put away,
  by hand or by itself after its quiet ten minutes. A tab chosen while
  the world is up is framed then instead. The world is never saved as
  the person's view. An entry pressed in the panel opens its popup where
  it is and the map does not fly in. The rotation's world map shares the
  mechanism (`worldApply` in overlays.js); a feed somebody chose comes
  before it.

Not yet seen on a Pi: what a flashing dot costs its browser. One dot's
blink measured 1.6 to 4.2% of a core there; a flash redraws twice as
often.

### The news line

The headlines from news feeds (`kind = "news"`, the default) are not
in the list or on the map. They go on a line of their own along the
bottom (Scott, 2026-12-09). The list and the map are for the alerts,
the incidents and the radio, and a crash on the evening news is not a
warning. The page takes them out of the picture as it arrives, so the
tabs' counts leave them out too. A feed of another kind (logistics, an
agency's notices) stays in the list, and so does its tier.

The line shows one headline at a time, newest first: the station, how
old it is, the headline, and "3 of 10". It steps to the next every
9 seconds and does not move in between. The ticker that scrolled took 65
to 79% of a core (above, under "The list's order"). A step redraws the strip once,
where a scroll redraws it every frame. Measured the same way
(headless Chromium, 1920 by 1080, radar on, 20-second windows, every
Chromium process counted, each case twice), on the Pi's live picture
(594 events, 184 on the map, nine news feeds) run by this code on the
dev box, with markers' pulses held still so they did not cloud it:

| At the bottom of the page | Browser CPU |
|---|---|
| nothing | 3.1 and 3.3% of a core |
| the news line, stepping every 9 s | 3.1 and 3.6% |
| the old ticker, scrolling | 14.5 and 14.1% |

The line costs nothing that can be told from nothing. The ticker
measured 14% here against 65 to 79% before. The pulses were held still
this time, and the rest of the difference is not pinned down; either way
the scroll was what cost, and the news line does not scroll.

Pressing the line opens every headline held, newest first, with the
station, its age, its summary and a link to the story. The line is
hidden when there is no news.

#### The news column, on a wide screen

2026-12-11. Scott: "I think I'd like to try switching the News feed to the
left panel (coarse mirror of the right panel for size, hanging indent so
the source of each story is what hangs out, and the headline follows ...
I think this will permit a bit larger font on the news items, and
balance the life of the page a bit better." The left of the map had been
a column of meters, most of them idle most of the time, while the news
showed one headline in 23 at a time.

- On a screen 1400 px wide or more (the kiosk's 1920), the headlines
  stand in a column at the map's left, 400 px wide like the panel on
  its right, newest first, and the news line is not shown. Narrower, the
  line is as it was.
- Each station's name hangs out at the left, in a 7.2rem column, how
  old the story is under it, and the headline follows at 18 px, its
  wrapped lines kept clear of the name. A long name ("Northern News
  Now") wraps within its own column. A story still marked new has the
  NEW badge the list uses.
- Touching a headline opens the dialog with that story in view;
  touching the column's head opens it at the top.
- The column is built again only when what it shows has changed (a
  headline in or out, an age that reads differently), not on every
  poll: rebuilding the list on each poll is already what the All tab
  costs on the Pi, and the column does not add another.
- The map gives up its left 400 px to it and some 80 px of height to the
  meter bar under it ("The receiver meters"): about 1120 by 920 on the
  kiosk, against 1320 by 1005 before. Leaflet is told when either comes
  or goes.

Nine stations put nine chips on the bar, which then took a second row
off the map. The operator's feeds of one kind (`kind`, "news" by
default) share one chip once there are two or more: "News 9" when every
one is live, "News 8 of 9" in amber when some are not, red only when
none is. Each feed's state and reason are in the chip's title.

## S2 Underground

S2 Underground runs GhostNet and publishes two things SITREP reads, both
off until the operator switches them on, since they are one group's
reading of events and not an agency's. Both are CC BY-NC-SA 4.0, and each
event says whose it is.

**The Wire** is S2's news brief, a few times a week, in the text of its
podcast feed. It opens with a precedence, //ROUTINE// or //PRIORITY// (the
levels above are URGENT and FLASH), then //BLUF: ...//. Of about 880
Wires in the feed on 2026-12-08, 738 said ROUTINE and none URGENT or
FLASH. 38 were PRIORITY: 29 said so in both the title and the text, 7 in
the text only, and 2 in the title only. A title never says ROUTINE. So the
precedence is read from the text, and from the title when the text has
none, which finds all 38. Each Wire of the last four days is listed (four keeps
Friday's up until Monday's), Global, with its BLUF and a link to the
episode. It has no place, so it is never on the map. The feed holds every
episode since 2019, 8.5 MB (1.5 compressed), so it is fetched only when
its ETag has changed, and read only as far as its newest twenty items.

**GhostMaps** is S2's set of KMZ files for ATAK. SITREP reads the Common
Intelligence Picture's 30-day pull, which S2 rebuilds every morning. It
holds two kinds of marker. About 20 of its 132 on 2026-12-08 were dated
incidents: attacks, strikes, industrial accidents. The rest were places
S2 keeps whatever their age (protest sites, observation posts, addresses
labeled as "safehouses" of named political groups), some with a street
address. SITREP is a display of what is happening, so it takes the
incidents only: a marker with a readable date in the last `days` (14),
whose type is not a place by S2's own list or by its name, and that is
not in a place layer. S2 gives a date without a time or zone, so an
incident is placed at noon UTC that day.

Each incident keeps S2's own map symbol, a PNG in the KMZ. `sitrep/icons.py`
holds only a small, well-formed PNG, keyed by a hash of its bytes, and the
server hands it out at `/api/icons/<key>.png` as an image and nothing else.
The marker's text comes from the ArcGIS attribute table in its description,
as plain text; the description itself is HTML with a script in it, and it
is never shown. The KMZ is fetched only when it has changed.

**The GhostMaps backup** (`sitrep/ghostmaps.py`, `sources.s2_maps`) keeps
a copy of every map in GhostMaps on the unit, shown nowhere. Scott,
2026-12-13: "We don't need to display all of those, BUT, we DO want to
keep them," so that a later feature can remember where things happened
before. On 2026-12-13 GhostMaps held 139 KMZ files and S2's zip of map
icons, 157 MB; the largest, the 2020 census layer, is 62 MB. Each sync
asks GitHub's API for the repository's file list, conditionally, so an
unchanged repository costs one 304. The list carries each file's git hash,
so only a map whose hash differs from the copy here is downloaded. It is
streamed to a `.part` file, checked against that hash, and only then put
in the old copy's place, so a copy is never half-written and a bad
download never replaces a good one. A map S2 removes stays: keeping it is
the point. Downloads go one at a time, two seconds apart, starting two
minutes after startup, and a download that would leave less than 200 MB
free on the disk stops the sync. The ETag is kept only after a sync that
saved every map, so one that failed partway gets the whole list next time.
`manifest.json` in the folder records each map's hash; if it is lost, a
copy already on the disk is recognized by its hash, not downloaded again.
Off by default, like the other two. A path that could leave the folder,
or that Windows cannot hold, is refused, and the log names it.

## "New"

A source's first fetch is the picture as SITREP found it, so none of it is
marked new. Only later arrivals are, for ten minutes.

A new arrival blinks on the map for those ten minutes, and the On air
lamp blinks during a call. Both used to pulse with a CSS animation, and
that was the display's heaviest work. A smooth pulse redraws the map's
whole drawing layer every frame. A three-hour sample on the OP25 Pi on
2026-12-09 (its kiosk browser's CPU each minute, beside P25 air time read
from Icecast's title) found:

| On the Pi's display | Kiosk browser CPU |
|---|---|
| nothing new, no call (62 minutes) | 11% of a core (median) |
| calls on the air 46-60 s of the minute | 25% |
| one new Wind Advisory pulsing, no calls | 46%, flat for its ten minutes |
| six new alerts pulsing | 107 to 112% for their ten minutes |

The radio was not the cost; the pulse was. OP25's own receiver took 17%
of a core at rest and 24% with a call on the air the whole minute.

So the pulse is now a blink (`blink()` in app.js): one timer flips a
class on everything new, all in step, every 0.8 s, and the map is
redrawn about once a second. On the demo on the dev box, one new dot
took the browser from 1.2% to 21% pulsing; stepped CSS (`steps()`) still
took 14%, since the browser runs a CSS animation every frame whatever it
draws; the timer's blink took 1.6 to 4.2%, and a highlight held still
1.7%. The blink keeps the meaning of the pulse, "this just arrived",
for the cost of a highlight. On the Pi, from 15:43 to 17:09 that day,
with up to seven new markers on the map, the kiosk browser held 10 to 11%:
what a quiet minute costs.

### The remote monitor

For a display that nobody is watching closely, a switch in the map's
panel, Monitor, off until a display turns it on and remembered by each
(Scott, 2026-12-09). On, an alert that arrives off the map is shown: the
map flies to it, its popup opens and its row is chosen, for 20 seconds,
with a tone; then the map goes back to where it was left. Several are
shown one after another, the worst first.

What counts for a visit (Scott's choice): severe and extreme anywhere;
moderate within the Regional ring; incidents entered by hand and S2's
incidents, always. Minor and info never: on the Pi's display of about 600
events, the small craft advisories and gale watches off the coasts would
keep the map touring all evening. The radio never, since its entries are
not places and its audio speaks for itself.

- **Reach** (Scott, 2026-12-17: "a switch, or slider with detents for
  each monitoring level; from global to local"; asked which it sets, "how
  far out the Monitor reaches"). A slider under the Monitor's switch with
  four stops, the rings the tabs have: Local, Regional, National, Global.
  The Monitor shows only what arrives inside the ring chosen. Global is
  what it did before the slider and where a display starts; each display
  keeps its own (`?reach=local` and so on in its address). It narrows
  where an alert may be, never how bad it must be. At any stop: an
  incident entered by hand, S2's, and an alert at a place the unit
  follows, since following a place is asking to be told. It is the
  Monitor's reach only: the tabs, the list and the pinned warnings show
  what they did.
- Only what arrives after the page opened. The first picture a page gets
  is what was already there, so a reload never sets off a round of
  visits.
- Nor does SITREP starting again, or the unit rebooting. The kiosk's page
  reloads the moment SITREP answers, before its sources have, so its
  first picture was nearly empty and everything the feeds then brought
  in looked new: after one restart the monitor queued 38 visits for
  alerts hours old (2026-12-10). Scott: "There is no need to go through
  every alert that the system learns of at startup or reboot - only new
  ones received after it is done cataloging them." So SITREP says it is
  cataloging (`cataloging` in `/api/events`) until every source has
  answered once, or failed, and never longer than two minutes, and what
  a page takes in meanwhile is not visited. The monitor's line says so.
- The scan-back, for what might be overlooked: one taken in while SITREP
  catalogs whose own time is after SITREP started (`started_at`, on the
  events' clock) arrived since, and is visited. Everything else then
  taken in is older than the restart, and was already there.
- The visited alert is drawn whatever the tab: a severe alert in Texas is
  not on the Regional map otherwise.
- A visit is never saved as the display's view, and anyone touching the
  display (a tap, a scroll, a key) ends it and leaves the map where it is.
- The tone is made in the page: two soft sine notes a fourth apart, 660
  and 880 Hz, about a second in all. A tone, not a buzzer. It waits its
  turn behind the P25 traffic; see "Sequenced with the P25 audio" below.

### An earthquake's map, and the world map in the turn

Scott, 2026-12-17: "what are the circumstances that trigger the global or
any earthquake map to cycle with the rotation of maps? Which maps would
best be included?" Nothing did: the rotation turned the weather's maps
over the display's own view, and an earthquake was a dot. Both were built.

- **An earthquake's map.** While an earthquake is the event being shown,
  by the Monitor's visit or by a touch, the map draws the USGS ShakeMap's
  lines of equal shaking (Modified Mercalli intensity) in the USGS's own
  colors, and a caption at the foot says how strong the shaking was at
  its worst, in the USGS's word for it, how many other earthquakes the
  unit holds within 300 km (aftershocks, a swarm), and the tsunami flag
  when the USGS set it. The unit asks the USGS only then, twice, and
  keeps the answer an hour, since a ShakeMap is revised as reports come
  in. Most small quakes have no ShakeMap, and the caption says so. The
  lines are fetched only from `earthquake.usgs.gov`, whatever address the
  detail names. The demo asks nothing.
- **The world map** is in the rotation as the roads map is: not a
  standard map, but one that joins the turn, first, only while something
  calls for it, and leaves when nothing does. What calls for it: an
  earthquake of magnitude 6 or more (or one the USGS's PAGER rates orange
  or red) or a disaster GDACS rates orange or red, begun in the last 48
  hours. Only what is new, because on the day it was built GDACS held two
  orange droughts months old that would have kept it in the turn for
  good; and not the world's weather warnings, of which ten "extreme" ones,
  fog among them, are in force on an ordinary day.
- It is the one map of the rotation that moves the view. It shows the
  whole world with only the events it is up for, in the list too, and
  then puts the map back exactly where it was. Both moves are made
  without a flight, which at world zoom costs a Pi its frames, and the
  view saved for the next start is the person's own, never the world's.
- `rotation.world` in Settings ("The world, while something great is
  happening on it") switches it off.

### The monitor's voice

2026-12-10. Scott: "One thing I think would improve that is to have the
alert type and location name read by the system voice. Is it possible to
add a bit of reverb to her voice?" The voice is Piper's lessac, the one
OP25's agency names already use on the same Pi.

- The state is said when the alert does not say it (Scott, 2026-12-17:
  "When the warning or watch does not contain a State, it is generally
  assumed to be known by those in the area of the alert. For those
  incidences, have Ryan say the name of the State or States in reference
  for those less geographically aware"). Agreed with him before it was
  built: every Weather Service alert, advisories and statements too; the
  unit's own state too; and an abbreviation in the alert counts as naming
  the state, and is said as the name. The states come from the alert's
  SAME county codes (`geo.same_states`, carried on the event as
  `states`), never from a county's name: there is a Washington County in
  Arkansas. Each state is looked for by itself in what will actually be
  said, so a state named only in an area past the first three is still
  added, and "Fulton, AR; Ozark" gets "in Missouri". A marine zone is in
  no state and gets none; its "Pt. Arena CA" is said "California". Said
  only: the page shows the alert as the Weather Service wrote it.
- A territory is said as a state is (Scott, 2026-12-17: "Teach the
  territories"). Found on RedwoodFalls the same day: the alerts left with
  no state were for Guam and the Northern Mariana Islands, whose county
  codes the Census county table here does not hold. `geo.OUTLYING` gives
  the two digits of a SAME code for American Samoa, Guam, the Northern
  Mariana Islands, Puerto Rico and the Virgin Islands, and for Micronesia,
  the Marshall Islands and Palau, which the Weather Service's Guam office
  also warns for; a zone code's two letters do the same. The three island
  nations are said after an alert ("Kosrae, in Micronesia") and are kept
  out of the table that turns ", XX" into a name anywhere: FM is a road
  in Texas.
- This unit makes the speech: `[voice]` names Piper (a program here) and
  a voice model, and `/api/say?key=` runs Piper with the alert's text on
  its standard input at a lower priority and answers with the WAV.
  Nothing leaves the unit. The last 40 clips are kept in memory, so the
  displays showing one alert make it once, and Piper runs once at a
  time. A Piper or model that is not there is said at start, and the
  monitor shows its visits with the tone alone.
- What is said is the title and then the place, written for the ear
  (`sitrep/voice.py`): an earthquake's "M 5.1 - 121 km WNW of Hihifo,
  Tonga" is "Magnitude 5.1 earthquake. 121 kilometers west-northwest of
  Hihifo, Tonga"; a state's two letters are its name, "Rd" is "Road"; a
  list of forecast zones is its first three and how many more; a place
  already in the title is not said again; at most 240 characters.
- Piper says some names wrong, and Scott hears them: "Del Norte" came out
  "Del Nort" and "NW" as two letters (2026-12-11). A short table respells
  a name for the ear, and a compass point before a word
  is the word, "northwest Kenai Peninsula". "NM" is New Mexico too, so it
  is nautical miles only as the marine zones write it, "to 60 NM",
  "beyond 20 NM", "within 5 NM"; "Albuquerque, NM" stays New Mexico.
- The table of names is a file, and the names in it are judged by ear
  (2026-12-17). Scott: "Ryan needs to recognize and properly enunciate
  Spanish words that are used in English and American names. There are
  also other names that I will try zeroing in on which language - quite
  likely Anishinabe", "possibly Lakota, as well". What was decided, and
  why:
  - No rule works a pronunciation out of a spelling. The voices are
    English ones; a rule for Spanish would turn the English names that
    look Spanish, and for Ojibwe, Dakota and Lakota names there is no
    rule to write, local usage being the authority. So a whole name, as
    written, is given a respelling, and nothing else is touched.
  - `sitrep/data/pronounce.csv` comes with SITREP: name, say, an
    optional state the respelling is only for, and a note of who heard
    it and when. A unit's own, `state/pronounce.csv`, wins over it and is
    left alone by an update. The longest name is matched first.
  - A respelling is chosen by listening, never by reading. "Del Norte"
    is the proof: "Nortay" came out "Nor-day"; "Nor-tay" had the true t
    but, Scott on the 17th, "the ai pauses or glottal stops at it". He
    was sent four clips of Ryan saying one alert and chose "Del Norté",
    which Piper says as one word with a true t (nɔːɹtˈeɪ).
  - The Names page (`static/names.html`, `sitrep/names.py`, linked from
    Settings on a unit with a voice) is that listening: each name said in
    an alert's line, "Frost Advisory. Mille Lacs, in Minnesota", a name
    alone being said differently from one in a sentence; marked right,
    or wrong with a respelling tried until it is right. Only a display
    that may change settings has it: it changes how the unit speaks and
    has it say what is typed. What is typed must be a name (letters,
    spaces, periods, apostrophes, hyphens, 60 at most) before any voice
    program is given it.
  - The names to hear (`sitrep/data/names-to-hear.csv`, 410) are the
    county names of Minnesota, the Dakotas and Wisconsin, a few of their
    forecast zones, the Spanish county names of the country, and fifty of
    Louisiana's parishes, lakes and towns (Scott, 2026-12-18: "Ryan needs
    to know French to pronounce some or many of the town names in
    Louisiana"). Piper's English voice cannot be taught a language; a
    name is put right one at a time, by ear, with a respelling, and the
    list is what puts Louisiana's in front of the listener. Their
    groups (Ojibwe, Dakota and Lakota; French; Louisiana; Spanish; the rest) were
    guessed by eye to put the likeliest first, and say nothing of how a
    name is said. The zone names were read from the Weather Service once,
    when the list was written; a unit asks nobody for them.
  - A respelling a unit keeps is that unit's. The ones every unit should
    have are copied into `sitrep/data/pronounce.csv` by hand, with their
    note, and go out with the next update.
- The page asks for the voice as a visit starts, and the tone waits for
  it, up to 5 s, so the two come together: Piper took 2 to 4 s on the Pi
  to make 4 to 10 s of speech. It plays after the tone.
- The reverb is the page's: the voice dry, and beside it the same
  through a convolver whose impulse is 1.4 s of noise dying away (the
  cube of the time left), at an eighth of the level: a quarter was
  "just a bit rich" (Scott, 2026-12-11). A small room, made
  by the browser, so the unit does nothing but Piper. A touch that ends
  the visit stops the voice too.
- The station is turned down for as long as the voice speaks and its
  room rings, as it is for the tone.
- The alerts can have a voice of their own (2026-12-16). Scott: "change
  the alert voices (the ones that are presently using reverb) to a male
  announcer. This separates the OP25 announcements from alerts one may
  wish to monitor acoustically as well as by what's communicated."
  `[voice] alert_model` names a second model: an alert, and the
  calibration suggestion said at the unit, are read in it. The P25
  audio's opening line stays in `model`, lessac, because it is one of the
  P25 announcements, though it goes through the same room. A clip is kept
  by its voice as well as its words, and Piper still runs once at a time.
  An `alert_model` that is not there is said at start and the alerts are
  read in `model`; none named is one voice for everything, as before.
- The two voices have names here, so they can be talked about. Ryan is
  the alerts' voice, by his model's name, en_US-ryan-medium. Lisa is the
  first voice, en_US-lessac-medium, who reads the P25 audio's opening
  line (Scott, 2026-12-17: "We'll call her Lisa. That's easier for me to
  remember"; Lessac is the name of the recordings she was made from, not
  of a person). A setting or a path still says the model's own name.

- The two voices measure the same: five alerts made in each on
  RedwoodFalls came within 1 dB, and Piper brings every clip's peak to
  full scale. Scott, 2026-12-16, of Ryan: "It's better, but a bit louder
  than the rest of the program." So the level is a setting, `[voice]
  alert_level`, a percent from 10 to 150 that the page applies to the
  alerts' voice and its room alone; the P25 line keeps the page's level.

### A weather alert's maps, and the visit's buttons

2026-12-16. Scott: "When weather related alerts arrive, (eg 'Tornado',
'Severe Thunderstorm', 'Blizzard', etc. ) I'd like the map screen to
cycle through the pertinent maps before returning to the home page. For
times that this monitoring is not needed or obtrusive, we should add
buttons to turn it off (might already have that?), and one to ignore a
current warning (returns to home screen and may be asked to ignore
updates for this storm front."

- Which maps: the words of the alert's title, the first rule that fits
  (`WX_RULES` in `app.js`). Winter (blizzard, winter storm, ice, snow,
  freezing): radar with the snow and ice, wind, temperature. Cold or
  heat (wind chill, freeze, frost): temperature, wind. Tropical: radar,
  clouds, wind. Storm (tornado, thunderstorm, flood, squall): radar,
  clouds. Wind (high wind, gale, red flag): wind, radar. Fog, surf and
  the rest have no maps and are shown as before. The rules are a first
  guess to be corrected by use.
- The visit shows each map in turn over the alert's place, at least 10 s
  each from when the alert sounds, so a visit is as long as its maps
  take; the caption says the map, its place in the turn and the alert.
  The rotation is held, as for any visit, and the map's own layers come
  back after. Clouds, temperature and wind are the Dark map's, on a unit
  with them; otherwise the radar alone.
- A weather alert with maps is visited even when its place is already
  on the map: the storm overhead is the one the maps matter most for.
  Other alerts are still visited only off the map.
- The bar at the foot of the map, while an alert is shown: its title and
  place, Ignore, Monitor off. The Monitor switch was already under the
  Map button; the bar puts it one touch away when a visit is in the way.
  A touch on the bar is not the touch that ends a visit where it is.
- Ignore goes on to the next alert waiting, or home. After a weather
  alert the bar asks, for 30 s, whether to ignore the storm's updates.
  The NWS sends a storm's news as new alerts, so a storm here is a kind
  of weather (the rule) and where it has been: an alert of that kind
  that shares a county, or lies within 250 km of one of its alerts, is
  the same storm, and adds its own counties and place, so it is followed
  as it moves. Such an alert gets no visit, tone or voice, and stays in
  the list and on the map. It ends 12 h after the storm's last alert, or
  by Stop under the Map button, where each ignored storm is said with
  its hour: nothing is ignored out of sight. Kept by each display, in
  its browser, like the Monitor switch.
- Found by the test: an alert arriving in the 0.8 s the map takes to fly
  back from a visit was judged against the ground the flight was
  crossing, and its visit then went "back" to there. It is judged
  against, and goes back to, the view the map was returning to.

### Sequenced with the P25 audio

2026-12-10. Scott: "we need to sequence alerts that arrive when a
transmission is happening from OP25. As it is, the system plays both
simultaneously." The tone had waited only for the call on the line, and
only up to 30 s: a call that began in the gap after it, or the reply to
the call it waited for, ran under the voice, and a long exchange ran past
the 30 s.

- A display hears OP25's stream some 16 s behind its live edge, and each
  call's title reaches it that far ahead of the sound (the now-playing
  line's queue). So the alert's sound, the tone and the voice, waits
  until no call is playing, none ended in the last second, and none is
  due before the sound would be over. Its length is known once the voice
  is made, which it waits for first, up to 5 s: the tone and the voice's
  start a second after it, the clip, and its room's 1.4 s, with 1.5 s to
  spare. An idle title, or an encrypted call's "secure communications",
  is no sound and holds nothing.
- The visit stays on the map while its sound waits, the line under the
  map panel's Monitor switch saying why, and its 20 s run from the sound,
  so waiting does not use them up. A visit ended while its sound waits (a
  touch) makes none.
- Traffic without a gap for two minutes: the alert sounds anyway, and
  the line says so. A call playing while the alert sounds, that one or a
  call no display could see coming (one hearing the stream with almost no
  lag), is turned down to 0.3 under it and back up after.
- Each display sequences its own: it is keyed on what that display is
  playing, as the station's ducking is. A display with the P25 audio off
  has nothing to wait for.
- That is the stream. Playing from Switchboard (below), a display holds
  the calls for the alert instead: the alert waits only for the call
  already playing, and nothing waits two minutes.

On the demo on the dev box (a 40 s window each, 1920 by 1080), the
browser took 1 to 3% with the switch off and the same with it on and
nothing arriving; visits back to back, a severe alert every 5 seconds,
took 7.8% while the map loaded tiles it had not seen and 2.4% once it had.

### The P25 audio from Switchboard

2026-12-10. Scott: "When an alert is playing, we need to hold (cue) OP25
transmissions." Through the stream a display could not: it heard each
call 16 s after the unit sent it, so a call it might hold had left long
before, and one display holding the stream would hold it for every
listener. Switchboard (the suite's traffic relay, beside OP25 on its Pi)
files every call as it ends, numbered and described, with its audio. With
`sources.op25.switchboard` set, a display's P25 audio switch plays from
it instead of the stream, and so decides for itself what plays when.

- The unit relays the feed, each call's audio and each agency's spoken
  name (`/api/p25/feed`, `/api/p25/clip/...`, `/api/p25/name/...`), so
  the page talks only to its own unit, as HallPass's wall does. A
  display waits up to 8 s on the feed for the next call, short enough
  that a restart's drain is not held long by one.
- The page fetches and decodes each call as it arrives and plays them
  one after another through its own Web Audio, as Switchboard's house
  player plays them into the stream: the unit's gap when the talkgroup
  changes (set on the listening page), less the quiet already passed,
  cut to 0.3 s while more than three calls wait; the agency's spoken name
  first when this display has not played that agency for its two minutes
  (op25_names.py's rule, kept by each display for what it has played). A
  call plays as soon as it has ended and been described, about half a
  second; there is no lag behind the air but the call's own length, and
  the now-playing line shows the call that is playing, not an estimate.
- While the calls are on, the page keeps its sound awake between them
  with a steady level about 78 dB below full scale, which nobody hears.
  Without it the browser closed its output a few seconds after each
  call, the unit's HDMI output slept 5 s later, and a call after a quiet
  spell lost its first word to the waking (2026-12-12, on the OP25 Pi).
  Silence would not do: a browser counts it as nothing playing.
- An alert that is ready (its voice made) while a call plays waits only
  for that call and a second; the calls that end meanwhile wait for the
  alert, and start a second after its sound. None is lost. A call that
  waited more than 30 s says how long in the now-playing line.
- Switched on, the calls already over are not news. A Switchboard that
  restarts numbers its calls from 1 again: the display asks for all it
  holds and plays what ended after the newest it had. One that stops
  answering is said in the now-playing line, "Not reaching the calls",
  with the reason, and in the unit's log once; the display keeps asking.
  A call that can no longer be fetched (older than Switchboard keeps) is
  skipped and said.
- The station is turned down while a call plays or waits to, and under
  the opening line.
- `?p25=stream` plays the stream instead, where one is set: for a
  display somewhere the unit's relay is not wanted, or to compare.

#### A conversation at a time

2026-12-11, stage 2 of `P25-SEQUENCING-PLAN.md`. Scott: "when multiple
conversations happen at one time, it would be nicer if the conversation
pieces were played together ... rather than clipping the displaced audio,
recording it and playing it between conversations." On 2026-12-10, 250 of
883 conversations of two calls or more had another talk group's call
played in their middle, and a long call played after a shorter one that
started later, since calls played in the order they ended.

- A talk group's calls within 10 s of each other on the air clock (one
  call's end to the next one's start) are one conversation. On 12-10, 72%
  of the gaps between a talk group's calls were under 10 s.
- While one plays, its talk group's next call goes ahead of the calls
  of other talk groups waiting. When nothing of it is waiting, the player
  waits for it until the talk group has been quiet 10 s since its last
  call ended, then plays what waited: the talk group whose oldest call
  started first, its calls oldest first.
- Nothing is dropped. A call passed over for 5 s or more says "held" and
  how long in the now-playing line.
- A call that has waited 90 s plays at the end of the call playing,
  however long the conversation runs. A call with no talk group belongs
  to no conversation and is never held. An alert still waits only for
  the call playing, not for the conversation.
- The rules are one function, `feedNext`, so that they can be replayed.
  `tools/replay_sequence.py` plays a day's index.json through it in
  headless Chromium, the way it ended against stage 2. On 12-10: 250
  broken conversations become 53. The 95th percentile behind the air goes
  from 13.0 s to 19.4 s, and the most from 51.4 s to 62.4 s. The player is
  quiet 28 minutes of the day with a call waiting, holding for a reply.
  The plan has the table, and the busy-day replays that stage 2 does not
  answer.
- A reply still being said holds the conversation open. A call reaches a
  display only when it ends, so a reply that began at once and ran longer
  than about 9 s was not there when the 10 s ran out, and another talk
  group's call played in the middle: 25 of the 37 conversations broken on
  the afternoon of 12-11. So while a conversation is open and another
  call waits, the page asks its own unit every second which talk groups
  are on the air (`/api/p25/air`, from the OP25 monitor's last poll, in
  memory; OP25 is not asked for it), and holds while the conversation's
  talk group is, when that call began within 10 s of the last one's end,
  up to the 90 s limit. An answer more than 3 s old says nothing. The
  afternoon replayed: 20 broken instead of 37, 12 of them Fire or EMS
  cutting in on purpose; the 95th percentile behind the air 21.5 s
  against 17.9 s.
- Each display does this for itself, as it does the alerts. The stream
  and Switchboard's house player play as they did.

#### The play log

Scott, 2026-12-11: "add the play log so we can measure it live." The
replays say what the rules would do with a day's calls; the play log says
what a display did.

- Each display playing Switchboard's calls tells its own unit every call
  it played: when the sound started, by the unit's clock, and why
  `feedNext` chose it (`emergency`, `asked`, `overdue`, `conversation`,
  `loose`, `ahead` for a higher rank cutting in on a held conversation,
  or `next`), and each call it saved instead of playing, or could not
  play. They go a batch at a time, every 10 s or 40 calls, to
  `/api/p25/played`; a unit that cannot take them is asked again, and the
  display keeps the last 400 meanwhile. A unit that keeps no log answers
  404 once and is sent nothing more.
- The unit keeps them in `state/p25-played/YYYY-MM-DD.jsonl`, a line a
  call, by the day it played, for 30 days. Each display names itself
  with a short random name kept in its browser, so two displays on one
  unit are measured apart. Nothing leaves the unit.
- `/api/p25/played` lists the days; `?day=YYYY-MM-DD` measures one as
  the replay does (`sitrep/playlog.py`): played, saved, failed; behind
  the air, median, 95th percentile and most; the reasons; and the
  conversations, how many broken and by which reason the call that broke
  in was chosen. `&calls=1` adds the calls themselves, and each hour's
  figures and the list of breaks come with the measure.
- The Play log page (`playlog.html`, the header's link on every display
  but the kiosk, which would have no way back) draws a day. Across the
  top, a column for each hour: its conversations of two calls or more,
  kept whole in a plain gray and broken stacked above in the color of
  what broke them (a higher tier cutting in, the hold running out, or
  the rest), with the broken count printed over the column, since on a
  good day those slivers are thin; and under it, on its own axis, the
  95th percentile behind the air. Below, the hour touched, a lane for
  each talk group, the busiest first: each call a thin bar where it was
  on the air and a thick one where it played, joined by a line whose
  lean is the delay. A broken conversation's calls take its cause's
  color and the call that broke in is ringed. The table under it is the
  same breaks in words; a row, or Next break, scrolls to one. Today's
  page asks again once a minute. The three colors were checked for
  color blindness against both themes' surfaces; in the light theme two
  are faint against white, so the counts and the table carry them too.

#### In order of importance

Stage 3 of the plan, 2026-12-11. Scott, imagining "a school bus accident
with multiple vehicles and injuries involved on icy, wintery roads", asked
whether OP25's data gives priorities.

- A call with OP25's emergency flag (Switchboard's feed carries it, from
  OP25's status while the call was on the air) plays next, after the call
  playing now, ahead of the open conversation's reply. Its talk group's
  becomes the open conversation.
- After that, the operator's order: `[sources.op25] tiers`, groups of
  words, matched as OP25's Smart Colors are: the first group with a word
  in the talk group's name, case ignored, ranks first, and talk groups in
  no group come after. When a conversation closes, the best-ranked
  waiting talk group goes next, oldest first within a rank. Unset, every
  talk group ranks the same and the order is stage 2's.
- The floor is not held for a lower rank's reply while a higher rank's
  call waits; a reply in the same rank or higher is still waited for.
- A call waiting 90 s plays first, whatever its rank, so a low rank is
  never starved.
- The system's own priority level, which Switchboard's feed also carries,
  is not used. Every call on ARMER logged with it by 03:00 on 2026-12-11
  read 4 (78 calls; one read 0 and one nothing, before those were logged
  as not known). It would rank nothing.
- What it costs, replayed on 12-10 with Fire and EMS first and law
  second: Fire and EMS's 95th percentile behind the air 12.0 s, law's
  18.5 s, the rest's 22.9 s, against about 13 s for all as each ended.
  Broken conversations 82, against 53 with no tiers. The plan has the
  table.

#### Busy days

Stage 4, 2026-12-11. The bus crash again: on a bad day the traffic that
matters is several agencies at once, well above their usual, and the
display should know that without being told.

- The usual: each talk group's calls per 10 minutes for each hour of the
  day, averaged over the last 30 full days of OP25's recordings
  (`sitrep/busy.py`). op25_meta writes an index.json a day in the folder
  OP25's Pi serves; `[sources.op25] history` points at it. Only the counts
  are kept, in `state/p25-history.json`, so each day is fetched once, at
  the first quiet moment of the next day (no call for 2 minutes). A day
  with under a quarter of the median's calls (a receiver down) is left
  out, and with fewer than 3 days nothing is called busy, and the log
  says so. Hour of the week, as the plan first had it, waits for weeks of
  recordings: there were four days on 2026-12-11.
- The calls now: Switchboard's feed, asked once a minute. On 2026-12-11
  its records and the day's index.json held the same calls, 23 and 23
  over the half hour Switchboard keeps.
- Busy: a talk group with at least `busy_calls` (12) calls in the last 10
  minutes and `busy_ratio` (3) times its usual. An incident: two or more
  busy together for 10 minutes; over when fewer than two have been busy
  for 5. The plan's first reading, two busy in any 10-minute window,
  came 14 to 28 times a day on 2026-12-08 to 12-10, ordinary busy
  spells; this one, 0 to 6 (12-09 08:07, North EMS, the Pine River
  Backus school buses, the sheriff and Common 6, for one).
- The list names it ("County Fire Main and North EMS Dispatch busy
  together since 08:03"), with the calls against the usual and the days
  that is from, and for half an hour after it is over says when it ran.
- Each answer of the feed to a display carries the incident's talk
  groups. While it lasts they rank above every tier, and a call in the
  last rank, outside it, is deferred: it waits behind every other call,
  past the 90 s limit too, and plays when nothing else waits. With no
  tiers there is no routine rank and nothing is deferred.
- A display never falls more than 10 minutes behind the air. A call that
  has waited that long, other than an emergency, is not played live but
  saved, and a line under the now-playing line says how many; touched,
  it lists them, newest first, and a call touched plays next. Switchboard
  keeps a call's audio 30 minutes, so the list lets a call go then; the
  recordings stay on the OP25 Pi.
- What it does, replayed (`tools/replay_sequence.py --history`): on 12-09
  and 12-10 it changes little, one incident between them. Laid over
  itself, 12-10's 07:50 to 09:10 is more audio than time: three times,
  every call falls minutes behind however they are ordered; four times,
  the median call is 7 minutes behind and 229 of 1,508 are saved. The
  emergency flag on one Fire call played it 2 to 8 s after it ended,
  against 160 to 300 s. The plan has the numbers.

### The scanner page, on a port of its own

2026-12-12. Scott: "It would also be nice if there were a port users
could use to view and/or hear the feed. If they can do both at one,
that's most ideal, but, work arounds may be required." He chose a port
of its own over a page on the display's port, and over pointing
listeners at the Icecast stream (sound only, 16 s behind).

- `[scanner] port`, 8096 by default, 0 for none, and only with a
  Switchboard to play from; the log says when there is no scanner port
  and why. It is a second listener in the same process
  (`server.ScannerServer`), answering from the display's server.
- It serves the scanner page and its files, and the P25 parts of the
  API: the feed and a call's audio relayed from Switchboard, the
  encrypted calls and the site, the talk groups on the air, and the
  settings the page needs (the tiers, the station's name). Everything
  else of SITREP is a 404 there: the display, the picture, the Settings
  dialog, reports, incidents, the station, the meters. So a listener's
  address reaches no more than the calls. Every POST is a 404 too: a
  listener's plays are not written to the unit's play log, which is a
  record of what the unit's own displays played.
- Watching needs nothing pressed: the site in the header and the
  now-playing line, and the calls Switchboard holds, newest first, each
  added as it ends. Hearing starts with Listen, since a browser plays
  nothing until somebody presses something; that press is the
  workaround Scott foresaw, and there is no way round it. A call in the
  list touched plays next, and with the sound off the touch is also the
  press that turns it on.
- It plays the calls as a display does, with the same code: the player
  and the now-playing line are in `static/p25.js`, which the display
  loads before `app.js` and the scanner page before `scanner.js`. What
  p25.js asks of its page (the settings, the audio context, whether an
  alert has the floor) the scanner page answers with nothing ever
  waiting: it has no alerts, no station and no map.
- Each listener holds two waits on the feed, one for the list and one for
  the player while it plays, each relayed to Switchboard; a few
  listeners are a few threads.

## Touch screens and the launcher

A display may be a 7-inch Pi touch screen at 1024 by 600, with no
keyboard and no mouse (Scott, 2026-12-09). Measured on the demo at that
size with touch emulated, the page was made for a mouse: the map panel's
switches were 13 px buttons on 20 px rows, the zoom buttons 30 px, the
bar's buttons 26 px, the source chips 22 px, and what a chip says about
its source (down, why, its receiver) was a tooltip, which a finger never
sees. A fingertip wants about 40 px.

On a coarse pointer (CSS `pointer: coarse`) the panel's rows are 40 px
with 20 px buttons, the zoom buttons 44, the bar's buttons 40 and the
chips 32, keeping their 13 px text so the bar still takes two rows, not
three; and a tap on a chip shows its tooltip under the bar for 8 s (a
radio chip still opens the Radio tab). The page's chrome does not select
as text on a long press. With a mouse nothing changes.

The map's switches fold to one button where the map is small (SaintPaul,
2026-12-12). On its 7-inch screen, with the radar and snow on, the panel
stood open over the top right of the map, faded until touched, and the
rotation's caption ran under it. Now, when the open panel would cover
more than an eighth of the map, it folds to a button that names the map
and what is on ("Map  Dark · Radar · Snow · Rotate"); a tap opens the
switches under it, and a tap on the map, on the button again, or 30
seconds untouched folds them. At first a 1280 by 720 laptop or larger
kept the panel open, faded to 30 % until a pointer was over it. Faded, it
still covered what the map showed under it (Scott, 2026-12-15), so the
switches are folded on every screen and nothing is measured. What a
switch says under itself (the radar's age, a fetch that failed) is read
with the switches open. The rotation's caption, centered on the
map, moves left between the zoom buttons and the panel wherever it would
otherwise reach under the panel (`captionPlace`).

`launch.sh` opens SITREP full screen. It starts this machine's SITREP
when nothing answers (and stops it when the window closes), or opens
another unit's with `--url`. Chromium gets a profile of its own under
~/.local/share/sitrep/browser, so the display's choices (tab, view,
switches) are its own and an open Chromium does not swallow the launch;
touch events on, no swipe back, no pinch zoom of the whole page (Leaflet's
pinch still zooms the map), sound without a tap first, and under Wayland
the on-screen keyboard (`--enable-wayland-ime`, text-input v3, which
squeekboard speaks). It adds kiosk=1 to the address, and with it the page
shows an Exit button, which closes the window (a window the browser
opened from the command line, with one page in its history, may close
itself) after shutting SITREP down (below), blocks the long-press menu, and leaves out the links to a
source's own page and a news story: in a kiosk each would open a
full-screen window with no Exit and no keyboard to leave by.

Exit shuts the program down, not only its window (Scott, 2026-12-19:
"the EXIT button should shut down the program and all background
monitoring and services, not just close the webpage"). Until then a
SITREP run as a service went on fetching behind a dark screen, and SongBird
with it. Now the page, told by `/api/settings` that it is the unit's own
screen (`at_unit`, the same test a calibration is answered by), asks
once and POSTs `/api/exit`. The server answers, stops serving, and
`sitrep.py` ends as at any stop (requests finished, sources and the
update check stopped, the station's buffer cleared), then stops this
unit's SongBird when SITREP uses it (`[listen]` or `[sources.songbird]` at a
loopback address, or "auto" with `[songbird] from = "unit"`), whoever
started it: the unit `[listen] service` names, else `songbird.service`,
which `songbird.py --install` writes; one that is not running is passed
over. It then returns 0. SaintPaul is why the name is not taken from
`[listen] service` alone: its SongBird is a service of its own, running
all the time for the NOAA watch, and SITREP there names no service. Its own
unit says `Restart=on-failure`, so a clean end leaves it stopped until
it is opened again or the unit boots; a unit typed by hand with
`Restart=always` would bring it straight back. What it stopped is
written to `state/stopped-at-exit.json`, and the next start reads that,
starts those units again and removes it: Exit switches the unit's
monitoring off, and opening SITREP switches it back on, the NOAA watch
included. SITREP stops only
what it runs on this unit. OP25, Switchboard and a SongBird on another
machine are other units' work, and are left alone.

From any other screen `/api/exit` is refused (403) and Exit closes that
window only, so nobody on the network can switch a unit's monitoring
off. The question is asked because one stray touch on a kiosk would
otherwise silence the weather watch (`tests/test_exit.py`,
`tests/test_touch.py`).

The browser's own pages are kept off the display (2026-12-12). After the
OP25 Pi's nightly upgrades its kiosk showed one of Chromium's own
information and sign-in pages over SITREP, and it took a reboot to clear:
nobody at a kiosk can dismiss one. That kiosk ran from a script of its
own, on the desktop's browser profile, without `--no-first-run`.
`launch.sh` adds to its own profile and `--no-first-run`: `--disable-sync`,
`--disable-search-engine-choice-screen`, no update check, and the
features behind "what's new", the privacy notice and the sign-in bubble
off (a feature a given Chromium does not know is ignored). And `--wait`,
for a screen opened at login on a unit where SITREP is a service: it
waits up to 3 minutes for SITREP to answer and never starts one, where
the plain launch would start its own and race the service for the port.
The Pi's kiosk now opens through it.

Two things found on the dev box (Xubuntu, Chromium 159 from a snap),
2026-12-16. A snap may not touch a hidden folder of the home folder, so
that Chromium could not use ~/.local/share/sitrep/browser and stopped at
"cannot read and write to its data directory"; for a browser found under
`snap/bin`, or Ubuntu's `chromium-browser` script that runs one, the
profile is ~/snap/chromium/common/sitrep-browser instead. And
`--disable-session-crashed-bubble` is no longer in Chromium: the
"Restore pages?" bubble after a power cut is now turned off with
`--hide-crash-restore-bubble`, and `launch.sh` passes both.

Stopping (2026-12-16). `systemctl --user stop sitrep`, `launch.sh` when
its window closes, and a plain kill all send SIGTERM, which by itself
ends Python at once: nothing `sitrep.py` does on the way out ran (the
requests being answered allowed to finish, the sources stopped, the
station's buffer cleared). `sitrep.py` now takes SIGTERM as it takes
Ctrl-C, from the moment it serves, and exits 0. A second SIGTERM ends it
at once, in case the first is slow to take (`tests/test_stop.py`).

`--install` writes a menu entry, the icon at six sizes, and a desktop
shortcut that is a link to the entry (ELMER's way: the file manager opens
it without asking whether to run a program). The icon is a radar scope
in the display's colors, the rings round the station, a sweep in the
snow line's blue, and an amber and a red-orange arrival; it is also the
page's own icon. `tools/make_icon.py` draws it, with Pillow, which SITREP
itself does not need.

### Back by itself after a reboot

Found on SaintPaul, 2026-12-12, setting up a unit from nothing: after a
reboot SongBird came back by itself (`songbird.py --install`), but SITREP had
been started by hand and the screen opened by hand, so the touch screen
showed the desktop. The OP25 Pi comes back because someone typed a
system unit and an autostart entry for it. Scott: SITREP full screen at
login, as the OP25 Pi does, from a user service. A guided setup should be
able to do this for an operator in two commands, with no file edited and
no root.

`sitrep.py --install` writes `~/.config/systemd/user/sitrep.service`, the
same shape as SongBird's: the Python that ran it, `sitrep.py` where it is,
the `--config` and `--port` given, `Restart=on-failure`. A user unit, not
a system one: no root, and `[listen] service` already drives SongBird's
unit with `systemctl --user`. It names no dependency on SongBird, because
SITREP copes with a SongBird that is not up yet and a unit with no radio
must start all the same. It enables and starts the unit, waits for
`/api/settings` to answer, and ends with the sentence SongBird's ends with:
whether it starts at boot (lightdm's autologin user, or linger), and the
one `loginctl enable-linger` command when it would only start at login.
It never runs sudo. A unit already there that differs is kept as
`.bak-<time>`; a SITREP already serving the port, started by hand or by a
system unit like the OP25 Pi's, is named and left running. On Windows it
says to copy the Start Menu shortcut into the Startup folder.

`launch.sh --autostart` writes `~/.config/autostart/sitrep-kiosk.desktop`,
which the desktop (labwc and LXDE on a Pi, and GNOME, KDE and XFCE alike)
runs at login: `launch.sh --wait`, with the `--url` and `--windowed`
given. The same entry the OP25 Pi has, written by the program. An entry
already there that differs is moved to `.bak-<time>`, a name that no
longer ends in `.desktop`, so the desktop does not run both.
`--no-autostart` removes the entry only if it runs `launch.sh`. Both
entries `launch.sh` writes now quote the address and double its `%`: an
address carrying a view (`?tier=regional&radar=on`) holds characters a
desktop entry's Exec line reserves, and `--install` used to write it
bare. An address holding `"`, `` ` ``, `$` or `\` is refused.

## Windows: SITREP.exe, the installer and the portable zip

Scott, 2026-12-12: "We should build a launch icon to deploy with the
program, and probably an .exe file for Windows installers." SITREP needs
only Python's standard library, so on Windows the whole of it is Python
and a way to double-click. The pieces are ELMER's, which ships the same
way on Windows:

- `sitrep.cmd` starts SITREP from its own folder with the bundled Python
  (`python\`, in the portable zip), else the py launcher, else `python`,
  and keeps the console open on an error so the message can be read.
- `SITREP.exe` carries SITREP's icon, which a .cmd cannot, and only starts
  sitrep.cmd beside it (`tools/launcher/SITREP.cs`). `install.ps1` builds
  it with the C# compiler that ships with the .NET Framework on every
  Windows, so the source is in the repository and the .exe never is.
- `install.ps1` finds Python 3.11 or newer and offers it through winget,
  builds SITREP.exe, and offers shortcuts on the Start Menu and the desktop;
  `-Remove` takes them away. No virtual environment: there is nothing for
  pip to install.
- `tools/build_windows_zip.py` makes the portable zip: the program as
  committed (no sitrep.toml, no state, no tests), python.org's embeddable
  Python with its `._pth` told to look in SITREP's folder, sitrep.cmd and
  install.ps1. It runs on Linux too, so a zip can be made here; it fetches
  the embeddable Python once from python.org into ~/.cache/sitrep-build/,
  on the machine that builds, never on a unit.

No .exe is downloaded. An unsigned .exe from the internet meets Windows'
"unrecognized app" screen, whose way past is hidden on purpose, in front of
exactly the person a launcher is for; one compiled on the machine is that
machine's own, and the embeddable Python is signed by the Python Software
Foundation.

`--open` opens the display in the machine's browser once SITREP serves (on
a thread, so a slow browser never holds the server, and a missing one is a
line in the log). Started again while one runs on the port, it opens that
one and exits, so a second double-click is not "address in use". Saving in
Settings starts SITREP again: on Linux with `os.execv`, the same process;
Windows has no exec, and `os.execv` there starts a new process and ends the
old one, which sitrep.cmd's console takes for SITREP stopping, so on
Windows the old one starts the new and waits for it. The restart leaves
`--open` out, so the browser showing the page does not get a second one.

Tried under Wine on the dev box (2026-12-12), with the zip's own Windows
Python 3.12: the demo served its page, its events and the clouds, and a real
start saved a setting from `/api/config` and came back with it in 2 s, the
first process still waiting. What Wine cannot show is the C# compiler, the
shortcuts and the Firewall's question, which want a real Windows. The
kiosk (`launch.sh`) stays Linux's; OP25, SongBird and GhostNet stay on their
Pis, reached over the network as from any unit.

## The suite's installers

Scott, 2026-12-12: "embed additional installation scripts so that all the
dependencies (RAVEN, OP25, etc) are offered on each unit setting up one of
the programs from the suite. The OP25 should give the option to use
Boatbod's fork, or this one." `suite/` holds them, and is kept the same in
SITREP and DarkStar, so a unit set up for either is offered the same
companions. They are bash, for Debian, Ubuntu and Raspberry Pi OS, where
the receivers run; the Windows zip leaves them out.

- `setup.sh` says what is on the unit (~/SongBird, ~/op25 and whether it is
  Switchboard's and built) and asks what to add, or takes `--songbird` and
  `--op25 SOURCE`. `launch.sh --install` runs it at the end when there is
  a keyboard to answer, and names it when there is not.
- `install-songbird.sh` follows SongBird's README: the four packages (rtl-sdr
  too with `--rtl`), the checkout, its doctor (reported, not fatal: a
  radio not yet plugged in is normal), then `songbird.py --install` and
  `launch.sh --install`, each offered. A unit whose songbird.service is
  already there keeps it: `--install` with no options would write over
  the radio and the watch it was given (the dry run on SaintPaul,
  2026-12-12, showed it would have).
- `install-op25.sh --source boatbod` is his master and his install.sh;
  nothing of ours is added, and starting it is left to his README, since
  his configuration is the operator's own system. `--source kc9sp` is
  "this one": boatbod's at the commit in Switchboard's `boatbod.base.txt`,
  `boatbod.patch` checked and applied, Switchboard's programs copied
  beside OP25's (not its tests; the unit's own armer.json and
  dongles.json kept), and the user units with `/home/pi/` made this
  user's home. The nightly archive's system units only with `--archive`,
  since they push to Scott's private op25-archive repository. icecast2
  and ffmpeg come with it, for the stream, and pulseaudio-utils and
  libpulse0, through which Switchboard plays.

- `install-dump1090.sh` and `install-dump978.sh` (2026-12-13) put on the
  ADS-B decoders DarkStar reads, each on a dongle chosen by serial
  number and kept from starting on the first dongle while it installs;
  DarkStar's DESIGN.md holds their reasoning. setup.sh lists the dongles
  plugged in, read from sysfs, which opens none of them.

Every step is said ("+ the command") and asked first. `--yes` answers
yes and `--dry-run` runs nothing; with no keyboard and no `--yes`,
nothing is installed. Run again, a script changes nothing that is
already right: packages present are not reinstalled (dpkg -s), a clean
checkout is pulled, one with changes of its own is left alone and said.
A dry run reads what is there (packages, checkouts, changes of their
own, the services, whether op25.target is enabled and the user lingers)
and runs nothing that changes it; where Switchboard
is not on the unit yet, it says the copies it would make, and that the
suite's OP25 would wait for the password. Switchboard's programs and services are put in only where they differ
from Switchboard's, and a unit's own copy that differs is kept beside
it as `.bak-suite`; op25.target already enabled and linger already on
are said, not asked. Run dry on the OP25 Pi (2026-12-13), the unit the
suite's OP25 is taken from, it found everything in place but
`op25_dongle.py`, the hand-run layout tool: before these fixes it called
that checkout foreign, since a dry run had not read the base commit, and
a real run would have copied every service over the Pi's own.

A checkout counts as Switchboard's when it is at the base commit and
changed only in the files the patch changes, so the operator's password
in op25.liq does not make it look foreign. The build is offered when OP25
has never been built or its checkout moved, and not otherwise: with
`--yes` it would mean an hour's compile on every run.

Private repositories are read with the unit's own GitHub sign-in, as on
the OP25 Pi (gh, with `gh auth setup-git`). Before cloning, `git
ls-remote` asks whether the unit may, with git's password prompt off; if
not, the script says how to sign in and stops. The Icecast password is
never read, written or printed: the suite's OP25 is enabled only once
armer.json and op25.liq no longer hold `SET-ON-THE-UNIT`, and until then
the script says where it goes. `SUITE_GIT_BASE` and `SUITE_BOATBOD_URL`
point the scripts at other repositories; the test uses local ones, with
stand-ins for apt, dpkg, sudo, systemctl and loginctl.

## The demo's towns

Scott, 2026-12-12: "I'd like to make a random list of towns to use as
dummy placements": Pine City, MN; Sierra Vista, AZ; Montezuma, IA; St.
Cloud, MN; Austin, MN; Owatonna, MN; Lake Panasoffkee, FL; Virginia Beach,
VA; Corpus Christi, TX; Orlando, FL; North Chicago, IL; Philadelphia, PA;
and New York, NY (`demo.TOWNS`, each town's middle). The demo stands at one
of them, picked at each start, and the bar names it as the station, so the
rings, distances and tiers come out from somewhere new each time. It never
stands at the station sitrep.toml names (before, a configured station
won), so a real position cannot reach a demo's screen.

The saved day stays the same wherever it stands: the alerts, clouds and
temperature cover the country, so every town has its own Local and
Regional; the road conditions are the Midwest's alone, and the news and
the made-up radio keep their Iowa names. Des Moines is not among the
towns picked, but `--demo-town "Des Moines, IA"` names it: the tests that
count the saved day's alerts round Des Moines, and the guide's figures
(which never show a real station), stand there.

## The user's guide and its figures

2026-12-12. Scott: "a user guide to show users how to maximize the
employment of this beautiful program ... screen shots and a guide to
customizing the feeds to user preferences as well as showing the
capabilities of the unit, and ways to enhance or expand the unit's
utility." USER-GUIDE.md is for the person in front of the screen first
and the person setting a unit up second, laid out by what they want to
do rather than by the program's parts.

- Its pictures are taken by `tools/guideshots.py` from the program, not
  by hand, so they can be taken again after any change: each is a scene,
  the page at a size and left as a person would leave it, then the
  whole screen or the part explained (ELMER's way).
- Most come from the radio demo. The radar and the Settings dialog,
  which the demo leaves out, come from a real run on the dev machine
  with a throwaway sitrep.toml at the demo's position, which fetches the
  public feeds and the radar as a unit does. None comes from a working
  unit: its name is often its town, and its map, rings and all, says
  where it is.
- They are saved in 256 colors: the figures went from 5.5 MB to 2.4,
  and the two could not be told apart.
- `tests/test_guide.py` holds the guide and the tool together: every
  picture shown is there and is one the tool takes, every one the tool
  takes is shown, and every link inside the guide lands on a heading.
- A change to what the operator sees changes the guide and its figures
  in the same commit.
- An offline copy, served by the unit itself, is to come.

## Places followed, and the world's weather warnings

2026-12-17. Scott: "It would be nice if users could set some individual
places of interest to follow. A lake home or winter retreat - something
like this might actually help those with students abroad, or even just
family afar." And, asked whether warnings from abroad should wait: "let's
add global weather and alerts at this point, and then we can minimize the
data load if needed by forcing organization that permits reasonable
limits."

**A place** is a name, a position and a reach: `[[places]]` in
sitrep.toml, twelve at most, added and removed in Settings
(`sitrep/places.py`). SITREP already takes in the whole country's alerts
and the world's earthquakes and disasters and measures each from the
station; a place is a second point to measure from. Nothing new is
fetched for it, and like the station's position it never leaves the unit.

- An event with a position is near a place when any of its points is
  within the place's reach (80 km, 50 miles, when none is given). The
  snapshot gives each event `near`: the places, nearest first, each with
  how far and which way.
- Near a place is treated as the station's own country is: pinned when
  severe, or moderate and a hazard; shown whatever tab is chosen; visited
  by the Monitor; read aloud with the place named first, "For Lake cabin.
  Winter Storm Warning. Cass; Crow Wing, in Minnesota". It keeps its own
  tier and distance from the station, and wears the place's name as a
  tag, so it is never taken for the station's own.
- A place is marked on the map in its own color with its reach drawn.
- Where it is, is typed as somebody would say it. Scott, 2026-12-21: "we
  should add more ways to identify a place of interest. A town or city
  name would be commonly used by humans. Perhaps, a city and State, a zip
  code, or a park name would be useful additions?" So: a town and its
  state ("Walker, MN", "Walker, Minnesota"), a ZIP code, a park ("Itasca
  State Park"), a US county, or as the station's is, a grid square or
  latitude and longitude (`places.position`).
- No outside service is asked where a place is: that would send the
  place out. The lists ship with SITREP instead (`sitrep/gazetteer.py`,
  800 KB in `sitrep/data/`): the Census Bureau's 32,000 places and
  33,800 ZIP code areas, and 6,600 parks, the Park Service's units, the
  national forests, grasslands and wildlife refuges, and the state parks
  and recreation areas from the Geological Survey's protected areas
  database. `tools/gazetteer.py` makes them, at a desk, and says where
  each file is from. A list is read the first time a place is looked up
  in it, so a unit that adds no place never reads one.
- A town needs its state. Lyon is in France and in Mississippi, and
  "Lyon" alone would put a student's city in the wrong hemisphere without
  a word; the refusal names the state to add. A park's name is its own
  and is taken alone when the country has one of it. With a state the
  order is: the county when the word is there, a town, a park, the county
  without the word, then a town or park the name only begins
  ("Nashville, TN" is Nashville-Davidson). "Saint" and "St.", "Mount"
  and "Mt." are the same.
- Left out: city and county parks (a hundred thousand, and the town's
  name finds the same ground), townships, and post office box ZIP codes,
  which have no area. Towns abroad are not in the lists; a place abroad
  is still typed as latitude and longitude.
- A place given no name is called what was typed for where it is.

**The world's warnings** are one source, `sources/wmo.py`: the World
Meteorological Organization's Severe Weather Information Centre lists the
warnings in force from the national services that publish them, about
2,300 from some fifty services, in one 1.1 MB file. One fetch every 15
minutes, asked "changed since?".

- The file gives each warning's area in words only, in the service's
  language. The warning's own file has its outline, but the site's
  robots.txt closes the address its page reads them from, so SITREP does
  not ask for them. A warning is put at the middle of its country and
  says so.
- The limit Scott asked for is the places. Kept for the world at large:
  severe and extreme only (`min_severity`). Kept whole: the warnings of a
  country a followed place names, and of those, with `areas`, only the
  ones whose area has one of the words, a whole word ("Rhône" is not
  "Bouches-du-Rhône"). Distance is never used for these: the middle of
  France is near nothing in particular.
- The Monitor visits a world warning only when it is extreme or at a
  followed place. Found switching the source on at RedwoodFalls,
  2026-12-17: some two hundred severe warnings are in force at any hour,
  and a visit and a reading for each arrival would leave the map no rest.
- The United States' warnings in the file are left out; the Weather
  Service source has them whole, with outlines.
- A service that writes in two languages lists a warning twice; the first
  is kept.
- The voice says a world warning's severity and country, "Severe weather
  warning. In France", and not its words, which an English voice cannot
  read. The screen has them as written.
- Off until switched on, in Settings or `[sources.wmo]`. The WMO's terms
  (wmo.int/copyright) allow its material for personal, non-commercial
  use with the source named, and each warning is its national service's
  own. Whether a unit's use is that is its operator's to say.

Not done: a warning's outline on the map; official warnings by distance
abroad; a town found by name.

## Updates

Scott, 2026-12-16: "we need to embed an update utility so if someone
other than myself is using this, it knows when an update is available."
Asked what an update is and what a unit should do about one, he chose:
any commit on main that the unit does not have, and tell and offer Update
now. (The other choices offered were a published release, and telling
with the steps to follow by hand.)

What a unit runs is a commit: the one checked out, or for the Windows
zip the one in BUILD.json. `sitrep/update.py` asks GitHub for main's
newest 100 commits, 45 seconds after SITREP starts and then every
`updates.interval_hours`, and finds its own among them; the ones above
it are the update, and their first lines are the list of what changed.
That works because every commit here is written as one sentence saying
what the program now does. The list is asked for with the ETag of the
last answer, so a main that has not moved costs a few hundred bytes. A
unit not in the list asks for a compare, which tells one a long way
behind (more than 100) from one with commits of its own, and a commit
GitHub has never seen (this checkout, mid-change) claims no update.

Every display shows a button on the bar, "Update: N changes", since
whoever is looking should know; its window lists the changes. It holds no
link to GitHub: the kiosk has no way back from a page it opens. Update
now, Check again and Go back are for a display in `settings.allow_from`
only, the same displays that may change settings, because it changes the
program the unit runs. For the same reason the Settings dialog can switch
the check off and on (`updates.check`) but cannot reach `updates.repo` or
`updates.branch`: where the program comes from is a hand edit.

Update now never overwrites anything of the operator's. On a checkout it
is `git fetch` and a fast-forward, refused with the reason and the
commands to use instead when a tracked file is changed here, another
branch is checked out, or the unit has commits of its own. On the zip it
unpacks GitHub's archive of the commit over the program's files, having
copied the old ones to `state/update-previous`; `sitrep.toml`, `state/`
and `python/` are not in an archive and are skipped if one names them.
Either way the new program is first run once with `--help`, which reads
every module, and one that fails is taken back out. Then SITREP starts
again as it does after a save in Settings. Go back, offered while the
unit still runs what the update brought, returns to the commit before.
The zip's path was proved on Linux with made-up archives
(`tests/test_update.py`); it has not yet been run on a Windows unit.

The demo asks nothing and offers nothing.

## What leaves a unit

Every fetch is an HTTPS GET with the User-Agent `SITREP/<version>
(situation display)` and nothing about the station: no position, no
callsign. A fetch that asks "changed since?" also sends the ETag or date
the server gave last time, and nothing else. `sitrep/catalog.py` builds every feed's URL, `sitrep/radar.py`,
`sitrep/overlays.py`, `sitrep/snowice.py`, `sitrep/roads.py` and `sitrep/quakes.py` their own, and this
list must change in the same commit as it does.

Field operations (`sitrep/position.py`) sends nothing: it listens on the
local network for TowerWitch's packet and answers nobody.

- `earthquake.usgs.gov`: the chosen summary feed, and beside an hour or
  day feed the week's feed of magnitude 4.5 and up, every half hour, for
  the strong earthquakes the shorter feed has let go; and, only when a
  display visits or opens an earthquake, that quake's detail and the
  ShakeMap lines it names (`sitrep/quakes.py`), kept an hour
- `www.tsunami.gov/events/xml/PAAQAtom.xml` and `PHEBAtom.xml` when
  `sources.tsunami` is on: the two warning centers' latest bulletins;
  and under `www.tsunami.gov/events/`, the text of a message whose feed
  has no entry, once for each message
- `api.weather.gov/alerts/active`: the whole country, or the states named
  in `sources.nws.area` if the operator set them
- `www.nhc.noaa.gov/CurrentStorms.json` when `sources.nhc` is on: the
  Hurricane Center's list of active storms, the same file for every
  unit, every ten minutes; and under `www.nhc.noaa.gov/storm_graphics/api/`
  the five KMZ files the list names for each storm, its forecast track,
  its cone, its wind field now and forecast and its coastal watches and
  warnings, once for each advisory; under
  `www.nhc.noaa.gov/gis/peakSurge/` its peak storm surge forecast, 2 MB,
  once for each advisory while it has one; its storm surge watches
  and warnings, 70 KB, at the address the list gives, the same; and
  under `www.nhc.noaa.gov/gis/best_track/` its past track, 70 to 250 KB,
  each time the list says it was written anew, about once an advisory.
  Only an https address at
  nhc.noaa.gov is fetched, whatever the list names
- `www.metoc.navy.mil/jtwc/rss/jtwc.rss` when `sources.jtwc` is on: the
  Joint Typhoon Warning Center's feed, the same for every unit, every
  ten minutes; and under `www.metoc.navy.mil/jtwc/products/` each
  storm's data file, 10 KB, and its overlay, 450 KB, once a warning,
  and its satellite fix bulletin, under 1 KB, every half hour.
  Only an https address at metoc.navy.mil is fetched, whatever the feed
  names
- `mapservices.weather.noaa.gov/tropical/` when a storm has a potential
  storm surge flooding map and a display is zoomed in on its coast: the
  map service's list of its layers, once a day, and the picture of each
  map tile in that display's view, named by the tile's box and the
  layer. NOAA learns which coast is being looked at, not where the unit
  is
- `services.swpc.noaa.gov`: the K index and the alerts list
- `eonet.gsfc.nasa.gov`: open events for the last N days
- `www.gdacs.org/xml/rss.xml`
- `news.google.com/rss/search` when `sources.landslides` is on: one
  search, the same words from every unit (landslide or mudslide, with
  killed, dead, deaths, missing or buried, in the last three days), every
  30 minutes, and again up to twice when the answer comes back empty.
  Nothing of the station, its position or its places goes with it.
- `severeweather.wmo.int/json/wmo_all.json` when `sources.wmo` is on: the
  world's weather warnings, the one file for every country whatever
  places the unit follows, asked only whether it has changed until it
  has. No place followed, and no country, goes with it.
- `volcanoes.usgs.gov/hans-public/api/volcano/getCapElevated`
- `volcano.si.edu/news/WeeklyVolcanoRSS.xml`
- `rss.buzzsprout.com/868255.rss` when `sources.s2_wire` is on: S2's The Wire,
  asked only whether it has changed until it has
- `raw.githubusercontent.com`, S2's GhostMaps Common Intelligence Picture
  (the 30-day KMZ), when `sources.s2_cip` is on, the same way
- `api.github.com`, GhostMaps' list of files, and `raw.githubusercontent.com`,
  each map in it that has changed, when `sources.s2_maps` is on: the list
  every six hours by default, asked only whether it has changed
- each `[[feeds]]` URL the operator lists, in sitrep.toml or the Settings
  dialog
- `api.github.com/repos/<updates.repo>/commits`, main's newest commits,
  every six hours by default and asked only whether it has changed, unless
  `updates.check` is off; and `.../compare/<this unit's commit>...main`
  when this unit's commit is not among them. On Update now, pressed at a
  display that may change settings: `git fetch` from the checkout's own
  origin, or `github.com/<updates.repo>/archive/<commit>.zip` for the
  Windows zip (`sitrep/update.py`). The commit this unit runs, which is
  public, is all these say of it
- GHOST's `/api/js8/heard`, when `sources.ghost` is on: a neighbor on this
  network (127.0.0.1 by default), never the internet
- SongBird's `/api/alerts`, when `sources.songbird` is on: a neighbor on this
  network, by default the SongBird heard greeting on it (below), never the
  internet. The alerts in it came over the air from NOAA Weather Radio
- SongBird's `/api/audio`, one stream held open for as long as `[listen]` is
  on: the station, recorded into the buffer every display plays from. A
  neighbor on this network, never the internet
- SongBird's `/api/listen` at most every 5 s, for the station's RDS name and
  RadioText, and its `/api/memories` at most once a minute, for the SongBird
  window, only while a display shows it, to the SongBird `[listen]` names. A
  neighbor on this network, never the internet
- SongBird's `/api/scope`, and GHOST's `/api/js8/heard` when `sources.ghost`
  is on too, for the receiver meter (`sitrep/receiver.py` builds these),
  when `sources.songbird.meter` is on and only while a display shows it:
  SongBird at most every 1.5 s and GHOST once a JS8 cycle, however many
  displays ask. Neighbors on this network, never the internet
- OP25's web terminal, when `sources.op25` is on: a POST of OP25's own
  `update` command every few seconds, to a neighbor on this network
- Switchboard, `sources.op25.switchboard`, a neighbor on this network
  (127.0.0.1 on the OP25 Pi), never the internet: its feed of calls, each
  call's audio and an agency's spoken name, asked on behalf of a display
  whose P25 audio is on, or of a scanner page open on `[scanner] port`,
  and its `/api/status` when a display's audio comes on, for the opening
  line; and, when `sources.op25.history` is set, its feed once a minute
  for the busy-day watch
- OP25's recordings folder, `sources.op25.history`, a neighbor on this
  network (127.0.0.1 on the OP25 Pi), never the internet: its `days.json`
  once a day, at the first quiet moment, and the `index.json` of each day
  of the last 30 not yet counted
- OP25's audio stream, `sources.op25.stream_url`, and that server's
  `/status-json.xsl` once a second for the playing call's title, fetched
  by a display's browser while its P25 audio switch is on, never by the
  unit: a neighbor
  on this network
- map tiles from the configured tile server, which sees the map area being
  viewed, only while a display has Street chosen (the dark map is drawn
  from files on the unit)
- weather radar, only while a display has it switched on (`sitrep/radar.py`
  builds these URLs): `nowcoast.noaa.gov`, a region's capabilities and its
  whole picture, never the station's position; and
  `api.rainviewer.com/public/weather-maps.json` with the tiles from
  `tilecache.rainviewer.com`, which see the area being viewed; and for the
  lower 48 `opengeo.ncep.noaa.gov`, MRMS's precipitation type: its
  capabilities and the whole lower 48's picture, with each new nowCOAST
  picture, never the station's position
- clouds, temperature and wind, only while a display shows one, switched
  on or in its turn (`sitrep/overlays.py` builds these URLs): for the
  clouds `nowcoast.noaa.gov`, the GOES infrared layer's capabilities at
  most every 5 minutes and its picture of the whole box when there is a
  newer one; for the temperature `mapservices.weather.noaa.gov`, the
  forecast's list of hours at most every 30 minutes and the whole box's
  picture for the hour nearest now when that changes, and
  `geo.weather.gc.ca`, Environment Canada's temperature grid over the
  box for that hour when it changes; for the wind `geo.weather.gc.ca`,
  its speed and direction grids over the box for the hour nearest now
  when that changes. The same requests for everyone, and nothing about
  the station
- snow and ice, only while a display has it switched on
  (`sitrep/snowice.py` builds these URLs): `noaadata.apps.nsidc.org`, the
  year's listing of the National Ice Center's IMS 24 km files at most once
  an hour, and the newest day's file when it is new. The same file for
  everyone, and nothing about the station
- road conditions, only while a display shows the Street map, or rotates
  with `rotation.roads` on, with `map.roads` on (`sitrep/roads.py` builds
  these URLs):
  `services.arcgis.com`, Iowa DOT's two winter road condition layers,
  every segment of each (where 1=1, in pages of 2,000), at most every 10
  minutes. The same request for everyone, and nothing about the station

SITREP also listens on udp/12348 for the greetings SongBirds broadcast to
the suite's room (`sitrep/songbirds.py`), to find a SongBird on this network.
Listening sends nothing.

The installers in `suite/` are not SITREP: they run only when the
operator runs them, and fetch with git from `github.com` (boatbod's OP25,
and SongBird and Switchboard with the unit's own GitHub sign-in) and
packages through apt. Each says the command before it runs it.

A fetch that fails ends in the last good picture, a "stale" or "down" chip
on the bar, and a line in the log.

Every request offers gzip, which makes a big feed about a quarter of the
size. KARE 11's server, on 2026-12-09, never answered an HTTP/1.1
request that offered it, from the Pi or the dev box, and answered one
without it in 0.3 s. So a request that times out while offering gzip is
tried once more without it (`sitrep/fetch.py`). A host that then answers
is asked that way from then on, without waiting out another timeout, and
the log says so once. A server that is simply down costs two timeouts
instead of one, on a background thread.

## Planned: transmitting reports (auto-report)

Not built. Written down first because it changes SITREP from a listener
into a station that transmits.

GhostNet is S2 Underground's HF communications plan, built mostly on
JS8Call. GHOST (KC9SP's GhostNet program) already holds the JS8Call
client: it reads the station, tunes, lists what was heard on the plan's
groups, and sends through `POST /api/js8/send`. SITREP asks GHOST and never
talks to JS8Call itself, so there is one client to keep right.

Receiving is built (`sitrep/sources/ghost.py`): what GHOST has heard on
@GHOSTNET, @GSTFLASH and the @GN regional groups becomes events, FLASH
traffic extreme, check-ins info, each placed at the sender's grid square
when JS8Call has heard one. The same words heard from several stations
within six hours (the relay's window too) are one event: the first
station heard is the origin, it keeps its time, place and id, and the
others are listed as relaying it, so a FLASH relayed across a region is
one line in the list, not one per relay. The group is part of the words:
the same text to @GSTFLASH and to @GHOSTNET is two messages. A relay that
changes the words (a prefix, a correction) is not folded yet; that waits
on how relays are marked (relay question 1 below). Next, a GhostNet
message that matches an event from a public feed should be shown as
confirming it.

### Receive-only

A unit that only listens is the common case: an SDR dongle and JS8Call
decoding GhostNet in the background, run by anyone who may lawfully
listen, or a station whose one HF radio is busy elsewhere. Receive-only
(`station.receive_only`, and `--receive-only` on the command line) is a
hard switch above everything that could transmit: the page shows no
Report button and no emergency switch and puts RX ONLY on the bar; the
server refuses every send and emergency request, saying why, whatever
`report.enabled` says; the relay cannot be armed. It is the default, so a
new install listens until someone decides otherwise. The demo turns it
off so the Report dialog can be tried against a stand-in GHOST, unless
`--receive-only` is given.

GHOST has its own send button, outside SITREP; a receive-only switch for
GHOST belongs in GHOST.

### Sending

Sending is built (`sitrep/report.py`), and every report is a person
pressing Send:

- Off until `station.receive_only` is false and `report.enabled` is
  true. Only displays listed in `report.allow_from`
  (this machine by default) see the Report button or may transmit: a wall
  display or a visitor's phone cannot key the station. A POST must be
  JSON from SITREP's own page, so another site open in the operator's
  browser cannot either.
- The dialog shows the exact line that goes out, the group in front,
  upper case, cut to what JS8 carries, with its length in JS8 frames.
  SITREP suggests the text from the event (what, where, which source) and
  never adds the station's position.
- Groups come from `report.groups` (@GHOSTNET, and the station's @GN
  region). @GSTFLASH is always offered, never a standing group, and needs
  its own confirmation each time.
- Outside an emergency: each event once, only at or above
  `report.min_severity`, at most `report.max_per_hour`, at most
  `report.max_chars`.
- Every send, refusal and emergency switch goes to the log and to
  `state/reports.jsonl` with its full text.

### Emergency operation

47 CFR 97.403: no provision of Part 97 prevents an amateur station from
using any means of radio communication at its disposal for essential
communication about the immediate safety of human life or protection of
property when normal communication systems are not available; 97.405 says
the same for a station in distress. The FCC has generally treated a
genuine emergency call for help as allowed from anyone, licensed or not.
SITREP checks no license and never will; JS8Call sends whatever callsign
it is set to.

The switch is SITREP's own form of that: it lifts SITREP's limits (once
per event, the severity floor, the hourly cap) for
`report.emergency_minutes`, then turns itself off. Every display shows a
banner while it is on. It does not, today, make anything automatic. Only
a person can establish what 97.403 requires (life or property at
immediate risk, normal communications down), so any automation has to be
something a person arms, not something SITREP decides.

### Armed FLASH relay: stubbed, watching only

The plan says any station hearing @GSTFLASH relays it at once by any
means. The proposal: while emergency operation is on and the operator has
also armed the relay, SITREP re-sends FLASH traffic heard through GHOST.

Today `sitrep/relay.py` is a stub in the place the relay will go. The
GhostNet source hands it every fetch; it applies the rules below and keeps
a dry run of what it would have sent, shown in the report dialog and
logged as "WOULD RELAY". `arm()` refuses, and the module imports nothing
that can send (a test checks both). The page shows the Arm checkbox,
disabled. The point of the dry run is to answer the questions below from
what this station really hears before anything transmits on its own.

Rules the stub applies now:

- Only @GSTFLASH lines from the GhostNet source.
- Never this station's own callsign, and never a line this station sent.
- The same words (compared upper case, spaces squeezed, sender removed)
  are relayed once in six hours, whoever sent them: a second hearing is
  a repeat, or another station's relay.

Questions to settle before it is built:

1. **Loops.** Every station running this relays every other's relay. The
   once-per-six-hours rule stops this station repeating itself, but not
   a ring of stations that each hear the line first from a different
   neighbor. Mark a relay in the text (JS8Call's own `CALL>` relay form,
   or a hop count), and refuse beyond a set number of hops?
2. **Is a line complete?** Band activity can show a message still
   arriving. The stub assumes JS8Call ends a complete message with ♢; to
   confirm against JS8Call, and to decide whether to wait for it.
3. **Authenticity.** Anyone can type @GSTFLASH. An automatic relay
   amplifies a false or hostile message as readily as a true one. Require
   the sender to be on a list the operator trusts? Relay only from
   stations heard before the emergency began? Or accept the risk, as the
   plan does for a person relaying by ear?
4. **Changed text.** Relay the words exactly, or prefix the origin
   ("VE3XYZ> BRIDGE OUT")? Exact keeps the meaning; a prefix costs a
   frame and tells listeners where it began.
5. **Rate.** Even under emergency, a cap on relays per hour, so a flood of
   FLASH (or one stuck transmitter) cannot hold the frequency.
6. **Arming.** A second deliberate step after the emergency switch, on
   this machine only, with its own timer no longer than the emergency's,
   and a banner on every display naming it.
7. **Control operator and identification.** JS8Call identifies with its
   configured callsign on every transmission. Under 97.403 that may be
   any operator at hand; the relay should log who armed it.
8. **Feed events.** Whether automatic reporting of public-feed events
   (a Local extreme NWS warning, say) belongs under emergency operation
   at all, or stays a person's press.

## Not decided

- Movements (aircraft from DarkStar, AIS ships, ham spots): DarkStar's
  `/api/traffic` is the obvious first, since it is on the same network.
  DarkStar serves it since 2026-12-11, ADS-B from dump1090 and dump978.
- Offline street tiles, shared with DarkStar. The dark map is offline
  already.
- The relay's open questions above.

## The receiver program's name: RAVEN until 2026-12-30, SongBird since

Scott, 2026-12-30: "Let's rename the RAVEN repo to 'SongBird', then we can
keep continuity across all systems". The page had called the radio it
plays "the Receiver" since 2026-12-20, while the program behind it was
RAVEN in Settings, in sitrep.toml and in these notes. Now the program is
SongBird everywhere: its repository, its folder, its service, and here
the `[sources.songbird]` and `[songbird]` tables, the Settings group, the
module `sitrep/songbirds.py`, and `suite/install-songbird.sh`. "The
Receiver" is still what the page calls the radio; SongBird is the program
that tunes it. These notes say SongBird throughout, in passages written
before that day too, so that a name searched for is found; where they
quote Scott, the words are his, RAVEN included. The port is still 7283.

A unit set up before the rename must go on working after it updates, with
nobody editing a file (`tests/test_oldname.py`):

- **sitrep.toml.** At start, a file whose tables are `[sources.raven]` or
  `[raven]` has those header lines renamed where it stands, and nothing
  else: every value and every comment the operator wrote stays. The file
  as it was is kept as `sitrep.toml.bak-raven-names`, a copy, so it is as
  private as the file (both hold the station's position). It is written
  back, not only read under the new names, because Settings edits the file
  in place and looks for the tables by name. A file that cannot be written
  is read as SongBird's all the same, and the log says so. One that has
  both names keeps both, since two tables of one name would not load.
- **`[listen] service = "raven.service"`.** Not rewritten: whether it is
  still right depends on the unit, not the file. It is raven.service while
  that unit file is there, and songbird.service once `songbird.py
  --install` has taken over from it, and the log says which.
- **The greeting.** A SongBird on another machine that has not updated
  still greets HallPass's port as member "raven". Both are heard.
- **The installer.** `suite/install-songbird.sh` on a unit with `~/RAVEN`
  moves the folder to `~/SongBird` and has `songbird.py --install` take
  over from raven.service, on one answer. Updating `~/RAVEN` where it
  stood would take raven.py out from under its service. The new version
  is fetched before anything moves, so a unit with no network at that
  moment is left as it was.

An alert heard on NOAA Weather Radio is now from source `songbird`, not
`raven`, so one being read out as a unit updates may be read once more.

## NOAA Weather Radio through SongBird

2026-12-07. The NWS source needs the internet, and the internet is the
first thing to go in the weather it warns about. NOAA Weather Radio does
not: before every warning it sends a SAME header (47 CFR 11.31) with the
event, the counties by FIPS code and how long it is valid. SongBird, with an
SDR dongle and `--watch noaa`, reads it and serves `/api/alerts`; SITREP's
`songbird` source asks for the active ones, the way the `ghost` source asks
GHOST, and never talks to the radio itself.

- Placed by county, from the same Census table as the NWS source. A
  whole-state code or a marine zone has no point and is shown as
  regional, because it came from a transmitter this station can hear.
- Severity by event: tornado, extreme wind, evacuation, shelter in place,
  the national alert, civil danger, radiological, nuclear plant,
  hazardous materials and tsunami warnings are extreme; other warnings
  severe; watches moderate; statements minor; the weekly and monthly
  tests info, so they are in the list and not on the ticker.
- An alert expires at the header's own valid time. The end-of-message
  only ends the spoken part.
- SongBird with its watch off, or with no radio, is a source that is down,
  with SongBird's reason on the chip and a suggestion that names it. A watch
  that has stood aside for somebody using the radio is not down.
- The same warning can arrive from both the NWS feed and the radio. They
  are left as two events, from two sources: which one arrived, and when,
  is the point of having both.

### Which SongBird: one on the network, or this unit's own

2026-12-13. Scott: "when a remote unit on the network is using RAVEN,
that should be the RAVEN feed employed by SITREP by default. There can be
a switch for local raven ... That's the system design and splitting up
the heat-generators and power consumers across multiple cores and
systems. SITREP should serve the information more than create it." A
SongBird streaming holds a dongle and about half a Pi 5 core. The machine
with the dongle does the receiving, and SITREP shows what it hears.

So `url` under `[sources.songbird]` and under `[listen]` is `"auto"` by
default, and `[songbird] from` says what auto means:

- `"network"`, the default: a SongBird already running on this network.
  Every SongBird with a radio greets the suite's room (HallPass) on
  udp/12348 every 5 s, by broadcast, with its address and machine name; a
  SongBird with no radio says nothing. SITREP listens on that port, shared,
  so HallPass on the same machine still hears it. It uses the SongBird on
  `[songbird] machine` when that names one, otherwise the one it is using
  while that is still heard (20 s), otherwise the first heard. When the
  one in use goes quiet, the NOAA chip, the station and the meter say "no
  SongBird heard on the network" and SITREP moves to another heard SongBird.
  A SongBird on SITREP's own machine counts too, if it is already running.
  SITREP never starts one in this mode: `[listen] service` is not used.
  The station is recorded from it only while a display plays it, with or
  without a service: it is another machine's radio, borrowed, and on
  SaintPaul the dongle that would play it keeps the NOAA watch.
- `"unit"`: this machine's SongBird, at 127.0.0.1:7283, which `[listen]
  service` may start when a display plays the station and stop after.

The switch is always in Settings. I first had it offered only when
SITREP thought a dongle here was free, and Scott: "you're busy telling me
we have free dongles while we are yet to monitor everything I'm trying to
put into the unit." A remote SongBird may be busy with signal sampling and
other work, and that is when the station is wanted from this unit's own.
Which dongles are spare is the operator's plan, not something SITREP can
see. Settings lists the SongBirds heard by machine name, with what each is
doing, and a machine chosen before but not heard now stays in the list.

An address written out in either `url` is used as it is, as before, and
`[listen] service` with it. A unit set up before 2026-12-13 has
127.0.0.1:7283 written there and keeps working as it did.

## The receiver meters

2026-12-09. The HackRF on the OP25 Pi went onto 14.107 MHz upper
sideband for GhostNet's 20 m frequency, feeding JS8Call through SongBird,
on an antenna and in a place Scott expected to hear badly: "Let's include
a pseudo-analog SNR meter with it." `sources.songbird.meter` puts a needle on
a scale above the list, on every tab. The same evening: "I think we should
meter the OP25 dongles, as well. The meter could possibly be a reduced
size", so the meters became a row of small cards, at most 170 px wide,
SongBird's first and then one for each of OP25's dongles
(`sources.op25.meter`). The next evening, with the two virtual voice
channels on one dongle and a fourth dongle on the NOAA watch: "If we
added the two virtual channels and the 4th dongle, we would have 2 rows
of the gauges", then "Build the two rows of meters with NOAA." So there
is a needle for each SongBird and each of OP25's channels, three to a row.

On a wide screen they have a place of their own, out of the panel, so
the panel on the right keeps the tiers, the station, the now-playing line
and the list, which no longer starts below two rows of meters. Narrower -
a laptop's 1366, a phone - the meters stay in the panel above the list,
three to a row. With the meters off they take no room, and the map has it
back. The map is told when they come and go, so Leaflet draws to its new
size.

That place was first a column down the map's left edge (2026-12-10, with
OP25 gaining a third dongle: "maybe we need to put the sensor panel on
the opposing side of the screen, as a frame for the map view?"), one
meter above another. On 2026-12-11 the news took the map's left
("The news column, on a wide screen"), and the meters went to a bar
under the map, the whole width of the screen. Scott: "On the bottom,
place the CC meter in the center of the cluster of meters, and have a
balanced set on either side of the CC meter that 'come alive' when in
use."

- One row. The site's control channel is in the middle of the bar, a
  little larger than the rest (160 px against 136). Its other
  frequencies go either side, low on the left and high on the right,
  the odd one over on the right: at Jenkins, 851.375, 851.700 and the
  alternate control channel 852.975 on the left, 853.6875, 856.2625 and
  857.2625 on the right. When they do not split evenly, an empty slot on
  the short side keeps the control channel at the middle of the screen,
  so a unit moved to another site still reads from the middle out.
- States, so the bar shows every dongle up and ready, not only
  the frequencies with traffic. Scott, 2026-12-11: "the 'waiting'
  channels can sit in the 'next' stage - shown, but unlit, with the
  needle resting on the 'null' position. When the channel is receiving
  traffic; it would, then, light up and the needle would come to life
  for the duration of the call. After which, it would return to the
  'monitoring' position. This arrangement can demonstrate to the user
  that all dongles are up, and functioning properly, ready to receive
  information."
  - Five states, five brightnesses, and no color of their own (Scott,
    2026-12-12: "I think my idea about the color change was the wrong
    direction. Maybe just a bit more subdued than the 'Monitoring'
    stations, that brighten when they're active ... The net result of
    this is meters with 4 levels of brightness, all visible to users.
    'Off,' 'Standby,' 'Monitoring,' and 'Active'. A 5th level, where the
    meter is barely less-visible yet with an 'INOP' flag showing when a
    dongle has failed or is not connected to an expected meter"). The
    face, needle and labels are drawn at the level; the card is not, so
    the INOP flag stands at full strength.
  - Active (1): a call on it, or the control channel decoding. Lit, its
    edge brighter and its glow a touch stronger than before, the needle
    live on the call's decode quality.
  - Monitoring (0.8): a running dongle's window takes the frequency in,
    so a call there would be heard. Unlit, the needle resting on its
    peg, "monitoring" under it.
  - Standby (0.58): an alternate control channel a dongle reaches, not in
    use while the site keeps its control channel. The same face as
    monitoring, a step dimmer. How long it has stood unused is in the
    tooltip; from 2026-12-11 to 12-12 it was also on the face (a grey,
    switched-off face that yellowed and gathered dust and scratches with
    the time, the needle sagging), which Scott then called the wrong
    direction. The time comes from the server: when each frequency last
    carried the control channel or a call, kept in
    `state/p25-frequencies.json` (written at most every 10 minutes), so
    it carries across restarts; one never seen used counts from when
    this unit first looked.
  - Off (0.36): no running dongle's window takes it in, and none is meant
    to. "off" under it. On 2026-12-11 that was 851.375, until sdr0 was
    retuned to reach it.
  - INOP (0.28): the dongle that should reach it is not running: a dongle
    in OP25's config that OP25 reports no receiver on (failed, unplugged,
    or left out when OP25 started), and no running dongle reaching the
    frequency instead. A red INOP flag across the face, the reason in the
    tooltip ("dongle sdr0 is not running"). And when OP25 that was
    answering stops, on a site the export names, every one of the site's
    frequencies is INOP for that reason ("OP25 has not answered for 60
    s"), so the bar shows the whole site out rather than one card.
  - A dongle that leaves the USB bus is INOP at the next poll, by name
    and serial ("dongle sdr1 (00000200) is not connected"). On
    2026-12-12 Scott switched the Pi's dongles off at their hub to see
    what the program did. OP25 kept answering for three and a half
    minutes with every meter lit, deaf, until op25-audio-guard restarted
    it. After that it could not start without its dongles, and the
    meters said only that OP25 refused the connection. Now SITREP reads
    the serials in the config's `args` ("rtl=00000200") and looks for
    each in `/sys/bus/usb/devices` every poll. It does this only when
    OP25's address is this machine, since the bus is this machine's. A
    dongle chosen by its place in the list ("rtl=0") has no serial to
    look for. The log says once when one leaves and once when it comes
    back. While OP25 still answers, a missing dongle's receivers are not
    read: one pulled out from under OP25 can keep reporting the last
    thing it heard. When OP25 cannot start, the reason names the missing
    dongles before what OP25 did. Their frequencies are INOP for the
    dongle, and the rest are INOP for OP25. With OP25 not running there is no
    config to match, so the dongles come from the last running config,
    or else from the newest config in OP25's apps folder with devices and
    channels. The site OP25 was last on is kept in
    `state/p25-frequencies.json`. After a restart with a dongle still
    missing, the bar still shows that site's frequencies, not one
    reason card. Without a missing dongle, a fresh start waits ten polls
    before showing them INOP, so it does not flash in the moment before
    OP25 first answers.
  - A control channel with no message for 20 s while OP25 answers puts
    its dongle's frequencies INOP ("no control channel message for 25 s
    on dongle sdr1"). That is the deaf OP25 above, or a dongle that
    hears nothing. Messages again clear it.
  - Which frequencies a dongle reaches comes from OP25's own config:
    the config in OP25's apps folder (`talkgroup_sources.op25_apps`)
    whose channels are the receivers OP25 reports, each on its dongle,
    the most recently changed if more than one; read again every minute.
    Each dongle's window is as far as OP25 will tune a channel from its
    center: half the usable part of the sample rate (`usable_bw_pct`)
    less half the rate out of its first decimator, as OP25's
    p25_demodulator.py has it. A dongle is running when OP25 reports a
    receiver on it. On the Pi since 2026-12-11: sdr0 at 852.53125 MHz,
    2.56 Msps, 97%, 851.354 to 853.709 MHz; sdr1 at 2.4 Msps, 95%,
    856.121 to 858.305.
  - Where the windows cannot be known (SITREP on another machine than
    OP25, or boatbod's OP25, which names no dongles), a frequency with
    no call is idle and dimmed, as before. The log says once that the
    config was not found.
  - A change of state fades over 0.6 s, once; nothing runs between
    changes ("New", on what a running animation cost the Pi).
- The site is named in the now-playing line, with each call (below),
  not on each needle; the needle names the frequency ("CC 858.2625").
  It was named once at the bar's left until 2026-12-12, when Scott
  asked for it "in or near the scanner window": at the far left of a
  1920 px bar it sat well away from both the dials and the calls.
  JS8Call's line stands at the bar's left.
- Needles that are not the site's - a SongBird's, the NOAA watch's, a
  reason in place of a reading - stand at the bar's right end, out of
  the site's row.
- The bar is about 118 px high on the kiosk, against the news line's
  38 px it replaced at the bottom.

- Each SongBird gets a needle: the one playing the station (`[listen]`)
  and `[sources.songbird]`'s when that is another SongBird, as it is on the
  Pi, where the NOAA watch has a dongle of its own on port 7284. SongBird
  keeping its watch, with nobody listening, answers `/api/scope` for the
  watch's channel with `"watch": true`, and SITREP names that needle
  NOAA. The watch keeps no spectrum of its own, so a Pi watching all day
  spends nothing on one; SongBird works one out once a second for ten
  seconds after each ask, and answers 404 for the first second after a
  quiet spell, which SITREP says is the watch's reading starting, not a
  SongBird listening to nothing, and does not log. JS8Call's line goes with
  `[sources.songbird]`'s SongBird.

- The reading is SongBird's: `/api/scope` gives the mean power in the
  channel being demodulated (`signal_db`) and the median power of one FFT
  bin across the 1.2 MHz around it (`noise_floor_db`). The median is the
  noise, since a few signals in the span do not move it. The floor is
  raised to the channel's width before the two are compared:
  SNR = signal - (floor + 10 log10(width / bin width)). The width follows
  SongBird's mode: 2.4 kHz for SSB, 10 for AM, 16 for NFM, 200 for WFM. On
  an empty 14.107 MHz it read -0.7 to +0.8 dB over 30 s, which is the
  check that the arithmetic is right: nothing there reads 0.
- It is the channel's SNR over its whole width, the figure that matters
  for voice. JS8 decodes down to about -24 dB in 2.5 kHz, so the needle
  can rest at 0 while JS8Call hears stations. With GhostNet on, the line
  under the needle says what JS8Call has decoded in the last hour, with
  JS8Call's own SNR for the latest and the best: that is the test of the
  antenna for JS8, and the needle is the test for voice. JS8Call's band
  activity keeps the latest decode at each audio offset, so the count is
  of signals, not of every frame heard.
- 0 to 40 dB across 90 degrees, a tick every 5, with gray to 3 dB, amber
  to 10 and green above: rough bands for "noise", "there", and "easy
  copy" on SSB. Below 0 the needle rests on a peg and the figure says how
  far below. The needle swings in 0.9 s with a small overshoot, as a
  moving-coil meter does, and a faint mark holds the last minute's
  highest, so a fade is visible after it has passed.
- The page asks SITREP every 2 s while it is shown and not while the
  page is hidden. SITREP asks SongBird at most every 1.5 s and GHOST once a
  15 s JS8 cycle, however many displays ask, and offers them no gzip: a
  neighbor's few kilobytes, and a timeout is not then tried twice. SongBird
  is not asked at all while no display shows the meter.
- SongBird listening to nothing (its 404), SongBird unreachable, and JS8Call
  down each put the reason where the reading was, and the needle down.
  The log gets one line when a neighbor's reason changes and one when it
  answers again, never one a poll.
- The tooltip on the reading has the floor, the channel's power, SongBird's
  gains and the converter's peak, for whoever is setting the gains up.
- The radio demo has a made-up receiver on 7.107 MHz USB, fading between
  about 0 and 16 dB, a second on a NOAA watch at 162.475 MHz, about 13 dB
  over the noise, and a made-up OP25 with two dongles and four channels:
  two rows of three.

### OP25's dongles: MER

OP25 reports no signal level. Its update gives each channel's frequency,
tuning error and the device's ppm, and the control channel's message
count. Two figures were tried on the OP25 Pi, 2026-12-09, by changing
OP25's `multi_rx.py` there:

- The symbol clock's lock detector (Gardner, after Linn), which OP25's
  demodulator compares with 0.28 for `locked()`. On ARMER it read -0.02
  to +0.03 while the control channel decoded 38 to 41 messages a second,
  and -0.006 mid-call on a voice channel. It measures how much more energy
  a symbol has on time than between symbols, and the simulcast signal OP25
  decodes as CQPSK has nearly the same energy throughout, so it cannot
  tell a good signal from a bad one here. Dropped.
- The modulation error ratio (MER) of the decoded symbols: at the point
  OP25's symbol plot taps (`connect_float`), a symbol sits ideally at -3,
  -1, +1 or +3, and MER is the power of those ideal values over the power
  of each symbol's distance from the nearest, in dB, over half a second.
  On the control channel it read 24 to 29 dB while every message decoded,
  and 17.8 dB in the same moment the message rate halved to 17.7 a second.
  Noise alone, spread evenly over -4..+4, reads about 11.8 dB. A small
  numpy block per channel, 4,800 symbols a second each; multi_rx.py stayed
  at about 16 % of a core.

So the dongles' meters read MER, 10 to 35 dB: gray to 15, amber to 21,
green above. Those bands come from that one evening's readings and may
move as more is seen. `docs/op25-mer.patch` is the change to boatbod's
`multi_rx.py`: the MER probe, `get_mer()`, and `mer` and `device` (the
dongle's name) in each channel of the update. Without it `sitrep/op25.py`
reads neither and the meter says this OP25 does not report MER.

- One meter a channel, a dongle's side by side with its control channel
  first. It was one a dongle at first, reading its control channel or
  else its first channel with a call, since a voice channel is idle most
  of the time; with the virtual channels Scott wanted each one seen. A
  channel with no call says "idle" with its needle down; the control
  channel never stops sending, so its needle is the dongle and antenna's
  steady test. A needle a frequency took its place on 2026-12-10
  (below), and the per-channel list, which the page no longer drew, was
  removed on 2026-12-11.
- No new fetch: the OP25 monitor already posts OP25's `update` every 3 s,
  and the meter reads its last answer. An OP25 that has stopped answering
  is not read from an old one.

### A needle for each of the site's frequencies, named for the site

2026-12-10. The site the Pi hears has five voice frequencies, a control
channel and an alternate, and OP25's channels follow the calls around
them, so a needle per channel said which receiver was busy rather than
which frequency. Scott asked for dials "for each monitored channel or
frequency", in place of the per-channel ones, and for the ARMER dials to
say "ARMER" or "Jenkins", the tower site, following a mobile rig from
tower to tower: "we may need to collate the data with TowerWitch, which
lists tower locations with noun names".

- A P25 control channel gives only the site's numbers: OP25's update says
  RFSS 5, site 18. TowerWitch keeps the operator's RadioReference site
  export, `trs_sites_<system>.csv`: every site of the system by those
  numbers, with its name, county, place, range and every frequency, the
  control channels marked "c". `sitrep/sites.py` reads it where it lies
  (`[talkgroup_sources] towerwitch_sites`, `~/TowerWitch/trs_sites_*.csv`
  unless set) and again when it changes; it is never copied or shipped.
  So the site is named for whichever site OP25 is on: Jenkins today,
  the next tower's name when a mobile unit's OP25 reaches it. A site not
  in the export, or no export, is named by the system and its numbers
  ("MN ARMER 5.18").
- It is named in the now-playing line, before each call's talk group
  ("Jenkins · TG 3005 · 12s", "Jenkins · last call 12:31"), with its
  system, number and county in the line's tooltip. The answer the line
  already asks for every 2 s, the encrypted calls (`/api/p25/secure`),
  carries the site, so it is named in feed mode and stream mode alike,
  meters or no meters; an OP25 not heard from lately names none.
- The needles are the site's frequencies, from the export, or without it
  the frequencies OP25 has seen the site use (its `frequency_data` and
  `secondary`) and any a channel is on. The control channel first, then
  the voice channels up the band, then the alternates, which say
  "standby". Each reads the MER of whichever OP25 channel is decoding it
  at the moment: the control channel always, a voice channel while it
  carries a call, else "idle". A frequency no dongle reaches stays idle,
  which is how the export showed the Pi a fifth voice frequency, 851.375,
  that OP25 had not seen granted all day and no dongle covers.
- "MER" on the dial read as "ARMER" cut short. The face says "QUALITY dB"
  and the reading "Quality 23.7 dB"; the tooltip says it is the MER and
  that above about 20 dB is clean.
- In the bar on a wide screen the dials are 136 px wide, the control
  channel's 160, and Jenkins's seven fit across a 1920 px screen with
  room for a SongBird or two at the right.

### Calibration suggestions, answered at the unit

Since 2026-12-12 OP25 on the Pi takes its dongles from Switchboard's
dongle scheduler (`op25/dongle_scheduler.py`), which gives each job the
best dongle in a pool and keeps a profile of each dongle, antenna and
site. A dongle that hears the control channel more than 1,000 Hz off,
five minutes running, gets a calibration suggestion: the whole ppm that
should bring it nearer. The scheduler never applies one by itself. A
live retune costs OP25 about 10 s of rough decoding, which Scott called
"fairly interruptive to good listening, let's make that manually
triggered".

With `[sources.op25] dongles = "127.0.0.1:12000"`, the meters show the
suggestion as a card (`sitrep/dongles.py`, `calDraw`). Who may answer it
depends on where the screen is. Scott, 2026-12-12: "a user listening on
a remote web server should not be able to independently trigger a
calibration. If a person is close enough to change the dongles, or the
antennae, then, they're close enough to attend to a monitor or access
the control panel through ssh." And then: "A remote user can alert an
inattentive agent, however. Human or otherwise."

- The unit's own screen gets the card with three answers. Now sets it
  at once. At its next start sets it for the dongle's next start, at no
  cost. No leaves it, and that setting is not suggested again. The
  screen is the unit's when its browser is on this machine (loopback, or
  one of this machine's own addresses, tested by binding to it).
  It is not a setting: settings.allow_from may name other displays, and
  calibration is not theirs.
- A remote screen gets the card read-only, with Tell the unit. That
  lights the card on the unit's screen, which chimes and says "A
  listener asks for a look at a dongle calibration". It also puts a
  warning in the log naming the screen that asked, for a person or a
  program watching the log. A screen can tell the unit again after five
  minutes. The server refuses an answer from anywhere but the unit
  (403), and it refuses everything from another site's page, as every
  POST here does. `?view=remote` shows the unit's screen what a remote
  one sees: it can take away, never give.
- The scheduler is asked for its status at most every 10 s, however many
  screens show the meters, and only while one does. When it stops
  answering, the log says so once, and the meters show no card.
- The radio demo has one made-up suggestion, so the card can be seen
  and tested (`tests/test_calibrate.py`).

## A station to listen to, under the scanner

2026-12-09. With 102.7 FM playing on the Pi's speakers straight from SongBird,
it talked over the P25 calls. Scott: "record to a file that we can discard
the excess at a buffer, and then we can controll it locally."

- `[listen]` names a station, SongBird's address, its mode and a buffer
  length. SITREP holds one connection to SongBird's `/api/audio` (SongBird
  serves one listener at a time) and writes what comes into 5 s segment
  files, deleting those past `buffer_s`: the excess is discarded as it
  goes. 48 kHz 16-bit mono is 96 kB a second, about 8 GB a day, so the
  segments are in RAM (`/dev/shm`) where there is one, never on an SD
  card unless `folder` says so.
- Any number of displays play the buffer from `/api/listen.wav`: a WAV
  stream that starts at the segment being written, at most 5 s behind
  live, and follows it. A display that falls behind the buffer is moved
  up to live. A stream ends at once when SITREP stops, so a restart does
  not wait out the 15 s drain for every display listening.
- The ducking is local to each display, in the page: the station is
  turned down to 0.12 (about 18 dB) in 0.3 s while the P25 audio is
  playing a call, its opening line or the monitor's tone, held down 2.5 s past
  the call so the gaps in a conversation do not bring it up, and brought
  back in 1.5 s. It is keyed on the call this display is playing (the
  now-playing line's talkgroup, in step with the stream), not on OP25's
  activity, which runs ahead of what the display hears. It goes down 2 s
  before a call's title is due to show, so the agency's name that OP25
  speaks before a call is under it too. At Icecast the title changes
  0.1 to 0.7 s before the call's sound, the name first, but a display
  shows it up to 1.5 s later, since it asks for the title once a second
  and its lag counts the half second Icecast takes to answer. The first
  of the name had played at full volume (2026-12-09). Each title reaches
  the display some 16 s before it is heard, so the lead is free. Mixing
  it into OP25's Icecast stream instead was weighed and left: every
  listener of
  that stream would hear the station, and the stream would no longer be
  silent between calls.
- A row in the map panel, named by the frequency, off until pressed and
  remembered by each display, like the P25 audio. Its line says what it
  is and when it is turned down, or why SongBird is not playing.
- The receiver meter reads the SongBird playing the station when there is
  one, since that one is listening; a SongBird keeping the NOAA watch listens
  through the watch, which its scope does not show.
- On the OP25 Pi: SongBird on the scouting dongle 00000110 plays the station
  (127.0.0.1:7283), and a second SongBird on 19481419 keeps the NOAA watch
  (7284, its own `SONGBIRD_STATE`) for `[sources.songbird]`.

### On demand: SongBird runs while a display plays the station

2026-12-11. SongBird reads its dongle only while something takes its audio,
and SITREP's recorder had kept a connection open around the clock: about
56% of a Pi 5 core streaming a station nobody was playing. Once SongBird was
stopped to rest the dongle, the kiosk said "This browser plays only after
a press; press On", the page's answer to any failure to play. Scott: "We
could fix the message by launching RAVEN with the 'On' button, and close
RAVEN with the 'Off' button."

- `[listen] service` names SongBird's systemd user unit (`songbird.service` on
  the OP25 Pi). With it, the station records only while a display is
  playing it, and IDLE_GRACE_S (15 s) after the last one stops, so a page
  that reconnects does not lose it.
- The first display to play it starts the unit. SITREP runs as the same
  user, with lingering on, so `systemctl --user` reaches it. While SongBird
  starts, the window says Starting, not Not playing.
- REST_AFTER_S (60 s) after the recording stops, SITREP stops the unit
  it started, and the dongle rests. A SongBird somebody else started is
  left running.
- One display's Off does not take the station from another still playing
  it: Off stops this display, and SongBird stops when nobody plays it.
- Without `service`, the station records all the time, as before.
- The page asks for a press only when the browser says so
  (NotAllowedError). Any other failure keeps the station on, shows the
  server's reason, and tries again.
- The station's S/N needle says "off" while SongBird rests, and "SongBird not
  answering" for a SongBird that does not answer; the whole reason is in its
  tooltip.

### A watch or warning near the station takes the distant ones' place

Scott, 2026-12-21: "when the regional area or local area are under a
watch or warning, that should supplant any distant watches or warnings
included in the program". Asked which part of the screen he meant, he
answered that the intention may have been there "but not what my eyes
have seen. Check the screen?" So the screen was looked at, a throwaway
run at his station's position on that evening's live feeds: a Winter
Storm Watch 41 miles off in the Local ring and a Warning in the
Regional, both on the bar under the map, while the All tab's list was
a Wind Advisory in Utah and Winter Storm Warnings in Oregon, newest
first, the map 850 badges from Alaska to Florida, and the Regional tab
read "3" over "Nothing in this tier right now".

- **Set aside, in the page** (`setAside` in app.js). While the Local or
  Regional ring holds a weather watch or warning (a weather alert that
  is severe or extreme, or named Watch or Warning), the weather alerts
  beyond the Regional ring, the Weather Service's and the world's, are
  not shown: not on the map, not in the list, not in the tabs' counts.
  That evening 854 of 913 events.
- **Said, with a way back.** A line over the list says what the area is
  under, a warning named before a watch, and how many are set aside,
  with a button that shows them and sets them aside again. Each
  display's own, and not kept: the next watch sets them aside afresh.
  They come back by themselves when the ring is clear.
- **A display may opt out**: `?far=on` in its address, for one kept to
  watch the whole country. The older browser tests of the monitor, which
  feed it far weather alerts on a demo whose own area is under a
  warning, open that way.
- **Weather alerts only.** A far earthquake, a tsunami bulletin, a
  hurricane or typhoon (which is an event with a track, not an alert
  for a county), an event followed by hand and anything near a place
  the unit follows are left alone. An advisory or statement in the ring
  sets nothing aside: he said a watch or warning.
- **The monitor** does not visit a far weather alert while the ring has
  its own, whether or not they are shown again.
- **Nor while home has trouble that is no watch or warning**
  (2026-12-31). Scott, with slick roads at home under a Special Weather
  Statement and a storm in California filling the monitor's queue: "why
  does it seem like my map spends an inordinate amount of time in
  California? Roads are declining WHERE I AM and I am looking at a spot
  almost 2000 miles away with no way to see what's important to me?
  That's regression." The monitor (and only the monitor: the map and the
  list still set nothing aside for a statement) holds far weather while
  the roads map's situation holds (`roadsSituation`: the state's roads
  covered, or a winter alert for them) or any weather alert of moderate
  severity or more is inside the Regional ring (`homeTrouble`). Its line
  under the Map button says so.
- **A visit never strands the map** (2026-12-31, the same morning: the
  display had sat on Nevada for the night). Three things did it. Any
  touch during a visit, a chip as much as the map, left the map on the
  visited place; every later visit then took that place for the view to
  go back to; and the Quakes panel's world map, new the day before and
  opened during a visit or a flight home, kept the visited place as the
  person's view and set the map back on it when the panel put itself
  away. Now a touch on the map ends the visit there and the map goes
  back by itself after three minutes untouched (`STRAY_MS`), a touch
  starting the three again; a touch anywhere else sends the map home at
  once and leaves the panel on what was pressed; a visit that begins
  while the map is still out there goes back to the person's view; a
  world map keeps the person's view, never a visit's; and a tab pressed
  is its own view. Proved by `tests/test_monitorhome.py`.
- **The empty list says where its alerts are.** On a wide screen the
  pinned alerts are on the bar and not in the list (2026-12-12), so a
  ring's tab could count three and list none. It now says "The 3 alerts
  here are on the bar under the map."
- The ring, not the station's own county: that evening the county
  itself was under nothing, and the watch was the next county east.

Not looked at on a unit with a radio: only the public feeds ran here.

### The Mixer

Scott, 2026-12-20, first: "this would benefit from a system volume to
allow users to adjust the volume to suit their preference and
situation, and it should be separate from the RAVEN radio... a similar
slider, right below or above the existing one". And before it was
built: "maybe we should change it to a Mixer dropdown? That way we can
adjust the warning, scanner (OP25), and other components to suit one's
preferences across the board".

- **One button on the bar**, "Mixer", which drops down a slider for
  each kind of sound: All sound, Alerts (the tone and the voice),
  Scanner (the P25 calls and the names that open them), Receiver. A row
  is there only for what the unit has; a unit with neither P25 audio
  nor a station has two. It is on the bar and not in the SongBird window,
  because that window is only on a unit with a station, and the alerts'
  level is wanted on every unit.
- **This display's own.** The levels are kept by each display
  (localStorage), as the station's volume always was, and are not
  settings of the unit: the kiosk in a truck and a laptop at a desk
  want different ones. Nothing is asked of the server. It is not the
  computer's own volume either, which SITREP does not touch.
- **On top of the unit's.** `[voice] alert_level` still says how loud
  an alert is against the rest, for every display; the Mixer's Alerts
  multiplies it. The P25 audio's turn-down under an alert and the
  station's under a call are applied as before, under the Mixer's
  levels.
- **How.** Every Web Audio sound leaves through one gain a context
  (`mixOut` in p25.js), set to All sound; the two audio elements carry
  it in their own volume. p25.js holds the levels because scanner.html
  shares it: with no Mixer there they are all 1, and that page's own
  slider works as it did.
- **The Receiver's row is its window's slider**: one level, under
  the key it always had, either moving the other.
- **"Receiver"** is the name Scott chose that day for what the page
  had called the station and its SongBird window: "Maybe 'Receiver' is
  the best option, and we can preserve the ability to span the
  spectrum of a connected device". It is not only a broadcast radio:
  it tunes 0.5 to 6,000 MHz in SongBird's modes, and nothing of that
  changed. The page's labels, its messages ("Receiver: ..."), the
  "Receiver audio" meter and the guide say Receiver; what it is tuned
  to is still a station, and the code, `[listen]` and this notebook's
  older passages still say station and SongBird window.
- **Zero is allowed, and said.** A display can be silenced; the row
  reads "off" and the button reads "Mixer: alerts off" or "Mixer: all
  sound off" in amber while it is, so a display that will not sound an
  alert says so on its face.
- A level moved while a tone is sounding changes All sound at once and
  the alert's own level from the next alert.

Not done: a level for each kind of alert; the computer's own volume.

### The SongBird window

2026-12-10. Scott: "add a RAVEN window that allows the user to change
broadcast radio's volume relative to the rest of the system, and change
frequencies", and with it: "move the 'active' OP25 window down near the
feeds it refers to, and put the RAVEN window up there, above the meters."

- The panel, from the top: the tabs, the SongBird window, the meters, the
  P25 now-playing line, and the list, whose P25 entries the now-playing
  line is about.
- The window names the station by its RDS name when SongBird has one for
  the frequency and mode it is playing (SongBird's `/api/listen` while it
  plays WFM), with the RadioText under it, and the frequency and mode
  beside. Its lamp is green while it plays, amber while it is turned down
  for P25, red when SongBird is not playing, with SongBird's reason under it.
- On and Off play it on this display, the same switch as the map panel's
  row, which follows.
- The volume is this display's, kept by each display like the switch.
  The ducking works on top of it, so the P25 audio, the monitor's tone and
  its voice keep their levels and only the station moves. It can only
  turn the station down from `[listen] volume`, the level SongBird plays it
  at, since a browser plays nothing louder than its source.
- Tuning is the unit's, not a display's: one SongBird, one station, heard by
  every display. So it is for the displays `settings.allow_from` names,
  the same ones that may change the settings, and the other displays do
  not see the row. A frequency in MHz and one of SongBird's modes, the
  arrows a step either way (0.2 MHz on WFM, the FM broadcast channels;
  12.5 kHz on NFM; 10 kHz on AM; 1 kHz on the sidebands), or one of
  SongBird's memory channels. A run of taps on an arrow is one tune, once
  they stop.
- The stations the operator saved in SongBird come first in the memories,
  and the first six (QUICK_MAX) have a button each, one tap from playing
  (Scott, 2026-12-13). SongBird's `added` tells them apart: the time one was
  saved, 0 for the thirteen channels it seeds. SITREP puts them first
  itself, so a SongBird that does not yet order its list gets the same
  window. Six names of a station's length fit one row on a 7-inch screen
  (800 by 480) and two in the side panel at 1280 wide; the rest stay in
  the list.
- A tune ends SITREP's connection to SongBird and opens one for the new
  frequency at once. SongBird holds the radio until it notices the old
  connection has gone, so for 5 s a refusal is asked again every half
  second, without a line in the log. A display playing it hears the rest
  of the segment it is in, at most 5 s of the old station, then the new.
- The tune is written to `[listen]` in sitrep.toml, comments kept and the
  old file beside it as .bak, so it stays after a restart. No restart is
  needed for it. When the file cannot take it, the station is tuned
  anyway, and the window says it will not stay.
- Under the controls, two needles (Scott, 2026-12-10, after the evening's
  antenna tests: "move the RAVEN meter under the RAVEN control, and we
  could add a VU meter right beside it, so one can see the signal and the
  product"):
  - the station's S/N needle, moved there from the meters when the
    meters are on. The NOAA watch's stays with the others, and when the
    station's was the only one, the meters' box and the bar under
    the map go away;
  - a VU needle, on every display that shows the window, for the
    station's audio. The page reads the audio it plays itself: once the
    station has been allowed to play, its audio element is routed
    through Web Audio with an analyser beside the speaker. It reads the
    level here rather than on the server because a display plays the
    buffer up to 5 s behind live, and a server's needle would lead the
    sound by that much.
  - 0 VU is a sine at -18 dBFS RMS, the usual broadcast reference.
    Above it the scale is red. The needle integrates over 0.3 s, as a
    VU meter does, and steps five times a second with no glide, where
    the S/N needle swings and settles. It first moved ten times a second
    with a 0.12 s glide between readings, so it was always moving, and a
    browser repaints an SVG transform in motion every frame. On the OP25
    Pi the kiosk browser ran at 70% of a core while the station played
    (renderer 35%, GPU 25%; 11% without the station). Measured from the
    dev box on the same page, the station cost 22% against 3% without
    it: 10 points the glide, 4 the drawing at ten a second rather than
    five, a little the meter's text written when unchanged. Without
    them, 8%. The turn-down under P25 still moves ten times a second;
    only the drawing is five. A meter writes each part only when it
    changes (`rxShow`), and so does the station's line in the panel.
  - Chromium applies the element's volume before the analyser, measured
    on 2026-12-10 (a quarter of the volume read 12 dB lower), so the
    reading is divided by it. The needle shows the station's own level,
    not this display's slider or its turn-down under P25. At volume 0
    there is nothing to read, and it says so.
  - No audio graph is made until the element has played, since a
    context that may not run would silence the station. In a browser
    where the graph cannot be made, the station plays straight out and
    the needle says it has no level.
  - Both needles use the meter bar's brightness levels, set by the
    station's state. Scott, 2026-12-12: off "should go down to the
    Standby level of brightness. It can then progress through the levels
    of brightness while the radio starts. It's almost free in terms of
    computer power, and it provides users visual feedback that things
    are proceeding as requested." The levels:
    - Off: standby (0.58).
    - Starting (an on-demand SongBird being woken), or a needle with
      nothing yet to show ("no level yet"): monitoring (0.8).
    - Playing, with a reading: active (1), with the bar's glow.
    - Turned down for P25: back to monitoring, so the P25 needle that
      lights for the call is the bright one.
    - Not playing: off (0.36).

    It is one attribute per needle, set only when it changes. The
    0.6 s fade is the bar's CSS transition.

### The squelch

2026-12-10. Scott tuned the station to the air band's guard channel,
121.5 MHz AM, and found "much noise and no signals (thankfully)": "We're
going to need a squelch for AM monitoring."

- SongBird had two squelches, and neither works on AM. Auto opens when an FM
  carrier quiets the hiss above the voice band, and AM has no such hiss,
  so on AM it stays open. A threshold in dBFS of channel power moves with
  the gains, and SITREP asks SongBird for its AGC, which walks the noise up
  through any fixed threshold.
- So SongBird has a third, `snr:N`: open when the channel stands N dB above
  the noise floor around it, the median of the spectrum SongBird works out
  from the same samples. The gains move signal and floor together, so the
  AGC cannot open it. It is the reading the station's meter needle shows,
  so the needle is how to choose N. In SongBird's test, synthesized white
  noise reads about 0 dB and a carrier put 20 dB over it reads 19. It has
  not yet been measured on the air.
- It holds open 0.2 s after the channel drops. An AM transmitter's
  carrier stays up through the pauses between words, so the hang is only
  for a fading carrier, and each tail is that much noise at full level.
- `[listen] squelch` is "off", "auto", or a number of dB over the noise.
  The SongBird window sets it on the displays that may tune, beside the
  memory channels: Off, Auto (FM), and 3, 6, 10, 15 and 20 dB S/N. It
  applies at once to what is tuned, a tune that does not say keeps it,
  and it is written to `[listen]` with the frequency.
