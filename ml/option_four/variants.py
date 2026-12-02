"""Additions to the CURRENT design (B0), one at a time. Each keeps B0's physics
and fitted parameters except for the one thing it changes, and each can decline
(its search includes "no change").

    V1  recent rate     drying rate re-scaled from the last few days
    V2  weather resid.  small, clipped ridge correction from weather only
    V3  state rain      rain response depends on how wet the soil already is
    V4  drainage        rebound after a wetting, separate from slow drying
    V5d drying weights  separate weights: sun, wind x dryness, dryness,
                        temperature, constant loss
    V5w rain weights    rain intensity, and how fast the top layer dries
    V5  both weight sets
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import differential_evolution

import models as M
import drydown
import wetting
from config import LOCAL_TZ

H_FIT = M.FIT_HORIZON


class Design(M.Baseline):
    """B0 re-written to run all origins at once, with four places to plug into:
    demand(), rain_gain(), correction() and the rebound pool."""

    def fit_from(self, base: M.Baseline, node, data):
        self.s, self.node, self.data = base.s, node, data
        self.dry, self.wet = dict(base.dry), dict(base.wet)
        self.rebound = (0.0, 1.0)  # (fraction f, time constant, days)
        s = self.s
        d = data["weather"].reindex(s.days)
        step = lambda v: (v + v[np.minimum(np.arange(len(v)) + 1, len(v) - 1)]) / 2
        self.rad, self.aero = step(d["rad_mm"].to_numpy()), step(d["aero_mm"].to_numpy())
        self.vpd, self.t7p = step(d["vpd_kpa"].to_numpy()), np.maximum(s.t7_step, 0.0) / 10
        peak = data["rain_h"].tz_convert(LOCAL_TZ).resample("1D").max()
        peak.index = peak.index.tz_localize(None)
        self.peak = peak.reindex(s.days).fillna(0.0).to_numpy()
        # observed day-to-day falls larger than the node's daily swing: wettings
        fall = np.r_[0.0, s.obs[:-1] - s.obs[1:]]
        self.fell = np.where(np.nan_to_num(fall) > node["threshold"], np.nan_to_num(fall), 0.0)
        return self

    # --- pluggable pieces -------------------------------------------------
    def demand(self, idx, mult):
        return mult * self.dry["a"] * self.s.et_step[idx]

    def store_et(self, i):
        return self.s.et[i] * self.wet.get("k_et", 1.0)

    def gain(self, i, x):
        g = self.wet.get("gain", 0.0)
        if "k_state" in self.wet:  # drier soil above the floor responds differently
            dryness = np.clip((x - self.s.floor) / (self.s.node["air"] - self.s.floor), 0.02, 1.0)
            g = g * (dryness / 0.5) ** self.wet["k_state"]
        if "w_int" in self.wet:
            g = g * np.exp(self.wet["w_int"] * (np.log1p(self.peak[i]) - 1.0))
        return g

    def correction(self, idx, rain_on):
        return 0.0

    def pool_at(self, origins):
        """Rebound still pending at each origin from wettings already observed."""
        f, tau = self.rebound
        keep = np.exp(-1.0 / tau)
        pool = np.zeros(len(origins))
        for back in range(0, 5):
            j = origins - back
            pool += np.where(j >= 0, self.fell[np.maximum(j, 0)], 0.0) * f * keep ** back
        return pool

    # --- simulation -------------------------------------------------------
    def stores(self):
        s, w = self.s, self.wet
        out, st = np.zeros(len(s.days)), 0.0
        if w["model"] in ("store",):
            for i in range(len(s.days)):
                out[i] = st
                st = st + s.rain[i]
                st = max(st - max(st - w["s_top"], 0.0) - self.store_et(i), 0.0)
        return out

    def predict(self, origins, H, rain_on=True, mult=None):
        s, d, w = self.s, self.dry, self.wet
        origins = np.asarray(origins)
        n = len(s.days)
        mult = np.ones(len(origins)) if mult is None else mult
        fc, wp, p = d["raw_fc"], d["raw_wp"], d["p"]
        taw, thr_dep = wp - fc, p * (wp - fc)
        drain = 1.0 - np.exp(-1.0 / d["tau_d"])
        f, tau_r = self.rebound
        release = 1.0 - np.exp(-1.0 / tau_r)
        pool = self.pool_at(origins)
        x = s.obs[origins].copy()
        st = self.stores()[origins]
        out = [x.copy()]
        for k in range(H):
            i = np.minimum(origins + k, n - 1)
            if rain_on and w["model"] != "none":
                if w["model"] == "linear":
                    through = s.rain[i]
                else:
                    st = st + s.rain[i]
                    through = np.maximum(st - w["s_top"], 0.0)
                    st = np.maximum(st - through - self.store_et(i), 0.0)
                drop = np.minimum(self.gain(i, x) * through, np.maximum(x - w.get("floor", s.floor), 0.0))
                x = x - drop
                pool = pool + f * drop
            back = pool * release
            pool = pool - back
            x = x + back
            x = np.where(x < fc, x + (fc - x) * drain, x)
            depl = np.maximum(x - fc, 0.0)
            ks = np.where(depl <= thr_dep, 1.0, np.clip((taw - depl) / (taw - thr_dep), 0.0, 1.0))
            new = x + ks * np.maximum(self.demand(i, mult), 0.0)
            new = np.where((new > wp) & (x <= wp), wp, new)
            corr = self.correction(i, rain_on)
            x = np.maximum(new + corr, np.minimum(s.floor, new))
            out.append(x.copy())
        return np.stack(out, axis=1)

    # --- shared training helpers -----------------------------------------
    def full_loss(self, end, mult_fn=None):
        o, y = M.train_pairs(self.s, end)
        sim = self.predict(o, H_FIT, True, None if mult_fn is None else mult_fn(o))[:, 1:]
        return float(M.huber_mean(sim - np.nan_to_num(y), ~np.isnan(y)))

    def one_step(self, end):
        """Training days with this reading and the next: B0's one-day misses."""
        s = self.s
        idx = np.array([i for i in range(end - 1) if not np.isnan(s.obs[i]) and not np.isnan(s.obs[i + 1])])
        return idx, self.predict(idx, 1)[:, 1]


