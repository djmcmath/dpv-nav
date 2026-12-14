# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

DPV-Nav is an inertial navigation system for underwater DPVs (Diver Propulsion Vehicles / scooters). It provides tilt-compensated heading using AHRS (Mahony filter), dead-reckoning position via flowmeter integration, and displays bearing/distance to home on a TFT display.

**Target Hardware:** ESP32 (FeatherESP32), LSM6DS33 (accel/gyro), LIS3MDL (magnetometer), GPS, flow sensor, ST7789 TFT (320×240)
**Architecture:** Two-device system — nav device (sensors/AHRS/GPS/position) + display device (TFT/buttons), linked via Serial1 JSON packets at 10 Hz
**Language:** C++ (Arduino framework via PlatformIO)
**Main entry points:** [src/nav_main.cpp](src/nav_main.cpp) (nav device), [src/display_main.cpp](src/display_main.cpp) (display device)

## Build & Development Commands

### Build (Compile)
```bash
pio run -e nav        # Build nav device only
pio run -e display    # Build display device only
pio run               # Build both
```

### Upload to Device
```bash
pio run -e nav -t upload       # Upload to nav device (COM6)
pio run -e display -t upload   # Upload to display device (COM4)
```

Upload ports are configured in `platformio.ini`. To change, edit `upload_port` in the relevant `[env:]` section.

### Serial Monitor
```bash
pio device monitor
```

### Upload LittleFS Filesystem

Neither board needs it. There is no `data/` directory: every file on the nav
board's filesystem is written at runtime (cal results, dive logs, `/currents.csv`),
and the display board's filesystem is unused.

```bash
pio run -e nav -t uploadfs       # DESTRUCTIVE. Erases dive logs, mag_base.json,
                                 # mag_mount.json, hdg_fourier.json, motor_cal.json,
                                 # speed_cal.json, cal_targets.json and the cal
                                 # archives. Pull anything you want off
                                 # tern.local first. It also erases
                                 # /log_uploads.json, so any dive log still on
                                 # the unit is re-uploaded on the next connect
                                 # (harmless -- the server dedupes by content
                                 # hash -- but it costs a stall per file).
```

The menu is **not** a file. It used to be overridable by `/menu.json` on the
display board's LittleFS, which OTA and firmware flashes never update, so a
stale file silently hid every item added after it (NAV > Current, Sept 2026).
It is now compiled in only (`buildMenu()` in [menu.cpp](src/menu/menu.cpp)),
and the display deletes any leftover `/menu.json` at boot.

### Clean Build
```bash
pio run -t clean
```

### Host-Side Tests

Logic that is pure C++ is factored so it can be compiled and run on the host,
without hardware:

```bash
tools/dpvlink_test/run.sh    # NavPacket / CalProgressPacket / CalOrientPacket wire round-trips
tools/mounted_dwell_test/run.sh  # mounted cal: when a cell may record (dwell capture)
tools/level_gate_test/run.sh     # 12-point heading cal: when BTN2 may mark (level + still + settled)
tools/lognames_test/run.sh   # dive-log filename grammar and age ordering
tools/logidle_test/run.sh    # log idle gate: when LOW/MID drop to a heartbeat
tools/logrecord_test/run.sh  # binary MID/HIGH record vs. tools/decode_binlog.py
tools/statusled_test/run.sh  # nav-board status LED: state priority, heartbeat, "fix logged"
tools/baseline_boot_test/run.sh  # baseline live grid: lock/re-bin/ceiling vs. the Python model on real baselines
tools/cal_keys_test/run.sh   # cal screens' softkeys: hold BTN1 to discard, BTN2 to advance, chords inert
tools/orient_equiv/          # per-sample orientation vs. the server's port
```

Each compiles the real source rather than a copy — keep it that way when
adding more.

## Code Architecture

### Namespace Organization

Code is organized into namespaces by subsystem:
- `imu::` - Sensor drivers and raw I2C reads (LSM6DS33 accel/gyro, LIS3MDL mag)
- `mahony::` - AHRS filter (quaternion-based attitude/heading reference)
- `math::` - Orientation calculations and conversions (quaternion ↔ Euler)
- `nav::` - Position estimation (dead reckoning, GPS truth, home waypoint)
- `gps::` - GPS driver (Adafruit Ultimate GPS, NMEA parsing)
- `flow::` - Flow sensor driver (hall-effect pulse, speed calculation)
- `display::` - TFT display driver (ST7789 320×240, direct hardware writes, nav + debug screen rendering)
- `menu::` - Hierarchical menu system (compiled in, button-driven, on display device)
- `logging::` - Data logging system (LittleFS-based; `/logs/YYYYMMDD-NNN.csv` at LOW, `.bin` at MID/HIGH — decode with `tools/decode_binlog.py`)
- `boot_log::` - Persistent (NVS) reset-reason/cleanup-event history and the active-log-path marker that stops a brownout-interrupted dive log from being swept by `logging::`'s boot-time cleanup (see below)
- `log_sync::` - Automatic dive-log upload once the unit joins a known network
- `storage::` - Calibration persistence (JSON files in LittleFS)
- `hdg_cal::` - Fourier heading calibration (load hdg_fourier.json, apply Fourier-series correction)
- `nvs_nav::` - Nav device runtime state persistence (ESP32 NVS via Preferences)
- `nvs_disp::` - Display device settings persistence (ESP32 NVS via Preferences)
- `status_led::` - Nav board's onboard NeoPixel: GPS-fix-logged indicator on the surface, heartbeat at depth, latched off at power-off ([util/status_led.h](src/util/status_led.h), pure state logic host-tested in `tools/statusled_test/`)

### Directory Structure

```
src/
├── nav_main.cpp               # Nav device entry point (sensors, AHRS, GPS, DR, serial link)
├── display_main.cpp           # Display device entry point (TFT rendering, buttons)
├── board_pins.h, config.h     # Hardware pin definitions and config constants
├── drivers/                   # Low-level sensor/peripheral drivers
│   ├── lsm6ds33.cpp/h         # Accel/gyro driver
│   ├── lis3mdl.cpp/h          # Magnetometer driver
│   ├── display.cpp/h          # TFT display driver (ST7789 320×240, direct hardware writes)
│   ├── flow_sensor.cpp/h      # Flowmeter driver (hall-effect pulse)
│   └── gps.cpp/h              # GPS driver (Adafruit Ultimate GPS, NMEA)
├── sensors/                   # High-level sensor interfaces
│   ├── imu.cpp/h              # Unified IMU API (init, read, calibrate)
│   └── calib.cpp/h            # Calibration structures (Calib3, MagCalib)
├── math/                      # AHRS and math utilities
│   ├── mahony.cpp/h           # Mahony filter (gyro + accel + mag fusion)
│   └── orientation.cpp/h      # Quaternion/Euler conversions, heading calculation
├── nav/                       # Navigation logic
│   ├── nav_model.cpp/h        # Position estimation (dead reckoning + GPS truth + home)
│   ├── ui_controller.cpp/h    # Display updates and user interface
│   └── state.h                # State machine definitions (BOOT/CAL/NAV/ERROR)
├── menu/                      # Menu system (display device only)
│   ├── menu.cpp/h             # Hierarchical menu: definition, state machine, rendering, actions
├── util/                      # Utilities
│   ├── logging.cpp/h          # Data logging to LittleFS (see log_names.h for the filename grammar)
│   ├── log_names.h            # Dive-log filename grammar; pure C++ so tools/lognames_test/ can exercise it
│   ├── log_record.h           # LogData + the 73-byte binary record MID/HIGH write (v2; v1 was 77). Pure C++, host-tested (tools/logrecord_test/)
│   ├── log_idle.h             # Idle gate that thins LOW/MID to one row a minute on the surface. Pure C++, host-tested (tools/logidle_test/)
│   ├── boot_log.cpp/h         # NVS-backed boot/crash history + active-log-path crash protection (see "Log rotation vs. a mid-dive brownout" below)
│   ├── storage.cpp/h          # Calibration save/load (JSON)
│   ├── nvs_state.cpp/h        # Runtime state persistence (ESP32 NVS: toggles, position)
│   ├── hdg_cal.cpp/h          # Fourier heading calibration (load /hdg_fourier.json, apply Fourier-series correction)
│   ├── speed_cal.cpp/h        # Speed cal k-factor history (LittleFS /speed_cal.json, rolling 6-run average)
│   ├── motor_cal.cpp/h        # Motor-on heading offset (load /motor_cal.json, single fixed correction)
│   ├── mounted_dwell.cpp/h    # Mounted cal dwell capture: when a cell may record. Pure C++, host-tested (tools/mounted_dwell_test/)
│   ├── cal_keys.h             # Cal screens' softkeys: hold BTN1 = QUIT/REJECT, BTN2 = FINISH/MARK/ACCEPT/OK. Pure C++, host-tested (tools/cal_keys_test/)
│   ├── baseline_boot.cpp/h    # Baseline live grid's in-session bootstrap: sphere refit, lock gate, re-bins, ceiling. Pure C++, host-tested (tools/baseline_boot_test/)
│   └── mag_cal_orient.cpp/h   # Algebraic per-sample orientation for gap-fill cal — VERBATIM PORT of the server's callib/coverage.py (read its header first: the axis convention is a 180° trap)
└── types/
    └── types.h                # Core data types (Vec3i16, Vec3f, Calib3, MagCalib, etc.)
lib/
└── dpvlink/
    └── dpvlink.h/cpp          # Inter-device packet format (NavPacket, DebugPacket, DisplayCmd, cal packets incl. CalRespondedPacket, JSON wire format)
```

