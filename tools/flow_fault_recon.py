#!/usr/bin/env python3
"""
Rebuild a dive track when the flow sensor misbehaved but heading was good.

    python tools/flow_fault_recon.py tools/logs/20261205-recon.json
    python tools/flow_fault_recon.py tools/logs/20261205-recon.json --no-drift

Forensics for a broken dive, not a correction engine: normal track correction lives in
dive-map/track-processor. Written for 2026-12-05, when FLOW_IN chatter made the logged speed
read either zero or 2-5x too high (docs/backlog.md, flow sensor items).

Method
------
1. Undo the firmware's EMA (FLOW_AVG_PERIOD_S) on the logged speed to recover the raw input
   for each sample: X_t = (s_t - a*s_{t-1}) / (1 - a), with a = exp(-dt/tau).
2. Classify each sample by raw pulse rate (Hz = X * k * 120):
     clean  3 Hz .. junk_hz   trusted, used as measured
     junk   >= junk_hz        replaced by a fitted speed: one constant v, or with
                              local_window_s / --local, v x the median clean reading within
                              that many seconds (v then ~1 if the method holds; 0.88 on 12-05)
     zero   < 3 Hz or gated   stopped
   A config can override time ranges as "moving" (zeros become v) or "stopped".
3. Position is linear in the unknowns:
     pos(t) = S + clean(t) + v * J(t) + c * t
   where J(t) is the time-weighted heading unit vector over junk/moving samples and c is an
   optional constant drift. Every control point is a weighted constraint, solved by least squares:
     "pos": "log"                    the logged position at that time (a GPS row or waypoint snap)
     "pos": {"ref": t, "offset_m": [dE, dN]}   relative to another point's logged position
     "group": name                   all points in a group are the same unknown place
     neither                         label only: placed on the track, constrains nothing
4. Pin the track to the hard (non-"soft") points: the miss at each one is spread linearly in
   time to the next. Note that this removes any constant drift between two hard points, so
   with dense fixes the drift term hardly changes the final track; v is what matters.

Config (JSON; paths relative to the config file)
------------------------------------------------
  {"log": "20261205-001.csv", "out": "20261205-recon", "k": 0.173739, "tau_s": 3.0,
   "junk_hz": 25, "local_window_s": 120, "drift": true, "window": ["11:36:30", "12:47:46"],
   "moving": [["11:47:25", "11:49:06"]], "stopped": [],
   "points": [{"time": "11:36:30", "pos": "log", "sigma": 5, "label": "GPS start"}, ...]}
Times are the log's local_time (HH:MM:SS). sigma is in metres.

Output: <out>.csv (per-sample track, the 20261121-recon.csv columns plus flow_class) and
<out>.geojson. Standard library only.
"""
import argparse
import csv
import json
import math
import os
import sys

DR_GATE_MS = 0.10          # firmware DR_MIN_FLOW_SPEED_MS: logged speed below this reads 0
CLEAN_MIN_HZ = 3.0


def load(cfg_path):
    cfg = json.load(open(cfg_path))
    base = os.path.dirname(os.path.abspath(cfg_path))
    raw = list(csv.DictReader(open(os.path.join(base, cfg["log"]))))
    return cfg, base, raw


def hms(r):
    return r["local_time"][11:]


def in_ranges(t, ranges):
    return any(a <= t <= b for a, b in ranges)


def classify(cfg, rows):
    """Recover raw flow input per sample and assign each one a class and a speed (None = fitted v)."""
    tau, hz_per_ms = cfg.get("tau_s", 3.0), cfg["k"] * 120.0
    junk_hz = cfg.get("junk_hz", 25)
    for i, r in enumerate(rows):
        p = rows[i - 1] if i else None
        x = None
        if p and r["src"] == "F" and p["src"] == "F":
            a = math.exp(-(r["t"] - p["t"]) / tau)
            if p["s"] > 0 and r["s"] > 0:
                x = (r["s"] - a * p["s"]) / (1 - a)
            elif p["s"] > 0 and r["s"] == 0:
                x = 0.0                       # fell through the DR gate
        if r["src"] != "F":
            cls, spd = "gps", r["s"]
        elif x is None:
            cls, spd = ("zero", 0.0) if r["s"] == 0 else ("clean", r["s"])
        else:
            hz = x * hz_per_ms
            if hz < CLEAN_MIN_HZ:
                cls, spd = "zero", 0.0
            elif hz < junk_hz:
                cls, spd = "clean", x
            else:
                cls, spd = "junk", None
        if cls == "zero" and in_ranges(r["hms"], cfg.get("moving", [])):
            cls, spd = "moving", None
        if in_ranges(r["hms"], cfg.get("stopped", [])):
            cls, spd = "stopped", 0.0
        r["cls"], r["spd"] = cls, spd


