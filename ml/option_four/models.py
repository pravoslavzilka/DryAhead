"""Candidate soil-moisture models. All work in raw counts (higher = drier), on
daily steps, with the same physical core: rain fills a surface store, overflow
wets the sensor, water above field capacity drains, and evaporative demand dries
the soil with the FAO-56 stress factor Ks.

    B0  baseline   today's dashboard design: drying and wetting fitted apart
    M1  staged     one continuous water balance with delayed infiltration,
                   fitted in two stages on multi-day forecasts
    M2  seasonal   M1 + temperature-dependent plant activity, non-linear
                   demand and a slow gravity-drainage loss
    M3  hybrid     M1 + a small ridge regression on what M1 gets wrong
    M4  adaptive   M1 + correction from the last days before each forecast

Every model sees one node only. Common interface:
    fit(node, data, cutoff)                    uses data strictly before cutoff
    predict(origins, H, rain_on=True)          -> array (len(origins), H + 1)
predict() starts from the observed reading on each origin day and uses only
readings up to that day, plus the weather for the forecast days.
"""

from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd
from scipy.optimize import differential_evolution

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "option_one"))

import drydown
import wetting
from config import LOCAL_TZ

HUBER = 60.0  # counts: errors beyond this (unexplained wettings, glitches) count linearly
FIT_HORIZON = 14


class Series:
    """One node's daily arrays on the common calendar."""

    def __init__(self, node: dict, data: dict):
        self.node, self.data = node, data
        self.days = node["daily"].index
        w = data["weather"].reindex(self.days)
        self.obs = node["daily"].to_numpy(float)
        self.et = w["et0_mm"].to_numpy(float)
        self.rain = w["rain_mm"].to_numpy(float)
        # air temperature, station (forecastable), trailing 7 days
        t = data["weather"]["t_mean"]
        self.t_air = t.reindex(self.days).to_numpy(float)
        self.t7 = t.rolling(7, min_periods=1).mean().reindex(self.days).to_numpy(float)
        n = len(self.days)
        nxt = np.minimum(np.arange(n) + 1, n - 1)
        # forcing of the step i -> i+1: a daily median sits around midday
        self.et_step = (self.et + self.et[nxt]) / 2
        self.rain_step = (self.rain + self.rain[nxt]) / 2
        self.t7_step = (self.t7 + self.t7[nxt]) / 2
        self.dt_step = self.t_air[nxt] - self.t_air
        self.floor = node["floor"]

    def index(self, day) -> int:
        return int(self.days.searchsorted(pd.Timestamp(day)))


def train_pairs(s: Series, end: int, horizon: int = FIT_HORIZON):
    """Origins with an observation, and targets that all lie before `end`."""
    origins = np.array([i for i in range(end - 1) if not np.isnan(s.obs[i])])
    k = np.arange(1, horizon + 1)
    tgt = origins[:, None] + k[None, :]
    ok = tgt < end
    obs = np.where(ok, s.obs[np.minimum(tgt, end - 1)], np.nan)
    return origins, obs


def huber_mean(err: np.ndarray, mask: np.ndarray) -> np.ndarray:
    a = np.abs(np.where(mask, err, 0.0))
    loss = np.where(a <= HUBER, 0.5 * a ** 2, HUBER * (a - 0.5 * HUBER))
    return loss.sum(axis=(-2, -1)) / mask.sum()


# --- M1 / M2: continuous water balance ---------------------------------------

