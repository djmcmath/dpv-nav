# Current: Predicted vs Observed

A running log of **what the current prediction said** against **what we actually measured in
the water**, dive by dive. Started 2026-11-11.

The point is not to grade NOAA. The point is that every prediction we can get is for a
*reference station*, and no reference station sits on a dive site. For Alki the nearest
current station is 2.2 km away and out in the main channel off the point, where the flow runs
hardest; our sites are tucked inside the point. The difference between those two places is a
**fixed property of the geography**, so enough paired samples should turn it into a local
correction factor we can apply before a dive instead of guessing at the surface.

Secondary payoff: a dive whose predicted current is ~0 is the cleanest possible speed-cal
window, because the one-current solve has nothing to fight. Logging the real current tells us
in hindsight whether a given cal run deserves to be trusted.

## Where predictions come from

[openwaters.io](https://openwaters.io), fetched per site and cached under
[`tools/tidal_data/`](../tools/tidal_data/):

```
curl "https://api.openwaters.io/currents/events?latitude=47.560&longitude=-122.410"
```

**Use the `events` array, not the `harmonic_constituents` block.** The response carries both,
but a from-scratch harmonic reconstruction from the published 24 constituents does not
reproduce the file's own event list — best fit achieved was 0.17–0.19 kt RMS against the 46
listed slack/max speeds, which is as large as the signal. A uniform time shift (best 105 min)
and a brute-force search over the phase-constant conventions for M2/S2/N2/K1/O1 (1024
combinations) both failed to reconcile them. Whatever openwaters runs to generate `events`,
it is not that constituent set alone. Interpolate the events instead: sinusoidal quarter-cycle
between an adjacent slack and max, which is what NOAA's own current tables do.

## What to record, and the two traps

Per sample: **local time to the minute**, position, depth, set, drift, and how it was measured.

Time to the minute matters because near a max the curve moves ~0.02 kt/min — a sample logged
to the nearest half hour cannot be compared to anything.

**Trap 1 — true vs magnetic.** Station flood/ebb directions are **true**. A sighted compass
bearing is **magnetic**. Seattle declination is **14.7° E**, so `true = magnetic + 14.7`. The
Alki ebb sets 015° true, which is **001° magnetic** — sight a drift at due north magnetic and
you have found the ebb, not a 15° discrepancy. Record which one you wrote down.

**Trap 2 — set is where the water goes.** Both the station directions and this log use
"toward". If you record where it comes *from*, say so in the row.

Keep the sampling pattern **same-place-twice**: a near-shore sample early and late, plus a
reef sample early and late, lets spatial and temporal effects be separated. One sample per
place per dive confounds them permanently and the dive is nearly worthless for this purpose.

---

## 2026-11-13 — Alki Fishing Reef

| | |
|---|---|
| Site | 47.56024, −122.41026 |
| Station | `noaa/PUG1516` "Alki Point, West of" (47.57607, −122.42783) |
| Geometry | station bears **323° true**, **2.2 km** from the site |
| Flood / ebb set | **195°** / **015°** true (181° / 001° magnetic) |
| Station mean flow | −0.18 kt (net ebb bias) |
| Planned window | 1530–1700 PST |

Predicted: the window straddles an unusually long, weak slack. Slack 15:21:49, a 0.017 kt
"max flood" at 15:49:43, slack again at 16:18:05, then a weak ebb building toward maxEbb
−0.765 kt at 21:42:30. Net water displacement across 1530–1700 is **~79 m toward 015°**,
averaging 0.015 m/s. Nothing in the window exceeds 0.15 kt.

Prediction error on NOAA currents (±0.2 kt, ±30 min on slack) is larger than the entire
signal here, so the honest prediction is **"indistinguishable from slack, weak ebb building
after 1620."** Anything measurable is therefore site effect or wind, which is what makes this
window worth sampling.

### Predicted at the station

| Local (PST) | kt | m/s | Set °T | Set °M | Phase |
|---|---|---|---|---|---|
| 15:00 | 0.063 | 0.032 | 015 | 001 | ebb |
| 15:15 | 0.020 | 0.010 | 015 | 001 | slack |
| 15:30 | 0.008 | 0.004 | 195 | 181 | slack |
| 15:45 | 0.017 | 0.009 | 195 | 181 | slack |
| 16:00 | 0.015 | 0.008 | 195 | 181 | slack |
| 16:15 | 0.003 | 0.002 | 195 | 181 | slack |
| 16:30 | 0.044 | 0.023 | 015 | 001 | ebb |
| 16:45 | 0.099 | 0.051 | 015 | 001 | ebb |
| 17:00 | 0.154 | 0.079 | 015 | 001 | ebb |
| 17:15 | 0.208 | 0.107 | 015 | 001 | ebb |
| 17:30 | 0.261 | 0.134 | 015 | 001 | ebb |
| 17:45 | 0.312 | 0.161 | 015 | 001 | ebb |
| 18:00 | 0.362 | 0.186 | 015 | 001 | ebb |
| 18:15 | 0.410 | 0.211 | 015 | 001 | ebb |

### Observed

Four samples planned: shallows → reef → reef → shallows. Fill in from slate/memory after the
dive; leave a cell blank rather than guessing at it.

| # | Time (PST) | Where | Depth | Set (note °T or °M) | Drift | Method | Predicted at that time | Δ |
|---|---|---|---|---|---|---|---|---|
| 1 | | shallows, near beach | | | | | | |
| 2 | | out near the reef | | | | | | |
| 3 | | reef, before return | | | | | | |
| 4 | | shallows, on return | | | | | | |

Conditions — wind speed/direction, sea state, recent rainfall (Duwamish outflow), surface vs
depth difference:

Notes:

---

## What we think we know so far

Nothing yet — this is the first entry. Candidate questions for the pattern to answer:

- Does the site run **weaker** than the station, and by roughly what factor?
- Does the site **reverse** (eddy behind Alki Point) while the station floods or ebbs hard?
- Does **slack arrive at a different time** inshore than at the station, and consistently so?
- How often does a **wind-driven surface layer** dominate the tidal signal? The 2026-11-08
  dive found a 0.24 m/s set in the top ~6 m that was gone below it; against the 0.08 m/s
  predicted here, that layer would be the larger term.
