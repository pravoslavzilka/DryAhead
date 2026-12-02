"""Wetting tested per rain event: hourly rain in, sensor reading before and after
out. Rules in EVENT_RULE.md.

    python events.py     -> outputs/events_rain.csv, events_nodes.csv,
                            events_predictions.csv, events.md,
                            fig_events.png, frozen_wetting.json
"""

from __future__ import annotations

import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy.optimize import differential_evolution, minimize_scalar  # noqa: E402

import models as M  # noqa: E402
import report as R  # noqa: E402
import weather as W  # noqa: E402
from run_a import FOLDS, OUT, load_dataset  # noqa: E402

drydown, wetting = M.M4.drydown, M.M4.wetting
TZ = M.C1.LOCAL_TZ
CURRENT, SWI = "current wetting model", "soil water index"
C1, C2, C3 = "C1 'none' removed", "C2 trained on all days", "C3 all days + delay"
E1, E2, E3, E4 = "E1 total rain", "E2 hourly store", "E3 hourly store + delay", "E4 rain x dryness before"
ORDER = ["no rise", CURRENT, SWI, C1, C2, C3, E1, E2, E3, E4]
GAP_H, MIN_MM = 24, 1.0
AFTER = pd.Timedelta("48h")


# --- events ----------------------------------------------------------------------

def rain_table(rain_min: pd.Series, gap_h: int = GAP_H, start="2026-07-01") -> pd.DataFrame:
    wet = rain_min[(rain_min > 0) & (rain_min.index >= pd.Timestamp(start, tz=TZ))]
    gid = (wet.index.to_series().diff() >= pd.Timedelta(hours=gap_h)).cumsum().to_numpy()
    hourly = rain_min.resample("1h").sum()
    rows = []
    for _, g in wet.groupby(gid):
        if g.sum() < MIN_MM:
            continue
        a, b = g.index[0], g.index[-1]
        h = hourly[a.floor("h"):b.floor("h")]
        h = h[h > 0]
        rows.append({"start": a, "end": b, "mm": float(g.sum()),
                     "duration_h": (b - a).total_seconds() / 3600, "rain_hours": len(h),
                     "median_mm_h": float(h.median()), "max_mm_h": float(h.max()),
                     "hourly": " ".join(f"{t.tz_convert(TZ):%d.%m %Hh}={v:.1f}" for t, v in h.items())})
    ev = pd.DataFrame(rows)
    nxt = list(ev.start[1:]) + [pd.Timestamp.max.tz_localize("UTC")]
    ev["stop"] = [min(e + AFTER, n) for e, n in zip(ev.end, nxt)]
    return ev


def node_events(ev: pd.DataFrame, nodes: dict) -> pd.DataFrame:
    """Reading before and after each event on each node."""
    rows = []
    for n in M.NODES:
        hourly = nodes[n]["hourly_utc"]
        level = hourly.rolling(24, center=True, min_periods=12).median()
        for i, e in enumerate(ev.itertuples()):
            pre = hourly[e.start - pd.Timedelta("24h"):e.start - pd.Timedelta("1s")].dropna()
            after = level[e.start + pd.Timedelta("12h"):e.stop - pd.Timedelta("12h")].dropna()
            if after.empty:
                after = hourly[e.start:e.stop].rolling(6, min_periods=3).median().dropna()
            inside = hourly[e.start:e.stop].dropna()
            if len(pre) < 6 or after.empty or len(inside) < 6:
                continue
            before, wettest = float(pre.median()), float(after.min())
            rise = max(before - wettest, 0.0)
            smooth = hourly[e.start:e.stop].rolling(6, min_periods=3).median()
            responded = rise > nodes[n]["threshold"]
            half = smooth[before - smooth >= rise / 2] if responded else smooth.iloc[:0]
            first = inside[before - inside > nodes[n]["threshold"]]
            rows.append({"node": n, "event": i, "start": e.start, "stop": e.stop, "mm": e.mm,
                         "before": before, "after": wettest, "rise": rise, "responded": responded,
                         "hours_to_first": (first.index[0] - e.start).total_seconds() / 3600 if responded and len(first) else np.nan,
                         "hours_to_half": (half.index[0] - e.start).total_seconds() / 3600 if len(half) else np.nan,
                         "window_h": (e.stop - e.start).total_seconds() / 3600})
    return pd.DataFrame(rows)


