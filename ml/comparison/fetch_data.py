"""Download every external input into data/raw/ (cached; delete a file to
re-fetch it). Public, key-less sources only. Sensor data and the Zajezova
station come from ml/option_four/data/dataset.pkl and are not re-fetched.

    python fetch_data.py
"""

from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import requests

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "data", "raw")
AGENT = {"User-Agent": "research-client/0.1"}

# Zajezova site (public station coordinates, ~1 km from the nodes)
LAT, LON = 48.4538, 19.2165
START, END = "2026-06-29", "2026-11-08"
RUN_FIRST, RUN_LAST = "2026-08-24", "2026-11-07"  # forecast origins that get scored

SHMU_URL = "https://opendata.shmu.sk/meteorology/climate/recent/data/daily/{m}/kli-inter%20-%20{m}.json"
SHMU_MONTHS = ("2026-06", "2026-07", "2026-08", "2026-09")  # latest published
SYNOP_URL = "https://www.ogimet.com/cgi-bin/getsynop"
SYNOP_BLOCKS = [("202606290000", "202607312300"), ("202608010000", "202608312300"),
                ("202609010000", "202609302300"), ("202610010000", "202610312300"),
                ("202611010000", "202611102300")]
DAILY = ("precipitation_sum,et0_fao_evapotranspiration,temperature_2m_max,temperature_2m_min,"
         "temperature_2m_mean,relative_humidity_2m_mean,wind_speed_10m_max,wind_speed_10m_mean,"
         "shortwave_radiation_sum,vapour_pressure_deficit_max")


def get(url: str, params: dict | None = None, tries: int = 4) -> requests.Response:
    for attempt in range(tries):
        try:
            r = requests.get(url, params=params, headers=AGENT, timeout=90)
            if r.status_code == 200:
                return r
            reason = f"HTTP {r.status_code}: {r.text[:200]}"
        except requests.RequestException as exc:
            reason = str(exc)
        time.sleep(15 * (attempt + 1))
    raise RuntimeError(f"{url}: {reason}")


def save(name: str, text: str) -> None:
    with open(os.path.join(RAW, name), "w", encoding="utf-8") as f:
        f.write(text)


def have(name: str) -> bool:
    p = os.path.join(RAW, name)
    return os.path.exists(p) and os.path.getsize(p) > 100


def shmu() -> None:
    for m in SHMU_MONTHS:
        name = f"shmu_daily_{m}.json"
        if not have(name):
            save(name, get(SHMU_URL.format(m=m)).content.decode("utf-8"))
            print(name)


def synop() -> None:
    for i, (a, b) in enumerate(SYNOP_BLOCKS):
        name = f"synop_11903_{a[:8]}.csv"
        if have(name):
            continue
        text = get(SYNOP_URL, {"block": "11903", "begin": a, "end": b}).text
        if "AAXX" not in text:
            raise RuntimeError(f"SYNOP {a}: no reports returned: {text[:200]}")
        save(name, text)
        print(name, text.count("\n"), "reports", flush=True)
        if i + 1 < len(SYNOP_BLOCKS):
            time.sleep(45)  # the service limits request rate


def open_meteo() -> None:
    base = {"latitude": LAT, "longitude": LON, "start_date": START, "end_date": END}
    jobs = {
        # gridded weather for the "no station" case
        "om_archive_daily.json": ("https://archive-api.open-meteo.com/v1/archive",
                                  dict(base, daily=DAILY, timezone="Europe/Bratislava")),
        "era5land_hourly.json": ("https://archive-api.open-meteo.com/v1/archive",
                                 dict(base, hourly="soil_moisture_0_to_7cm,soil_moisture_7_to_28cm",
                                      models="era5_land", timezone="UTC")),
    }
    for name, (url, params) in jobs.items():
        if not have(name):
            save(name, get(url, params).text)
            print(name)


def forecast_run(day: str) -> None:
    """One archived ECMWF IFS 00 UTC run: soil moisture and daily weather."""
    name = f"run_ecmwf_{day}.json"
    if have(name):
        return
    r = get("https://single-runs-api.open-meteo.com/v1/forecast", {
        "latitude": LAT, "longitude": LON, "run": f"{day}T00:00", "forecast_days": 16,
        "models": "ecmwf_ifs025", "timezone": "UTC",
        "daily": "precipitation_sum,et0_fao_evapotranspiration,temperature_2m_mean",
        "hourly": "soil_moisture_0_to_7cm,soil_moisture_7_to_28cm"})
    save(name, r.text)


def main() -> None:
    os.makedirs(RAW, exist_ok=True)
    shmu()
    open_meteo()
    days = [str(d.date()) for d in pd.date_range(RUN_FIRST, RUN_LAST)]
    failed = []

    def safe(day):
        try:
            forecast_run(day)
        except RuntimeError as exc:
            failed.append((day, str(exc)))

    with ThreadPoolExecutor(max_workers=3) as ex:
        list(ex.map(safe, days))
    print(f"forecast runs: {len(days) - len(failed)}/{len(days)}", failed[:3])
    synop()
    with open(os.path.join(RAW, "fetched.json"), "w") as f:
        json.dump({"at": pd.Timestamp.now(tz="UTC").isoformat(), "lat": LAT, "lon": LON}, f)


if __name__ == "__main__":
    main()