class Unified:
    name = "M1 staged"
    names = ("fc", "wp", "p", "tau", "a", "s_top", "gain", "lam")

    def __init__(self, seed=0, maxiter=220, popsize=24):
        self.seed, self.maxiter, self.popsize = seed, maxiter, popsize

    def bounds(self, s: Series):
        counts = (s.floor - 100, s.node["air"] + 200)
        return [counts, counts, (0.05, 0.95), (0.3, 30.0), (0.0, 80.0), (0.0, 25.0), (0.0, 300.0), (0.15, 1.0)]

    def stores(self, s: Series, q: dict):
        """Surface store S and delayed-infiltration queue Q at the start of each
        step, plus the water reaching the sensor in that step. Depend only on
        rain and demand, never on the reading. Shapes (P, days)."""
        P, n = q["s_top"].shape[0], len(s.days)
        S, Q = np.zeros(P), np.zeros(P)
        S0, Q0 = np.zeros((P, n)), np.zeros((P, n))
        s_top, lam = q["s_top"][:, 0], q["lam"][:, 0]
        for i in range(n):
            S0[:, i], Q0[:, i] = S, Q
            S = S + s.rain_step[i]
            over = np.maximum(S - s_top, 0.0)
            S = np.maximum(S - over - s.et_step[i], 0.0)
            Q = (Q + over) * (1.0 - lam)
        return S0, Q0

    def demand(self, q, s: Series, idx, mult):
        return mult * q["a"] * s.et_step[idx]

    def extra_loss(self, q, x, s: Series, idx):
        return 0.0

    def step(self, q, s: Series, x, S, Q, idx, rain_on=True, mult=1.0):
        """One day for states x/S/Q (P, O) at calendar positions idx (O,)."""
        rain = s.rain_step[idx] if rain_on else 0.0
        S = S + rain
        over = np.maximum(S - q["s_top"], 0.0)
        S = np.maximum(S - over - s.et_step[idx], 0.0)
        Q = Q + over
        rel = q["lam"] * Q
        Q = Q - rel
        x = x - np.minimum(q["gain"] * rel, np.maximum(x - s.floor, 0.0))
        # drainage back towards field capacity
        x = x + np.maximum(q["fc"] - x, 0.0) * (1.0 - np.exp(-1.0 / q["tau"]))
        # drying with the FAO-56 stress factor
        taw = np.maximum(q["wp"] - q["fc"], 1.0)
        depl = np.maximum(x - q["fc"], 0.0)
        thr = q["p"] * taw
        ks = np.where(depl <= thr, 1.0, np.clip((taw - depl) / (taw - thr), 0.0, 1.0))
        new = x + ks * np.maximum(self.demand(q, s, idx, mult) + self.extra_loss(q, x, s, idx), 0.0)
        new = np.where((new > q["wp"]) & (x <= q["wp"]), q["wp"], new)
        return new, S, Q

    def run(self, q, s: Series, origins, H, rain_on=True, hook=None):
        """Forecast array (P, O, H+1). `hook(k, idx, x_prev, x_new)` may adjust each step."""
        P = q["fc"].shape[0]
        n = len(s.days)
        if rain_on:
            S0, Q0 = self.stores(s, q)
            S, Q = S0[:, origins], Q0[:, origins]
        else:
            S = Q = np.zeros((P, len(origins)))
        x = np.broadcast_to(s.obs[origins], (P, len(origins))).copy()
        out = [x]
        for k in range(H):
            idx = np.minimum(origins + k, n - 1)
            mult = hook.mult if hook is not None and hasattr(hook, "mult") else 1.0
            new, S, Q = self.step(q, s, x, S, Q, idx, rain_on, mult)
            if hook is not None:
                new = hook(k, idx, x, new)
            x = new
            out.append(x)
        return np.stack(out, axis=-1)

    def as_q(self, X: np.ndarray) -> dict:
        """X (n_params, P) -> {name: (P, 1)}"""
        return {n: X[i][:, None] for i, n in enumerate(self.names)}

    WET = ("s_top", "gain", "lam")

    @staticmethod
    def segment_pairs(s: Series, end: int, horizon: int = FIT_HORIZON):
        """Origins inside rain-free drying segments; targets stay in the same
        segment and before `end`."""
        origins, rows = [], []
        for seg in s.node["segments"]:
            first = s.index(seg.index[0])
            last = min(s.index(seg.index[-1]), end - 1)
            for i in range(first, last):
                if np.isnan(s.obs[i]):
                    continue
                row = np.full(horizon, np.nan)
                m = min(horizon, last - i)
                row[:m] = s.obs[i + 1:i + 1 + m]
                origins.append(i)
                rows.append(row)
        return np.array(origins), np.array(rows)

    def optimise(self, s, bounds, free, fixed, origins, obs, rain_on):
        """Differential evolution over the `free` parameters, the rest fixed."""
        mask = ~np.isnan(obs)
        target = np.nan_to_num(obs)

        def objective(X):
            P = X.shape[1]
            full = {n: np.full((P, 1), fixed.get(n, 0.0)) for n in self.names}
            for k, n in enumerate(free):
                full[n] = X[k][:, None]
            sim = self.run(full, s, origins, FIT_HORIZON, rain_on)[..., 1:]
            loss = huber_mean(sim - target, mask[None, ...])
            bad = (full["wp"] - full["fc"])[:, 0] < drydown.MIN_TAW_COUNTS
            return loss + np.where(bad, 1e9, 0.0)

        b = [bounds[self.names.index(n)] for n in free]
        res = differential_evolution(objective, b, seed=self.seed, maxiter=self.maxiter, popsize=self.popsize,
                                     tol=1e-7, mutation=(0.5, 1.2), recombination=0.8,
                                     vectorized=True, updating="deferred", polish=False)
        return dict(zip(free, (float(v) for v in res.x)))

    def gated_rain(self, s, bounds, dry, o, y, blocks=3, needed=0.95):
        """Use rain at this node only if it helps on training days the rain fit
        didn't see: three time blocks, each predicted by a fit on the other two.
        Otherwise the rain response is switched off."""
        off = {"s_top": 0.0, "gain": 0.0, "lam": 1.0}
        with_rain = without = 0.0
        for block in np.array_split(np.arange(len(o)), blocks):
            lo, hi = o[block[0]], o[block[-1]]
            keep = (o + FIT_HORIZON < lo) | (o > hi)  # no shared target days
            wet = self.optimise(s, bounds, list(self.WET), dry, o[keep], y[keep], True)
            mask, target = ~np.isnan(y[block]), np.nan_to_num(y[block])
            for params, is_rain in (({**dry, **wet}, True), ({**dry, **off}, False)):
                q = {n: np.array([[params[n]]]) for n in self.names}
                loss = huber_mean(self.run(q, s, o[block], FIT_HORIZON)[..., 1:] - target, mask[None, ...])[0]
                if is_rain:
                    with_rain += loss * mask.sum()
                else:
                    without += loss * mask.sum()
        self.rain_gain = 1 - with_rain / without
        if with_rain < needed * without:
            return self.optimise(s, bounds, list(self.WET), dry, o, y, True)
        return off

    def fit(self, node, data, cutoff):
        """Two stages, so rain errors can't distort how drying is learned:
        1. drying parameters from rain-free segments, rain switched off
        2. rain parameters on every day, drying held fixed, and only if they
           pass the held-out check in gated_rain"""
        s = Series(node, data)
        end = s.index(cutoff)
        bounds = self.bounds(s)
        dry_names = [n for n in self.names if n not in self.WET]
        o, y = self.segment_pairs(s, end)
        dry = self.optimise(s, bounds, dry_names, {"s_top": 0.0, "gain": 0.0, "lam": 1.0}, o, y, False)
        o, y = train_pairs(s, end)
        wet = self.gated_rain(s, bounds, dry, o, y)
        self.params = {n: {**dry, **wet}[n] for n in self.names}
        self.s = s
        self.q = {n: np.array([[v]]) for n, v in self.params.items()}
        return self

    def predict(self, origins, H, rain_on=True):
        return self.run(self.q, self.s, np.asarray(origins), H, rain_on)[0]


