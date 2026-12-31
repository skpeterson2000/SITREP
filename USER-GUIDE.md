# SITREP User's Guide

SITREP shows what is happening around your station, in your region,
across the country and in the world, beside what your own radios are
hearing. This guide is for the person in front of the screen: what each
part of it means, how to make it show what matters where you are, and
what more a unit can do with a receiver or two added.

The ReadMe says how to install and start it. DESIGN.md says why each
part works the way it does. Every picture here was taken from the demo
standing at Des Moines (`./sitrep.py --demo --demo-town "Des Moines, IA"`),
with its radio made up, so you can open the demo beside this guide and try
each step. Started without `--demo-town`, the demo stands at a town picked
at random each time, and the bar says which.

**Contents**

1. [A first look](#1-a-first-look)
2. [Using it day to day](#2-using-it-day-to-day)
3. [The radio](#3-the-radio)
4. [Making it yours](#4-making-it-yours)
5. [What your unit can do](#5-what-your-unit-can-do)
6. [Adding to your unit](#6-adding-to-your-unit)
7. [When something looks wrong](#7-when-something-looks-wrong)
8. [Words used here](#8-words-used-here)

---

## 1. A first look

![The whole screen on a wide display, with its parts numbered](docs/guide/screen-wide.png)

1. **The sources.** Each feed SITREP reads has a chip on the bar, with a
   dot: green is live, amber is stale (it has not answered lately, and
   its last picture is kept), red is down. Hover over a chip, or tap it
   on a touch screen, to read why and how many events it holds. Feeds
   of one kind share a chip, "Weather 3" for the Weather Service, the
   Hurricane Center and the Joint Typhoon Warning Center, and it names
   each of them. A chip is also a button: press it and the panel at the
   left of the map shows that feed ([The feed panel](#the-feed-panel)).
   A radio chip opens the Radio tab as well.
2. **The clocks.** UTC beside SITREP's name, then your station's name
   with its local time, and the planetary K index
   (Kp) from NOAA's Space Weather Prediction Center. Kp 5 and above is a
   geomagnetic storm: HF gets worse and aurora reaches farther south.
3. **+ Incident.** Something you saw, or were told by phone or at the
   door, that no feed will carry. See [Entering an incident](#entering-an-incident).
4. **News.** Headlines from the news feeds you choose, newest first, in
   a column of their own.
5. **The map panel.** The map's ground, the radar, snow and ice, the
   remote monitor, and the audio when you have it.
6. **The tabs.** All, Local, Regional, National, Global, and Radio when
   a radio is set up, each with how many events it holds.
7. **The list.** What is happening, newest first: the radio, the alerts
   and the incidents.
8. **The pinned warnings.** The warnings that matter most where you are,
   in the bar under the map, worst first. Here, with this many meters,
   they stand above them; with fewer, they flank them.
9. **The meters**, when you have receivers: how well each one is hearing.
   Here a calibration is suggested for one of them.

That is a screen 1,400 pixels wide or more, such as a 1920 kiosk. On a
narrower one (a laptop, a 7-inch touch screen) there is no room for the
column and the bar under the map: the pinned warnings go to the top of
the list, the meters above it, and the news to a line along the bottom
that shows one headline at a time.

The map and the list show the same events. Each is a dot on the map,
colored by severity, and an alert that names counties shades them. The
dashed rings round the station mark the Local, Regional and National
distances.

### How far is "Local"?

Every event is placed in a tier by its distance from your station: Local
within 150 km (93 miles), Regional within 1,000 km (621 miles), National
within 2,500 km (1,553 miles), and Global beyond. The distance is worked
out on the unit, and your position is never sent anywhere. You can change
the distances in Settings; see [Making it yours](#4-making-it-yours).

### Out with the unit: field operations

Your station's position is the one you set, and Local is measured from
it. Take the unit out for the day and that is no longer where you are.
If the unit runs TowerWitch, SITREP hears where TowerWitch says it is,
from its GPS receiver or from a place you set there by hand, and stands
there instead:

- The dot and the rings move to the place, and Local, Regional and
  National are measured from it.
- The bar says **Field:** and the place's name where your station's name
  stands, in amber. Touch or point at it, or at the dot, for how far that
  is from your station's own position.
- Your settings are not changed. When TowerWitch has no position at all
  again (it was closed and opened), or SITREP starts again, the station
  is back at its own. A GPS receiver that loses its fix for a while does
  not send it home.

Nothing is sent: SITREP only listens, and only to a TowerWitch on the
same machine unless you name another in `[position]` in sitrep.toml,
where `towerwitch = false` switches it off.

An event with several places is ranked by the one nearest you: a warning
covering twenty counties is Local if one of them is. An event with no
place takes its source's tier: Global for space weather, whatever you
chose for a feed of your own.

### Severity

One scale for every source, and the word is always printed beside the
color:

| Badge | Color | For example |
| --- | --- | --- |
| INFO | gray | NOAA Weather Radio's weekly test, a P25 talk group's calls |
| MINOR | blue | a frost advisory, a magnitude 4 earthquake |
| MODERATE | amber | a magnitude 5 earthquake, a road closed by a fallen tree |
| SEVERE | orange | a flood warning, a magnitude 6 earthquake |
| EXTREME | red | a tornado warning over NOAA Weather Radio, a magnitude 7, a G5 geomagnetic storm |

---

## 2. Using it day to day

### Reading the list

![The top of the list: two P25 talk groups, a frost advisory, and NOAA Weather Radio's weekly test](docs/guide/list-entries.png)

Each entry gives its title, its severity, its tier, how far away it is
and in which direction, how long ago, and which source it came from, and
under that, where it is.

The list runs newest first. A P25 talk group's entry goes back to the top
each time it has a call, so whatever is on the air is always in sight.

Touch an entry and the map flies to it and opens its popup.

### The pinned warnings

![The bar under the map on a unit with P25 meters alone: the pinned warnings either side of the meters, and an earthquake the operator follows](docs/guide/pinned-row.png)

Some warnings matter for hours, and should never be lost under the
traffic: anything severe or extreme inside the Regional ring, and
anything moderate inside it that is a hazard to the people round you
(weather, a NOAA radio alert, an earthquake, a volcano, an incident), so
the advisories and statements for the counties round you as well as your
own. A tropical storm or hurricane whose forecast cone or wind field
takes in your station counts as Local, wherever its center is. These are **pinned**
for as long as they are live.

On a wide screen they leave the list for the bar under the map, on every
tab, worst first. Each card gives the severity, how far and how long ago,
and the National Weather Service's own line on what it is about.

Touch a card and the map moves to the alert, showing the whole of its
area, and a **detail card** opens on the left of the map with what is
known of it: for an earthquake its magnitude, depth, shaking, felt
reports and the tsunami flag; for a weather alert when it starts and
ends, what, where, when and the impacts, its gusts and hail, and what to
do; for a tsunami bulletin its level and the warning center's forecast;
for a disaster its size and how long it has run. The **✕** on the card,
or Escape, closes it. **Details**, in the popup of any entry in the list
or on the map, opens the same card.

- **Beside the meters.** The meters stand in the middle of the bar, and
  the warnings either side of them, two to a side: the worst at the top
  left, the next at the top right, then the two under them. The bar is
  no taller than the meters make it.
- **Above the meters**, when the meters leave too little room either
  side (a SongBird needle and a calibration card beside the P25 meters, as
  in the demo's first picture): the warnings stand in a row over them,
  read left to right.
- When there are more than fit, the last card says "+3 more": touch it to
  see them all, the bar growing to hold them, and **Fewer** to put it
  back.

On a narrower screen they stay at the top of the list, newest first,
marked PINNED.

#### When your own area is under a watch or warning

While a weather watch or warning is in effect anywhere inside your
Local or Regional ring, it takes the place of the distant ones. The
Weather Service's alerts beyond the Regional ring, and the world's
weather warnings, are set aside: off the map, out of the list, and not
counted on the tabs. The remote monitor does not interrupt for them
either. What is left on the map is your own area's weather.

A line at the top of the list says so, "Your area is under a Winter
Storm Warning and 2 more. 854 weather alerts farther off are set
aside.", with a **Show** button that brings them back and a **Set
aside** to put them away again. They come back by themselves when your
area is clear.

A display opened with `?far=on` in its address never sets them aside
(see [Setting a display from its address](#setting-a-display-from-its-address)).

Only weather alerts are set aside. A distant earthquake, a tsunami
bulletin, a hurricane or typhoon with its track, anything you follow and
anything near a place you follow all stay. An advisory or a statement
for your area is not a watch or a warning and sets nothing aside.

On a wide screen, a tab whose alerts are all on the bar under the map
says "The 3 alerts here are on the bar under the map." where the list
would be empty.

#### The world's worst, and following an event

Two more things are kept in sight with them, wherever in the world they
are:

- **The world's worst**, by themselves: an earthquake of magnitude 7 or
  more, a volcano or disaster at its highest level, and a tsunami
  Warning, Advisory or Threat. Their cards come after the warnings near
  you. An earthquake of magnitude 7 or more stays for a week from when
  it struck, and one of magnitude 6 or more stays on the map and in the
  list for two days, where a smaller one is gone after a day. The
  magnitude is the USGS's; another country's agency may give another.
- **Anything you follow.** Touch an event, and **Follow** in its popup
  puts it on the bar, marked FOLLOWED, for a week. It stays even after
  its feed stops listing it (an earthquake leaves the USGS's list after
  a day); its card then says it is no longer in its feed.

Each of these cards has an **✕**. On a followed event it stops following;
on one of the world's worst it takes it off the bar, and it stays off
unless you follow it. A warning near you has no ✕: it leaves when it
ends. What is followed belongs to the unit, so every display shows the
same cards, and any display can follow or stop.

### Choosing how far to look

![The Local tab: the map framed on the Local ring](docs/guide/tier-local.png)

Each tab frames the map on its ring: Local, Regional and National fit
their ring round the station, Global shows the world, and All goes back
to the opening view. A tab takes in the nearer tiers too: Regional is
everything within the Regional ring, Local included.

The radio's entries (GhostNet, P25, NOAA Weather Radio) stay in the list
on every tab, since they are what is happening round the station now. In
the picture above, the Local tab's list still shows a GhostNet message
from 136 miles away.

The **Radio** tab is the radio and the pinned warnings, and nothing else:
the tab for a display beside a radio desk. On a wide screen its list is
the radio alone, with the pinned warnings in the bar under the map.

![The Radio tab](docs/guide/radio-tab.png)

Each display remembers its tab and where its map was left, through a
reload, a restart and a reboot.

### An event's popup

![A flood warning's popup on the Regional map](docs/guide/alert-popup.png)

Touch a dot, a shaded county or an entry in the list, and the popup
gives the whole of what the source said, where, when, and a link to the
source's own page. On a unit set up to send reports, it also has
**Report on GhostNet**; see [Passing it on](#passing-it-on-reporting-on-ghostnet).

### Weather alerts on the map

![Six made-up alerts round Des Moines: snow and ice, wind, cold, flood and fog, each its own color, with the key at the foot of the map](docs/guide/alert-kinds.png)

A National Weather Service alert inside your Regional ring is drawn over
the counties it covers, or over its own outline when it has one (a
tornado, severe thunderstorm or flash flood warning). The alerts NOAA
Weather Radio sends, heard by the Receiver, are drawn the same way. Two
things can be told from across the room:

- **What kind of weather** is the color the area is filled with, one of
  eight:

  | Color | Kind | Alerts such as |
  |---|---|---|
  | Yellow | Thunderstorm, tornado | Tornado Warning, Severe Thunderstorm Watch |
  | Ice blue | Snow and ice | Winter Storm Warning, Blizzard Warning, Freezing Rain Advisory |
  | Green | Flood | Flood Warning, Flash Flood Warning, Flood Watch |
  | Sand | Wind | High Wind Warning, Wind Advisory |
  | Violet | Heat and cold | Extreme Cold Warning, Heat Advisory, Freeze Warning, Frost Advisory |
  | Pink | Fire weather | Red Flag Warning, Fire Weather Watch |
  | Pale grey | Fog, smoke, dust | Dense Fog Advisory, Air Quality Alert |
  | Teal | Coast and water | Small Craft Advisory, Coastal Flood Advisory, Hurricane Warning |

- **How strong** is the outline. Its color is the alert's severity, the
  same colors as every badge on the screen. A **warning** has a heavy
  line and the deepest fill, a **watch** a dashed line, an **advisory** or
  a statement a thin line and the lightest fill.

Each kind also has a symbol, on a badge in the middle of the alert's
area and beside the severity in the list, so the kind never rests on
color alone. Where the Weather Service gave a figure (snow, a gust, a
wind chill), the badge carries it after the symbol.

The **key** at the foot of the map lists only the kinds drawn on it at
the moment, and goes away when there are none. An alert that fits none of
the eight, such as a Special Weather Statement, is drawn faintly in its
severity's color, with no badge. Alerts outside the Regional ring stay
dots in their severity's color until you choose one.

### A storm's track, cone, wind field, warnings, surge and flooding map

![Hurricane Milton off Yucatan, its wind field round it, the dots of where it has been behind it, its forecast track and cone across Florida, and the popup of the point four days ahead](docs/guide/storm-track.png)

A tropical depression, tropical storm or hurricane in the Atlantic or the
eastern or central Pacific comes from the National Hurricane Center with
its forecast, and SITREP draws all of it:

- **The storm** is where its center is now, marked with its highest
  sustained wind, "165 mph", in your units. Its entry in the list gives
  its wind, which way it is moving and its pressure; its detail card adds
  each forecast position.
- **The track** is the line from the storm through its forecast points,
  12 hours ahead, 24, 36, 48, 60, 72, and then 4 and 5 days. Each point
  wears the Hurricane Center's letter for what the storm is forecast to
  be there: **D** a depression, **S** a tropical storm, **H** a
  hurricane, **M** a major hurricane (category 3 and up). A hollow point
  is the storm after it is no longer tropical. Touch a point for its time
  and its wind.
- **Where it has been** is the thinner, fainter line behind the storm,
  with a small dot for its center every six hours since the Hurricane
  Center first followed it, often a day or two before it had a name.
  A dot is in the color of the storm's strength then, and hollow where
  it was not yet, or no longer, a tropical cyclone. Touch one for the
  hour, the wind then and what the storm was, "180 mph, category 5
  hurricane". These are the forecasters' working positions, and the
  Hurricane Center revises them after the season. Opening the storm's
  detail card still turns the map to its forecast, not to the ocean it
  has crossed.
- **The cone** is the dashed outline round the track. The Hurricane
  Center draws it so that the center of the storm stays inside it about
  two times in three. It is where the center may go, not how big the
  storm is: wind, rain and surge reach well outside the cone, and a
  place outside it is not thereby safe.
- **The wind field** is how big the storm is now: the shaded shapes
  round its center, where the Hurricane Center has the wind at that
  advisory's hour. The widest is tropical-storm force, 39 mph or more;
  inside it 58 mph or more; and at the middle hurricane force, 74 mph
  or more. Touch one for its wind and how far from the center it
  reaches, and the detail card says the same in the advisory's words,
  "hurricane-force winds out to 30 miles". Each shape is the farthest
  that wind reaches in each quarter of the storm, so not every place
  inside has it. A depression has no wind field.
- **The forecast wind field** is drawn when you touch a forecast point:
  the same three winds as the Hurricane Center forecasts them for that
  hour, dashed, round the point, and the popup says how far each
  reaches, "39 mph or more out to 205 miles". It is there while the
  popup is open and gone when it closes, since eight of them at once
  would bury the map. It is where the wind would be if the center is
  where the point is, and the cone is the reminder that it may not be.
  The detail card gives each point's reach as well.

![Milton's wind field close up: tropical-storm force, 58 mph and hurricane force, with the popup of the hurricane-force winds, and the warnings on Yucatan's coast under it](docs/guide/storm-wind.png)

- **The watches and warnings** are the bands along the coast ahead of
  the storm, the Hurricane Center's own and in its colors: a hurricane
  warning red, a hurricane watch pink, a tropical storm warning blue, a
  tropical storm watch yellow. A hurricane's band is wide and a tropical
  storm's narrower and over it, because a coast is often under one of
  each. A warning means those conditions are expected there, a watch
  that they are possible. They are drawn on any country's coast, which
  the Weather Service's alerts are not: Mexico's, the islands'.
- **The storm surge warning and watch** are the land shaded behind
  those bands on a US coast: magenta where a storm surge warning is in
  effect, a danger of life-threatening flooding from rising water
  within 36 hours, and lilac for a watch, a possibility within 48. The
  shape is the Hurricane Center's, coarse, a few kilometers to a step.
  It says a coast is at risk, not which streets: for that, your
  county's evacuation zones.
- **The storm surge** is drawn where the storm threatens a US coast:
  the Hurricane Center's forecast of the highest water, each stretch of
  coast a thin line edged in black down the middle of the warnings'
  bands, and each bay its outline. The
  color is the height, the Hurricane Center's own: blue to 3 feet,
  yellow over 3, orange over 6, red over 9, purple over 12. Touch the
  coast anywhere and the popup answers for that spot: each watch or
  warning there, the surge's and the wind's, and the surge's height and
  name, "Anclote River, FL to
  Englewood, FL, 10 to 15 ft". The detail card lists them all, the highest first, as
  the advisory does. The height is above ground: the water could reach
  it somewhere in that area if the peak surge comes at high tide. A
  bay's outline is rough, enough to tell which water is meant and no
  more.
- **The flooding map** is the Hurricane Center's Potential Storm Surge
  Flooding Map: where on that coast the surge could put water on dry
  ground, block by block, and how deep. It appears by itself when you
  zoom in on a coast whose storm has one, from about the width of a
  county in, with its key at the foot of the map: blue more than 1 foot
  above ground, yellow more than 3, orange more than 6, red more than
  9, and gray for tidal wetland and leveed areas, where no depth is
  drawn. The bays' rough outlines and the warning's shading stop being
  filled in while it is in sight, and come back when you zoom out.

  It is the Hurricane Center's reasonable worst case, not its forecast
  of what will happen: at each place, water that deep has about a 1 in
  10 chance of being exceeded. It is a guide to where surge flooding
  could occur. **Your local officials' evacuation orders come first,
  whatever the map shows.**

  The whole map is 50 MB an advisory, so SITREP asks only for the part
  on your screen, a few KB a piece, and nothing until you zoom in.

![Milton's watches and warnings and its storm surge forecast along the coast of Florida, with the popup for Jacksonville's coast: a storm surge watch, a hurricane watch and two surge heights](docs/guide/storm-surge.png)

![The point 36 hours ahead touched: Milton's forecast wind field round it in the Gulf, dashed, and the popup lifted clear of it](docs/guide/storm-forecast-wind.png)

![Tampa Bay zoomed in: the Hurricane Center's flooding map for Milton, red where water could be more than 9 feet above ground, with its key](docs/guide/storm-flooding.png)

**Typhoons and cyclones.** West of the date line and south of the
equator the storms are not the Hurricane Center's. SITREP has them from
the Joint Typhoon Warning Center (JTWC), the US Navy's and Air Force's:
the typhoons of the western North Pacific, and the tropical cyclones of
the Bay of Bengal, the Arabian Sea, the South Indian Ocean and the
South Pacific. Each is drawn as a hurricane is, with these differences:

- **The danger swath** is in the cone's place: a shaded outline with a
  dotted edge. JTWC has no cone. The swath is where winds of
  tropical-storm force could be found as the storm passes, from its
  forecast track, its forecast size and JTWC's past track errors. So
  unlike the cone it does speak of the wind, and it is wider.
- **The forecast points** are lettered T for a typhoon, C for a
  tropical cyclone, S for a tropical storm and D for a depression, and
  named as JTWC names them, with no category: JTWC gives none. A point
  where the storm is forecast to have dissipated or to be extratropical
  is hollow and says so.
- **The wind field**, now and at each forecast point, is the same three
  winds. JTWC gives how far they reach over open water only.
- **Where it has been** is drawn as a hurricane's is, from JTWC's own
  positions, each named as JTWC names that wind.
- **The satellite fix** is the white ring a little way from the storm's
  marker, on a dashed line from it. A warning's position is three hours
  old when JTWC issues it and stands for six more. Between warnings
  JTWC's analysts fix the center on a satellite picture about every
  three hours, and the ring is the newest of those: touch it for its
  hour, its position and the satellite. It is one reading of one
  picture, not the position JTWC warns on, so the storm's marker, its
  wind field and its forecast stay where the warning put them. SITREP
  looks for a newer fix every half hour. Where JTWC has also put out
  its own 3-hour position update, which it publishes only as a picture,
  the detail card says so, gives its hour and links to it. Zoomed out
  to the whole storm the ring is under the storm's own marker; it shows
  from about the width of a state in.

![Super Typhoon In-fa close up: the white ring of its satellite fix west of its marker, touched, with the hour, the position and the satellite](docs/guide/storm-fix.png)
- **There are no watches, warnings or surge.** Those are each
  country's own weather service's to give, and JTWC's are not they: the
  card says so, and links to JTWC's warning. Where the country's
  warnings are in the world's weather warnings, SITREP has them there.

![Super Typhoon In-fa east of the Marianas: its danger swath across the islands, its wind field round the center, the dots of where it has been behind it, and the point 60 hours ahead touched](docs/guide/storm-typhoon.png)

A storm whose cone or danger swath takes in your station is yours, however far off it
still is: it is Local, pinned, and the Monitor shows it. So is one whose
wind field has reached you, and one whose cone or wind field takes in a
place you follow, which wears that place's name. The distance beside it
is still how far its center is now.

The forecast is the Hurricane Center's newest advisory, or JTWC's
newest warning, every six hours
while a storm lasts, and SITREP asks for it every ten minutes. The
Weather Service's own hurricane and tropical storm watches and warnings
for a coast arrive as weather alerts, as before, and shade their
counties. When no storm is out there, there is nothing to see: the
feed is quiet from December to May most years.

### The map panel

![The map panel](docs/guide/map-panel.png)

Each switch is this display's own, and remembered by it. The switches
are folded to one button at the top right of the map that says what is
on, for example **Map  Dark · Snow · Rotate**, so they cover none of the
map until they are wanted. Tap it to open the switches, as the figure
shows them; tap the map, or the button again, to fold them. They fold by
themselves after 30 seconds.

- **Map: Dark or Street.** Dark is the default. It is drawn from map
  files that come with SITREP, so it works with no internet at all.
  Street is OpenStreetMap, with towns and roads, and needs the internet.
- **Radar: Off or On.** The weather radar, on the Dark map.
- **Snow: Off or On.** Snow cover and sea ice, on the Dark map.
- **Clouds: Off or On.** The clouds over the lower 48, on the Dark map.
- **Temps: Off or On.** The forecast temperature over the lower 48 and
  southern Canada, on the Dark map.
- **Wind: Off or On.** The forecast wind, as arrows, on the Dark map.
- **Rotate: Off or On.** Shows the maps chosen in Settings in turn; see
  [Showing the maps in turn](#showing-the-maps-in-turn).
- **Monitor: Off or On.** The remote monitor, below.
- **Reach**: a slider with four stops, how far out the monitor reaches.
- **Audio** and a **station's frequency**, when your unit has them; see
  [The radio](#3-the-radio).

#### The radar

![The radar on the Regional map](docs/guide/radar.png)

Over the lower 48 the radar is the National Weather Service's, drawn
from NOAA nowCOAST, and colored by what is falling: green to red is
rain, and blue to white is snow. The line under the switch
says whose picture it is and how old. Zoomed out past the US, or outside
it, the picture is RainViewer's, from around the world.

The radar is fetched only while a display shows it, so leave it off on a
unit with a slow or metered connection.

#### Snow and ice

![Snow cover and sea ice](docs/guide/snow-ice.png)

The US National Ice Center's daily analysis of snow cover and sea ice,
across the northern hemisphere. It changes once a day.

#### Clouds

![The clouds round Des Moines, the rotation stopped on them](docs/guide/clouds.png)

The clouds come from the GOES weather satellites' infrared picture, a
new one every five minutes, so they show by night as well as by day.
Infrared sees how cold a cloud's top is, and the colder the top, the
higher the cloud. SITREP shades them in three kinds: **low** in grey,
tops warmer than about -20 C, fog and stratus and the lower decks;
**middle** in white; and **high** in pale blue, tops colder than about
-40 C, cirrus and the tops of storms.

They are drawn in relief, lit as if by a low sun in the northwest: the
higher a cloud's top, the taller it stands, its sunward side brighter,
its far side darker, and its shadow laid on the lower cloud and the
ground to its southeast. The light is the map's, the same at any hour,
and not where the sun is. How strong the relief is, or none at all, is
**Cloud relief** in Settings.

Ground is left out where the satellite sees it about as warm as the air
there, so snow on a cold clear night is not drawn as cloud. The other
side of that: fog or a low deck about as warm as the ground under it
cannot be told from the ground, and may not be drawn. The clouds stop at
50.5 degrees north, the top of the satellites' picture of the US.

#### Temperature

![The forecast temperature from Iowa into Canada, the NWS's meeting Environment Canada's at the border](docs/guide/temperature.png)

The National Weather Service's forecast air temperature, in its own
colors, a degree a step. It is a forecast, not a measurement: the line
on the map says which hour it is for, the nearest one the NWS has made.
On a unit set to kilometers the key reads in Celsius.

The NWS forecasts only the US. Beyond it (Canada to 60 degrees north,
Mexico and the sea) the map is filled from Environment and Climate
Change Canada's forecast for the same hour, painted in the same colors,
so one key reads both. Theirs is on a grid about 20 km apart, coarser
than the NWS's 2.5 km, so it is smoother; where the two forecasts meet
at the border they can differ by a degree or two.

#### Wind

![The forecast wind round Des Moines](docs/guide/wind.png)

Environment and Climate Change Canada's forecast wind, 10 meters above
the ground, for the hour nearest now, over the US and southern Canada.
Each arrow points the way the wind is blowing, and its color is the
speed, in mph, or km/h on a unit set to kilometers; a ring is calm. The
arrows are drawn by your display, a finger's width apart, so they stay
sharp and as many at any zoom.

The wind map moves: white streaks drift across it the way the wind
blows, each as fast as the wind is where it is, so a 40 mph wind crosses
the screen four times as fast as a 10 mph one, and a calm patch has none.
The pace is the same at any zoom; it shows which wind is stronger, not
how long the air takes to cross the map. **The wind map in motion**, in
Settings, switches the streaks off and leaves the arrows.

All of these are fetched only while a display shows one: the clouds
about 200 KB every five minutes, the NWS's temperature about 600 KB
every half hour, and Environment Canada's temperature (about 280 KB)
and wind (about 560 KB) once an hour.

#### Showing the maps in turn

With Rotate on, the display shows its maps one after another on the
Dark map: the radar, then the clouds alone, then the temperature alone,
then the wind, each for 20 seconds. Settings chooses which maps and how long, for every
display of the unit; Rotate is each display's own. The caption at the
top of the map says which map it is, how old, where it is in the turn,
and gives the key.

A touch, a scroll or a key holds the rotation for a minute, so whatever
you were looking at stays put. So does an alert the monitor is showing,
an event's popup, or a dialog. **Hold** keeps the map where it is until
you press **Go on**. If the map you wanted has gone by, the **‹** beside
its place in the turn brings back the one before, and **›** shows the
next; the map you stop on stays until **Go on**. With Rotate off, the map shows the panel's switches
again, as you left them.

![The roads map in the turn, for a made-up winter storm warning](docs/guide/roads-turn.png)

The **roads map** is not one of the standard maps. It joins the turn only
while the roads near you call for it: a winter storm, blizzard, ice,
freezing rain or drizzle, snow squall, dense or freezing fog, or flash
flood alert from the National Weather Service inside your Regional ring,
or a highway in that ring reported Completely Covered or worse. It comes
up next when it joins, goes first in every turn after that, and stays
twice as long as the others. The caption says what brought it in, the
nearest alert first, and gives the road key. When the alerts end and the
roads clear, it leaves the turn by itself. It draws the same state DOT
reports as the Street map, on the Dark map where you are. Turn it off in
Settings if you never want it.

#### The Street map, and the roads

![The Street map round Des Moines, with winter road conditions](docs/guide/street-roads.png)

On the Street map, SITREP draws the state DOTs' winter road reports for
Iowa, Minnesota, Wisconsin, Illinois, the Dakotas, Nebraska, Kansas and
Missouri: each highway colored by its condition. Touch a road for its
report. The whole region is asked for, never just the roads round you,
and only while a display shows the Street map, or rotates with the roads
map chosen.

#### The remote monitor

For a display that nobody is watching closely: a wall screen, a kiosk in
the hallway. With Monitor on, an alert that arrives off the map is shown
for 20 seconds: the map flies to it, its popup opens, a soft two-note
tone sounds, and if the unit has a voice set up it reads the alert's
type and place aloud. A weather alert usually names its counties and no
state, so the voice adds it: "Frost Advisory. Marion; Baxter; Fulton; and
19 more areas, in Arkansas". Then the map goes back to where it was. Several
are shown one after another, the worst first.

Four alerts open with a sound of their own in place of the tone, each
different. Then the voice reads the alert, and the sound comes once
more to close it (a unit with no voice sounds it once). Touching the
screen, or Ignore, stops it:

- **A tsunami**, a siren that rises and falls: a warning center's Tsunami
  Warning, Advisory, Watch or Threat message, and the Weather Service's
  or NOAA Weather Radio's for a coast. The statement that an earthquake
  brings no tsunami is listed quietly and gets neither.
- **A tornado**, a siren that rises and holds: a Tornado Warning in the
  Local or Regional ring, or at a place you follow. One farther off gets
  the tone, and a watch always does.
- **An earthquake**, a low rumble under three falling notes: magnitude 5
  and up in the Local or Regional ring or at a place you follow, and
  magnitude 7 and up anywhere.
- **An order to act now**, two notes in turn, high then low: an
  Evacuation Immediate, a Shelter In Place, Civil Danger, Law
  Enforcement, Hazardous Materials, Nuclear Power Plant, Radiological
  Hazard or Fire Warning, or a Civil Emergency Message, in the Local or
  Regional ring or at a place you follow. A missing child, a 911 outage
  and a Local Area Emergency get the tone.

Each of the four is on to start with. **Sirens**, in Settings, has a
switch for each: one switched off gets the tone, like any other alert.
**Try**, beside each switch, plays that siren once on the display you are
at, whether or not the Monitor is on, so you know each by ear before the
day it means something. It reads **Stop** while it sounds.

A warning center's bulletin is placed at its earthquake, not on the
coasts it warns, so on a unit near a coast leave the Monitor's reach at
Global to be sure of it.

What it shows: anything severe or extreme anywhere, anything moderate
within the Regional ring, and every incident entered by hand. Minor and
info alerts never, or the coastal small craft advisories would keep the
map touring all evening.

**Reach**, the slider under the switch, sets how far out it looks:
**Local**, **Regional**, **National** or **Global**, the same rings as
the tabs. At Local it shows only alerts that arrive inside your Local
ring; at Global, anywhere in the world, which is where a display starts.
The line under the slider says how far that is. Whatever the stop, it
still shows your own incidents and any alert at a place you follow. The
slider changes only what the monitor visits: the tabs and the list show
everything they did.

A weather alert is shown with its maps. The words of its title choose
them: a blizzard or winter storm the radar, the wind and the temperature;
a tornado, severe thunderstorm or flood the radar and the clouds; a
hurricane the radar, clouds and wind; a wind warning the wind and the
radar; a cold or heat alert the temperature and the wind. Each map is up
for at least 10 seconds over the alert's place, the caption saying which
map and which alert, and then the map goes back to where it was. A
weather alert is shown this way even when its place is already on the
map. Clouds, temperature and wind are on the Dark map; on Street the
radar alone.

While an alert is shown, a bar at the foot of the map names it, with two
buttons:

- **Ignore** ends this visit: the next alert waiting is shown, or the
  map goes back. After a weather alert it asks "Ignore updates for this
  storm too?" Yes, and for 12 hours the storm's later alerts (the same
  kind of weather in a county it has touched, or within 250 km of it)
  are not shown or read aloud, the storm followed as it moves; they stay
  in the list and on the map. Under the **Map** button a line says each
  storm being ignored and until when, with **Stop**. No, or no answer in
  30 seconds, and its later alerts are shown as they come.
- **Monitor off** turns the Monitor switch off, until you turn it on
  again under the **Map** button.

Touch the map while an alert is shown and the visit ends there, so you
can look around. Leave it untouched for three minutes and the map goes
back to the view you had. Touch anything else (a chip, the panel, the
list) and the map goes back at once.

The monitor does not take the map to weather far away while your own
area needs it: while it is under a watch or warning, while the state
reports roads near you covered, or while any weather alert of moderate
severity or more is inside your Regional ring, a Special Weather
Statement of slick travel among them. The far alerts stay in the list.

Touch the map, and the visit ends where it is. A reload, a restart of
SITREP or a reboot sets off no round of visits: only alerts that arrive
afterward are shown.

### The feed panel

The panel at the left of the map shows one feed at a time: the one whose
chip you pressed on the bar. It shows the news until you choose another.

- **Choosing a feed.** Press a chip: Quakes, Weather, a radio, News. The
  panel lists what that feed holds, newest first, each with how far off
  and how old it is. Weather is listed nearest first instead, so the
  alerts close to you head the panel whatever is arriving elsewhere. Press an entry and the map goes to it, as pressing
  it in the list at the right does. The news is listed as below.
- **Telling which feed it is.** The chip you chose is lit in a color for
  its kind (weather blue, earthquakes, volcanoes and other disasters
  orange, space weather violet, the radios teal, news white), the tag at
  the panel's top names the feed in the same color, and the panel's top
  edge carries it. The dot on a chip is still the feed's own health.
- **All quiet.** A feed with nothing in it says so, and says if the feed
  itself is stale or down.
- **Staying or hiding.** The control at the panel's upper right reads
  **Stays open**. Press it and it reads **Hides when quiet**: after ten
  minutes with nothing new in the feed and no touch, the panel is put
  away and the map takes its room. The chip stays lit, with a dashed
  ring. Something new in the feed brings the panel back, and so does
  pressing the chip.
- **Putting it away by hand.** Press the lit chip while the panel is
  open; press it again to bring it back.

Each display keeps its own choice of feed and of staying or hiding. On a
screen narrower than 1,400 pixels there is no room for the panel, and
the line along the bottom follows the chosen feed instead, one entry at
a time. A long feed shows its newest 40 here; the rest are in the list.

**Quakes puts the world on the map.** While the Quakes panel is open,
the map shows the whole world once, with every earthquake the feed
holds, wherever it is, and nothing else. Each is a dot in the color of
its severity. A dot flashes when the earthquake struck in the last hour,
blinks slowly when it struck in the last 6 hours, and is steady when it
is older. Press an entry in the panel to read it where it is. Press
another chip, or put the panel away, and the map goes back to the view
you had; if you chose a tab meanwhile, to that tab's view. The list at
the right keeps to its tab the whole time.

**The panel goes to what is being shown.** Press an event in the list,
in the pinned row or on the map, and the panel opens on that event's
feed with its row marked. When the monitor shows a new alert it does the
same, and puts the panel back as it was when the visit ends. An alert
that arrives while the panel has put itself away brings it back on that
alert's feed, even with the monitor off.

### The news

![Every headline held, opened from the news column](docs/guide/news-dialog.png)

Headlines from the news feeds you choose are kept out of the list and
the map, which are for the warnings, the incidents and the radio. They
have a column of their own at the left of the map, each under the name
of the station it came from. Touch a headline, or the column's head, to
see every headline held, with its summary and a link to the story.

SITREP files the news by story. Every station's report of a story, and
each update that follows, goes under that story, so you read the whole of
it in one place. In the column a story is its newest headline, and under
it what is filed there: "3 reports · 3 outlets · since 06:27". Touch it
and the window shows the story's tree: every report, oldest first, with
its station, the time it was written, its summary and its link.

A story stays open for updates for three days after its last report,
though a feed drops its headlines sooner. A follow-up tomorrow is filed
under today's story and shown with the earlier reports.

SITREP decides which reports are one story by the words they share (a
rare word counts for more than a common one), and by a street, highway,
neighborhood or person's name that both give. It can be wrong. Each
report in a tree has **Not this story**: press it and that report becomes
a story of its own, and is never filed under that story again. There is
no way yet to put one back.

Stories two or more stations carry come first, newest at the top, since
what two newsrooms report is more often something that happened. A story
only one station carries follows, dimmed, and is not hidden: a crash
near you may be one station's alone. With a single news feed nothing is
dimmed.

On a screen narrower than 1,400 pixels the column would leave the map too
little room, so the news is a line along the bottom instead, one headline
at a time, stepping to the next every 9 seconds. Touch it for the same
list.

A local TV or radio station is often first with a crash closing the
highway or an outage, but most of its feed is sports and politics. You
can keep a feed to its breaking news; see [Your own feeds](#your-own-feeds).

### Entering an incident

![The New incident form, half filled](docs/guide/incident-form.png)

**+ Incident** opens a form for something you know of that no feed will
carry: a tree across the road, a fire seen from the window, a report that
came by phone.

- **Type**, **What happened**, and **how it is known**: witnessed, or
  received from someone, who must be named.
- **Where**: touch the map (the form leaves it live), or type a grid
  square or a latitude and longitude. It may be left blank.
- **Severity** and **Seen at**, which is now unless you change it.

It is ranked by distance like any event, and stays on the map until you
close it or two weeks pass untouched. The unit keeps every incident,
open or closed, with each change to it. Saving sends nothing anywhere.

Entering incidents is for the unit's own screen. To let another display
enter them, add its address to `[incidents] allow_from` in sitrep.toml.

### The Mixer: how loud each sound is

![The Mixer dropped down from the top bar: sliders for all sound, alerts, the scanner and the receiver](docs/guide/mixer.png)

**Mixer** in the top bar drops down a slider for each kind of sound this
display makes. Press it again, or anywhere else, to put it away.

- **All sound** is everything this display plays, turned up or down
  together.
- **Alerts** is the tone that announces an alert and the voice that
  reads it.
- **Scanner** is the P25 calls and the spoken names that open them. It
  is there on a unit that plays them.
- **Receiver** is whatever the Receiver is tuned to, played through
  SongBird, on a unit that has one. It is the same level as the volume
  slider in the Receiver window: move either and the other follows.

The levels are this display's own, and each display keeps its own: the
kiosk in the truck can be loud and the laptop on the desk quiet. They
go on top of what the unit sets for everybody, so a unit whose alerts
are set louder than the rest (`alert_level`, under
[A voice for the monitor](#a-voice-for-the-monitor)) stays that way at
any setting here.

A slider all the way down reads **off**. With All sound or Alerts off,
this display will not sound an alert, and the button says so in amber,
"Mixer: alerts off", for as long as it is so. The alert is still on the
map and in the list.

### Passing it on: reporting on GhostNet

![The Report on GhostNet dialog](docs/guide/report-dialog.png)

A unit with a transmitter and a licensed operator can pass an event on
over GhostNet, the JS8Call net, through GHOST. The dialog suggests a
short line, ending in WITNESSED or PER whoever it came from; you may
change it before sending. It counts the characters and the frames it
will take, and how many reports have gone this hour.

Nothing is sent until a person presses **Send**.

SITREP is **receive-only** until you change that by hand in sitrep.toml,
and the bar says RX ONLY: no Report button, nothing that can transmit.
The Settings dialog cannot change it.

### Suggestions

Now and then, a suggestion appears for two minutes: something missing
that would help, such as a station position, a local news feed, or a
source that is down. **Not now** puts it away for a day, and **Don't show
this again** for good. On the unit's own screen, **Set it here** opens
Settings at that part, with the rest locked so a stray touch on the map
cannot move your station. A unit with everything set up shows none.

---

## 3. The radio

The radio is what sets a unit apart from a web page. When the internet
is down in the weather that matters, a NOAA Weather Radio receiver still
hears the warnings, and JS8Call still hears GhostNet. Each radio source
is off until you set it up; [Adding to your unit](#6-adding-to-your-unit)
says what each takes.

### NOAA Weather Radio

With SongBird keeping a watch on your NOAA Weather Radio station, each
alert's SAME header (the burst of data before the spoken warning) becomes
an event, placed by county, with no internet at all. The same warning
often arrives from the internet too, as an NWS alert: both are shown, so
you can see which came first.

### GhostNet

GhostNet messages heard by your own JS8Call, through GHOST, are placed
by the sender's grid square.

### P25: who is talking

With OP25 decoding a P25 trunked system, each talk group with calls in
the last half hour has an entry: how many calls, the agency, and where
it serves when that is known. An emergency button press is shown at
once. A talk group whose calls are all encrypted says so.

### P25: hearing the calls

With Switchboard beside OP25, the **Audio** switch in the map panel
plays the calls on this display as each one ends, one conversation at a
time, so a reply is not cut by another agency's call. The now-playing
line above the list shows the call playing.

- A call with the emergency flag plays next, ahead of everything else.
- You can rank the agencies: fire and EMS first, then law, for example
  (`[sources.op25] tiers`, in sitrep.toml).
- On a busy day, when two or more talk groups are each at three times
  their usual together, the list names it as an incident, and their calls
  play first.
- A display never falls more than 10 minutes behind. A call that would
  is saved rather than played, and a line under the now-playing line
  says how many: touch it for the list, and touch a call to play it.
- An alert's tone and voice wait for the call that is playing, and the
  calls wait for the alert.

**Play log**, at the top of the page, opens a chart of what this unit's
displays played each hour: which conversations were heard whole, which
were broken and why, and how far behind the air the calls ran.

### The scanner page, for phones and laptops

Anyone on your network can watch and hear the P25 calls from a phone or a
laptop at `http://<the unit>:8096/`: the site, what is on the air, the
calls lately, newest first, and a **Listen** button. A browser plays
nothing until somebody presses something, so sound starts with Listen.
Touch a call to hear it next.

Only that page is served there. Nothing else of SITREP can be reached
from it: not the map, not Settings, not your station.

### The Receiver: a station to listen to

With a SongBird of its own, the unit has a **Receiver**: a radio it can
tune and play on every display. It is not only for broadcast. It tunes
whatever the connected device can receive, from 0.5 to 6,000 MHz in any
of SongBird's modes: a broadcast station, a weather channel, a repeater,
the air band, shortwave. Its row in the map panel is named
by its frequency. Each display turns it down under the P25 calls and the
monitor's alerts, and brings it back after.

The **Receiver window** above the meters names the station it is tuned to (by its RDS name
when it sends one), its frequency and mode, and a lamp: green playing,
amber turned down for a call, red not playing, with the reason. Its
switch says what a press does: a green **ON** while the station is off,
a red **OFF** while it plays. Its volume is this display's own, and is the Mixer's Receiver. Tuning changes the station for every
display, so it is for the unit's own screen.

On that screen, the stations you saved in SongBird have a button each, up
to six, under the tuning controls: one tap tunes to it, and the button
of the station playing is outlined in green. They also come first in the
Memories list, above the channels SongBird starts with.

### The meters

![The receiver meters: P25 channels in the middle, SongBird's at the right](docs/guide/meters.png)

A needle for each receiver, how well it is hearing:

- **P25 channels**, one card for each of the site's frequencies, marked
  QUALITY: how cleanly OP25 decodes whichever of its channels is on it
  (the MER, in dB). In the green, above 21 dB, it decodes everything;
  in the amber, 15 to 21, it starts to miss; noise alone reads about 12.
  The control channel is marked CC. A voice channel waiting for a call
  says monitoring, and a frequency none of OP25's channels is on is
  dimmed and says off.
- **SongBird**: how far the signal stands above the noise (S/N, dB), with
  the frequency and mode. Above 10 dB, in the green, is easy copy on
  SSB. With GhostNet on, what JS8Call has decoded
  lately is under it.

On a wide screen the meters stand in the middle of the bar under the
map, with the pinned warnings beside them or above them. On a narrower
one they sit above the list, three to a row.

### Calibration suggestions

![The calibration card on the unit's own screen](docs/guide/calibrate-unit.png)

When a dongle hears the control channel more than 1,000 Hz off for five
minutes, the dongle scheduler suggests a correction, and the meters show
it as a card. It is never applied by itself: a live retune costs about
10 seconds of rough decoding. On the unit's own screen you choose:

- **Now**: set it at once, and accept the 10 seconds.
- **At its next start**: set it the next time the dongle starts, at no
  cost.
- **No**: leave it, and that setting is not suggested again.

![The same card on another display](docs/guide/calibrate-remote.png)

Any other display sees the card but cannot answer it. **Tell the unit**
lights the card on the unit's screen with a chime, and writes a line in
the log, for whoever looks after the radios. Calibration is for someone
close enough to touch the dongles and the antennas.

---

## 4. Making it yours

### Settings

![The Settings button on the bar](docs/guide/settings-open.png)

**Settings**, on the bar of the unit's own screen, changes most of what a
unit needs: its position, its distances and units, which public feeds
are on, its radio sources, and your own feeds. **Save and restart**
writes only the lines you changed into sitrep.toml, keeps every comment
in it and the old file as sitrep.toml.bak, and SITREP starts again to
take them up. Every display reloads by itself.

Settings opens only on the unit's own screen. To let another display
change settings, add its address to `[settings] allow_from` in
sitrep.toml. Some things are never on the page, on purpose:
receive-only, reporting, who may enter incidents or change settings, and
the server's address. Those are hand edits in the file.

#### Your station and the display

![The Station, Display, Rotation and Sirens parts of Settings](docs/guide/settings-station.png)

- **Position**: touch the map while Settings is open, or type a grid
  square (EN31ap) or a latitude and longitude. This is what Local means.
- **Name**: a callsign, or a place. It is shown on the bar.
- **Distances in** miles or kilometers.
- **Local, Regional and National within**: the rings, in the unit chosen
  beside them: miles or kilometers, and the labels say which. Change the
  unit and the numbers follow. The
  defaults suit the middle of the US. A station by the coast, or in a
  country larger or smaller than the lower 48, may want them otherwise.
- **Now and then, one suggestion**: off, and there are no suggestions.
- **The wind map in motion**: off, and the wind map is its arrows
  alone, still.
- **Cloud relief**: how strongly the clouds are lit and shaded, from flat
  at the left to twice the usual at the right. With the clouds on the
  map behind Settings, they are drawn again each time you let the slider
  go, so set it by eye. It is kept when you save; Cancel puts the clouds
  back as they were.
- **Rotation**: the maps a display with Rotate on shows in turn (Radar,
  Clouds, Temperature, Wind), and how many seconds each stays up, 5 to 600.
  **Roads, when called for** lets the roads map join the turn while a
  winter or flood alert, or bad roads, are in your Regional ring.
  **The world, while something great is happening on it** lets a map of
  the whole world join the turn for two days after an earthquake of
  magnitude 6 or more, or a disaster GDACS rates orange or red. It shows
  only those events, then puts your map back where it was. On a quiet
  day it never appears.
- **An earthquake's shaking**: touch an earthquake, or let the Monitor
  visit one, and the map draws rings showing how far the shaking reached,
  from the USGS ShakeMap, weak (blue) to strong (yellow, orange, red).
  The box at the foot of the map says how strong it was at its worst,
  how many other quakes are nearby, and whether a tsunami is flagged.
  Small quakes often have no ShakeMap; the box says so.

#### The public feeds

![The public feeds in Settings](docs/guide/settings-public.png)

Each feed is free and needs no key. All are on to start with, except S2
Underground's two, which are commentary and news more than alerts, and
the two whose terms are personal, non-commercial use: the world's weather
warnings and the landslides. Turn off what you will never want: a feed
that is off is never asked for.

| Feed | What it adds |
| --- | --- |
| Earthquakes (USGS) | magnitude 2.5 and up, worldwide |
| Tsunami bulletins (NOAA's warning centers) | each tsunami warning, advisory, watch and threat message, and the statement that an earthquake brings no tsunami |
| Weather alerts (NWS) | every warning, watch and advisory in the US |
| Tropical storms and hurricanes (NHC) | from the National Hurricane Center: each depression, tropical storm and hurricane in the Atlantic and the eastern and central Pacific, with its forecast track and cone, where it has been, its wind field now and at each forecast point, the watches and warnings on the coast for wind and for surge, and its storm surge forecast and flooding map for US coasts |
| Typhoons and cyclones of the western Pacific, Indian Ocean and South Pacific (JTWC) | from the Joint Typhoon Warning Center: each typhoon and tropical cyclone west of the date line and south of the equator, with its forecast track, its danger swath, where it has been, its newest satellite fix, and its wind field now and at each forecast point |
| Space weather (NOAA SWPC) | the K index, and alerts for storms that affect radio |
| Natural events (NASA EONET) | wildfires, severe storms, floods and the like, worldwide |
| Disasters (GDACS) | floods, cyclones and earthquakes with their expected harm: the title is in green, orange or red, which is GDACS's alert level |
| Deadly landslides, from the world's headlines (Google News) | one marker a country for a landslide or mudslide the last three days' headlines report, with the deaths they give; off to start with (below) |
| US volcanoes (USGS) | volcanoes above normal |
| World volcanoes, weekly (Smithsonian) | the week's eruptions |
| The Wire, Incidents (S2 Underground) | a news brief, and an incident map |
| Keep a copy of every GhostMaps map (S2 Underground) | nothing on the screen: every map S2 publishes, kept on this unit (below) |

**Landslides** come from the news, since no agency reports one within
days. With the feed on, SITREP searches Google News every half hour for
the last three days' headlines of a landslide or mudslide that hurt
people, and folds them into one marker a country: "Landslide in Peru: 21
dead". Its detail card gives the deaths "by the headlines", how many
headlines from how many outlets, and a few of the headlines themselves.
Keep in mind what it is:

- The figure is the press's, not an agency's: the highest two headlines
  agree on.
- The marker is at the middle of the country, not where the ground fell.
- A landslide in a country the headlines do not name is missed.
- One that killed 100 or more is kept on the bar with the world's worst.
- One outlet alone is not believed when it says 100 or more dead, or gives
  only a "death toll": that is most often an old story with a new date. It
  is shown once a second outlet has it.

Google offers its news feeds for personal, non-commercial use, which is
why this one is off until you switch it on.

The GhostMaps copy goes in the `state/ghostmaps` folder beside SITREP,
in S2's own folders, unless `folder` under `[sources.s2_maps]` in
sitrep.toml names another place, such as a USB drive. The first sync
downloads about 160 MB, starting two minutes after SITREP starts. After
that, every six hours SITREP asks whether anything changed. A map S2
changes is downloaded again over the old copy. A map S2 takes down stays
in your copy. Each one opens in ATAK or Google Earth.

#### Your radio sources

![GhostNet, SongBird and P25 in Settings](docs/guide/settings-radio.png)

Switch on each receiver your unit has, and give its address. The address
is where the program answers on your network: 127.0.0.1 is this machine.

SongBird needs no address. Under **Which SongBird**, the choice is **One
already running on the network** or **This unit's own SongBird**. On the
network is the default: SITREP finds every SongBird that has a radio, lists
them by machine name with what each is doing, and uses the one you pick,
or whichever it hears first. This keeps the dongle and the work on the
machine doing the receiving. Choose this unit's own when the network's
SongBird is busy with other work, or when there is none. A fixed address,
if you give one, is used instead of either.
The meters are a box each. The parts of P25 that need more than an
address (the order the calls play in, busy days) are in sitrep.toml.

#### Your own feeds

![Your own feeds in Settings, with a third being added](docs/guide/settings-feeds.png)

Any RSS or Atom feed can be added: a TV or radio station's news, your
county emergency manager's notices, a utility's outage page. Give it a
label, its address, and the tier it belongs in. An item with a position
goes on the map; the rest take the tier you chose. A feed is fetched
from your unit every 15 minutes, and nothing about your station goes
with it.

**Breaking news only** keeps a station's headlines to the ones holding a
word like crash, rollover, fire, evacuate, missing, shooting, closed,
detour, outage, tornado or flood, up to 12 hours old. Tried on ten
newsroom feeds over two days, it kept 21 headlines of 225, and passed
over every sports, court and political story.

**Your own words** keep a headline too: a road, a town, a school. They
are a hand edit in sitrep.toml, under the feed:

    [[feeds]]
    name = "tv-news"
    label = "TV news"
    url = "https://example.org/local-news.rss"
    tier = "local"
    breaking = true
    words = ["Main Street", "Hwy 10", "Lincoln Elementary"]
    max_age_hours = 12

A word matches whole, case aside: "fire" keeps "barn fire" and not
"fired coach". A `*` at the end takes any ending: "crash*" keeps
"crashes". Only the headline is read.

### Setting a display from its address

A display can be told how to open by its address, which is handy for a
wall screen or a bookmark:

| Add to the address | It opens |
| --- | --- |
| `?tier=local` | on that tab (`regional`, `national`, `global`, `radio`, `all`) |
| `?map=street` | on the Street map |
| `?radar=on`, `?snow=on` | with the radar, or the snow and ice |
| `?clouds=on`, `?temps=on`, `?wind=on` | with the clouds, the temperature, or the wind |
| `?rotate=on` | showing its maps in turn |
| `?monitor=on` | with the remote monitor on |
| `?far=on` | never setting distant weather alerts aside, for a display that watches the whole country |
| `?reach=regional` | with the monitor reaching that far (`local`, `regional`, `national`, `global`) |
| `?audio=on` | with the P25 audio on |
| `?theme=light` | in the light theme, for a bright room |
| `?feed=quakes` | with that feed in the feed panel, by its chip's name (`news`, `weather`, `quakes`, `p25` and so on) |
| `?feedhide=auto` | with the feed panel hiding when its feed is quiet (`stay` keeps it open) |

Join them with `&`: `http://<the unit>:8095/?tier=radio&monitor=on`.
Otherwise each display remembers how it was left.

### Touch screens and kiosks

![The demo on a 7-inch touch screen](docs/guide/screen-touch.png)

On a touch screen the buttons and switches grow to fit a finger, and a
tap on a source chip puts its feed on the line along the bottom and
shows what a mouse would read in its tooltip. On a
screen this small the map's switches fold to the one button at the top
right of the map, so they do not cover it.

    ./launch.sh                   # this unit's SITREP, full screen
    ./launch.sh --url http://<other unit>:8095/    # another unit's
    ./launch.sh --install         # in the menu and on the desktop
    ./launch.sh --wait            # at login on a unit whose SITREP is a service
    ./launch.sh --autostart       # open it full screen at every login

`launch.sh` opens SITREP full screen, with no pinch zoom of the page
(the map still zooms), no swipe back, sound without a tap first, and an
**EXIT** button, dark red like the sign over a door, that lights up
under the mouse or your finger.

**EXIT** shuts SITREP down, not only its window. On the unit's own
screen it asks first, then stops the program and everything it was
watching, and this unit's SongBird with it when SITREP uses it, so the
radio and its NOAA watch stop too. Nothing is left running behind
a dark screen. Opening SITREP again starts it all, SongBird included. On a
screen showing another unit's SITREP (`--url`), EXIT closes that window
only: the other unit carries on, and nobody on the network can switch
its monitoring off.

`launch.sh` starts SITREP if it is not running; with `--wait` it
waits for it instead, which is what a screen opened at login wants on a
unit where SITREP runs as a service. The browser has a profile of its
own, so an update to it cannot put its welcome, sign-in or "what's new"
pages in front of the display, where nobody could dismiss them.

A wall screen that nobody stands at may want its maps in turn and the
remote monitor: `./launch.sh --url "http://localhost:8095/?rotate=on&monitor=on"`.

**A unit that comes back by itself.** For a screen that should show
SITREP whenever the unit is switched on, after a power cut included, two
commands do it, once:

    ./sitrep.py --install
    ./launch.sh --autostart --url "http://localhost:8095/?tier=regional&radar=on&rotate=on"

The first runs SITREP as a service of this user and says whether it
will start at boot (it does on a Pi set to log in to its desktop by
itself). The second opens the display full screen at every login, on
the view in the address, waiting for SITREP rather than starting a
second one. `./launch.sh --no-autostart` and `./sitrep.py --uninstall`
undo them.

### On a Windows computer

SITREP runs on a Windows laptop or desktop as well, in the browser. The
radio parts (OP25, SongBird, GhostNet) stay on their Pis, and Settings points
SITREP at them over the network.

From the portable zip, unzip it anywhere and double-click `sitrep.cmd`.
To give SITREP its icon and a place on the Start Menu and the desktop, open
PowerShell in its folder and run:

    powershell -ExecutionPolicy Bypass -File install.ps1

It finds Python (and offers to install it, if there is none), builds
`SITREP.exe`, and asks before making the shortcuts. Double-click either
one and SITREP opens in your browser; double-click again while it runs and
it opens the same one. The first start may ask Windows Firewall whether
SITREP may answer other machines: allow it for private networks only. The
full-screen kiosk is for a Linux unit.

### Keeping SITREP up to date

A few times a day SITREP asks GitHub whether there is a newer SITREP
than the one your unit runs. When there is, every display shows a button
on the bar, such as **Update: 3 changes**. Press it for the list: one
line for each change, newest first, saying what SITREP now does that it
did not.

At a display that may change settings (the unit's own screen, unless
`sitrep.toml` names others) the window also has:

- **Update now**: fetches the changes, tries the new SITREP, and starts
  again with it. The page reloads by itself. Your settings and everything
  SITREP has saved stay as they are.
- **Check again**: asks GitHub now.
- **Go back to ...**: after an update, returns to the SITREP you had
  before it.

If Update now cannot do it safely, it does nothing and says why, with
the commands to use instead. That happens when a file SITREP came with
has been edited on the unit, when another branch is checked out, or when
the unit has changes of its own.

To see which SITREP a unit runs when nothing is new, open **Settings**:
the line at the bottom names it, and its **Updates** button opens the
same window. The switch "Ask GitHub a few times a day whether there is a
newer SITREP", in Settings under Display, turns the asking off. The demo
never asks.

---

## 5. What your unit can do

What a unit shows depends on what it has. Every unit has the first row;
each row below it is a program, and most need a receiver.

| With | Your unit adds | Works with no internet |
| --- | --- | --- |
| SITREP alone | the public feeds, the radar, snow and ice, road conditions, news, incidents | the Dark map, incidents |
| SongBird and an SDR dongle | NOAA Weather Radio alerts over the air, and a meter | yes |
| A second SongBird and dongle | a station to listen to, turned down under the calls | yes |
| GHOST, JS8Call and an HF radio | GhostNet messages, placed by grid; with a transmitter and a license, reports | yes |
| OP25 and two or more dongles | P25 talk groups, emergency presses, encryption, and a meter per frequency | yes |
| Switchboard, beside OP25 | each call's audio in order, busy days, the scanner page | yes, on your network |
| TowerWitch | talk group names and agencies, and the tower site's name; where the unit is now, for field operations | yes |
| Piper | the monitor reads its alerts aloud | yes |

A unit with no radio says WEB ONLY on the bar. That is a working unit: it
is the internet's picture, placed round your station.

---

## 6. Adding to your unit

Each of these is a program of its own, set up once. SITREP only reads
what it serves: switch it on in Settings, or in sitrep.toml, with its
address. Running it on the same machine as SITREP is simplest; any
machine on your network will do.

### SongBird and OP25, from SITREP's folder

On a Pi, or any Debian or Ubuntu machine, SITREP brings installers for
the two receivers it listens to. In a terminal, in SITREP's folder:

    suite/setup.sh

It says which are on the unit already and asks which to add. For OP25 it
asks which one: **boatbod's**, as he publishes it, which you then set up
for your own county's system; or **the suite's**, boatbod's with
Switchboard added, which brings the calls' audio, the dongle scheduler
and the services that start it all at boot. Every step is asked first,
and the command is shown. Building OP25 takes most of an hour on a Pi,
and the unit needs one restart afterward.

The suite's OP25 does not start until you have put the Icecast source
password (from `/etc/icecast2/icecast.xml`) in armer.json and op25.liq,
and set armer.json's talk groups, channels and dongles for your system;
the installer says where. Run it again afterward and it starts OP25.
SongBird and Switchboard come from private repositories, so the unit must
be signed in to a GitHub account that can read them.

SongBird was called RAVEN until 2026-12-30. A unit set up before then has
it in a folder named RAVEN, and its sitrep.toml names RAVEN too. Nothing
needs editing: SITREP reads that file as it is and renames the two
headings in it, keeping a copy of the file as it was, and
`suite/install-songbird.sh` offers to move the folder and its service to
the new name, with the same radio as before.

It offers dump1090 and dump978 too, the aircraft decoders DarkStar
shows; SITREP does not use them.

### A local news feed

The quickest gain for any unit. Find your TV or radio station's RSS feed
(often linked as RSS at the foot of its site, or at an address ending in
`/rss` or `/feed`), and add it in Settings, Your feeds, with **Breaking
news only** ticked. Add a few of your own words in sitrep.toml for the
roads and towns you care about.

### NOAA Weather Radio, with no internet

You need an SDR dongle (an RTL-SDR, about $30) and an antenna for 162 MHz,
which can be a quarter-wave wire about 18 inches long. Run SongBird keeping
the watch:

    songbird.py --serve --watch noaa

and in Settings, switch on **Hear NOAA Weather Radio's alerts over the
air through SongBird**. SITREP finds a SongBird on the network by itself; with
SongBird on this machine, choose **This unit's own SongBird**. Tick the meter too, to see
how well it hears. Warnings for your counties now arrive even when the
internet is down.

### The Receiver: a station to listen to

A second dongle and a second SongBird, then `[listen]` in sitrep.toml: the
frequency, the mode (`wfm` for broadcast FM, `nfm` for a repeater or a
weather channel), and, for this unit's own SongBird, `service` to run it
only while a display plays it, so its dongle rests. SITREP starts no
SongBird on another machine. Do not use the SongBird keeping the NOAA
watch: while it plays the station, it is not watching.

### GhostNet

An HF radio on GhostNet's frequency, JS8Call with its
TCP API on, and GHOST between JS8Call and SITREP. Switch on GhostNet in
Settings with GHOST's address. Receiving needs no license. Sending
reports needs a transmitter, a licensed operator, and `receive_only =
false` and `[report] enabled = true` set by hand in sitrep.toml.

### P25: your county's radio system

If your county's fire, EMS and law enforcement are on a P25 trunked
system, OP25 can follow it, usually with two or more dongles: one on
the control channel and the rest on the voice. Set OP25's terminal to
`http:0.0.0.0:8080` and switch on P25 in Settings with its address.
For the meters, apply `docs/op25-mer.patch` to OP25 and tick the meter.

Then add Switchboard beside OP25 for the calls' audio, and in
sitrep.toml give `[sources.op25]` both:

    stream_url = "http://<OP25 host>:8000/op25_stream_0"
    switchboard = "http://127.0.0.1:7290"

The Audio switch appears in the map panel, and the scanner page opens on
port 8096. To rank the agencies, add tiers of words from their names:

    tiers = [["fire", "ems"], ["sheriff", "police", "patrol"]]

Only what is said in the clear can be heard. A talk group that is
encrypted shows its calls, never their words.

### Names for the talk groups

OP25 gives numbers. TowerWitch's RadioReference import gives each its
name, agency and county, and the site's name for the meters:
`[talkgroup_sources]` in sitrep.toml. Your own word on a talk group goes
in a `[[talkgroups]]` block, with a label and a place to put it on the
map.

### Places you follow

SITREP sorts everything by how far it is from your unit. You can give it
other places to watch as well: a lake home, a winter retreat, a parent's
town, a student abroad. Up to twelve.

In Settings, under **Places you follow**, say where the place is and how
far round it to watch (50 miles unless you say otherwise). Where it is
can be typed any of these ways:

- a town and its state: "Walker, MN" or "Walker, Minnesota";
- a ZIP code: "56484";
- a park: "Itasca State Park", "Chippewa National Forest", "Voyageurs".
  The national parks, forests and wildlife refuges and the state parks
  are known; city and county parks are not, so give the town instead;
- a US county: "Cass County, MN";
- a grid square, or latitude and longitude, which is also how a place
  outside the United States is given.

A name is optional: "Lake cabin", "Mom". Without one the place is called
what you typed. Press **Add place**, then **Save**. If SITREP cannot tell
which place you mean it says so when you save, and what to add: a town
always needs its state, since there is a Springfield in twenty-two of
them.

The towns, ZIP codes and parks are looked up in lists that came with
SITREP. What you type is not sent anywhere.

From then on, anything SITREP hears of within that distance of the place
wears the place's name as a tag, in the list and on the map. A severe
one is pinned at the top, the Monitor visits it, and the voice names the
place first: "For Lake cabin. Winter Storm Warning. Cass; Crow Wing, in
Minnesota." The place has its own marker on the map, with its reach
drawn round it.

A tropical storm or hurricane is tagged for a place as soon as the place
is inside its forecast cone, days before the storm is within the place's
distance, and when the place is inside its wind field.

A place is written in `sitrep.toml` on your unit and sent nowhere. SITREP
already receives the whole country's alerts and the world's earthquakes
and disasters; it only measures them from one more point.

#### A place abroad

In the United States the Weather Service's alerts are all there already.
Abroad, switch on **The world's weather warnings** in Settings. That
brings the official warnings of some fifty national weather services
from the World Meteorological Organization, in one file every fifteen
minutes.

Those warnings say where they apply in words, in the country's own
language, with no outline. So for a place abroad, also give:

- **its country**, and SITREP shows that country's warnings under the
  place's name, mild ones too;
- **words for its area**, such as "Rhône, Isère", to keep only the
  warnings that name one of them. Without words you get every warning in
  the country, which for a large country is a great many.

For the rest of the world only severe and extreme warnings are shown.
Each sits at the middle of its country on the map, and its text is as
the weather service wrote it. The voice says "Severe weather warning. In
France" and leaves the words to the screen.

The WMO allows this material for personal, non-commercial use, which is
why it is off until you switch it on.

### A voice for the monitor

Piper, a speech program that runs on the unit itself, and a voice model
such as en_US-lessac-medium. Give both in `[voice]`. The monitor then
reads each alert's type and place aloud after its tone. Nothing leaves
the unit.

The alerts can have a voice of their own: name a second model in
`alert_model`, a man's such as en_US-ryan-medium beside lessac, and an
alert is told from a P25 announcement by its sound alone. The line said
as the P25 audio comes on stays in the first voice.

A deeper voice can sound louder at the same level. `alert_level` is how
loud the alerts are read, a percent: 70 is 3 dB down.

#### Names the voice says wrong

The voices are made for English, and some place names come out wrong:
Spanish and French ones, and Ojibwe, Dakota and Lakota ones. SITREP
comes with a short table of corrections, and you can add your own by
ear. In Settings, on a display that may change settings, open **Names
the voice says**.

- **Hear** says a name as an alert would: "Frost Advisory. Mille Lacs,
  in Minnesota".
- **Right** marks it heard and correct.
- **Wrong** opens a box. Type the name as it sounds, in ordinary
  letters, and press **Hear this**. Change it and listen again until it
  is right, then **Keep this**. An accent can move the stress ("Norté");
  a hyphen can put a stop in the middle of a name.
- **Clear** takes a mark, and your respelling, away again.

What you keep is used at once and stays on this unit through updates,
in `state/pronounce.csv`. The screen always shows a name as it is
written; only the voice hears the respelling. The list starts with the
names most likely to be wrong, and **Show** picks between the ones not
yet heard and the ones already marked.

### More screens

Any browser on your network is a display: `http://<the unit>:8095/`. A
TV in the hallway with `?monitor=on`, a tablet at the radio desk with
`?tier=radio`, a laptop with the radar on. Each display keeps its own
switches, so each can show something different. A Pi with a touch
screen can be a display of another unit with `launch.sh --url`.

### What leaves your unit

Every feed is a fetch from your unit, with a plain User-Agent and
nothing about your station. Feeds that cover an area are asked for the
whole of it, never the area round you, so no request says where you are.
The radar, the clouds, the temperature, the snow and ice, the Street map
and the road conditions are fetched only while a display shows them; the
road conditions also while a display rotates with the roads map chosen.
The check for a newer SITREP tells GitHub which version this unit runs,
which is public, and nothing else; Settings can switch it off.
DESIGN.md, under *What leaves a unit*, lists every address.

Field operations sends nothing: SITREP listens for TowerWitch on your
own network and answers nobody.

The places you follow leave it no more than your own position does. The
world's weather warnings are one file for the whole world, the same
whatever places you follow.

---

## 7. When something looks wrong

| You see | What it means, and what to do |
| --- | --- |
| A chip with an amber dot | The source has not answered lately. Its last picture is kept. Hover or tap for why; it usually clears itself. |
| A chip with a red dot | The source is down. Hover or tap for the reason: no internet, the program not running, the wrong address. |
| WEB ONLY on the bar | No radio source is working. Normal for a unit without one. |
| RX ONLY on the bar | The unit is receive-only, as it should be unless it has a transmitter and a licensed operator. |
| No Settings button | This display is not the unit's own screen, or is not in `[settings] allow_from`. The demo has none either. |
| "Radar: on the Dark map" | The radar draws only on the Dark map. Switch Map to Dark. |
| The Audio switch is missing | `[sources.op25] stream_url` is not set, or P25 is off. |
| "This browser plays only after a press" | Browsers will not play sound until someone touches the page. Press On, or Listen. `launch.sh` opens a browser that does not ask. |
| "Not reaching the calls" | Switchboard is not answering. The reason follows; the display keeps asking. |
| A P25 entry says encrypted | The talk group is encrypted. Its calls are counted; they cannot be heard. |
| The map shows the whole world after a restart | Each display remembers its view in the browser. A new browser, or a private window, starts fresh. |
| The display is slow on a Pi | The All tab at the continent view is the heaviest. The Regional tab, zoomed in, takes about a quarter of the work. |

The unit's log says more. Run SITREP with `--verbose` to see every fetch,
or read its service's log: `journalctl --user -u sitrep` where it was set
up with `./sitrep.py --install`, `journalctl -u sitrep` where the service
was written by hand.

---

## 8. Words used here

- **Tier**: Local, Regional, National or Global, by distance from your
  station.
- **Pinned**: kept in sight for as long as it is live: in the bar under
  the map on a wide screen, at the top of the list on a narrower one.
- **SAME**: the data burst NOAA Weather Radio sends before each warning,
  with the event and the counties.
- **GhostNet**: a JS8Call net for passing short messages on HF.
- **P25**: the digital radio standard most US public safety systems use.
  A **trunked** system shares a few frequencies among many **talk groups**,
  each an agency's channel, and sends who is where on a **control channel**.
- **MER**: modulation error ratio, how cleanly a digital signal is
  received, in dB.
- **S/N**: signal to noise, how far a signal stands above the noise, in dB.
- **Dongle**: a USB software-defined radio receiver (SDR).
- **ppm**: parts per million, a dongle's frequency error, corrected by
  calibration.
- **SongBird, GHOST, OP25, Switchboard, TowerWitch, Piper**: the programs a
  unit reads from. Each runs on its own and serves what it hears; SITREP
  shows it. SongBird was called RAVEN until 2026-12-30.
