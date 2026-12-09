"""Wetting tested on the peak: how high does the sensor get after rain, and when?
Rules in PEAK_RULE.md.

    python hydrus_hourly.py      # once (~45 min, resumable)
    python peaks.py              -> outputs/peaks.md, peaks_predictions*.csv,
                                    peaks_nodes.csv, fig_peaks.png
    python peaks.py --no-hydrus  without the two HYDRUS-1D rows (writes nothing)
"""

from __future__ import annotations

import os
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import events as E  # noqa: E402
import hydrus as HYD  # noqa: E402
import hydrus_hourly as HH  # noqa: E402
import models as M  # noqa: E402
import report as R  # noqa: E402
import weather as W  # noqa: E402
from run_a import FOLDS, OUT, load_dataset  # noqa: E402

wetting, TZ = E.wetting, E.TZ
ASIS, REFIT, SWI = "current as is (24 h target)", "current refitted on peak", "SWI hourly"
H1, H2 = "HYDRUS-1D H1 (soil on events)", "HYDRUS-1D H2 (soil on all days)"
EVENT_MODELS = (E.E1, E.E2, E.E3, E.E4)
ORDER = ["no rise", ASIS, REFIT, E.E1, E.E2, E.E3, E.E4, SWI, H1, H2]
S_MAX = (2.0, 4.0, 7.0, 10.0, 15.0, 20.0, 30.0, 45.0, 60.0, 80.0)
T_HOURS = (1, 2, 4, 8, 16, 32, 64, 128, 256, 512)
NEAR = 0.9


# --- the target ------------------------------------------------------------------

def peak_of(hourly: pd.Series, start, stop, before: float) -> tuple[float, float]:
    """(peak rise, hours from onset to 90 % of it) or (nan, nan)."""
    level = hourly[start:stop].rolling("6h", center=True, min_periods=3).median().dropna()
    if level.empty:
        return np.nan, np.nan
    rise = max(before - float(level.min()), 0.0)
    if rise <= 0:
        return 0.0, np.nan
    first = level.index[before - level >= NEAR * rise][0]
    return rise, max((first - start).total_seconds() / 3600, 0.0)


def peak_events(ev, nodes) -> pd.DataFrame:
    ne = E.node_events(ev, nodes).rename(columns={"rise": "rise_24h"})
    got = [peak_of(nodes[r.node]["hourly_utc"], r.start, r.stop, r.before) for r in ne.itertuples()]
    ne["rise"], ne["peak_h"] = zip(*got)
    ne["responded"] = [r > nodes[n]["threshold"] for r, n in zip(ne.rise, ne.node)]
    return ne.dropna(subset=["rise"]).reset_index(drop=True)


def rain_clock(rain_min: pd.Series, e) -> float:
    """Hours from onset until 90 % of the event's rain has fallen."""
    r = rain_min[e.start:e.end].cumsum()
    return (r.index[r >= NEAR * r.iloc[-1]][0] - e.start).total_seconds() / 3600


def dry_noise(ev, nodes, hours: int = 56) -> pd.DataFrame:
    """The same measurement on back-to-back windows with no rain from 24 h before
    the onset to the window's end."""
    rows = []
    for n in M.NODES:
        hourly = nodes[n]["hourly_utc"]
        t = hourly.index[0] + pd.Timedelta("24h")
        while t + pd.Timedelta(hours=hours) < hourly.index[-1]:
            a, b = t, t + pd.Timedelta(hours=hours)
            wet = ((ev.start < b) & (ev.stop > a - pd.Timedelta("24h"))).any()
            pre = hourly[a - pd.Timedelta("24h"):a - pd.Timedelta("1s")].dropna()
            if not wet and len(pre) >= 6 and len(hourly[a:b].dropna()) >= 6:
                before = float(pre.median())
                rise, _ = peak_of(hourly, a, b, before)
                wettest = hourly[a:b].rolling(24, center=True, min_periods=12).median()
                rows.append({"node": n, "peak_rise": rise, "rise_24h": max(before - float(wettest.min()), 0.0),
                             "threshold": nodes[n]["threshold"]})
            t = b if not wet else t + pd.Timedelta("6h")
    return pd.DataFrame(rows).dropna()


# --- models --------------------------------------------------------------------------

