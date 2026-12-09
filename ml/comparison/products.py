"""Part B: how well do products that never see these sensors track what the
sensors measure?

  estimates of the current state -> compared with the observed daily series
      ERA5-Land 0-7 cm and 7-28 cm (via Open-Meteo)
      SMAP L3 / L4 and Copernicus Sentinel-1 SSM: need an account; drop a CSV
      with columns date,value into data/external/<name>.csv and re-run
  the only forecast -> compared with our forecasts at the same horizons
      ECMWF IFS soil moisture from the archived 00 UTC run (via Open-Meteo)

Products sit at another depth and average kilometres, so they are scored with
correlation, anomaly correlation (departure from a 35-day centred mean) and
unbiased RMSE, never plain RMSE. Sensor water content for ubRMSE uses the
provisional bench curve of 2026-11-22 under both assumptions for the `water`
reading (50 % and 100 %). R values use the raw counts (sign flipped, higher =
wetter), so they do not depend on that curve.

    python products.py      (after run_a.py)
"""

from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import models as M
import weather as W
from run_a import FOLDS, H, forecast_weather, load_dataset

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")
RAW = os.path.join(HERE, "data", "raw")
EXTERNAL = os.path.join(HERE, "data", "external")
CAL = os.path.join(HERE, "..", "..", "tools", "soil_calibration", "data")
NODES = (1, 4, 5, 2)
LAYERS = {"0-7 cm": "soil_moisture_0_to_7cm", "7-28 cm": "soil_moisture_7_to_28cm"}
OPTIONAL = {"smap_l3": "SMAP L3 (0-5 cm)", "smap_l4_root": "SMAP L4 root zone (0-100 cm)",
            "smap_l4_surface": "SMAP L4 surface (0-5 cm)", "s1_ssm": "Sentinel-1 SSM (top few cm)"}
ANOMALY_DAYS, ANOMALY_MIN = 35, 15
EVENT_MM = 5.0
PRODUCT_RISE = 0.01  # m3/m3: smallest rise counted as "the product saw a wetting"
BLOCK = 10  # days, for the block bootstrap


def vwc(raw, node, theta_water: int):
    with open(os.path.join(CAL, f"vwc_model_water{theta_water}.json")) as f:
        c = json.load(f)
    tau, dry = c["tau"], c["r_dry_used_for_nodes"]
    g = np.clip((dry - np.asarray(raw, float)) / (dry - node["water"]), 0, 1)
    return -tau * np.log(1 - g * (1 - np.exp(-theta_water / tau))) / 100  # m3/m3


def era5land() -> pd.DataFrame:
    with open(os.path.join(RAW, "era5land_hourly.json")) as f:
        h = json.load(f)["hourly"]
    t = pd.to_datetime(h.pop("time")).tz_localize("UTC").tz_convert(M.C1.LOCAL_TZ)
    d = pd.DataFrame(h, index=t).astype(float).resample("1D").mean()
    d.index = d.index.tz_localize(None)
    return d.rename(columns={v: f"ERA5-Land {k}" for k, v in LAYERS.items()})


def products() -> pd.DataFrame:
    out = era5land()
    for key, label in OPTIONAL.items():
        path = os.path.join(EXTERNAL, f"{key}.csv")
        if os.path.exists(path):
            x = pd.read_csv(path, parse_dates=["date"]).set_index("date")["value"].groupby(level=0).mean()
            out = out.join(x.rename(label), how="outer")
    return out


def anomaly(x: pd.Series) -> pd.Series:
    x = x.reindex(pd.date_range(x.index.min(), x.index.max()))
    return x - x.rolling(ANOMALY_DAYS, center=True, min_periods=ANOMALY_MIN).mean()


def corr(a, b) -> float:
    a, b = np.asarray(a, float), np.asarray(b, float)
    if len(a) < 10 or a.std() == 0 or b.std() == 0:
        return np.nan
    return float(np.corrcoef(a, b)[0, 1])


def ubrmse(est, obs) -> float:
    d = np.asarray(est, float) - np.asarray(obs, float)
    return float(np.sqrt(np.mean((d - d.mean()) ** 2)))