class Seasonal(Unified):
    name = "M2 seasonal"
    names = Unified.names + ("t0", "beta", "perc", "shape")

    def bounds(self, s):
        #            t0: temperature where plant uptake stops, beta: demand exponent,
        #            perc: slow gravity loss (counts/day when fully wet), shape: its curve
        return super().bounds(s) + [(-6.0, 12.0), (0.1, 1.5), (0.0, 120.0), (0.3, 4.0)]

    def demand(self, q, s, idx, mult):
        activity = np.clip((s.t7_step[idx] - q["t0"]) / (18.0 - q["t0"]), 0.1, 1.3)
        return mult * q["a"] * np.power(s.et_step[idx], q["beta"]) * activity

    def extra_loss(self, q, x, s, idx):
        # gravity keeps pulling water out of wet soil whatever the weather does
        wetness = np.clip((q["wp"] - x) / np.maximum(q["wp"] - s.floor, 1.0), 0.0, 1.0)
        return q["perc"] * np.power(wetness, q["shape"])


# --- M3: physics + learned residual ------------------------------------------

class Hybrid:
    name = "M3 hybrid"
    ALPHAS = (3.0, 10.0, 30.0, 100.0, 300.0, 1000.0)

    def __init__(self, base: Unified):
        self.base = base

    def features(self, s, idx, x):
        q = self.base.params
        wet = (x - q["fc"]) / max(q["wp"] - q["fc"], 1.0)
        prev = np.maximum(idx - 1, 0)
        cols = [s.et_step[idx], s.rain_step[idx], s.rain_step[prev],
                s.rain_step[prev] + s.rain_step[np.maximum(idx - 2, 0)] + s.rain_step[np.maximum(idx - 3, 0)],
                s.dt_step[idx], s.t7_step[idx], wet, wet ** 2]
        return np.stack(np.broadcast_arrays(*cols), axis=-1)

    @staticmethod
    def ridge(F, y, alpha):
        mu, sd = F.mean(0), F.std(0) + 1e-9
        Z = (F - mu) / sd
        w = np.linalg.solve(Z.T @ Z + alpha * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
        return mu, sd, w, y.mean()

    @staticmethod
    def apply(model, F):
        mu, sd, w, b = model
        return ((F - mu) / sd) @ w + b

    def fit(self, node, data, cutoff):
        """`base` must already be fitted on the same node and cutoff."""
        s = self.base.s
        end = s.index(cutoff)
        idx = np.array([i for i in range(end - 1) if not np.isnan(s.obs[i]) and not np.isnan(s.obs[i + 1])])
        one = self.base.predict(idx, 1)[:, 1]
        resid = s.obs[idx + 1] - one
        # robust target: a single unexplained wetting must not steer the regression
        lim = float(np.quantile(np.abs(resid), 0.9))
        y = np.clip(resid, -lim, lim)
        F = self.features(s, idx, s.obs[idx])
        cut = int(len(idx) * 0.75)
        scores = [np.mean(np.abs(self.apply(self.ridge(F[:cut], y[:cut], a), F[cut:]) - y[cut:])) for a in self.ALPHAS]
        none = np.mean(np.abs(y[cut:]))
        self.alpha = self.ALPHAS[int(np.argmin(scores))]
        # if no ridge beats "no correction" on the inner split, shrink it hard
        self.weight = 1.0 if min(scores) < none else 0.25
        self.model, self.lim, self.s = self.ridge(F, y, self.alpha), lim, s
        self.params = dict(self.base.params, alpha=self.alpha, weight=self.weight)
        return self

    def predict(self, origins, H, rain_on=True):
        def hook(k, idx, x_prev, x_new):
            F = self.features(self.s, idx, x_prev)
            if not rain_on:
                F[..., 1:4] = 0.0
            corr = np.clip(self.apply(self.model, F), -self.lim, self.lim) * self.weight
            return np.maximum(x_new + corr, np.minimum(self.s.floor, x_new))
        return self.base.run(self.base.q, self.s, np.asarray(origins), H, rain_on, hook)[0]


# --- M4: adjust from recent data at forecast time ----------------------------

class Adaptive:
    """Before each forecast, look at the last K days: how much faster or slower
    did the soil dry than the physics said (rate multiplier, shrunk towards 1),
    and which way has the physics been off (bias, fading with lead time)."""
    name = "M4 adaptive"
    GRID = [(K, shrink, rho, phi, damp) for K in (4, 7, 12) for shrink in (0.3, 1.0, 3.0, 1e9)
            for rho in (0.0, 0.25, 0.5) for phi in (0.4, 0.8) for damp in (0.5, 0.75, 1.0)]

    def __init__(self, base: Unified):
        self.base = base

    def recent(self, origins):
        """Per day pair (j, j+1): observed rise, physics rise, validity."""
        s = self.base.s
        n = len(s.days)
        idx = np.arange(n - 1)
        valid = ~np.isnan(s.obs[:-1]) & ~np.isnan(s.obs[1:])
        one = np.full(n - 1, np.nan)
        one[valid] = self.base.predict(idx[valid], 1)[:, 1]
        self.obs_inc = np.where(valid, s.obs[1:] - s.obs[:-1], 0.0)
        self.phys_inc = np.where(valid, np.nan_to_num(one) - s.obs[:-1], 0.0)
        self.valid = valid
        self.dry = valid & (s.rain_step[:-1] < 0.5) & (np.nan_to_num(self.obs_inc) > -3 * self.base.s.node["threshold"])

    def state(self, origins, K, shrink):
        mult, bias = np.ones(len(origins)), np.zeros(len(origins))
        for r, o in enumerate(origins):
            j = np.arange(max(o - K, 0), o)  # only pairs that end on or before the origin day
            d = j[self.dry[j]] if len(j) else j
            if len(d) >= 2:
                typical = max(float(np.mean(self.phys_inc[d] ** 2)), 25.0)
                lam = shrink * len(d) * typical
                mult[r] = np.clip((np.sum(self.obs_inc[d] * self.phys_inc[d]) + lam)
                                  / (np.sum(self.phys_inc[d] ** 2) + lam), 0.25, 3.0)
                bias[r] = np.median(self.obs_inc[d] - self.phys_inc[d])
        return mult, bias

    def forecast(self, origins, H, prm, rain_on=True):
        K, shrink, rho, phi, damp = prm
        mult, bias = self.state(origins, K, shrink)

        class Hook:
            pass

        class Correct(Hook):
            def __init__(self, floor):
                self.mult, self.floor = mult[None, :], floor

            def __call__(self, k, idx, x_prev, x_new):
                return np.maximum(x_new + rho * bias[None, :] * phi ** k, np.minimum(self.floor, x_new))

        out = self.base.run(self.base.q, self.base.s, np.asarray(origins), H, rain_on, Correct(self.base.s.floor))[0]
        # trust only part of the predicted *drying* (a rise); wetting is left whole
        change = out - out[:, :1]
        return out[:, :1] + np.where(change > 0, damp * change, change)

    def fit(self, node, data, cutoff):
        s = self.base.s
        end = s.index(cutoff)
        self.recent(None)
        origins, obs = train_pairs(s, end)
        mask = ~np.isnan(obs)
        target = np.nan_to_num(obs)
        losses = [huber_mean(self.forecast(origins, FIT_HORIZON, g)[:, 1:] - target, mask) for g in self.GRID]
        self.prm = self.GRID[int(np.argmin(losses))]
        self.params = dict(self.base.params, **dict(zip(("K", "shrink", "rho", "phi", "damp"), self.prm)))
        return self

    def predict(self, origins, H, rain_on=True):
        return self.forecast(np.asarray(origins), H, self.prm, rain_on)


# --- B0: the current dashboard design ----------------------------------------

class Baseline:
    """option_one as deployed: single-rate drying fitted on drying segments,
    wetting (none/linear/store, picked by leave-one-event-out) fitted on rain
    events, combined the way frontend/src/lib/droughtForecast.js does it."""
    name = "B0 current design"

    def __init__(self, seed=0, frozen: dict | None = None):
        self.seed, self.frozen = seed, frozen

    def fit(self, node, data, cutoff):
        s = Series(node, data)
        self.s = s
        if self.frozen is not None:  # the parameters live on the dashboard today
            self.dry = self.frozen["drying"]
            self.wet = self.frozen["wetting"]
            self.scale = 1.0
            return self
        cut = pd.Timestamp(cutoff)
        segs = [seg[:cut - pd.Timedelta(days=1)] for seg in node["segments"]]
        segs = [g for g in segs if g.notna().sum() >= drydown.MIN_SEGMENT_DAYS]
        weather = data["weather"]
        fitted = drydown.fit(segs, weather, node["air"], node["water"], split=False, seed=self.seed,
                             maxiter=200, popsize=20)["params"]
        self.dry = fitted
        self.wet = self.fit_wetting(node, data, cut.tz_localize(LOCAL_TZ).tz_convert("UTC"))
        self.params = dict(self.dry, **{f"wet_{k}": v for k, v in self.wet.items()})
        return self

    def fit_wetting(self, node, data, cut_utc):
        hourly = node["hourly_utc"]
        hourly = hourly[hourly.index < cut_utc]
        rain_min = data["rain_min"]
        events = wetting.rain_events(rain_min[(rain_min.index >= pd.Timestamp(node["start"], tz=LOCAL_TZ))
                                              & (rain_min.index < cut_utc)])
        if events.empty:
            return {"model": "none"}
        events = events[events.end + wetting.RESPONSE_WINDOW < cut_utc].reset_index(drop=True)

        def rain_during(w):
            until = w["peak"] + pd.Timedelta("24h" if w.get("slow") else "1h")
            return rain_min[w["onset"].tz_convert("UTC") - pd.Timedelta("18h"):until.tz_convert("UTC")].sum()

        blocked = [(w["onset"].tz_convert("UTC"),
                    (w["peak"] + pd.Timedelta("24h" if w.get("slow") else "0h")).tz_convert("UTC"))
                   for w in node["wettings"]
                   if w["onset"].tz_convert("UTC") < cut_utc and rain_during(w) < wetting.MIN_EVENT_MM]
        resp = wetting.measure_responses(hourly, events, node["threshold"], blocked) if len(events) else events
        if len(resp) < 3 or resp.responded.sum() < 2:
            return {"model": "none"}
        observed = resp["drop"].to_numpy()
        scores, fits = {}, {}
        for m in ("none", "linear", "store"):
            pred = wetting.Predictor(m, resp, data["rain_h"], data["et_h"], node["floor"])
            fits[m] = wetting.fit(pred, observed)
            scores[m] = float(np.mean((wetting.leave_one_out(pred, observed) - observed) ** 2))
        best = min(scores, key=scores.get)
        return {"model": best, "floor": node["floor"], **fits[best]}

    def predict(self, origins, H, rain_on=True):
        s, d, w = self.s, self.dry, self.wet
        prm = drydown.DrydownParams(d["raw_fc"], d["raw_wp"], d["p"], d["tau_d"], d["a"], d.get("b", d["a"]))
        n = len(s.days)

        def through(rain, et, store):
            if w["model"] == "linear":
                return rain, store
            if w["model"] != "store":
                return 0.0, store
            st = store + rain
            over = max(st - w["s_top"], 0.0)
            return over, max(st - over - et, 0.0)

        stores, st = np.zeros(n), 0.0
        for i in range(n):
            stores[i] = st
            st = through(s.rain[i], s.et[i], st)[1]
        out = np.zeros((len(origins), H + 1))
        scale = getattr(self, "scale", 1.0)
        for r, o in enumerate(origins):
            x, st = s.obs[o], stores[o]
            out[r, 0] = x
            for k in range(H):
                i = min(o + k, n - 1)
                if rain_on:
                    thr, st = through(s.rain[i], s.et[i], st)
                    x -= min(w.get("gain", 0.0) * thr, max(x - w.get("floor", s.floor), 0.0))
                et = s.et_step[i] * scale
                x = drydown.simulate(x, np.array([et]), np.array([0.0]),
                                     drydown.DrydownParams(prm.raw_fc, prm.raw_wp, prm.p, prm.tau_d, prm.a, 0.0))[1]
                out[r, k + 1] = x
        return out
