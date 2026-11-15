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

## Measurement protocol for a current-sensitive site

Written after 2026-11-13, where the shallow measurements were defeated by surge and the
interesting current was found only afterwards, in the log.

### Instrument reality: what can actually measure what

| Method | Resolves down to | Notes |
|---|---|---|
| **GPS free drift, 3 min** | **0.03 kt** (0.013 m/s) | best tool available, topside only |
| GPS free drift, 5 min | 0.02 kt (0.008 m/s) | |
| Flow sensor, scooter grounded | **0.19 kt** (0.10 m/s) | hard floor — see below |
| Timed visual drift, 1 m baseline | ~0.1 kt | needs a fixed reference; surge defeats it |

**The flow sensor has a hard dead band below 0.100 m/s.** In the 11/13 log, 52% of
flow-sourced samples read exactly 0.000 and there is **not one sample** anywhere between
0.001 and 0.0999 m/s. The 6 m/min motor-cal gate is applied to the logged speed too.
Consequence: **a flow reading of 0.000 means "below 0.19 kt", not "zero"** — record it as an
upper bound. The flow sensor cannot see the deep slack (0.010 m/s) at all, and only just
resolves a 0.35 kt layer.

**GPS scatter is 1.2 m** (1σ, 2-D, at 8 sats / hdop 1.2, measured from a stationary surface
window on 11/13). That is what makes a short free drift so much better than everything else:
displacement grows with time while noise doesn't.

### Topside, before the dive and again at the end

1. **Free-drift GPS measurement, 3-5 minutes.** Unit logging, at the surface, **genuinely
   free** — feet off the bottom, not holding the boat, not finning. This is the single best
   current measurement available and it needs no new hardware. It must be a real free drift:
   standing in the shallows measures nothing, and on 11/13 it is unclear whether the long
   pre-descent surface window was a drift or a stand, which is exactly why that data can't be
   used.
2. **Wind** — direction and rough strength. Missing on 11/13 and it was the datum most wanted.
3. **Visual surface current** from flotsam, with a direction. Crude, free, and worth having as
   a cross-check — on 11/13 logs appeared to drift south while the measured subsurface set was
   ~100° T, and that disagreement is still unexplained.
4. **Sea state and surge.**

### In the water

1. **Ground the scooter** so surge cannot move it. Pick sand or barren substrate, not reef
   biota. Surge is what defeated both shallow attempts on 11/13.
2. **Read the flow sensor** against that fixed reference. Valid only at or above 0.19 kt.
3. **For direction**, rotate the grounded scooter and find the heading of maximum reading —
   that axis is the flow axis.
