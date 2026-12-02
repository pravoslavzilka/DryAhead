"""Your drying model and your wetting model on their own, on two weather inputs
(local Zajezova station and Open-Meteo), against simple baselines only. A light,
single-process subset of separate.py.

The scored events and spells are the same for both inputs: spells and measured
rises come from the sensors, and rain-event windows from the local gauge. With
Open-Meteo, event rain, hourly rain and ET0 are Open-Meteo's, in training and test.

    python own_models.py     -> outputs/own_dry.csv, own_wet.csv
"""

from __future__ import annotations

import os

import numpy as np
import pandas as pd

import separate as S
from run_a import FOLDS, OUT, forecast_weather, load_dataset

M, W = S.M, S.W
SOURCES = ("zajezova", "openmeteo")


def drying(data, sources) -> pd.DataFrame:
    rows = []
    for source in SOURCES:
        ctx = M.Context(data, sources[source])
        for n in M.NODES:
            s = ctx.series[n]
            for first, last in FOLDS:
                origins = []  # (origin, last day of its rain-free spell)
                for g in data["nodes"][n]["segments"]:
                    a, b = s.index(g.index[0]), s.index(g.index[-1])
                    origins += [(o, b) for o in range(max(a, s.index(first)), min(b, s.index(last) + 1))
                                if not np.isnan(s.obs[o])]
                if not origins:
                    continue
                scale = S.et_scale(sources, first) if source == "zajezova" else 1.0
                models = {"persistence": M.Persistence(), "average drift": S.DriftDry(), "your drying model": S.DryingModel(0)}
                for name, model in models.items():
                    model.fit(ctx, n, first)
                    for o, end in origins:
                        fc = forecast_weather(str(s.days[o].date()))
                        fc["et0_mm"] *= scale
                        cases = {"measured": (S.rain_off(s, o), S.DRY_H), "ECMWF forecast": (S.rain_off(s, o, fc), 14)}
                        for kind, (series, limit) in cases.items():
                            H = min(limit, end - o)
                            pred = model.predict(series, np.array([o]), H)[0]
                            rows += [dict(source=source, weather=kind, node=n, fold=first, model=name,
                                          origin=s.days[o], h=h, x0=float(s.obs[o]), obs=float(s.obs[o + h]),
                                          pred=float(pred[h])) for h in range(1, H + 1) if not np.isnan(s.obs[o + h])]
            print(f"  drying: {source} node {n} done", flush=True)
    return pd.DataFrame(rows)


def wetting_events(data, sources) -> pd.DataFrame:
    rows = []
    for source in SOURCES:
        src = sources[source]
        for n in M.NODES:
            node = data["nodes"][n]
            resp = S.node_responses(node, data)  # windows and measured rises: local gauge
            if source != "zajezova":
                resp = resp.copy()
                resp["mm"] = [float(src["rain_h"][e.start.floor("h"):e.end.floor("h")].sum()) for e in resp.itertuples()]
            for i, e in enumerate(resp.itertuples()):
                d0 = e.start.tz_convert(S.LOCAL_TZ).tz_localize(None).normalize()
                d1 = e.end.tz_convert(S.LOCAL_TZ).tz_localize(None).normalize()
                cases = [("leave-one-event-out", np.arange(len(resp)) != i, None)]
                if d0 >= S.FIRST_TEST:
                    past = (resp.end + S.wetting.RESPONSE_WINDOW < e.start).to_numpy()
                    cases.append(("walk-forward, measured rain", past, None))
                    day_before = str((d0 - pd.Timedelta(days=1)).date())
                    if os.path.exists(os.path.join(M.HERE, "data", "raw", f"run_ecmwf_{day_before}.json")):
                        fc = forecast_weather(day_before).rain_mm[d0:d1]
                        mod = src["rain_h"].copy()
                        days = mod.index.tz_convert(S.LOCAL_TZ).tz_localize(None).normalize()
                        for d, mm in fc.items():
                            mod[days == d] = mm / 24
                        cases.append(("walk-forward, ECMWF rain", past, (float(fc.sum()), mod)))
                for protocol, train, test_rain in cases:
                    preds, best = S.wet_predictions(resp, train, i, src["rain_h"], src["et_h"], node["floor"], test_rain)
                    rows += [dict(source=source, protocol=protocol, node=n, model=rule, event=str(d0.date()), mm=e.mm,
                                  obs=e.drop, pred=p, responded=bool(e.responded), threshold=node["threshold"],
                                  chosen=best) for rule, p in preds.items()]
        print(f"  wetting: {source} done", flush=True)
    return pd.DataFrame(rows)


def rmse(x) -> float:
    return float(np.sqrt(np.mean((x.pred - x.obs) ** 2)))


def report(dry: pd.DataFrame, wet: pd.DataFrame):
    pd.set_option("display.width", 200)
    for (kind, source), part in dry.groupby(["weather", "source"], sort=False):
        short = part[part.h <= 14]
        per = short.groupby(["node", "model", "h"]).apply(rmse, include_groups=False).unstack("model")
        score = np.exp(np.log(per.div(per.persistence, axis=0).groupby("node").mean()).mean())
        print(f"\nDRYING, {source}, {kind} weather: RMSE / persistence, 1-14 d:", score.round(2).to_dict())
        at = part[part.h.isin((1, 3, 7, 14, 21, 28))]
        table = at.groupby(["node", "h", "model"]).apply(rmse, include_groups=False).unstack("model").round(1)
        table["n"] = at[at.model == "persistence"].groupby(["node", "h"]).size()
        print(table.to_string())
    for (protocol, source), part in wet.groupby(["protocol", "source"], sort=False):
        per = part.groupby(["model", "node"]).apply(rmse, include_groups=False).unstack("node")
        ratio = np.exp(np.log(per / per.loc["no response"]).mean(axis=1))
        table = per.round(0).assign(vs_no_response=ratio.round(2))
        one = part[part.model == "no response"]
        print(f"\nWETTING, {source}, {protocol}: RMSE counts by node; events {one.groupby('node').size().to_dict()},"
              f" with a response {one.groupby('node').responded.sum().to_dict()}")
        print(table.reindex(S.WET_RULES).to_string())
        mine = part[part.model == S.WET_RULES[-1]]
        print("  variant chosen:", mine.groupby("node").chosen.agg(lambda c: c.value_counts().to_dict()).to_dict())
        hit = (mine.pred > mine.threshold) == (mine.obs > mine.threshold)
        print(f"  wetted-or-not correct {hit.mean():.2f}; mean error (pred - measured) {(mine.pred - mine.obs).mean():.0f}")


def main():
    data = load_dataset()
    sources = W.load_all(data)
    wet = wetting_events(data, sources)
    wet.to_csv(os.path.join(OUT, "own_wet.csv"), index=False)
    dry = drying(data, sources)
    dry.to_csv(os.path.join(OUT, "own_dry.csv"), index=False)
    report(dry, wet)


if __name__ == "__main__":
    main()
