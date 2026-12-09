"""separate.py's drying and wetting comparisons for every model except
HYDRUS-1D, on local (Zajezova) and Open-Meteo weather. One process; each job is
saved, and a call stops starting new jobs after BUDGET seconds, so run it until
it prints the tables.

    python separate_nohydrus.py   -> outputs/sep_dry.csv.gz, sep_wet_all_models.csv
"""

from __future__ import annotations

import os
import pickle
import time

import numpy as np
import pandas as pd

import separate as S
from run_a import FOLDS, OUT, load_dataset

M, R = S.M, S.R
SOURCES = ("zajezova", "openmeteo")
SKIP = "HYDRUS-1D"
BUDGET = float(os.environ.get("BUDGET", "420"))
CACHE = os.path.join(OUT, "checkpoints", "separate")

_dry_models, _build, _et_scale = S.dry_models, M.build, S.et_scale
S.dry_models = lambda: {k: v for k, v in _dry_models().items() if k != SKIP}
M.build = lambda seed: {k: v for k, v in _build(seed).items() if k != SKIP}


def use(source: str):
    S.context = lambda data, sources: M.Context(data, sources[source])
    # ECMWF ET0 is rescaled to the station only when the station is the input
    S.et_scale = _et_scale if source == "zajezova" else (lambda sources, before: 1.0)


def main():
    os.makedirs(CACHE, exist_ok=True)
    jobs = [(kind, source, n, a, b) for kind in ("wet", "dry") for source in SOURCES
            for n in M.NODES for a, b in FOLDS]
    start = time.time()
    for kind, source, n, a, b in jobs:
        path = os.path.join(CACHE, f"{kind}_{source}_{n}_{a}.pkl")
        if os.path.exists(path):
            continue
        if time.time() - start > BUDGET:
            left = sum(not os.path.exists(os.path.join(CACHE, f"{k}_{s}_{i}_{f}.pkl")) for k, s, i, f, _ in jobs)
            print(f"paused: {left} of {len(jobs)} jobs left")
            return
        use(source)
        t = time.time()
        rows = [dict(r, source=source) for r in (S.wet_job if kind == "wet" else S.dry_job)((n, a, b))]
        with open(path + ".tmp", "wb") as f:
            pickle.dump(rows, f)
        os.replace(path + ".tmp", path)
        print(f"  {kind} {source} node {n} {a}: {time.time() - t:.0f}s", flush=True)

    frames = {"dry": [], "wet": []}
    for kind, source, n, a, _ in jobs:
        with open(os.path.join(CACHE, f"{kind}_{source}_{n}_{a}.pkl"), "rb") as f:
            frames[kind] += pickle.load(f)
    dry, wet = pd.DataFrame(frames["dry"]), pd.DataFrame(frames["wet"])
    dry.to_csv(os.path.join(OUT, "sep_dry.csv.gz"), index=False)
    wet.to_csv(os.path.join(OUT, "sep_wet_all_models.csv"), index=False)
    report(dry, wet)


def report(dry: pd.DataFrame, wet: pd.DataFrame):
    pd.set_option("display.width", 250)
    for (weather, source), part in dry.groupby(["weather", "source"], sort=False):
        sc = R.Scores(part[part.h <= 14])
        print(f"\nDRYING {source}, {weather} weather, {len(sc.index)} forecasts per model")
        print(sc.table()[["model", "score 1-14 d", "95 % interval", "vs split model", "3 d", "7 d"]
                         + [f"node {n}" for n in sc.nodes]].to_string(index=False))
        seven = part[part.h == 7]
        r = seven.groupby(["model", "node"]).apply(lambda x: np.sqrt(np.mean((x.pred - x.obs) ** 2)),
                                                   include_groups=False).unstack("node")
        print("7-day RMSE counts\n", r.round(1).to_string())
    for source, part in wet.groupby("source", sort=False):
        print(f"\nWETTING {source}, all full models, daily rise, measured rain")
        print(S.wet_summary(part, M.NAMES + ["no response"]).round(2).to_string(index=False))


if __name__ == "__main__":
    main()