def block_ci(a, b, dates, n=1000, seed=0) -> tuple[float, float]:
    """95 % interval of a correlation, resampling blocks of consecutive days
    (daily soil moisture is strongly autocorrelated)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    block = ((pd.DatetimeIndex(dates) - pd.Timestamp("2026-07-01")).days // BLOCK).to_numpy()
    groups = [np.where(block == k)[0] for k in np.unique(block)]
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(n):
        i = np.concatenate([groups[j] for j in rng.integers(0, len(groups), len(groups))])
        vals.append(corr(a[i], b[i]))
    return tuple(np.nanquantile(vals, [0.025, 0.975]))


def tracking(data, prods: pd.DataFrame) -> pd.DataFrame:
    """Observed daily series vs each product, plus the other nodes as a
    yardstick: how closely does one sensor track another a few hundred m away?"""
    rows = []
    for n in NODES:
        node = data["nodes"][n]
        raw = node["daily"]
        wet = -raw
        candidates = {c: prods[c] for c in prods.columns}
        for m in (1, 4, 5):
            if m != n:
                candidates[f"yardstick: node {m}"] = -data["nodes"][m]["daily"]
        for name, p in candidates.items():
            j = pd.concat([wet, p], axis=1, keys=["s", "p"]).dropna()
            if len(j) < 10:
                continue
            an = pd.concat([anomaly(wet), anomaly(p)], axis=1, keys=["s", "p"]).dropna()
            ch = pd.concat([wet.diff(), p.reindex(wet.index).diff()], axis=1, keys=["s", "p"]).dropna()
            lo, hi = block_ci(j.s, j.p, j.index)
            alo, ahi = block_ci(an.s, an.p, an.index) if len(an) >= 10 else (np.nan, np.nan)
            row = {"node": n, "product": name, "days": len(j), "R": corr(j.s, j.p), "R_lo": lo, "R_hi": hi,
                   "anomaly_R": corr(an.s, an.p), "anom_lo": alo, "anom_hi": ahi,
                   "daily_change_R": corr(ch.s, ch.p)}
            if not name.startswith("yardstick") and "Sentinel" not in name:  # S1 is % saturation
                for tw in (50, 100):
                    sensor = pd.Series(vwc(raw, node, tw), index=raw.index)[j.index]
                    row[f"ubRMSE_water{tw}"] = ubrmse(j.p, sensor)
                    row[f"sensor_sd_water{tw}"] = float(sensor.std(ddof=0))
            rows.append(row)
    return pd.DataFrame(rows)


def event_check(data, prods, sources):
    """Every station rain event >= EVENT_MM: how much rain did each weather
    source report, and did the nodes and each product get wetter?"""
    rain_min = data["rain_min"]
    ev = M.M4.wetting.rain_events(rain_min[rain_min.index >= pd.Timestamp("2026-07-01", tz=M.C1.LOCAL_TZ)])
    rows = []
    for e in ev[ev.mm >= EVENT_MM].itertuples():
        d0 = e.start.tz_convert(M.C1.LOCAL_TZ).tz_localize(None).normalize()
        d1 = e.end.tz_convert(M.C1.LOCAL_TZ).tz_localize(None).normalize()
        if d1 > pd.Timestamp("2026-11-08"):
            continue
        row = {"event": str(d0.date()), "last_day": str(d1.date()), "station_mm": round(e.mm, 1)}
        # rain windows run one day either side: SHMU days start in the morning
        for name in ("openmeteo", "sliac", "vigla"):
            r = sources[name]["daily"].rain_mm[d0 - pd.Timedelta(days=1):d1 + pd.Timedelta(days=1)]
            row[f"rain_{name}_mm"] = round(float(r.sum()), 1) if r.notna().all() and len(r) else np.nan
        before_day = d0 - pd.Timedelta(days=1)
        run = os.path.join(RAW, f"run_ecmwf_{before_day.date()}.json")
        if os.path.exists(run):
            fc = forecast_weather(str(before_day.date()))
            row["rain_ecmwf_fc_issued_day_before_mm"] = round(float(fc.rain_mm[d0:d1].sum()), 1)
        after = slice(d0, d1 + pd.Timedelta(days=3))
        for n in NODES:
            node = data["nodes"][n]
            before = node["daily"].get(before_day, np.nan)
            low = node["daily"][after].min()
            if np.isnan(before) or np.isnan(low):
                row[f"node{n}"] = "no data"
            else:
                drop = before - low
                row[f"node{n}"] = f"{'wetter' if drop > node['threshold'] else 'no'} ({drop:+.0f})"
        for c in prods.columns:
            p = prods[c]
            before, top = p.get(before_day, np.nan), p[after].max()
            row[c] = ("no data" if np.isnan(before) or np.isnan(top) else
                      f"{'wetter' if top - before > PRODUCT_RISE else 'no'} ({top - before:+.3f})")
        if os.path.exists(run):
            sm = run_soil(str(before_day.date()))
            for layer in LAYERS:
                rise = sm[layer][after].max() - sm[layer].iloc[0]
                row[f"ECMWF fc {layer}"] = f"{'wetter' if rise > PRODUCT_RISE else 'no'} ({rise:+.3f})"
        rows.append(row)
    return pd.DataFrame(rows)


def drying_check(data, prods):
    """In each of the nodes' rain-free drying segments (>= 5 days, node got
    drier overall): did the product dry too?"""
    rows = []
    for n in NODES:
        for seg in data["nodes"][n]["segments"]:
            x = seg.dropna()
            if len(x) < 5 or x.iloc[-1] <= x.iloc[0]:
                continue
            for c in prods.columns:
                p = prods[c].reindex(x.index).dropna()
                if len(p) < 3:
                    continue
                rows.append({"node": n, "product": c, "start": x.index[0].date(), "days": len(x),
                             "product_dried": bool(p.iloc[-1] < p.iloc[0])})
    return pd.DataFrame(rows)


def run_soil(day: str) -> dict:
    with open(os.path.join(RAW, f"run_ecmwf_{day}.json")) as f:
        h = json.load(f)["hourly"]
    t = pd.to_datetime(h.pop("time"))
    d = pd.DataFrame(h, index=t).astype(float)
    daily = d.resample("1D").mean()[d.resample("1D").count() >= 18]
    return {k: daily[v] for k, v in LAYERS.items()}


def forecast_rivals(data, prods):
    """The ECMWF soil-moisture forecast against our forecasts on identical
    (node, origin, horizon) rows.

    level  : forecast value on the target day vs what was measured
    change : forecast change since the origin vs the measured change
    rmse   : reading error, with the product's change turned into counts by a
             per-node gain fitted on pre-fold ERA5-Land changes
    """
    a = pd.read_csv(os.path.join(OUT, "predictions_a.csv.gz"), parse_dates=["origin", "target"])
    a = a[(a.source == "zajezova") & (a.seed == a.seed.min())]
    key = ["node", "fold", "origin", "target", "h", "x0", "obs"]
    wide = a.pivot_table(index=key, columns=["model", "weather"], values="pred")
    ours = {"persistence": ("persistence", "forecast"),
            "split model, ECMWF weather forecast": (M.MAIN, "forecast"),
            "split model, observed weather (upper bound)": (M.MAIN, "observed")}
    base = wide.index.to_frame(index=False)
    frames = {k: wide[v].to_numpy() for k, v in ours.items()}
    soils = {d: run_soil(d) for d in sorted({str(x.date()) for x in base.origin})}
    gains = []
    for layer in LAYERS:
        past = prods[f"ERA5-Land {layer}"]
        gain = {}
        for n in M.NODES:
            raw = data["nodes"][n]["daily"]
            for first, _ in FOLDS:
                num = den = 0.0
                for h in range(1, H + 1):
                    dx = (raw.shift(-h) - raw)[:pd.Timestamp(first) - pd.Timedelta(days=h + 1)]
                    dp = (past.shift(-h) - past).reindex(dx.index)
                    ok = dx.notna() & dp.notna()
                    num += float(-(dx[ok] * dp[ok]).sum())
                    den += float((dp[ok] ** 2).sum())
                gain[(n, first)] = max(num / den, 0.0)
                gains.append({"layer": layer, "node": n, "fold": first, "counts_per_m3m3": gain[(n, first)]})
        level, change, counts = [], [], []
        for r in base.itertuples():
            sm = soils[str(r.origin.date())][layer]
            v0, v1 = sm.get(r.origin, np.nan), sm.get(r.target, np.nan)
            level.append(v1)
            change.append(v1 - v0)
            counts.append(r.x0 - gain[(r.node, r.fold)] * (v1 - v0))
        name = f"ECMWF soil moisture forecast {layer}"
        frames[name] = np.array(counts)
        base[f"level|{name}"], base[f"change|{name}"] = level, change
    have = ~np.isnan(np.column_stack(list(frames.values()))).any(1)
    base, frames = base[have].reset_index(drop=True), {k: v[have] for k, v in frames.items()}

    # anomalies: departure of the measured / forecast value from the observed
    # 35-day mean around the target day (for the product: from its own mean)
    wet_mean = {n: (-data["nodes"][n]["daily"]).rolling(ANOMALY_DAYS, center=True, min_periods=ANOMALY_MIN).mean()
                for n in M.NODES}
    prod_mean = {k: prods[f"ERA5-Land {k}"].rolling(ANOMALY_DAYS, center=True, min_periods=ANOMALY_MIN).mean()
                 for k in LAYERS}
    obs_anom = -base.obs - np.array([wet_mean[r.node].get(r.target, np.nan) for r in base.itertuples()])

    rows = []
    for name, pred in frames.items():
        product = name.startswith("ECMWF soil")
        for (n, h), g in base.groupby(["node", "h"]):
            i = g.index.to_numpy()
            node = data["nodes"][n]
            if product:
                layer = name.replace("ECMWF soil moisture forecast ", "")
                level = base.loc[i, f"level|{name}"].to_numpy()
                change = base.loc[i, f"change|{name}"].to_numpy()
                pm = prod_mean[layer].reindex(g.target).to_numpy()
                anom = level - pm
            else:
                level = -pred[i]
                change = g.x0.to_numpy() - pred[i]
                anom = level - np.array([wet_mean[n].get(t, np.nan) for t in g.target])
            obs_change = (g.x0 - g.obs).to_numpy()  # positive = got wetter
            ok = ~np.isnan(anom) & ~np.isnan(obs_anom[i])
            row = {"forecast": name, "node": n, "h": h, "n": len(i),
                   "level_R": corr(level, -g.obs), "anomaly_R": corr(anom[ok], obs_anom[i][ok]),
                   "change_R": corr(change, obs_change),
                   "rmse_counts": float(np.sqrt(np.mean((pred[i] - g.obs) ** 2)))}
            for tw in (50, 100):
                obs_v = vwc(g.obs, node, tw)
                est = level if product else vwc(pred[i], node, tw)
                row[f"ubRMSE_water{tw}"] = ubrmse(est, obs_v)
            rows.append(row)
    return pd.DataFrame(rows), pd.DataFrame(gains)


def main():
    data = load_dataset()
    sources = W.load_all(data)
    prods = products()
    tracking(data, prods).to_csv(os.path.join(OUT, "b_tracking.csv"), index=False)
    event_check(data, prods, sources).to_csv(os.path.join(OUT, "b_events.csv"), index=False)
    drying_check(data, prods).to_csv(os.path.join(OUT, "b_drying.csv"), index=False)
    rivals, gains = forecast_rivals(data, prods)
    rivals.to_csv(os.path.join(OUT, "b_forecast_rivals.csv"), index=False)
    gains.to_csv(os.path.join(OUT, "b_forecast_gains.csv"), index=False)
    W.agreement(sources).to_csv(os.path.join(OUT, "weather_agreement.csv"), index=False)
    print("products used:", list(prods.columns))
    print("missing (no data file):", [v for k, v in OPTIONAL.items() if v not in prods.columns])


if __name__ == "__main__":
    main()