# --- wetting trained on all days ---------------------------------------------------

PARAMS = {"linear": ("gain",), "store": ("gain", "s_top")}
BOUND = {"gain": (0.0, 300.0), "s_top": (0.0, 40.0), "k": (0.1, 1.0)}


def arrivals(s, kind: str, gain, s_top=None, k=None) -> np.ndarray:
    """Counts of wetting arriving per day, (population, days). Same top-layer
    recursion as option_four's Baseline; k adds the delayed arrival."""
    P, n = len(gain), len(s.days)
    store, queue, out = np.zeros(P), np.zeros(P), np.zeros((P, n))
    for i in range(n):
        if kind == "linear":
            through = np.full(P, s.rain[i])
        else:
            st = store + s.rain[i]
            through = np.maximum(st - s_top, 0.0)
            store = np.maximum(st - through - s.et[i], 0.0)
        if k is not None:
            queue = queue + through
            through = k * queue
            queue = queue - through
        out[:, i] = gain * through
    return out


def combined(s, dry: dict, arrive: np.ndarray, origins: np.ndarray, H: int, floor: float) -> np.ndarray:
    """Vectorised Baseline.predict: (population, origins, H+1)."""
    fc, wp = dry["raw_fc"], dry["raw_wp"]
    taw, drain = wp - fc, 1 - np.exp(-1 / dry["tau_d"])
    x = np.repeat(s.obs[origins][None, :], len(arrive), axis=0)
    out = [x]
    for j in range(H):
        i = np.minimum(origins + j, len(s.days) - 1)
        x = x - np.minimum(arrive[:, i], np.maximum(x - floor, 0.0))
        x = np.where(x < fc, x + (fc - x) * drain, x)
        depletion = np.maximum(x - fc, 0.0)
        ks = np.where(depletion <= dry["p"] * taw, 1.0, np.maximum((taw - depletion) / (taw - dry["p"] * taw), 0.0))
        new = x + ks * np.maximum(dry["a"] * s.et_step[i][None, :], 0.0)
        x = np.where((new > wp) & (x <= wp), wp, new)
        out.append(x)
    return np.stack(out, axis=-1)


def fit_all_days(s, split, cutoff: str, delay: bool, seed: int = 0) -> dict:
    origins, obs = M.M4.train_pairs(s, M.cut_index(s, cutoff))
    mask, target = ~np.isnan(obs), np.nan_to_num(obs)
    floor = split.wet.get("floor", s.floor)
    best = None
    for kind in PARAMS:
        names = PARAMS[kind] + (("k",) if delay else ())

        def loss(X, kind=kind, names=names):
            q = dict(zip(names, X))
            sim = combined(s, split.dry, arrivals(s, kind, **q), origins, M.H_FIT, floor)[..., 1:]
            return M.M4.huber_mean(sim - target, mask[None, ...])

        res = differential_evolution(loss, [BOUND[x] for x in names], seed=seed, maxiter=80, popsize=20,
                                     tol=1e-6, vectorized=True, updating="deferred", polish=False)
        if best is None or res.fun < best["loss"]:
            best = dict(zip(names, map(float, res.x)), kind=kind, loss=float(res.fun))
    if not delay:
        zero = arrivals(s, "linear", np.zeros(1))
        sim = combined(s, split.dry, zero, origins, M.H_FIT, floor)[..., 1:]
        none = float(M.M4.huber_mean(sim - target, mask[None, ...])[0])
        if none <= best["loss"]:
            best = {"kind": "none", "loss": none}
    return best


def predict_all_days(s, fit: dict, e, room: float) -> float:
    if fit["kind"] == "none":
        return 0.0
    q = {x: np.array([fit[x]]) for x in ("gain", "s_top", "k") if x in fit}
    arrive = arrivals(s, fit["kind"], **q)[0]
    d0, d1 = (t.tz_convert(TZ).tz_localize(None).normalize() for t in (e.start, e.stop))
    return float(min(arrive[s.index(d0):s.index(d1) + 1].sum(), room))


# --- wetting trained on events ------------------------------------------------------