4. **Below 0.19 kt the unit is blind**, so fall back to a timed visual drift over a known
   baseline (the scooter's own length is a usable ruler: 1 m in 20 s = 0.05 m/s).
5. **Record depth and time-to-the-minute for every measurement.** Depth is the variable that
   mattered most on 11/13 and was nearly absent from the notes.

### Dive design, if the dive is meant to diagnose

- **True reciprocal transit legs.** 11/13's were 22° off, which made the current and a
  speed-scale error mathematically inseparable.
- **A constant-depth leg at ~5 m and another at ~15 m.** A descent/ascent profile cannot
  resolve layer thickness; 11/13 left it constrained only to somewhere between 6 and 14 m.
- **Transit deep** when DR accuracy matters more than diagnosis.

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

### Observed — dive run 2026-11-13 PM

**Direct measurement: not feasible in the shallows, ~zero at the reef.**

In the shallows the **surge** defeated the measurement. Enough wave movement that stopping,
marking a point on the bottom and holding position consistently wasn't feasible. No usable
sample at either shallow stop.

At the reef, stopped, picked a bottom landmark and held position relative to a large fixed
object. No noticeable flow. That doesn't exclude small movement, but real flow would have
been picked up.

Corroborating indicators, all at reef depth:

- **Anemones not all out** — they open aggressively in high flow.
- **Eelgrass** swaying back and forth, roughly aligned. Back-and-forth is surge; the
  alignment axis was not recorded (worth recording next time — it gives the wave axis).
- **Market squid** out in the open — they tend to hunt at slack.

Together: **roughly zero water movement at depth**, by several independent indications,
consistent with the predicted long slack. Not exactly zero, but a reliable set of signs.

| # | Time (PST) | Where | Depth | Set | Drift | Method | Predicted | Δ |
|---|---|---|---|---|---|---|---|---|
| 1 | | shallows, near beach | shallow | — | not measurable | attempted hold, defeated by surge | | — |
| 2 | | out near the reef | reef | none detected | ~0 | hold vs. fixed object | | ~0 |
| 3 | | reef, before return | reef | none detected | ~0 | hold vs. fixed object + biology | | ~0 |
| 4 | | shallows, on return | shallow | — | not measurable | attempted hold, defeated by surge | | — |

Conditions — wind speed/direction not recorded (**record this next time**; it is the cheapest
high-value datum). Surge present in the shallows. Sea state, rainfall: not recorded.

### Navigation disagrees — on the transits only

On the reef, position tracked very well. On the long transits it did not:

| Leg | Fix type | Correction applied | Implies |
|---|---|---|---|
| Outbound | manual mark on waypoint arrival | **118 m toward 084° T** | DR fell 118 m west of truth |
| Inbound | first surfaced GPS fix | **177 m toward 107° T** | DR fell 177 m west of truth |

**Both corrections point the same way in the earth frame**, 23° apart. That is the signature
of world-fixed water movement, *not* a calibration error — a heading bias or a speed-cal
error puts the error on the same side **of travel**, which is ~180° apart on reciprocal legs.
Mount tilt, thermal drift, declination and speed cal are therefore not implicated here.
Consistent with the world-fixed route curve seen on 2026-10-30.

Implied drift rate depends on leg duration, still to be extracted from the logs:

| Leg duration | 118 m out | 177 m back |
|---|---|---|
| 10 min | 0.197 m/s (0.38 kt) | 0.295 m/s (0.57 kt) |
| 20 min | 0.098 m/s (0.19 kt) | 0.147 m/s (0.29 kt) |
| 30 min | 0.066 m/s (0.13 kt) | 0.098 m/s (0.19 kt) |
| 40 min | 0.049 m/s (0.10 kt) | 0.074 m/s (0.14 kt) |

Against a predicted 0.015 m/s average and 0.079 m/s peak, anything under ~30 min per leg
means the transit saw **several times** the prediction.

Caveat on the inbound number: if a surface layer is involved, the 177 m is contaminated —
the diver surfaced *into* the layer and drifted while the GPS acquired. The 118 m waypoint
mark, taken at depth, is the cleaner of the two measurements.

### Analysis of the log (20261113-001.bin, MID, 6999 rows, 15:30:46-17:35:17)

Decoded with `tools/decode_binlog.py`. Max depth 28.4 m. Position frame validated: bearings
from `pos_x/pos_y` agree with bearings computed independently from `lat/lon` to 0.2°.

**Method.** Each run of `pos_src == E` is dead reckoning only; the fix that ends the run
reveals the error DR accumulated over it. That turns the dive into a series of independent
drift measurements rather than two anecdotes.

| DR gap | Duration | Error | Bearing | Rate | Mean depth | Ended by |
|---|---|---|---|---|---|---|
| 15:53-16:04 | 10.7 min | 52.4 m | 264° | 0.082 m/s | 0.5 m | GPS |
| **16:04-16:19 (outbound)** | 15.4 min | **118.7 m** | **085°** | 0.128 m/s | 7.9 m | waypoint mark |
| 16:19-16:25 | 5.6 min | 0.0 m | — | 0.000 | 19.4 m | manual |
| **16:25-17:03 (on the reef)** | 38.0 min | **23.0 m** | **255°** | **0.010 m/s** | 22.8 m | waypoint mark |
| **17:03-17:23 (return)** | 19.9 min | **175.2 m** | **107°** | 0.146 m/s | 5.3 m | GPS |
| 17:23-17:28 | 4.7 min | 16.3 m | 104° | 0.058 m/s | 0.4 m | GPS |

**The reef gap is the result.** 38 minutes at 22.8 m mean depth produced 23 m of drift —
0.010 m/s — and in the *opposite* direction to everything else. The in-water read was right:
deep water was slack. The two shallow transits, at 5–8 m mean depth, drifted 14× faster.

Transit courses were **202.3° T outbound and 359.9° T on return** — a north-south axis, 22°
off exactly reciprocal.

**Fitting.** Model: `error = (α−1)·DR_vector + V·T_shallow`, i.e. a speed-scale error plus a
current confined above some depth. Tested three ways against the two transits:

| Model | Outbound resid | Return resid | Fitted |
|---|---|---|---|
| Current only | 31 m | 20 m | V = 0.182 m/s @ 100° T |
| **Speed error only** | **114 m** | **176 m** | α−1 = −3.2% |
| Both | 0.0 m | 0.0 m | α−1 = −4.2%, V = 0.183 m/s @ 98° T |

**A current is required; a speed error alone cannot explain this** — it leaves essentially the
whole error unexplained. Current alone accounts for ~80%.

**But the speed term is not established.** The joint fit lands on *exactly* zero residual,
which with 4 equations and 3 unknowns means the design matrix is effectively rank-deficient:
the two legs are nearly anti-parallel, so a cross-track current and an along-track scale
error are not separable from this geometry. It will fit anything. The −4% is therefore not a
measurement. See the 11/08 contradiction below.

### Result

- **Current: ~0.18 m/s (0.35 kt) toward ~100° T, in roughly the upper 6-14 m.** Direction is
  well constrained (both legs independently give 085° and 107°); layer depth is not — residual
  is flat from 6 to 14 m. Bounded below 14 m because the reef gap reached 12.7 m and showed
  nothing.
- **Deep water: slack**, 0.010 m/s. Confirms the anemones, the squid and the hold-on-a-landmark
  check.
- **~100° T is 83° off the station's 015/195 tidal axis** — essentially perpendicular. This is
  not the channel stream reaching the site, and the station cannot predict it.
- Against the station prediction (0.015 m/s mean, 0.079 m/s peak), the shallow layer ran
  **2-12× the predicted magnitude, nearly perpendicular to the predicted direction**, while the
  deep water matched the prediction well.

### Cross-check against 2026-11-08

Same method on `20261108-001.bin`:

| DR gap | Duration | Error | Bearing | Rate | Mean depth |
|---|---|---|---|---|---|
| 09:46-10:00 | 13.8 min | 64.6 m | 335° | 0.078 m/s | 0.6 m |
| 10:01-10:15 | 14.4 min | 16.2 m | 133° | **0.019 m/s** | 22.1 m |
| 10:37-10:45 | 8.0 min | 41.5 m | 250° | 0.086 m/s | 5.0 m |

**Confirms the depth structure**: deep 0.019 m/s, shallow 0.078-0.086 m/s. Two dives, same
pattern — the upper water column moves and the deep water doesn't.

**Does not confirm a direction.** 11/08's shallow gaps ran 335° and 250°, 85° apart from each
other and nothing like 11/13's 100°. The shallow layer is real but its set is variable, so it
cannot be predicted from a previous dive — only measured on the day.

**And it contradicts the speed term.** The 11/08 deep leg (course 192.9° T, 211 m DR path)
shows **+3.9%** along-track, where 11/13's transits show −6.4% and −5.7%. Opposite sign. Either
something changed between the dives or, more likely, the apparent along-track term is the
current's projection onto a near-reciprocal track rather than a scale error. **Do not adjust k
on the strength of this dive.**

### Still unexplained

- **The pre-dive log drift looked southward from shore**, but the measured set was ~100° T and
  the first shallow DR gap (15:53-16:04, in 0.5-1 m of surf) ran 264°. Surf-zone DR is not
  trustworthy and flotsam watching is crude, but the two don't agree and neither does the
  predicted flood direction. Wants a dedicated free-drift measurement.
- **Mild wind**, so wind forcing is a weak explanation for 0.18 m/s. Mechanism for a
  persistent onshore-ish set in the upper layer is open.
- The reef gap's 23 m at 255° is unmodelled. Small (0.010 m/s) and probably DR noise over
  38 minutes, but it is the one residual the fit does not absorb.

## Site note — Alki Fishing Reef (47.56024, −122.41026)

**A localized result, established 2026-11-13 and partly corroborated 2026-11-08.** Treat as
specific to this site until measured elsewhere.

On a day when the reference station predicted **essentially zero current** (0.015 m/s mean,
0.079 m/s peak) on its **north-south** channel axis (ebb 015° / flood 195° T):

- **Deep water matched the prediction.** 0.010 m/s at 22.8 m mean depth over 38 minutes.
  Slack, as advertised, and confirmed independently by anemones, eelgrass, a market squid in
  the open, and a hold-position check against a fixed object.
- **The shallows did not.** A set toward **~100° T** — 83° off the channel axis, essentially
  perpendicular to it — at roughly **0.35 kt (0.18 m/s)**.
- **Magnitude range:** 0.35 kt assumes the moving layer is 0-9.5 m. Across the layer depths
  the data cannot distinguish (6-14 m) the estimate spans **0.31-0.41 kt** — a thinner layer
  implies faster water. Taken as a raw transit average with no layer assumed, 0.25-0.28 kt.

**0.35 kt is operationally significant.** It is ~20% of this DPV's transit speed (~0.88 m/s
from the log) and roughly 40-60% of a relaxed fin-swim. And it sits in the water a diver
**enters, exits and does stops in** — the part of the dive with the highest task load and the
least attention to spare for position.

