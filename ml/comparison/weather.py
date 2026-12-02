"""One daily + hourly weather record per source, all in the same shape, so any
model can be run on any of them ("same model, different weather data").

    zajezova   the project's own station, ~1 km from the nodes (minute data)
    vigla      SHMU climatological station 11904 Vigl'as, ~12 km, official daily
               open data; published only up to 2026-09-30
    sliac      SHMU synoptic station 11903 Sliac, ~21 km, its own SYNOP reports
               (relayed by ogimet.com); covers the whole period
    openmeteo  Open-Meteo gridded archive at the site: no station at all

ET0 is FAO-56 Penman-Monteith for the three stations (Open-Meteo supplies its
own). Official stations have no pyranometer in these feeds, so radiation comes
from sunshine hours (Vigl'as) or the daily temperature range (Sliac).

Day boundaries: zajezova and openmeteo use local calendar days; SHMU rain days
run 07:00 -> 07:00 (Vigl'as) and 06 -> 06 UTC (Sliac).
"""

from __future__ import annotations

import glob
import json
import os
import re
import sys

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "data", "raw")
sys.path.insert(0, os.path.join(HERE, "..", "option_one"))

from config import LOCAL_TZ  # noqa: E402
from et0 import extraterrestrial_radiation_mm_day  # noqa: E402
import wetting  # noqa: E402

COLUMNS = ["rain_mm", "et0_mm", "t_max", "t_min", "t_mean", "rh", "wind_ms", "rs_mj"]
DAYS = pd.date_range("2026-06-29", "2026-11-08", freq="D")
STATIONS = {  # lat, elevation m, distance to the nodes km
    "vigla": {"lat": 48.545, "elev": 368.0, "km": 11.8},
    "sliac": {"lat": 48.642, "elev": 313.0, "km": 21.5},
}


def sat_vp(t):
    return 0.6108 * np.exp(17.27 * t / (t + 237.3))


def penman_monteith(d: pd.DataFrame, ea: pd.Series, lat: float, elev: float, wind_height: float = 10.0) -> pd.Series:
    """FAO-56 reference ET0 from daily t_max/t_min/t_mean, vapour pressure (kPa),
    wind (m/s at wind_height) and rs_mj."""
    u2 = d.wind_ms * 4.87 / np.log(67.8 * wind_height - 5.42)
    es = (sat_vp(d.t_max) + sat_vp(d.t_min)) / 2
    ra = extraterrestrial_radiation_mm_day(lat, d.index.dayofyear.to_numpy()) / 0.408
    rso = (0.75 + 2e-5 * elev) * ra
    rnl = (4.903e-9 * ((d.t_max + 273.16) ** 4 + (d.t_min + 273.16) ** 4) / 2
           * (0.34 - 0.14 * np.sqrt(ea)) * (1.35 * np.minimum(d.rs_mj / rso, 1.0) - 0.35))
    rn = 0.77 * d.rs_mj - rnl
    delta = 4098 * sat_vp(d.t_mean) / (d.t_mean + 237.3) ** 2
    gamma = 0.000665 * 101.3 * ((293 - 0.0065 * elev) / 293) ** 5.26
    et = (0.408 * delta * rn + gamma * 900 / (d.t_mean + 273) * u2 * (es - ea)) / (delta + gamma * (1 + 0.34 * u2))
    return et.clip(lower=0.0)


def hourly_from_daily(rain: pd.Series, start_hour: int, tz: str) -> pd.Series:
    """Spread each day's total evenly over the 24 h starting at start_hour."""
    idx = pd.date_range(rain.index[0], rain.index[-1] + pd.Timedelta(days=1), freq="1h", tz=tz)
    key = (idx - pd.Timedelta(hours=start_hour)).tz_localize(None).normalize()
    return pd.Series(rain.reindex(key).fillna(0.0).to_numpy() / 24, index=idx.tz_convert("UTC"))


