"""Checks that must hold before any score is believed:
  1. the vectorised bucket matches option_one/bucket_model.py
  2. no model's forecast changes when readings after the origin are scrambled
  3. no model's fit changes when readings from the cutoff on are scrambled

    python test_models.py
"""

from __future__ import annotations

import copy
import pickle

import numpy as np

import models as M
import weather as W
from run_a import load_dataset


def check_bucket(ctx):
    s = ctx.series[1]
    q = dict(theta_fc=0.30, theta_wp=0.12, Zr=300.0, Kc=0.9, p=0.5, tau_d=1.5, runoff_frac=0.1, cal_a=0.4, cal_b=0.05)
    m = M.FaoBucket()
    o, H = 60, 14
    mine = m.simulate({k: np.array([v]) for k, v in q.items()}, s, np.array([o]), H)[0, 0]
    air, water = s.node["air"], s.node["water"]
    theta0 = q["cal_a"] * (air - s.obs[o]) / (air - water) + q["cal_b"]
    params = M.bucket_model.BucketParams(**{k: q[k] for k in ("theta_fc", "theta_wp", "Zr", "Kc", "p", "tau_d", "runoff_frac")})
    theta = M.bucket_model.simulate(s.rain_step[o:o + H], s.et_step[o:o + H], params, S0=theta0)
    ref = s.obs[o] - (theta - theta0) / q["cal_a"] * (air - water)
    ref = np.maximum(ref, min(s.floor, s.obs[o]))
    err = np.abs(mine[1:] - ref).max()
    assert err < 1e-6, err
    print(f"bucket matches bucket_model.py (max diff {err:.1e} counts)")


def check_leakage(ctx, cutoff="2026-09-07", node=1):
    origin_cut = M.cut_index(ctx.series[node], cutoff)
    rng = np.random.default_rng(0)

    def scrambled(start):
        c = copy.copy(ctx)
        c.series = {}
        for n, s in ctx.series.items():
            s2 = copy.copy(s)
            obs = s.obs.copy()
            tail = obs[start:]
            obs[start:] = np.where(np.isnan(tail), tail, rng.uniform(1700, 3100, len(tail)))
            s2.obs = obs
            c.series[n] = s2
        # the split model reads the node's daily/hourly series and wettings directly
        day = ctx.series[node].days[start]
        nodes = {}
        for n, nd in ctx.data["nodes"].items():
            nd2 = dict(nd)
            hourly = nd["hourly_utc"].copy()
            late = hourly.index >= day.tz_localize(M.C1.LOCAL_TZ).tz_convert("UTC")
            hourly[late] = rng.uniform(1700, 3100, late.sum())
            nd2["hourly_utc"] = hourly
            nd2["segments"] = [self_scramble(g, day, rng) for g in nd["segments"]]
            nodes[n] = nd2
        c.data = dict(ctx.data, nodes=nodes)
        return c

    def self_scramble(seg, day, rng):
        g = seg.copy()
        late = g.index >= day
        g[late] = rng.uniform(1700, 3100, late.sum())
        return g

    o = origin_cut + 3
    while np.isnan(ctx.series[node].obs[o]):
        o += 1
    other = scrambled(origin_cut)
    after = scrambled(o + 1)
    for name, model in M.build().items():
        a = model.fit(ctx, node, cutoff).predict(ctx.series[node], np.array([o]), 14)
        s_after = after.series[node]
        b = model.predict(s_after, np.array([o]), 14)
        assert np.allclose(a, b), f"{name}: forecast changed with readings after the origin"
        m2 = M.build()[name].fit(other, node, cutoff)
        c = m2.predict(ctx.series[node], np.array([o]), 14)
        assert np.allclose(a, c, atol=1e-6), f"{name}: fit changed with readings on/after the cutoff: {np.abs(a - c).max()}"
        print(f"no leakage: {name}")


if __name__ == "__main__":
    data = load_dataset()
    ctx = M.Context(data, W.load_all(data)["zajezova"])
    check_bucket(ctx)
    check_leakage(ctx)
    print("all checks passed")
