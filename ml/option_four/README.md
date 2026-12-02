# Option 4: four physics-first candidates against the current design

Run 2026-11-25. Research only: nothing here changes the dashboard model.

```
python prepare.py      # freeze the dataset (needs the station database in data/)
python run.py dev      # development folds, saves outputs/choice.json
python run.py holdout  # final period
python run.py node2
```

The station database is built with `option_one/meteotekov.py`'s `scrape()` into
`data/meteotekov_zajezova.sqlite` (29 June - 9 November). `data/` and
`outputs/` are git-ignored.

## Data

- Cut at **2026-11-08**: later coverage collapses and is near freezing.
- Nodes 1, 4, 5 from 07-01. Node 2 from 10-13 (rebuilt 10-11). Node 3 is
  retired and not modelled. Every node is fitted on its own data only.
- Daily median raw counts (higher = drier), station weather.

Weather is the Zaježová station only (rain gauge, and Penman-Monteith ET0 from
its minute data); no Open-Meteo, no interpolated days.

## Excluding unsupported drying (`exclude.py`, on by default)

The owner reports node 4 was knocked over (probably by deer), so the probe came
out of the soil day by day. One rule for all nodes: a daily rise above 2x the
node's summer 99th percentile, not within 2 days after a wetting, is invalid
until a rain-backed drop at least that large, or to the end of the record.

| node | limit, counts/day | dropped |
|---|---|---|
| 1 | 287 | nothing |
| 4 | 76 | 10-10 15h..10-21, 11-01 15h..11-08 |
| 5 | 55 | 11-02 02h..11-08 |
| 2 | no summer record | not applied |

