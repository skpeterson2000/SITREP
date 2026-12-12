# Road closures along the route, for the field unit

**Tabled, 2026-12-12. Nothing is built, and nothing is to be until Scott
takes it up again.** Scott: "I think it has a great potential to flood the
system with less useful information and possibly hinder critical
components." It is kept here so it shows it was considered, and so it has
a place if it is revisited. The four questions at the end are unanswered.

Plan, 2026-12-12.

Scott, 2026-12-12, after the Carlin Tunnels fire closed I-80 in Nevada on
December 11 and never reached SITREP: "write up the road closures feature
for the field unit."

## Why SITREP missed Carlin

None of SITREP's sources carry a road closed by a crash: the nine
Minnesota newsroom feeds did not run it, and the hazard sources (NWS,
USGS, EONET, GDACS) cover weather, quakes, volcanoes and wildfires. Nor
would a national news feed have caught it: on 2026-12-12 the last day of
NPR, CBS, ABC, Fox and NBC national headlines, put through SITREP's
breaking-news words, kept 15, mostly shootings, and none named Carlin. The
story stayed with Reno, Elko and Salt Lake outlets and Nevada DOT.

A closure is news to a station only if it is on a road the station is
about to drive. So this is not a feed for the list. It is the road ahead,
for a unit that moves: the Jeep.

## What the operator sees

- On the Street map, every closure and detour in the states the unit is
  driving through, drawn on the road: full closures in red, lanes closed
  in amber, with the state's own words and its times when tapped.
- In the list, only the closures **ahead on the unit's route**, nearest
  first, each with how far: "I-80 westbound closed at the Carlin Tunnels,
  214 mi ahead, since Dec 11, no reopening time (Nevada DOT)".
- A full closure that comes onto the route ahead chimes once and is said
  once, like an alert: never a buzzer, never repeated for the same
  closure, and it waits for a call that is playing (P25 sequencing).
- At home, with no route and the unit standing still, nothing is fetched
  and nothing changes.

## The sources

Two kinds, both published by the state DOTs themselves.

### 1. Work zones and planned closures: WZDx, mostly with no key

The Work Zone Data Exchange is USDOT's standard feed for work zones,
detours and their closures, in GeoJSON. USDOT's Work Zone Data Feed
Registry (datahub.transportation.gov, dataset 69qe-yiui, updated
2026-11-25) lists 45 feeds; 29 need no key, covering about 23 states:
Minnesota, North and South Dakota, Iowa, Wisconsin, Indiana, Kansas,
Missouri, Nebraska (Omaha), Idaho, Washington, Arizona, Texas, Florida,
Kentucky, Louisiana, Mississippi, Oklahoma, Maryland, Delaware, New
Jersey, Hawaii, and northern New England. 16 need a key, among them
Illinois, New York, Ohio, Michigan, Colorado, Pennsylvania, Oregon,
California and Wyoming.

Tried 2026-12-12: Minnesota's feed (mn.carsprogram.org, no key) held 101
events in 151 KB: 77 work zones and 24 detours, 22 of them with every
lane closed (MN 243's bridge, closed to November 2027). Each event has its
road names, direction, start and end, a description in MnDOT's words, the
lanes it closes (`vehicle_impact`: all-lanes-closed, some-lanes-closed,
flagging) and its line on the road.

WZDx is planned work. A crash, a fire or a spill is not in it.

### 2. Incidents: each state's 511 events, with a free key

Most state 511 sites run the same platform, with the same events
interface (`/api/v2/get/event`): Nevada (nvroads.com), Idaho, Arizona,
New York, Wisconsin, North Carolina and Alaska among them. It returns
every current event in the state, typed roadwork, closures or
accidentsAndIncidents, with `IsFullClosure` when every lane is blocked.
This is where Carlin was. Each state needs its own developer key, free
with an account on that state's site, and allows 10 calls a minute.

Nevada has no WZDx feed at all, so for I-80 across Nevada the 511 events
are the only source.

### Kept as they are

The Street map's winter road conditions (roads.py, Iowa DOT's Midwest
layer) stay as they are. Closures are a second layer beside them, from
these sources.

## Where the unit is, and where it is going

The unit's position, heading and speed come from GPSD, which the Jeep
suite already runs. SITREP does not read GPSD yet; stage 1 adds it.

