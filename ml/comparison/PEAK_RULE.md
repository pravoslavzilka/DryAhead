# Peak wetting test: rules, written 2026-11-26 before any peak result was computed

Seen already: events.py results on the 24 h median target, and the 24 h against
6 h median rise per node (median over responded events). 24 Aug - 8 Nov is
**not** untouched data.

## Target
Events, "before" and response window as in EVENT_RULE.md.
- Peak level: lowest centred 6 h median (at least 3 readings) in the window.
- Peak rise: max(before - peak level, 0), raw counts, no noise threshold.
- Peak time: hours from onset until that 6 h median first reaches 90 % of the
  peak rise (not the exact minimum, because tops are flat). Scored only where
  the observed peak rise exceeds the node's threshold.
- Noise check: the same measurement on rain-free windows.

## Scoring
Walk-forward as in events.py; every model is fitted on the peak rise of
earlier events only (at least 3), except the two reference rows.
- Height: RMSE / RMSE of "no rise" per node, geometric mean over nodes.
  95 % bootstrap over rain events of the ratio to **E1 total rain**, the
  simplest model that uses rain. A model "beats" it only if the interval is
  below 1, and even then it is a lead to confirm.
- Time: absolute error in hours on responded events where the model predicts a
  rise: median, and number within 3 h. Timing baseline: the hour by which 90 %
  of the event's rain has fallen (used for E1 and E4, which have no timing).
- 24 h event split is the main result; 12 h and 48 h are sensitivity checks.

## Models (fixed list)
Reference: no rise; current wetting model as it is (24 h target).
- current structure refitted on the peak (none / linear / store, same events
  and leave-one-event-out selection as now)
- E1, E2, E3, E4 of EVENT_RULE.md, fitted on the peak
- SWI hourly: weather-filled surface bucket (s_max) and exponential filter (T),
  gain x (highest filter value in the window - value at onset). Hourly version
  because the daily one cannot give a peak time.
- HYDRUS-1D, hourly forcing, sensor at 10 cm, library of 2000 soils (seed 0,
  same soils and set-up as hydrus.py). Rise = gain x (water content before -
  peak), measured on simulated water content exactly as on the sensor.
  - H1: soil and gain fitted on earlier events' peak rises (same data as E1-E4;
    8 free settings on few events, so over-fitting is likely)
  - H2: soil chosen on all earlier days (1-14 day loss of part A, daily mean
    water content, no Nelder-Mead refinement), then gain fitted on events

All predictions are capped at before - floor.