def current_on_peak(node, data, cutoff: str) -> dict:
    """The current model's events, variants and selection; only the observed
    drop is replaced by the peak drop."""
    real = wetting.measure_responses

    def on_peak(hourly, events, threshold, blocked=()):
        resp = real(hourly, events, threshold, blocked)
        if resp.empty:
            return resp
        drops = [peak_of(hourly, r.start, r.start + pd.Timedelta(hours=r.window_h), r.x_before)[0]
                 for r in resp.itertuples()]
        drops = np.nan_to_num(np.array(drops))
        resp["responded"] = drops > threshold
        resp["drop"] = np.where(resp.responded, drops, 0.0)
        return resp

    wetting.measure_responses = on_peak
    try:
        return E.current_fit(node, data, cutoff)
    finally:
        wetting.measure_responses = real


def swi_hourly_features(data, ev) -> tuple[np.ndarray, np.ndarray]:
    """Per (s_max, T) and event: filter rise and hours to 90 % of it."""
    rain = data["rain_h"].fillna(0.0)
    et = data["et_h"].reindex(rain.index).fillna(0.0).to_numpy()
    shapes = [(s, t) for s in S_MAX for t in T_HOURS]
    s_max, T = (np.array(x, float) for x in zip(*shapes))
    k = 1 - np.exp(-1 / T)
    bucket, swi = np.zeros(len(shapes)), np.zeros(len(shapes))
    track = np.zeros((len(shapes), len(rain)))
    for i, r in enumerate(rain.to_numpy()):
        bucket = np.clip(bucket + r - et[i], 0.0, s_max)
        swi = swi + (bucket / s_max - swi) * k
        track[:, i] = swi
    return series_features(track, rain.index, ev, measure="max")


def series_features(track: np.ndarray, index, ev, measure: str) -> tuple[np.ndarray, np.ndarray]:
    """track (members, hours) -> rise and time per (member, event).
    measure "max": a wetness filter, rise = highest value - value at onset.
    measure "sensor": water content, measured like the sensor reading (median of
    the 24 h before, then the highest centred 6 h median in the window)."""
    rise = np.zeros((len(track), len(ev)))
    when = np.full((len(track), len(ev)), np.nan)
    for j, e in enumerate(ev.itertuples()):
        a, b = index.searchsorted(e.start.floor("h")), index.searchsorted(e.stop.floor("h"), side="right")
        if b - a < 3:
            continue
        window = track[:, a:b]
        if measure == "sensor":
            before = np.median(track[:, max(a - 24, 0):a], axis=1)
            # centred 6 h median with at least 3 values, as peak_of does on readings
            window = np.stack([np.median(window[:, max(i - 3, 0):i + 3], axis=1)
                               for i in range(window.shape[1])], axis=1)
        else:
            before = track[:, a - 1] if a else track[:, 0]
        up = window - before[:, None]
        best = np.maximum(up.max(axis=1), 0.0)
        rise[:, j] = np.nan_to_num(best, nan=0.0)
        hours = np.array([(t - e.start).total_seconds() / 3600 for t in index[a:b]])
        first = np.argmax(up >= NEAR * best[:, None], axis=1)
        when[:, j] = np.where(best > 0, np.maximum(hours[first], 0.0), np.nan)
    return rise, when


GAINS = {SWI: np.linspace(0.0, 4000.0, 801), H1: np.r_[0.0, np.geomspace(50.0, 30000.0, 400)]}


def fit_member(rise: np.ndarray, train: pd.DataFrame, floor: float, gains: np.ndarray) -> tuple[int, float]:
    """The (member, gain) with the lowest squared error on the training events."""
    if len(train) < 3:
        return 0, 0.0
    th = rise[:, train.event.to_numpy()]
    obs, room = train.rise.to_numpy(), np.maximum(train.before.to_numpy() - floor, 0.0)
    loss = np.stack([((np.minimum(g * th, room) - obs) ** 2).mean(axis=1) for g in gains], axis=1)
    i, j = np.unravel_index(np.argmin(loss), loss.shape)
    return int(i), float(gains[j])


def daily_theta(theta: np.ndarray, index, days) -> np.ndarray:
    """Local-day means of hourly water content, on a node's day axis."""
    local = index.tz_convert(TZ).tz_localize(None).normalize()
    out = np.full((len(theta), len(days)), np.nan)
    for k, day in enumerate(days):
        sel = local == day
        if sel.any():
            out[:, k] = theta[:, sel].mean(axis=1)
    return out