Flagged jumps were the same at 2x and 3x (checked with the first reset rule).
The factor and the stricter reset were chosen after seeing flagged days (1x
dropped 44 days of node 5; resetting on any wetting kept node 4's 11-03..11-05).
Only node 4's tilt is owner-reported; the other spans are inferred.
`python prepare.py --keep-all` builds the uncleaned data.

## Candidates (`models.py`)

| | idea |
|---|---|
| B0 | current design: drying and wetting fitted apart, rain variant picked by leave-one-event-out |
| M1 | one continuous water balance with delayed infiltration, two-stage fit |
| M2 | M1 + temperature-dependent plant activity, non-linear demand, slow gravity drainage |
| M3 | M1 + ridge regression on M1's one-day residuals |
| M4 | M1 + rate/bias correction from the days before each forecast, damped drying |

## Protocol

Walk-forward: a fold's model sees nothing on or after its first day.
Development folds 08-24..10-18 (four, two weeks each) choose the winner;
the holdout 10-19..11-08 was run once, after the choice was saved.
Score = RMSE / persistence RMSE per node, averaged over horizons, geometric
mean over nodes 1/4/5. Below 1 beats "nothing changes". Development folds
are too short for 14-day forecasts, so their score uses 1/3/7 days; the
holdout uses 1/3/7/14. Forecast weather is observed weather (optimistic).

## Development history (three rounds, all on development folds only)

1. Joint fit of drying and rain: worse than B0 on dry and full.
2. Two-stage fit (M1-M4): M2 best on dry.
3. Held-out on/off check for the rain response: hardly any change.

Because the designs were revised against these folds, development scores are
optimistic for M1-M4. Rounds 1-2 are archived in `outputs/` locally only.

## Results after exclusion

The same designs, rerun. The 10-19..11-08 period had already been seen, so it
is **no longer an untouched test**. Cleaning also changes which forecasts are
scored, so before/after scores are not a like-for-like comparison.

| all five test periods pooled | full | dry | wet |
|---|---|---|---|
| B0 | 1.20 | 0.72 | 0.74 |
| M2 | 1.33 | 0.78 | 0.74 |
| M3 | 1.36 | 0.85 | 0.74 |
| M1 | 1.41 | 0.78 | 0.76 |
| M4 | 1.41 | 0.80 | 0.76 |

- Development folds: chosen full B0 (0.95; was 1.17), dry M4 (0.77 vs B0 0.78),
  wet M3 (0.29 vs 0.49).
- Final period: full B0 1.63, because of node 4 (4.8x persistence) with few
  forecasts left (4 at 7 days). Without node 4: M2 0.91, M3 0.93, B0 0.95.
- Final dry: B0 0.81, M2 0.88, M4 0.93.
- Still no candidate reliably better than B0.

## Open: raw value 2559

Exactly 2559 is 8.7% of node 1's raw readings (next most common value: 1.2%)
and 2.1% of node 5's. Suspected ESP32 ADC non-linearity, **not verified**. Not
excluded. It affects node 1's flat "dry plateau".

## Results before exclusion

| task | chosen on dev | dev: chosen / B0 | holdout: chosen / B0 |
|---|---|---|---|
| full | B0 | 1.17 | 0.98 |
| dry | M2 | 0.82 / 0.85 | 0.89 / 0.82 |
| wet | M3 | 0.67 / 0.78 | 0.84 / 0.59 |

Holdout, full task: B0 0.98, M2 0.99, M3 1.04, M4 1.13, M1 1.13; the frozen
dashboard parameters score 1.09. Dry: B0 0.82, frozen dashboard 0.92.

- **No candidate beats the current design reliably.** The dry and wet choices
  did not hold on the holdout.
- Across three optimiser seeds the M models' holdout dry score moves by up to
  0.16 (M4: 0.77-0.91), more than most gaps between designs. B0 did not move.
- **Refitting B0 on data to 10-18 beat the frozen dashboard parameters** on
  full and dry. One 3-week period only.
- Node 4: its reading rose 2001 -> 2766 from 10-27 to 11-02, with very low
  evaporative demand. At 14 days, B0 and M1/M3/M4 had about 1.9x the error of
  persistence. Check the sensor and its soil contact before tuning to this.
  The node has been silent since 11-08.
- Node 2 (own data, 14 fit days, 13 test days, no rain response to score):
  full M2 0.79, M1 0.79, B0 0.87; dry B0 0.88, M1/M2 1.00. Too little data
  to rank anything.
- Rain scores rest on about 4 holdout events per node.

## Next, if continued

- Collect more autumn/spring events before adding complexity.
- Stabilise the M fits: drainage parameters are weakly identified by rain-free
  segments (a likely, untested cause of the full-task gap on nodes 1 and 5),
  and node 4's rain gain sits on its upper bound.
- Any further design change needs a new, unused test period: this holdout
  has now been seen.

## Round on the current design (`variants.py`, `run_variants.py`)

Pass rule saved first in `SUCCESS_RULE.md`. Each addition is applied to B0
alone; the rewrite reproduces B0 exactly (asserted in every job). Cleaned data,
five periods pooled, seeds 0-2. All periods had been seen before.

| variant | verdict |
|---|---|
| V1 recent rate | **passes dry only, marginally** (gain 0.031, needs 0.03) |
| V2 weather residual | fail; helps node 1 full, hurts node 4 dry |
| V3 state-dependent rain | never preferred by leave-one-event-out: identical to B0 |
| V4 drainage rebound | fail; wet gain on node 4 only |
| V5d drying weights | fail; passed its inner check in 4 of 15 node-periods |
| V5w rain weights | fail (one node only); large gain on node 5 |
| V5 both | fail |

- **V1 is fragile.** Leaving out one period at a time, its dry gain is -0.002
  (without 08-24), 0.025 (without 10-05), 0.030, 0.031 and 0.058. It switched
  itself off for node 4. No gain on full or wet.
- **V5w, node 5 (seed 0):** full 7-day RMSE 203 -> 119 counts, but 1-day
  122 -> 134. Most of the wet gain is three late-October scored events, close
  together. In the last three periods: store 19 mm, intensity weight +0.25,
  top-layer evaporation x0.3 (lowest value on the grid).
- Next step if wanted: freeze V1 and node 5's V5w now and score them on data
  after 11-08 without refitting the rules.
