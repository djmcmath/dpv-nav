// Flowmeter K-factor ratio bench test.
//
// Two meters plumbed in series, one PCNT unit each, rising edges only, no
// glitch filter: every edge counts, and junk shows up as junk. Prints a CSV
// row every REPORT_INTERVAL_MS. Spec and procedure:
// docs/flowmeter-ratio-firmware.md.
//
// Serial commands (single key, no Enter): z = zero, p = pause/resume, s = summary,
// d = diagnostic (pin levels, and a 1 s software edge count beside the PCNT count).

#include <Arduino.h>
#include <driver/pcnt.h>
#include <driver/gpio.h>

// --- Pins and tunables -------------------------------------------------------

// PLACEHOLDERS: assign to the pins actually wired. Never GPIO 34-39 (input-only,
// no internal pulls, so USE_PULLUP_* would silently do nothing), never a
// strapping pin (0, 2, 12, 15) with a pull-up on it, and on the V1 not GPIO13
// (the red LED hangs off it).
constexpr int PIN_OLD = 33;  // 3/4" meter, 5-25 V, open collector
constexpr int PIN_NEW = 32;  // 1/2" meter, 3-12 V

// Internal pull-up (~45k) per input. The old meter needs an external ~5k to 3.3 V
// (the internal one alone is weaker than the 10k that already failed); with an
// external pull-up fitted, leaving the internal one on as well does no harm.
constexpr bool USE_PULLUP_OLD = true;
constexpr bool USE_PULLUP_NEW = true;

constexpr uint32_t REPORT_INTERVAL_MS = 1000;
constexpr bool     BLINK_ON_REPORT    = true;
constexpr uint32_t BLINK_MS           = 30;

constexpr pcnt_unit_t UNIT_OLD = PCNT_UNIT_0;
constexpr pcnt_unit_t UNIT_NEW = PCNT_UNIT_1;

// The hardware counter resets to 0 on reaching this, so reads repeat with period
// H_LIM. Polling every loop pass keeps far under H_LIM edges between reads.
constexpr int16_t H_LIM = 32767;

static_assert(PIN_OLD < 34 && PIN_NEW < 34, "GPIO 34-39 have no internal pull-ups");

// --- Counting ----------------------------------------------------------------

struct Meter {
  pcnt_unit_t unit;
  int16_t  lastRaw;
  uint64_t total;  // since boot, never reset
};

static Meter gOld{UNIT_OLD, 0, 0};
static Meter gNew{UNIT_NEW, 0, 0};

// A failed PCNT call otherwise just leaves the counter reading 0.
static void check(esp_err_t err, const char* what, int pin) {
  if (err != ESP_OK)
    Serial.printf("# ERROR %s on GPIO%d: %s\n", what, pin, esp_err_to_name(err));
}

static void setupUnit(pcnt_unit_t unit, int pin, bool pullup) {
  pcnt_config_t cfg = {};
  cfg.pulse_gpio_num = pin;
  cfg.ctrl_gpio_num  = PCNT_PIN_NOT_USED;
  cfg.channel        = PCNT_CHANNEL_0;
  cfg.unit           = unit;
  cfg.pos_mode       = PCNT_COUNT_INC;  // rising edges
  cfg.neg_mode       = PCNT_COUNT_DIS;  // falling edges ignored
  cfg.lctrl_mode     = PCNT_MODE_KEEP;
  cfg.hctrl_mode     = PCNT_MODE_KEEP;
  cfg.counter_h_lim  = H_LIM;
  cfg.counter_l_lim  = -1;
  check(pcnt_unit_config(&cfg), "pcnt_unit_config", pin);

  // pcnt_unit_config() turns the pull-up on by itself; set what we asked for.
  check(gpio_set_pull_mode((gpio_num_t)pin, pullup ? GPIO_PULLUP_ONLY : GPIO_FLOATING),
        "gpio_set_pull_mode", pin);

  check(pcnt_filter_disable(unit), "pcnt_filter_disable", pin);
  check(pcnt_event_enable(unit, PCNT_EVT_H_LIM), "pcnt_event_enable", pin);  // no ISR: just the reset at H_LIM
  check(pcnt_counter_pause(unit), "pcnt_counter_pause", pin);
  check(pcnt_counter_clear(unit), "pcnt_counter_clear", pin);
  check(pcnt_counter_resume(unit), "pcnt_counter_resume", pin);
}

