# Flowmeter K-Factor Ratio Test Firmware

## Purpose

Bench-test firmware for transferring the DPV-Nav speed calibration from the old flowmeter to a new one. Both meters are plumbed **in series** on a throttled sink hose, so the same water passes through both. The firmware counts pulses from both meters at the same time and reports the ratio `new / old` across the flow range.

This is a throwaway test tool. Keep it minimal and keep it separate from the DPV-Nav firmware.

**Built:** [`tools/flow_ratio/`](../tools/flow_ratio/). From that directory, `pio run -t upload`, then `pio device monitor`.

**What it's for:** a starting k for the new meter that's in the right order of magnitude, ahead of a proper in-water cal dive. It is not a substitute for that dive. The series rig gives both meters the same litres per minute, but in the tube ram pressure drives the flow, and the 1/2" meter's higher resistance probably passes less water at the same scooter speed.

## Hardware

- **MCU:** Adafruit ESP32 Feather, V1 (HUZZAH32, the default build) or V2 (`pio run -e feather_v2`), powered from USB for the whole test. The alive-blink is the red LED (GPIO13) on the V1 and the NeoPixel on the V2.
- **Old meter:** 3/4", hall-effect turbine, rated 5–25 V.
  - Power: Feather **USB** pin (5 V).
  - Signal: to `PIN_OLD` (placeholder, I'll assign). It's open-collector with no internal pull-up, so no divider is needed. Use an external ~5k pull-up to 3.3 V, the value that works on the prototype. At 5 V supply its off-state high is a clean 3.3 V.
- **New meter:** 1/2", hall-effect turbine, rated 3–12 V.
  - Power: Feather **3V3** pin, which is at the bottom of its rating.
  - Signal: directly to `PIN_NEW` (placeholder, I'll assign). Output type unknown until it arrives: scope it first. If its high is unusably low at 3.3 V, stay with a 5 V meter.
- Common ground for everything.
- **Pins:** not GPIO 34–39, which are input-only with no internal pulls (the build refuses them), and not a strapping pin (0, 2, 12, 15). On the V1 also avoid GPIO13 (red LED). GPIO 32 and 33 (the defaults) exist on both boards.

## Plumbing

Faucet → old meter → new meter → valve → outlet into the sink drain. The valve sits downstream of both meters so they run full of water. Not yet known whether the sink reaches the top of the range: cruise is about 24 Hz on the old meter, and the 0.10 m/s DR gate is about 2.7 Hz.

## Requirements

1. **Count pulses in hardware** using the ESP32 PCNT peripheral, one unit per meter, counting rising edges only.
   - **No filtering of any kind:** no PCNT glitch filter, no low-speed or high-speed gate. Every edge counts. If a meter generates junk, the junk shows in the data.
   - Periodically accumulate the hardware count into 64-bit totals, so long runs don't wrap.
2. **Input pull-ups** configurable per pin with a compile-time constant (`USE_PULLUP_OLD`, `USE_PULLUP_NEW`), defaulting to internal pull-up enabled. The internal pull-up (~45k) is not enough by itself for the old meter. Fit the external 5k as well.
3. **Report over USB serial** at 115200 baud, as CSV, once per `REPORT_INTERVAL_MS` (default 1000).
   - Print a header line at boot:
     `t_ms,old_win,new_win,old_hz,new_hz,ratio_win,old_cum,new_cum,ratio_cum`
   - `*_win`: counts in the last reporting window.
   - `*_hz`: window counts divided by the actual window duration, from measured millis, not the nominal interval.
   - `*_cum`: counts since the last zero.
   - `ratio_*` = new / old. Print `nan` if the old count is 0, never divide by zero.
4. **Serial commands**, one character, no Enter key required:
   - `z`: zero the cumulative counters and cumulative timer, and print a line `# zeroed at t_ms=<t>`.
   - `p`: pause/resume periodic output, so a summary can be copied cleanly.
   - `s`: print a one-line summary of the current cumulative run:
     `# SUMMARY dur_s=<>,old_cum=<>,new_cum=<>,old_hz_avg=<>,new_hz_avg=<>,ratio=<>`
5. Nothing else. No WiFi, no BLE, no storage, no display. Optionally blink the onboard NeoPixel briefly each report so I can see it's alive.

## Test procedure the firmware supports

1. Set a steady flow with the downstream valve and let it settle for a few seconds.
2. Send `z`.
3. Wait 30–60 s or more. Longer gives more pulses and better ratio resolution.
4. Send `s` and record the summary line.
5. Change the flow and repeat. Cover the full range, with extra points at low flow, where the 1/2" meter is most likely to go nonlinear or stall.

The result is a curve of `ratio` vs `old_hz_avg`.

## Using the result

The speed cal is a single scalar k (`speed_cal.json`), not a curve indexed by frequency. For now, assume the meters are linear and take one ratio, read near cruise (~24 Hz on the old meter):

`k_new ≈ k_old × ratio`

k is in Hz per L/min, so a meter that pulses more per litre gets a proportionally larger k. Install it with a **speed-cal history reset**, so it isn't averaged against the old meter's entries. The old k is known to be off, but consistently, and it's the only in-water value there is to transfer from. The cal dive replaces it.

The rest of the curve is still worth keeping: it is the meter's non-linearity, and it decides whether a frequency-dependent k is worth building (see the backlog, Tier 4).

**Before diving the new meter:** check its cruise frequency against the nav firmware's `FLOW_MIN_EDGE_GAP_US` (2 ms). That filter restarts its timer on every edge, so above 500 Hz the meter reads zero. The 2 ms value was sized on the old meter's ~27 Hz per m/s.

## Results (2026-12-02)

Water, series rig, Feather V1. Old meter on GPIO33, new on GPIO32, both with external pull-ups to 3.3 V. Old meter powered from USB (5 V), new from 3V3.

| old Hz | new Hz | ratio (new/old) | old counts | run |
|---|---|---|---|---|
| 14.4 | 12.6 | 0.874 | 650 | 45 s |
| 29.1 | 25.2 | 0.868 | 1623 | 56 s |
| 49.9 | 39.9 | 0.798 | 2104 | 42 s |

- **The ratio is flat at ~0.87 over 14–29 Hz.** The two points differ by less than the ±1% the running ratio wanders within a run. Cruise (~24 Hz) sits between them, so **k_new ≈ k_old × 0.87**.
- At 50 Hz the ratio drops ~8%, but that's ~1.85 m/s, above anything the scooter does.
- **Below 14 Hz is unmeasured.** A faucet won't hold a steady low flow. The 3 Hz end, near the 0.10 m/s DR gate and where a stall would show, is still open.
- A ratio says the two meters differ, not which one is non-linear. A bucket test (timed litre) would separate them.
- Air blow tests don't transfer: one gave ~1.14. Use water only.
- Setup lessons: a loose signal wire produced kHz junk on one channel, and the old meter's high only reaches ~2.8 V on a 4.7k pull-up (the same ~100 µA leak seen on 11-30; check its supply is a full 5 V). The `d` key and pulling one signal wire to see which column drops to 0 were how these were found.

## Language / build

Arduino-ESP32 (C++) under PlatformIO, in [`tools/flow_ratio/`](../tools/flow_ratio/). The installed platform (espressif32 7.0.1) ships Arduino core 2.0.17, which has the legacy `driver/pcnt.h`. Core 3.x's `driver/pulse_cnt.h` isn't available there. All pins and tunables are `constexpr` at the top of `src/main.cpp`.