class RecentRate(Design):
    name = "V1 recent rate"
    GRID = [(K, shrink) for K in (4, 7, 12) for shrink in (0.3, 1.0, 3.0)] + [(0, 0.0)]

    def multipliers(self, origins, K, shrink):
        out = np.ones(len(origins))
        if not K:
            return out
        for r, o in enumerate(origins):
            j = np.arange(max(o - K, 0), o)  # pairs that end on or before the origin
            j = j[self.dry_pair[j]] if len(j) else j
            if len(j) >= 2:
                lam = shrink * len(j) * max(float(np.mean(self.phys[j] ** 2)), 25.0)
                out[r] = np.clip((np.sum(self.seen[j] * self.phys[j]) + lam)
                                 / (np.sum(self.phys[j] ** 2) + lam), 0.25, 3.0)
        return out

    def train(self, end):
        s = self.s
        n = len(s.days) - 1
        valid = ~np.isnan(s.obs[:-1]) & ~np.isnan(s.obs[1:])
        one = np.zeros(n)
        one[valid] = self.predict(np.arange(n)[valid], 1)[:, 1]
        self.seen = np.where(valid, np.nan_to_num(s.obs[1:] - s.obs[:-1]), 0.0)
        self.phys = np.where(valid, one - np.nan_to_num(s.obs[:-1]), 0.0)
        self.dry_pair = valid & (s.rain_step[:-1] < 0.5) & (self.seen > -self.node["threshold"])
        losses = [self.full_loss(end, lambda o: self.multipliers(o, *g)) for g in self.GRID]
        self.choice = self.GRID[int(np.argmin(losses))]
        self.params = {"K_days": self.choice[0], "shrink": self.choice[1]}
        return self

    def predict(self, origins, H, rain_on=True, mult=None):
        if mult is None and hasattr(self, "choice"):
            mult = self.multipliers(np.asarray(origins), *self.choice)
        return super().predict(origins, H, rain_on, mult)


