"""Part A: walk-forward comparison of the forecasting models on the node data.

Same folds as option_four (five periods, 24 Aug - 8 Nov). A fold's models are
fitted on readings strictly before its first day. Every origin day in the fold
is forecast 1..14 days ahead (targets may run past the fold's end, never past
the dataset's end), and every model and weather source is scored on exactly
the same (node, origin, horizon) rows.

Weather:
    observed   the source's own measured weather for the forecast days too
               (a perfect weather forecast)
    forecast   fitted on station history; forecast days come from the archived
               ECMWF run of 00 UTC on the origin day, ET0 rescaled to the
               station on pre-fold data

    python run_a.py [seed ...]     (default: 0 1 2; WORKERS=3 by default)

Each finished job is saved to outputs/checkpoints/, so a stopped run resumes.
"""

from __future__ import annotations

import json
import os
import pickle
import sys
import time
from concurrent.futures import ProcessPoolExecutor

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np
import pandas as pd

import models as M
import weather as W

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")
DATASET = os.path.join(HERE, "..", "option_four", "data", "dataset.pkl")
FOLDS = [("2026-08-24", "2026-09-06"), ("2026-09-07", "2026-09-20"), ("2026-09-21", "2026-10-04"),
         ("2026-10-05", "2026-10-18"), ("2026-10-19", "2026-11-08")]
SOURCES = ("zajezova", "sliac", "openmeteo", "vigla")
H = 14
# ONLY="HYDRUS-1D" re-runs those models and merges them into the saved results
ONLY = [m for m in os.environ.get("ONLY", "").split(",") if m]


def load_dataset() -> dict:
    with open(DATASET, "rb") as f:
        return pickle.load(f)


def forecast_weather(day: str) -> pd.DataFrame:
    with open(os.path.join(HERE, "data", "raw", f"run_ecmwf_{day}.json")) as f:
        d = json.load(f)["daily"]
    out = pd.DataFrame({"rain_mm": d["precipitation_sum"], "et0_mm": d["et0_fao_evapotranspiration"],
                        "t_mean": d["temperature_2m_mean"]}, index=pd.to_datetime(d["time"]), dtype=float)
    return out.dropna()


def score_rows(s, origins, preds, last_target, meta):
    rows = []
    for r, o in enumerate(origins):
        for h in range(1, H + 1):
            t = o + h
            if t > last_target or np.isnan(s.obs[t]):
                continue
            rows.append(dict(meta, origin=s.days[o], target=s.days[t], h=h, x0=float(s.obs[o]),
                             obs=float(s.obs[t]), pred=float(preds[r, h])))
    return rows


def job(args):
    source, node_id, first, last, seed = args
    t0 = time.time()
    data = load_dataset()
    sources = W.load_all(data)
    ctx = M.Context(data, sources[source])
    s = ctx.series[node_id]
    end_day = pd.Timestamp(sources[source].get("last", W.DAYS[-1]))
    last_target = int(s.days.searchsorted(min(end_day, s.days[-1]), side="right")) - 1
    lo, hi = M.cut_index(s, first), M.cut_index(s, last)
    origins = np.array([i for i in range(lo, min(hi + 1, last_target)) if not np.isnan(s.obs[i])])
    if not len(origins):
        return [], {}

    operational = source == "zajezova"
    if operational:
        # station / forecast-archive ET0 ratio, from days before the fold only
        om = sources["openmeteo"]["daily"].et0_mm["2026-07-01":pd.Timestamp(first) - pd.Timedelta(days=1)]
        st = sources["zajezova"]["daily"].et0_mm.reindex(om.index)
        scale = float(st.sum() / om.sum())
        spliced = []
        for o in origins:
            fc = forecast_weather(str(s.days[o].date()))
            fc["et0_mm"] *= scale
            spliced.append(M.splice(s, o, fc))

    rows, params = [], {}
    for name, model in M.build(seed).items():
        if ONLY and name not in ONLY:
            continue
        model.fit(ctx, node_id, first)
        meta = {"source": source, "weather": "observed", "model": name, "node": node_id, "fold": first, "seed": seed}
        rows += score_rows(s, origins, model.predict(s, origins, H), last_target, meta)
        if operational:
            preds = np.vstack([model.predict(sp, np.array([o]), H) for sp, o in zip(spliced, origins)])
            rows += score_rows(s, origins, preds, last_target, dict(meta, weather="forecast"))
        params[name] = getattr(model, "params", {})
    print(f"  done {source} node {node_id} fold {first} seed {seed} in {time.time() - t0:.0f}s", flush=True)
    return rows, {f"{source}|{node_id}|{first}|{seed}": params}


