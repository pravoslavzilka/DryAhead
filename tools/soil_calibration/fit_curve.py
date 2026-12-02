#!/usr/bin/env python3
"""Physically-shaped raw<->VWC curve for the 2026-11-22 soil calibration run.

Only the 2026-11-22 run is used (oven-dry start, 800 ml soil, theta = water_ml/800).
Two monotone, saturating families are fitted jointly to all three sensors with a
shared shape and per-sensor dry point r0_i:
    exp : raw = r0_i - A*(1-exp(-theta/tau))      (asymptote r0_i - A)
    hyp : raw = r0_i - A*theta/(theta+K)          (asymptote r0_i - A)
Their disagreement beyond the data is the model (extrapolation) uncertainty.
"""
import csv, json, sys, collections, pathlib
import numpy as np
from scipy.optimize import least_squares

CSV = pathlib.Path(sys.argv[1])
OUT = pathlib.Path(sys.argv[2]); OUT.mkdir(parents=True, exist_ok=True)
V_ML = 800.0
FLOOR = 20.0                 # counts, minimum 1-sigma for any level mean
SENSORS = (1, 2, 3)
EXTRAP_MAX = 30.0            # % VWC, a few points past the last measured level (26.5)

# ---------------------------------------------------------------- load
cells = collections.defaultdict(list)          # (sensor, theta) -> [raw reps]
for r in csv.DictReader(open(CSV)):
    cells[(int(r["sensor"]), 100 * float(r["water_ml"]) / V_ML)].append(float(r["mean_raw"]))
levels = sorted({t for (_, t) in cells})

def cell_sd(s, t):
    v = cells[(s, t)]
    if len(v) > 1:
        return float(np.std(v, ddof=1))
    others = [np.std(cells[(o, t)], ddof=1) for o in SENSORS if o != s and len(cells.get((o, t), [])) > 1]
    return float(np.mean(others)) if others else 100.0

def build(cells_):
    th, y, sig, sid = [], [], [], []
    for (s, t), v in sorted(cells_.items()):
        th.append(t); y.append(np.mean(v)); sid.append(SENSORS.index(s))
        sig.append(np.hypot(FLOOR, cell_sd(s, t) / np.sqrt(len(v))))
    return np.array(th), np.array(y), np.array(sig), np.array(sid)

# ---------------------------------------------------------------- models
def shape(kind, th, A, p):
    return A * (1 - np.exp(-th / p)) if kind == "exp" else A * th / (th + p)

def model(kind, params, th, sid):
    r0, A, p = params[:3], params[3], params[4]
    return r0[sid] - shape(kind, th, A, p)

def fit(kind, th, y, sig, sid):
    r0_init = [y[(sid == i) & (th == 0)].mean() for i in range(3)]
    best = None
    for A0, p0 in ((1800, 20), (2500, 30), (1200, 10), (3000, 60)):
        x0 = np.array(r0_init + [A0, p0], float)
        res = least_squares(lambda x: (model(kind, x, th, sid) - y) / sig, x0,
                            bounds=([0] * 3 + [200, 1.0], [5000] * 3 + [20000, 500]))
        if best is None or res.cost < best.cost:
            best = res
    return best.x, best

def invert(kind, params, sensor_idx, raw, hi=200.0):
    r0, A, p = params[sensor_idx], params[3], params[4]
    frac = (r0 - raw) / A                       # 0..1 along the saturating curve
    frac = np.clip(frac, 0, 0.999)
    return -p * np.log(1 - frac) if kind == "exp" else p * frac / (1 - frac)

# ---------------------------------------------------------------- full fit
th, y, sig, sid = build(cells)
fits = {k: fit(k, th, y, sig, sid) for k in ("exp", "hyp")}
for k, (x, r) in fits.items():
    chi2 = 2 * r.cost / (len(y) - 5)
    print(f"{k}: r0={np.round(x[:3],0)} A={x[3]:.0f} p={x[4]:.1f} "
          f"initial slope={(x[3]/x[4]):.1f} counts/pt  asymptote(S1)={x[0]-x[3]:.0f}  chi2/dof={chi2:.2f}")

# ---------------------------------------------------------------- cross-validation (hold out one sensor/level cell)
def lolo(kind):
    errs = []
    for (s, t) in sorted(cells):
        if t == 0 or len(cells[(s, t)]) == 0:
            continue
        c2 = {k: v for k, v in cells.items() if k != (s, t)}
        if not any(tt == t for (_, tt) in c2):       # keep the level in other sensors only
            pass
        th2, y2, sg2, sid2 = build(c2)
        x, _ = fit(kind, th2, y2, sg2, sid2)
        raw = np.mean(cells[(s, t)])
        errs.append((t, invert(kind, x, SENSORS.index(s), raw) - t))
    return errs

def lin_lolo():
    errs = []
    for (s, t) in sorted(cells):
        if t == 0 or t > 11.01:
            continue
        pts = [(tt, np.mean(v)) for (ss, tt), v in cells.items() if ss == s and tt <= 11.01 and tt != t]
        c = np.polyfit([p[0] for p in pts], [p[1] for p in pts], 1)
        errs.append((t, (np.mean(cells[(s, t)]) - c[1]) / c[0] - t))
    return errs

def summarise(name, errs):
    e = np.array(errs)
    rows = []
    for lo, hi in ((0, 11.01), (11.01, 17.01), (17.01, 30)):
        m = (e[:, 0] > lo) & (e[:, 0] <= hi) if lo else (e[:, 0] <= hi)
        if m.sum():
            rows.append(f"{lo:>4.0f}-{hi:>4.0f}%: n={m.sum():2d} RMSE {np.sqrt(np.mean(e[m,1]**2)):.2f} bias {e[m,1].mean():+.2f}")
    print(name + "  |  " + "  |  ".join(rows))

