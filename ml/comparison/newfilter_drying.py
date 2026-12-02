"""Drying results for the preprint, on the paper's revised sensor filter.
HYDRUS-1D is left out. Nothing in paper/ or the old dataset is changed.

    python newfilter_drying.py dataset   # -> data/dataset_newfilter.pkl
    python newfilter_drying.py run       # fits and forecasts, resumable
    python newfilter_drying.py report    # -> outputs/newfilter/

The sensor filter is imported from paper/make_figures.py (steps 1-7; the step 7
periods are typed in there). Everything derived from the readings is rebuilt
with the same code option_four/prepare.py uses. Weather is taken unchanged from
the old dataset. Nodes 1, 4, 5 only.
"""

from __future__ import annotations

import os
import pickle
import sys
import time

sys.dont_write_bytecode = True  # leave no files in paper/
HERE = os.path.dirname(os.path.abspath(__file__))
PAPER = os.path.join(HERE, "..", "..", "paper")
sys.path.append(PAPER)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import models as M  # noqa: E402
import report as R  # noqa: E402
import separate as S  # noqa: E402
import separate_nohydrus as N  # noqa: E402  (removes HYDRUS-1D from the drying models)
import weather as W  # noqa: E402
from run_a import FOLDS, OUT, forecast_weather, load_dataset  # noqa: E402

DATASET = os.path.join(HERE, "data", "dataset_newfilter.pkl")
DEST = os.path.join(OUT, "newfilter")
CACHE = os.path.join(DEST, "checkpoints")
SOURCES = ("zajezova", "openmeteo")
# paper/tables.tex: usable days after step 7, and readings step 7 removes
PAPER_DAYS = {1: 119, 4: 101, 5: 108}
PAPER_STEP7 = {1: 0, 4: 1316, 5: 450}


def build_dataset():
    import make_figures as F
    dd, tz = M.M4.drydown, M.C1.LOCAL_TZ
    old = load_dataset()
    readings = F.filtered_readings()
    bad = F.apply_step7(readings)
    cal = pd.read_pickle(F.DATA / "cal.pkl")
    new = dict(old, nodes={})
    for n in M.NODES:
        was = old["nodes"][n]
        removed = int((bad & (readings.node_id == n)).sum())
        g = readings[(readings.node_id == n) & ~bad][["ts", "raw"]]
        hourly, daily = dd.hourly_and_daily(g, tz)
        daily = daily.reindex(was["daily"].index)
        threshold = dd.wetting_threshold(hourly[: pd.Timestamp("2026-09-07", tz=tz)])
        fast = dd.detect_wettings(hourly, threshold)
        fast_days = {w["onset"].date() for w in fast}
        slow = [w for w in dd.detect_slow_wettings(daily.dropna(), threshold, tz)
                if not any(abs((w["onset"].date() - d).days) <= 2 for d in fast_days)]
        wettings = sorted(fast + slow, key=lambda w: w["onset"])
        segments = dd.build_segments(daily, wettings, was["start"], old["end"])
        new["nodes"][n] = dict(was, daily=daily, hourly_utc=hourly.tz_convert("UTC"), threshold=threshold,
                               wettings=wettings, segments=segments,
                               air=float(cal.loc[n, "air"]), water=float(cal.loc[n, "water"]),
                               floor=float(min(cal.loc[n, "water"], g.raw.min())))
        days = int(daily.notna().sum())
        print(f"node {n}: usable days {days} (paper {PAPER_DAYS[n]}), step 7 removed {removed} "
              f"(paper {PAPER_STEP7[n]}), {len(segments)} drying segments, "
              f"{sum(int(x.notna().sum()) for x in segments)} days")
        assert days == PAPER_DAYS[n] and removed == PAPER_STEP7[n], f"node {n} does not match the paper"
    with open(DATASET, "wb") as f:
        pickle.dump(new, f)
    print("wrote", DATASET)


def load_new() -> dict:
    with open(DATASET, "rb") as f:
        return pickle.load(f)


S.load_dataset = load_new


def run():
    os.makedirs(CACHE, exist_ok=True)
    jobs = [(source, n, a, b) for source in SOURCES for n in M.NODES for a, b in FOLDS]
    for i, (source, n, a, b) in enumerate(jobs, 1):
        path = os.path.join(CACHE, f"dry_{source}_{n}_{a}.pkl")
        if os.path.exists(path):
            continue
        N.use(source)
        t = time.time()
        rows = [dict(r, source=source) for r in S.dry_job((n, a, b))]
        with open(path + ".tmp", "wb") as f:
            pickle.dump(rows, f)
        os.replace(path + ".tmp", path)
        print(f"{i}/{len(jobs)} {source} node {n} {a}: {time.time() - t:.0f}s", flush=True)
    frames = []
    for source, n, a, _ in jobs:
        with open(os.path.join(CACHE, f"dry_{source}_{n}_{a}.pkl"), "rb") as f:
            frames += pickle.load(f)
    pd.DataFrame(frames).to_csv(os.path.join(DEST, "dry.csv.gz"), index=False)
    print("wrote dry.csv.gz")


