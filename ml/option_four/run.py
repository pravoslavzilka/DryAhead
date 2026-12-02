"""Walk-forward comparison of the option_four candidates.

Protocol, fixed before any candidate was run:
  * each node is fitted on its own data only
  * a fold's model sees nothing on or after the fold's first day
  * development folds (24 Aug - 18 Oct) choose the winner
  * the holdout (19 Oct - 8 Nov) is run only after the choice is saved
  * score = RMSE / persistence RMSE per node, averaged over horizons
    1/3/7/14 days, then geometric mean over nodes 1, 4, 5 (below 1 beats
    "nothing changes")
Three tasks:
  full  every day, rain and drying together (what a forecast has to do)
  dry   inside rain-free drying segments, rain switched off
  wet   per rain event >= 1 mm: how far the daily reading drops
Forecast weather is the weather that actually happened, so real forecasts
will do worse.

    python run.py dev        # fit + score development folds, save the choice
    python run.py holdout    # score the untouched final period
    python run.py node2      # apply the designs to node 2 on its own data
"""

from __future__ import annotations

import json
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

import models as M

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")
NODES = (1, 4, 5)
HORIZONS = (1, 3, 7, 14)
DEV_FOLDS = [("2026-08-24", "2026-09-06"), ("2026-09-07", "2026-09-20"),
             ("2026-09-21", "2026-10-04"), ("2026-10-05", "2026-10-18")]
HOLDOUT = [("2026-10-19", "2026-11-08")]
NODE2_FOLDS = [("2026-10-27", "2026-11-08")]
NAMES = ["B0 current design", "M1 staged", "M2 seasonal", "M3 hybrid", "M4 adaptive"]


def load():
    with open(os.path.join(HERE, "data", "dataset.pkl"), "rb") as f:
        return pickle.load(f)


def fit_all(node, data, cutoff, seed=0):
    base = M.Unified(seed=seed).fit(node, data, cutoff)
    fitted = {
        "B0 current design": M.Baseline(seed=seed).fit(node, data, cutoff),
        "M1 staged": base,
        "M2 seasonal": M.Seasonal(seed=seed).fit(node, data, cutoff),
        "M3 hybrid": M.Hybrid(base).fit(node, data, cutoff),
        "M4 adaptive": M.Adaptive(base).fit(node, data, cutoff),
    }
    return fitted


def errors_for(models: dict, s: M.Series, node: dict, data: dict, first: str, last: str) -> list[dict]:
    lo, hi = s.index(first), s.index(last)  # inclusive
    rows = []

    def add(task, model, origin, h, pred, obs):
        rows.append({"task": task, "model": model, "origin": str(s.days[origin].date()), "h": h,
                     "pred": float(pred), "obs": float(obs), "error": float(pred - obs)})

    def forecasts(task, origins, targets_end, rain_on, key_h=HORIZONS):
        if not len(origins):
            return
        preds = {n: m.predict(origins, max(key_h), rain_on) for n, m in models.items()}
        for r, o in enumerate(origins):
            for h in key_h:
                t = o + h
                if t > targets_end[r] or np.isnan(s.obs[t]):
                    continue
                add(task, "persistence", o, h, s.obs[o], s.obs[t])
                for n, p in preds.items():
                    add(task, n, o, h, p[r, h], s.obs[t])

    # full: any observed origin in the fold, target inside the fold
    origins = np.array([i for i in range(lo, hi) if not np.isnan(s.obs[i])])
    forecasts("full", origins, np.full(len(origins), hi), True)

    # dry: inside drying segments clipped to the fold
    o_dry, end_dry = [], []
    for seg in node["segments"]:
        part = seg[first:last]
        if part.notna().sum() < 2:
            continue
        end = s.index(part.index[-1])
        for day, v in part.items():
            if not np.isnan(v) and s.index(day) < end:
                o_dry.append(s.index(day))
                end_dry.append(end)
    forecasts("dry", np.array(o_dry), np.array(end_dry), False)

    # wet: rain events that start in the fold
    rain_min = data["rain_min"]
    ev = M.wetting.rain_events(rain_min[rain_min.index >= pd.Timestamp("2026-07-01", tz=M.LOCAL_TZ)])
    for e in ev.itertuples():
        if e.mm < 1.0:
            continue
        d0 = e.start.tz_convert(M.LOCAL_TZ).tz_localize(None).normalize()
        d1 = e.end.tz_convert(M.LOCAL_TZ).tz_localize(None).normalize() + pd.Timedelta(days=2)
        if d0 < pd.Timestamp(first) or d0 > pd.Timestamp(last):
            continue
        o = s.index(d0) - 1
        end = min(s.index(d1), hi)
        if o < 0 or np.isnan(s.obs[o]) or end - o < 2 or np.all(np.isnan(s.obs[o + 1:end + 1])):
            continue
        valid = np.where(~np.isnan(s.obs[o + 1:end + 1]))[0] + 1
        observed = max(s.obs[o] - np.min(s.obs[o + valid]), 0.0)
        add("wet", "persistence", o, 0, 0.0, observed)
        for n, m in models.items():
            p = m.predict(np.array([o]), end - o, True)[0]
            add("wet", n, o, 0, max(p[0] - np.min(p[valid]), 0.0), observed)
    return rows