def one_event(e, before: float) -> pd.DataFrame:
    return pd.DataFrame([{"start": e.start, "end": e.end, "mm": e.mm, "x_before": before}])


def current_fit(node, data, cutoff: str) -> dict:
    cut = pd.Timestamp(cutoff).tz_localize(TZ).tz_convert("UTC")
    return M.M4.Baseline(seed=0).fit_wetting(node, data, cut)


def current_without_none(node, data, cutoff: str) -> dict:
    """C1: the same selection with 'none' removed. Needs two events."""
    real_fit, real_loo = wetting.fit, wetting.leave_one_out

    def loo(predictor, observed, seed=0):
        if predictor.model == "none":
            return np.full(len(observed), 1e9)
        return real_loo(predictor, observed, seed)

    wetting.leave_one_out = loo
    try:
        out = current_fit(node, data, cutoff)
    finally:
        wetting.fit, wetting.leave_one_out = real_fit, real_loo
    return out


def predict_current(fit: dict, e, before: float, data, floor: float) -> float:
    if fit["model"] == "none":
        return 0.0
    pred = wetting.Predictor(fit["model"], one_event(e, before), data["rain_h"], data["et_h"], floor)
    return float(pred({k: fit[k] for k in ("gain", "s_top") if k in fit})[0])


TAUS = (0.5, 1, 2, 4, 8, 16, 32, 64)
S_TOPS = np.arange(0.0, 30.01, 0.5)
POWERS = np.arange(0.0, 3.01, 0.25)


class EventModel:
    """E1-E4: fitted on whole events by least squares."""

    def __init__(self, name, data, node):
        self.name, self.data, self.floor, self.air = name, data, node["floor"], node["air"]
        self.overflow = {}

    def through(self, rows: pd.DataFrame, shape) -> np.ndarray:
        """Water (or its proxy) per event that drives the rise, for one shape."""
        if self.name == E1:
            return rows.mm.to_numpy()
        if self.name == E4:
            dry = np.clip((rows.before - self.floor) / (self.air - self.floor), 0, 1).to_numpy()
            return rows.mm.to_numpy() * dry ** shape
        s_top = shape if self.name == E2 else shape[0]
        key = round(float(s_top), 3)
        if key not in self.overflow:
            self.overflow[key] = wetting.store_overflow(self.data["rain_h"], self.data["et_h"], s_top)
        over = self.overflow[key]
        out = []
        for r in rows.itertuples():
            w = over[r.start.floor("h"):r.stop.floor("h")]
            if self.name == E2:
                out.append(w.sum())
            else:
                left = np.asarray((r.stop - w.index).total_seconds()) / 3600
                out.append(float((w.to_numpy() * (1 - np.exp(-np.maximum(left, 0) / shape[1]))).sum()))
        return np.array(out)

    def shapes(self):
        return {E1: [None], E2: S_TOPS, E3: [(a, t) for a in S_TOPS for t in TAUS], E4: POWERS}[self.name]

    def fit(self, rows: pd.DataFrame):
        self.shape, self.gain = None, 0.0
        if len(rows) < 3:
            return self
        obs, room = rows.rise.to_numpy(), np.maximum(rows.before.to_numpy() - self.floor, 0)
        best = np.inf
        for shape in self.shapes():
            th = self.through(rows, shape)
            res = minimize_scalar(lambda g: np.mean((np.minimum(g * th, room) - obs) ** 2),
                                  bounds=(0, 300), method="bounded", options={"xatol": 1e-3})
            if res.fun < best - 1e-9:
                best, self.shape, self.gain = res.fun, shape, float(res.x)
        return self

    def predict(self, rows: pd.DataFrame) -> np.ndarray:
        if self.gain == 0.0:
            return np.zeros(len(rows))
        room = np.maximum(rows.before.to_numpy() - self.floor, 0)
        return np.minimum(self.gain * self.through(rows, self.shape), room)

    def hours_to_half(self, row) -> float:
        """E3 only: when half of the event's predicted arrival is in."""
        over = self.overflow[round(float(self.shape[0]), 3)][row.start.floor("h"):row.stop.floor("h")]
        times = pd.date_range(row.start, row.stop, freq="1h")
        arrived = np.array([(over.to_numpy() * (1 - np.exp(-np.maximum(np.asarray((t - over.index).total_seconds()) / 3600, 0)
                                                           / self.shape[1]))).sum() for t in times])
        if arrived[-1] <= 0:
            return np.nan
        return float(np.argmax(arrived >= arrived[-1] / 2))

    def describe(self):
        return {"gain": self.gain, "shape": None if self.shape is None else np.atleast_1d(self.shape).tolist()}