// Fold the hardware count into the 64-bit total. Lossless: the counter is never
// cleared, only read, and the delta is taken modulo the reset period.
static void poll(Meter& m) {
  int16_t raw = 0;
  pcnt_get_counter_value(m.unit, &raw);
  int32_t delta = (int32_t)raw - m.lastRaw;
  if (delta < 0) delta += H_LIM;
  m.total  += (uint32_t)delta;
  m.lastRaw = raw;
}

// --- Reporting ---------------------------------------------------------------

static uint64_t gOldAtZero = 0, gNewAtZero = 0;
static uint32_t gZeroMs = 0;
static uint64_t gOldAtWin = 0, gNewAtWin = 0;
static uint32_t gWinMs = 0;
static bool     gPaused = false;
static uint32_t gBlinkOffMs = 0;
static bool     gBlinkOn = false;

static void printRatio(uint64_t num, uint64_t den) {
  if (den == 0) Serial.print("nan");
  else Serial.printf("%.5f", (double)num / (double)den);
}

static void printHz(uint64_t count, uint32_t ms) {
  if (ms == 0) Serial.print("nan");
  else Serial.printf("%.3f", count * 1000.0 / ms);
}

static void report(uint32_t now) {
  uint64_t oldWin = gOld.total - gOldAtWin;
  uint64_t newWin = gNew.total - gNewAtWin;
  uint32_t winMs  = now - gWinMs;
  uint64_t oldCum = gOld.total - gOldAtZero;
  uint64_t newCum = gNew.total - gNewAtZero;

  Serial.printf("%lu,%llu,%llu,", (unsigned long)now, oldWin, newWin);
  printHz(oldWin, winMs);  Serial.print(',');
  printHz(newWin, winMs);  Serial.print(',');
  printRatio(newWin, oldWin);
  Serial.printf(",%llu,%llu,", oldCum, newCum);
  printRatio(newCum, oldCum);
  Serial.println();
}

static void summary(uint32_t now) {
  uint64_t oldCum = gOld.total - gOldAtZero;
  uint64_t newCum = gNew.total - gNewAtZero;
  uint32_t ms     = now - gZeroMs;

  Serial.printf("# SUMMARY dur_s=%.3f,old_cum=%llu,new_cum=%llu,old_hz_avg=",
                ms / 1000.0, oldCum, newCum);
  printHz(oldCum, ms);
  Serial.print(",new_hz_avg=");
  printHz(newCum, ms);
  Serial.print(",ratio=");
  printRatio(newCum, oldCum);
  Serial.println();
}

// V2: onboard NeoPixel, green. V1: red LED on GPIO13.
static void led(bool on) {
#ifdef PIN_NEOPIXEL
  neopixelWrite(PIN_NEOPIXEL, 0, on ? 12 : 0, 0);
#else
  digitalWrite(LED_BUILTIN, on ? HIGH : LOW);
#endif
}

static void blink(uint32_t now) {
  if (!BLINK_ON_REPORT) return;
  led(true);
  gBlinkOn = true;
  gBlinkOffMs = now + BLINK_MS;
}