print("\nLeave-one-cell-out error in %VWC (held-out raw -> theta):")
cv = {k: lolo(k) for k in ("exp", "hyp")}
for k in cv: summarise(f"  {k:3s}", cv[k])
summarise("  linear(0-11 fit, extrapolated to its own range only)", lin_lolo())

# ---------------------------------------------------------------- bootstrap bands
rng = np.random.default_rng(7)
grid = np.linspace(0, EXTRAP_MAX, 121)
B = 400
boot = {k: [] for k in fits}
for _ in range(B):
    c2 = {k: list(rng.choice(v, len(v), replace=True)) for k, v in cells.items()}
    thb, yb, sgb, sidb = build(c2)
    for k in fits:
        x, _ = fit(k, thb, yb, sgb, sidb); boot[k].append(x)
boot = {k: np.array(v) for k, v in boot.items()}

# ---------------------------------------------------------------- resolution (what a single reading can tell you)
pool_sd = np.mean([cell_sd(s, t) for (s, t) in cells if t > 0])
print(f"\nPooled rep sd (levels>0): {pool_sd:.0f} counts; floor {FLOOR:.0f}")
x_exp = fits["exp"][0]
print("\nCurve slope and 1-sigma single-reading resolution (exp model), sensor-average:")
sd_by_band = {}
for lo, hi in ((0, 11), (11, 17), (17, 30)):
    ts = [t for t in levels if lo < t <= hi] if lo else [t for t in levels if t <= hi]
    sd_by_band[(lo, hi)] = np.mean([cell_sd(s, t) for s in SENSORS for t in ts if len(cells.get((s, t), []))])
for t in (0, 5, 11, 14, 17, 20, 23, 26.5, 30):
    slope = x_exp[3] / x_exp[4] * np.exp(-t / x_exp[4])
    band = next(b for b in sd_by_band if (b[0] < t <= b[1]) or (t == 0 and b[0] == 0))
    sd = max(sd_by_band[band], FLOOR)
    print(f"  theta={t:5.1f}%  slope={slope:5.1f} cnt/pt  rep-sd~{sd:5.0f} cnt  ->  +/-{sd/slope:4.1f} pts VWC (1 sigma)")

# ---------------------------------------------------------------- output tables
out = {"data": str(CSV.name), "soil_ml": V_ML, "theta_def": "water_ml / 800 * 100 (% VWC), oven-dry start",
       "extrapolation_limit_pct": EXTRAP_MAX, "last_measured_pct": max(levels), "models": {}}
for k, (x, _) in fits.items():
    lo = np.percentile(boot[k], 5, axis=0); hi = np.percentile(boot[k], 95, axis=0)
    out["models"][k] = {"r0": [float(v) for v in x[:3]], "A": float(x[3]),
                        "tau_or_K": float(x[4]), "param_5pct": [float(v) for v in lo],
                        "param_95pct": [float(v) for v in hi]}
json.dump(out, open(OUT / "soil_curve_2026-11-22.json", "w"), indent=2)

# lookup table: theta -> raw per sensor, mean of two families, with spread
tab = ["theta_pct,sensor,raw_exp,raw_hyp,raw_mid,model_spread"]
for t in (0, 2, 4, 6, 8, 11, 14, 17, 20, 23, 26.5, 28, 30):
    for i, s in enumerate(SENSORS):
        a = float(model("exp", fits["exp"][0], np.array([t]), np.array([i]))[0])
        b = float(model("hyp", fits["hyp"][0], np.array([t]), np.array([i]))[0])
        tab.append(f"{t},{s},{a:.0f},{b:.0f},{(a+b)/2:.0f},{abs(a-b):.0f}")
open(OUT / "soil_curve_table_2026-11-22.csv", "w").write("\n".join(tab) + "\n")

# ---------------------------------------------------------------- plot
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
fig, axes = plt.subplots(1, 3, figsize=(15, 4.6), sharey=True)
cols = {"exp": "#1b6ec2", "hyp": "#c2561b"}
for i, s in enumerate(SENSORS):
    ax = axes[i]
    for (ss, t), v in cells.items():
        if ss == s:
            ax.scatter([t] * len(v), v, s=22, color="#555", zorder=3)
    for k in ("exp", "hyp"):
        x = fits[k][0]
        meas = grid <= max(levels)
        curve = model(k, x, grid, np.full(grid.shape, i, int))
        bl = np.array([model(k, b, grid, np.full(grid.shape, i, int)) for b in boot[k]])
        ax.fill_between(grid, np.percentile(bl, 5, axis=0), np.percentile(bl, 95, axis=0), color=cols[k], alpha=.12, lw=0)
        ax.plot(grid[meas], curve[meas], color=cols[k], lw=2, label=f"{k} fit")
        ax.plot(grid[~meas], curve[~meas], color=cols[k], lw=2, ls="--")
    ax.axvspan(11, 17, color="#fcd34d", alpha=.18, lw=0)
    ax.axvspan(17, EXTRAP_MAX, color="#d1d5db", alpha=.25, lw=0)
    ax.axvline(max(levels), color="#888", lw=.8, ls=":")
    ax.set_title(f"Sensor {s}"); ax.set_xlabel("VWC, % (water ml / 800 ml)")
    if i == 0: ax.set_ylabel("raw ADC counts"); ax.legend(loc="lower left")
fig.suptitle("Soil calibration 2026-11-22: saturating fits. Yellow 11-17% = usable with caution; grey >17% = indicative; dashed = beyond last data (26.5%)", fontsize=10)
fig.tight_layout(); fig.savefig(OUT / "soil_curve_2026-11-22.png", dpi=140)
print("\nwrote", [p.name for p in OUT.iterdir()])