# --- evaluation ------------------------------------------------------------------------

def check_vectorised(s, split):
    """The vectorised simulator must reproduce option_four's Baseline."""
    w = split.wet
    kind = w["model"]
    arr = (arrivals(s, "linear", np.zeros(1)) if kind == "none" else
           arrivals(s, kind, np.array([w["gain"]]), np.array([w.get("s_top", 0.0)]) if kind == "store" else None))
    origins = np.array([i for i in range(0, len(s.days) - 15, 9) if not np.isnan(s.obs[i])])
    split.s = s
    a = split.predict(origins, 14, True)
    b = combined(s, split.dry, arr, origins, 14, w.get("floor", s.floor))[0]
    assert np.allclose(a, b, atol=1e-6), f"vectorised simulator differs by {np.abs(a - b).max()}"


def fit_everything(data, ctx, ne, n, cutoff):
    node, s = data["nodes"][n], ctx.series[n]
    split = M.M4.Baseline(seed=0).fit(node, ctx.data, cutoff)
    check_vectorised(s, split)
    cut = pd.Timestamp(cutoff).tz_localize(TZ)
    train = ne[(ne.node == n) & (ne.stop < cut)]
    ev_models = {name: EventModel(name, ctx.data, node).fit(train) for name in (E1, E2, E3, E4)}
    return {CURRENT: split.wet, C1: current_without_none(node, ctx.data, cutoff),
            SWI: M.SoilWaterIndex(0).fit(ctx, n, cutoff), C2: fit_all_days(s, split, cutoff, delay=False),
            C3: fit_all_days(s, split, cutoff, delay=True), **ev_models}, len(train)


def evaluate(data, ctx, ev, ne) -> pd.DataFrame:
    rows = []
    for n in M.NODES:
        node, s = data["nodes"][n], ctx.series[n]
        for first, last in FOLDS:
            a = pd.Timestamp(first).tz_localize(TZ)
            b = pd.Timestamp(last).tz_localize(TZ) + pd.Timedelta(days=1)
            test = ne[(ne.node == n) & (ne.start >= a) & (ne.start < b)]
            if test.empty:
                continue
            fits, n_train = fit_everything(data, ctx, ne, n, first)
            for r in test.itertuples():
                e = ev.iloc[r.event]
                room = max(r.before - node["floor"], 0.0)
                row = test.loc[[r.Index]]
                preds = {"no rise": 0.0,
                         CURRENT: predict_current(fits[CURRENT], e, r.before, ctx.data, node["floor"]),
                         C1: predict_current(fits[C1], e, r.before, ctx.data, node["floor"]),
                         C2: predict_all_days(s, fits[C2], e, room),
                         C3: predict_all_days(s, fits[C3], e, room)}
                d0, d1 = (t.tz_convert(TZ).tz_localize(None).normalize() for t in (e.start, e.stop))
                o, end = s.index(d0) - 1, min(s.index(d1), len(s.days) - 1)
                start_at = M.copy.copy(s)
                start_at.obs = s.obs.copy()
                start_at.obs[o] = r.before
                p = fits[SWI].predict(start_at, np.array([o]), end - o)[0]
                preds[SWI] = float(max(p[0] - p[1:].min(), 0.0))
                for name in (E1, E2, E3, E4):
                    preds[name] = float(fits[name].predict(row)[0])
                half = fits[E3].hours_to_half(r) if fits[E3].gain > 0 else np.nan
                kinds = {CURRENT: fits[CURRENT]["model"], C1: fits[C1]["model"], C2: fits[C2]["kind"],
                         C3: fits[C3]["kind"]}
                rows += [dict(node=n, event=r.event, day=str(d0.date()), mm=r.mm, before=r.before, obs=r.rise,
                              threshold=node["threshold"], model=m, pred=v, variant=kinds.get(m, ""),
                              train_events=n_train, obs_hours_to_half=r.hours_to_half,
                              pred_hours_to_half=half if m == E3 else np.nan) for m, v in preds.items()]
            print(f"  node {n} period {first}: {len(test)} test events, {n_train} training events", flush=True)
    return pd.DataFrame(rows)