def fill(d: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Reindex to the common calendar; gaps are interpolated (rain: zero)."""
    missing = [str(x.date()) for x in DAYS if x not in d.index or d.loc[x, COLUMNS].isna().any()]
    d = d.reindex(DAYS)
    rain = d.rain_mm.fillna(0.0)
    d = d.interpolate(limit_direction="both")
    d["rain_mm"] = rain
    return d[COLUMNS], missing


# --- sources ------------------------------------------------------------------

def zajezova(dataset: dict) -> dict:
    w = dataset["weather"].reindex(DAYS)
    import sqlite3
    conn = sqlite3.connect(os.path.join(HERE, "..", "option_four", "data", "meteotekov_zajezova.sqlite"))
    m = pd.read_sql("SELECT date, temperature_c t, humidity_pct rh FROM observations", conn)
    conn.close()
    g = m.groupby("date").agg(t_max=("t", "max"), t_min=("t", "min"), rh=("rh", "mean"))
    g.index = pd.to_datetime(g.index)
    d = pd.concat([w[["rain_mm", "et0_mm", "t_mean", "wind_ms", "rs_mj"]], g.reindex(DAYS)], axis=1)
    d = d.interpolate(limit_direction="both")
    rain_min = dataset["rain_min"]
    return {"daily": d[COLUMNS], "rain_min": rain_min, "missing": dataset["weather_missing"]}


def vigla() -> dict:
    rows = []
    for path in sorted(glob.glob(os.path.join(RAW, "shmu_daily_*.json"))):
        with open(path, encoding="utf-8") as f:
            rows += [r for r in json.load(f)["data"] if r["ind_kli"] == 11904]
    r = pd.DataFrame(rows)
    r.index = pd.to_datetime(r.datum)
    num = lambda c: pd.to_numeric(r[c], errors="coerce")
    d = pd.DataFrame(index=r.index)
    d["rain_mm"] = num("zra_uhrn").fillna(0.0).clip(lower=0.0)  # empty or -1 = none
    d["t_max"], d["t_min"] = num("t_max"), num("t_min")
    t7, t14, t21 = num("t7"), num("t14"), num("t21")
    d["t_mean"] = (t7 + t14 + 2 * t21) / 4
    d["rh"] = (num("vlh_rel7") + num("vlh_rel14") + num("vlh_rel21")) / 3
    ea = (num("tlak_vod_par7") + num("tlak_vod_par14") + num("tlak_vod_par21")) / 3 * 0.1333224  # torr -> kPa
    d["wind_ms"] = (num("vie_rych7") + num("vie_rych14") + num("vie_rych21")) / 3
    s = STATIONS["vigla"]
    doy = d.index.dayofyear.to_numpy()
    ra = extraterrestrial_radiation_mm_day(s["lat"], doy) / 0.408
    decl = 0.409 * np.sin(2 * np.pi / 365 * doy - 1.39)
    daylight = 24 / np.pi * np.arccos(-np.tan(np.radians(s["lat"])) * np.tan(decl))
    d["rs_mj"] = (0.25 + 0.5 * np.clip(num("sln_svit").clip(lower=0.0) / daylight, 0, 1)) * ra
    d["et0_mm"] = penman_monteith(d, ea, s["lat"], s["elev"])
    last = d.index.max()
    d, missing = fill(d)
    d.loc[d.index > last, :] = np.nan  # never extrapolate past what was published
    return {"daily": d, "rain_h": hourly_from_daily(d.rain_mm.fillna(0.0), 7, LOCAL_TZ),
            "missing": [m for m in missing if pd.Timestamp(m) <= last], "last": str(last.date())}


def _signed(group: str) -> float | None:
    """SYNOP 1sTTT / 2sTTT temperature group."""
    if len(group) != 5 or not group[1:].isdigit() or group[1] not in "01":
        return None
    return (-1 if group[1] == "1" else 1) * int(group[2:]) / 10


def parse_synop(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        parts = line.strip().split(",", 6)
        if len(parts) < 7 or "AAXX" not in parts[6]:
            continue
        when = pd.Timestamp(year=int(parts[1]), month=int(parts[2]), day=int(parts[3]),
                            hour=int(parts[4]), tz="UTC")
        tok = parts[6].rstrip("=").split()
        if len(tok) < 5 or tok[2] != "11903":
            continue
        knots = tok[1][-1] in "34"
        main = tok[5:]
        extra = []
        if "333" in main:
            cut = main.index("333")
            main, extra = main[:cut], main[cut + 1:]
        if "555" in extra:
            extra = extra[:extra.index("555")]
        row = {"time": when}
        wind = tok[4]
        if len(wind) == 5 and wind[3:].isdigit():
            row["wind"] = int(wind[3:]) * (0.514444 if knots else 1.0)
        for g in main:
            # 6RRRt with t = 2: precipitation over the previous 12 h (sent 06, 18 UTC)
            if re.fullmatch(r"6\d{3}2", g) and when.hour in (6, 18):
                v = int(g[1:4])
                row["rain12"] = float(v) if v < 990 else (v - 990) / 10
            if g.startswith("1") and "t" not in row:
                row["t"] = _signed(g)
            elif g.startswith("2") and "td" not in row:
                row["td"] = _signed(g)
        for g in extra:
            # 7RRRR: precipitation over the previous 24 h, tenths of mm
            if re.fullmatch(r"7\d{4}", g) and when.hour == 6 and "rain24" not in row:
                v = int(g[1:])
                row["rain24"] = 0.0 if v == 9999 else v / 10
        out.append(row)
    return out


def sliac() -> dict:
    rows = []
    for path in sorted(glob.glob(os.path.join(RAW, "synop_11903_*.csv"))):
        with open(path, encoding="utf-8") as f:
            rows += parse_synop(f.read())
    r = pd.DataFrame(rows).drop_duplicates("time").set_index("time").sort_index()
    r = r.astype(float)
    local = r.tz_convert(LOCAL_TZ)
    g = local.groupby(local.index.tz_localize(None).normalize())
    d = pd.DataFrame({"t_max": g.t.max(), "t_min": g.t.min(), "t_mean": g.t.mean(),
                      "wind_ms": g.wind.mean(), "n": g.t.count()})
    rh = (100 * sat_vp(local.td) / sat_vp(local.t)).clip(upper=100)
    day = local.index.tz_localize(None).normalize()
    d["rh"] = rh.groupby(day).mean()
    ea = pd.Series(sat_vp(local.td).to_numpy(), index=day).groupby(level=0).mean()
    d = d[d.n >= 18]
    # the 06 UTC report of day D+1 holds the rain of day D (06 UTC to 06 UTC)
    def to_rain_day(x):  # a report ending 06 UTC on D+1 (or 18 UTC on D) belongs to D
        x = x.copy()
        x.index = (x.index - pd.Timedelta(hours=7)).tz_localize(None).normalize()
        return x

    rain = to_rain_day(r.rain24.dropna())
    half = to_rain_day(r.rain12.dropna()).groupby(level=0).agg(["sum", "size"])
    half = half[half["size"] == 2]["sum"]  # fallback when no 24 h group was sent
    both = pd.concat([rain, half], axis=1, keys=["h24", "h12"]).dropna()
    rain = rain.combine_first(half)
    d["rain_mm"] = rain.reindex(d.index)
    s = STATIONS["sliac"]
    ra = extraterrestrial_radiation_mm_day(s["lat"], d.index.dayofyear.to_numpy()) / 0.408
    d["rs_mj"] = np.minimum(0.16 * np.sqrt(d.t_max - d.t_min) * ra,  # FAO-56 eq. 50
                            (0.75 + 2e-5 * s["elev"]) * ra)
    d["et0_mm"] = penman_monteith(d, ea.reindex(d.index), s["lat"], s["elev"])
    no_rain = [str(x.date()) for x in DAYS if x not in rain.index]
    d, missing = fill(d)
    return {"daily": d, "rain_h": hourly_from_daily(d.rain_mm, 8, LOCAL_TZ),
            "missing": missing, "rain_days_missing": no_rain,
            "rain_check": {"days": len(both), "max_abs_diff_mm": float((both.h24 - both.h12).abs().max()),
                           "mean_abs_diff_mm": float((both.h24 - both.h12).abs().mean())}}


def openmeteo() -> dict:
    with open(os.path.join(RAW, "om_archive_daily.json")) as f:
        j = json.load(f)["daily"]
    r = pd.DataFrame(j, index=pd.to_datetime(j.pop("time")))
    d = pd.DataFrame({
        "rain_mm": r.precipitation_sum, "et0_mm": r.et0_fao_evapotranspiration,
        "t_max": r.temperature_2m_max, "t_min": r.temperature_2m_min, "t_mean": r.temperature_2m_mean,
        "rh": r.relative_humidity_2m_mean, "wind_ms": r.wind_speed_10m_mean / 3.6,
        "rs_mj": r.shortwave_radiation_sum}, index=r.index).astype(float)
    d, missing = fill(d)
    return {"daily": d, "rain_h": hourly_from_daily(d.rain_mm, 0, LOCAL_TZ), "missing": missing}


def finish(src: dict) -> dict:
    """Add the hourly / per-minute series option_one's wetting model needs."""
    if "rain_min" not in src:  # daily-only sources: hourly rain stands in for minutes
        src["rain_min"] = src["rain_h"]
    et = src["daily"].et0_mm.fillna(0.0)
    et_h = wetting.hourly_et0(et, LOCAL_TZ)
    rain_h = src["rain_min"].resample("1h").sum()
    src["rain_h"] = rain_h[et_h.index.min():et_h.index.max()]
    src["et_h"] = et_h
    return src


def load_all(dataset: dict) -> dict:
    return {"zajezova": finish(zajezova(dataset)), "vigla": finish(vigla()),
            "sliac": finish(sliac()), "openmeteo": finish(openmeteo())}


def agreement(sources: dict, ref: str = "zajezova") -> pd.DataFrame:
    """How each source's weather compares with the local station."""
    rows = []
    a = sources[ref]["daily"]["2026-07-01":]
    for name, src in sources.items():
        if name == ref:
            continue
        b = src["daily"]["2026-07-01":].dropna()
        x = a.reindex(b.index)
        rows.append({"source": name, "days": len(b), "rain_total_mm": b.rain_mm.sum(),
                     "ref_rain_total_mm": x.rain_mm.sum(), "rain_daily_r": x.rain_mm.corr(b.rain_mm),
                     "rain_days_5mm_ref": int((x.rain_mm >= 5).sum()),
                     "rain_days_5mm_hit": int(((x.rain_mm >= 5) & (b.rain_mm >= 2.5)).sum()),
                     "et0_ratio": b.et0_mm.sum() / x.et0_mm.sum(), "et0_daily_r": x.et0_mm.corr(b.et0_mm)})
    return pd.DataFrame(rows)


if __name__ == "__main__":
    import pickle
    with open(os.path.join(HERE, "..", "option_four", "data", "dataset.pkl"), "rb") as f:
        data = pickle.load(f)
    s = load_all(data)
    print(agreement(s).round(2).T.to_string())
    for k, v in s.items():
        print(k, "missing days:", len(v["missing"]), v["missing"][:8], "| no rain report:", len(v.get("rain_days_missing", [])),
              v.get("rain_days_missing", [])[:10])
    print(pd.DataFrame({k: v["daily"].rain_mm for k, v in s.items()})["2026-07-12":"2026-07-18"].round(1).to_string())
    print(pd.DataFrame({k: v["daily"].et0_mm for k, v in s.items()}).resample("MS").mean().round(2).to_string())