**The shallow set is decoupled from the channel axis and variable in direction.** Three
shallow measurements across two dives gave 100°, 335° and 250°. This is a stronger and more
useful statement than naming a second axis: it means the shallow set cannot be predicted from
the station *or* from a previous dive at the same site. It has to be measured on the day.

Corollary for the original goal of this log: **a station→site scalar will not work here.** The
prediction's error is in the vertical structure and the direction, not the magnitude.

## What we think we know so far

From two dives (2026-11-08, 2026-11-13):

- **The water column is layered, and only the top of it moves.** Both dives: ~0.01-0.02 m/s
  below ~20 m, 0.08-0.15 m/s in the upper several metres. This is the central finding and it
  reproduces.
- **The station predicts the deep water, not the shallow.** On 11/13 the deep water matched
  the predicted slack closely while the shallow layer ran several times the predicted speed,
  nearly perpendicular to the predicted axis. A station→site scale factor was the original
  goal of this log; the first real result is that **a single factor won't do it** — the error
  is in the vertical structure, not just the magnitude.
- **The shallow set is not predictable from a previous dive.** 335°, 250°, 100° on three
  measurements. Must be measured on the day.
- **Diver observation and the nav log were both right.** The biology and the hold-position
  check reported deep water; the DR error reported the transit. They never disagreed —
  they were describing different water.
- **Depth of transit matters more than depth of observation.** A near-slack dive can still
  accumulate 100+ m of DR error purely by transiting shallow.
- **Reciprocal legs separate current from calibration — but only if they are actually
  reciprocal.** 11/13's legs were 22° off, which makes a cross-track current and an
  along-track scale error mathematically inseparable. **Plan transits as true reciprocals**
  if the dive is meant to diagnose anything.

Candidate questions for the pattern to answer:

- Does the site run **weaker** than the station, and by roughly what factor?
- Does the site **reverse** (eddy behind Alki Point) while the station floods or ebbs hard?
- Does **slack arrive at a different time** inshore than at the station, and consistently so?
- What **drives** the upper-layer set, given 11/13 had only mild wind? Is it river/estuarine
  outflow, an eddy off the point, or something else?
- **How deep does the moving layer go?** Not resolvable from a descent/ascent profile; wants a
  deliberate constant-depth leg at ~5 m and another at ~15 m.
