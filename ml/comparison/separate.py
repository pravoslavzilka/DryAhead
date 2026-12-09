"""Drying and wetting evaluated separately: they are different models.

DRYING  "from today's reading and the coming weather, where does the fall curve
        go?" Rain is switched off from the origin day on. Every competitor is
        trained on drying segments (the split model's drying half is made for
        that). Origins and targets lie inside one rain-free segment, 1-28 days
        ahead. The segments are cut by the sensor, i.e. known only afterwards.

WETTING "this much rain falls: how much wetter does the sensor get?" The size
        of the rise only; none of these predicts its timing.
  W1    the wetting model's own target (option_one/wetting.py: fall of the 24 h
        median within 48 h), its variants against simple rules, scored two ways
        leave-one-event-out   as option_one scores it (trains on later events)
        walk-forward          trains only on events that had ended before
        walk-forward is repeated with the ECMWF rain forecast of the day before
  W2    every full model of part A on a common daily target

    python separate.py      -> outputs/dry_*.csv, wet_*.csv, lookback.csv,
                               separate.md, fig_dry_curves.png, fig_wet.png
"""

from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import models as M  # noqa: E402
import report as R  # noqa: E402
import weather as W  # noqa: E402
from run_a import FOLDS, OUT, forecast_weather, load_dataset  # noqa: E402

drydown, wetting = M.M4.drydown, M.M4.wetting
LOCAL_TZ = M.C1.LOCAL_TZ
DRY_H = 28
DRY_SHOW = (1, 3, 7, 14, 21, 28)
DRY_NAMES = {M.MAIN: "your drying model"}
FIRST_TEST = pd.Timestamp(FOLDS[0][0])


def context(data, sources):
    return M.Context(data, sources["zajezova"])


def et_scale(sources, before: str) -> float:
    om = sources["openmeteo"]["daily"].et0_mm["2026-07-01":pd.Timestamp(before) - pd.Timedelta(days=1)]
    return float(om.pipe(lambda x: sources["zajezova"]["daily"].et0_mm.reindex(x.index).sum() / x.sum()))


# --- drying ------------------------------------------------------------------------

class DriftDry:
    def fit(self, ctx, node_id, cutoff):
        segs = clipped(ctx.data["nodes"][node_id]["segments"], cutoff)
        self.rate = drydown.mean_daily_drift(segs)
        return self

    def predict(self, s, origins, H):
        return s.obs[origins][:, None] + self.rate * np.arange(H + 1)[None, :]


class DryingModel:
    """The drying half of the split model: option_one/drydown.py, one rate."""

    def __init__(self, seed=0):
        self.seed = seed

    def fit(self, ctx, node_id, cutoff):
        node = ctx.data["nodes"][node_id]
        p = drydown.fit(clipped(node["segments"], cutoff), ctx.data["weather"], node["air"], node["water"],
                        split=False, seed=self.seed, maxiter=300, popsize=20)["params"]
        m = M.M4.Baseline(seed=self.seed)
        m.s, m.dry, m.wet, m.scale = ctx.series[node_id], p, {"model": "none"}, 1.0
        self.m, self.params = m, p
        return self

    def predict(self, s, origins, H):
        self.m.s = s
        return self.m.predict(np.asarray(origins), H, rain_on=False)


def clipped(segments, cutoff):
    """Training segments: only days strictly before the cutoff."""
    out = [g[:pd.Timestamp(cutoff) - pd.Timedelta(days=1)] for g in segments]
    return [g for g in out if g.notna().sum() >= drydown.MIN_SEGMENT_DAYS]


def dry_models() -> dict:
    swi, fao, hyd = M.SoilWaterIndex(0), M.FaoBucket(0), M.Hydrus1D(0)
    for m in (swi, fao, hyd):
        m.pairs = M.M4.Unified.segment_pairs
    sar, gbm = M.Sarimax(0), M.Boosting(True, 0)
    sar.drying_only = gbm.drying_only = True
    return {"persistence": M.Persistence(), "average drift": DriftDry(), "exponential drydown": M.ExpDrydown(0),
            "soil water index": swi, "FAO-56 bucket": fao, "HYDRUS-1D": hyd, "SARIMAX": sar,
            "GBM + forecast weather": gbm, M.MAIN: DryingModel(0)}


