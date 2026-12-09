"""HYDRUS-1D added to the drying comparison on the revised sensor filter. Same
forecasts, test periods, seed and weather cases as newfilter_drying.py. The
other models' predictions are read from its dry.csv.gz; only HYDRUS is run.
drying.md and drying_table.tex are not touched.

    python hydrus_drying.py          # resumable
    -> outputs/newfilter/drying_with_hydrus.md, hydrus_dry.csv.gz, hydrus_params.csv
"""

from __future__ import annotations

import os
import pickle
import time

import numpy as np
import pandas as pd

import newfilter_drying as D  # points separate.py at the revised dataset
import hydrus
import models as M
import report as R
import separate as S
import separate_nohydrus as N
import weather as W
from run_a import FOLDS

NAME = "HYDRUS-1D"
CACHE = os.path.join(D.DEST, "checkpoints_hydrus")
FITS = []


class Recorded(M.Hydrus1D):
    """The same model; keeps each fit's soil for the report."""

    def fit(self, ctx, node_id, cutoff):
        super().fit(ctx, node_id, cutoff)
        FITS.append(dict(self.params, node=node_id, fold=cutoff))
        return self


def only_hydrus():
    models = N._dry_models()
    hyd = Recorded(0)
    hyd.pairs = models[NAME].pairs  # drying segments, as for the other models
    return {NAME: hyd}


S.dry_models = only_hydrus


def main():
    os.makedirs(CACHE, exist_ok=True)
    jobs = [(source, n, a, b) for source in D.SOURCES for n in M.NODES for a, b in FOLDS]
    data = D.load_new()
    sources = W.load_all(data)
    for i, (source, n, a, b) in enumerate(jobs, 1):
        path = os.path.join(CACHE, f"dry_{source}_{n}_{a}.pkl")
        if os.path.exists(path):
            continue
        N.use(source)
        t = time.time()
        hydrus.build_library(S.context(data, sources).series[n], 0, threads=2)
        FITS.clear()
        rows = [dict(r, source=source) for r in S.dry_job((n, a, b))]
        with open(path + ".tmp", "wb") as f:
            pickle.dump((rows, [dict(p, source=source) for p in FITS]), f)
        os.replace(path + ".tmp", path)
        print(f"{i}/{len(jobs)} {source} node {n} {a}: {time.time() - t:.0f}s", flush=True)
    rows, fits = [], []
    for source, n, a, _ in jobs:
        with open(os.path.join(CACHE, f"dry_{source}_{n}_{a}.pkl"), "rb") as f:
            r, p = pickle.load(f)
        rows += r
        fits += p
    pd.DataFrame(rows).to_csv(os.path.join(D.DEST, "hydrus_dry.csv.gz"), index=False)
    pd.DataFrame(fits).to_csv(os.path.join(D.DEST, "hydrus_params.csv"), index=False)
    report()


def report():
    others = pd.read_csv(os.path.join(D.DEST, "dry.csv.gz"), parse_dates=["origin", "target"])
    mine = pd.read_csv(os.path.join(D.DEST, "hydrus_dry.csv.gz"), parse_dates=["origin", "target"])
    keys = ["source", "weather", "node", "fold", "origin", "h"]
    # HYDRUS must have exactly the forecasts the drying model has, once each
    base = others[others.model == M.MAIN].set_index(keys).sort_index()
    own = mine.set_index(keys).sort_index()
    assert own.index.is_unique and own.index.equals(base.index), "HYDRUS forecasts do not match"
    assert np.allclose(own.obs, base.obs) and np.allclose(own.x0, base.x0), "different readings"
    assert np.isfinite(own.pred).all(), "HYDRUS has missing predictions"
    both = pd.concat([others, mine], ignore_index=True)
    text = ["# Drying only, revised sensor filter, with HYDRUS-1D", "",
            "Written by hydrus_drying.py. RMSE / persistence RMSE, 1-14 days, geometric mean over",
            "nodes 1, 4, 5; seed 0. Same setup as drying.md.", ""]
    for case in D.CASES:
        part = both[(both.source == case[0]) & (both.weather == case[1]) & (both.h <= 14)]
        sc = R.Scores(part)
        shown = sc.table()[["model", "score 1-14 d", "95 % interval", "vs split model", "3 d", "7 d"]
                           + [f"node {n}" for n in sc.nodes]]
        text += [f"## {D.CASE_NAME[case]}: {len(sc.index)} forecasts", "", R.md(shown), ""]
    with open(os.path.join(D.DEST, "drying_with_hydrus.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(text) + "\n")
    print("\n".join(text))


if __name__ == "__main__":
    main()