// Splits "no edges at the pin" from "PCNT not counting them": for 1 s, count
// rising edges by polling the pins in software, and compare with what PCNT saw
// over the same second. Blocks for that second; good to ~100 kHz.
static void diagnose() {
  poll(gOld);
  poll(gNew);
  uint64_t oldStart = gOld.total, newStart = gNew.total;
  int oldLvl = digitalRead(PIN_OLD), newLvl = digitalRead(PIN_NEW);
  int oldStartLvl = oldLvl, newStartLvl = newLvl;
  uint32_t oldSw = 0, newSw = 0, oldHigh = 0, newHigh = 0, samples = 0;
  uint32_t start = millis();
  while (millis() - start < 1000) {
    int o = digitalRead(PIN_OLD), n = digitalRead(PIN_NEW);
    if (o && !oldLvl) oldSw++;
    if (n && !newLvl) newSw++;
    oldHigh += o;
    newHigh += n;
    samples++;
    oldLvl = o;
    newLvl = n;
  }
  poll(gOld);
  poll(gNew);
  int16_t oldRaw = 0, newRaw = 0;
  pcnt_get_counter_value(UNIT_OLD, &oldRaw);
  pcnt_get_counter_value(UNIT_NEW, &newRaw);
  Serial.printf("# DIAG old GPIO%d: level=%d high=%.0f%% sw_edges=%lu pcnt_edges=%llu pcnt_raw=%d\n",
                PIN_OLD, oldStartLvl, 100.0 * oldHigh / samples, (unsigned long)oldSw,
                gOld.total - oldStart, oldRaw);
  Serial.printf("# DIAG new GPIO%d: level=%d high=%.0f%% sw_edges=%lu pcnt_edges=%llu pcnt_raw=%d\n",
                PIN_NEW, newStartLvl, 100.0 * newHigh / samples, (unsigned long)newSw,
                gNew.total - newStart, newRaw);
}

static void handleSerial(uint32_t now) {
  while (Serial.available()) {
    switch (Serial.read()) {
      case 'z':
        gOldAtZero = gOld.total;
        gNewAtZero = gNew.total;
        gZeroMs = now;
        Serial.printf("# zeroed at t_ms=%lu\n", (unsigned long)now);
        break;
      case 'p':
        gPaused = !gPaused;
        Serial.printf("# %s at t_ms=%lu\n", gPaused ? "paused" : "resumed", (unsigned long)now);
        break;
      case 's':
        summary(now);
        break;
      case 'd':
        diagnose();
        break;
      default:
        break;  // CR/LF from monitors that send them, anything else
    }
  }
}

// --- Main --------------------------------------------------------------------

void setup() {
  Serial.begin(115200);

#ifdef PIN_NEOPIXEL
  pinMode(NEOPIXEL_I2C_POWER, OUTPUT);  // the V2's NeoPixel is unpowered otherwise
  digitalWrite(NEOPIXEL_I2C_POWER, HIGH);
#else
  pinMode(LED_BUILTIN, OUTPUT);
#endif
  led(false);

  delay(200);  // let the monitor attach after the auto-reset
  Serial.printf("# flow_ratio: old=GPIO%d pullup=%d, new=GPIO%d pullup=%d, interval=%lu ms, no glitch filter\n",
                PIN_OLD, USE_PULLUP_OLD, PIN_NEW, USE_PULLUP_NEW, (unsigned long)REPORT_INTERVAL_MS);
  Serial.println("# keys: z=zero  p=pause/resume  s=summary  d=diagnose");
  setupUnit(UNIT_OLD, PIN_OLD, USE_PULLUP_OLD);
  setupUnit(UNIT_NEW, PIN_NEW, USE_PULLUP_NEW);
  Serial.println("t_ms,old_win,new_win,old_hz,new_hz,ratio_win,old_cum,new_cum,ratio_cum");

  uint32_t now = millis();
  poll(gOld);
  poll(gNew);
  gOldAtZero = gOldAtWin = gOld.total;
  gNewAtZero = gNewAtWin = gNew.total;
  gZeroMs = gWinMs = now;
}

void loop() {
  poll(gOld);
  poll(gNew);

  uint32_t now = millis();
  handleSerial(now);

  if (now - gWinMs >= REPORT_INTERVAL_MS) {
    if (!gPaused) {
      report(now);
      blink(now);
    }
    gOldAtWin = gOld.total;
    gNewAtWin = gNew.total;
    gWinMs = now;
  }

  if (gBlinkOn && (int32_t)(now - gBlinkOffMs) >= 0) {
    led(false);
    gBlinkOn = false;
  }

  delay(1);
}
