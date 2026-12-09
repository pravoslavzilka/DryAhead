"""Score the additions to the current design against SUCCESS_RULE.md.

    python run_variants.py
"""

from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd

import models as M
import run as R
import variants as V

FOLDS = R.DEV_FOLDS + R.HOLDOUT
SEEDS = (0, 1, 2)
B0 = "B0 current design"


def job(args):
    node_id, first, last, seed = args
    data = R.load()
    node = data["nodes"][node_id]
    s = M.Series(node, data)
    base = M.Baseline(seed=seed).fit(node, data, first)
    fitted = V.build(base, node, data, first, seed)
    # the rewritten simulator must reproduce B0 exactly before anything is compared
    origins = np.array([i for i in range(s.index(first), s.index(last)) if not np.isnan(s.obs[i])])
    for rain_on in (True, False):
        gap = np.max(np.abs(base.predict(origins, 14, rain_on) - fitted["check"].predict(origins, 14, rain_on)))
        assert gap < 1e-6, f"rewrite differs from B0 by {gap}"
    del fitted["check"]
    fitted = {B0: base, **fitted}
    rows = R.errors_for(fitted, s, node, data, first, last)
    for r in rows:
        r.update(node=node_id, fold=first, seed=seed)
    params = {n: getattr(m, "params", {}) for n, m in fitted.items() if n != B0}
    print(f"  done node {node_id} fold {first} seed {seed}", flush=True)
    return rows, {f"{node_id}|{first}|{seed}": params}


def main():
    df, params = R.run_jobs([(n, a, b, s) for n in R.NODES for a, b in FOLDS for s in SEEDS], job)
    df.to_csv(os.path.join(R.OUT, "errors_variants.csv"), index=False)
    with open(os.path.join(R.OUT, "params_variants.json"), "w") as f:
        json.dump(params, f, indent=1, default=float)

    res = {seed: R.tables(g)[1:] for seed, g in df.groupby("seed")}
    score = pd.DataFrame({seed: v[1] for seed, v in res.items()})
    print("\n===== pooled score per seed (all five periods; lower is better)")
    for task in ("full", "dry", "wet"):
        print(f"\n[{task}]"); print(score.loc[task].sort_values(0).round(3).to_string())

    print("\n===== per node, seed-average ratio")
    per = pd.concat({seed: v[0] for seed, v in res.items()}, axis=1).mean(axis=1)
    print(per.unstack(["task", "node"]).round(2).to_string())

    print("\n===== verdict against SUCCESS_RULE.md")
    for model in [m for m in score.loc["full"].index if m not in (B0, "persistence")]:
        line = []
        for task in ("full", "dry", "wet"):
            ok, margins, wins, worst = True, [], [], []
            for seed in SEEDS:
                pn, sc = res[seed]
                gain = sc[(task, B0)] - sc[(task, model)]
                diff = pn.loc[task].unstack("model")
                diff = diff[B0] - diff[model]  # positive = variant better
                margins.append(gain); wins.append(int((diff > 0.01).sum())); worst.append(float(-diff.min()))
                ok &= gain >= 0.03 and wins[-1] >= 2 and worst[-1] <= 0.10
            line.append(f"{task}: {'PASS' if ok else 'fail'} (gain {min(margins):+.3f}..{max(margins):+.3f}, "
                        f"nodes better {min(wins)}-{max(wins)}, worst node loss {max(worst):.2f})")
        print(f"{model:20s} " + " | ".join(line))


if __name__ == "__main__":
    main()
