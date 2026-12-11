# DPV-Nav Backlog

Everything outstanding on the firmware side, consolidated 2026-09-18 from the scattered
TODO notes, the deferrals buried in `docs/*-plan.md` "Risks & open questions" sections, and
the markers left in source.

**Ordered by what bites a diver, not by what's easiest.** Tier 1 items lose work silently —
no error, no warning, just wrong or missing data discovered later. Everything else waits.

Dive Map has its own list at [`dive-map/docs/architecture/backlog.md`](../../dive-map/docs/architecture/backlog.md).
Items are assigned to whichever repo the work *starts* in; a few need a half on each side
and say so.

---

## Tier 1 — Foot-guns

Silent loss. The diver gets no error, just bad data later.

- [ ] **A new mag cal silently invalidates the heading cal**

  The Fourier fit maps *indicated → correction*. Accepting a new baseline or mounted cal
  changes what "indicated" means for the same physical bearing, so `hdg_fourier.json`
  becomes wrong — and nothing on the device or the server catches it. After any
  baseline/mounted change the 12-point heading cal must be **re-collected from scratch,
  never gap-filled**. Today that rule lives only in a doc and in the builder's head.

  *Wanted:* record which mag cal a heading fit was collected against, and have the unit
  refuse to apply a `hdg_fourier.json` whose parent cal is no longer installed. Needs a
  server half too — accepting a mag cal should mark the heading cal stale — but the unit
  is the enforcement point, because the unit is where a wrong heading gets displayed and
  acted on.

- [ ] **Mounted dwell capture: server-side acceptance run still owed**

  Built and bench-run 2026-10-11: a mounted cell fills only from a still dwell inside its
  row's attitude window (`src/util/mounted_dwell.h`), with an attitude indicator, motion
  bar and hold bar on screen. On the unit the stillness limits were workable as shipped
  and the screen did not flicker. The horizon's roll was backwards in the first build and
  is fixed; the horizon is now drawn as 2x-exaggerated error from the row's target so it
  reads from the far end of the scooter.

  *Owed:* the acceptance run in Part A of dive-map's
  [`mounted-cal-dwell-plan.md`](../../dive-map/docs/architecture/mounted-cal-dwell-plan.md):
  a server fit of one dwell collection, with within-dwell scatter near 0.4 µT. That needs
  dive-map's fit corrections deployed.

- [ ] **A cal can't tell whether it was collected with thermal compensation on**

  Compensation is applied inside the raw mag read, so cal samples are normalised to
  `ref_temp_c` when `/mag_temp.json` is loaded and not at all when it is absent. Nothing
  records which. A cal collected one way and used the other is off by the full thermal
  drift (0.65 µT/°C), silently, and the item below is how the file goes missing.

  *Done 2026-10-11:* `mag_temp_c` and `tcomp` on every cal CSV row (baseline, gap-fill,
  mounted, heading samples). *Still wanted:* a `thermal` block in the cal
  JSON, and a load-time mismatch warning. Part D of
  [`mounted-cal-dwell-plan.md`](../../dive-map/docs/architecture/mounted-cal-dwell-plan.md).

- [ ] **`mag_temp.json` is local-only and `uploadfs` erases it**

  Thermal-compensation coefficients are per-unit and cost ~4 hours of heat testing to
  produce, but they live on LittleFS only and are uploaded by hand through tern.local. A
  single `pio run -e nav -t uploadfs` or a board swap destroys them.

  *Where:* `src/net/cal_sync.cpp` — the synced-kinds table (`baseline`/`mounted`/`hdg` →
  active + `_sync.json` paths, ~line 28) and the backup table (`accel_cal_backup` /
  `gyro_cal_backup` / `speed_cal_backup`, ~line 46). Dive Map needs a matching kind/key.
  `reloadCalibrationFiles()` already reloads mag_temp, so an installed file hot-applies.