def best_soil_all_days(s, daily: np.ndarray, cutoff: str) -> int:
    """Part A's soil choice: lowest 1-14 day forecast loss before the cutoff."""
    model = M.Hydrus1D(0, refine=False)
    origins, obs = M.M4.train_pairs(s, M.cut_index(s, cutoff))
    mask, target = ~np.isnan(obs), np.nan_to_num(obs)
    loss = np.full(len(daily), np.inf)
    ok = np.where(~np.isnan(daily).all(axis=1))[0]
    for a in range(0, len(ok), 200):
        part = ok[a:a + 200]
        loss[part] = model.best_gain(s, daily[part], origins, mask, target)[0]
    return int(np.argmin(loss))


# --- evaluation --------------------------------------------------------------------

def evaluate(data, ctx, ev, ne, hyd) -> pd.DataFrame:
    swi_rise, swi_when = swi_hourly_features(ctx.data, ev)
    if hyd is not None:
        hyd_rise, hyd_when = series_features(hyd["theta"], ctx.data["rain_h"].index, ev, measure="sensor")
    clock = [rain_clock(ctx.data["rain_min"], e) for e in ev.itertuples()]
    rows = []
    for n in M.NODES:
        node, s = data["nodes"][n], ctx.series[n]
        floor = node["floor"]
        for first, last in FOLDS:
            a = pd.Timestamp(first).tz_localize(TZ)
            b = pd.Timestamp(last).tz_localize(TZ) + pd.Timedelta(days=1)
            test = ne[(ne.node == n) & (ne.start >= a) & (ne.start < b)]
            if test.empty:
                continue
            train = ne[(ne.node == n) & (ne.stop < a)]
            asis = E.current_fit(node, ctx.data, first)
            refit = current_on_peak(node, ctx.data, first)
            event_models = {m: E.EventModel(m, ctx.data, node).fit(train) for m in EVENT_MODELS}
            swi_i, swi_g = fit_member(swi_rise, train, floor, GAINS[SWI])
            members = {SWI: (swi_rise, swi_when, swi_i, swi_g)}
            if hyd is not None:
                i, g = fit_member(hyd_rise, train, floor, GAINS[H1])
                members[H1] = (hyd_rise, hyd_when, i, g)
                i = best_soil_all_days(s, hyd["daily"][n], first)
                members[H2] = (hyd_rise, hyd_when, i, fit_member(hyd_rise[[i]], train, floor, GAINS[H1])[1])
            for r in test.itertuples():
                e, room = ev.iloc[r.event], max(r.before - floor, 0.0)
                row = test.loc[[r.Index]]
                preds = {"no rise": (0.0, np.nan),
                         ASIS: (E.predict_current(asis, e, r.before, ctx.data, floor), np.nan),
                         REFIT: (E.predict_current(refit, e, r.before, ctx.data, floor), np.nan)}
                for m, model in event_models.items():
                    value = float(model.predict(row)[0])
                    if m == E.E3:
                        t = model.hours_to_90(r) if model.gain > 0 else np.nan
                    elif m == E.E2:
                        t = overflow_clock(ctx.data, model.shape, r) if model.gain > 0 else np.nan
                    else:
                        t = clock[r.event]
                    preds[m] = (value, t)
                for m, (rise, when, i, g) in members.items():
                    preds[m] = (float(min(g * rise[i, r.event], room)), float(when[i, r.event]))
                variant = {ASIS: asis["model"], REFIT: refit["model"]}
                rows += [dict(node=n, event=r.event, day=str(r.start.tz_convert(TZ).date()), mm=r.mm,
                              before=r.before, obs=r.rise, obs_h=r.peak_h, clock_h=clock[r.event],
                              threshold=node["threshold"], model=m, pred=v, pred_h=t if v > 0 else np.nan,
                              variant=variant.get(m, ""), soil=members[m][2] if m in (H1, H2) else -1,
                              gain=members[m][3] if m in members else np.nan,
                              train_events=len(train)) for m, (v, t) in preds.items()]
            print(f"  node {n} period {first}: {len(test)} test, {len(train)} training events", flush=True)
    return pd.DataFrame(rows)


def overflow_clock(data, s_top, r) -> float:
    """E2's timing: when 90 % of the water passing the top layer has passed."""
    over = wetting.store_overflow(data["rain_h"], data["et_h"], float(s_top))[r.start.floor("h"):r.stop.floor("h")]
    total = over.cumsum()
    if total.empty or total.iloc[-1] <= 0:
        return np.nan
    first = total.index[total >= NEAR * total.iloc[-1]][0]
    return max((first - r.start).total_seconds() / 3600, 0.0)


