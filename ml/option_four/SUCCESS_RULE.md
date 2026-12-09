# Round on the current design - rule saved before any variant was run (2026-11-25)

Data: cleaned set (exclude.py). Folds: the five existing test periods, pooled.
Seeds 0, 1, 2. All five periods have been seen before, so any pass is
PROVISIONAL until it repeats on new data.

A variant PASSES a task (full / dry / wet) only if, on EVERY seed:
  1. its pooled score is at least 0.03 lower than the current design's (B0), and
  2. its per-node ratio is lower by more than 0.01 on at least 2 of nodes 1, 4, 5,
  3. and no node gets worse by more than 0.10.
No variants, grids or rules are changed after seeing the results.