def job(args):
    node_id, first, last, seed, frozen = args
    data = load()
    node = data["nodes"][node_id]
    s = M.Series(node, data)
    fitted = fit_all(node, data, first, seed)
    if frozen:
        fitted["dashboard as deployed"] = M.Baseline(frozen=frozen).fit(node, data, first)
        fitted["dashboard as deployed"].scale = 1.0
    rows = errors_for(fitted, s, node, data, first, last)
    for r in rows:
        r.update(node=node_id, fold=first, seed=seed)
    params = {n: getattr(m, "params", {}) for n, m in fitted.items()}
    print(f"  done node {node_id} fold {first} seed {seed}", flush=True)
    return rows, {f"{node_id}|{first}|{seed}": params}


def run(jobs):
    return run_jobs(jobs, job)


def run_jobs(jobs, fn):
    rows, params = [], {}
    with ProcessPoolExecutor(max_workers=8) as ex:
        for r, p in ex.map(fn, jobs):
            rows += r
            params.update(p)
    return pd.DataFrame(rows), params


def tables(df: pd.DataFrame):
    """RMSE per task/node/horizon/model, and the skill score per task/model."""
    rmse = df.groupby(["task", "node", "h", "model"])["error"].agg(
        rmse=lambda e: float(np.sqrt(np.mean(e ** 2))), n="size").reset_index()
    ref = rmse[rmse.model == "persistence"].set_index(["task", "node", "h"])["rmse"]
    rmse["ratio"] = rmse["rmse"] / ref.reindex(pd.MultiIndex.from_frame(rmse[["task", "node", "h"]])).to_numpy()
    per_node = rmse.groupby(["task", "node", "model"])["ratio"].mean()
    score = np.exp(np.log(per_node).groupby(["task", "model"]).mean())
    return rmse, per_node, score


def report(df, label):
    rmse, per_node, score = tables(df)
    print(f"\n===== {label}: score = RMSE / persistence (geometric mean over nodes; lower is better)")
    print(score.unstack("task").sort_values("full").round(3).to_string())
    print("\nper node:")
    print(per_node.unstack(["task", "node"]).round(2).to_string())
    print("\nRMSE in raw counts:")
    print(rmse.pivot_table(index=["task", "node", "h", "n"], columns="model", values="rmse").round(0).to_string())
    return score


def main(stage: str):
    os.makedirs(OUT, exist_ok=True)
    choice_path = os.path.join(OUT, "choice.json")
    if stage == "dev":
        df, params = run([(n, a, b, 0, None) for n in NODES for a, b in DEV_FOLDS])
        score = report(df, "DEVELOPMENT folds")
        cand = score.drop("persistence", level="model")
        choice = {task: cand[task].idxmin() for task in ("full", "dry", "wet")}
        with open(choice_path, "w") as f:
            json.dump({"chosen_on": "development folds only", **choice,
                       "scores": {f"{t}|{m}": float(v) for (t, m), v in score.items()}}, f, indent=2)
        print("\nchosen on development folds:", choice)
    elif stage == "holdout":
        assert os.path.exists(choice_path), "run `dev` first: the choice must be saved before the holdout"
        with open(os.path.join(HERE, "..", "..", "frontend", "src", "data", "droughtModel.json")) as f:
            deployed = json.load(f)
        jobs = []
        for n in NODES:
            d = deployed["nodes"][str(n)]
            frozen = {"drying": d["drying"], "wetting": d["wetting"]}
            jobs += [(n, a, b, seed, frozen) for a, b in HOLDOUT for seed in (0, 1, 2)]
        df, params = run(jobs)
        report(df[df.seed == 0], "HOLDOUT 19 Oct - 8 Nov (seed 0)")
        print("\nstability across optimiser seeds (holdout score per seed):")
        print(pd.DataFrame({seed: tables(g)[2] for seed, g in df.groupby("seed")}).round(3).to_string())
    elif stage == "node2":
        df, params = run([(2, a, b, 0, None) for a, b in NODE2_FOLDS])
        report(df, "NODE 2 (own data only: fit 13-26 Oct, test 27 Oct - 8 Nov)")
    else:
        raise SystemExit(__doc__)
    df.to_csv(os.path.join(OUT, f"errors_{stage}.csv"), index=False)
    with open(os.path.join(OUT, f"params_{stage}.json"), "w") as f:
        json.dump(params, f, indent=2, default=float)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "")
