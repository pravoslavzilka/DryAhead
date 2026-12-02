# Model and product comparison against the node measurements

Run 2026-11-25/26. Research only: nothing here changes the dashboard model, and
no existing source file was edited. Existing model code is imported from
`option_one`, `option_two` and `option_four`.

All numbers: [`outputs/tables.md`](outputs/tables.md) (generated). Figures:
`outputs/fig_*.png`.

> **Pending (2026-11-26). Every HYDRUS-1D number in this file and in
> `outputs/` is invalid, including comparisons against HYDRUS-1D.** A line in
> `SELECTOR.IN` had one value too many, so HYDRUS read `OmegaC` = 0 (full root
> uptake compensation) instead of the intended 1 (none). It also divided 0/0
> when the whole root zone was near saturation. This is fixed: with the
> corrected line, the three failing forecast cases that were tested finish
> under a floating-point-trapping debug build. The earlier explanation of the
> 12-20 % failed runs (the hydraulic lookup table) is unconfirmed. The table
> stays off, the lower limit of `kc` is now 0.02 and each fit is refined with
> Nelder-Mead; these were changed after seeing results. `test_models.py` has
> not been run since the `OmegaC` fix. The full re-run has not finished (last
> stopped for low system memory). `separate.py` (drying and wetting evaluated
> separately, **including HYDRUS-1D**) has **never been run**. Its drying and
> all-model wetting comparisons have been run **without HYDRUS-1D**, on
> Zaježová and Open-Meteo weather, with `separate_nohydrus.py` (results in
> `outputs/sep_*`); `own_models.py` tests the split model's two halves against
> simple baselines (`outputs/own_*`). Neither is in `tables.md` yet.
>
> ```
> ONLY=HYDRUS-1D WORKERS=2 python run_a.py 0 1 2   # resumes; merges into results
> python products.py && python report.py
> WORKERS=2 python separate.py
> python bridge.py                                  # already run: outputs/bridge.csv
> ```
>
> `bridge.py`: today's code and data reproduce the 25 Sep drying result at 7 days
> (nodes 4 and 5: 8.6 and 8.0 counts; node 1: 13.9 against 9.5 then).
> "Local station (Zaježová)" is the meteotekov.sk/@zajezova archive.

> **Wetting per rain event** (`events.py`, rules in `EVENT_RULE.md`, results in
> `outputs/events.md` and `fig_events.png`): no tested model's 95 % interval
> against the current wetting model lies below 1. Removing "none" changed almost
> nothing; all-day training and the daily delay gave no consistent gain. The
> "after" level (wettest 24 h median) is much smaller than the short peak on
> fast-draining nodes. Fitted settings are saved in
> `outputs/frozen_wetting.json`; a script to score them on later events is not
> written yet.

> **Drying on the paper's revised filter** (`newfilter_drying.py`, results in
> `outputs/newfilter/`): table, `drying_table.tex` and curve figure, without
> HYDRUS-1D. Station weather, 1-14 days: drying model 0.51, FAO-56 bucket 0.55
> (ratio 1.08, 0.91-1.23).

> **Wetting peak per event, old filter** (`peaks.py`, rules in `PEAK_RULE.md`,
> results in `outputs/peaks.md`). HYDRUS-1D with hourly weather and the soil
> chosen on earlier events (H1) scored below the pre-set reference, total rain,
> in all three event splits, but that reference is weak in the main split.
> Added after seeing results: H1 / current model refitted on the peak = 0.67
> (0.40-1.19), 0.71 (0.40-0.88), 0.70 (0.36-1.12) at 24 / 12 / 48 h. H1 timed
> peaks poorly (median error 13.5-28 h). Node 1 peaks are noisy without rain.

```
python fetch_data.py      # external data -> data/raw/
python test_models.py     # bucket matches option_one; no-leakage checks (~6 min)
python run_a.py 0 1 2     # part A (~25 min, resumable; WORKERS=3)
python products.py        # part B
python report.py          # tables + figures
```

Needs `option_four/data/dataset.pkl` and its station database, `statsmodels`,
`lightgbm`, and HYDRUS-1D built as described at the top of `hydrus.py`.
Delete `outputs/checkpoints/` after changing a model or the data.

## Setup