### Data Flow Pipeline (Nav Device)

1. **Raw I2C reads** ([sensors/imu.cpp](src/sensors/imu.cpp)): I2C transaction → `Vec3i16` (raw counts)
2. **Unit conversion** ([sensors/imu.h](src/sensors/imu.h)): Raw counts → physical units (g, rad/s, µT)
3. **Calibration** ([sensors/calib.h](src/sensors/calib.h)):
   - Accel/Gyro: `Calib3` applies bias subtraction + scale factor
   - Magnetometer: **thermal compensation first** (in `readMagRaw_SensorFrame()`, `/mag_temp.json`, normalizes to 21 °C die temp), then `MagCalib` applies hard-iron offset + soft-iron matrix (3×3)
4. **AHRS fusion** ([math/mahony.h](src/math/mahony.h)): Normalized sensor vectors → `Quaternion` (orientation)
5. **Euler extraction** ([math/orientation.h](src/math/orientation.h)): Quaternion → Roll/Pitch/Yaw (rad)
6. **Heading calculation**: Yaw → `headingRawDeg` (0-360°) → `headingDeg` (Fourier hdg_cal correction applied if `/hdg_fourier.json` loaded, else same as raw, then motor-on heading offset added if `/motor_cal.json` loaded). Both values are sent in NavPacket (`heading_deg` = corrected, `heading_raw_deg` = pre-correction).
7. **Speed selection**: GPS speed is filtered through a two-stage gate before use. First, a SOG (Speed Over Ground) deadband rejects speeds below 0.5 kn as position jitter noise and trusts speeds above 2.0 kn unconditionally. Speeds in the middle zone must also pass a COG (Course Over Ground) coherence check — an EMA of sin/cos(COG) whose resultant length measures heading consistency (0=random, 1=steady). If GPS speed fails either check, flowmeter speed is used instead. See `GPS_SOG_NOISE_FLOOR_KN`, `GPS_SOG_TRUST_FLOOR_KN`, and `GPS_COG_COHERENCE_THRESH` in [config.h](src/config.h).
8. **Position estimation** ([nav/nav_model.h](src/nav/nav_model.h)): Dead-reckoning integration (speed × heading × dt) with optional GPS truth override
9. **Serial link**: `NavPacket` sent to display device at 10 Hz via JSON over Serial1. Optional `DebugPacket` at 5 Hz when `ENABLE_DEBUG_PACKET` is set.

### Position Estimation System

The position model ([nav/nav_model.cpp](src/nav/nav_model.cpp)) uses flat-earth local XY coordinates in meters, suitable for the <1 mile operating range of a dive:

- **Baseline position**: Default 42°N, 122°W (configurable in [config.h](src/config.h)); used for local XY ↔ lat/lon conversion
- **Dead reckoning** (100 Hz): `x += speed × sin(heading) × dt`, `y += speed × cos(heading) × dt`
- **GPS truth**: When GPS has a fresh fix and `DEFAULT_USE_GPS_POSITION` is true, position snaps to GPS lat/lon (converted to local XY)
- **Home waypoint**: BTN1 press sends SET_HOME → snapshots current (x,y) as home; display shows distance and bearing back to home
- **No home**: Display shows X/Y meters from starting point

Key functions in `nav::`:
- `init(baselineLat, baselineLon)` — set coordinate origin
- `updateDR(heading_deg, speed_ms, dt)` — dead-reckoning step (call every loop)
- `updateGPS(lat, lon)` — snap position to GPS truth (when available)
- `setPosition(x_m, y_m)` — directly set position (used on boot to restore NVS-saved position)
- `setHome()` / `clearHome()` — manage home waypoint
- `distanceToHome_m()` / `bearingToHome_deg()` — range/bearing to home

### Sensor Configuration Pattern

Sensors are configured at startup via structs passed to `imu::init()`. See [nav_main.cpp](src/nav_main.cpp):

```cpp
imu::ImuConfig imuConfig{
  .accel_g_fullscale = 16.0f,
  .gyro_dps_fullscale = 2000.0f,
  .mag_uT_fullscale = 4.0f,
  .sample_hz = 100
};

imu::AxisMap imuAxisMap{
  .x_axis = +1,  // +1=+X, -1=-X, +2=+Y, -2=-Y, +3=+Z, -3=-Z
  .y_axis = +2,
  .z_axis = +3
};
```

**`AxisMap`** handles physical board orientation by mapping logical axes (X/Y/Z in navigation frame) to physical sensor axes with sign flips. Critical for correct heading.

### Calibration System

The system supports automatic calibration with persistence to LittleFS (flash storage):

**Magnetometer (two-stage, menu-triggered, cloud-fit):**
- **The cal screens are one frame** ([docs/cal-screens-unified-plan.md](docs/cal-screens-unified-plan.md), 2026-11): header with the step strip `1 1a 2 3` (Baseline, Fill gaps, Mounted, Heading) and a counter toward whatever ends the step, a work area, one status line, and two softkeys (BTN1 left, BTN2 right). BTN2 keeps going (FINISH, MARK, ACCEPT, OK); holding BTN1 for `LONG_PRESS_MS` throws the work away (QUIT → `DisplayCmd::QUIT_CAL`, REJECT), with the key filling red; a tap only shows a hint. Any press with both buttons down does nothing there, so the two-button reinit can't finish a cal ([cal_keys.h](src/util/cal_keys.h)). The frame helpers in `display.cpp` each cache what they last drew, so every cal screen redraws only what changed.
- **Baseline** (CAL > Baseline (1)): Device off DPV, full sphere coverage. Starts on axis-range bars (`ROUGH_SCAN`) while [baseline_boot.h](src/util/baseline_boot.h) refits a hard-iron sphere to the stored samples every 25. Once the fit passes the lock gate (N ≥ 50, radius within 10% of `MAG_CAL_EXPECTED_FIELD_UT`, direction spread ≥ 0.004, bias stable to 2 µT), it switches to `BASELINE_GRID`: gap-fill's grid and roll widget, every cell a target, each sample binned through `mag_orient::orientSample` against the in-session bias. The spread gate exists because a spin about a horizontal axis makes a ring that passes the radius gate and locks ~20 µT off. A post-lock bias move past 3 µT re-bins everything, and a (cell, roll) stops accepting at 2× gap-fill's finished threshold. The diver presses FINISH (BTN2, `FINISH_BASELINE_COLLECTION`); the only automatic finish is the sample buffer filling at `MAG_CAL_BIN_MAX_SAMPLES` (2160), which the header counts toward. A full grid never ends it. The live grid was retired 2026-07-25 after six failed attempts ([docs/baseline-cal-two-pass.md](docs/baseline-cal-two-pass.md)) and brought back in 0.7.25 ([docs/baseline-live-grid-plan.md](docs/baseline-live-grid-plan.md)). Every gate constant is mirrored by dive-map's `calibration-processor/tools/baseline_bootstrap_replay.py`, and `tools/baseline_boot_test/` checks the two agree sample for sample on five real baselines; change one, regenerate the other's reference files. Collects samples to `/mag_baseline_samples.csv`.
- **Mounted** (CAL > Mounted (2)): Device installed on DPV. A 3×12 grid filled **one dwell per cell**: a cell records only after the unit has sat still inside that row's attitude window ([mounted_dwell.h](src/util/mounted_dwell.h)), because the server's fit takes "down" from the accelerometer and cannot use a sample taken in motion. `showMountedCal()` shows an attitude indicator, a motion bar and a hold bar so the diver can see how close they are. Auto-completes at all 36 cells (`MAG_CAL_SECTORS_MID` = 12 since 2026-11; it was six spread cells per tilted row, and whether the tilted rows earn their time is a backlog analysis), and FINISH ends it any time after the first cell (`FINISH_BASELINE_COLLECTION` covers cal_mode 6 now). Collects samples to `/mag_mounted_samples.csv`. The stillness and attitude limits (`MAG_CAL_DWELL_*` in [config.h](src/config.h)) are deliberately tighter than the server's in `callib/fit.py`; nothing forces the two to agree. See dive-map's [mounted-cal-dwell-plan.md](../dive-map/docs/architecture/mounted-cal-dwell-plan.md).
- **Every cal CSV row carries `mag_temp_c` and `tcomp`** (was thermal compensation already applied to that row), mounted rows a `dwell` number, and (since 0.7.25) `dev_bin`/`dev_roll`: the cell and roll sector the device showed when it accepted the sample, −1 if none, never rewritten by a re-bin. They trail the nine columns the server reads by position — never reorder those nine.
- **Both stages upload and fit in the cloud automatically** if the unit has WiFi at completion (`cloud::runCalibrationUpload`, same round trip described under Fourier Heading Calibration below): result is staged, not written over the active file, and the display shows the result (RMS in the band colour, GOOD/OK/POOR). ACCEPT copies staged → active and hot-reloads immediately; nav tells the server only if the copy worked. **Accepting a baseline also downloads its gap-fill target map** (`cal_sync::refreshGapFillTargets()`), and deletes `/cal_targets.json` if the server didn't take the accept or the download fails, so gap-fill can never run on the previous baseline's map. Nav sends `CalRespondedPacket` ("A") once an ACCEPT or REJECT is fully handled, on every path; the display holds a Saving screen (inside the `linkAlive` overrides) until then, then an Installed screen with what's next.
- **No WiFi at completion:** display shows an offline notice; the CSV is still saved to LittleFS, so the old manual fallback still works — run `python tools/mag_calibration.py --mode baseline mag_baseline_samples.csv` (or `--mode mounted --base mag_base.json mag_mounted_samples.csv`), then upload the result to LittleFS root.
- **Filename matters for the manual fallback only** (the cloud path always writes the right name): the firmware only ever reads `/mag_base.json` and `/mag_mount.json` from the root (see [src/util/storage.h](src/util/storage.h)). Do **not** pass `--output` with a different name (e.g. `mag_mounted.json`) unless you rename it to `/mag_mount.json` on upload — otherwise the device silently ignores it and keeps running the previous (stale) calibration. The script warns if the output name won't be read.
- On boot: tries `mag_base.json` + `mag_mount.json` chain → falls back to legacy `mag_cal.json` → falls back to 90s blocking sweep.
- **Filling coverage gaps:** see "Guided Gap-Fill" below (device-side, Baseline only) and the Fourier Heading Calibration entry below (website form, hdg only) — different mechanisms because a 2-D orientation grid and a 1-D ring of headings need different gap detection.

