# Drying only, revised sensor filter

Written by newfilter_drying.py. RMSE / persistence RMSE, 1-14 days, geometric mean over nodes
1, 4, 5; seed 0; HYDRUS-1D not run. Intervals: 95 % block bootstrap over few 10-day blocks.
Rain is switched off in every model. Origins and targets lie inside one drying segment,
and segments are cut using the sensor readings, so they are known only afterwards.
All test periods had been seen during model development.

## Station, observed future weather: 763 forecasts (old filter 761)

| model | score 1-14 d | old filter | 95 % interval | vs split model | 3 d | 7 d | node 1 | node 4 | node 5 |
|---|---|---|---|---|---|---|---|---|---|
| split drying/wetting | 0.51 | 0.53 | 0.46-0.73 |  | 0.77 | 0.52 | 0.68 | 0.56 | 0.36 |
| FAO-56 bucket | 0.55 | 0.60 | 0.52-0.71 | 1.08 (0.91-1.23) | 0.81 | 0.57 | 0.64 | 0.54 | 0.48 |
| exponential drydown | 0.68 | 0.73 | 0.56-1.19 | 1.33 (1.05-1.82) | 1.01 | 0.60 | 0.97 | 0.93 | 0.35 |
| SARIMAX | 0.91 | 0.88 | 0.73-1.21 | 1.76 (0.99-2.49) | 1.13 | 0.99 | 0.71 | 0.56 | 1.89 |
| persistence | 1.00 | 1.00 | 1.00-1.00 | 1.94 (1.37-2.17) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| average drift | 1.01 | 1.02 | 0.86-1.18 | 1.97 (1.19-2.29) | 0.97 | 0.98 | 1.48 | 1.01 | 0.70 |
| GBM + forecast weather | 1.05 | 1.07 | 0.77-1.09 | 2.04 (1.08-2.29) | 0.84 | 0.78 | 2.50 | 0.52 | 0.88 |
| soil water index | 1.65 | 1.67 | 1.19-2.19 | 3.21 (1.69-4.07) | 1.58 | 1.56 | 4.25 | 1.22 | 0.87 |

Forecasts per horizon, 1 / 7 / 14 d: 114 / 48 / 22. Distinct origin days by node: 1: 32, 4: 47, 5: 37.

## Station, ECMWF forecast: 763 forecasts (old filter 761)

| model | score 1-14 d | old filter | 95 % interval | vs split model | 3 d | 7 d | node 1 | node 4 | node 5 |
|---|---|---|---|---|---|---|---|---|---|
| split drying/wetting | 0.49 | 0.51 | 0.44-0.71 |  | 0.76 | 0.50 | 0.67 | 0.54 | 0.33 |
| FAO-56 bucket | 0.54 | 0.58 | 0.51-0.70 | 1.09 (0.92-1.25) | 0.80 | 0.56 | 0.64 | 0.54 | 0.45 |
| exponential drydown | 0.68 | 0.73 | 0.56-1.19 | 1.39 (1.09-1.86) | 1.01 | 0.60 | 0.97 | 0.93 | 0.35 |
| SARIMAX | 0.92 | 0.91 | 0.77-1.22 | 1.87 (1.08-2.62) | 1.13 | 0.99 | 0.73 | 0.56 | 1.91 |
| persistence | 1.00 | 1.00 | 1.00-1.00 | 2.03 (1.40-2.28) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| average drift | 1.01 | 1.02 | 0.86-1.18 | 2.06 (1.22-2.41) | 0.97 | 0.98 | 1.48 | 1.01 | 0.70 |
| GBM + forecast weather | 1.05 | 1.07 | 0.77-1.09 | 2.13 (1.11-2.41) | 0.84 | 0.78 | 2.50 | 0.52 | 0.88 |
| soil water index | 1.64 | 1.66 | 1.19-2.20 | 3.34 (1.76-4.25) | 1.55 | 1.56 | 4.25 | 1.19 | 0.87 |