- Nodes 1, 4, 5; sensors at 10 cm. Five walk-forward test periods, 24 Aug -
  8 Nov; each model is fitted only on readings before a period. Every day is a
  forecast origin, 1-14 days ahead; 2318 forecasts, identical for all models.
- Score = RMSE / persistence RMSE (below 1 beats "no change"), averaged over
  horizons, geometric mean over nodes. Intervals are 95 % block bootstrap over
  only **8 ten-day blocks**: treat them as rough, probably too narrow.

## A. Forecasting models

| model | perfect weather | real ECMWF forecast |
|---|---|---|
| persistence | 1.00 | 1.00 |
| **split drying/wetting** | **1.02** (0.89-1.18) | **1.10** (1.04-1.29) |
| FAO-56 bucket | 1.10 | 1.21 |
| HYDRUS-1D | 1.11 | 1.15 |
| exponential drydown | 1.23 | 1.23 |
| soil water index | 1.27 | 1.42 |
| GBM + forecast weather | 1.28 | 1.40 |
| SARIMAX | 1.29 | 1.55 |
| average drift | 1.31 | 1.31 |
| GBM (option_two, past weather only) | 1.55 | 1.55 |

1. **No model beats persistence over all days.** With perfect weather the split
   model ties it; with a real forecast it is worse than persistence.
2. The split model has the best score of the other models. With perfect weather
   its lead over the FAO-56 bucket is 8 % (ratio 1.08, 1.03-1.26); over
   HYDRUS-1D it is not established (1.09, 0.94-1.33). With the real forecast:
   bucket 1.09 (1.04-1.24), HYDRUS-1D 1.04 (0.92-1.18).
3. **In rain-free windows the split model is clearly useful:** 0.58
   (0.46-0.96); persistence is 1.73x its score (1.04-2.19), HYDRUS-1D 1.70x
   (1.25-2.16), exponential drydown 1.27x (0.97-1.74, not established). These
   windows are chosen afterwards from the sensor readings, so this measures
   drying skill *given that no wetting happens*; it is not a forecast score.
4. In windows with >= 5 mm of rain, no model beats persistence.
5. It is not consistent over time: split scores by period are 0.88, 0.86, 0.83,
   1.05, 1.44. By node: 1.03, 1.30 (node 4), 0.79.
6. By horizon it is below 1 only at 10-13 days. There are no per-horizon
   intervals; do not read this as skill without more data.
7. Optimiser seeds move scores by at most 0.05 (table A5).

### Input ablation (perfect weather of each source)

Ratio of the source's score to the local station's; above 1 = local is better.

| model | Sliač, 21 km | Open-Meteo, no station |
|---|---|---|
| split drying/wetting | 0.89 (0.83-1.11) | 0.94 (0.83-1.01) |
| FAO-56 bucket | 0.95 (0.86-1.06) | 1.00 (0.87-1.09) |
| HYDRUS-1D | 1.23 (0.95-1.54) | 0.89 (0.81-0.96) |
| soil water index | 0.76 (0.63-0.87) | 0.75 (0.58-0.88) |
| SARIMAX | 1.27 (1.08-1.56) | 1.29 (0.81-1.79) |

**"Do you need your own station?" These data do not show that you do** for the
split model. They also do not show that you don't. Results change sign between
models and periods: up to 30 Sep, Sliač is worse than local for the split model
(1.07, 1.04-1.28), and the nearest official station, Vígľaš (12 km), is 0.92
(0.75-1.18). With 14 or more intervals, a few will exclude 1 by chance. This is
despite real rain differences: daily rain correlates only 0.50-0.66 with the
local gauge, and on 15 July Open-Meteo had 1.3 mm against 24.7 mm measured (that
storm is in training data only, before the first test period). The other
sources' ET0 runs 1.33-1.43x the local station's; fitted rates absorb a constant
factor.

## B. Products that do not use the sensors

### Current state: ERA5-Land (nearest layer to 10 cm is 7-28 cm)

| | node 1 | node 4 | node 5 |
|---|---|---|---|
| R, 7-28 cm | 0.62 (0.12 to 0.89) | -0.35 (-0.63 to 0.06) | 0.58 (-0.22 to 0.80) |
| anomaly R, 7-28 cm | 0.30 | -0.04 | 0.63 |
| ubRMSE / flat-line ubRMSE (water=50 %) | 0.029 / 0.034 | 0.138 / 0.125 | 0.043 / 0.052 |