def ratio(df: pd.DataFrame, model: str, base: str, weights: dict | None = None) -> float:
    """Geometric mean over nodes of RMSE(model) / RMSE(base)."""
    logs = []
    for _, g in df.groupby("node"):
        w = np.array([1 if weights is None else weights.get(e, 0) for e in g[g.model == model].event], float)
        se = {m: float((w * (g[g.model == m].pred - g[g.model == m].obs).to_numpy() ** 2).sum()) for m in (model, base)}
        if w.sum() == 0 or se[base] == 0 or se[model] == 0:
            continue
        logs.append(0.5 * np.log(se[model] / se[base]))
    return float(np.exp(np.mean(logs))) if logs else np.nan


def summary(pred: pd.DataFrame, draws: int = 4000) -> pd.DataFrame:
    pred = pred.sort_values(["node", "event"])
    events = sorted(pred.event.unique())
    rng = np.random.default_rng(0)
    boots = [dict(zip(*np.unique(rng.choice(events, len(events)), return_counts=True))) for _ in range(draws)]
    rows = []
    for m in ORDER:
        g = pred[pred.model == m]
        per = g.groupby("node").apply(lambda x: np.sqrt(np.mean((x.pred - x.obs) ** 2)), include_groups=False)
        row = {"model": m, "RMSE / no rise": ratio(pred, m, "no rise")}
        if m != CURRENT:
            b = [ratio(pred, m, CURRENT, w) for w in boots]
            lo, hi = np.nanpercentile(b, [2.5, 97.5])
            row["vs current (95 %)"] = f"{ratio(pred, m, CURRENT):.2f} ({lo:.2f}-{hi:.2f})"
        else:
            row["vs current (95 %)"] = "1.00"
        row.update({f"RMSE node {n}": per[n] for n in per.index})
        row["bias"] = float((g.pred - g.obs).mean())
        row["wetted-or-not"] = float(((g.pred > g.threshold) == (g.obs > g.threshold)).mean())
        rows.append(row)
    return pd.DataFrame(rows)


def figure(data, ev, ne, pred):
    """Every test-period event of at least 5 mm: hourly rain above, each node below."""
    pick = [i for i, e in enumerate(ev.itertuples())
            if e.mm >= 5 and e.start >= pd.Timestamp(FOLDS[0][0], tz=TZ) and (ne.event == i).any()]
    fig, axes = plt.subplots(4, len(pick), figsize=(3.2 * len(pick), 8.2), squeeze=False,
                             gridspec_kw={"height_ratios": [1, 1.4, 1.4, 1.4]})
    hourly = data["rain_min"].resample("1h").sum()
    for c, i in enumerate(pick):
        e = ev.iloc[i]
        a, b = e.start - pd.Timedelta("24h"), e.stop + pd.Timedelta("2h")
        for row, ax in enumerate(axes[:, c]):
            R.style(ax)
            ax.set_xlim(a.floor("h"), b)
            ax.axvspan(e.start, e.end, color=R.GREY, alpha=0.12, lw=0)
            ax.set_xticks([])
            if row == 0:
                h = hourly[a.floor("h"):b]
                ax.bar(h.index, h, width=1 / 24, color=R.BLUE, align="edge")
                ax.set_title(f"{e.start.tz_convert(TZ):%d %b}: {e.mm:.1f} mm over {e.duration_h:.0f} h",
                             fontsize=9, color=R.INK, loc="left")
                continue
            n = M.NODES[row - 1]
            raw = data["nodes"][n]["hourly_utc"][a:b]
            ax.plot(raw.index, raw, color=R.BLUE, lw=1.5)
            got = ne[(ne.node == n) & (ne.event == i)]
            if got.empty:
                ax.text(0.5, 0.5, "not scored: too little data",transform=ax.transAxes, ha="center", color=R.MUTED, fontsize=8.5)
                continue
            g = got.iloc[0]
            ax.hlines(g.before, a, e.start, color=R.INK, lw=1.6)
            ax.hlines(g.after, e.start, e.stop, color=R.ORANGE, lw=1.6)
            now = pred[(pred.node == n) & (pred.event == i) & (pred.model == CURRENT)]
            text = f"before {g.before:.0f}, after {g.after:.0f}\nrise {g.rise:.0f}"
            if len(now):
                text += f", current model {now.pred.iloc[0]:.0f}"
            ax.set_xlabel(text, fontsize=8, color=R.MUTED)
    axes[0, 0].set_ylabel("rain, mm/h", fontsize=8.5, color=R.MUTED)
    for row, n in enumerate(M.NODES, 1):
        axes[row, 0].set_ylabel(f"node {n}, raw (up = drier)", fontsize=8.5, color=R.MUTED)
    fig.suptitle("Rain events from 24 Aug (>= 5 mm). Shaded: rain. Black: median before. Orange: wettest 24 h median after.",
                 fontsize=10.5, color=R.INK, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.96))
    R.save(fig, "fig_events.png")