**Gyroscope:** On first boot (no `gyro_cal.json`): 10s stationary bias sampling. Subsequent boots load from LittleFS.

**Accelerometer:** On first boot (no `accel_cal.json`): 6-point orientation sequence (X+/X-/Y+/Y-/Z+/Z- facing down, 2.5s each). Subsequent boots load from LittleFS.

**Fourier Heading Calibration (CAL > Heading (3)):**
- Optional, run after completing baseline + mounted mag cal. Run in a magnetically clean environment (living room, not garage).
- On-device: display guides user through 12 headings (0°, 30°, 60°, … 330°) at 30° intervals. User aligns DPV to each target and presses BTN2. Nav device records `(target, indicated)` pairs and saves to `/hdg_samples.csv`.
- **Level gate (2026-10-20).** BTN2 marks only when the unit is level within `HDG_CAL_LEVEL_TOL_DEG` (3°, pitch and roll, accel-only) and still for `HDG_CAL_LEVEL_SETTLE_MS` (1.5 s) — [level_gate.h](src/util/level_gate.h), on the nav board, sharing [stillness.h](src/util/stillness.h) with mounted dwell capture so "still" means one thing. The state, hold %, and the gate's own pitch/roll ride in NavPacket (`lg`/`lh`/`lgp`/`lgr`, only while `gHdgCalActive`). The prompt draws the mounted cal's horizon (`drawHorizon()`, 6× gain), and the status line reads Not level (red) / Hold still (yellow) / Ready - press MARK (green), with the MARK key green only when ready; the display renders at 10 Hz while collecting. TARGET is the big number; the unit's own reading is smaller, gray and labelled INDICATED HDG, so divers align to the compass instead of making the two match. Each CSV row records `pitch,roll,motion,level_state`. `HDG_CAL_LEVEL_GATE = false` is the off-level test build: the status line says GATE OFF - test build, and MARK always marks. A nav build that sends no gate data (INACTIVE) is never gated.
- **Same cloud round trip as baseline/mounted mag cal**, triggered from the 12th point's completion (`FINALIZE_HDG_CAL` in nav_main.cpp): if WiFi is connected, the CSV uploads automatically, the server fits it (auto-selecting 1–4 harmonics) and returns a quality band + `max_err_deg`, the **leave-one-out worst case** (each point's error against a curve fitted without it; bands 5°/8°, since 2026-10-16), which is what the band grades, staged to `/hdg_fourier_pending.json`. The nav board forwards `max_err_deg`, **not** `rms_pct` (for hdg that is the RMS; forwarding it is how the screen once showed two different "max errors"). The result uses the shared `showCloudCalResult()`: one big number in the band colour with GOOD/OK/POOR, ACCEPT on BTN2 and REJECT on a BTN1 hold, and no recommendation text (on no step since 2026-11). A backend too old to send `max_err_deg` shows "--". Accept copies staged → active `hdg_fourier.json` and hot-reloads. **No WiFi:** offline notice shown, `/hdg_samples.csv` still saved — fall back to `python tools/fourier_fit.py hdg_samples.csv`, upload the resulting `hdg_fourier.json` manually.
- The JSON contains `n` (number of harmonics, 1–4) and `c` (Fourier coefficients array). Up to 4 harmonics (9 coefficients: DC + 4×cos/sin pairs).
- **Filling sector gaps:** the server also checks `sector_adequacy` on every fit — any gap > 45° between the collected **indicated** headings gets flagged (e.g. only 4 of 12 points falling in a 330°→060° span). Unlike Baseline's `CAL > Fill gaps`, there is no on-device flow for this at all — no firmware change, no menu item. The Dive Map website's Calibration History shows a "thin sector(s)" badge on the affected row; expanding it shows an editable-rows form (seeded from the suggested bearings) where the diver aims the DPV at each bearing, reads the indicated heading off the display, and types the `(actual, indicated)` pair in by hand. Submitting posts to `POST /calibrations/{id}/hdg-manual-samples`, which combines it with the original upload and re-fits, producing a new pending row to Accept/Reject on the website.
- **Two frames, and the 2026-08-27 fix.** Gap *detection* is in the indicated domain (that's what the Fourier series is a function of, so that's where it's unconstrained). Gap *suggestions* must be actual bearings, since that's all a diver can steer. `sector_adequacy` used to emit the indicated-frame division points and the form seeded them into the `actual` column — so the diver was told to steer a bearing that landed right next to a point already collected, adding no coverage and degrading the fit. It now interpolates between the two observed points bracketing the gap (never the fitted curve — inside the gap that's the least trustworthy thing available), rounds to `SUGGESTION_ROUNDING_DEG` (5°, the finest a diver holds on a small compass), and drops anything within `MIN_SUGGESTION_SEPARATION_DEG` (10°) of an already-collected bearing. `from_deg`/`to_deg`/`span_deg` stay indicated-frame; `suggested_headings`/`from_actual_deg`/`to_actual_deg` are actual-frame. Every pre-existing test used `actual == indicated` data, which is exactly why the bug was invisible.
- **Reading the indicated heading: `DISPLAY > Heading` → `RAW`.** The toggle cycles TRUE → MAG → RAW. RAW substitutes `heading_raw_deg` — which nav_main.cpp already sends as the pre-Fourier, pre-motor-offset *magnetic* heading, i.e. exactly what `CAPTURE_HDG_POINT` records — so `hdg_fourier.json` and `motor_cal.json` stay installed. This replaced a delete/zero/reload/restore ritual that had no backup path for `motor_cal.json`. RAW is a bench mode: it renders in yellow with an `R` suffix, and `nvs_disp::load()` deliberately reverts it to MAG on boot so a forgotten toggle can't leave the unit navigating uncorrected.
- **Accepting on the website does not push to the device by itself.** A web-accepted result (from this gap-fill form, or a merged Baseline gap-fill) only updates the database until the diver explicitly pulls it: on `tern.local`, under "Calibration Cloud Sync," press "Check for updates." A calibration accepted on-device via the normal accept/reject screen needs no such step.
- At runtime, `hdg_cal::apply()` evaluates the Fourier series to correct `headingRawDeg` → `headingDeg`. Loaded silently on boot from `/hdg_fourier.json` (skipped if absent).
- Display shows `heading_raw_deg` from NavPacket during cal prompts (pre-correction absolute readings, not residual corrections).

**Speed Calibration (CAL > Speed cal):**
- Swim a known distance (150–500 ft) at cruise speed; automatic run detection via flow threshold + heading-deviation stop.
- k-factor computed from total pulse count + true distance; stored as rolling 6-run average in `/speed_cal.json`.
- RESET+ACCEPT clears history (use after DPV service); ACCEPT adds to average; REJECT discards.

**Guided Gap-Fill (`CAL > Fill gaps (1a)`):**
- A *second* baseline pass that patches only the orientation cells the server flagged as thin or empty on the installed baseline cal. Uploads as a `baseline` collection and is combined with the existing one from the website's merge picker.
- Two hard preconditions, both refused with an on-screen message rather than degraded: a baseline cal must be installed, and a target map must have been synced. A refusal arrives as a FAILED `CalCloudResultPacket`; the display tells it from an upload failure by `gGapFillStarting` and shows "Can't start". Accepting a baseline on the unit downloads its map (above); otherwise sync happens via `tern.local`'s "Check for updates" button (not a device menu item — the on-device refusal text used to wrongly say `CAL > Check for updates`, fixed) — every click re-syncs the target map, cached at `/cal_targets.json`, in addition to whatever cal files it installs (`cal_sync.cpp`'s `refreshTargets()`, unconditional on both branches of `checkForUpdates()`). A sync failure (e.g. the accepted baseline predates coverage grading) now shows up in the result text on `tern.local` itself instead of only a Serial log line — this used to fail silently and was the actual cause of "Fill gaps" refusing with no obvious explanation.
- **Its live grid bins on the installed baseline cal** — orientation is computed algebraically per sample by [mag_cal_orient.h](src/util/mag_cal_orient.h) (`orientSample`) with no Mahony filter in the path. That is what separates it from the six failed attempts at live orientation feedback documented in [docs/baseline-cal-two-pass.md](docs/baseline-cal-two-pass.md). Baseline's own grid (0.7.25) uses the same path against an in-session fit instead.
- Which cells are targets is decided **server-side and never recomputed on the device** — the thin/empty thresholds are still being tuned, and keeping the judgement on the server means retuning them costs a sync, not a reflash.
- Per-cell acceptance caps (`MAG_CAL_GAPFILL_TARGET_CAP` / `_UNTARGETED_CAP` in [config.h](src/config.h)) keep gap-fill from creating the next over-weighted bin while closing an empty one.
- Auto-completes when every target is satisfied; BTN2 still finishes early, since a targeted cell can be physically unreachable.
- Host-side tests in [tools/README.md](tools/README.md) prove the port matches the server and that a flagged cell reaches the device as the same cell — run them after touching either side.
- **Steering feedback (2026-09-17):** the grid packet is 319 bytes and so is capped at 2 Hz, but a diver aiming at a target cell is running a closed hand-eye loop, and 2 Hz of *unfiltered instantaneous* position is too slow and too aliased to close it — while the unit moves, each frame lands somewhere effectively random inside the motion envelope, which is what made the highlight look like it jumped. `CalOrientPacket` ("O", 78 bytes) carries only the attitude-varying subset at 10 Hz (`CAL_ORIENT_INTERVAL_MS`), for the two grid modes only; the display merges it into its cached `CalProgressPacket` and re-renders. (Since 2026-10-11 it is ~120 bytes: it also carries mounted's roll, motion, hold and capture-state fields.) The roll fields travel **with** `current_bin` deliberately — the widget describes the cell under the highlight, so splitting them would paint one cell's roll coverage under another's box. `showCalGrid` also draws a live sub-cell **dot** at the fractional (heading, pitch), since a cell border alone quantizes attitude to 30° before the diver sees it and gives them no continuous error signal to steer on; its elevation-band table must match `elevBand()`, and the level band being 60° tall while the rest are 30° is why it is a table and not arithmetic. The orientation readout is now numeric (`284° -37°`) because an 8-point compass rose cannot name which of 12 columns you are in.
- **One definition of "finished" (2026-09-17).** The grid coloured a targeted cell green at `MAG_CAL_GAPFILL_TARGET_CAP` (15) *total* samples, while the "N/M cells" counter and auto-completion used `binRollSatisfied()` — upright 15 **plus** 5 in each other roll sector. So 15 upright-only samples painted a cell green exactly when its roll coverage was missing, the counter didn't move, and the device kept accepting samples in a "finished" cell. `CalProgressPacket` now carries a packed per-cell finished map (`"dn"`, 1 bit per cell, 16 hex chars) straight from `binRollSatisfied()`, and the display colours by it — one predicate behind the grid, the counter and completion. Falls back to the count rule only against a nav build too old to send the map.
- **Gap-fill bins on the BASELINE-ONLY cal (2026-09-17).** It used to bin live orientation through the installed base∘mount chain. Gap-fill is an **off-DPV** pass and the server's target grid lives in the baseline frame — `magBinCalDumpCSV()` stores **raw** counts, so `coverage.py` bins them through its own fit of the baseline collection and never sees a mounted correction. Applying the mount off-scooter corrects for iron that isn't there: with this unit's `mag_mount.json` (soft-iron `diag(0.81, 1.32, 1.0)`, a 63% X/Y anisotropy) that measured up to **22° of heading error, ~29% of level headings binned into the wrong cell**, and a **roll-dependent swing of ±6…±12°** — because rolling the unit turns the field through an anisotropic matrix. `magBinCalBegin()` takes the binning cal explicitly; nav_main loads base (then legacy) only. The old code's justifying comment claimed the chain was "precisely what DumpCSV writes and coverage.py reads", which was simply false.
- **Near-vertical roll noise is ACCEPTED, decided 2026-09-17 — do not re-litigate.** In the outer elevation rows, roll is read from the `cos(elevation)` component of gravity across the tracked axis (0.035 g at 88°, so mostly sensor noise) and heading gains `tan(elevation)` (a 3° wobble smears three heading columns at 88°). Both are geometry, not filter/cal/wire-format defects. `reconstructRoll`'s degenerate guard is 1e-6 g and so never fires; it returns 0.0 = sector 0 = upright, meaning near-vertical roll is *credited*, not withheld. Gating it (no roll credit above ~84°) was considered and rejected: it would discard hard-won samples in the row that is already hardest to fill. The mitigation is technique — work the band **edge** (~65°, still in the top row) rather than the pole, which is ~12× steadier in heading and ~12× cleaner in roll. See [docs/dev-calibration-guide.md](docs/dev-calibration-guide.md)'s "aim for the edge of the band".
- **Still open** (see the gap-fill steering UX note): heading gain in the outer elevation bands is `tan(pitch)` — a 3° hand wobble moves reported heading 11° at pitch 75° and 31° at 85°, one to two whole 30° sectors — so cells at |pitch| > 60 are not steerable in heading no matter how fast the feedback is. Those bands are also only 13.4% of a level cell's solid angle while being drawn the same width. Fixing that means fewer heading sectors near the poles, which is a cross-system wire/bin-ordering change — read [calibration-grid-conventions.md](../dive-map/docs/architecture/calibration-grid-conventions.md) first.
- **Roll coverage (2026-08-26):** the elevation×heading grid is deliberately roll-invariant (that's what makes tilt compensation work), so a cell can read fully green while every sample came from the same roll about the tracked axis -- a real, previously invisible coverage gap, not a UI bug (root-caused from real hardware CSVs; a geometry simulation confirmed restricting collection to "upright only" leaves a permanent unreachable cap on the sensor's own local sphere). Each cell now also grades roll diversity across `MAG_CAL_ROLL_SECTORS` (4: upright/right-side/upside-down/left-side, reusing the accelerometer-cal vocabulary), upright weighted `MAG_CAL_UPRIGHT_ROLL_WEIGHT`x the others. `util/mag_cal_orient.h`'s `reconstructRoll`/`rollSector` are a verbatim port of `callib/coverage.py`'s `reconstruct_roll`/`_roll_sector`, same discipline and same `tools/orient_equivalence.py` cross-check as the pitch/heading math. `imu.cpp` accumulates a local `g_binRollCounts[60][4]` per session and applies per-roll-sector acceptance caps (`MAG_CAL_GAPFILL_TARGET_CAP_OTHER_ROLL` for the non-upright sectors); a roll sector the *server* already considers ok/over from a prior accepted upload (`cal_sync::loadRollTargets()`, from `GET /calibrations/targets`' optional `roll_grid`) counts as satisfied from session start too, so gap-fill doesn't re-ask for coverage a diver already has. `display.cpp`'s `showCalGrid` renders this as a **persistent** 4-triangle widget next to the orientation readout — not a mode swap with the main grid (explicitly rejected as confusing) — always reflecting whichever cell `current_bin` currently points at. See [docs/dev-calibration-guide.md](docs/dev-calibration-guide.md)'s "Why you sometimes have to hold the unit upside-down or on its side" and dive-map's [calibration-grid-conventions.md](../dive-map/docs/architecture/calibration-grid-conventions.md) for the full cross-system convention reference.

**Magnetometer Temperature Compensation** (see [docs/mag-temperature-compensation.md](docs/mag-temperature-compensation.md)):
- The LIS3MDL's zero-gauss offset drifts with die temperature and ST publish **no coefficient** for it (datasheet/AN4602 only claim sensitivity is compensated on-chip). Measured on this unit 2026-09-13/14: body-fixed (0.54, 0.42, 0.28) µT/°C raw frame, same at all four cardinals, heating = cooling. Unchecked it is up to ~2.2°/°C of heading, sector-dependent.
- **Corrected on the mag vector, never on heading**: the heading effect depends on the installed calibration's geometry; the µT offset does not. `imu::readMagRaw_SensorFrame()` reads the field, re-reads `TEMP_OUT` as its own 2-byte read every `MAG_TEMP_READ_INTERVAL_MS` (never fold it into the field burst — that returned a frozen garbage 55.88 °C), and subtracts `coeff × (T − ref_temp_c)` before the axis map and every calibration stage, so nav, logs, cal sample collection and gap-fill all see normalized counts.
- `/mag_temp.json`: `ref_temp_c` (21.0 — every cal to date was collected at 20–21 °C, so installing it needs no recal) + `coeff_uT_per_c` {x,y,z} in the **logical** frame. Absent/invalid → compensation off (`mag_temp::load()` validates; boot and Reload Cal Files both call it). Fit with `tools/mag_temp_fit.py`.
- `mag_temp_c` is logged at **every** level. Logs recorded with compensation on hold compensated mag columns. Never use `water_temp_c` (MS5837, on the stern of the nav tube) for mag thermal work -- and see [data-logging-guide.md](docs/data-logging-guide.md) before trusting it as a water temperature at all.
- Cold side (dive colder than cal) is **unmeasured** — all tests warmed from ~20 °C.

**Motor-On Heading Correction:**
- The Fourier heading cal (above) is collected with the motor off (bench procedure). A running motor adds a roughly constant magnetic bias to heading, independent of heading angle or motor speed.
- Run after Fourier cal: do a reciprocal-leg test on a known bearing with the motor running, or derive the offset automatically from a reciprocal-leg GPS run via dive-map's `track-processor/correct_track.py`.
- Stored as a single value in `/motor_cal.json`: `{ "heading_offset_deg": -3.0 }`. Positive = compass reads low (add to get true heading); negative = compass reads high (subtract from indicated).
- Loaded by `motor_cal::load()` at boot and on "Reload Cal Files" from the web page; applied on top of the Fourier-corrected heading (`headingDeg += heading_offset_deg`). Absent/invalid file → offset defaults to `0.0` (no correction).

To force recalibration, delete the corresponding JSON file from LittleFS. See [docs/dev-calibration-guide.md](docs/dev-calibration-guide.md).

**Shipped:** the cloud round trip described above (baseline/mounted/hdg all fit
server-side, with accept/reject on-device) replaced the old "export CSV → run the
Python tool on a laptop → upload result" workflow as the default path. See
[docs/cloud-calibration-plan.md](docs/cloud-calibration-plan.md) and divemap's
[heading-cal-cloud-plan.md](../dive-map/docs/architecture/heading-cal-cloud-plan.md)
and [calibration-session-merge-plan.md](../dive-map/docs/architecture/calibration-session-merge-plan.md)
for the implementation history. The manual laptop workflow still exists as the
offline fallback when the unit has no WiFi at cal time.

### NVS State Persistence

Runtime toggle states and estimated position are persisted to ESP32 NVS (Non-Volatile Storage) using the Arduino `Preferences` library. This is separate from LittleFS calibration data.

**What is persisted:**

| Variable | NVS namespace | Key | Saved when |
|----------|--------------|-----|-----------|
| GPS position enabled | `nav_state` | `gps_pos` | On toggle |
| GPS speed enabled | `nav_state` | `gps_spd` | On toggle |
| WiFi enabled | `nav_state` | `wifi` | On toggle |
| Dive mode | `nav_state` | `dive_mode` | On toggle |
| Log level (0=OFF/1=LOW/2=MID/3=HIGH) | `nav_state` | `log_lvl` (the pre-renumbering `log_level` key is read once, translated, then deleted) | On cycle |
| Estimated X position | `nav_state` | `pos_x` | Every `NVS_POS_SAVE_INTERVAL_MS` (30 s) |
| Estimated Y position | `nav_state` | `pos_y` | Every `NVS_POS_SAVE_INTERVAL_MS` (30 s) |
| Show ETA vs speed | `disp_state` | `show_eta` | On toggle |
| Imperial units | `disp_state` | `imperial` | On toggle |
| True heading | `disp_state` | `true_heading` | On toggle |
| Offer OTA test builds (`ota::setPrereleaseOptIn()`) | `ota` | `prerelease` | On the tern.local checkbox |

**On boot:** NVS state is loaded at the end of `setup()` in [nav_main.cpp](src/nav_main.cpp) (after WiFi/web server init). If NVS is empty (first boot), factory defaults are used. The restored position is applied via `nav::setPosition()`. Dive mode re-disables GPS and WiFi if it was active.

**API** ([src/util/nvs_state.h](src/util/nvs_state.h)):
```cpp
nvs_nav::State s = nvs_nav::load();   // load (returns defaults if uninitialized)
nvs_nav::save(s);                      // save full state (built from current globals via currentNavNvsState())
nvs_nav::savePosition(x_m, y_m);      // save only position fields (periodic)

nvs_disp::State d = nvs_disp::load(); // load display settings
nvs_disp::save(d);                     // save display settings
```

**Position save interval:** Configurable via `NVS_POS_SAVE_INTERVAL_MS` in [config.h](src/config.h) (default 30 s). Position is also included in any full `nvs_nav::save()` call triggered by a toggle, so it's always at least as fresh as the last toggle.

### Log rotation vs. a mid-dive brownout (2026-10-03)

`logging.cpp`'s `cleanupOldLogs()` prunes the oldest log once free space drops
below `FREE_SPACE_THRESHOLD` (32 KiB), and is careful never to delete the file
currently open for writing — `findOldestLog()` skips whatever `gLogPath` points
at. That guard is useless at the one moment it matters most: `cleanupOldLogs()`
runs inside `logging::init()`, which is called from `setup()` **before** the
saved log level is restored from NVS and the file reopened, so `gLogPath` is
still `""` (its static initial value) the whole time cleanup runs. A brownout
mid-dive — a loose power connector, say — reboots the unit, and the half-written
dive log is, for the one pass that decides its fate, indistinguishable from any
other stale file on disk. If free space happened to be under the floor at that
moment, it gets deleted, and the diver is left with only the back half of the
dive.

Fixed by adding a second, **persistent** guard: `boot_log::setActiveLogPath()`
mirrors `gLogPath` into NVS every time `logging.cpp` opens a file, and
`boot_log::clearActiveLogPath()` clears it on every deliberate close (OFF, a
level change, or `POWER_OFF`) — so it is non-empty in NVS only while a file is
genuinely open, surviving exactly the kind of reboot that empties `gLogPath`.
`findOldestLog()` now excludes `boot_log::protectedLogPath()` (read from NVS
once, early in `boot_log::recordBoot()`, before anything else this boot could
have overwritten it) alongside `gLogPath`. Once the post-reboot session reopens
its own file, the marker moves to that new path and the previous file goes back
to being an ordinary completed log, eligible for normal cleanup like any other.

`boot_log` also exists because there was no way to confirm *any* of this after
the fact: nothing recorded `esp_reset_reason()` anywhere, and the only place
`cleanupOldLogs()` ever announced a deletion was a `Serial.printf` nobody is
watching on a dive. It now keeps a small ring of recent boots (reset reason +
any files `cleanupOldLogs()` deleted that boot, each flagged if it was somehow
the protected path anyway) in NVS — a separate flash partition from LittleFS,
so it survives `uploadfs` — and serves it at `GET /api/boot-log` on `tern.local`
("Diagnostics" panel), per the "sealed unit, so diagnostics must be
network-readable" rule elsewhere in this file.

### I2C / Wire Usage

All sensor I2C operations use a shared global `TwoWire` reference (`gWire`). The LSM6DS33 supports two addresses (0x6A or 0x6B, depending on SA0 pin); code auto-detects in [imu.cpp:77](src/sensors/imu.cpp#L77).

I2C pins defined in [board_pins.h](src/board_pins.h): SDA=23, SCL=22.

### Status Enum Returns

Many functions return `imu::ImuStatus` (`Ok`, `NotInitialized`, `BusError`, `WhoAmIMismatch`). Always check return values; I2C errors fail silently otherwise. See [nav_main.cpp:75-79](src/nav_main.cpp#L75-L79) for error handling pattern.

### Mahony Filter Integration

See [nav_main.cpp](src/nav_main.cpp):

```cpp
MahonyState ahrs;
MahonyParams mahonyParams{ .kp = 1.0f, .ki = 0.002f, .useMag = true };
```

- **`kp`**: Proportional gain (0.5–2.0 range). Higher = faster correction from accel/mag, lower = smoother gyro-dominated response
- **`ki`**: Integral gain (0.0–0.01 range). Builds gyro bias estimate over time. Too high causes windup/oscillation
- **`useMag`**: Enable magnetometer fusion (set to `true` once mag is calibrated)

**CRITICAL:** All three sensor inputs must be in the **same right-handed NED body frame**. The mag reading requires Y-axis negation before passing to the filter — see "Magnetometer Coordinate Frame" section above. Update in main loop:

```cpp
imu::Vec3f magNED = { mag.x, -mag.y, mag.z };  // Fix mag to NED frame
mahonyUpdate(ahrs, mahonyParams, gyro, accel, magNED, dt);
```

## Menu System

The display device includes a hierarchical menu system ([src/menu/menu.h](src/menu/menu.h), [src/menu/menu.cpp](src/menu/menu.cpp)) for runtime configuration and actions.

### Button Mapping
- **BTN1 short press**: Open menu (when closed) or cycle to next item (when open)
- **BTN2 short press**: Select highlighted item (enter submenu, execute action, or go back). **With the menu closed in dive mode, BTN2 alone is Mark** (not when BTN1 is held or released in the same pass, so the two-button wake/reinit gestures can't drop one). A Mark from either path shows a 1.5 s `MARKED` banner, or a red `NOT LOGGING` one when the log level is OFF (nav only writes the `M` row while logging).
- **BTN1 + BTN2 held 2s**: Reset display device (sends `DisplayCmd::RESET`)
- **15-second idle timeout**: Menu auto-closes; reopening within `MENU_RESUME_WINDOW_MS` (2 min) resumes at the same item rather than at the root, which is what keeps a short timeout from costing the diver their place

### Menu Structure
```
MENU (root)                 [s] = surfaceOnly: hidden in dive mode
├── Select WP
├── Arrive WP
├── Mark
├── Current
├── Log:     OFF/LOW/MID/HI (toggle, stays open)
├── Display: Spd/ETA, Units, Heading
├── Setup:   GPS [s], WiFi [s], Water [s], Op Mode, Link acct [s]
├── Cal [s]: Baseline (1), Fill gaps (1a), Mounted (2), Heading (3), Speed cal
├── OFF [s]  — power off nav device (two presses; see below)
└── Close    — leaves the menu
```

The at-depth actions are flat on the root (flattened 2026-10-29, when the Nav >
Datum submenu was removed unused) so each costs one fewer press. Visibility is
per item (`MenuItem::surfaceOnly`, driven by `FLAG2_DIVE_MODE`): hidden items are
skipped by `next()`, entering a submenu lands on its first visible item, and if
dive mode flips with the menu open `ensureVisible()` bumps the diver to the root
(if their submenu vanished) or to the next visible item. A resume point inside a
now-hidden submenu is dropped. **Setup must stay visible at depth for Op Mode** —
a board without a depth sensor, or one forced to DIVE on the bench, otherwise has
no way back to SURF. Hiding WiFi replaced the old red "WiFi unavailable / DIVE
MODE" refusal; `executeAction()` keeps a silent backstop.

Each submenu ends in a ".." back item; the root ends in "Close". Both
carry `Action::BACK` — do not go back to identifying them by label, the old
`strcmp(label, "..")` test is precisely why the root could not have its own
exit. Toggle items (GPS, Units, Op Mode, etc.) show current state inline
and stay open after toggle.

**`Log` starts logging on a delay and stops it immediately.** The cycle
is OFF → LOW → MID → HIGH → OFF, so every level is reachable only by passing through
another, and opening on the keypress left a stub file every time a diver went
past a level en route to the one they wanted. Now a LOW/MID/HIGH selection only
arms: the label and the NavPacket log-level flags change at once, but the file
opens `LOG_COMMIT_DELAY_MS` (5 s) later via `logging::tick()` in the nav loop.
**OFF is applied on the spot** by `cycleLevel()` itself — it opens nothing, and
closing promptly is what makes the file visible to the auto-upload. So a
LOW → HIGH → OFF sweep ends with the LOW file closed and intact and no HIGH file
at all. `getLevel()` is the selection, `getActiveLevel()` is the open file's
schema — anything deciding what to *write* must use the latter.

### Menu Safety Invariants (do not regress these)

Three defects here cost a real dive in August 2026: the diver could not find
`Config > Log` underwater (Log is now on the root) and shut the unit down by hand to stop logging, and
separately powered it off while trying to select `Display`. The fixes are
load-bearing, not cosmetic.

1. **`OFF` is never index 0, and never adjacent-by-wraparound to a real action.**
   It used to be root item 0, which made it both the item the menu opened on and
   the item `Display` wrapped onto. It now sits second-to-last with the no-op
   `Close` behind it, so overshooting the end of the list is harmless.
2. **`POWER_OFF` takes two presses.** The first BTN2 arms it (`gPowerOffArmed`,
   item repaints as `OFF:SURE?`), the second fires. `next()`, `close()` and
   `open()` all disarm.
3. **BTN2 cannot act on a menu that BTN1 opened in the same pass.**
   `handleButtons()` snapshots `menu::isOpen()` before running the BTN1 branch.
   Without that snapshot, a two-button tap — the same gesture that wakes the
   unit — released both buttons inside one 50 ms debounce window and ran
   open-then-select back to back, firing root item 0 sight-unseen.
4. **A modal screen that claims a button pass must claim both buttons.**
   `handleModalButtons()` returns true when a full-screen mode owned the pass and
   `handleButtons()` then calls `consumePendingReleases()`. Modals only ever
   handle the one button they care about; the other one's release used to sit
   with `fired == false` and fire into the menu the instant the modal exited.
   Every cal screen claims both, through one block for all collecting screens
   and `calKeys()`. Mounted collection didn't until 2026-11: its presses opened
   and selected in a menu its own screen kept hidden.
5. **Nothing land-only is reachable in dive mode.** Cal, OFF and the surface
   Setup toggles are `surfaceOnly`. Add new items with that flag set unless a
   diver genuinely needs them underwater — the dive-mode list is meant to stay
   short.

**Speed cal** uses a multi-phase UI that takes over the display outside the menu system:
1. Menu closes → display enters distance-selection mode (`SpeedCalPhase::DIST_SELECT` in display_main.cpp)
2. BTN1 cycles distance (150–500 ft in 50 ft steps); BTN2 confirms and sends `START_SPEED_CAL` to nav device
3. Nav device state machine: WAITING (cal_mode=2) → RUNNING (cal_mode=3) → RESULT (cal_mode=4)
4. Display advances phase by watching cal_mode in incoming NavPackets (forward-only to avoid stale-packet race)
5. RESULT screen: BTN1 cycles RESET+ACCEPT / ACCEPT / REJECT; BTN2 sends the chosen `DisplayCmd`

**Op Mode (Dive/Surface):** Toggles operational mode. Surface mode (default at boot) keeps GPS and WiFi active. Dive mode disables both GPS processing and WiFi radio — suitable for underwater use where neither is available. Toggling back to surface re-initializes WiFi and GPS.

**`Setup > WiFi` actually switches the radio, and can't be turned on in dive mode.**
Until 2026-09-16 `DisplayCmd::TOGGLE_WIFI` only flipped `gWifiEnabled` — the menu and
status bar reported a radio state that was not real, and the change took effect one
reboot later via the NVS restore in `setup()`. Any bench measurement that toggled WiFi
from the menu before that date measured nothing; don't trust those logs. Now:
- **On** calls `wifi::init()` + `web::init()`, which **blocks the nav loop** — ~5 s
  measured on a good network, up to ~28 s worst case (scan plus `MAX_BOOT_ATTEMPTS` ×
  `CONNECT_TIMEOUT_MS` in [wifi_manager.cpp](src/net/wifi_manager.cpp)). Heading freezes
  and dead reckoning gets a hole for the duration. Accepted deliberately, and it is the
  same tradeoff `setDiveMode()` already makes on a surface transition.
- The display shows `WiFi CONNECTING` in the menu row meanwhile, and
  `menu::isWifiConnecting()` joins the `linkAlive` overrides in display_main so the
  5 s `NAV_TIMEOUT_MS` "NO LINK" screen does not fire during a legitimate connect —
  same pattern as the cloud-cal overrides next to it.
- **In dive mode the WiFi item is hidden** (`surfaceOnly`; until 2026-10-29 it was
  shown and refused with a red `WiFi unavailable / DIVE MODE`). The radio cannot reach
  anything underwater, so the only thing an attempt buys is a blocked nav loop.
  `executeAction()` and nav_main both keep a backstop check. The way to get WiFi back is
  `Setup > Op Mode` → surface (or the depth trigger reverting).

A blocking call reachable from a button press is a deliberate exception to
"heading must never be blocked", not a pattern to copy. If you add another one, give it
the same two things: a display-side indication, and a `linkAlive` override.

### Display Layout When Menu Is Open (320×240 TFT)
- **y=0–23**: Status bar (unchanged, live-updating)
- **y=24–119**: Nav data (2×2 grid: BRG/RNG/HDG/SPD, live-updating)
- **y=120–239**: Menu area (separator line, title, up to visible items with scroll)

### Menu Definition
The menu structure is defined in `buildMenu()` in [src/menu/menu.cpp](src/menu/menu.cpp) and nowhere else. Changing it means a firmware update, which OTA delivers. Do not reintroduce a filesystem override: see the LittleFS section above for what that cost.

### Adding New Menu Actions
1. Add a new `menu::Action` enum value in [src/menu/menu.h](src/menu/menu.h)
2. Add a corresponding `DisplayCmd` value in [lib/dpvlink/dpvlink.h](lib/dpvlink/dpvlink.h) (for nav-device actions)
3. Wire the action in `executeAction()` in [src/menu/menu.cpp](src/menu/menu.cpp)
4. Handle the command in `handleDisplayCmd()` in [src/nav_main.cpp](src/nav_main.cpp)
5. Add the item to `buildMenu()` in [src/menu/menu.cpp](src/menu/menu.cpp) with `addItem()` (max `MAX_ITEMS` = 10 including the back item; the root is at 10), deciding `surfaceOnly`

**Next free values:** `menu::Action` 29, `DisplayCmd` 48, `cal_mode` 10. Action 26-28 and
DisplayCmd 44-46 are retired (the removed Datum feature) — don't reuse them. `cal_mode` is the
one that bites — 0 quick mag cal, 1 full mag cal, 2/3/4 speed cal, 5 baseline, 6 mounted,
7 gap-fill, 8/9 current hold. It is easy to read the code and conclude 7 is free; it is not.

A menu action that runs a timed routine should copy `Cal > Speed cal` end to end: the
**nav** device owns the clock and the sampling, the display runs the pre-roll countdown and
advances its own phase forward-only by watching `cal_mode`. `Nav > Current` is the smaller
worked example of the same shape.

## Display Rendering Architecture (ST7789 Direct Writes)

The display driver uses a 320×240 ST7789 TFT with direct hardware writes via the Adafruit ST7789 library. There is no offscreen framebuffer; drawing calls go directly to the display.

**Rendering approach:** Incremental updates at ~10 Hz — only changed values are erased and redrawn to avoid flicker. The cal screens share one frame whose header, work area, status line and keys each cache what they last drew (see "The calibration frame" in `display.cpp`); the work area is claimed by a signature of its static content, so switching between cal screens repaints only that band. Other full-screen modes (speed cal phases, cloud link) redraw the full screen on each state transition.

**Key display functions** ([src/drivers/display.cpp](src/drivers/display.cpp)):
- `showNav(NavPacket)` — navigation screen: status bar + 2×2 grid (BRG/RNG/HDG/SPD), incremental updates
- `showDebug(DebugPacket)` — debug screen: raw sensor values (mag/accel/gyro XYZ, heading, pitch/roll)
- `showBaselineRoughScan(pkt, finishing)` / `showCalGrid(pkt, finishing)` / `showMountedCal(pkt, finishing)` — the bin cals' collecting screens: baseline's bars, the 5×12 grid (baseline after lock, and gap-fill), mounted's grid, attitude indicator, motion and hold bars
- `showHdgFourierCalPrompt(...)` / `showHdgFourierCalAck(...)` — heading cal: TARGET and INDICATED HDG, the level gate, and the MARKED beat
- `showCloudCalWaiting` / `showCloudCalResult` / `showCloudCalOffline` / `showCloudCalFailed` / `showGapFillUploaded` / `showCalInstalled` / `showCalDiscarded` — the shared closing screens, all in the cal frame

## Critical Conventions

### Magnetometer Coordinate Frame (IMPORTANT — Read Before Touching Axis Maps or Mahony)

The LSM6DS33 (accel/gyro) and LIS3MDL (magnetometer) have **different physical Y-axis directions** on this board. The axis maps in [nav_main.cpp](src/nav_main.cpp) correct for this:

```cpp
imu::AxisMap accelGyroMap{ .x_axis = +1, .y_axis = +2, .z_axis = +3 };  // NED reference
imu::AxisMap magMap{ .x_axis = +1, .y_axis = -2, .z_axis = +3 };        // LIS3MDL Y flipped
```

**The subtle trap:** After axis mapping + calibration, the mag output is in a **left-handed** frame for Y (positive Y = Left, not Right). This is why `atan2(mag_y, mag_x)` directly gives correct heading in `debug_axes` and diagnostics — the standard NED formula `atan2(-mag_y, mag_x)` is NOT needed because mag Y is already sign-flipped.

**But the Mahony AHRS filter requires all sensors in the same right-handed NED frame.** If mag and accel Y axes disagree, the filter's cross-product correction drives heading to `360° - true_heading` instead of `true_heading`, and rotation sense reverses. This manifests as a **stable but wrong heading** (not drift) with a consistent offset that varies by orientation.

**The fix** (in `nav_main.cpp` loop): mag.y is negated before passing to `mahonyUpdate()`:

```cpp
imu::Vec3f magNED = { mag.x, -mag.y, mag.z };
mahonyUpdate(ahrs, mahonyParams, gyro, accel, magNED, dt);
```

**Rules to prevent re-breaking this:**
1. **Never change `magMap` without also updating the `magNED` negation** — they are a matched pair
2. **Never pass `mag` directly to `mahonyUpdate()`** — always use `magNED`
3. **If you change the axis map, all mag calibration data must be re-collected** — the soft-iron matrix is frame-dependent
4. **Diagnostics and `debug_axes` use `mag` (not `magNED`)** — they use `atan2(my, mx)`, which works in the left-handed frame **at level**. That qualifier matters: see rule 6.
5. **The LIS3MDL BDU (Block Data Update) must be enabled** (CTRL_REG5 = 0x40) or mag readings will byte-tear and fluctuate wildly
6. **Anything that applies an accel-derived rotation to the mag vector must un-mirror mag Y first.** `atan2(my, mx)` being correct at level does *not* generalize — the mirror only cancels when no rotation is applied. `mag_cal_orient.cpp` / `callib/coverage.py` un-mirror internally and pair it with `atan2(-yh, xh)`; callers still pass the mirrored vector. This was gotten wrong from 2026-07-26 to 2026-08-26 and cost up to 180° of heading and 90° of elevation at any real tilt, while every test passed — because `axis_test` sampled only level headings, the nav logs hold ≤±5° of tilt, and the synthetic cross-checks built their samples from the same assumption. **A level-only measurement certifies nothing about this.**
7. **Validate orientation changes against `tools/fixtures/`** via `tools/frame_fixture_check.py` — 13 poses captured from real hardware at known attitudes, the only test here whose ground truth is not the code. Re-capture with the `axis_test` serial command.

### Struct-Based Configuration
All configuration uses struct initialization with named fields (not function params). Keeps init calls readable and decouples config from init logic.

### Raw vs. Converted Data
- `readAccelRaw()` / `readGyroRaw()` / `readMagRaw()` → `Vec3i16` (raw sensor counts)
- `readAccel_g()` / `readGyro_rad_s()` / `readMag_uT()` → `Vec3f` (physical units)
- `readAccel_g_raw_cal()` / `readGyro_rad_s_raw_cal()` / `readMag_raw_cal()` → Returns both raw and calibrated values

When adding new sensor reads, follow this pattern.

### Quaternion Gimbal Lock
Euler angle extraction can experience gimbal lock at pitch = ±90°. The quaternion representation in `MahonyState.q` is singularity-free.

## Common Development Workflows

### Adding a New Sensor Driver
1. Create header in `src/drivers/` with init + read functions
2. Add sensor address/register constants at top of .cpp
3. Use `gWire` (shared TwoWire) for I2C; return `ImuStatus`
4. Call init in `imu::init()` or separately in `nav_main.cpp` setup
5. Read raw data in loop, apply calibration before passing to AHRS

### Tweaking IMU Configuration
Modify `ImuConfig` or `AxisMap` in [nav_main.cpp](src/nav_main.cpp) before `imu::init()` call. Axis mapping is critical for heading accuracy. Test by rotating device and verifying heading changes match physical rotation direction.

### Debugging Sensor Communication
- Check WHO_AM_I register (LSM6DS33 = 0x69, LIS3MDL = 0x3D)
- Verify I2C address and pins in [board_pins.h](src/board_pins.h)
- Use `Serial.print()` to log raw reads and confirm data flow
- See [docs/dev-calibration-guide.md](docs/dev-calibration-guide.md) for sensor setup details

### Modifying Calibration Parameters
Calibration timing is configured at the call sites in [nav_main.cpp](src/nav_main.cpp):
- **Boot mag cal (brand-new device)**: if none of mag_base.json/mag_mount.json/mag_cal.json exist, mag runs with an identity (no-op) calibration and `BOOT_MAG_CAL_OK` stays unset — no automatic sweep. The diver runs CAL > Baseline (1) (+ Mounted (2)) from the menu when ready. (`imu::calibrateMagnetometer()` still exists but is no longer called at boot.)
- **Gyro cal (boot)**: `imu::calibrateGyroscope(gyroCal, 10000)` — 10 sec at rest
- **Accel cal (boot)**: `imu::calibrateAccelerometer(accelCal, 2500)` — 2.5 sec per orientation (15 sec total)
- **Baseline**: bars until the in-session bootstrap locks, then the grid; ends when the diver presses BTN2 (no fixed time). Lock gate and ceiling: `MAG_CAL_BOOT_*` and `MAG_CAL_EXPECTED_FIELD_UT` in [config.h](src/config.h)
- **Mounted dwell cal**: runs until all 36 cells are filled or the diver presses FINISH (no fixed time); the per-dwell limits are `MAG_CAL_DWELL_*` in [config.h](src/config.h)

To force recalibration, delete the JSON files from LittleFS and reboot. Preferred workflow: CAL > Baseline (1) (off DPV) → cloud-fit + accept on-device (WiFi) or offline fit + upload `mag_base.json` (no WiFi); optionally CAL > Fill gaps (1a); then CAL > Mounted (2) (on DPV), same either/or; then CAL > Heading (3).

## Key Files Reference

- [src/nav_main.cpp](src/nav_main.cpp) — Nav device entry point: sensor init, AHRS, GPS, flow, position estimation, serial link
- [src/display_main.cpp](src/display_main.cpp) — Display device entry point: TFT rendering, buttons, menu integration, serial link receive
- [src/menu/menu.h](src/menu/menu.h) — Menu system API: data structures, state machine, display settings
- [src/menu/menu.cpp](src/menu/menu.cpp) — Menu implementation: menu definition, rendering, navigation, action dispatch
- [src/nav/nav_model.h](src/nav/nav_model.h) — Position estimation API (dead reckoning + GPS truth + home waypoint)
- [src/nav/nav_model.cpp](src/nav/nav_model.cpp) — Position estimation implementation (flat-earth local XY)
- [src/sensors/imu.cpp](src/sensors/imu.cpp) — Unified IMU driver (LSM6DS33 + LIS3MDL), I2C read/write, calibration routines
- [src/sensors/imu.h](src/sensors/imu.h) — Public IMU API (ImuConfig, ImuStatus, read functions)
- [src/drivers/gps.cpp](src/drivers/gps.cpp) — GPS driver (Adafruit Ultimate GPS, NMEA parsing)
- [src/drivers/flow_sensor.cpp](src/drivers/flow_sensor.cpp) — Flow sensor driver (speed from hall-effect pulses)
- [src/drivers/display.cpp](src/drivers/display.cpp) — TFT display driver (ST7789 320×240; nav mode: status bar + 2×2 grid; debug mode: sensor data; hdg cal prompts + summary)
- [src/math/mahony.h](src/math/mahony.h) — AHRS filter (quaternion update from gyro/accel/mag)
- [src/math/orientation.h](src/math/orientation.h) — Quaternion ↔ Euler conversions, heading calculation
- [src/types/types.h](src/types/types.h) — Core data types (Vec3i16, Vec3f, Calib3, MagCalib, ImuConfig, AxisMap)
- [src/config.h](src/config.h) — Configuration constants (flow sensor, GPS, position baseline, display mode/units, debug packet)
- [lib/dpvlink/dpvlink.h](lib/dpvlink/dpvlink.h) — Inter-device packet format (NavPacket, DebugPacket, CalProgressPacket, CalOrientPacket, DisplayCmd, PacketType discriminator)
- [src/sensors/calib.h](src/sensors/calib.h) — Calibration application functions
- [src/util/storage.h](src/util/storage.h) — Calibration save/load (JSON to LittleFS)
- [src/util/nvs_state.h](src/util/nvs_state.h) — Runtime state persistence (ESP32 NVS): `nvs_nav::` (toggle states, position) and `nvs_disp::` (display settings)
- [src/util/hdg_cal.h](src/util/hdg_cal.h) — Fourier heading calibration: `load()` (reads `/hdg_fourier.json`), `apply(headingDeg, cal)` (evaluates Fourier series)
- [src/util/logging.h](src/util/logging.h) — Data logging system (CSV-like format)
- [src/util/speed_cal.h](src/util/speed_cal.h) — Speed cal k-factor history: `load()`, `save()`, `addMeasurement()`, `averageK()`, `reset()`
- [src/util/motor_cal.h](src/util/motor_cal.h) — Motor-on heading offset: `load()` (reads `/motor_cal.json`, single `heading_offset_deg` field)
- [src/util/mag_temp.h](src/util/mag_temp.h) — Magnetometer thermal compensation coefficients: `load()` (reads and validates `/mag_temp.json`); applied by `imu::setMagTempCompensation()`
- [docs/mag-temperature-compensation.md](docs/mag-temperature-compensation.md) — Mag thermal drift: datasheet findings, 2026-09-14 measurement, file format, heading guideline, open items
## Documentation Layout (reorganized 2026-11-09)

[docs/README.md](docs/README.md) is the index, and it also defines the callout
conventions (⚠ Safety / ⛔ Stop / ✅ Checkpoint / 💡 Note / 🔁 Variant / 📝 TBD) used
across the guides. The human-facing docs are four volumes, read in order:

- [docs/overview.md](docs/overview.md) — **Vol 0.** What the system is, how DR works, the honest accuracy number, the four modules and why it's split that way, the design goals. Written for a stranger orienting themselves.
- [docs/manufacturing-guide.md](docs/manufacturing-guide.md) — **Vol 1, draft.** Variant choices, BOM, PCB fab, 3D printing, milling, potting the flow meter.
- [docs/assembly-guide.md](docs/assembly-guide.md) — **Vol 2, draft.** Soldering, wiring, mechanical assembly, leak testing, firmware, first boot, build troubleshooting, maintenance.
- [docs/user-guide.md](docs/user-guide.md) — **Vol 3.** First-time setup (first boot / WiFi / cloud pairing), the dive routine, menus, screens, settings, troubleshooting.
- [docs/user-calibration-guide.md](docs/user-calibration-guide.md) — **Vol 3a.** The diver-facing calibration walkthrough, split out of Vol 3 on 2026-11-09: why each step exists, the order and what invalidates what, the per-step procedure and screens, what a good result looks like.

Vols 1 and 2 were split out of the old `docs/assembly-guide-outline.md` (deleted).
Prose the author had written *inside* the `[[ ]]` skeleton brackets was lifted into
body text; genuinely unwritten sections became **📝 TBD** callouts that state what's
missing. **Don't silently drop a TBD block** — it's the visible gap list, and
`docs/README.md`'s author-notes comment holds the photo shot list keyed to them.

Section numbers run continuously across Vols 1 and 2 (§1–9 manufacturing, §8–14
assembly), so a cross-reference like "§9.1" means the same thing in both.

Engineering reference, cited by path from source comments in this repo and in
dive-map — **do not move these files**:

- [docs/dev-calibration-guide.md](docs/dev-calibration-guide.md) — **Engineering** calibration reference: file formats, boot sequence, gate constants, fitting tools, serial diagnostics, the k derivation, decision records
- [docs/ahrs-orientation.md](docs/ahrs-orientation.md) — AHRS Mahony filter, Euler angles, heading
- [docs/data-logging-guide.md](docs/data-logging-guide.md) — Data logging system (CSV to LittleFS)
- [docs/backlog.md](docs/backlog.md) — Everything outstanding, ordered by what bites a diver, plus settled decisions
- `docs/*-plan.md` — design plans; historical records of a decision, not current docs