def rain_off(s, origin: int, forecast=None):
    """No rain from the origin day on; optionally forecast ET0 for those days."""
    out = M.splice(s, origin, forecast) if forecast is not None else M.copy.copy(s)
    rain = out.rain_step.copy()
    rain[origin:] = 0.0
    out.rain_step = rain
    return out


def dry_job(args):
    node_id, first, last = args
    data = load_dataset()
    sources = W.load_all(data)
    ctx = context(data, sources)
    s = ctx.series[node_id]
    origins = []  # (origin, last day of its segment)
    for g in data["nodes"][node_id]["segments"]:
        a, b = s.index(g.index[0]), s.index(g.index[-1])
        origins += [(o, b) for o in range(max(a, s.index(first)), min(b, s.index(last) + 1)) if not np.isnan(s.obs[o])]
    if not origins:
        return []
    scale = et_scale(sources, first)
    rows = []
    for name, model in dry_models().items():
        model.fit(ctx, node_id, first)
        for o, end in origins:
            cases = {"observed": rain_off(s, o)}
            fc = forecast_weather(str(s.days[o].date()))
            fc["et0_mm"] *= scale
            cases["forecast"] = rain_off(s, o, fc)
            for kind, series in cases.items():
                H = min(DRY_H if kind == "observed" else 14, end - o)
                if name.startswith("GBM"):
                    H = min(H, 14)
                pred = model.predict(series, np.array([o]), H)[0]
                rows += [dict(node=node_id, fold=first, model=name, weather=kind, origin=s.days[o],
                              target=s.days[o + h], h=h, x0=float(s.obs[o]), obs=float(s.obs[o + h]),
                              pred=float(pred[h])) for h in range(1, H + 1) if not np.isnan(s.obs[o + h])]
    print(f"  drying: node {node_id} period {first} done", flush=True)
    return rows


# --- wetting: its own target ------------------------------------------------------------

WET_RULES = ["no response", "mean past rise", "linear (gain x rain)", "threshold", "store",
             "your wetting model (variant chosen on training events)"]


def node_responses(node, data):
    """option_one's measured response to each station rain event."""
    rain_min = data["rain_min"]
    events = wetting.rain_events(rain_min[rain_min.index >= pd.Timestamp(node["start"], tz=LOCAL_TZ)])

    def rain_during(w):
        until = w["peak"] + pd.Timedelta("24h" if w.get("slow") else "1h")
        return rain_min[w["onset"].tz_convert("UTC") - pd.Timedelta("18h"):until.tz_convert("UTC")].sum()

    blocked = [(w["onset"].tz_convert("UTC"),
                (w["peak"] + pd.Timedelta("24h" if w.get("slow") else "0h")).tz_convert("UTC"))
               for w in node["wettings"] if rain_during(w) < wetting.MIN_EVENT_MM]
    return wetting.measure_responses(node["hourly_utc"], events, node["threshold"], blocked).reset_index(drop=True)