class WeatherResidual(Design):
    name = "V2 weather resid."
    ALPHAS = (10.0, 30.0, 100.0, 300.0, 1000.0)

    def features(self, idx, rain_on=True):
        s = self.s
        prev = np.maximum(idx - 1, 0)
        rain = (s.rain_step[idx], s.rain_step[prev]) if rain_on else (np.zeros(len(idx)),) * 2
        return np.stack([self.rad[idx], self.aero[idx], *rain, s.dt_step[idx], s.t7_step[idx]], axis=1)

    def train(self, end):
        self.model = None
        idx, one = self.one_step(end)
        resid = self.s.obs[idx + 1] - one
        lim = float(np.quantile(np.abs(resid), 0.75))  # tight limit per day
        y = np.clip(resid, -lim, lim)
        F = self.features(idx)
        cut = int(len(idx) * 0.75)
        err = [np.mean(np.abs(np.clip(M.Hybrid.apply(M.Hybrid.ridge(F[:cut], y[:cut], a), F[cut:]), -lim, lim)
                              - y[cut:])) for a in self.ALPHAS]
        use = min(err) < np.mean(np.abs(y[cut:]))  # otherwise switched off
        alpha = self.ALPHAS[int(np.argmin(err))]
        if use:
            self.model, self.lim = M.Hybrid.ridge(F, y, alpha), lim
        self.params = {"used": bool(use), "alpha": alpha, "limit_counts": lim}
        return self

    def correction(self, idx, rain_on):
        if getattr(self, "model", None) is None:
            return 0.0
        return np.clip(M.Hybrid.apply(self.model, self.features(idx, rain_on)), -self.lim, self.lim)


# --- rain response variants, chosen by leave-one-event-out like B0 ------------

def responses(node, data, cut_utc):
    """Training rain events and measured drops, exactly as B0 builds them."""
    hourly = node["hourly_utc"]
    hourly = hourly[hourly.index < cut_utc]
    rain_min = data["rain_min"]
    events = wetting.rain_events(rain_min[(rain_min.index >= pd.Timestamp(node["start"], tz=LOCAL_TZ))
                                          & (rain_min.index < cut_utc)])
    if events.empty:
        return events
    events = events[events.end + wetting.RESPONSE_WINDOW < cut_utc].reset_index(drop=True)

    def rain_during(w):
        until = w["peak"] + pd.Timedelta("24h" if w.get("slow") else "1h")
        return rain_min[w["onset"].tz_convert("UTC") - pd.Timedelta("18h"):until.tz_convert("UTC")].sum()

    blocked = [(w["onset"].tz_convert("UTC"),
                (w["peak"] + pd.Timedelta("24h" if w.get("slow") else "0h")).tz_convert("UTC"))
               for w in node["wettings"]
               if w["onset"].tz_convert("UTC") < cut_utc and rain_during(w) < wetting.MIN_EVENT_MM]
    return wetting.measure_responses(hourly, events, node["threshold"], blocked) if len(events) else events


