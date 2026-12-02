# Event wetting test: rules, written 2026-11-26 before any run of events.py

Seen already: the 22-25 Oct misses and the per-event results of the earlier
wetting tests on these same weeks. So 24 Aug - 8 Nov is **not** untouched data.

## Event
- Local gauge rain. Rain with dry gaps shorter than 24 h is one event; at least
  1 mm. Chosen from rain counts only (12 h: 16 events, 24 h: 14, 48 h: 11).
  12 h and 48 h are reported as sensitivity checks.
- Described by: onset, end, hourly rain (every hour), total, hours with rain,
  median and maximum over the rainy hours.
- Response window: onset to min(end + 48 h, next event's onset). No overlap.
- Before: median of the node's hourly readings in the 24 h before onset.
- After: wettest 24 h centred median inside the window (as option_one).
- Target: rise = max(before - after, 0) in raw counts. **No noise threshold.**

## Scoring
Walk-forward over the five periods from 24 Aug: every model is fitted only on
data before the period. RMSE / RMSE of "no rise" per node, geometric mean over
nodes 1, 4, 5. 95 % interval of the ratio to the current wetting model: bootstrap
over rain events (all nodes of an event together). Local station only.

## Models (fixed list)
Compared on the same node-events:
- current wetting model (option_one: none / linear / store, picked by
  leave-one-event-out, noise-thresholded training target)
- soil water index (as in run_a.py)

One change at a time:
- C1 current, but "none" cannot be picked
- C2 linear / store / none fitted on all days (multi-step loss, drying fixed
  to the split model's), picked by training loss
- C3 = C2 plus delay: a share k per day of the water passing the top layer
  reaches the sensor (linear / store, picked by training loss)

Fitted on whole events (hourly rain in, rise out), unthresholded:
- E1 gain x total rain
- E2 hourly top-layer store
- E3 hourly store, then delayed arrival (tau hours)
- E4 gain x total rain x dryness before ^ power,
  dryness = (before - floor) / (air - floor)

A model "beats the current one" only if its interval lies below 1. With about
25 node-events and nine comparisons, even that is a lead to confirm, not a result.