def wet_predictions(resp, train, test: int, rain_h, et_h, floor, test_rain=None):
    """Predicted rise of event `test` from the events in the boolean mask
    `train`. test_rain = (event mm, hourly rain) replaces the test event's rain."""
    tr = resp[train].reset_index(drop=True)
    one = resp.iloc[[test]].copy()
    if test_rain is not None:
        one["mm"] = test_rain[0]
    enough = len(tr) >= 3 and tr.responded.sum() >= 2  # same rule as the deployed design
    out = {"no response": 0.0, "mean past rise": float(tr["drop"].mean()) if len(tr) else 0.0}
    scores = {}
    for name, key in (("linear (gain x rain)", "linear"), ("threshold", "threshold"), ("store", "store")):
        if not enough:
            out[name] = 0.0
            continue
        fit = wetting.fit(wetting.Predictor(key, tr, rain_h, et_h, floor), tr["drop"].to_numpy())
        out[name] = float(wetting.Predictor(key, one, test_rain[1] if test_rain else rain_h, et_h, floor)(fit)[0])
        if key != "threshold":
            pred = wetting.Predictor(key, tr, rain_h, et_h, floor)
            scores[name] = float(np.mean((wetting.leave_one_out(pred, tr["drop"].to_numpy()) - tr["drop"]) ** 2))
    if enough:
        scores["no response"] = float(np.mean(tr["drop"] ** 2))
        best = min(scores, key=scores.get)
    else:
        best = "no response"
    out[WET_RULES[-1]] = out[best]
    return out, best


def wet_own_target(data, sources) -> pd.DataFrame:
    rows = []
    rain_h, et_h = data["rain_h"], data["et_h"]
    for n in M.NODES:
        node = data["nodes"][n]
        resp = node_responses(node, data)
        for i, e in enumerate(resp.itertuples()):
            d0 = e.start.tz_convert(LOCAL_TZ).tz_localize(None).normalize()
            d1 = e.end.tz_convert(LOCAL_TZ).tz_localize(None).normalize()
            cases = [("leave-one-event-out", np.arange(len(resp)) != i, None)]
            if d0 >= FIRST_TEST:
                past = (resp.end + wetting.RESPONSE_WINDOW < e.start).to_numpy()
                cases.append(("walk-forward", past, None))
                run = os.path.join(M.HERE, "data", "raw", f"run_ecmwf_{(d0 - pd.Timedelta(days=1)).date()}.json")
                if os.path.exists(run):
                    fc = forecast_weather(str((d0 - pd.Timedelta(days=1)).date())).rain_mm[d0:d1]
                    mod = rain_h.copy()
                    day = mod.index.tz_convert(LOCAL_TZ).tz_localize(None).normalize()
                    for d, mm in fc.items():
                        mod[day == d] = mm / 24
                    cases.append(("walk-forward, ECMWF rain forecast", past, (float(fc.sum()), mod)))
            for protocol, train, test_rain in cases:
                preds, best = wet_predictions(resp, train, i, rain_h, et_h, node["floor"], test_rain)
                for rule, p in preds.items():
                    rows.append(dict(node=n, protocol=protocol, model=rule, event=str(d0.date()), mm=e.mm,
                                     mm_used=test_rain[0] if test_rain else e.mm, obs=e.drop, pred=p,
                                     responded=bool(e.responded), threshold=node["threshold"],
                                     train_events=int(train.sum()), chosen=best))
    return pd.DataFrame(rows)


# --- wetting: every full model on one daily target --------------------------------------

def wet_job(args):
    node_id, first, last = args
    data = load_dataset()
    sources = W.load_all(data)
    ctx = context(data, sources)
    s = ctx.series[node_id]
    rain_min = data["rain_min"]
    ev = wetting.rain_events(rain_min[rain_min.index >= pd.Timestamp("2026-07-01", tz=LOCAL_TZ)])
    cases = []
    for e in ev[ev.mm >= 1.0].itertuples():
        d0 = e.start.tz_convert(LOCAL_TZ).tz_localize(None).normalize()
        d1 = e.end.tz_convert(LOCAL_TZ).tz_localize(None).normalize() + pd.Timedelta(days=2)
        if not pd.Timestamp(first) <= d0 <= pd.Timestamp(last):
            continue
        o, end = s.index(d0) - 1, min(s.index(d1), len(s.days) - 1)
        if o < 0 or np.isnan(s.obs[o]) or end - o < 2 or np.all(np.isnan(s.obs[o + 1:end + 1])):
            continue
        valid = np.where(~np.isnan(s.obs[o + 1:end + 1]))[0] + 1
        cases.append((str(d0.date()), e.mm, o, end - o, valid, max(s.obs[o] - np.min(s.obs[o + valid]), 0.0)))
    if not cases:
        return []
    rows = []
    for name, model in M.build(0).items():
        if name in M.NO_WEATHER:  # none of them can produce a rise
            continue
        model.fit(ctx, node_id, first)
        for day, mm, o, H, valid, observed in cases:
            p = model.predict(s, np.array([o]), H)[0]
            rows.append(dict(node=node_id, fold=first, model=name, event=day, mm=mm, obs=observed,
                             pred=float(max(p[0] - np.min(p[valid]), 0.0)), threshold=data["nodes"][node_id]["threshold"]))
    for day, mm, o, H, valid, observed in cases:
        rows.append(dict(node=node_id, fold=first, model="no response", event=day, mm=mm, obs=observed, pred=0.0,
                         threshold=data["nodes"][node_id]["threshold"]))
    print(f"  wetting: node {node_id} period {first} done", flush=True)
    return rows


