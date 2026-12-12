# P25 sequencing: whole conversations, in order of importance

Plan, 2026-12-11. Stages 0 to 4 were built the same day.

Scott, 2026-12-11: "when multiple conversations happen at one time, it
would be nicer if the conversation pieces were played together ... rather
than clipping the displaced audio, recording it and playing it between
conversations." And, for a bad day: "imagine a school bus accident with
multiple vehicles and injuries involved on icy, wintery roads."

Today a display plays Switchboard's calls in the order they end (DESIGN.md,
"The P25 audio from Switchboard"). When two talk groups are busy at once,
their calls interleave: a question on one, a call on the other, then the
answer to the question. This plan plays each conversation whole, holds
the calls that arrive meanwhile, and plays them next, with their own time
shown. Nothing is dropped.

## What the traffic looks like (12-10, the Jenkins site)

From the day's index.json: 3,832 calls on 18 talk groups.

- Calls on the same talk group come in bursts. The gap from one call to
  the next on that talk group: 66% under 5 s, 72% under 10 s, median
  2.4 s, then a long tail (p75 17 s, p90 4.5 min).
- With a 10 s rule, the day is 1,082 conversations: median 3 calls,
  p90 6, longest 19.
- 30% of calls start while another talk group's conversation is open.
  This is how often the interleaving happens today.
- At most 3 calls were on the air at once.
- The busiest 10 minutes (08:20) had 80 calls against a median of 26:
  State Patrol dispatch 23, Brainerd/Baxter Police 15, County Fire 15,
  DOT 13, Sheriff 9, North EMS 5.
- No emergency flags all day.
- OP25's talk-group priority column (the tags file's third column) is
  unset for every row, so OP25 itself ranks them all the same.

## What the system tells us about priority

Each P25 voice grant carries a service options byte: bit 7 emergency,
bit 6 protected (encrypted), bit 5 duplex, bit 4 packet or circuit, and
bits 2-0 a priority level, 1 lowest to 7 highest. OP25 already reports
it, as `svcopts` in each receiver's status (`tk_p25.py`, `get_status`).
Whether ARMER sets the level differently per talk group is not known yet.
That is what stage 0 finds out.

## Stages

Each stage stands on its own. Stop after any one if it is enough.

### 0. Log the priority (done 2026-12-11, Switchboard)

op25_meta.py keeps each call's svcopts from OP25's status, and writes
`priority` (svcopts & 7) and `svcopts` in the call's report and the day's
index.json. A call whose status was never read has `null`, not 0. The
first call sampled (Cass Co. Law Dispatch 1) showed priority 4 for part
of the call and 0 for the rest, so a non-zero value seen during a call
wins over 0. A week
of it says whether the level means anything on this system. If every call
is the same level, stage 3 ranks only by the emergency flag and the
operator's own order.

### 1. Pass emergency and priority to the display (done 2026-12-11, Switchboard)

op25_meta's `/call` answer (house.py `call()`) gains `emergency` and
`priority`; Switchboard's feed record (clips.py `add`) carries them. The
grant is seen while the call is on the air, so they are known by the time
the call is filed. Small change; no new fetch. SITREP's relay passes the
feed through as it is, so a display has them; nothing uses them until
stage 3. Both are null when not known, and from an op25_meta older than
this.

### 2. Play conversations whole (built 2026-12-11, SITREP display)

Built as below but for three things. A call held past the limit plays at
the end of the call playing, not at a 2 s gap. A call with no talk group
is never held. And "held" shows in the now-playing line for a call passed
over 5 s or more. The rules are `feedNext` in app.js. Replayed through it
(`tools/replay_sequence.py`):

| Day | Broken conversations | Behind the air, 95% / most | Quiet with a call waiting |
|---|---|---|---|
| 12-09, as it ends | 228 of 975 | 11.7 s / 48.0 s | |
| 12-09, stage 2 | 45 of 975 | 17.9 s / 55.6 s | 27 min |
| 12-10, as it ends | 250 of 883 | 13.0 s / 51.4 s | |
| 12-10, stage 2 | 53 of 883 | 19.4 s / 62.4 s | 28 min |
| 12-10 08:10-08:40, as it ends | 11 of 34 | 19.8 s / 22.5 s | |
| 12-10 08:10-08:40, stage 2 | 3 of 34 | 30.6 s / 42.0 s | 1.6 min |

Laid over itself 3 and 4 times, the 08:10 peak is more talk than there is
time to play: both ways fall 4 to 12 minutes behind, and the 90 s limit
fires on most calls. That is stage 4's to answer (deferring, the 10
minute rail), not stage 2's.