def hours_to_90(self, row) -> float:
    """E3's timing: when 90 % of the window's predicted arrival is in."""
    over = self.overflow[round(float(self.shape[0]), 3)][row.start.floor("h"):row.stop.floor("h")]
    times = pd.date_range(row.start, row.stop, freq="1h")
    arrived = np.array([(over.to_numpy() * (1 - np.exp(-np.maximum(
        np.asarray((t - over.index).total_seconds()) / 3600, 0) / self.shape[1]))).sum() for t in times])
    if arrived[-1] <= 0:
        return np.nan
    return float(np.argmax(arrived >= NEAR * arrived[-1]))


E.EventModel.hours_to_90 = hours_to_90


def summary(pred: pd.DataFrame, models: list, draws: int = 4000) -> pd.DataFrame:
    pred = pred.sort_values(["node", "event"])
    events = sorted(pred.event.unique())
    rng = np.random.default_rng(0)
    boots = [dict(zip(*np.unique(rng.choice(events, len(events)), return_counts=True))) for _ in range(draws)]
    rows = []
    for m in models:
        g = pred[pred.model == m]
        per = g.groupby("node").apply(lambda x: np.sqrt(np.mean((x.pred - x.obs) ** 2)), include_groups=False)
        row = {"model": m, "RMSE / no rise": E.ratio(pred, m, "no rise")}
        if m == E.E1:
            row["vs E1 (95 %)"] = "1.00"
        else:
            b = [E.ratio(pred, m, E.E1, w) for w in boots]
            lo, hi = np.nanpercentile(b, [2.5, 97.5])
            row["vs E1 (95 %)"] = f"{E.ratio(pred, m, E.E1):.2f} ({lo:.2f}-{hi:.2f})"
        row.update({f"RMSE node {n}": per[n] for n in per.index})
        row["bias"] = float((g.pred - g.obs).mean())
        rows.append(row)
    return pd.DataFrame(rows)


def timing(pred: pd.DataFrame) -> pd.DataFrame:
    """Responded events only. "rain clock, same events" is the baseline on
    exactly the events that model gave a time for."""
    rows = []
    for m in (E.E2, E.E3, SWI, H1, H2):
        g = pred[(pred.model == m) & (pred.obs > pred.threshold)]
        if g.empty:
            continue
        have = g.dropna(subset=["pred_h"])
        err, base = (have.pred_h - have.obs_h).abs(), (have.clock_h - have.obs_h).abs()
        rows.append({"model": m, "responded events": len(g), "with a predicted time": len(have),
                     "median error h": float(err.median()), "within 3 h": int((err <= 3).sum()),
                     "rain clock, same events: median error h": float(base.median()),
                     "rain clock: within 3 h": int((base <= 3).sum())})
    g = pred[(pred.model == "no rise") & (pred.obs > pred.threshold)]
    err = (g.clock_h - g.obs_h).abs()
    rows.append({"model": "rain clock, all", "responded events": len(g), "with a predicted time": len(g),
                 "median error h": float(err.median()), "within 3 h": int((err <= 3).sum())})
    return pd.DataFrame(rows)