Forecasts per horizon, 1 / 7 / 14 d: 114 / 48 / 22. Distinct origin days by node: 1: 32, 4: 47, 5: 37.

## Open-Meteo, observed future weather: 763 forecasts (old filter 761)

| model | score 1-14 d | old filter | 95 % interval | vs split model | 3 d | 7 d | node 1 | node 4 | node 5 |
|---|---|---|---|---|---|---|---|---|---|
| split drying/wetting | 0.52 | 0.53 | 0.47-0.69 |  | 0.78 | 0.52 | 0.72 | 0.50 | 0.38 |
| FAO-56 bucket | 0.65 | 0.66 | 0.58-0.84 | 1.26 (1.01-1.49) | 0.82 | 0.74 | 0.76 | 0.78 | 0.47 |
| exponential drydown | 0.68 | 0.73 | 0.56-1.19 | 1.32 (1.03-1.91) | 1.01 | 0.60 | 0.97 | 0.93 | 0.35 |
| soil water index | 0.96 | 0.96 | 0.92-1.28 | 1.86 (1.67-2.25) | 1.31 | 0.87 | 1.29 | 0.76 | 0.91 |
| persistence | 1.00 | 1.00 | 1.00-1.00 | 1.93 (1.45-2.12) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| average drift | 1.01 | 1.02 | 0.86-1.18 | 1.96 (1.27-2.26) | 0.97 | 0.98 | 1.48 | 1.01 | 0.70 |
| GBM + forecast weather | 1.06 | 1.09 | 0.74-1.10 | 2.05 (1.12-2.27) | 0.85 | 0.76 | 2.47 | 0.53 | 0.90 |
| SARIMAX | 1.80 | 1.94 | 0.89-2.13 | 3.47 (1.34-4.04) | 1.65 | 1.73 | 7.03 | 0.52 | 1.59 |

Forecasts per horizon, 1 / 7 / 14 d: 114 / 48 / 22. Distinct origin days by node: 1: 32, 4: 47, 5: 37.

## Open-Meteo, ECMWF forecast: 763 forecasts (old filter 761)

| model | score 1-14 d | old filter | 95 % interval | vs split model | 3 d | 7 d | node 1 | node 4 | node 5 |
|---|---|---|---|---|---|---|---|---|---|
| split drying/wetting | 0.50 | 0.51 | 0.45-0.70 |  | 0.77 | 0.51 | 0.70 | 0.53 | 0.33 |
| FAO-56 bucket | 0.62 | 0.63 | 0.56-0.84 | 1.26 (1.01-1.48) | 0.81 | 0.70 | 0.74 | 0.79 | 0.42 |
| exponential drydown | 0.68 | 0.73 | 0.56-1.19 | 1.38 (1.08-1.88) | 1.01 | 0.60 | 0.97 | 0.93 | 0.35 |
| soil water index | 0.96 | 0.96 | 0.92-1.27 | 1.93 (1.67-2.25) | 1.30 | 0.87 | 1.28 | 0.75 | 0.91 |
| persistence | 1.00 | 1.00 | 1.00-1.00 | 2.01 (1.42-2.25) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| average drift | 1.01 | 1.02 | 0.86-1.18 | 2.04 (1.24-2.38) | 0.97 | 0.98 | 1.48 | 1.01 | 0.70 |
| GBM + forecast weather | 1.06 | 1.09 | 0.74-1.10 | 2.13 (1.09-2.41) | 0.85 | 0.76 | 2.47 | 0.53 | 0.90 |
| SARIMAX | 2.09 | 2.23 | 0.98-2.31 | 4.21 (1.39-4.84) | 1.76 | 1.98 | 9.50 | 0.57 | 1.69 |

Forecasts per horizon, 1 / 7 / 14 d: 114 / 48 / 22. Distinct origin days by node: 1: 32, 4: 47, 5: 37.