Held while on the air (built 2026-12-11 evening). The afternoon of 12-11,
11:51 to 19:54, replayed with the tiers, broke 37 of 478 conversations:
12 were Fire or EMS cutting in, as stage 3 means them to, and 25 were a
reply still being said when the 10 s ran out, since a call reaches a
display only when it ends. The page now asks its unit which talk groups
are on the air while it holds, and holds while the reply is being said,
up to the 90 s limit:

| 12-11, 11:51-19:54 | Broken conversations | Behind the air, median / 95% / most |
|---|---|---|
| as it ends | 126 of 478 | 0.6 / 13.0 / 29.8 s |
| stages 2-4 | 37 of 478 | 0.6 / 17.9 / 57.6 s |
| held while on the air | 20 of 478 | 0.6 / 21.5 / 75.3 s |
| a plain 20 s hold, for comparison | 16 of 478 | 0.7 / 40.9 / 106.6 s |

Fire and EMS are no later (95% 8.9 s either way). The morning, 06:30 to
09:30: 3 of 103 broken become 2. The 12-10 peak laid over itself 4 times
plays as before (234 saved against 229).

Measured live from 12-11 evening: each display logs what it played and why
(DESIGN.md, "The play log"), and `/api/p25/played?day=` measures the day
the way the replay does.

The quiet is the price: each switch of talk group waits until the open
conversation has been silent 10 s on the air clock. A hold learned per
talk group (below) would shorten it where replies come fast.

The display's player (app.js `feedQueue` / `feedPump`) changes from "next
call to end" to "next call of the conversation playing":

- A conversation is open while its talk group has had a call end within
  its hold time, timed on the air clock (`end` of one call to `air` of the
  next), not on when they played.
- Hold time: 10 s to start. Later, per talk group, learned from the last
  week's index.json (the valley between the short in-conversation gaps
  and the long quiet ones), bounded 5 to 20 s.
- A call on the playing conversation's talk group plays next, ahead of
  calls from other talk groups already waiting.
- When the conversation closes, the waiting calls play, grouped by talk
  group, the group whose first call is oldest first.
