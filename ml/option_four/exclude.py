"""Find readings that "dry" faster than any weather can explain, e.g. a probe
knocked over and coming out of the soil (node 4, reported by the owner).

One rule for every node, using readings and rain only -- never model errors:

  limit    the 99th percentile of the node's own daily rises in summer
           (before 1 Oct), when evaporative demand was several times higher
  flagged  a daily median rising more than `limit`, unless it is within
           DRAIN_DAYS after a wetting (water draining away is real)
  invalid  from the flagged day until a drop at least as large as `limit`
           that rain supports (the probe reads real soil again; a small dip
           isn't enough), or to the end of the record
"""

from __future__ import annotations

import numpy as np
import pandas as pd

SUMMER_END = "2026-09-30"
DRAIN_DAYS = 2
QUANTILE = 0.99
RAIN_MM = 1.0  # rain on the day or the two before makes a drop a real wetting


def unsupported_days(daily: pd.Series, rain: pd.Series, threshold: float, limit: float | None = None):
    """-> (limit, flagged days, boolean Series of days to exclude)."""
    rise = daily.diff()
    wet = rise < -threshold  # the day the soil got clearly wetter
    draining = pd.Series(False, index=daily.index)
    for k in range(1, DRAIN_DAYS + 1):
        draining |= wet.shift(k, fill_value=False)
    if limit is None:
        ordinary = rise[:SUMMER_END][~draining[:SUMMER_END]]
        limit = float(ordinary[ordinary > 0].quantile(QUANTILE))
    rained = rain.reindex(daily.index).fillna(0).rolling(3, min_periods=1).sum() >= RAIN_MM
    flagged = daily.index[(rise > limit) & ~draining]
    bad = pd.Series(False, index=daily.index)
    for day in flagged:
        reset = daily.index[(daily.index > day) & (rise < -limit) & rained]
        end = reset[0] if len(reset) else daily.index[-1] + pd.Timedelta(days=1)
        bad[(daily.index >= day) & (daily.index < end)] = True
    return limit, flagged, bad
