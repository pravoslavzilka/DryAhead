"""The forecasting models of part A, behind one interface:

    m.fit(ctx, node_id, cutoff)      sees readings strictly before `cutoff`
    m.predict(s, origins, H)         -> array (len(origins), H + 1), raw counts
                                        (higher = drier)

`s` carries the weather: observed, or observed up to an origin and an archived
forecast from there on (splice()). A forecast starts from the observed reading
on the origin day and uses no later readings.

Every model fitted here with differential evolution minimises the same loss:
Huber error of 1..14 day forecasts from every training origin. The split
model, SARIMAX and gradient boosting keep their own estimators.

Existing code is imported, never copied or edited: the split model is
option_four's `Baseline` (option_one's drydown.py + wetting.py), the bucket
physics is option_one/bucket_model.py, the boosting features and settings are
option_two's.
"""

from __future__ import annotations

import copy
import importlib.util
import os
import sys
import tempfile
import warnings

import numpy as np
import pandas as pd
from scipy.optimize import differential_evolution, minimize

HERE = os.path.dirname(os.path.abspath(__file__))
ML = os.path.join(HERE, "..")
for sub in ("option_one", "option_four"):
    sys.path.append(os.path.join(ML, sub))


def _load(name: str, *path: str):
    spec = importlib.util.spec_from_file_location(name, os.path.join(ML, *path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


# option_four/models.py would collide with this file's own name
M4 = _load("o4_models", "option_four", "models.py")
import bucket_model  # noqa: E402  (option_one)
import config as C1  # noqa: E402  (option_one)

# option_two's feature code does `from config import ...`: give it its own
_C2 = _load("o2_config", "option_two", "config.py")
sys.modules["config"] = _C2
F2 = _load("o2_features", "option_two", "ingest", "features.py")
sys.modules["config"] = C1
import hydrus  # noqa: E402

H_FIT = M4.FIT_HORIZON  # 14
NODES = (1, 4, 5)


# --- shared inputs ------------------------------------------------------------

class Context:
    """The frozen option_four dataset with one weather source swapped in."""

    def __init__(self, dataset: dict, source: dict):
        w = source["daily"].copy()
        # drydown.py takes ET0 in two halves; with one fitted rate only the sum matters
        w["rad_mm"], w["aero_mm"] = w["et0_mm"], 0.0
        self.data = dict(dataset, weather=w, rain_min=source["rain_min"],
                         rain_h=source["rain_h"], et_h=source["et_h"])
        self.daily = w
        self.series = {n: self.make_series(n) for n in dataset["nodes"]}

    def make_series(self, node_id: int):
        node = self.data["nodes"][node_id]
        s = M4.Series(node, self.data)
        s.wx = self.daily  # full record, with pre-deployment days for rolling features
        return s


def splice(s, origin: int, forecast: pd.DataFrame):
    """Copy of series `s` whose weather from the origin day on is `forecast`
    (daily rain_mm, et0_mm, t_mean ... indexed by date)."""
    out = copy.copy(s)
    wx = s.wx.copy()
    start = s.days[origin]
    fc = forecast[forecast.index >= start]
    cols = [c for c in fc.columns if c in wx.columns]
    wx.loc[wx.index.isin(fc.index), cols] = fc.loc[fc.index.isin(wx.index), cols].to_numpy()
    out.wx = wx
    d = wx.reindex(s.days)
    n = len(s.days)
    nxt = np.minimum(np.arange(n) + 1, n - 1)
    out.et, out.rain = d.et0_mm.to_numpy(float), d.rain_mm.to_numpy(float)
    out.t_air = d.t_mean.to_numpy(float)
    out.t7 = wx.t_mean.rolling(7, min_periods=1).mean().reindex(s.days).to_numpy(float)
    out.et_step = (out.et + out.et[nxt]) / 2
    out.rain_step = (out.rain + out.rain[nxt]) / 2
    out.t7_step = (out.t7 + out.t7[nxt]) / 2
    out.dt_step = out.t_air[nxt] - out.t_air
    return out


def cut_index(s, cutoff: str) -> int:
    return int(s.days.searchsorted(pd.Timestamp(cutoff)))


def inside_segment(s, h: int) -> np.ndarray:
    """True at day t if days t-h and t lie in the same drying segment."""
    out = np.zeros(len(s.days), bool)
    for g in s.node["segments"]:
        a, b = s.index(g.index[0]), s.index(g.index[-1])
        out[a + h:b + 1] = True
    return out


def anchored(x0: np.ndarray, delta: np.ndarray, floor: float) -> np.ndarray:
    """Observed reading plus a predicted change; never wetter than the sensor's
    wettest reading unless it is already there."""
    return np.maximum(x0 + delta, np.minimum(floor, x0))


# --- simple baselines -----------------------------------------------------------

class Persistence:
    def fit(self, ctx, node_id, cutoff):
        self.params = {}
        return self

    def predict(self, s, origins, H):
        return np.repeat(s.obs[origins][:, None], H + 1, axis=1)


class Drift:
    """Average drift: the mean day-to-day change over the training period,
    wettings included, carried forward."""

    def fit(self, ctx, node_id, cutoff):
        s = ctx.series[node_id]
        step = np.diff(s.obs[:cut_index(s, cutoff)])
        self.rate = float(np.nanmean(step))
        self.params = {"counts_per_day": self.rate}
        return self

    def predict(self, s, origins, H):
        return s.obs[origins][:, None] + self.rate * np.arange(H + 1)[None, :]


class ExpDrydown:
    """x(h) = dry - (dry - x0) * exp(-h / tau): moisture decays exponentially
    towards its dry floor (in raw counts the reading rises to a ceiling). No
    weather and no rain. Fitted on rain-free drying segments."""

    def __init__(self, seed=0):
        self.seed = seed

    def fit(self, ctx, node_id, cutoff):
        s = ctx.series[node_id]
        origins, obs = M4.Unified.segment_pairs(s, cut_index(s, cutoff))
        x0 = s.obs[origins]
        mask, target = ~np.isnan(obs), np.nan_to_num(obs)
        k = np.arange(1, H_FIT + 1)

        def loss(X):
            dry, tau = X[0][:, None, None], X[1][:, None, None]
            gap = np.maximum(dry - x0[None, :, None], 0.0)
            sim = x0[None, :, None] + gap * (1 - np.exp(-k[None, None, :] / tau))
            return M4.huber_mean(sim - target, mask[None, ...])

        res = differential_evolution(loss, [(s.floor, s.node["air"] + 200), (1.0, 400.0)], seed=self.seed,
                                     maxiter=200, popsize=30, tol=1e-9, vectorized=True,
                                     updating="deferred", polish=False)
        self.dry, self.tau = (float(v) for v in res.x)
        self.params = {"dry_floor_counts": self.dry, "tau_days": self.tau}
        return self

    def predict(self, s, origins, H):
        x0 = s.obs[origins][:, None]
        k = np.arange(H + 1)[None, :]
        return x0 + np.maximum(self.dry - x0, 0.0) * (1 - np.exp(-k / self.tau))


class _Evolved:
    """Shared fitting for the weather-driven models below. Subclasses give
    names, bounds and simulate(P, s, origins, H) -> (population, origins, H+1)."""

    maxiter, popsize = 120, 20
    pairs = staticmethod(M4.train_pairs)

    def __init__(self, seed=0):
        self.seed = seed

    def penalty(self, q):
        return 0.0

    def fit(self, ctx, node_id, cutoff):
        s = ctx.series[node_id]
        origins, obs = self.pairs(s, cut_index(s, cutoff))
        mask, target = ~np.isnan(obs), np.nan_to_num(obs)
        bounds = self.bounds(s)

        def loss(X):
            q = dict(zip(self.names, X))
            sim = self.simulate(q, s, origins, H_FIT)[..., 1:]
            out = M4.huber_mean(sim - target, mask[None, ...])
            return np.where(np.isfinite(out), out, 1e12) + self.penalty(q)

        res = differential_evolution(loss, bounds, seed=self.seed, maxiter=self.maxiter, popsize=self.popsize,
                                     tol=1e-6, mutation=(0.5, 1.2), recombination=0.8,
                                     vectorized=True, updating="deferred", polish=False)
        self.q = {n: np.array([v]) for n, v in zip(self.names, res.x)}
        self.params = {n: float(v) for n, v in zip(self.names, res.x)}
        return self

    def predict(self, s, origins, H):
        return self.simulate(self.q, s, np.asarray(origins), H)[0]


class SoilWaterIndex(_Evolved):
    """Soil Water Index: Wagner et al.'s exponential filter. These nodes have no
    separate surface sensor, so the surface wetness the filter needs is made
    from weather: a bucket of size s_max filled by rain and emptied by ET0.

        ms  = bucket / s_max
        swi += (ms - swi) * (1 - exp(-1 / T))
        reading(t+h) = reading(t) - gain * (swi(t+h) - swi(t))
    """

    names = ("s_max", "T", "gain")

    def bounds(self, s):
        return [(1.0, 80.0), (0.5, 90.0), (0.0, 4000.0)]

    def simulate(self, q, s, origins, H):
        P, n = len(q["T"]), len(s.days)
        k = 1 - np.exp(-1 / q["T"])
        bucket, swi = np.zeros(P), np.zeros(P)
        track = np.zeros((P, n))
        for i in range(n):
            track[:, i] = swi
            bucket = np.clip(bucket + s.rain_step[i] - s.et_step[i], 0.0, q["s_max"])
            swi = swi + (bucket / q["s_max"] - swi) * k
        idx = np.minimum(origins[:, None] + np.arange(H + 1)[None, :], n - 1)
        delta = -q["gain"][:, None, None] * (track[:, idx] - track[:, origins][:, :, None])
        return anchored(s.obs[origins][None, :, None], delta, s.floor)


class FaoBucket(_Evolved):
    """Combined FAO-56 single bucket: rain, drainage and stress-limited ET in one
    balance (option_one/bucket_model.py), restarted from the observed reading
    at each origin. theta = cal_a * (air - raw) / (air - water) + cal_b."""

    names = ("theta_fc", "theta_wp", "Zr", "Kc", "p", "tau_d", "runoff_frac", "cal_a", "cal_b")
    maxiter, popsize = 250, 24
    # field capacity / wilting point limited to loam and sandy loam (FAO-56 table 19)
    SOIL = {"theta_fc": (0.18, 0.30), "theta_wp": (0.06, 0.17)}

    def bounds(self, s):
        return [self.SOIL.get(n, C1.BOUNDS[n]) for n in self.names]

    def penalty(self, q):
        return np.where(q["theta_fc"] - q["theta_wp"] < C1.MIN_TAW_GAP, 1e12, 0.0)

    def simulate(self, q, s, origins, H):
        air, water = s.node["air"], s.node["water"]
        v = {k: np.asarray(a)[:, None] for k, a in q.items()}
        x0 = s.obs[origins][None, :]
        theta0 = v["cal_a"] * (air - x0) / (air - water) + v["cal_b"]
        s_fc = v["theta_fc"] * v["Zr"]
        taw = np.maximum((v["theta_fc"] - v["theta_wp"]) * v["Zr"], 1e-6)
        store = np.clip(theta0 * v["Zr"], 0.0, s_fc * 1.5)
        start = store / v["Zr"]
        drain = 1 - np.exp(-1 / v["tau_d"])
        out = [np.broadcast_to(x0, start.shape)]
        for k in range(H):
            i = np.minimum(origins + k, len(s.days) - 1)
            store = store + s.rain_step[i][None, :] * (1 - v["runoff_frac"])
            store = store - np.maximum(store - s_fc, 0.0) * drain
            depletion = np.maximum(s_fc - store, 0.0)
            ks = np.clip((taw - depletion) / np.maximum(taw - v["p"] * taw, 1e-9), 0.0, 1.0)
            store = np.maximum(store - ks * v["Kc"] * np.maximum(s.et_step[i][None, :], 0.0), 0.0)
            delta = -(store / v["Zr"] - start) / v["cal_a"] * (air - water)
            out.append(anchored(x0, delta, s.floor))
        return np.stack(out, axis=-1)


# --- HYDRUS-1D --------------------------------------------------------------------

class Hydrus1D:
    """HYDRUS-1D on loam / sandy-loam soils, sensor at 10 cm (see hydrus.py).
    The soil is picked from a pre-computed library for the weather record (the
    seed selects the library); the gain from counts to water content is fitted
    with it. The library depends on weather only, never on readings."""

    GAINS = np.r_[0.0, np.geomspace(50.0, 20000.0, 70)]
    REFINE_RUNS = 150
    pairs = staticmethod(M4.train_pairs)

    def __init__(self, seed=0, refine=True):
        self.seed, self.refine = seed, refine

    def best_gain(self, s, theta, origins, mask, target):
        """theta (soils, days) -> (loss, gain index) per soil."""
        n = theta.shape[1]
        idx = np.minimum(origins[:, None] + np.arange(1, H_FIT + 1)[None, :], n - 1)
        change = theta[:, idx] - theta[:, origins][:, :, None]  # (soils, origins, horizon)
        x0 = s.obs[origins][None, :, None]
        loss = np.stack([M4.huber_mean(anchored(x0, -g * change, s.floor) - target, mask[None, ...])
                         for g in self.GAINS], axis=1)
        loss = np.where(np.isfinite(loss), loss, np.inf)
        j = np.argmin(loss, axis=1)
        return loss[np.arange(len(loss)), j], j

    def fit(self, ctx, node_id, cutoff):
        s = ctx.series[node_id]
        with np.load(hydrus.build_library(s, self.seed)) as lib:
            theta, soils = lib["theta"], lib["soils"]
            self.lib_rain, self.lib_et = lib["rain"], lib["et"]
        end = cut_index(s, cutoff)
        origins, obs = self.pairs(s, end)
        mask, target = ~np.isnan(obs), np.nan_to_num(obs)
        loss, j = self.best_gain(s, theta, origins, mask, target)
        i = int(np.argmin(loss))
        best = [float(loss[i]), soils[i], float(self.GAINS[j[i]]), theta[i]]
        if self.refine:
            self._refine(s, best, origins, mask, target, end)
        self.soil = dict(zip(hydrus.BOUNDS, map(float, best[1])))
        self.gain, self.theta = best[2], best[3]
        self.params = dict(self.soil, gain=self.gain, loss=best[0], library_loss=float(loss[i]),
                           failed_runs=int(np.isnan(theta).any(1).sum()))
        return self

    def _refine(self, s, best, origins, mask, target, end):
        """Nelder-Mead from the best library soil. Training runs stop at the
        cutoff; the winner is then run over the whole weather record."""
        lo, hi = np.array(list(hydrus.BOUNDS.values())).T
        rain, et = hydrus.forcing(s)
        with tempfile.TemporaryDirectory(prefix="hyd_") as tmp:
            def objective(u):
                soil = lo + np.clip(u, 0, 1) * (hi - lo)
                theta = hydrus.run(dict(zip(hydrus.BOUNDS, soil)), rain[:end + 1], et[:end + 1], tmp)
                if np.isnan(theta).any():
                    return 1e12
                loss, j = self.best_gain(s, theta[None, :], origins, mask, target)
                if loss[0] < best[0] - 1e-9:
                    best[0], best[1], best[2] = float(loss[0]), soil, float(self.GAINS[j[0]])
                return float(loss[0])

            start = np.clip((best[1] - lo) / (hi - lo), 0, 1)
            simplex = np.vstack([start] + [start + np.eye(len(lo))[k] * (0.15 if start[k] < 0.5 else -0.15)
                                           for k in range(len(lo))])
            minimize(objective, start, method="Nelder-Mead",
                     options={"maxfev": self.REFINE_RUNS, "initial_simplex": simplex, "xatol": 1e-3, "fatol": 1e-3})
            full = hydrus.run(dict(zip(hydrus.BOUNDS, best[1])), rain, et, tmp)
        if np.isnan(full).any():
            raise RuntimeError("HYDRUS-1D failed on the full record with the fitted soil")
        best[3] = full

    def theta_for(self, s, last: int) -> np.ndarray:
        """The library run if the weather up to `last` is the library's,
        otherwise (forecast weather spliced in) a new run."""
        rain, et = hydrus.forcing(s)
        if np.allclose(rain[:last], self.lib_rain[:last]) and np.allclose(et[:last], self.lib_et[:last]):
            return self.theta
        with tempfile.TemporaryDirectory(prefix="hyd_") as tmp:
            theta = hydrus.run(self.soil, rain[:last + 1], et[:last + 1], tmp)
        if np.isnan(theta).any():
            raise RuntimeError("HYDRUS-1D failed on forecast weather")
        return theta

    def predict(self, s, origins, H):
        origins = np.asarray(origins)
        n = len(s.days)
        last = min(int(origins.max()) + H, n - 1)
        theta = self.theta_for(s, last)
        idx = np.minimum(origins[:, None] + np.arange(H + 1)[None, :], last)
        delta = -self.gain * (theta[idx] - theta[origins][:, None])
        return anchored(s.obs[origins][:, None], delta, s.floor)


# --- SARIMAX ---------------------------------------------------------------------

class Sarimax:
    """ARMA errors on the day-to-day change of the reading, with rain (today and
    yesterday's step) and ET0 as exogenous inputs. The order (p, 0, q),
    p, q <= 2, is picked by AIC on the training period; missing days are left
    to the Kalman filter."""

    ORDERS = [(p, q) for p in range(3) for q in range(3)]

    drying_only = False

    def __init__(self, seed=0):
        pass

    @staticmethod
    def arrays(s):
        """endog[t] = x[t] - x[t-1]; exog[t] = forcing that acted on that step."""
        endog = np.r_[np.nan, np.diff(s.obs)]
        rain = np.r_[0.0, np.nan_to_num(s.rain_step[:-1])]
        rain_before = np.r_[0.0, rain[:-1]]
        et = np.r_[0.0, np.nan_to_num(s.et_step[:-1])]
        return endog, np.column_stack([rain, rain_before, et])

    def model(self, endog, exog, order):
        from statsmodels.tsa.statespace.sarimax import SARIMAX
        return SARIMAX(endog, exog=exog, order=(order[0], 0, order[1]), trend="c")

    def fit(self, ctx, node_id, cutoff):
        s = ctx.series[node_id]
        end = cut_index(s, cutoff)
        endog, exog = self.arrays(s)
        if self.drying_only:  # keep only day-to-day steps inside a drying segment
            endog = np.where(inside_segment(s, 1), endog, np.nan)
        best = None
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for order in self.ORDERS:
                res = self.model(endog[1:end], exog[1:end], order).fit(disp=False, maxiter=200)
                if np.isfinite(res.aic) and (best is None or res.aic < best[0]):
                    best = (res.aic, order, res.params)
        self.order, self.coef = best[1], best[2]
        self.params = {"order": f"({best[1][0]},0,{best[1][1]})", "aic": float(best[0])}
        return self

    def predict(self, s, origins, H):
        endog, exog = self.arrays(s)
        n = len(s.days)
        out = np.zeros((len(origins), H + 1))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            for r, o in enumerate(origins):
                res = self.model(endog[1:o + 1], exog[1:o + 1], self.order).filter(self.coef)
                future = exog[np.minimum(o + 1 + np.arange(H), n - 1)]
                step = np.asarray(res.forecast(H, exog=future))
                out[r] = s.obs[o] + np.r_[0.0, np.cumsum(step)]
        return out


# --- gradient boosting (option_two) -------------------------------------------------

class Boosting:
    """option_two: LightGBM, one model per horizon, predicts the change in the
    reading, pooled over the nodes (node id is a feature), its features and
    settings. As designed it sees weather up to the origin day only;
    future_weather=True adds the sums over the forecast window, so that it
    gets the same inputs as the other weather-driven models."""

    drying_only = False

    def __init__(self, future_weather: bool, seed=0, horizons=range(1, 15)):
        self.future, self.seed, self.horizons = future_weather, seed, list(horizons)

    def table(self, s, node_id) -> pd.DataFrame:
        wx = s.wx.rename(columns={
            "rain_mm": "precipitation_sum", "et0_mm": "et0_fao_evapotranspiration",
            "t_max": "temperature_2m_max", "t_min": "temperature_2m_min",
            "rh": "relative_humidity_2m_mean", "wind_ms": "wind_speed_10m_max",  # mean wind, all sources
            "rs_mj": "shortwave_radiation_sum"})
        moisture = pd.DataFrame({"raw_mean": s.obs, "n_readings": np.where(np.isnan(s.obs), 0, 72)}, index=s.days)
        t = F2.build_node_table(node_id, moisture, wx, 600.0, self.horizons)
        return t.reindex(s.days)

    def features(self, t, s, h) -> pd.DataFrame:
        X = t[F2.FEATURE_COLUMNS].copy()
        if self.future:
            n = len(s.days)
            idx = np.minimum(np.arange(n)[:, None] + np.arange(h)[None, :], n - 1)
            X["next_rain"] = s.rain_step[idx].sum(1)
            X["next_et0"] = s.et_step[idx].sum(1)
            X["next_temp"] = s.t7_step[idx[:, -1]]
            X["next_rain_2d"] = s.rain_step[idx[:, :2]].sum(1)
        X["node_id"] = pd.Categorical(X["node_id"], categories=list(NODES))
        return X

    def fit(self, ctx, node_id, cutoff):
        import lightgbm as lgb
        self.node_id = node_id
        tables = {n: self.table(ctx.series[n], n) for n in NODES}
        self.models = {}
        rows = 0
        for h in self.horizons:
            Xs, ys = [], []
            for n in NODES:
                s = ctx.series[n]
                end = cut_index(s, cutoff)
                y = tables[n][f"target_h{h}"].to_numpy()[:max(end - h, 0)]
                keep = np.where(~np.isnan(y))[0]
                if self.drying_only:
                    keep = keep[inside_segment(s, h)[keep + h]]
                Xs.append(self.features(tables[n], s, h).iloc[keep])
                ys.append(y[keep])
            X, y = pd.concat(Xs), np.concatenate(ys)
            params = dict(_C2.GBM_PARAMS, objective="regression", random_state=self.seed, n_jobs=1, verbose=-1)
            self.models[h] = lgb.LGBMRegressor(**params).fit(X, y, categorical_feature=["node_id"])
            rows = max(rows, len(y))
        self.params = {"training_rows_h1_pooled": rows}
        return self

    def predict(self, s, origins, H):
        t = self.table(s, self.node_id)
        out = np.repeat(s.obs[origins][:, None], H + 1, axis=1)
        for h in self.horizons:
            if h > H:
                continue
            X = self.features(t, s, h).iloc[origins]
            out[:, h] = s.obs[origins] + self.models[h].predict(X)
        return out


# --- the main model: split drying / wetting ------------------------------------------

class SplitModel:
    """The project's model: drying fitted on rain-free segments, wetting fitted
    on rain events (variant picked by leave-one-event-out), combined as the
    dashboard does it."""

    def __init__(self, seed=0):
        self.seed = seed

    def fit(self, ctx, node_id, cutoff):
        self.m = M4.Baseline(seed=self.seed).fit(ctx.data["nodes"][node_id], ctx.data, cutoff)
        self.params = {k: (v if isinstance(v, str) else float(v)) for k, v in self.m.params.items()}
        return self

    def predict(self, s, origins, H):
        self.m.s = s
        return self.m.predict(np.asarray(origins), H, True)


NAMES = ["persistence", "average drift", "exponential drydown", "soil water index", "FAO-56 bucket",
         "HYDRUS-1D", "SARIMAX", "GBM (option_two)", "GBM + forecast weather", "split drying/wetting"]
MAIN = "split drying/wetting"
NO_WEATHER = {"persistence", "average drift", "exponential drydown"}


def build(seed=0) -> dict:
    return {"persistence": Persistence(), "average drift": Drift(), "exponential drydown": ExpDrydown(seed),
            "soil water index": SoilWaterIndex(seed), "FAO-56 bucket": FaoBucket(seed),
            "HYDRUS-1D": Hydrus1D(seed), "SARIMAX": Sarimax(seed),
            "GBM (option_two)": Boosting(False, seed), "GBM + forecast weather": Boosting(True, seed),
            "split drying/wetting": SplitModel(seed)}