class RainChoice:
    """Candidate rain responses: B0's own (none/linear/store) plus extended ones
    that add one or two weighted factors. gain is solved in closed form."""
    S_TOP = np.arange(0.0, 25.1, 1.0)

    def __init__(self, resp, node, data):
        self.r, self.node, self.data = resp, node, data
        self.obs = resp["drop"].to_numpy()
        self.room = (resp["x_before"] - node["floor"]).clip(lower=0).to_numpy()
        self.dryness = np.clip(self.room / (node["air"] - node["floor"]), 0.02, 1.0)
        self.peak = resp["peak_mm_h"].to_numpy()
        self.cache = {}

    def through(self, s_top, k_et):
        if s_top is None:
            return self.r["mm"].to_numpy()
        key = (s_top, k_et)
        if key not in self.cache:
            p = wetting.Predictor("store", self.r, self.data["rain_h"], self.data["et_h"] * k_et, self.node["floor"])
            self.cache[key] = p.through(s_top)
        return self.cache[key]

    def design_matrix(self, kind):
        """All settings of one extended kind -> (settings, unit-gain drops, penalty)."""
        sets, rows, pen = [], [], []
        for s_top in [None, *self.S_TOP]:
            k_ets = (1.0,) if s_top is None or kind == "state" else (0.3, 1.0, 3.0)
            for k_et in k_ets:
                th = self.through(s_top, k_et)
                values = (-2, -1, -0.5, 0, 0.5, 1, 2) if kind == "state" else (-1, -0.5, -0.25, 0, 0.25, 0.5, 1)
                for v in values:
                    factor = ((self.dryness / 0.5) ** v if kind == "state"
                              else np.exp(v * (np.log1p(self.peak) - 1.0)))
                    sets.append((s_top, k_et, v))
                    rows.append(th * factor)
                    # small pull towards "factor has no effect"
                    pen.append(0.02 * (v ** 2 + np.log(k_et) ** 2))
        return sets, np.array(rows), np.array(pen)

    def fit_kind(self, kind, mask):
        sets, U, pen = self.cache.setdefault(("matrix", kind), self.design_matrix(kind))
        num, den = U[:, mask] @ self.obs[mask], (U[:, mask] ** 2).sum(1)
        g = np.clip(np.divide(num, den, out=np.zeros_like(num), where=den > 0), 0, 300)
        pred = np.minimum(g[:, None] * U, self.room[None, :])
        mse = ((pred[:, mask] - self.obs[mask]) ** 2).mean(1)
        k = int(np.argmin(mse * (1 + pen)))
        return sets[k], float(g[k]), pred[k]

    def loo(self, kind):
        n = len(self.obs)
        return float(np.mean([(self.fit_kind(kind, np.arange(n) != i)[2][i] - self.obs[i]) ** 2 for i in range(n)]))

    def b0_loo(self, kind):
        p = wetting.Predictor(kind, self.r, self.data["rain_h"], self.data["et_h"], self.node["floor"])
        return float(np.mean((wetting.leave_one_out(p, self.obs) - self.obs) ** 2))


def extended_wet(base_wet, node, data, cut_utc, kind):
    """B0's rain model unless the extended one predicts left-out events better."""
    resp = responses(node, data, cut_utc)
    if len(resp) < 3 or resp.responded.sum() < 2:
        return base_wet
    rc = RainChoice(resp, node, data)
    current = rc.b0_loo(base_wet["model"])
    if rc.loo(kind) >= current:
        return base_wet
    (s_top, k_et, v), g, _ = rc.fit_kind(kind, np.ones(len(rc.obs), bool))
    wet = {"model": "linear" if s_top is None else "store", "gain": g, "floor": node["floor"]}
    if s_top is not None:
        wet.update(s_top=float(s_top), k_et=k_et)
    wet["k_state" if kind == "state" else "w_int"] = float(v)
    return wet


class StateRain(Design):
    name = "V3 state rain"

    def train(self, end):
        cut = self.s.days[end].tz_localize(LOCAL_TZ).tz_convert("UTC")
        self.wet = extended_wet(self.wet, self.node, self.data, cut, "state")
        self.params = {k: v for k, v in self.wet.items() if k != "floor"}
        return self


class RainWeights(Design):
    name = "V5w rain weights"

    def train(self, end):
        cut = self.s.days[end].tz_localize(LOCAL_TZ).tz_convert("UTC")
        self.wet = extended_wet(self.wet, self.node, self.data, cut, "weights")
        self.params = {k: v for k, v in self.wet.items() if k != "floor"}
        return self


# --- refitted drying: drainage rebound, or weighted drying factors -------------