def solve_lsq(A, y, w):
    m = len(A[0])
    N = [[sum(w[k] * A[k][i] * A[k][j] for k in range(len(A))) for j in range(m)] for i in range(m)]
    b = [sum(w[k] * A[k][i] * y[k] for k in range(len(A))) for i in range(m)]
    M = [N[i] + [b[i]] for i in range(m)]
    for i in range(m):
        piv = max(range(i, m), key=lambda r: abs(M[r][i]))
        M[i], M[piv] = M[piv], M[i]
        if abs(M[i][i]) < 1e-12:
            sys.exit("under-determined: add control points or turn off drift")
        for r in range(m):
            if r != i:
                f = M[r][i] / M[i][i]
                M[r] = [a - f * c for a, c in zip(M[r], M[i])]
    return [M[i][m] / M[i][i] for i in range(m)]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("config")
    ap.add_argument("--no-drift", action="store_true", help="fit without the constant drift term")
    ap.add_argument("--local", type=float, metavar="S",
                    help="fitted samples follow the median clean speed within +/-S s (overrides local_window_s)")
    args = ap.parse_args()
    cfg, base, raw = load(args.config)
    drift = cfg.get("drift", True) and not args.no_drift

    # Event rows (marks, waypoint snaps) carry heading 0 and are not samples; keep them for times.
    t0 = int(raw[0]["timestamp_ms"])
    # Several rows can share a second; a fix or mark row is the one a control point means
    # (at 11:56:22 on 12-05 the pre-snap DR row came first, 200 m from the waypoint).
    when = {}
    for r in raw:
        if hms(r) not in when or (r["pos_src"] in "GWM" and when[hms(r)]["pos_src"] not in "GWM"):
            when[hms(r)] = r
    w0, w1 = cfg["window"]
    rows = []
    for r in raw:
        if r["pos_src"] in "MW" or not (w0 <= hms(r) <= w1):
            continue
        rows.append(dict(t=(int(r["timestamp_ms"]) - t0) / 1000, hms=hms(r), ts=r["timestamp_ms"],
                         lt=r["local_time"], hdg=float(r["heading_deg"]), s=float(r["speed_ms"]),
                         src=r["speed_src"], d=float(r["depth_m"]),
                         ex=float(r["pos_x_m"]), ey=float(r["pos_y_m"])))
    classify(cfg, rows)

    # Speed shape for the fitted samples: 1 (one constant v), or the median of the clean
    # readings within +/- window_s (v is then a multiplier on that, ~1 if the method holds).
    local_w = args.local if args.local is not None else cfg.get("local_window_s")
    clean = [(r["t"], r["spd"]) for r in rows if r["cls"] == "clean" and r["spd"] > 0]
    all_med = sorted(s for _, s in clean)[len(clean) // 2] if clean else 1.0
    for r in rows:
        r["shape"] = 1.0
        if local_w and r["spd"] is None:
            near = sorted(s for t, s in clean if abs(t - r["t"]) <= local_w)
            r["shape"] = near[len(near) // 2] if near else all_med

    # Cumulative terms at each sample: clean displacement, fitted-speed unit-vector time
    # (weighted by shape), elapsed time.
    cE = cN = jE = jN = 0.0
    for i, r in enumerate(rows):
        if i:
            dt = r["t"] - rows[i - 1]["t"]
            h = math.radians(r["hdg"])
            if r["spd"] is None:
                jE += r["shape"] * math.sin(h) * dt; jN += r["shape"] * math.cos(h) * dt
            else:
                cE += r["spd"] * math.sin(h) * dt; cN += r["spd"] * math.cos(h) * dt
        r["C"], r["J"], r["E"] = (cE, cN), (jE, jN), r["t"] - rows[0]["t"]

    def sample_at(tstr):
        t = (int(when[tstr]["timestamp_ms"]) - t0) / 1000 if tstr in when else None
        if t is None:
            sys.exit(f"no log row at local time {tstr}")
        return min(rows, key=lambda r: abs(r["t"] - t))

    def logged_pos(tstr):
        r = when[tstr]
        return float(r["pos_x_m"]), float(r["pos_y_m"])

    # Unknowns: S(2), v, [drift(2)], one (E, N) per group.
    pts = cfg["points"]
    groups = sorted({p["group"] for p in pts if "group" in p})
    names = ["S_E", "S_N", "v"] + (["drift_E", "drift_N"] if drift else []) + \
            [f"{g}_{ax}" for g in groups for ax in "EN"]
    col = {n: i for i, n in enumerate(names)}
    A, y, w = [], [], []
    for p in pts:
        r = sample_at(p["time"])
        p["_row"] = r
        p["_label_only"] = "group" not in p and "pos" not in p
        if p["_label_only"]:
            p["_tgt"] = None
            continue
        if "group" in p:
            tgt = None
        elif p["pos"] == "log":
            tgt = logged_pos(p["time"])
        else:
            ref = logged_pos(p["pos"]["ref"])
            tgt = (ref[0] + p["pos"]["offset_m"][0], ref[1] + p["pos"]["offset_m"][1])
        p["_tgt"] = tgt
        for ax in (0, 1):
            row = [0.0] * len(names)
            row[col[("S_E", "S_N")[ax]]] = 1.0
            row[col["v"]] = r["J"][ax]
            if drift:
                row[col[("drift_E", "drift_N")[ax]]] = r["E"]
            rhs = -r["C"][ax]
            if tgt is None:
                row[col[f"{p['group']}_{'EN'[ax]}"]] = -1.0
            else:
                rhs += tgt[ax]
            A.append(row); y.append(rhs); w.append(1.0 / p["sigma"] ** 2)
    x = solve_lsq(A, y, w)
    P = dict(zip(names, x))
    v = P["v"]
    dE, dN = (P["drift_E"], P["drift_N"]) if drift else (0.0, 0.0)

    def raw_pos(r):
        return (P["S_E"] + r["C"][0] + v * r["J"][0] + dE * r["E"],
                P["S_N"] + r["C"][1] + v * r["J"][1] + dN * r["E"])

    for p in pts:
        p["_fit"] = raw_pos(p["_row"])
        if p["_label_only"]:
            p["_res"] = None
            continue
        if p["_tgt"] is None:
            p["_tgt"] = (P[f"{p['group']}_E"], P[f"{p['group']}_N"])
        p["_res"] = math.hypot(p["_fit"][0] - p["_tgt"][0], p["_fit"][1] - p["_tgt"][1])

    print((f"v = {v:.3f} x local clean median (+/-{local_w:g} s)" if local_w else f"v = {v:.3f} m/s") + " on junk/moving samples" +
          (f"; drift {math.hypot(dE, dN):.3f} m/s toward {math.degrees(math.atan2(dE, dN)) % 360:.0f} deg" if drift else "; no drift"))
    counts = {}
    for r in rows:
        counts[r["cls"]] = counts.get(r["cls"], 0) + 1
    print("samples: " + ", ".join(f"{k} {n}" for k, n in sorted(counts.items())))
    print("fit residuals (before pinning):")
    for p in sorted(pts, key=lambda p: p["_row"]["t"]):
        if p["_label_only"]:
            print(f"  {p['time']}      -    (label only)        {p.get('label', '')}")
            continue
        print(f"  {p['time']}  {p['_res']:5.1f} m  (sigma {p['sigma']:>4}{', soft' if p.get('soft') else ''})  {p.get('label', '')}")

    # Pin to hard points: linear-in-time correction between consecutive hard points.
    hard = sorted((p for p in pts if not p.get("soft") and not p["_label_only"]), key=lambda p: p["_row"]["t"])
    ctl = [(p["_row"]["t"], p["_tgt"][0] - p["_fit"][0], p["_tgt"][1] - p["_fit"][1]) for p in hard]
    for r in rows:
        bx, by = raw_pos(r)
        if r["t"] <= ctl[0][0]:
            ox, oy = ctl[0][1:]
        elif r["t"] >= ctl[-1][0]:
            ox, oy = ctl[-1][1:]
        else:
            k = next(i for i in range(len(ctl) - 1) if ctl[i][0] <= r["t"] <= ctl[i + 1][0])
            (ta, ax_, ay_), (tb, bx_, by_) = ctl[k], ctl[k + 1]
            f = (r["t"] - ta) / (tb - ta) if tb > ta else 0.0
            ox, oy = ax_ + f * (bx_ - ax_), ay_ + f * (by_ - ay_)
        r["x"], r["y"] = bx + ox, by + oy
    for p in pts:
        r = p["_row"]
        p["_final"] = (r["x"], r["y"])

    # Local metres -> lat/lon, fitted on the log's own GPS rows.
    G = [r for r in raw if r["pos_src"] == "G"]

    def lfit(xs, ys):
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        b = sum((a - mx) * (c - my) for a, c in zip(xs, ys)) / sum((a - mx) ** 2 for a in xs)
        return my - b * mx, b
    LON = lfit([float(r["pos_x_m"]) for r in G], [float(r["lon"]) for r in G])
    LAT = lfit([float(r["pos_y_m"]) for r in G], [float(r["lat"]) for r in G])

    def ll(ex, ny):
        return LAT[0] + LAT[1] * ny, LON[0] + LON[1] * ex

    out = os.path.join(base, cfg.get("out", "recon"))
    with open(out + ".csv", "w", newline="") as f:
        wr = csv.writer(f)
        wr.writerow(["timestamp_ms", "local_time", "heading_deg", "speed_ms", "speed_src",
                     "lat", "lon", "pos_src", "depth_m", "flow_class"])
        for r in rows:
            la, lo = ll(r["x"], r["y"])
            spd = v * r["shape"] if r["spd"] is None else r["spd"]
            wr.writerow([r["ts"], r["lt"], r["hdg"], round(spd, 3), "N" if r["spd"] is None else r["src"],
                         round(la, 7), round(lo, 7), "R", r["d"], r["cls"]])

    feats = []

    def feature(geom, **props):
        feats.append({"type": "Feature", "properties": props, "geometry": geom})

    def coords(rs):
        return [[round(ll(r["x"], r["y"])[1], 7), round(ll(r["x"], r["y"])[0], 7)] for r in rs]
    pre = [r for r in raw if r["pos_src"] == "G" and hms(r) <= w0][-120:]
    post = [r for r in raw if r["pos_src"] == "G" and hms(r) >= w1]
    feature({"type": "LineString", "coordinates": [[float(r["lon"]), float(r["lat"])] for r in pre]},
            name="surface GPS, start", stroke="#2a9d8f")
    palette = ["#1d4ed8", "#7c3aed", "#dc2626", "#d97706", "#059669", "#db2777"]
    for k in range(len(hard) - 1):
        a, b = hard[k], hard[k + 1]
        seg = [r for r in rows if a["_row"]["t"] <= r["t"] <= b["_row"]["t"]]
        miss = math.hypot(ctl[k + 1][1] - ctl[k][1], ctl[k + 1][2] - ctl[k][2])
        feature({"type": "LineString", "coordinates": coords(seg)},
                name=f"{a.get('label', a['time'])} -> {b.get('label', b['time'])}",
                quality=f"{miss:.0f} m adjustment over the leg", t0=a["time"], t1=b["time"],
                stroke=palette[k % len(palette)])
    feature({"type": "LineString", "coordinates": [[float(r["lon"]), float(r["lat"])] for r in post]},
            name="surface GPS, end", stroke="#2a9d8f")
    feature({"type": "LineString", "coordinates": [[float(r["lon"]), float(r["lat"])] for r in raw
                                                    if w0 <= hms(r) <= w1 and r["pos_src"] in "EW"]},
            name="unit EP as displayed", stroke="#9ca3af")
    for p in pts:
        la, lo = ll(*p["_final"])
        feature({"type": "Point", "coordinates": [round(lo, 7), round(la, 7)]},
                name=f"{p['time']} {p.get('label', '')}", fit_residual_m=None if p["_res"] is None else round(p["_res"], 1))
    json.dump({"type": "FeatureCollection", "features": feats}, open(out + ".geojson", "w"), indent=1)
    print(f"wrote {out}.csv and {out}.geojson")


if __name__ == "__main__":
    main()