def main():
    data = load_dataset()
    ctx = M.Context(data, W.load_all(data)["zajezova"])
    out = ["# Wetting per rain event", "", "Written by events.py; rules in EVENT_RULE.md.", ""]
    for gap in (GAP_H, 12, 48):
        ev = rain_table(ctx.data["rain_min"], gap)
        ne = node_events(ev, data["nodes"])
        print(f"gap {gap} h: {len(ev)} rain events, {len(ne)} node-events", flush=True)
        pred = evaluate(data, ctx, ev, ne)
        tag = "" if gap == GAP_H else f"_gap{gap}"
        pred.to_csv(os.path.join(OUT, f"events_predictions{tag}.csv"), index=False)
        table = summary(pred)
        print(table.round(2).to_string(index=False))
        out += [f"## Scores, events split at {gap} h dry ({pred.event.nunique()} rain events, "
                f"{len(pred[pred.model == 'no rise'])} node-events)", "", R.md(table), ""]
        if gap == GAP_H:
            ev.to_csv(os.path.join(OUT, "events_rain.csv"), index=False)
            ne.to_csv(os.path.join(OUT, "events_nodes.csv"), index=False)
            figure(data, ev, ne, pred)
            used = pred[pred.variant != ""].drop_duplicates(["node", "train_events", "model", "variant"])
            print("\nvariants picked:\n", used.groupby(["model", "node"]).variant.agg(lambda v: " ".join(v)).to_string())
            frozen = {"frozen_on": "2026-11-26", "trained_on_data_to": data["end"],
                      "count_events_starting_after": "2026-11-27", "nodes": {}}
            for n in M.NODES:
                fits, n_train = fit_everything(data, ctx, ne, n, "2026-11-09")
                frozen["nodes"][n] = {"train_events": n_train, **{
                    k: (v.describe() if isinstance(v, EventModel) else v.params if k == SWI else v)
                    for k, v in fits.items()}}
            with open(os.path.join(OUT, "frozen_wetting.json"), "w") as f:
                json.dump(frozen, f, indent=1, default=float)
    show = rain_table(ctx.data["rain_min"])
    nodes = node_events(show, data["nodes"])
    lines = []
    for i, e in enumerate(show.itertuples()):
        row = {"onset": f"{e.start.tz_convert(TZ):%d.%m %H:%M}", "hours": round(e.duration_h, 1),
               "rain hours": e.rain_hours, "total mm": round(e.mm, 1), "median mm/h": round(e.median_mm_h, 2),
               "max mm/h": round(e.max_mm_h, 1)}
        for n in M.NODES:
            g = nodes[(nodes.node == n) & (nodes.event == i)]
            row[f"node {n} before>after (rise)"] = (
                "no data" if g.empty else f"{g.before.iloc[0]:.0f}>{g.after.iloc[0]:.0f} ({g.rise.iloc[0]:.0f})")
        lines.append(row)
    out += ["## The events (split at 24 h dry)", "", R.md(pd.DataFrame(lines)), "", "### Rain in each hour", ""]
    out += [f"- {e.start.tz_convert(TZ):%d.%m}: {e.hourly}" for e in show.itertuples()]
    with open(os.path.join(OUT, "events.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print("wrote outputs/events.md, fig_events.png, frozen_wetting.json")


if __name__ == "__main__":
    main()