# --- tables ------------------------------------------------------------------------------

def dry_tables(df: pd.DataFrame) -> list[str]:
    out = []
    for kind, label in (("observed", "weather as measured"), ("forecast", "ECMWF forecast ET0 of the origin day")):
        part = df[df.weather == kind]
        short = part[part.h <= 14]
        sc = R.Scores(short)
        t = sc.table()[["model", "score 1-14 d", "95 % interval", "vs split model", "1 d", "3 d", "7 d", "14 d"]
                       + [f"node {n}" for n in sc.nodes]].replace(DRY_NAMES)
        t = t.rename(columns={"vs split model": "vs your drying model"})
        out += [f"## Drying, {label}: RMSE / persistence ({len(sc.index)} forecasts per model)", "", R.md(t), ""]
        counts = []
        for h in DRY_SHOW:
            g = part[(part.h == h) & ~part.model.str.startswith("GBM" if h > 14 else "\0")]
            if g.empty:
                continue
            r = g.groupby(["node", "model"]).apply(lambda x: np.sqrt(np.mean((x.pred - x.obs) ** 2)), include_groups=False)
            size = g[g.model == "persistence"].groupby("node").size()
            for node in size.index:
                row = {"days ahead": h, "node": node, "forecasts": int(size[node]),
                       "typical true change (median counts)": float(
                           (g[(g.model == "persistence") & (g.node == node)].pipe(lambda x: x.obs - x.pred)).abs().median())}
                row.update({DRY_NAMES.get(m, m): r[(node, m)] for m in M.NAMES if (node, m) in r.index})
                counts.append(row)
        out += [f"### Drying RMSE in raw counts, {label}", "", R.md(pd.DataFrame(counts).fillna(np.nan), 1), ""]
    month = df[(df.weather == "observed") & (df.h <= 14)].copy()
    month["month"] = month.target.dt.strftime("%Y-%m")
    by = {}
    for m, g in month.groupby("month"):
        sc = R.Scores(g)
        col = pd.Series(sc.score(), index=sc.models)
        col["(forecasts)"] = len(sc.index)
        col["(nodes)"] = len(sc.nodes)
        by[m] = col
    out += ["## Drying by month of the target day, 1-14 days, measured weather", "",
            R.md(pd.DataFrame(by).reset_index().rename(columns={"index": "model"}).replace(DRY_NAMES)), ""]
    return out