- A held call shows its own on-air time in the now-playing line ("held
  40 s", as calls that wait for an alert already say).
- Guard rail: a call held longer than 90 s plays at the next break in the
  open conversation (any gap of 2 s or more), so one long conversation
  cannot hold everything else for minutes.
- The alert sequencing stays as it is: an alert waits for the call
  playing, not the conversation.

### 3. Order by importance (built 2026-12-11, SITREP display)

Built as below. The tiers are `[sources.op25] tiers` in sitrep.toml,
empty until Scott sets them. The system's priority level is left out:
the 78 calls logged with it by 03:00 on 2026-12-11 all read 4 but two.
One rule was added: the floor is not held for a lower rank's reply while
a higher rank's call waits. Otherwise Fire would wait out the 10 s hold
on a DOT exchange.

Replayed (`tools/replay_sequence.py --tiers "fire,ems;sheriff,police,law,patrol"`),
12-10 whole day, behind the air, median / 95% / most:

| Rank | Calls | As each ended | Sequenced, with these tiers |
|---|---|---|---|
| Fire, EMS | 694 | 0.6 / 12.9 / 49.8 s | 0.6 / 12.0 / 54.7 s |
| Sheriff, police, law, patrol | 2,793 | 0.6 / 13.3 / 51.4 s | 0.6 / 18.5 / 71.7 s |
| The rest | 345 | 0.6 / 11.3 / 35.7 s | 0.6 / 22.9 / 45.0 s |

Broken conversations: 250 as each ended, 53 with no tiers, 82 with these.
In the 08:10-08:40 peak, Fire and EMS start 0.6 s behind the air at the
median, against 2.9 s as each ended, and 8.1 s at the 95th percentile.
Ranking moves the waiting onto the lower ranks; it does not shorten it.

When more than one conversation waits, the order is:

1. Emergency flag. An emergency call plays after the call playing now,
   not after the conversation, and its talk group becomes the open
   conversation.
2. The operator's tiers, in sitrep.toml: a list of keyword groups, the
   way Smart Colors are written, e.g. Fire and EMS, then law, then
   everything else. Unset means all one tier.
3. The system's priority level, only if stage 0 shows it varies.
4. Oldest first.

### 4. Busy days: incident clusters and deferring routine traffic (built 2026-12-11, SITREP display)

Built as below, with these changes (`sitrep/busy.py`, DESIGN.md "Busy
days"):

- The usual is by hour of the day, not of the week: the Pi held four
  days of index.json (12-07 short, 12-08 to 12-10, and 12-11 under way).
  At least 3 full days are needed; a day with under a quarter of the
  median's calls is left out.
- The calls now come from Switchboard's feed, once a minute. Its records
  and the index matched, 23 and 23 calls over its half hour.
- The incident rule as written, two talk groups at 3 times their usual
  in any 10-minute window, fired 14 to 28 times a day on 12-08 to 12-10.
  Built: each with at least 12 calls in the 10 minutes, and the two busy
  together for 10 minutes running; over when fewer than two have been
  busy for 5. Then 0 to 6 a day (leaving each day out of its own usual),
  multi-agency spells such as 12-09 08:07 (North EMS, the Pine River
  Backus school buses, the sheriff and Common 6) and 12-10 08:28 (DOT,
  State Patrol and County Fire). `busy_ratio` and `busy_calls` set them.
- Deferred calls also lose the 90 s limit while the incident lasts.
  With no tiers set nothing is deferred: there is no routine rank.
- The 10 minute rail saves any call but an emergency, not only deferred
  ones. Saved calls are listed under the now-playing line, newest first,
  and a call touched plays next, while Switchboard keeps its audio (30
  minutes).

Replayed (`tools/replay_sequence.py --history`, the tiers Fire and EMS,
then law; each day's usual from the three full days, itself among them,
as there were no more):

- 12-10: no incident; the numbers are stage 3's.
- 12-09: one, 15:34 to 16:00, Cass Co. Law and Brainerd/Baxter Police;
  6 calls deferred; its talk groups 4.4 s behind at the 95th percentile,
  against 8.6 s as each ended.
- 12-10 07:50 to 09:10 laid over itself, an emergency flag on the first
  Fire call after 08:25. Each copy counts as its own talk group, so the
  incident takes in nearly all of them and ranking can do little; the
  copies are also more audio than time:

| Laid over | Behind the air, as each ended | Sequenced | Saved | Deferred | The emergency |
|---|---|---|---|---|---|
| 3 times, 1,131 calls | 180 / 307 / 329 s | 185 / 338 / 368 s | 24 | 87 | 160 s → 8 s |
| 4 times, 1,508 calls | 618 / 959 / 1,005 s | 408 / 598 / 600 s | 229 | 116 | 304 s → 2 s |

(Median / 95th percentile / most.) A real bad day would put the extra
traffic on a few talk groups, not copy every one; the stress replay
shows the rail and the emergency, not the ranking.

Not done: the display's CPU measured on the kiosk Pi against the replay.

As planned:

- Baseline: each talk group's calls per 10 minutes, by hour of the week,
  from the index.json history (30 days on the Pi). Fetched from the OP25
  Pi's web folder over the LAN once a day while the unit is idle, and
  listed under "What leaves a unit".
- An incident: two or more talk groups running at three times their
  baseline or more, together, for 10 minutes. The display names it in
  the list ("Fire, EMS and State Patrol busy together since 08:20").
- During an incident, its talk groups go to the top tier for its length.
  Talk groups outside it that are in the lowest tier (e.g. DOT on a quiet
  road) are deferred: kept, and played when the incident calms, or when
  the waiting is under a minute.
- Guard rail: the display never falls more than 10 minutes behind the
  air. Deferred calls past that are not played live; the list says how
  many were saved, and each can be played by touching it. The recordings
  are on the OP25 Pi either way.

### Limit: the talk group is the finest grain

A bus crash's traffic goes over the same dispatch talk groups as
everything else that morning. The sequencer can raise a talk group, not
one call on it. The radio IDs heard (the `units` in each call) could tie
calls on one talk group to an incident later; that would need its own
plan.

## Proving it before it plays

- A replay tool runs the sequencing rules, the same JavaScript the
  display uses, on a real day's index.json in headless Chromium, and
  prints: how many calls were held, the lag behind the air (median, p95,
  max), how many conversations were broken by the 90 s rail, and that
  every call was played or listed.
- Days: 12-10 whole, and its 08:20 peak.
- A made-up bad day: the 08:20 peak laid over itself at 3 and 4 times,
  with an emergency flag on one Fire call, to see the lag cap and the
  deferring work.
- Measured on the kiosk Pi, not the dev box: the display's CPU with the
  sequencer running against the replay.

## Later: Switchboard's house player

The same rules in house.py, for the Icecast stream and HallPass, once
the display has run them for a while. The stream has one listener order
for everybody, so there the lag cap matters more.

## Open for Scott

- The tiers: which agencies go first, and which are routine enough to
  defer on a busy day. Set on the Pi 2026-12-11: Fire and EMS, then law;
  the rest is the routine rank.
- The 90 s and 10 minute rails. Four times 12-10's peak runs the median
  call 7 minutes behind: on a day that is more audio than time, 10
  minutes late may be too late to be live at all.
- Whether deferred routine calls should play at all during an incident,
  or only be listed. Built: they play when nothing else waits.