class RefitDrying(Design):
    """Re-fit drying on rain-free segments with an extended equation, then keep
    it only if it beats B0's drying on the last quarter of those segments."""
    seed = 0

    def segments(self, end):
        return M.Unified.segment_pairs(self.s, end)

    def loss_on(self, o, y):
        sim = self.predict(o, H_FIT, False)[:, 1:]
        return float(M.huber_mean(sim - np.nan_to_num(y), ~np.isnan(y)))

    def optimise(self, o, y):
        def objective(v):
            self.apply(v)
            if self.dry["raw_wp"] - self.dry["raw_fc"] < drydown.MIN_TAW_COUNTS:
                return 1e12
            return self.loss_on(o, y) + self.penalty(v)

        res = differential_evolution(objective, self.bounds(), seed=self.seed, maxiter=60, popsize=12,
                                     tol=1e-7, mutation=(0.5, 1.3), recombination=0.8, polish=False,
                                     x0=self.start())
        self.apply(res.x)

    def train(self, end):
        o, y = self.segments(end)
        base_dry, base_rebound = dict(self.dry), self.rebound
        base_demand = self.__dict__.get("weights")
        self.base_dry = base_dry
        cut = int(len(o) * 0.75)
        self.optimise(o[:cut], y[:cut])
        better = self.loss_on(o[cut:], y[cut:])
        self.dry, self.rebound, self.weights = dict(base_dry), base_rebound, base_demand
        keep = better < 0.97 * self.loss_on(o[cut:], y[cut:])
        if keep:
            self.optimise(o, y)
        self.params = dict(self.report(), used=bool(keep))
        return self

    def core_bounds(self):
        counts = (self.s.floor - 100, self.s.node["air"] + 200)
        return [counts, counts, (0.05, 0.95), (0.1, 10.0)]

    def apply_core(self, v):
        self.dry.update(raw_fc=v[0], raw_wp=v[1], p=v[2], tau_d=v[3])

    def core_start(self):
        b = self.base_dry
        return [np.clip(b[k], *lim) for k, lim in zip(("raw_fc", "raw_wp", "p", "tau_d"), self.core_bounds())]


class Drainage(RefitDrying):
    name = "V4 drainage"

    def bounds(self):
        return self.core_bounds() + [(0.0, 60.0), (0.0, 0.9), (0.3, 8.0)]

    def apply(self, v):
        self.apply_core(v)
        self.dry["a"] = v[4]
        self.rebound = (v[5], v[6])

    def start(self):
        return self.core_start() + [self.base_dry["a"], 0.0, 1.5]

    def penalty(self, v):
        return 0.0

    def report(self):
        return {"rebound_fraction": float(self.rebound[0]), "rebound_days": float(self.rebound[1]),
                "tau_d": float(self.dry["tau_d"])}


class DryWeights(RefitDrying):
    """demand = w_sun*rad + w_wind*aero + w_dry*VPD + w_temp*T/10 + constant,
    all non-negative, pulled towards B0's single rate (w_sun = w_wind = a)."""
    name = "V5d drying weights"
    KEYS = ("sun", "wind_x_dryness", "dryness", "temperature", "constant")
    SCALE = np.array([15.0, 15.0, 10.0, 8.0, 6.0])
    STRENGTH = 8.0  # penalty in loss units per squared scaled departure

    def demand(self, idx, mult):
        w = getattr(self, "weights", None)
        if w is None:
            return super().demand(idx, mult)
        return mult * (w[0] * self.rad[idx] + w[1] * self.aero[idx] + w[2] * self.vpd[idx]
                       + w[3] * self.t7p[idx] + w[4])

    def bounds(self):
        return self.core_bounds() + [(0, 80), (0, 80), (0, 60), (0, 40), (0, 30)]

    def apply(self, v):
        self.apply_core(v)
        self.weights = np.array(v[4:9])

    def start(self):
        a = min(self.base_dry["a"], 80)
        return self.core_start() + [a, a, 0, 0, 0]

    def penalty(self, v):
        a = self.base_dry["a"]
        return float(self.STRENGTH * np.sum(((np.array(v[4:9]) - [a, a, 0, 0, 0]) / self.SCALE) ** 2))

    def report(self):
        w = getattr(self, "weights", None)
        if w is None:
            a = self.dry["a"]
            w = [a, a, 0, 0, 0]
        return {f"w_{k}": float(v) for k, v in zip(self.KEYS, w)}


def build(base: M.Baseline, node, data, cutoff, seed):
    """All variants for one node and fold, fitted on data before `cutoff`."""
    end = base.s.index(cutoff)
    out = {}
    for cls in (Design, RecentRate, WeatherResidual, StateRain, Drainage, DryWeights, RainWeights):
        v = cls(seed=seed).fit_from(base, node, data)
        if cls is not Design:
            v.seed = seed
            v.train(end)
        out[getattr(cls, "name", "check") if cls is not Design else "check"] = v
    both = DryWeights(seed=seed).fit_from(base, node, data)
    both.dry, both.weights = dict(out["V5d drying weights"].dry), getattr(out["V5d drying weights"], "weights", None)
    both.wet = dict(out["V5w rain weights"].wet)
    both.params = {}
    out["V5 both weights"] = both
    return out