def wet_summary(df: pd.DataFrame, order) -> pd.DataFrame:
    df = df.assign(err=df.pred - df.obs, hit=(df.pred > df.threshold) == (df.obs > df.threshold))
    per = df.groupby(["model", "node"]).agg(rmse=("err", lambda e: np.sqrt(np.mean(e ** 2))), n=("err", "size"))
    pooled = df.groupby("model").agg(mae=("err", lambda e: e.abs().mean()), bias=("err", "mean"),
                                     hit=("hit", "mean"), n=("err", "size"))
    rows = []
    for m in [m for m in order if m in pooled.index]:
        base = per.loc["no response"].rmse
        row = {"model": m, "RMSE / no response": float(np.exp(np.log(per.loc[m].rmse / base).mean())),
               "mean abs error": pooled.mae[m], "bias": pooled.bias[m], "wetted-or-not correct": pooled.hit[m],
               "events": int(pooled.n[m])}
        for node in per.loc[m].index:
            row[f"RMSE node {node} (n={int(per.loc[(m, node)].n)})"] = per.loc[(m, node)].rmse
        rows.append(row)
    return pd.DataFrame(rows).sort_values("RMSE / no response")


def lookback(data) -> pd.DataFrame:
    """What each test period's models had to learn from."""
    rows = []
    resp = {n: node_responses(data["nodes"][n], data) for n in M.NODES}
    for first, _ in FOLDS:
        cut = pd.Timestamp(first)
        row = {"test period from": first, "days since 1 Jul": (cut - pd.Timestamp("2026-07-01")).days}
        for n in M.NODES:
            row[f"node {n} drying days"] = int(sum(g.notna().sum() for g in clipped(data["nodes"][n]["segments"], first)))
            past = resp[n][resp[n].end + wetting.RESPONSE_WINDOW < cut.tz_localize(LOCAL_TZ)]
            row[f"node {n} rain events (responded)"] = f"{len(past)} ({int(past.responded.sum())})"
        rows.append(row)
    return pd.DataFrame(rows)


# --- figures ----------------------------------------------------------------------------

def fig_dry_curves(data, sources):
    """Each test-period drying spell forecast once from its first day, by a model
    trained only on earlier data."""
    ctx = context(data, sources)
    fig, axes = plt.subplots(len(M.NODES), 1, figsize=(10, 8), sharex=True)
    for ax, n in zip(axes, M.NODES):
        R.style(ax)
        s = ctx.series[n]
        obs = pd.Series(s.obs, index=s.days)[FIRST_TEST - pd.Timedelta(days=3):]
        ax.plot(obs.index, obs, color=R.BLUE, lw=2, label="sensor")
        labelled = False
        for g in data["nodes"][n]["segments"]:
            g = g[FIRST_TEST:]
            g = g[g.first_valid_index():] if g.first_valid_index() is not None else g[:0]
            if g.notna().sum() < 3:
                continue
            o, end = s.index(g.index[0]), s.index(g.index[-1])
            cut = str(g.index[0].date())
            try:
                model = DryingModel(0).fit(ctx, n, cut)
            except ValueError:
                continue
            H = end - o
            days = s.days[o:end + 1]
            ax.plot(days, model.predict(rain_off(s, o), np.array([o]), H)[0], color=R.ORANGE, lw=2,
                    label=None if labelled else "your drying model, measured weather")
            fc = forecast_weather(cut)
            fc["et0_mm"] *= et_scale(sources, cut)
            h14 = min(H, 14)
            ax.plot(days[:h14 + 1], model.predict(rain_off(s, o, fc), np.array([o]), h14)[0], color=R.AQUA, lw=2,
                    ls=(0, (4, 2)), label=None if labelled else "your drying model, ECMWF forecast (14 d)")
            ax.plot(days, np.full(len(days), s.obs[o]), color=R.GREY, lw=1.3, ls=(0, (1, 2)),
                    label=None if labelled else "persistence")
            labelled = True
        ax.set_title(f"Node {n}: raw counts (up = drier). Each rain-free spell forecast once, from its first day",
                     fontsize=9.5, color=R.INK, loc="left")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, fontsize=8.5, ncol=4, loc="lower center", labelcolor=R.INK)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    R.save(fig, "fig_dry_curves.png")