- [ ] **Logging is manual at both ends: forget to start and the dive is gone, forget to stop and it doesn't upload**

  *Parked 2026-11-16 until the first two beta testers have dived with it.* The question is
  whether they actually fall into either trap, or just hate toggling it as much as the
  builder does. Both have software/UX backgrounds, so ask for their ideas before building
  any of this.

  **Forgetting to stop.** `log_sync` deliberately skips the log file currently open for
  writing — a partial upload and the finished file are different bytes, so the server can't
  dedupe them and the assembler sees two overlapping runs of one dive. That makes "stop
  logging, *then* turn on WiFi" load-bearing, and getting it backwards means the dive just
  doesn't upload until some later pass.

  **Forgetting to start.** There's no output at all: no track, no record of where the diver
  went. The level is saved to NVS and restored at boot (`nav_main.cpp`, the
  `nvsState.log_level` restore), so "forgot to turn it on" mostly means "turned it OFF last
  time and it stayed off". And the forgetting-to-stop workaround above is exactly what tells
  the diver to turn it OFF. **The two traps are one problem**: the upload process leaves
  the unit set to skip the next dive.

  **Cost of logging everything is small.** A LOW row is ~140 bytes, so a 79-minute dive
  is ~440 KB (`tools/logs/20260912 Harpoon with current.csv`). While parked on the beach the
  idle gate keeps one row a minute, ~8 KB/hour. The binding limit is the 768 KiB partition:
  ~1.5 dives of headroom. Boot cleanup already evicts non-dive logs first.

  **A wet trigger isn't needed.** The idle gate (`util/log_idle.h`) already keeps a
  heartbeat fix while parked and goes back to full rate the moment the unit is deeper than
  1 m, moving, or more than 15 m from where it went quiet. A surface transit to the buoy
  logs at full rate, and so does drifting off a buoy in current. That surface data is worth
  having as a surface-current measurement; dive mode is too deep a trigger (much of
  2026-11-13's distance was above 3 m). Sensing "wet" directly is the hard version anyway:
  at 0.3 m the pressure change is small next to barometric drift, and there's no
  conductivity sensor. Movement is the better trigger, and it's already built.

  **Candidate design, not committed:** LOW on by default, plus automatic file rotation.
  - Once the idle gate has held ~10 min after a stretch of activity (moving or diving),
    close the file and open a fresh one. The closed file can upload; `log_sync` picks it up
    on the next network join.
  - Also rotate right away if WiFi joins while idle, so getting back to the car with the
    hotspot on uploads the dive without a press.
  - That removes both manual steps, and the "you've been out of the water a while, stop
    logging?" prompt this item used to propose isn't needed. Prompt-only stays the fallback
    if testers want logging to stay explicit.

  **Prerequisites and open questions:**
  1. *What counts as a dive.* `isNonDiveLog` uses depth only. A surface-only buoy run would
     be evicted first and might be ignored server-side; it should be "moved or dived".
  2. *Space.* "Nothing frees space for a log once it is open" (Tier 4) becomes a
     prerequisite: a second dive before an upload can overflow and drop rows silently.
  3. *OFF and HIGH last one power-cycle only*, reverting to LOW at boot. OFF stays useful
     for bench work; HIGH is ungated, so if it persisted it would fill the partition on the
     beach. MID can keep persisting for diagnostic runs.
  4. *Surface intervals split into separate files.* Two dives with a 20-minute break become
     two files. Probably right, but check it against dive-map's inbox regrouping and the
     shared-`upload_id` trap. The alternative is one file per power-on, with the server
     splitting it into dives.
  5. *Is there any real case for OFF beyond the bench?* Loaner units and privacy came up,
     but dive-map's visibility controls already cover those. Nothing convincing yet.

  All the signals are already on the nav board (`depth::`, GPS fix quality, flow speed, DR
  position, the idle gate's state).

- [ ] **The cal OFFLINE screen promises nothing is lost, then nothing retries** *(half done)*

  `showCloudCalOffline`, shown when there's no WiFi at cal completion, used to say "Raw
  samples are saved — nothing is lost" and stop there. Since the unified cal screens
  (0.7.26) it says the samples are on the unit and "Next: upload at tern.local", where the
  per-file "Upload to cloud" action lives. **Still open:** there's no auto-retry when WiFi
  comes back.

  *Where:* the retry path already exists — `runCalUploadAndNotify()` in `nav_main.cpp`
  behind `POST /api/cal/retry-upload`. Retry orphaned cal CSVs on network join the way
  `log_sync` already does for dive logs.

- [ ] **A full LittleFS turns a finished cal into a 0-byte CSV, and the upload blames the network**

  Hit 2026-12-04: baseline collected all 2160 samples, `/mag_baseline_samples.csv` came out
  0 B, cloud upload failed from the unit and from tern.local. Cause: uncleared MID/HIGH logs
  had filled the 768 KiB partition. `magBinCalDumpCSV()` (`imu.cpp`) never checks a write's
  result, so the open succeeds, every row is dropped, the close commits nothing, and the
  serial line still says "Wrote 2160 samples". The sample buffer is freed right after the
  dump, so the cal is unrecoverable: re-collect. A baseline CSV is ~180 KB;
  `cleanupOldLogs()` only guarantees 32 KiB, at boot. The OFFLINE screen's "samples are on
  the unit" is false in this case too. Three checks, independent of each other:

  - **Check the dump.** Count bytes written in `magBinCalDumpCSV()`, compare to what was
    asked for, and on a short write tell the diver "storage full" instead of uploading.
  - **Preflight before collecting.** Before a cal starts, require ~200 KB free (worst-case
    2160-row CSV plus margin). Free it by deleting already-uploaded logs first
    (`log_sync::isUploaded`), or refuse to start with a clear message. Ten minutes of
    tumbling into a file that can't be saved is the real loss.
  - **Refuse a 0-byte or truncated CSV at upload.** `postUploadOnce()` (`cloud_client.cpp`)
    should reject `len == 0` (or no rows past the header) with a storage error, not send it
    and let the result read as a network failure.

  Sibling of the Tier 4 "Nothing frees space for a log once it is open". Same unchecked
  writes, but here the loss is a whole cal session, not a few rows.

- [ ] **Thermal compensation has never been tested on the cold side**

  Every heat test warmed from 19–22 °C and the fit covers 21–61 °C die temperature. A dive
  colder than the calibration is extrapolation — and narrow-range coefficient extrapolation
  has over-predicted every time it's been checked here. The working assumption is that
  heating and cooling behave the same, which held within the warm range and is unverified
  outside it.

  *Where:* cold-weather test planned for winter 2026–27; validate with a HIGH log (raw
  columns, no cal-frame dependency). The same test also answers whether the drift follows
  die temperature under even cooling, or came partly from parts near the sensor heating
  locally under a gun. See `docs/mag-temperature-compensation.md`, open items 1–2.

- [ ] **A failing flow sensor drives the EP anywhere it likes, and nothing stops or flags it**

  2026-11-21, Alki: two-thirds of a good dive, then the displayed range to N2 read 38 km and
  speed read nonsense. The log (`20261121-00{1,2,3}.bin`) shows the flow sensor failing in
  **two modes**:

  - **Bursts.** Flow speed jumps from a real 0-0.9 m/s to 24-65 m/s (65.534 is the log's
    uint16 ceiling, so the true rate was higher), i.e. **kHz of spurious edges** on a sensor
    that makes ~24 Hz at cruise. The first was a single ~1 s burst at 12:58:58, at max depth
    (27.8 m) right after a 60° pitch-up, worth **190 m of fake DR**. From 13:19:56 they
    recurred every minute or so for 40 minutes, **starting from a stopped impeller**, and
    **in air on the beach** at 14:00:48. That rules out anything hydrodynamic.
  - **Dead.** 13:38-13:51 flow read exactly zero for 13 minutes while the IMU's vibration
    signature showed the scooter running, and heading × 0.87 m/s closes N2 → surfacing fix
    to 31 m over 596 m. The diver's position froze on screen with no warning.

  Heading was healthy throughout (|B| steady 51-55 µT). A waypoint snap at 13:37:54 was
  undone within a second by the next burst. The one current hold taken during the fault
  logged 65.534 m/s. Full analysis in `docs/current-observations.md`, 2026-11-21.

  *Firmware — agreed 2026-11-21:*
  1. **Absurd flow speed is a flow error.** No DPV here exceeds ~1.5 m/s; anything over
     ~2.5 m/s is a fault, not a speed. Don't integrate it. Raise a flow error on the
     display so the diver knows the EP is no longer trustworthy.
  2. **Flow zero while the motor runs → warning, after a 5 s grace.** The motor runs for
     a moment before flow builds, so a zero only counts as a fault once the motor signature
     has persisted ~5 s. Motor signature: 1 Hz |accel| sd separated cruise (0.035-0.045 g)
     from stopped (0.015-0.018) on 11/21, but agreed with flow only 70% of the time while
     maneuvering. On-device at 100 Hz it should do better; tune it against 11/21 and 11/13
     before trusting it. Watch for false alarms from hard finning or surge. Pairs with the
     Tier 3 "position has gone stale" item. It's a fault detector, so it doesn't reopen the
     settled "no real-time motor signal" decision for speed cal.
  3. **Log the raw pulse count in MID and HIGH.** Today only the 3 s EMA of speed is logged,
     and it saturates, so the actual pulse rate during a fault is unrecoverable. It also
     bypasses the 0.10 m/s DR gate, so every stationary moment becomes a current sample
     (see Tier 3, "small water movement"). Append the field to the **end** of the binary
     record and bump `record_size` in the header: `tools/decode_binlog.py` and dive-map's
     `track-processor/tracklib/binlog.py` both read only the prefix they know and honor
     `record_size`, so old decoders keep working. Update `log_record.h`, both decoders and
     `tools/logrecord_test/` together.

  4. **Edge-spacing filter in the ISR — built 2026-11-30, not yet flashed.** An edge
     counts only if `FLOW_MIN_EDGE_GAP_US` (2 ms) has passed since the previous edge,
     counted or not. Every edge restarts the timer, so sustained chatter above 500 Hz counts
     as *nothing*: a chattering line now reads zero, which item 2 catches, instead of 65 m/s.
     Real flow is ~27 Hz per m/s, so the cap is ~20x cruise. Rejected edges are counted
     (`flow::getLastRejectedCount()` / `getTotalRejectedCount()`, on the serial `[FLOW]`
     line). That's not network-readable yet, so **log the rejected count alongside the raw
     pulse count in item 3.** Chatter slower than 500 Hz still gets through, so item 1 is
     still needed.

  The stretch goal of DR'ing on a nominal speed when the motor is on is a separate Tier 3
  item: discuss before building.

  *Root cause, diagnosed 2026-11-30: no pull-up anywhere on `FLOW_IN`, and the sensor
  under-powered (below).* The nav board has no
  resistors on J2, GPIO34 has no internal pulls, and the replacement sensor (whose lead colors
  already didn't match the old one's) has an open-collector output with **no internal
  pull-up**. Scoped on the bench without a pull-up, the output was a clean square wave
  tracking impeller speed, so the sensor isn't flooded or dead. But:
  - **Falling edges were sharp and rising edges were RC curves taking milliseconds** (one long
    pulse rose to ~1.5 V, then crept to ~1.8 V over ~100 ms). The transistor sinks hard, but
    nothing sources current: the "high" is leakage loaded by the analyzer's ~1 MΩ input. It
    settled at 1.8 V on one run and 2.2 V on another, both below the ESP32's 2.5 V VIH spec.
    A slow edge crawling through the threshold picks up noise and fires several RISING
    interrupts (the bursts). A high that never reaches the threshold reads as dead zero.
    Moisture moves a floating node like this easily, which is probably why it only showed up
    on 11/21, after working on 10/24, 10/30 and 11/08.
  - **Idle high vs idle low is rotor position, not a pull problem.** Whether the line idles
    low or high depends on where the magnet stopped. Both runs were the same waveform.

  **Fix confirmed on the bench:** a **5k** from signal to **3.3V** (not 5V: GPIO34 isn't
  5V-tolerant; open collector doesn't care which rail). Rise is now ~0.5 µs to 2.0 V and
  ~2-3 µs to 2.4-2.5 V, fall ~100 ns. Blowing on the impeller went from 5-digit m/min to
  plausible 3-digit m/min.

  **Confirmed 2026-11-30: the sensor is under-powered, not damaged.** It's rated **5-24 V**
  (product listing), and the prototype feeds it straight from VBAT (3.0-4.2 V). At 3.8 V its
  output stays partly on and sinks ~100 µA when it should be off (3.3 V → 2.8 V across the
  5k). At 5.2 V the off-state high is a clean 3.3 V. With a 10k the under-powered high would
  sit at ~2.3 V, below VIH, so the 5k is what makes the prototype work at all. The
  under-voltage also fits the 11/21 timing, worse as the battery sagged: first burst 27 min
  after descent, recurring from 49 min to the end. There's no battery voltage in the log to
  confirm it.

  **The next rev (3 boards, already fabbed) feeds J2 from 3V3**, which is further below 5 V.
  The Feather's USB pin is not a fix: it's VBUS, live only with a cable plugged in. Options:
  - **A flow sensor rated down to ~3 V** (preferred). It works on both revs: 3V3 on the new
    board, 3.0-4.2 V VBAT on the prototype. Check the output is open-collector with no
    internal pull-up to its own V+, or on the prototype it could put up to 4.2 V on GPIO34.
    It has to fit the potting mold/intake, and a new sensor means a new K: **reset the
    speed-cal history** rather than averaging over the old sensor's entries.
  - **Re-fit the current sensor with a 3 V-capable Hall switch** (e.g. TI DRV5023, 2.5-38 V,
    open-drain) before potting. Same housing, impeller and K. Check the magnet still trips it
    across the gap. First look inside for a series reverse-polarity diode: it would be part
    of why it's rated 5 V.
  - **A 5 V boost for the sensor (~15 mA).** Works with the current sensor but is bulky, and
    its inductor has to stay clear of the IMU.

  The new boards still need a pull-up on `FLOW_IN` (3.3 V, 2.2-4.7k) as a jumper.

  *Board spin after that:* put the pull-up on the board, plus an optional ~1 nF to GND for
  EMI, and make the flow supply match the sensor's rating. Don't rely on the sensor providing
  a pull-up: replacement sensors vary (this one didn't even keep the lead colors). The first
  sensor's 10-15 death (reverse polarity while hunting for the pinout) is a separate failure.

- [ ] **Record whether the motor is running, from the IMU**

  When the flow sensor fails, the log can't say when the scooter was running, so the track
  is lost with it. The IMU can't measure speed, but it should be able to tell **running
  from not running**, and that is what a broken-flow dive needs. With a run/stop record,
  heading, the fixes and the diver's speed setting rebuild the track. Without one, someone
  has to reconstruct it from memory. Two items also depend on it: the flow-fault warning
  above (item 2) and Tier 3's "Rough DR from motor on".

  - **2026-11-21 worked, roughly.** The 1 Hz |accel| scatter separated cruise
    (0.035–0.045 g) from stopped (0.015–0.018 g), but agreed with flow only 70% of the time
    while maneuvering. Heading × 0.87 m/s while "on" closed the return to 31 m over 596 m.
  - **2026-12-05 didn't work at all.** Rolling |accel| sd, per-axis sd, gyro magnitude,
    heading rate and pitch/roll sd all overlapped completely across trusted-flow cruise,
    chatter and the 7 m stop. The track was rebuilt with `tools/flow_fault_recon.py` from
    the flow signal's own state, the fixes, and the diver remembering which stops were real
    and that the last 2.5 min was a scoot to the beach.

  The log holds one instantaneous IMU sample per second. That aliases motor vibration
  instead of measuring it, which is why 1 Hz analysis is unreliable. The nav loop runs at
  100 Hz, so:

  1. Compute a vibration metric on the device over each 1 s window, e.g. the RMS of
     high-passed |accel| and gyro.
  2. Log it in MID/HIGH, appended to the binary record alongside the raw pulse count
     (item 3 above; same `record_size` rule, both decoders, `logrecord_test`). That alone
     makes a broken dive recoverable after the fact, even before any threshold exists.
  3. Tune a run/stop threshold against stretches where flow was healthy (12/05's
     trusted-flow stretches count), then log the decided state too.

  Watch finning and surge for false "running". It is a state, not a speed: the fitted speed
  on 12/05 was 0.89 × the nearby trusted flow, so speed has to come from flow history or the
  diver's setting. It doesn't reopen the settled "no real-time motor signal" decision for
  speed cal.

---

## Tier 2 — Trust the numbers

Nothing is lost, but something is unverified, unvalidated, or invisible when it goes stale.

- [ ] **DR treats flow speed as horizontal speed**

  `nav::updateDR()` integrates `speed × sin/cos(heading)` with no `cos(pitch)`. The flow
  sensor measures speed along the scooter's axis, so every descent, climb and nose-up trim
  is counted as horizontal distance. On 2026-11-21 (mean |pitch| 7.6° while cruising) that
  was 1.2% of distance, 15 m of a 72 m closure error. Small but always the same sign, and
  it gets worse on steep profiles.

  **A bare `cos(pitch)` is the wrong fix.** It's right when the scooter travels along its
  axis (descent, climb), but wrong when the diver flies level with the nose trimmed up or
  down to offset buoyancy. Then the water comes in at an angle, the meter reads only the
  axial component (`v_h·cosθ`), and the true horizontal speed is *higher* than the meter
  says. Pitch alone can't tell the two cases apart. Depth rate can. With θ the meter axis's
  pitch (nose-up +) and ḋ the depth rate (descending +):

      v_axis = v_h·cosθ − ḋ·sinθ   →   v_h = (v_axis + ḋ·sinθ) / cosθ

  This reduces to `v·cosθ` for travel along the axis and to `v_axis / cosθ` for level
  flight. At 10° the two cases differ by about 3%: 1.5% low versus 1.5% high, opposite
  signs. ḋ noise is scaled down by sinθ (0.17 at 10°), so a ~1 s smoothed depth rate is
  plenty. With no depth sensor, fall back to `cosθ`: steep pitch is almost always
  along-axis travel.

  *Check before fixing:* θ must be the meter axis's angle, i.e. IMU pitch minus a fixed
  mount offset measured once with the scooter level. Do **not** subtract the cruising trim:
  that's the level-flight signal this correction exists to use. Apply it inside DR only and
  keep logged `speed_ms` as raw meter speed. Speed cal k is fitted against that column, so
  changing what it means would silently shift every k in history. *Validate offline first:*
  bin logs already carry `pitch_deg` and depth, so try the correction in
  track-processor DR on a few GPS-closed dives (10-30, 11-08) and check it shrinks closure
  error before touching firmware.

- [ ] **OTA bootloader rollback has never been tested**

  The full display + nav OTA path is built and bench-verified to 0.7.4, and a network drop
  mid-install recovers and retries correctly on both boards. The rollback-revert case — a
  bad image that has to be backed out by the bootloader — is still untested on both boards,
  and it is the one that matters when an OTA goes wrong in the field.

  *Suggested:* `version.h` 0.7.2 → USB-flash both → bump to 0.7.3, publish, Update from
  tern.local; then fault-inject. Interlocked with `log_sync`: `otaBlockedReason()` refuses
  an install during a log upload.

- [ ] **The NaN poisoning trigger was never found**

  A single non-finite value used to become permanent: Mahony's guards are all `<`/`>`
  comparisons, false for NaN, and `quatNormalize`'s `1/sqrtf(nan)` keeps the quaternion NaN
  forever. Guards shipped 2026-08-24 and a `[POISON]` one-shot detector dumps raw+cal values
  on the first non-finite value — but the original trigger was never identified, so nothing
  was deliberately repaired.

  *Two persistence paths survive reboots:* cal JSON writes `inf`/`nan` as literal text and
  reads them straight back (**grep cal files for `inf`, not just `nan`**), and NVS
  `pos_x`/`pos_y`. Next recurrence during cal, the `[POISON]` block names the source.

- [ ] **The nav↔display link has no framing or CRC**

  `lib/dpvlink/dpvlink.cpp:813` — packed binary is a raw struct memcpy with the comment
  "No framing/CRC yet — add COBS later." It is raw 3.3 V UART between two boards in a sealed
  housing; a single corrupted byte is silently a different reading. The bad RX solder joint
  that once broke display→nav commands is the reminder that this link does fail physically.

  COBS framing plus a CRC turns a silent wrong value into a detectable dropped packet, which
  the display can then show rather than trust.

- [ ] **A stale display-board PCB copy still doesn't show the backlight jumper**

  The display unit has a hand-run jumper from the EyeSPI `Lite` pad (pad 2) to A5/GPIO4,
  added and bench-tested 2026-09-18, and firmware drives it in `display::setBacklight()` /
  `sleepForPowerOff()`. **Mostly corrected — audited 2026-11-09:**
  - `display_board.kicad_pcb` / `.kicad_sch` — **fixed.** Lite pad on net 20
    `Net-(A1-IO4{slash}A5)`, routed on F.Cu and B.Cu, schematic wire present, committed.
  - `display_board_Rev_B/display_board_Rev_0_gopro_housing.kicad_pcb` — **fixed.** Same net,
    5 routed segments.
  - `display_board_gopro_housing.kicad_pcb` / `.kicad_sch` — **still wrong.** Lite pad on
    net 37 `unconnected-(U1-Lite-Pad2)`, with `A1-IO4{slash}A5-Pad10` dangling too.

  *It is one circuit, not three.* Net-list comparison: `display_board` and the Rev B file
  have **identical** net lists, and the *only* electrical difference between `display_board`
  and the top-level gopro file is this jumper — nothing else diverges anywhere. The housing
  changes the outline and the retention, not the connections: Rev B drops the two M3
  mounting holes (hence 9 Edge.Cuts items vs 8), and mounting holes carry no nets, which is
  why the net lists match. The top-level gopro file has the *same* outline and the same 9
  footprints as `display_board`, so it is not a housing variant at all — it is a stale copy
  that missed the fix.

  *Do now, cheap:* sync the jumper into `display_board_gopro_housing.*` so every copy is
  truthful, regardless of how the housing question lands. A stale file that reads
  "backlight uncontrollable" is the trap here, and it costs nothing to close.

  *Open, and NOT a file-naming decision:* which housing the display unit ships in. The board
  is expected to be the same either way — gopro housing or custom-milled Delrin — with the
  same connections. The gate is building **at least one fully operable milled-Delrin display
  unit** before committing to that path. Until that unit exists, keep both housing layouts
  alive; don't consolidate the PCB files on the assumption that one housing won.

  *Note:* trust `TFT_BL` in `board_pins.h` over the KiCad netlist for the assembled unit. The
  same session corrected `TFT_RST` 22 → 23, which was **not** a wiring change — IO23 ↔ EyeSPI
  pad 8 was always routed (net 4) and only the constant was wrong, so the panel reset line
  had been floating.

- [ ] **`water_temp_c` decoupled from the water for a whole dive, cause unknown**

  On 2026-11-08 (`tools/logs/20261108-001.csv`) the MS5837's temperature sat flat at
  14.2–14.4 °C for 90 minutes, including a descent to 35 m straight through a thermocline,
  with two clean exponential excursions (τ 9–23 s, both directions) to 10.47 °C and
  10.99 °C. **The excursions were the correct readings.** The same unit on the same
  unchanged firmware read 15.5–16.0 °C at the surface and 9.7 °C mean below 20 m on
  2026-10-24 and 2026-10-30, crossing the thermocline promptly both times.

  *Ruled out 2026-11-09:* the compensation math (checked against the MS5837-30BA datasheet
  — dT, OFF/SENS, the second-order branch, C5/C6 indexing), the log path (no filtering,
  int16 at 0.01 °C), and a firmware change (`git log` shows `ms5837.cpp` untouched between
  the good dives and this one). The I2C bus was healthy too — depth tracked all dive, so
  the D1 reads were landing. Depth is unaffected: at 69.1–69.6 min the temperature swung
  1.3 °C while depth held 34.72–34.79 m, and the compensation wants the die temperature,
  which is what it measures.

  *Also ruled out:* tracking the housing instead of the water. The reading was flat within
  0.2 °C while *both* candidate environments moved several degrees (water 14.5 → 10.5,
  housing via `mag_temp_c` 16.9 → 13.5), so it was following neither. The probe is on the
  stern of the nav tube and has not moved in many dives, which makes a trapped bubble
  possible but not obviously likely.

  *Done 2026-11-09, independent of the cause:* failed ADC reads are counted and dropped
  rather than recompensated as fresh samples, the counters are on `tern.local`'s
  Diagnostics panel, and conversions are paced at `ms5837::SAMPLE_PERIOD_MS` (500 ms, from
  100% ADC duty at OSR 8192) so self-heating no longer biases the reading warm.

  *Priority: low.* Nothing on the unit or on Dive Map uses this column. Left here so the
  next occurrence is recognized rather than re-investigated — and `tern.local` will now
  say whether the sensor was answering at all.

- [ ] **The log clock drifts and GPS never corrects it**

  On 2026-12-05 (`tools/logs/20261205-001.csv`) `local_time` ran **~95 s ahead** of the
  sonar logger, whose clock was set from a phone at boot that morning. Two independent
  measurements agree: the water exit (sonar 12:52:55, nav depth reaching −0.1 m at 12:54:30)
  and the sonar's surface echo, which lines up with nav depth on the descent and the ascent
  only at a +95 s shift (`sonar/data/quicklook_2026-12-05-bomber/marks_navclock.png`).
  Before that correction the two logs disagreed about what the sonar was seeing.

  *Mechanism (code-read, not yet bench-confirmed):* `nav_main.cpp` sets the clock from GPS
  UTC **once per boot, and only if `time(nullptr) < 1700000000`**. POWER_OFF is
  `esp_deep_sleep_start()`, and the ESP32 keeps its system time through deep sleep on the
  RTC slow clock, which drifts far more than the main crystal. So after the first-ever
  sync the clock always looks valid, and GPS never touches it again. The only thing that
  re-anchors it is NTP, which runs only when the unit joins a known WiFi network
  (`wifi_manager.cpp` `startNtp()`). Between home WiFi sessions it free-runs. Which side
  was wrong isn't proven, but the phone is NTP-disciplined and this path has no correction.

  *Why it matters:* every cross-device comparison needs the logs on a common clock: sonar
  contacts against the nav track, diver marks, cameras, a buddy's unit. On this dive the
  offset turned a real surface echo into an apparent mystery, and it would have put sonar
  contacts ~95 s (~70 m at cruise) from where the diver was. The target is ~1 s, so the
  two logs can be overlaid without fitting an offset first.

  *Wanted:*
  - Re-sync from GPS on every fix acquisition (first fix in a file, first after surfacing)
    whenever it disagrees by more than ~2 s, not once per boot and not gated on "looks
    unset". NMEA UTC is whole seconds and arrives a few hundred ms after the fix, which is
    within the target.
  - Don't step the clock silently inside an open log. A backward step makes `local_time`
    non-monotonic. Either step only before a file opens (the surface fix usually comes
    first), or write the step (old, new, delta) into the log so ingest can see it.
  - Log the measured correction (`[GPS] Clock corrected by +N s`) and expose the last
    correction and its age on `tern.local`. Then the drift rate becomes data rather than a
    guess, and a unit that hasn't had a fix in weeks is visible.

  *Confirm first (cheap):* leave the unit in POWER_OFF for a few days without WiFi, power
  it up outdoors, and compare its clock to a phone before and after the first fix. If it's
  already off by tens of seconds, the mechanism is confirmed and the re-sync is the fix.

  *The other half (sonar repo):* the sonar takes its epoch from the phone only when its web
  page is loaded (`/api/sync`). It worked on 12-05 but was missing on 12-03, when Start was
  pressed from a stale page. Both units need a trustworthy clock for the overlay to be
  automatic.

---

## Tier 3 — Build it out

Features and UX with a design already thought through.

- [ ] **Polar gap-fill cells can't be aimed at all**

  Heading gain is `tan(pitch)`: a 3° hand wobble moves reported heading 1.7° at pitch 30°,
  11° at 75°, and 56° at 88° — one to two whole 30° sectors from a tremor. Bands 0 and 4
  (|pitch| > 60°) are unsteerable in heading *by construction*, and those are exactly the
  cells gap-fill sends people to. The grid is a plate carrée projection, so a polar cell is
  **13.4%** of a level cell's solid angle (0.0701 vs 0.5236 sr) while being drawn the same
  width — equal screen size hiding wildly unequal difficulty.

  Everything else in gap-fill steering is fixed and bench-validated; this is the one
  remaining cause, and faster feedback will never substitute for it — that was tested.

  *Fix:* fewer heading sectors in bands 0/4 (4 × 90° also matches their solid angle), or one
  "nose up, any direction" target per polar band. **Cross-system wire/bin-ordering change** —
  read `dive-map/docs/architecture/calibration-grid-conventions.md` first; touches
  `coverage.py`, `mag_cal_orient`, `device.rs`, `CoverageHeatmap` and the packet arrays
  together.

- [ ] **Thermal cal is 4 unprompted hours — decide the builder story**

  Producing `mag_temp.json` today means heat-gunning the board at each cardinal, logging
  MID/HIGH, waiting 30–60 min per heading to cool, then running `tools/mag_temp_fit.py` on a
  laptop. Fine for one person; a builder will not do it. **Open decision:** a pre-ship step
  performed on every board, or part of the builder's initial cal flow with device prompts
  (like `CAL > Speed cal`'s phased UI), a cloud fit, and a shorter protocol.

  *What shortens it:* the drift is body-fixed and identical at all four headings
  (±0.03 µT/°C), so **one heading may suffice** — the four are a consistency check, not a
  requirement. HIGH logs carry raw columns, so no cal-frame dependency, and the cooling leg
  alone gave the fit. Stakes: drift reaches ~2.2°/°C of heading.

- [ ] **Nothing tells the diver the displayed position has gone stale**

  Depth changing, flow ≈ 0, for N minutes means DR isn't advancing and the position on the
  screen is drifting away from truth. The 2026-09-12 diver had no indication of this through
  35.8 minutes and 205 m of it. Bonus: the same condition turns every deco hang into a free
  current measurement.

  *Needs:* explicit accumulated-error/confidence state in firmware — the existing
  GPS-fix-trust decay gate is a different thing.

- [ ] **Measure small water movement: 1-2 m/min matters and nothing measures it reliably**

  2 m/min cross-track over a 15-minute scoot is 30 m, enough to miss the reef. On 11/21 the
  diver read "basically zero, perhaps 1-2 m/min" at two stops, and a clearly noticeable
  (but not scooter-worthy) flow at a third. Today's tools:

  - **GPS free drift**: good to ~0.01 m/s, but surface only, and the shallow water can be
    decoupled from depth.
  - **Current hold**: floor unknown. The documented 0.10 m/s "hard floor" was the DR gate
    on the logged column; the hold reads flow upstream of it, and on 11/21 reported 0.016
    and 0.023 m/s, matching the diver. Whether the impeller really turns at 1-2 m/min, or
    those were stray edges, is unmeasured. **The impeller is direction-blind**, so a hold's
    direction is wherever the diver pointed, and at 1-2 m/min the diver can't feel upstream.
  - **DR closure between known points**: measures integrated drift with direction, after
    the fact, if the truth points are good to ~10 m and the legs aren't parallel.

  *Steps, cheapest first:*
  1. **Find the impeller's stall speed.** Move the unit through still water at known slow
     speeds (pool: 1 m per 30 s, 1 m per 60 s, ...) and count pulses. A day's work, and it
     decides whether the hold is already the instrument.
  2. **Raw pulse logging** (Tier 1 flow item, agreed). It bypasses the DR gate, so every
     deco stop and every pause is a free magnitude sample.
  3. **Direction.** Even a working impeller can't give it. Candidates: a firmware-timed
     visual drift (release a sand puff or small neutral marker beside the scooter, point
     the scooter along its drift, press start/stop as it passes nose and tail; the unit
     records time and heading), or rotating the grounded scooter for the maximum reading.
     That only works if the impeller is directional enough at these speeds.
  4. **If the impeller stalls too high**, a different sensor: thermal (hot-film) or
     ultrasonic transit-time can see cm/s. Real hardware lift, so only after steps 1-3 say
     it's needed.

- [ ] **Rough DR from "motor on" when flow fails — DISCUSS BEFORE BUILDING**

  Stretch goal raised 2026-11-21. When the flow sensor faults, keep DR alive by detecting
  motor-on from IMU vibration and integrating heading × a nominal speed (that run's own
  average cruise flow speed before the fault). On 11/21 this reconstructed N2 → surfacing fix
  to 31 m over 596 m (5%) offline, against a flow-derived EP that was 38 km off.

  *Why it might be bad (for the discussion):*
  - **False confidence.** A position that looks normal but is heading-only is the worst
    failure mode for this product. It must look visibly degraded on the display, and
    arguably show an error ellipse that grows.
  - **The motor detector is 70% while maneuvering.** Fine for a straight transit, poor on
    the reef (mark → N2 closed at 88 m on 11/21).
  - **Nominal speed isn't constant**: scooter speed setting, battery sag, trim, towing a
    buddy. A run's pre-fault average bakes in whatever it was doing then.
  - **It can mask a dead sensor** long enough that the diver doesn't notice until the next
    dive.

  *Questions:* is a frozen EP plus a loud flow error safer than a degraded EP? Should it
  engage automatically or by diver choice? What's the right indication on a 2-inch screen?
  Does it ever feed the logged track, or only the display?

- [ ] **Targeted heading resampling still means manual transcription**

  Phase A shipped end to end — thin-sector detection, the endpoint, and the editable-rows
  manual-entry form. Phase B is the firmware round trip: server-synced targets pushed to the
  unit reusing `CAPTURE_HDG_POINT`, so the diver is steered to the specific bearings that are
  thin instead of transcribing them by hand. Deliberately sequenced after real-world use of
  Phase A.

  The final on-unit cal already lands at 1–2° at all check points, so this is friction, not
  correctness — the trigger to build it is that friction resurfacing.

- [ ] **Landmarks never reach the unit**

  The diver's local `waypoints::` list and the server's curated landmarks are entirely
  separate worlds. A new `cloud_client.h` call — `fetchNavAidsForSite(...)` mirroring the
  existing `fetchCalibrationStatus()` / `downloadUpload()` device-auth pattern — would
  populate a synced landmark cache distinct from the local list.

  *Blocked on* a `dive_sites` table existing in Dive Map: the device needs to ask "landmarks
  for the site I'm diving," and there's nothing to ask about yet. Follow-on: sort the
  downloaded list (or the existing `WaypointListPacket`) nearest-first before sending
  nav→display, reusing the full-screen waypoint picker in `display_main.cpp`. For line
  landmarks "nearest" means nearest-point-on-line — the firmware waypoint model is point-only
  today.

- [ ] **Speed cal can't be run underwater**

  Since 2026-10-29 the whole Cal submenu is hidden in dive mode, Speed cal included, to
  keep the at-depth menu short. The on-unit speed cal is still the rough first pass (unit
  on a stick, walked back and forth in shallow water a few times; close but not right); the
  real cal is long straight legs between known GPS points, done post-dive. If an on-unit
  underwater run is wanted again: an "advanced" / "allow cal underwater" switch set from
  the web page, which un-hides Speed cal (only) in dive mode. Undecided which.

- [ ] **Magnetic declination is a hard-coded constant**

  `DEFAULT_DECLINATION_DEG` in `config.h` (positive = East) is baked in at build time.
  14.7°E suits Lake Washington. A unit taken
  anywhere else shows MAG headings and MAG target bearings off by the difference. Wanted: look
  it up from lat/lon. Options: a public geomagnetic API (NOAA's calculator needs a key),
  computed on dive-map and synced like the cal, or the World Magnetic Model (WMM) evaluated on
  the device from the last good GPS fix, which works offline. The value would live in NVS and
  update at the surface. The WMM option needs no network, which suits a unit that is often
  offline.

  Since 2026-12-10 dive-map shows magnetic bearings by default, from WMM2025 at today's date.
  That puts a second declination next to the unit's. WMM gives 14.84°E on Lake Washington today
  (14.90 at Edmonds), against the fixed 14.7. 0.14° is negligible for steering, but whole-degree
  rounding means the map and the unit's MAG mode will sometimes disagree by 1° on the same
  bearing, and a diver who notices will wonder which one to trust. WMM also drifts about −0.1°/yr
  here, so the gap grows: about 0.4° by 2029. dive-map's WMM (the `magvar` npm package, verified
  against NOAA's test values) makes the "computed on dive-map and synced" option cheap. Whatever
  the unit ends up using, it should match the map.

- [ ] **Mounted cal: do the tilted rows earn their time?**

  Every mounted cal so far has filled the whole +30 and −30 rows, not just the 6 spread
  cells per tilted row the firmware needed until 0.7.26, and the unified cal screens
  raised auto-finish to all 36 cells (`MAG_CAL_SECTORS_MID` = 12, `kNeedTotal` = 36) to
  keep encouraging that, with FINISH available at any time. Nobody has checked whether the
  extra cells change the result.

  What the server does with them: the mounted correction is fitted from the **level row
  only** (≥ `MIN_MOUNTED_LEVEL_SAMPLES` = 30 still, level samples, no azimuth gap over
  `MOUNTED_LEVEL_MAX_GAP_DEG` = 90°, in dive-map's `calibration-processor/callib/fit.py`).
  The tilted rows only free the vertical hard iron b_z in
  `compute_mounted_correction_body`, which needs `MOUNTED_BODY_MIN_TILTED_SAMPLES` = 36
  still, tilted samples, about two dwells. The first real refit after that shipped
  (2026-10-23) found b_z ≈ 0 on this unit.

  *Analysis:* refit past mounted CSVs with the tilted rows thinned (all 12, the 6-spread
  rule, two dwells per row, none) and compare b_z, its standard error, and the heading
  residuals at tilt. If thinning changes nothing, drop `MAG_CAL_SECTORS_MID` in
  `config.h` back to 6 or lower (the dwell tests are written in terms of it) and tell
  divers they can stop early. The analysis runs in dive-map;
  the rule it decides lives here.

- [ ] **Calibration walkthrough in the user guide**

  The unified cal screens make calibration one process (1 Baseline, 1a Fill gaps, 2
  Mounted, 3 Heading) with the same frame and buttons throughout. `user-guide.md` should
  walk a new owner through it screen by screen: what each step is for, what to do, what
  "done" looks like, and what each result means.

  *Images:* `tools/cal_screen_mock/` renders every screen (`node
  tools/cal_screen_mock/render.js` → `png/`). `screens.js` was brought in line with
  `display.cpp` when the redesign was built (0.7.26), so they're ready to use; re-check
  against the shipped build first. Unblocked once 0.7.26 is out.

---

## Tier 4 — Long tail

Real, small, not urgent. Good candidates when something above is blocked on hardware or a dive.

- [ ] **Nothing frees space for a log once it is open**

  `cleanupOldLogs()` runs at boot only, and only until 32 KiB is free. A log that outgrows the
  free space drops rows silently: `logging.cpp` never checks a write's result. A two-hour
  HIGH or ungated MID log is ~540 KiB of the 768 KiB partition, so old logs have to be
  cleared by hand first. Wanted: when a log opens, free what its level could need, deleting
  already-uploaded logs first (`log_sync::isUploaded`), and warn on the display if it can't.

- [ ] **The status LED says nothing useful in dive mode**

  *Low priority.* The LED is tested and works (see Settled). In dive mode it only indicates
  that it's in dive mode — correct, and arguably enough, since it isn't the primary display
  or indicator and nothing is lost by it staying quiet. But it's an always-visible channel
  that's currently idle for the whole dive, and there is probably *something* worth putting
  on it. Open question is what: candidates are log-write health (the Tier 4 item above fails
  silently today), remaining log space, battery state, or a cal/sensor fault that the diver
  would otherwise only find on the display. Pick one that matters without needing to be read
  as a legend at depth — see the "minimize presses / preserve awareness" principle.

- [ ] **The logging integration example hardcodes roll and pitch to zero**

  `docs/logging-integration-example.cpp:122-123` carries two literal TODOs to extract them
  from the AHRS quaternion. Small, but it's the file someone copies from — the real
  extraction already exists in the orientation code.

- [ ] **Nav half of the sonar link**

  The sonar wants heading and motion state to gate a stationary average, and its range
  belongs on the nav display rather than a second screen at depth. The sonar already
  reserves GPIO 7/8 for a wired UART to this unit. The nav half is a spare UART, a port, and
  reusing the nav↔display link's framing and heartbeat rather than inventing a second one —
  that link's silent failure on a bad GPIO26/A0 joint is the reason this needs link health
  surfaced on both ends.

  Blocked on the transport decision, which is Rev B's call and lives with the rest of the
  reasoning (including why Bluetooth through 30 cm of seawater doesn't work) in
  [`sonar/backlog.md`](../../sonar/backlog.md) under "Nav link". Separately, and not blocked
  on any of it: cal and log sync between the two units is surface-only, where the WiFi both
  units already run works fine.

- [ ] **Speed cal assumes the flow meter is linear**

  *Low priority.* `speed_cal` stores one k (Hz per L/min), so the firmware treats pulse
  rate as proportional to speed across the whole range. Nothing has measured whether
  that's true, and turbine meters typically under-read near stall. The 2026-12 bench
  ratio test ([flowmeter-ratio-firmware.md](flowmeter-ratio-firmware.md),
  `tools/flow_ratio/`) records `ratio` vs `old_hz_avg` across the range, and is the first
  data on this. For the meter swap it is used assuming linearity, as a single ratio near
  cruise. Once that data is in, decide whether a frequency-dependent k is worth building.

  *First data, 2026-12-02 (new/old ratio):* flat at ~0.87 from 14 to 29 Hz on the old meter,
  dropping to 0.80 at 50 Hz (~1.85 m/s, above operating speed). So linear enough over the
  range that matters. Below 14 Hz is unmeasured (a faucet won't hold that flow), and that's
  where a stall would show. A ratio can't say which meter bends; a bucket test would.
  Note the test runs both meters at equal volume flow in series, which the tube's
  ram-driven intake doesn't, so the curve shows meter non-linearity, not the whole
  in-water response.

---

## Settled — do not re-open

Decisions already made, recorded so they stop costing time. If one of these comes back up,
the answer is here, not in fresh analysis.

- **Nav-board status LED works as designed** — *bench + in-water tested, closed 2026-11-09.*
  Built 2026-10-14 (`util/status_led.h`, legend in `docs/user-guide.md`), now fully tested.
  GPS indication works well, and dive/surface mode reads correctly (indirectly). No rework
  owed; the only remainder is the open Tier 4 question of what else it could report in dive
  mode.

- **Mast-mounted GPS indicator board — built, not needed** — *2026-11-09.* A second NeoPixel
  indicator board was built and works correctly, but reading the NeoPixel on the nav board
  is easier than looking up into the mast, so it earns nothing in practice. Good build, not
  worth integrating or maintaining. Don't re-propose remote/mast indicators unless the nav
  board itself becomes hard to see.

- **Near-vertical roll noise in gap-fill** — *closed 2026-09-18.* "Noise near vertical is just
  a part of the game." Roll credit near vertical is largely noise and stays that way;
  `reconstructRoll`'s 1e-6 g degenerate guard never fires and returns 0.0 = sector 0 =
  UPRIGHT, so at true vertical the device credits "upright" rather than refusing. A gate
  (require cos(pitch) ≥ 0.1) would stop the grid claiming roll diversity it doesn't have, at
  the cost of rejecting samples the diver worked to collect. The mitigation is technique —
  work the ~65° band edge, not the pole — documented in `docs/dev-calibration-guide.md`.

- **TLS CA pinning removed, not made refreshable** — *2026-08-27.* `CLOUD_ROOT_CA_PEM` and
  `rootCaConfigured()` are gone; every `WiFiClientSecure` in `cloud_client.cpp` calls
  `setInsecure()`. The connection is still encrypted; the server's chain is not validated.
  Chosen over building CA-rotation machinery for non-sensitive dive data — a Let's Encrypt
  root rotation would otherwise brick every deployed unit until someone finds it and plugs in
  USB, which is the exact failure mode cloud sync existed to avoid.

- **Finning is not a supported speed-cal mode.** No real-time motor signal exists on the unit,
  so the 6 m/min gate is the deliberate substitute. Note that speed cal `k` is a *divisor* —
  smaller k means faster — the cross-section cancels, and bad history entries must be reset,
  never averaged out.

- **float32 lat/lon in the logs** — *deferred deliberately, not an oversight.* 0.43 m of
  quantization (3.81e-6 deg at 47.7 N) against a 20–50 m typical position error at a wreck.
  `pos_x_m`/`pos_y_m` are finer, so the loss is only in the lat/lon conversion. **The one
  exception worth raising:** a *calibration* dive, where small distances get back-solved from
  GPS. A per-log opt-in — double, or fixed-point offsets from a log-header origin — is the
  shape wanted there.

- **Load-state magnetic offset** — *measured, too small to act on.* A repeatable 0.38 µT in
  |B| and 0.33° in heading between power states, sign reversing on all four edges, with the
  board stationary (pitch spanning 0.10°, roll 0.08°). Genuine and current-dependent, but a
  single calibration can only absorb it in one state and it isn't worth compensating.
  Separately: "shutting off WiFi makes a small difference" was **not** evidence for anything
  before 2026-09-16, because `TOGGLE_WIFI` never moved the radio — it only flipped
  `gWifiEnabled` and wrote NVS. That's since fixed, so a menu WiFi toggle is now a valid load
  test.

- **Baseline has a live grid** — *shipped 0.7.25, hardware-verified 2026-11-07.* An
  in-session sphere fit locks a few seconds into the tumble and the grid takes over;
  see `docs/baseline-live-grid-plan.md`. On the first real session the transition
  was clean, and the collection was "meaningfully useful" rather than blind. Baseline,
  then gap-fill, gave a really good baseline; mounted and the 12-point heading cal
  followed normally, finishing within 1–2° at every test point. This retires two old
  items: the rough-scan constants (`MAG_CAL_ROUGH_SCAN_MIN_SAMPLES`, `_EXPECTED_RANGE`)
  and the X/Y/Z bar labels. The bars are now only the few seconds before lock, so
  neither is worth tuning.

- **The two-pass baseline cal was retired, not shipped.** Corrected 2026-11-05: this entry
  used to say the opposite. Baseline is a ROUGH_SCAN-only tumble (BTN2 sends
  `FINISH_BASELINE_COLLECTION`), and the live grid lives in gap-fill. That's the flow
  verified on hardware, including the 2026-09-18 reference run. Roll coverage *is* tracked,
  in gap-fill and server-side. A live baseline grid is reopened on new evidence; see the
  live-grid entry above. That doesn't reopen the 2026-07-25 design: the Mahony-fed COLLECT grid and
  the min/max handoff stay retired.