CHECKPOINTS = os.path.join(OUT, "checkpoints")


def checkpoint_path(args) -> str:
    source, node_id, first, _, seed = args
    tag = "_" + "+".join(ONLY) if ONLY else ""
    return os.path.join(CHECKPOINTS, f"{source}_{node_id}_{first}_{seed}{tag}.pkl")


def checkpointed_job(args):
    """Run one job unless its result is already on disk, and save it at once.
    Delete outputs/checkpoints/ after changing a model or the data."""
    path = checkpoint_path(args)
    if os.path.exists(path):
        with open(path, "rb") as f:
            return pickle.load(f)
    result = job(args)
    with open(path + ".tmp", "wb") as f:
        pickle.dump(result, f)
    os.replace(path + ".tmp", path)
    return result


def build_libraries(jobs, workers):
    """HYDRUS-1D soil libraries, one per weather record and seed, built before
    the workers start so they only have to read them."""
    data = load_dataset()
    sources = W.load_all(data)
    for source, seed in sorted({(j[0], j[4]) for j in jobs}):
        t0 = time.time()
        s = M.Context(data, sources[source]).series[M.NODES[0]]
        M.hydrus.build_library(s, seed, workers)
        print(f"  HYDRUS library {source} seed {seed}: {time.time() - t0:.0f}s", flush=True)


def main(seeds, workers):
    os.makedirs(CHECKPOINTS, exist_ok=True)
    jobs = []
    for seed in seeds:
        for source in SOURCES:
            if seed != seeds[0] and source != "zajezova":
                continue  # optimiser-seed stability is checked on the full system only
            for n in M.NODES:
                for a, b in FOLDS:
                    if source == "vigla" and a > "2026-09-30":
                        continue
                    jobs.append((source, n, a, b, seed))
    rows, params = [], {}
    build_libraries(jobs, workers)
    done = sum(os.path.exists(checkpoint_path(j)) for j in jobs)
    print(f"{len(jobs)} jobs, {done} already saved, {workers} workers", flush=True)
    with ProcessPoolExecutor(max_workers=workers) as ex:
        for r, p in ex.map(checkpointed_job, jobs):
            rows += r
            params.update(p)
    df = pd.DataFrame(rows)
    if ONLY:
        old = pd.read_csv(os.path.join(OUT, "predictions_a.csv.gz"), parse_dates=["origin", "target"])
        df = pd.concat([old[~old.model.isin(ONLY)], df], ignore_index=True)
        with open(os.path.join(OUT, "params_a.json")) as f:
            merged = json.load(f)
        for k, v in params.items():
            merged.setdefault(k, {}).update(v)
        params = merged
    df.to_csv(os.path.join(OUT, "predictions_a.csv.gz"), index=False)
    with open(os.path.join(OUT, "params_a.json"), "w") as f:
        json.dump(params, f, indent=1, default=float)
    print(f"{len(jobs)} jobs, {len(df)} scored rows -> outputs/predictions_a.csv.gz")


if __name__ == "__main__":
    # each worker holds its own copy of the data and libraries; raise only if memory allows
    n_workers = int(os.environ.get("WORKERS", "3"))
    main([int(a) for a in sys.argv[1:]] or [0, 1, 2], n_workers)