def fig_wet(w1: pd.DataFrame):
    fig, axes = plt.subplots(1, len(M.NODES), figsize=(12.5, 4.2))
    for ax, n in zip(axes, M.NODES):
        R.style(ax)
        g = w1[(w1.node == n) & (w1.model == WET_RULES[-1])]
        loo = g[g.protocol == "leave-one-event-out"]
        walk = g[g.protocol == "walk-forward"]
        ax.plot(loo.mm, loo.obs, "o", ms=9, color=R.BLUE, mec=R.SURFACE, label="measured rise")
        ax.plot(loo.mm, loo.pred, "s", ms=7, color=R.ORANGE, mec=R.SURFACE, label="predicted, leave-one-event-out")
        ax.plot(walk.mm, walk.pred, "D", ms=7, color=R.AQUA, mec=R.SURFACE, label="predicted, walk-forward")
        ax.set_title(f"Node {n}", fontsize=10, color=R.INK, loc="left")
        ax.set_xlabel("rain in the event, mm", fontsize=8.5, color=R.MUTED)
    axes[0].set_ylabel("rise in wetness, raw counts", fontsize=8.5, color=R.MUTED)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, fontsize=8.5, ncol=3, loc="lower center", labelcolor=R.INK)
    fig.suptitle("Wetting model: rise per rain event (each node has its own y scale)", fontsize=10.5, color=R.INK, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0.07, 1, 0.95))
    R.save(fig, "fig_wet.png")


def main():
    data = load_dataset()
    sources = W.load_all(data)
    jobs = [(n, a, b) for n in M.NODES for a, b in FOLDS]
    # HYDRUS libraries already exist from run_a (same weather record)
    with ProcessPoolExecutor(max_workers=int(os.environ.get("WORKERS", "3"))) as ex:
        dry = pd.DataFrame([r for rows in ex.map(dry_job, jobs) for r in rows])
        w2 = pd.DataFrame([r for rows in ex.map(wet_job, jobs) for r in rows])
    w1 = wet_own_target(data, sources)
    dry.to_csv(os.path.join(OUT, "dry_predictions.csv.gz"), index=False)
    w1.to_csv(os.path.join(OUT, "wet_events_own_target.csv"), index=False)
    w2.to_csv(os.path.join(OUT, "wet_events_all_models.csv"), index=False)
    look = lookback(data)
    look.to_csv(os.path.join(OUT, "lookback.csv"), index=False)

    out = ["# Drying and wetting, evaluated separately", "", "Written by separate.py; do not edit by hand.", ""]
    out += dry_tables(dry)
    for protocol in ("leave-one-event-out", "walk-forward", "walk-forward, ECMWF rain forecast"):
        g = w1[w1.protocol == protocol]
        if protocol != "leave-one-event-out":  # same events for both walk-forward cases
            keys = w1[w1.protocol == "walk-forward, ECMWF rain forecast"][["node", "event"]].drop_duplicates()
            same = g.merge(keys, on=["node", "event"])
            out += [f"## W1 wetting, {protocol}, all test-period events", "", R.md(wet_summary(g, WET_RULES)), "",
                    f"### same, only events with an archived forecast", "", R.md(wet_summary(same, WET_RULES)), ""]
        else:
            out += [f"## W1 wetting, {protocol}, all events from 1 Jul", "", R.md(wet_summary(g, WET_RULES)), ""]
    chosen = w1[(w1.model == WET_RULES[-1])].groupby(["protocol", "node"]).chosen.agg(
        lambda x: ", ".join(f"{k} x{v}" for k, v in x.value_counts().items())).reset_index()
    out += ["### Variant chosen for each prediction", "", R.md(chosen), ""]
    out += ["## W2 wetting: every full model, daily target, walk-forward, rain >= 1 mm, measured rain", "",
            R.md(wet_summary(w2, M.NAMES + ["no response"]).replace({M.MAIN: "your split model"})), ""]
    out += ["## What the models had to learn from", "", R.md(look), ""]
    with open(os.path.join(OUT, "separate.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    fig_dry_curves(data, sources)
    fig_wet(w1)
    print("wrote outputs/separate.md and 2 figures")


if __name__ == "__main__":
    main()