- Depth mismatch: a point at 10 cm against a 7-28 cm average over ~9 km.
- Nodes also disagree with each other (R 0.17-0.63, anomaly R 0.44-0.76).
- Rain events >= 5 mm (8 listed, some share a response window): ERA5-Land rose
  by > 0.01 m3/m3 in 7 at 0-7 cm and 5 at 7-28 cm. On 15 July: +0.042 at
  0-7 cm, nothing at 7-28 cm, while nodes 1, 4, 5 all got wetter.
- Drying spells, nodes 1/4/5: ERA5-Land 7-28 cm also dried in 14 of 17.
- False alarms (product wetter, nodes not) were not counted.

### The ECMWF soil-moisture forecast against ours (table B4)

- **Raw level:** the product tracks measured values far worse than any forecast
  that starts from the sensor reading, persistence included. At 1 day, R is 0.20
  (0-7 cm) against 0.86 for the split model and 0.90 for persistence.
- **Changes** (scale-free): at 3 and 7 days similar to the split model fed the
  same ECMWF weather (0.33-0.44 against 0.37-0.39); at 1 day ECMWF 0-7 cm is
  higher (0.43 against 0.21); at 14 days both are about zero. No intervals.
- **Anchored to the latest reading**, over 1-14 days: split / ECMWF 0-7 cm =
  1.05 (0.98-1.21), no clear difference. At 1-3 days ECMWF 0-7 cm scores about
  0.91 against the split model's 1.09 (no interval).
- **Do not quote the 7-28 cm anchored result** (split / ECMWF = 1.11). The
  factor turning its changes into counts, fitted on ERA5-Land history, averages
  about 9, 0 and 300 counts per m3/m3 on nodes 1, 4, 5, so it is almost exactly
  persistence.
- Our origin-day reading is a whole-day median, while the ECMWF run is from
  00 UTC that day. This slightly favours anything anchored to the reading.

### Not done

- **SMAP L3/L4 and Sentinel-1 SSM:** need accounts. Add `date,value` CSVs to
  `data/external/` (`smap_l3.csv`, `smap_l4_root.csv`, `smap_l4_surface.csv`,
  `s1_ssm.csv`) and re-run `products.py`. They then enter the tracking, event
  and drying tables. Sentinel-1 is % saturation, so it gets no ubRMSE.
- **Intersucho:** intersucho.sk covers Slovakia; only map images were found on
  its front page, no point series.

## Caveats a reviewer should be told

- **Not an untouched test for the split model:** all five periods were already
  seen while it was developed. The other models were set up for this comparison
  without tuning on its results. This favours the split model.
- Short record: one late summer and autumn, three nodes, few rain events.
- Cleaning (`option_four/exclude.py`) drops spans of nodes 4 and 5; its rule
  was chosen after seeing flagged days, and only node 4's tilt was reported by
  the owner. The uncleaned data were not run here.
- Fitting differs by model: the split model, SARIMAX and GBM keep their own
  estimators; the others share one multi-step loss.
- **HYDRUS-1D** (public 4.08 source, gfortran build): best of 2000 random loam /
  sandy-loam soils per weather record, not a continuous optimisation.
  248-408 of the 2000 runs failed and could not be chosen. In 68 % of fits the
  water-demand factor `kc` is within 5 % of its lower limit (0.2), so a wider
  range might change its score. Homogeneous 70 cm column, free drainage: no
  waterlogging, so the pseudogley patches at Zaježová are not represented.
- **Soil Water Index** has no surface sensor to filter: its surface input is a
  weather-driven bucket, so it is an adaptation of Wagner's filter.
- **FAO-56 bucket** field capacity and wilting point are limited to loam /
  sandy loam. The split model uses no soil information.
- **SHMÚ:** Vígľaš daily open data ends 30 Sep. Sliač comes from its SYNOP
  reports via ogimet.com (5 days without a rain report counted as dry;
  radiation estimated from temperature range). Daily and gridded rain is spread
  evenly over hours; the local station has minute data.
- ubRMSE uses the provisional bench calibration of 2026-11-22; R does not.
