"""From the 2026-09-25 result ("the drying model beats persistence at 7 days") to
today's numbers, changing one thing at a time. Uses option_one/drydown.py's own
fit and scoring on the frozen dataset.

    python bridge.py      -> outputs/bridge.csv
"""

from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import models as M
from run_a import FOLDS, OUT, load_dataset

drydown = M.M4.drydown


def fit_drying(node, data, segs, seed):
    weather = data["weather"]
    p = drydown.fit(segs, weather, node["air"], node["water"], split=False, seed=seed, maxiter=300, popsize=20)
    return drydown.DrydownParams(**p["params"])


def rows_for(label, node_id, segs, weather, prm, drift):
    e = drydown.horizon_errors(segs, weather, prm, drift)
    return [] if e.empty else [dict(r, case=label, node=node_id) for r in e.to_dict("records")]


def main():
    data = load_dataset()
    weather = data["weather"].loc["2026-07-01":]
    out = []

    # 1. exactly the 25 Sep run: 70/30 split of 07-01..09-24, validation from 30 Aug
    split_day = pd.Timestamp("2026-08-30")
    for n in M.NODES:
        node = data["nodes"][n]
        segs = [g[:"2026-09-24"] for g in node["segments"]]
        segs = [g for g in segs if g.notna().sum() >= drydown.MIN_SEGMENT_DAYS]
        cal, val = drydown.split_segments(segs, split_day)
        prm = fit_drying(node, data, cal, n)
        out += rows_for("1 as on 25 Sep (test 30 Aug-24 Sep)", n, val, weather, prm, drydown.mean_daily_drift(cal))

        # 2. same frozen fit, scored on everything after 24 Sep (never seen then)
        later = [g["2026-09-25":] for g in node["segments"]]
        later = [g[g.first_valid_index():] for g in later if g.first_valid_index() is not None]
        later = [g for g in later if g.notna().sum() >= drydown.MIN_SEGMENT_DAYS]
        out += rows_for("2 same frozen fit, 25 Sep-8 Nov", n, later, weather, prm, drydown.mean_daily_drift(cal))

        # 3. refit before each of the five test periods (today's protocol), drying only
        for first, last in FOLDS:
            cut = pd.Timestamp(first)
            train = [g[:cut - pd.Timedelta(days=1)] for g in node["segments"]]
            train = [g for g in train if g.notna().sum() >= drydown.MIN_SEGMENT_DAYS]
            test = [g[first:last] for g in node["segments"]]
            test = [g[g.first_valid_index():] for g in test if g.first_valid_index() is not None]
            test = [g for g in test if g.notna().sum() >= 2]
            prm = fit_drying(node, data, train, 0)
            out += [dict(r, period=first) for r in
                    rows_for("3 refit per period, 24 Aug-8 Nov", n, test, weather, prm, drydown.mean_daily_drift(train))]

    df = pd.DataFrame(out)
    df.to_csv(os.path.join(OUT, "bridge.csv"), index=False)

    def table(g):
        r = g.groupby(["node", "predictor"]).error.agg(rmse=lambda e: np.sqrt(np.mean(e ** 2)), n="size")
        return r.rmse.unstack().assign(n=r.n.unstack()["model"])

    seven = df[df.horizon == 7]
    for case, g in seven.groupby("case"):
        print(f"\n{case}: RMSE counts, 7 days ahead")
        print(table(g).round(1).to_string())
    print("\n3, split by test period (7 days ahead, nodes pooled as geometric mean of model/persistence)")
    for p, g in seven.dropna(subset=["period"]).groupby("period"):
        t = table(g)
        print(f"  {p}: model/persistence {np.exp(np.log(t.model / t.persistence).mean()):.2f}   n={int(t.n.sum())}")
    with open(os.path.join(M.ML, "option_one", "..", "..", "frontend", "src", "data", "droughtModel.json")) as f:
        d = json.load(f)
    print("\nstored on the dashboard (7 d drying RMSE):",
          {k: v["validation_rmse_7d_counts"] and round(v["validation_rmse_7d_counts"], 1) for k, v in d["nodes"].items()})


if __name__ == "__main__":
    main()