def figure(pred: pd.DataFrame, models: list):
    """Predicted against observed peak rise, one panel per model."""
    shown = [m for m in models if m != "no rise"]
    cols = 3
    rows = int(np.ceil(len(shown) / cols))
    fig, axes = plt.subplots(rows, cols, figsize=(10, 3.2 * rows), squeeze=False, sharex=True, sharey=True)
    top = 1.05 * max(pred.obs.max(), pred.pred.max())
    marks = {1: ("o", R.BLUE), 4: ("s", R.ORANGE), 5: ("^", R.AQUA)}
    for ax, m in zip(axes.flat, shown):
        R.style(ax)
        ax.plot([0, top], [0, top], color=R.GREY, lw=1)
        for n, (marker, colour) in marks.items():
            g = pred[(pred.model == m) & (pred.node == n)]
            ax.scatter(g.obs, g.pred, s=28, marker=marker, color=colour, label=f"node {n}", zorder=3)
        ax.set_title(f"{m}: {E.ratio(pred, m, 'no rise'):.2f}", fontsize=9, color=R.INK, loc="left")
        ax.set_xlim(-30, top)
        ax.set_ylim(-30, top)
    for ax in axes.flat[len(shown):]:
        ax.axis("off")
    for ax in axes[:, 0]:
        ax.set_ylabel("predicted peak rise, counts", fontsize=8.5, color=R.MUTED)
    for ax in axes[-1]:
        ax.set_xlabel("observed peak rise, counts", fontsize=8.5, color=R.MUTED)
    axes[0, 0].legend(frameon=False, fontsize=8)
    fig.suptitle("Peak rise after rain, walk-forward. On the line = correct. Title: RMSE / 'no rise'.",
                 fontsize=10.5, color=R.INK, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    R.save(fig, "fig_peaks.png")


def main(use_hydrus: bool):
    data = load_dataset()
    ctx = M.Context(data, W.load_all(data)["zajezova"])
    hyd = None
    if use_hydrus:
        theta, soils = HH.library(ctx.data, build=False)
        index = ctx.data["rain_h"].index
        hyd = {"theta": theta, "soils": soils,
               "daily": {n: daily_theta(theta, index, ctx.series[n].days) for n in M.NODES}}
        print(f"HYDRUS library: {len(theta)} soils, {int(np.isnan(theta).any(1).sum())} failed runs", flush=True)
    models = [m for m in ORDER if use_hydrus or m not in (H1, H2)]
    out = ["# Wetting peak per rain event", "", "Written by peaks.py; rules in PEAK_RULE.md.", ""]
    if use_hydrus:
        out += [f"HYDRUS library: {len(theta)} soils, {int(np.isnan(theta).any(1).sum())} failed runs.", ""]
    for gap in (E.GAP_H, 12, 48):
        ev = E.rain_table(ctx.data["rain_min"], gap)
        ne = peak_events(ev, data["nodes"])
        pred = evaluate(data, ctx, ev, ne, hyd)
        table, times = summary(pred, models), timing(pred)
        print(f"\ngap {gap} h\n{table.round(2).to_string(index=False)}\n{times.round(1).to_string(index=False)}")
        out += [f"## Events split at {gap} h dry ({pred.event.nunique()} rain events, "
                f"{len(pred[pred.model == 'no rise'])} node-events)", "", "### Peak height", "", R.md(table), "",
                "### Peak time (hours)", "", R.md(times), ""]
        if not use_hydrus:
            continue
        tag = "" if gap == E.GAP_H else f"_gap{gap}"
        pred.to_csv(os.path.join(OUT, f"peaks_predictions{tag}.csv"), index=False)
        if gap == E.GAP_H:
            ne.to_csv(os.path.join(OUT, "peaks_nodes.csv"), index=False)
            figure(pred, models)
            wide = pred[pred.model.isin([E.E4, H1, H2]) & (pred.obs > pred.threshold)]
            print("\nper event\n", wide.pivot_table(index=["day", "node", "obs", "obs_h"], columns="model",
                                                     values=["pred", "pred_h"]).round(0).to_string())
            chosen = pred[pred.model.isin([H1, H2])].drop_duplicates(["model", "node", "train_events"])
            lines = []
            for c in chosen.itertuples():
                soil = dict(zip(HYD.BOUNDS, hyd["soils"][c.soil]))
                lines.append({"model": c.model, "node": c.node, "training events": c.train_events,
                              "soil": c.soil, "gain": c.gain, **soil})
            soils_table = pd.DataFrame(lines)
            print("\nchosen soils\n", soils_table.round(3).to_string(index=False))
            noise = dry_noise(ev, data["nodes"])
            noise = noise.groupby("node").apply(lambda x: pd.Series({
                "dry windows": len(x), "median peak rise": x.peak_rise.median(),
                "90th percentile": x.peak_rise.quantile(0.9),
                "share above threshold": (x.peak_rise > x.threshold).mean(),
                "median 24 h rise": x.rise_24h.median(), "threshold": x.threshold.iloc[0]}),
                include_groups=False).reset_index()
            print("\nrain-free windows\n", noise.round(2).to_string(index=False))
            noise_text = ["## Noise check: the same measurement without rain", "", R.md(noise), "",
                          "## Soils HYDRUS chose", "", R.md(soils_table), ""]
    if use_hydrus:
        with open(os.path.join(OUT, "peaks.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(out + noise_text) + "\n")
        print("wrote outputs/peaks.md, fig_peaks.png")


if __name__ == "__main__":
    main("--no-hydrus" not in sys.argv)
