"""Build the frozen dataset every option_four model is trained and tested on.

Read-only on Supabase. Reuses option_one's loading, cleaning, wetting
detection and weather code so all candidates (and the baseline) see identical
inputs. Writes data/dataset.pkl; re-run only to change the dataset.

    python prepare.py
"""

from __future__ import annotations

import os
import pickle
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "option_one"))

import numpy as np
import pandas as pd

sys.path.insert(1, HERE)

import data_supabase
import exclude
import drydown
import station_weather
import wetting
from config import LOCAL_TZ

# Later days are excluded: coverage collapses after 11-08 and the few readings
# left come from near-freezing conditions.
END = "2026-11-08"
# first usable local day per node. 1/4/5 as in option_one; node 2 was rebuilt
# on 10-11, so it gets two days to settle. Node 3 is retired: not modelled.
# exclusion rule (exclude.py): limit = this many times the node's summer 99th
# percentile daily rise. Same days are flagged at 2x and 3x.
LIMIT_FACTOR = 2.0
START = {1: "2026-07-01", 4: "2026-07-01", 5: "2026-07-01", 2: "2026-10-13"}
DB = os.path.join(HERE, "data", "meteotekov_zajezova.sqlite")


def unsupported_spans(g, daily, rain, threshold):
    """[(start, end)] local times to drop, plus the limit used. A span starts at
    the hour of the jump if one hour alone exceeds the limit."""
    base, _, _ = exclude.unsupported_days(daily, rain, threshold)
    if not np.isfinite(base):
        return None, []  # no summer record (node 2): no limit can be set
    limit, flagged, bad = exclude.unsupported_days(daily, rain, threshold, LIMIT_FACTOR * base)
    hourly, _ = drydown.hourly_and_daily(g, LOCAL_TZ)
    step = hourly.diff()
    spans = []
    runs = (bad != bad.shift()).cumsum()
    for _, run in bad[bad].groupby(runs[bad]):
        first, end = run.index[0], run.index[-1] + pd.Timedelta(days=1)
        near = step[(first - pd.Timedelta(days=1)).tz_localize(LOCAL_TZ):(first + pd.Timedelta(hours=23)).tz_localize(LOCAL_TZ)]
        start = near.idxmax() if len(near.dropna()) and near.max() > limit else first.tz_localize(LOCAL_TZ)
        spans.append((start, end.tz_localize(LOCAL_TZ)))
    return limit, spans


def main(apply_exclusion: bool = True) -> int:
    url, key = data_supabase.load_credentials(os.path.join(HERE, ".env"))
    readings, cal = data_supabase.load_raw_readings(url, key, tuple(START))
    readings = readings[readings.ts < pd.Timestamp(END, tz=LOCAL_TZ) + pd.Timedelta(days=1)]

    weather = station_weather.daily_pm_terms(DB)
    days = pd.date_range("2026-06-29", END, freq="D")
    missing = days.difference(weather.index)
    weather = weather.reindex(days).interpolate(limit_direction="both")

    rain_min = wetting.station_rain_minutes(DB)
    rain_h = rain_min.resample("1h").sum()
    et_h = wetting.hourly_et0(weather["et0_mm"], LOCAL_TZ)
    rain_h = rain_h[et_h.index.min():et_h.index.max()]
    rain_day = rain_h.tz_convert(LOCAL_TZ).resample("1D").sum()
    rain_day.index = rain_day.index.tz_localize(None)
    weather["rain_mm"] = rain_day.reindex(days).fillna(0.0)

    nodes = {}
    for n, start in START.items():
        g = readings[(readings.node_id == n) & (readings.ts >= pd.Timestamp(start, tz=LOCAL_TZ))]
        hourly, daily = drydown.hourly_and_daily(g, LOCAL_TZ)
        daily = daily.reindex(pd.date_range(start, END, freq="D"))
        spans = []
        if apply_exclusion:
            threshold0 = drydown.wetting_threshold(hourly[: pd.Timestamp("2026-09-07", tz=LOCAL_TZ)]) if n != 2 else None
            if threshold0 is not None:
                limit, spans = unsupported_spans(g, daily, weather.rain_mm, threshold0)
                local = g.ts.dt.tz_convert(LOCAL_TZ)
                drop = np.zeros(len(g), bool)
                for a, b in spans:
                    drop |= ((local >= a) & (local < b)).to_numpy()
                g = g[~drop]
                hourly, daily = drydown.hourly_and_daily(g, LOCAL_TZ)
                daily = daily.reindex(pd.date_range(start, END, freq="D"))
                print(f"node {n}: limit {limit:.0f} counts/day, dropped {int(drop.sum())} readings: "
                      + (", ".join(f"{a:%m-%d %Hh}..{(b - pd.Timedelta(seconds=1)):%m-%d}" for a, b in spans) or "none"))
        temp = g.set_index(g.ts.dt.tz_convert(LOCAL_TZ))["temperature"].resample("1D").median()
        temp.index = temp.index.tz_localize(None)
        # thresholds and wettings are used only to cut and label TEST segments;
        # the threshold comes from the first part of the record (before any test fold)
        threshold = drydown.wetting_threshold(hourly[: pd.Timestamp("2026-09-07", tz=LOCAL_TZ)]
                                              if n != 2 else hourly)
        fast = drydown.detect_wettings(hourly, threshold)
        fast_days = {w["onset"].date() for w in fast}
        slow = [w for w in drydown.detect_slow_wettings(daily.dropna(), threshold, LOCAL_TZ)
                if not any(abs((w["onset"].date() - d).days) <= 2 for d in fast_days)]
        wettings = sorted(fast + slow, key=lambda w: w["onset"])
        segments = drydown.build_segments(daily, wettings, start, END)
        nodes[n] = {
            "start": start, "daily": daily, "temp": temp.reindex(daily.index),
            "hourly_utc": hourly.tz_convert("UTC"), "threshold": threshold,
            "wettings": wettings, "segments": segments,
            "excluded": [(str(a), str(b)) for a, b in spans],
            "air": float(cal.loc[n, "air"]), "water": float(cal.loc[n, "water"]),
            "floor": float(min(cal.loc[n, "water"], g.raw.min())),
        }
        print(f"node {n}: {len(g)} readings, {daily.notna().sum()}/{len(daily)} usable days, "
              f"threshold {threshold:.0f}, {len(wettings)} wettings, {len(segments)} drying segments "
              f"({sum(int(s.notna().sum()) for s in segments)} days)")

    data = {"end": END, "weather": weather, "rain_h": rain_h, "et_h": et_h, "rain_min": rain_min,
            "nodes": nodes, "weather_missing": [str(d.date()) for d in missing]}
    with open(os.path.join(HERE, "data", "dataset.pkl"), "wb") as f:
        pickle.dump(data, f)
    print(f"weather days interpolated: {len(missing)}; rain since 07-01: "
          f"{weather.rain_mm['2026-07-01':].sum():.0f} mm")
    return 0


if __name__ == "__main__":
    sys.exit(main(apply_exclusion="--keep-all" not in sys.argv))