The route can be known three ways, from least to most work for the
operator:

1. **Ahead, from the heading.** No input. Closures within a corridor
   ahead on the road the unit is on, out to a distance set by speed
   (about two hours' driving). Right on an interstate, wrong at a turn.
2. **A list of highways.** The operator, or Scott ahead of a trip, names
   the roads and directions: "I-94 W, I-90 W, I-80 W". Matched against the
   events' road names and direction, in the states those roads cross.
3. **A destination.** A town is typed; a route is worked out. That needs
   a router: offline (OSRM or Valhalla with a map extract) is heavy for a
   Pi, and an online one is told where the unit is and where it is going.

Proposed: 1 always, with 2 when the operator gives one. 3 waits.

## Privacy: what leaves the unit

SITREP's rule for the road conditions is to ask for the whole layer,
never the area around the station, so a request does not say where the
station is. Both sources here are whole states, so that holds to the
state: the unit asks for the feeds of the states its route crosses, the
same feed everyone gets, and finds the closures on its road itself. What a
DOT learns is that someone asked for its state, as anyone checking the
roads does.

- Nothing is fetched while the unit is at home with no route.
- A 511 key identifies its account to that state on every request: the
  key is the operator's own, and the settings say so.
- DESIGN.md's *What leaves a unit* gains both sources in the commit that
  adds them.

A failed fetch keeps the last closures held, with their times, says so on
the map, and leaves a line in the log, as the road conditions do.

## The cost on a Pi

Asked for only while the unit is moving or has a route, and only for the
states ahead, every 10 minutes (WZDx feeds update every few minutes to an
hour; the 511 events every few minutes). Minnesota's WZDx is 151 KB;
Texas's and Florida's are the largest and are to be measured before they
are used. Matching closures to the road ahead is a few hundred line
segments against one corridor, on the thread that fetched them.

## Stages

### 0. Prove the sources

A tool, not a feature: fetch the keyless WZDx feeds of the states on a
test route (Brainerd to Reno: Minnesota, South Dakota, Wyoming (key),
Utah (none listed), Nevada (none)), and Nevada's 511 events with a key,
and print what each holds, its size, and its full closures. This says
which states a cross-country route can see and which it cannot, before
anything is built.

### 1. Position from GPSD

SITREP reads position, heading and speed from GPSD when there is one, and
the station's fixed position otherwise. The map follows the unit while it
moves.

### 2. Closures on the Street map

The keyless WZDx feeds for the states in view, drawn on the roads, tapped
for the state's words and times. Credits each state.

### 3. Closures ahead in the list

The corridor ahead from the heading (route 1), and the list of highways
when given (route 2). Distance along the road, nearest first. A full
closure coming onto the route chimes and is said once.

### 4. Incidents with 511 keys

The settings take a 511 key per state, kept private as the other secrets
are, and a guided step offers them for the states on the route, saying
what a key is and where to get one. Incidents and full closures join the
work zones.

### 5. The guided setup

For an operator with little training: when the unit starts moving into a
new state, SITREP offers that state's closures if it can see them, and
says plainly when it cannot ("Nevada's closures need a key; ask whoever
set up this unit"), rather than showing an empty road as a clear one.

## Open for Scott

- **The route:** heading-ahead only, or heading plus a list of highways,
  or a destination with a router (and which: offline on the Pi, or online
  and told the trip)?
- **The states asked for:** is naming the states of the route to their
  DOTs acceptable, as above?
- **The keys:** do you register the 511 keys once per unit, for the states
  you expect to drive, or should the operator be led through it?
- **The alert:** chime and say a full closure ahead, as proposed, or show
  it only?

## Sources

- Work Zone Data Feed Registry, USDOT:
  https://datahub.transportation.gov/d/69qe-yiui
- WZDx, FHWA: https://ops.fhwa.dot.gov/wz/wzdx/index.htm
- Nevada 511 events API: https://www.nvroads.com/help/endpoint/event
- Minnesota WZDx feed: https://mn.carsprogram.org/carsapi_v1/api/wzdx
- NDOT, I-80 Carlin Tunnels update, Dec. 11:
  https://www.dot.nv.gov/Home/Components/News/News/8787/395