# --- report ------------------------------------------------------------------------

LABEL = {M.MAIN: "Split model, drying part", "FAO-56 bucket": "FAO-56 bucket",
         "exponential drydown": "Exponential drydown", "SARIMAX": "SARIMAX", "persistence": "Persistence",
         "average drift": "Average drift", "GBM + forecast weather": "GBM with future weather",
         "soil water index": "Soil water index"}
CASES = [("zajezova", "observed"), ("zajezova", "forecast"), ("openmeteo", "observed"), ("openmeteo", "forecast")]
CASE_NAME = {("zajezova", "observed"): "Station, observed future weather",
             ("zajezova", "forecast"): "Station, ECMWF forecast",
             ("openmeteo", "observed"): "Open-Meteo, observed future weather",
             ("openmeteo", "forecast"): "Open-Meteo, ECMWF forecast"}


def scores(path: str) -> dict:
    dry = pd.read_csv(path, parse_dates=["origin", "target"])
    out = {}
    for source, weather in CASES:
        part = dry[(dry.source == source) & (dry.weather == weather) & (dry.h <= 14)]
        sc = R.Scores(part)
        out[source, weather] = (sc, sc.table().set_index("model"), part)
    return out


def report():
    new = scores(os.path.join(DEST, "dry.csv.gz"))
    old_path = os.path.join(OUT, "sep_dry.csv.gz")
    old = scores(old_path) if os.path.exists(old_path) else None
    text = ["# Drying only, revised sensor filter", "",
            "Written by newfilter_drying.py. RMSE / persistence RMSE, 1-14 days, geometric mean over nodes",
            "1, 4, 5; seed 0; HYDRUS-1D not run. Intervals: 95 % block bootstrap over few 10-day blocks.",
            "Rain is switched off in every model. Origins and targets lie inside one drying segment,",
            "and segments are cut using the sensor readings, so they are known only afterwards.",
            "All test periods had been seen during model development.", ""]
    for case in CASES:
        sc, table, part = new[case]
        shown = table.reset_index()[["model", "score 1-14 d", "95 % interval", "vs split model", "3 d", "7 d"]
                                    + [f"node {n}" for n in sc.nodes]]
        if old:
            shown.insert(2, "old filter", old[case][1].reindex(shown.model)["score 1-14 d"].to_numpy())
        text += [f"## {CASE_NAME[case]}: {len(sc.index)} forecasts"
                 + (f" (old filter {len(old[case][0].index)})" if old else ""), "", R.md(shown), ""]
        per = part[(part.model == M.MAIN)]
        counts = per.groupby("h").size()
        text += [f"Forecasts per horizon, 1 / 7 / 14 d: {counts.get(1, 0)} / {counts.get(7, 0)} / "
                 f"{counts.get(14, 0)}. Distinct origin days by node: "
                 + ", ".join(f"{n}: {g.origin.nunique()}" for n, g in per.groupby("node")) + ".", ""]
    with open(os.path.join(DEST, "drying.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(text) + "\n")
    write_tex(new)
    figure()
    print("\n".join(text))


def write_tex(new: dict):
    order = new[CASES[0]][1].sort_values("score 1-14 d").index
    counts = [len(new[c][0].index) for c in CASES]
    lines = [r"% Written by ml/comparison/newfilter_drying.py. Needs booktabs.",
             r"\begin{table}[t]", r"\centering",
             r"\caption{Drying only, five test periods pooled (24 Aug -- 8 Nov), 1--14 days,",
             r"optimiser seed 0. Score: RMSE divided by persistence RMSE, averaged over",
             r"horizons, geometric mean over nodes 1, 4 and 5; lower is better. Rain is",
             r"switched off in every model, so future weather enters only through",
             r"evapotranspiration or temperature. In the station columns, forecast",
             r"reference evapotranspiration is rescaled to the station using earlier",
             r"data only. Forecasts start and end inside one drying",
             r"period; these periods were identified from the sensor readings afterwards.",
             r"All test periods had been seen during model development. Brackets: 95\,\%",
             r"block-bootstrap intervals from few 10-day blocks (rough, probably too",
             f"narrow). Forecasts per column: {', '.join(map(str, counts))}. HYDRUS-1D was not run.}}",
             r"\label{tab:drying}", r"\footnotesize", r"\setlength{\tabcolsep}{3pt}",
             r"\begin{tabular}{@{}lcccc@{}}", r"\toprule",
             r" & \multicolumn{2}{c}{Station weather} & \multicolumn{2}{c}{Open-Meteo weather} \\",
             r"\cmidrule(lr){2-3}\cmidrule(l){4-5}",
             r"Model & Observed & ECMWF forecast & Observed & ECMWF forecast \\", r"\midrule"]
    for m in order:
        cells = []
        for c in CASES:
            row = new[c][1].loc[m]
            cell = f"{row['score 1-14 d']:.2f}"
            if m != "persistence":
                cell += f" ({row['95 % interval'].replace('-', '--')})"
            cells.append(cell)
        lines.append(f"{LABEL.get(m, m)} & " + " & ".join(cells) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    with open(os.path.join(DEST, "drying_table.tex"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def figure():
    """Every test-period drying spell of at least 3 readings, forecast once from
    its first day by the same fit the table uses for that day."""
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    import make_figures as F  # the paper's colours and fonts

    data = load_new()
    sources = W.load_all(data)
    N.use("zajezova")
    ctx = S.context(data, sources)
    fig, axes = plt.subplots(len(M.NODES), 1, figsize=(7.2, 6.2), sharex=True)
    spells = []
    for ax, n in zip(axes, M.NODES):
        s = ctx.series[n]
        obs = pd.Series(s.obs, index=s.days)[S.FIRST_TEST - pd.Timedelta(days=3):]
        ax.plot(obs.index, obs, color=F.BLUE, lw=1.4, marker="o", ms=2, label="sensor", zorder=4)
        fits = {}
        first_label = n == M.NODES[0]
        for seg in data["nodes"][n]["segments"]:
            # a spell that crosses a period boundary is forecast from its first
            # day in the earliest test period, as one curve
            g = seg[S.FIRST_TEST:]
            if g.first_valid_index() is None:
                continue
            g = g[g.first_valid_index():g.last_valid_index()]  # no curve past the last reading
            if g.notna().sum() < 3:
                continue
            o, end = s.index(g.index[0]), s.index(g.index[-1])
            fold = next(a for a, b in FOLDS if pd.Timestamp(a) <= g.index[0] <= pd.Timestamp(b))
            if fold not in fits:
                fits[fold] = S.DryingModel(0).fit(ctx, n, fold)
            model = fits[fold]
            H = end - o
            days = s.days[o:end + 1]
            ax.plot(days, model.predict(S.rain_off(s, o), np.array([o]), H)[0], color=F.ORANGE, lw=1.5,
                    label="drying model, observed weather" if first_label else None, zorder=3)
            fc = forecast_weather(str(s.days[o].date()))
            fc["et0_mm"] *= S.et_scale(sources, fold)
            h14 = min(H, 14)
            ax.plot(days[:h14 + 1], model.predict(S.rain_off(s, o, fc), np.array([o]), h14)[0], color=F.AQUA,
                    lw=1.5, ls=(0, (4, 2)), zorder=3,
                    label="drying model, ECMWF forecast (up to 14 days)" if first_label else None)
            ax.plot(days, np.full(len(days), s.obs[o]), color=F.GREY, lw=1.1, ls=(0, (1, 1.5)),
                    label="persistence" if first_label else None, zorder=2)
            first_label = False
            spells.append((n, str(g.index[0].date()), H))
        ax.set_title(f"Node {n}", loc="left", fontsize=8.5, color=F.INK, pad=2)
        ax.grid(color=F.GRID, lw=0.6)
        ax.set_axisbelow(True)
    axes[1].set_ylabel("daily sensor reading (raw ADC counts); higher = drier")
    axes[-1].xaxis.set_major_locator(mdates.DayLocator(bymonthday=(1, 15)))
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, frameon=False, fontsize=7.5, ncol=2, loc="lower center")
    fig.tight_layout(rect=(0, 0.065, 1, 1))
    for ext in ("pdf", "png"):
        fig.savefig(os.path.join(DEST, f"fig_drying_curves.{ext}"), dpi=300, bbox_inches="tight")
    plt.close(fig)
    pd.DataFrame(spells, columns=["node", "first day", "days"]).to_csv(
        os.path.join(DEST, "figure_spells.csv"), index=False)
    print("wrote fig_drying_curves:", len(spells), "drying spells")


if __name__ == "__main__":
    os.makedirs(DEST, exist_ok=True)
    {"dataset": build_dataset, "run": run, "report": report}[sys.argv[1]]()
