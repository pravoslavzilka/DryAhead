"""Score part A and draw the figures. Writes outputs/tables.md and fig_*.png.

Score = RMSE / persistence RMSE per node and horizon, averaged over horizons
1..14, then the geometric mean over nodes 1, 4, 5. Below 1 beats "nothing
changes". Intervals: 95 % block bootstrap over 10-day blocks of forecast
origins (blocks shared by all nodes and models, because they share weather).

    python report.py       (after run_a.py and products.py)
"""

from __future__ import annotations

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import models as M  # noqa: E402
import products as P  # noqa: E402
from run_a import load_dataset  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "outputs")
KEY = ["node", "fold", "origin", "h"]
SHOW_H = (1, 3, 7, 14)
BOOT = 2000
BLUE, ORANGE, AQUA, GREY = "#2a78d6", "#eb6834", "#1baf7a", "#8a8984"
INK, MUTED, SURFACE = "#0b0b0b", "#52514e", "#fcfcfb"
SOURCE_LABEL = {"zajezova": "local station (Zaježová, ~1 km)", "sliac": "SHMÚ Sliač (21 km)",
                "openmeteo": "Open-Meteo grid (no station)", "vigla": "SHMÚ Vígľaš (12 km)"}


def md(df: pd.DataFrame, digits=2) -> str:
    def cell(v):
        if isinstance(v, (float, np.floating)):
            return "" if np.isnan(v) else f"{v:.{digits}f}"
        return str(v)

    head = "| " + " | ".join(str(c) for c in df.columns) + " |"
    rows = ["| " + " | ".join(cell(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join([head, "|" + "---|" * len(df.columns)] + rows)


class Scores:
    """Squared errors of every model on one common set of rows."""

    def __init__(self, df: pd.DataFrame):
        wide = df.pivot_table(index=KEY, columns="model", values="pred")
        obs = df.groupby(KEY).obs.first()
        wide = wide.dropna()
        self.index = wide.index.to_frame(index=False)
        self.models = [m for m in M.NAMES if m in wide.columns]
        o = obs.reindex(wide.index).to_numpy()
        self.sq = (wide[self.models].to_numpy() - o[:, None]) ** 2
        self.nodes = sorted(self.index.node.unique())
        self.hs = sorted(self.index.h.unique())
        # cell id per row: (block, node, horizon)
        block = ((self.index.origin - pd.Timestamp("2026-08-24")).dt.days // P.BLOCK).to_numpy()
        self.blocks = np.unique(block)
        b = np.searchsorted(self.blocks, block)
        n = np.searchsorted(self.nodes, self.index.node.to_numpy())
        h = np.searchsorted(self.hs, self.index.h.to_numpy())
        shape = (len(self.blocks), len(self.nodes), len(self.hs))
        self.sums = np.zeros(shape + (len(self.models),))
        self.counts = np.zeros(shape)
        np.add.at(self.sums, (b, n, h), self.sq)
        np.add.at(self.counts, (b, n, h), 1)

    def ratios(self, weights=None) -> np.ndarray:
        """RMSE / persistence RMSE, shape (node, horizon, model)."""
        w = np.ones(len(self.blocks)) if weights is None else weights
        s = np.tensordot(w, self.sums, 1)
        c = np.tensordot(w, self.counts, 1)
        with np.errstate(invalid="ignore", divide="ignore"):
            rmse = np.sqrt(s / c[..., None])
            return rmse / rmse[..., [self.models.index("persistence")]]

    def score(self, weights=None, hs=None) -> np.ndarray:
        r = self.ratios(weights)
        if hs is not None:
            r = r[:, [self.hs.index(h) for h in hs if h in self.hs]]
        return np.exp(np.nanmean(np.log(np.nanmean(r, axis=1)), axis=0))

    def bootstrap(self, seed=0) -> np.ndarray:
        rng = np.random.default_rng(seed)
        n = len(self.blocks)
        return np.array([self.score(np.bincount(rng.integers(0, n, n), minlength=n).astype(float))
                         for _ in range(BOOT)])

    def table(self) -> pd.DataFrame:
        r = self.ratios()
        boot = self.bootstrap()
        main = self.models.index(M.MAIN)
        total = self.score()
        rel = boot / boot[:, [main]]  # paired: same resample for both
        rows = []
        for k, name in enumerate(self.models):
            row = {"model": name, "score 1-14 d": total[k],
                   "95 % interval": f"{np.nanquantile(boot[:, k], .025):.2f}-{np.nanquantile(boot[:, k], .975):.2f}",
                   "vs split model": ("" if k == main else
                                      f"{total[k] / total[main]:.2f} ({np.nanquantile(rel[:, k], .025):.2f}-"
                                      f"{np.nanquantile(rel[:, k], .975):.2f})")}
            for h in SHOW_H:
                row[f"{h} d"] = self.score(hs=[h])[k]
            per_node = np.nanmean(r[:, :, k], axis=1)
            row.update({f"node {n}": per_node[i] for i, n in enumerate(self.nodes)})
            rows.append(row)
        return pd.DataFrame(rows).sort_values("score 1-14 d")

    def rmse_counts(self) -> pd.DataFrame:
        s, c = self.sums.sum(0), self.counts.sum(0)
        rmse = np.sqrt(s / c[..., None])
        rows = []
        for k, name in enumerate(self.models):
            row = {"model": name}
            for i, n in enumerate(self.nodes):
                for h in SHOW_H:
                    row[f"n{n} {h}d"] = rmse[i, self.hs.index(h), k]
            rows.append(row)
        return pd.DataFrame(rows)


def window_flags(df: pd.DataFrame, data) -> pd.DataFrame:
    """dry: origin..target inside one of the node's rain-free drying segments.
    rainy: the local station measured >= 5 mm inside the window."""
    rain = data["weather"].rain_mm
    segs = {n: data["nodes"][n]["segments"] for n in M.NODES}
    keys = df[["node", "origin", "target"]].drop_duplicates().copy()
    keys["dry"] = [any(g.index[0] <= o and t <= g.index[-1] for g in segs[n]) for n, o, t in keys.itertuples(index=False)]
    keys["rainy"] = [rain[o:t].iloc[:-1].sum() >= 5.0 for o, t in zip(keys.origin, keys.target)]
    return df.merge(keys, on=["node", "origin", "target"], how="left")


def common(df: pd.DataFrame, selections: list[tuple[str, str]]) -> list[pd.DataFrame]:
    """The (source, weather) subsets, all cut to the rows every one of them has."""
    parts = [df[(df.source == s) & (df.weather == w)] for s, w in selections]
    keys = None
    for p in parts:
        k = p[KEY].drop_duplicates()
        keys = k if keys is None else keys.merge(k, on=KEY)
    return [p.merge(keys, on=KEY) for p in parts]


# --- figures ---------------------------------------------------------------------

def style(ax):
    ax.set_facecolor(SURFACE)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color("#c9c8c2")
    ax.tick_params(colors=MUTED, labelsize=8.5)
    ax.grid(color="#e6e5e0", lw=0.8)
    ax.set_axisbelow(True)


def save(fig, name):
    fig.savefig(os.path.join(OUT, name), dpi=160, facecolor=SURFACE, bbox_inches="tight")
    plt.close(fig)


def fig_scores(panels):
    """Dot + interval per model, one panel per weather case, same x axis."""
    fig, axes = plt.subplots(1, len(panels), figsize=(5.2 * len(panels), 4.6), sharey=True)
    order = panels[0][1].table().model.tolist()[::-1]
    for ax, (title, sc) in zip(axes, panels):
        style(ax)
        boot, total = sc.bootstrap(), sc.score()
        for y, name in enumerate(order):
            k = sc.models.index(name)
            c = BLUE if name == M.MAIN else GREY
            lo, hi = np.nanquantile(boot[:, k], [.025, .975])
            ax.plot([lo, hi], [y, y], color=c, lw=2, solid_capstyle="round")
            ax.plot(total[k], y, "o", ms=8, color=c, mec=SURFACE, mew=1.5)
            ax.annotate(f"{total[k]:.2f}", (total[k], y), xytext=(0, 6), textcoords="offset points",
                        ha="center", fontsize=8, color=INK,
                        bbox=dict(boxstyle="square,pad=0.1", fc=SURFACE, ec="none"))
        ax.axvline(1, color=INK, lw=1, ls=(0, (4, 3)))
        ax.set_title(title, fontsize=10, color=INK, loc="left")
        ax.set_xlabel("RMSE / persistence RMSE, 1-14 days (lower is better)", fontsize=8.5, color=MUTED)
    axes[0].set_yticks(range(len(order)), order)
    # wide enough for every interval: none may be cut off
    top = max(np.nanquantile(sc.bootstrap(), .975, axis=0).max() for _, sc in panels)
    for ax in axes:
        ax.set_xlim(0.7, top * 1.03)
    save(fig, "fig_a_scores.png")


def fig_horizon(sc: Scores):
    table = sc.table()
    others = [m for m in table.model if m not in (M.MAIN, "persistence")][:2]
    fig, ax = plt.subplots(figsize=(8.6, 4.3))
    style(ax)
    ax.axhline(1, color=INK, lw=1, ls=(0, (4, 3)), label="persistence")
    r = {h: sc.score(hs=[h]) for h in sc.hs}
    for name, c in zip([M.MAIN] + others, (BLUE, ORANGE, AQUA)):
        k = sc.models.index(name)
        ax.plot(sc.hs, [r[h][k] for h in sc.hs], color=c, lw=2, marker="o", ms=4.5, label=name)
    ax.set_xticks(sc.hs)
    ax.set_xlabel("days ahead", fontsize=9, color=MUTED)
    ax.set_ylabel("RMSE / persistence RMSE", fontsize=9, color=MUTED)
    ax.set_title("Skill by horizon: split model and the two best other models (local station, observed weather)",
                 fontsize=10, color=INK, loc="left")
    ax.legend(frameon=False, fontsize=8.5, labelcolor=INK)
    save(fig, "fig_a_horizon.png")


def fig_ablation(panels: dict[str, Scores]):
    fig, ax = plt.subplots(figsize=(8.6, 4.6))
    style(ax)
    names = [m for m in M.NAMES if m not in M.NO_WEATHER]
    base = panels["zajezova"]
    names.sort(key=lambda m: -base.score()[base.models.index(m)])
    marks = {"zajezova": (BLUE, "o"), "sliac": (ORANGE, "s"), "openmeteo": (AQUA, "D")}
    for j, (source, sc) in enumerate(panels.items()):
        total = sc.score()
        c, mk = marks[source]
        ax.plot([total[sc.models.index(m)] for m in names], np.arange(len(names)) + (1 - j) * 0.2, mk, ms=8,
                color=c, mec=SURFACE, mew=1.2, ls="none", label=SOURCE_LABEL[source])
    ax.axvline(1, color=INK, lw=1, ls=(0, (4, 3)))
    ax.set_yticks(range(len(names)), names)
    ax.set_xlabel("RMSE / persistence RMSE, 1-14 days (lower is better)", fontsize=8.5, color=MUTED)
    ax.set_title("Same models, different weather data", fontsize=10, color=INK, loc="left")
    ax.legend(frameon=False, fontsize=8.5, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=3, labelcolor=INK)
    save(fig, "fig_a_ablation.png")


def fig_series(data):
    """Standardised daily wetness: sensor vs ERA5-Land. One axis per node."""
    prods = P.products()
    rain = data["weather"].rain_mm["2026-07-01":"2026-11-08"]
    fig, axes = plt.subplots(len(M.NODES) + 1, 1, figsize=(10, 7.6), sharex=True,
                             gridspec_kw={"height_ratios": [1] + [1.6] * len(M.NODES)})
    style(axes[0])
    axes[0].bar(rain.index, rain.to_numpy(), color=GREY, width=0.8)
    axes[0].set_title("Rain at the local station, mm/day", fontsize=9.5, color=INK, loc="left")
    for ax, n in zip(axes[1:], M.NODES):
        style(ax)
        wet = -data["nodes"][n]["daily"]
        days = wet.dropna().index
        for series, label, c in ((wet, "sensor", BLUE), (prods["ERA5-Land 0-7 cm"], "ERA5-Land 0-7 cm", ORANGE),
                                 (prods["ERA5-Land 7-28 cm"], "ERA5-Land 7-28 cm", AQUA)):
            x = series.reindex(wet.index)
            ref = series.reindex(days)
            ax.plot(x.index, (x - ref.mean()) / ref.std(), color=c, lw=2 if label == "sensor" else 1.6, label=label)
        ax.set_title(f"Node {n}: wetness, standard deviations from each series' own mean (up = wetter)",
                     fontsize=9.5, color=INK, loc="left")
    axes[1].legend(frameon=False, fontsize=8.5, ncol=3, labelcolor=INK)
    fig.tight_layout()
    save(fig, "fig_b_series.png")


# --- report -------------------------------------------------------------------------

def main():
    df = pd.read_csv(os.path.join(OUT, "predictions_a.csv.gz"), parse_dates=["origin", "target"])
    data = load_dataset()
    df = window_flags(df, data)
    seed0 = df[df.seed == df.seed.min()]
    out = ["# Generated tables", "", "Written by report.py; do not edit by hand.", ""]

    # A: main comparison on rows shared by observed/forecast weather and all full-period sources
    sel = [("zajezova", "observed"), ("zajezova", "forecast"), ("sliac", "observed"), ("openmeteo", "observed")]
    zo, zf, sl, om = (Scores(p) for p in common(seed0, sel))
    n_rows = len(zo.index)
    for title, sc in (("A1. Local station, observed weather for the forecast days (perfect forecast)", zo),
                      ("A2. Local station history, archived ECMWF forecast for the forecast days (operational)", zf)):
        out += [f"## {title}", "", f"{len(sc.index)} forecasts per model.", "", md(sc.table()), ""]
    out += ["### A1 RMSE in raw counts", "", md(zo.rmse_counts(), 0), ""]

    base = common(seed0, sel)[0]
    for label, mask in (("rain-free drying windows", base.dry), ("windows with >= 5 mm of station rain", base.rainy)):
        sc = Scores(base[mask])
        out += [f"## A3. Subset: {label} ({len(sc.index)} forecasts)", "",
                md(sc.table()[["model", "score 1-14 d", "95 % interval", "vs split model"]
                              + [f"node {n}" for n in sc.nodes]]), ""]

    folds = {}
    for fold, g in base.groupby("fold"):
        sc = Scores(g)
        folds[fold] = pd.Series(sc.score(), index=sc.models)
    out += ["## A4. Score by test period (A1)", "",
            md(pd.DataFrame(folds).reset_index().rename(columns={"index": "model"})), ""]

    seeds = {}
    for seed, g in df[(df.source == "zajezova") & (df.weather == "observed")].groupby("seed"):
        sc = Scores(g.merge(base[KEY].drop_duplicates(), on=KEY))
        seeds[f"seed {seed}"] = pd.Series(sc.score(), index=sc.models)
    out += ["## A5. Optimiser-seed stability (A1)", "",
            md(pd.DataFrame(seeds).reset_index().rename(columns={"index": "model"}), 3), ""]

    # input ablation
    def ablation(panels, title):
        t = pd.DataFrame({SOURCE_LABEL[s]: pd.Series(sc.score(), index=sc.models) for s, sc in panels.items()})
        t = t.loc[[m for m in t.index if m not in M.NO_WEATHER]]
        for s, sc in panels.items():
            if s != "zajezova":
                a = panels["zajezova"]
                ba, bb = a.bootstrap(), sc.bootstrap()
                assert np.array_equal(a.blocks, sc.blocks)
                col = []
                for m in t.index:
                    rel = bb[:, sc.models.index(m)] / ba[:, a.models.index(m)]
                    col.append(f"{t.loc[m, SOURCE_LABEL[s]] / t.loc[m, SOURCE_LABEL['zajezova']]:.2f} "
                               f"({np.nanquantile(rel, .025):.2f}-{np.nanquantile(rel, .975):.2f})")
                t[f"{s} / local"] = col
        return [f"## {title}", "", f"{len(next(iter(panels.values())).index)} forecasts per model. "
                "'x / local' above 1 means the local station does better.", "",
                md(t.reset_index().rename(columns={"index": "model"})), ""]

    out += ablation({"zajezova": zo, "sliac": sl, "openmeteo": om},
                    "A6. Input ablation, whole test period (observed weather of each source)")
    sel_v = [(s, "observed") for s in ("zajezova", "vigla", "sliac", "openmeteo")]
    pv = common(seed0, sel_v)
    out += ablation({s: Scores(p) for (s, _), p in zip(sel_v, pv)},
                    "A7. Input ablation with the nearest official station (targets to 30 Sep only)")

    wa = pd.read_csv(os.path.join(OUT, "weather_agreement.csv"))
    out += ["## Weather agreement with the local station (from 1 Jul)", "", md(wa), ""]

    # B
    tr = pd.read_csv(os.path.join(OUT, "b_tracking.csv"))
    out += ["## B1. Current-state products vs the observed daily series", "",
            md(tr[["node", "product", "days", "R", "R_lo", "R_hi", "anomaly_R", "anom_lo", "anom_hi", "daily_change_R"]]), "",
            "### B1 unbiased RMSE, m3/m3 (sensor_sd = what a flat line would score)", "",
            md(tr.dropna(subset=["ubRMSE_water50"])[["node", "product", "ubRMSE_water50", "sensor_sd_water50",
                                                     "ubRMSE_water100", "sensor_sd_water100"]], 3), ""]
    ev = pd.read_csv(os.path.join(OUT, "b_events.csv")).fillna("-").set_index("event").T.reset_index()
    out += ["## B2. Event check", "", "Node cells: drop in raw counts (positive = wetter). Product cells: rise in m3/m3.",
            "", md(ev.rename(columns={"index": ""}), 1), ""]
    dc = pd.read_csv(os.path.join(OUT, "b_drying.csv"))
    dct = dc.groupby(["product", "node"]).product_dried.agg(lambda x: f"{x.sum()}/{len(x)}").unstack().reset_index()
    out += ["## B3. Did the product dry during the nodes' drying spells (>= 5 days)?", "", md(dct), ""]

    fr = pd.read_csv(os.path.join(OUT, "b_forecast_rivals.csv"))
    pers = fr[fr.forecast == "persistence"].set_index(["node", "h"]).rmse_counts
    fr["ratio"] = fr.rmse_counts / pers.reindex(pd.MultiIndex.from_frame(fr[["node", "h"]])).to_numpy()
    cols = ["level_R", "anomaly_R", "change_R", "ubRMSE_water50", "ubRMSE_water100"]
    agg = fr.groupby(["h", "forecast"])[cols].mean()
    agg["rmse / persistence"] = np.exp(np.log(fr.set_index(["h", "forecast"]).ratio).groupby(level=[0, 1]).mean())
    agg["rows"] = fr.groupby(["h", "forecast"]).n.sum()
    out += ["## B4. ECMWF soil-moisture forecast against our forecasts, same origins and horizons", "",
            "Mean over nodes 1/4/5 (ratio: geometric mean).", ""]
    for h in SHOW_H:
        out += [f"### {h} days ahead", "", md(agg.loc[h].reset_index(), 3), ""]
    whole = np.exp(np.log(fr.groupby(["forecast", "node"]).ratio.mean()).groupby(level=0).mean())
    out += ["### 1-14 days", "", md(whole.rename("rmse / persistence").reset_index(), 3), ""]

    with open(os.path.join(OUT, "tables.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(out))
    fig_scores([("Perfect weather forecast", zo), ("Real (archived ECMWF) weather forecast", zf)])
    fig_horizon(zo)
    fig_ablation({"zajezova": zo, "sliac": sl, "openmeteo": om})
    fig_series(data)
    print(f"{n_rows} common forecasts; wrote outputs/tables.md and 4 figures")


if __name__ == "__main__":
    main()
