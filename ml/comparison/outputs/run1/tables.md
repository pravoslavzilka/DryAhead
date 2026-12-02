# Generated tables

Written by report.py; do not edit by hand.

## A1. Local station, observed weather for the forecast days (perfect forecast)

2318 forecasts per model.

| model | score 1-14 d | 95 % interval | vs split model | 1 d | 3 d | 7 d | 14 d | node 1 | node 4 | node 5 |
|---|---|---|---|---|---|---|---|---|---|---|
| persistence | 1.00 | 1.00-1.00 | 0.98 (0.85-1.12) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| split drying/wetting | 1.02 | 0.89-1.18 |  | 1.14 | 1.04 | 1.16 | 1.00 | 1.03 | 1.30 | 0.79 |
| FAO-56 bucket | 1.10 | 1.06-1.25 | 1.08 (1.03-1.26) | 1.09 | 1.03 | 1.19 | 1.11 | 0.93 | 1.81 | 0.79 |
| HYDRUS-1D | 1.11 | 1.04-1.23 | 1.09 (0.94-1.33) | 1.10 | 1.04 | 1.22 | 1.13 | 0.97 | 1.59 | 0.90 |
| exponential drydown | 1.23 | 0.97-1.38 | 1.21 (0.92-1.36) | 1.05 | 1.09 | 1.27 | 1.31 | 1.29 | 1.45 | 1.00 |
| soil water index | 1.27 | 1.13-1.68 | 1.25 (1.02-1.87) | 1.07 | 1.12 | 1.37 | 1.28 | 0.85 | 2.66 | 0.91 |
| GBM + forecast weather | 1.28 | 1.00-1.79 | 1.26 (0.88-1.95) | 1.18 | 1.26 | 1.69 | 1.13 | 1.21 | 1.70 | 1.02 |
| SARIMAX | 1.29 | 1.10-1.61 | 1.26 (0.96-1.78) | 1.12 | 1.11 | 1.37 | 1.36 | 1.07 | 2.23 | 0.89 |
| average drift | 1.31 | 1.18-1.61 | 1.29 (1.03-1.74) | 1.02 | 1.07 | 1.36 | 1.44 | 0.98 | 2.33 | 0.99 |
| GBM (option_two) | 1.55 | 1.27-2.25 | 1.52 (1.10-2.49) | 1.11 | 1.55 | 1.96 | 1.07 | 1.52 | 1.96 | 1.24 |

## A2. Local station history, archived ECMWF forecast for the forecast days (operational)

2318 forecasts per model.

| model | score 1-14 d | 95 % interval | vs split model | 1 d | 3 d | 7 d | 14 d | node 1 | node 4 | node 5 |
|---|---|---|---|---|---|---|---|---|---|---|
| persistence | 1.00 | 1.00-1.00 | 0.91 (0.77-0.96) | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| split drying/wetting | 1.10 | 1.04-1.29 |  | 1.14 | 1.08 | 1.21 | 1.18 | 1.03 | 1.34 | 0.97 |
| HYDRUS-1D | 1.15 | 1.09-1.33 | 1.04 (0.92-1.18) | 1.09 | 1.09 | 1.17 | 1.23 | 0.99 | 1.54 | 0.99 |
| FAO-56 bucket | 1.21 | 1.17-1.46 | 1.09 (1.04-1.24) | 1.06 | 1.09 | 1.23 | 1.36 | 0.96 | 1.84 | 0.99 |
| exponential drydown | 1.23 | 0.97-1.38 | 1.12 (0.82-1.21) | 1.05 | 1.09 | 1.27 | 1.31 | 1.29 | 1.45 | 1.00 |
| average drift | 1.31 | 1.18-1.61 | 1.19 (0.96-1.45) | 1.02 | 1.07 | 1.36 | 1.44 | 0.98 | 2.33 | 0.99 |
| GBM + forecast weather | 1.40 | 1.14-1.95 | 1.27 (0.95-1.70) | 1.11 | 1.27 | 1.72 | 1.23 | 1.25 | 1.95 | 1.12 |
| soil water index | 1.42 | 1.24-2.05 | 1.29 (1.06-1.76) | 1.07 | 1.15 | 1.47 | 1.79 | 0.98 | 2.58 | 1.15 |
| GBM (option_two) | 1.55 | 1.27-2.25 | 1.40 (1.05-1.96) | 1.11 | 1.55 | 1.96 | 1.07 | 1.52 | 1.96 | 1.24 |
| SARIMAX | 1.55 | 1.34-1.94 | 1.41 (1.11-1.74) | 1.07 | 1.07 | 1.45 | 1.91 | 1.07 | 3.36 | 1.04 |

### A1 RMSE in raw counts

| model | n1 1d | n1 3d | n1 7d | n1 14d | n4 1d | n4 3d | n4 7d | n4 14d | n5 1d | n5 3d | n5 7d | n5 14d |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| persistence | 37 | 67 | 102 | 146 | 63 | 93 | 68 | 109 | 113 | 169 | 246 | 287 |
| average drift | 37 | 66 | 100 | 137 | 67 | 115 | 175 | 344 | 113 | 169 | 242 | 289 |
| exponential drydown | 42 | 85 | 137 | 182 | 63 | 97 | 101 | 194 | 111 | 167 | 253 | 288 |
| soil water index | 36 | 61 | 84 | 117 | 79 | 149 | 234 | 331 | 113 | 165 | 223 | 248 |
| FAO-56 bucket | 37 | 63 | 93 | 131 | 88 | 128 | 163 | 211 | 105 | 142 | 187 | 227 |
| HYDRUS-1D | 39 | 68 | 103 | 119 | 75 | 111 | 142 | 213 | 118 | 155 | 212 | 261 |
| SARIMAX | 37 | 69 | 110 | 162 | 98 | 147 | 190 | 254 | 101 | 142 | 211 | 281 |
| GBM (option_two) | 46 | 108 | 169 | 198 | 67 | 170 | 225 | 87 | 114 | 213 | 341 | 324 |
| GBM + forecast weather | 56 | 86 | 147 | 162 | 70 | 132 | 187 | 131 | 109 | 185 | 299 | 310 |
| split drying/wetting | 37 | 69 | 106 | 153 | 88 | 122 | 136 | 136 | 118 | 143 | 187 | 221 |

## A3. Subset: rain-free drying windows (761 forecasts)

| model | score 1-14 d | 95 % interval | vs split model | node 1 | node 4 | node 5 |
|---|---|---|---|---|---|---|
| split drying/wetting | 0.58 | 0.46-0.96 |  | 0.69 | 0.58 | 0.48 |
| exponential drydown | 0.73 | 0.60-1.30 | 1.27 (0.97-1.74) | 1.02 | 0.98 | 0.40 |
| HYDRUS-1D | 0.98 | 0.82-1.39 | 1.70 (1.25-2.16) | 0.92 | 1.59 | 0.65 |
| persistence | 1.00 | 1.00-1.00 | 1.73 (1.04-2.19) | 1.00 | 1.00 | 1.00 |
| FAO-56 bucket | 1.22 | 1.05-1.74 | 2.11 (1.42-2.41) | 1.28 | 1.82 | 0.77 |
| soil water index | 1.54 | 1.20-2.57 | 2.66 (2.16-3.48) | 1.30 | 2.94 | 0.95 |
| SARIMAX | 1.54 | 1.18-2.22 | 2.68 (1.36-3.88) | 2.22 | 2.55 | 0.65 |
| GBM + forecast weather | 1.99 | 1.08-2.98 | 3.46 (1.30-5.46) | 3.86 | 1.34 | 1.53 |
| average drift | 2.12 | 1.45-2.42 | 3.67 (1.69-4.94) | 2.11 | 2.60 | 1.73 |
| GBM (option_two) | 2.92 | 1.54-4.23 | 5.06 (1.84-7.95) | 5.44 | 2.40 | 1.91 |

## A3. Subset: windows with >= 5 mm of station rain (941 forecasts)

| model | score 1-14 d | 95 % interval | vs split model | node 1 | node 4 | node 5 |
|---|---|---|---|---|---|---|
| persistence | 1.00 | 1.00-1.00 | 0.86 (0.60-1.10) | 1.00 | 1.00 | 1.00 |
| HYDRUS-1D | 1.13 | 1.10-1.50 | 0.97 (0.81-1.38) | 1.01 | 1.59 | 0.90 |
| split drying/wetting | 1.16 | 0.91-1.65 |  | 1.08 | 1.84 | 0.79 |
| average drift | 1.19 | 1.10-1.68 | 1.02 (0.68-1.37) | 0.88 | 1.95 | 0.97 |
| FAO-56 bucket | 1.19 | 1.15-1.87 | 1.02 (0.96-1.34) | 0.96 | 2.17 | 0.81 |
| SARIMAX | 1.25 | 1.08-1.97 | 1.07 (0.72-1.51) | 0.91 | 2.47 | 0.87 |
| soil water index | 1.27 | 1.16-2.22 | 1.09 (0.87-1.97) | 0.83 | 2.93 | 0.85 |
| GBM + forecast weather | 1.33 | 1.12-2.15 | 1.14 (0.70-2.29) | 1.16 | 2.06 | 0.97 |
| exponential drydown | 1.35 | 1.14-1.63 | 1.16 (0.70-1.42) | 1.28 | 1.84 | 1.04 |
| GBM (option_two) | 1.42 | 1.01-2.16 | 1.22 (0.64-2.20) | 1.35 | 1.86 | 1.15 |

## A4. Score by test period (A1)

| model | 2026-08-24 | 2026-09-07 | 2026-09-21 | 2026-10-05 | 2026-10-19 |
|---|---|---|---|---|---|
| persistence | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| average drift | 2.14 | 1.28 | 1.81 | 1.09 | 1.06 |
| exponential drydown | 1.28 | 1.15 | 0.69 | 0.85 | 1.16 |
| soil water index | 1.83 | 1.77 | 1.59 | 1.39 | 1.22 |
| FAO-56 bucket | 1.26 | 1.11 | 1.24 | 1.38 | 1.45 |
| HYDRUS-1D | 1.32 | 1.28 | 1.05 | 1.24 | 1.17 |
| SARIMAX | 1.65 | 1.15 | 2.43 | 1.32 | 1.01 |
| GBM (option_two) | 3.51 | 2.25 | 1.83 | 1.19 | 0.99 |
| GBM + forecast weather | 2.82 | 1.86 | 1.42 | 1.18 | 1.08 |
| split drying/wetting | 0.88 | 0.86 | 0.83 | 1.05 | 1.44 |

## A5. Optimiser-seed stability (A1)

| model | seed 0 | seed 1 | seed 2 |
|---|---|---|---|
| persistence | 1.000 | 1.000 | 1.000 |
| average drift | 1.311 | 1.311 | 1.311 |
| exponential drydown | 1.232 | 1.232 | 1.232 |
| soil water index | 1.269 | 1.267 | 1.284 |
| FAO-56 bucket | 1.098 | 1.087 | 1.086 |
| HYDRUS-1D | 1.114 | 1.101 | 1.089 |
| SARIMAX | 1.286 | 1.286 | 1.286 |
| GBM (option_two) | 1.545 | 1.533 | 1.502 |
| GBM + forecast weather | 1.284 | 1.291 | 1.275 |
| split drying/wetting | 1.019 | 1.005 | 1.007 |

## A6. Input ablation, whole test period (observed weather of each source)

2318 forecasts per model. 'x / local' above 1 means the local station does better.

| model | local station (Zaježová, ~1 km) | SHMÚ Sliač (21 km) | Open-Meteo grid (no station) | sliac / local | openmeteo / local |
|---|---|---|---|---|---|
| soil water index | 1.27 | 0.96 | 0.96 | 0.76 (0.63-0.87) | 0.75 (0.58-0.88) |
| FAO-56 bucket | 1.10 | 1.05 | 1.10 | 0.95 (0.86-1.06) | 1.00 (0.87-1.09) |
| HYDRUS-1D | 1.11 | 1.37 | 0.99 | 1.23 (0.95-1.54) | 0.89 (0.81-0.96) |
| SARIMAX | 1.29 | 1.64 | 1.66 | 1.27 (1.08-1.56) | 1.29 (0.81-1.79) |
| GBM (option_two) | 1.55 | 1.54 | 1.67 | 1.00 (0.91-1.10) | 1.08 (0.91-1.31) |
| GBM + forecast weather | 1.28 | 1.27 | 1.65 | 0.99 (0.92-1.11) | 1.29 (0.96-1.68) |
| split drying/wetting | 1.02 | 0.91 | 0.95 | 0.89 (0.83-1.11) | 0.94 (0.83-1.01) |

## A7. Input ablation with the nearest official station (targets to 30 Sep only)

1253 forecasts per model. 'x / local' above 1 means the local station does better.

| model | local station (Zaježová, ~1 km) | SHMÚ Vígľaš (12 km) | SHMÚ Sliač (21 km) | Open-Meteo grid (no station) | vigla / local | sliac / local | openmeteo / local |
|---|---|---|---|---|---|---|---|
| soil water index | 1.73 | 1.46 | 1.03 | 0.98 | 0.85 (0.78-0.99) | 0.60 (0.48-0.68) | 0.57 (0.50-0.66) |
| FAO-56 bucket | 1.09 | 0.98 | 0.91 | 0.86 | 0.90 (0.73-1.16) | 0.83 (0.74-1.19) | 0.79 (0.72-0.91) |
| HYDRUS-1D | 1.25 | 1.11 | 1.89 | 1.18 | 0.89 (0.84-1.12) | 1.51 (1.15-2.37) | 0.94 (0.87-1.02) |
| SARIMAX | 1.31 | 1.26 | 1.76 | 2.77 | 0.96 (0.82-1.07) | 1.34 (1.26-1.71) | 2.11 (1.37-2.44) |
| GBM (option_two) | 2.31 | 1.91 | 2.14 | 2.82 | 0.83 (0.78-1.01) | 0.93 (0.88-1.03) | 1.22 (0.91-1.61) |
| GBM + forecast weather | 1.88 | 1.50 | 1.76 | 2.92 | 0.80 (0.68-1.06) | 0.94 (0.88-0.96) | 1.56 (0.90-2.20) |
| split drying/wetting | 0.94 | 0.87 | 1.01 | 0.92 | 0.92 (0.75-1.18) | 1.07 (1.04-1.28) | 0.98 (0.98-1.28) |

## Weather agreement with the local station (from 1 Jul)

| source | days | rain_total_mm | ref_rain_total_mm | rain_daily_r | rain_days_5mm_ref | rain_days_5mm_hit | et0_ratio | et0_daily_r |
|---|---|---|---|---|---|---|---|---|
| vigla | 92 | 108.20 | 91.20 | 0.50 | 4 | 3 | 1.40 | 0.95 |
| sliac | 131 | 121.70 | 132.70 | 0.55 | 7 | 6 | 1.33 | 0.97 |
| openmeteo | 131 | 116.60 | 132.70 | 0.66 | 7 | 5 | 1.43 | 0.98 |

## B1. Current-state products vs the observed daily series

| node | product | days | R | R_lo | R_hi | anomaly_R | anom_lo | anom_hi | daily_change_R |
|---|---|---|---|---|---|---|---|---|---|
| 1 | ERA5-Land 0-7 cm | 120 | 0.43 | -0.05 | 0.75 | 0.09 | -0.11 | 0.33 | -0.06 |
| 1 | ERA5-Land 7-28 cm | 120 | 0.62 | 0.12 | 0.89 | 0.30 | 0.05 | 0.57 | -0.02 |
| 1 | yardstick: node 4 | 101 | 0.17 | -0.33 | 0.44 | 0.49 | 0.26 | 0.79 | 0.07 |
| 1 | yardstick: node 5 | 108 | 0.63 | 0.37 | 0.81 | 0.44 | 0.23 | 0.70 | 0.05 |
| 4 | ERA5-Land 0-7 cm | 102 | -0.01 | -0.36 | 0.33 | 0.17 | -0.16 | 0.39 | 0.34 |
| 4 | ERA5-Land 7-28 cm | 102 | -0.35 | -0.63 | 0.06 | -0.04 | -0.37 | 0.38 | 0.01 |
| 4 | yardstick: node 1 | 101 | 0.17 | -0.33 | 0.44 | 0.49 | 0.26 | 0.79 | 0.07 |
| 4 | yardstick: node 5 | 97 | 0.28 | -0.43 | 0.80 | 0.76 | 0.46 | 0.89 | 0.58 |
| 5 | ERA5-Land 0-7 cm | 109 | 0.62 | 0.08 | 0.81 | 0.50 | 0.19 | 0.67 | 0.65 |
| 5 | ERA5-Land 7-28 cm | 109 | 0.58 | -0.22 | 0.80 | 0.63 | 0.23 | 0.82 | 0.20 |
| 5 | yardstick: node 1 | 108 | 0.63 | 0.37 | 0.81 | 0.44 | 0.23 | 0.70 | 0.05 |
| 5 | yardstick: node 4 | 97 | 0.28 | -0.43 | 0.80 | 0.76 | 0.46 | 0.89 | 0.58 |
| 2 | ERA5-Land 0-7 cm | 27 | 0.26 | -0.74 | 0.41 | 0.52 | 0.11 | 0.72 | 0.65 |
| 2 | ERA5-Land 7-28 cm | 27 | -0.25 | -0.93 | 0.91 | -0.06 | -0.86 | 0.91 | 0.27 |
| 2 | yardstick: node 1 | 27 | -0.54 | -0.79 | -0.37 | -0.54 | -0.60 | -0.11 | -0.29 |
| 2 | yardstick: node 4 | 11 | -0.07 | -0.21 | -0.07 |  |  |  | 0.35 |
| 2 | yardstick: node 5 | 20 | 0.07 | -0.61 | 0.97 | 0.16 | -0.53 | 0.99 | 0.59 |

### B1 unbiased RMSE, m3/m3 (sensor_sd = what a flat line would score)

| node | product | ubRMSE_water50 | sensor_sd_water50 | ubRMSE_water100 | sensor_sd_water100 |
|---|---|---|---|---|---|
| 1 | ERA5-Land 0-7 cm | 0.046 | 0.034 | 0.047 | 0.037 |
| 1 | ERA5-Land 7-28 cm | 0.029 | 0.034 | 0.031 | 0.037 |
| 4 | ERA5-Land 0-7 cm | 0.134 | 0.125 | 0.235 | 0.235 |
| 4 | ERA5-Land 7-28 cm | 0.138 | 0.125 | 0.246 | 0.235 |
| 5 | ERA5-Land 0-7 cm | 0.045 | 0.052 | 0.063 | 0.074 |
| 5 | ERA5-Land 7-28 cm | 0.043 | 0.052 | 0.064 | 0.074 |
| 2 | ERA5-Land 0-7 cm | 0.060 | 0.060 | 0.076 | 0.081 |
| 2 | ERA5-Land 7-28 cm | 0.075 | 0.060 | 0.093 | 0.081 |

## B2. Event check

Node cells: drop in raw counts (positive = wetter). Product cells: rise in m3/m3.

|  | 2026-07-15 | 2026-07-17 | 2026-08-20 | 2026-08-21 | 2026-09-11 | 2026-10-10 | 2026-10-22 | 2026-10-25 |
|---|---|---|---|---|---|---|---|---|
| last_day | 2026-07-15 | 2026-07-18 | 2026-08-21 | 2026-08-22 | 2026-09-12 | 2026-10-11 | 2026-10-22 | 2026-10-27 |
| station_mm | 24.7 | 5.7 | 11.0 | 12.8 | 22.9 | 8.0 | 16.6 | 7.5 |
| rain_openmeteo_mm | 1.3 | 2.9 | 15.1 | 13.7 | 12.0 | 6.7 | 19.2 | 9.0 |
| rain_sliac_mm | 13.6 | 2.7 | 19.5 | 19.5 | 16.0 | 7.1 | 24.0 | 10.0 |
| rain_vigla_mm | 20.3 | 21.4 | 22.2 | 22.2 | 20.0 | - | - | - |
| node1 | wetter (+82) | wetter (+332) | no (+15) | no (+29) | wetter (+48) | wetter (+76) | wetter (+121) | wetter (+169) |
| node4 | wetter (+943) | wetter (+42) | wetter (+494) | wetter (+505) | wetter (+182) | no (-3) | no data | wetter (+357) |
| node5 | wetter (+396) | wetter (+155) | wetter (+162) | wetter (+162) | wetter (+324) | no data | wetter (+540) | wetter (+473) |
| node2 | no data | no data | no data | no data | no data | no data | wetter (+447) | no (-217) |
| ERA5-Land 0-7 cm | wetter (+0.042) | no (-0.004) | wetter (+0.058) | wetter (+0.068) | wetter (+0.151) | wetter (+0.051) | wetter (+0.132) | wetter (+0.035) |
| ERA5-Land 7-28 cm | no (-0.002) | no (-0.002) | wetter (+0.013) | wetter (+0.012) | wetter (+0.053) | no (+0.004) | wetter (+0.059) | wetter (+0.024) |
| rain_ecmwf_fc_issued_day_before_mm | - | - | - | - | 17.3 | 0.1 | 19.0 | 4.9 |
| ECMWF fc 0-7 cm | - | - | - | - | wetter (+0.164) | no (-0.007) | wetter (+0.164) | wetter (+0.018) |
| ECMWF fc 7-28 cm | - | - | - | - | wetter (+0.021) | no (-0.001) | wetter (+0.047) | wetter (+0.027) |

## B3. Did the product dry during the nodes' drying spells (>= 5 days)?

| product | 1 | 2 | 4 | 5 |
|---|---|---|---|---|
| ERA5-Land 0-7 cm | 1/3 | 1/1 | 4/6 | 5/8 |
| ERA5-Land 7-28 cm | 2/3 | 1/1 | 6/6 | 6/8 |

## B4. ECMWF soil-moisture forecast against our forecasts, same origins and horizons

Mean over nodes 1/4/5 (ratio: geometric mean).

### 1 days ahead

| forecast | level_R | anomaly_R | change_R | ubRMSE_water50 | ubRMSE_water100 | rmse / persistence | rows |
|---|---|---|---|---|---|---|---|
| ECMWF soil moisture forecast 0-7 cm | 0.199 | 0.178 | 0.430 | 0.075 | 0.106 | 0.890 | 194 |
| ECMWF soil moisture forecast 7-28 cm | 0.124 | 0.005 | 0.274 | 0.063 | 0.100 | 0.998 | 194 |
| persistence | 0.903 | 0.842 |  | 0.030 | 0.067 | 1.000 | 194 |
| split model, ECMWF weather forecast | 0.864 | 0.655 | 0.211 | 0.036 | 0.085 | 1.144 | 194 |
| split model, observed weather (upper bound) | 0.864 | 0.654 | 0.213 | 0.037 | 0.085 | 1.144 | 194 |

### 3 days ahead

| forecast | level_R | anomaly_R | change_R | ubRMSE_water50 | ubRMSE_water100 | rmse / persistence | rows |
|---|---|---|---|---|---|---|---|
| ECMWF soil moisture forecast 0-7 cm | 0.226 | 0.253 | 0.375 | 0.073 | 0.104 | 0.922 | 184 |
| ECMWF soil moisture forecast 7-28 cm | 0.112 | -0.067 | 0.334 | 0.061 | 0.098 | 0.994 | 184 |
| persistence | 0.755 | 0.571 |  | 0.044 | 0.095 | 1.000 | 184 |
| split model, ECMWF weather forecast | 0.669 | 0.510 | 0.369 | 0.050 | 0.100 | 1.079 | 184 |
| split model, observed weather (upper bound) | 0.701 | 0.635 | 0.446 | 0.047 | 0.104 | 1.044 | 184 |

### 7 days ahead

| forecast | level_R | anomaly_R | change_R | ubRMSE_water50 | ubRMSE_water100 | rmse / persistence | rows |
|---|---|---|---|---|---|---|---|
| ECMWF soil moisture forecast 0-7 cm | 0.325 | 0.378 | 0.401 | 0.069 | 0.099 | 1.017 | 166 |
| ECMWF soil moisture forecast 7-28 cm | 0.172 | 0.209 | 0.442 | 0.057 | 0.094 | 0.987 | 166 |
| persistence | 0.553 | 0.016 |  | 0.048 | 0.102 | 1.000 | 166 |
| split model, ECMWF weather forecast | 0.401 | 0.107 | 0.389 | 0.056 | 0.101 | 1.206 | 166 |
| split model, observed weather (upper bound) | 0.405 | 0.259 | 0.492 | 0.053 | 0.093 | 1.164 | 166 |

### 14 days ahead

| forecast | level_R | anomaly_R | change_R | ubRMSE_water50 | ubRMSE_water100 | rmse / persistence | rows |
|---|---|---|---|---|---|---|---|
| ECMWF soil moisture forecast 0-7 cm | 0.073 | -0.071 | -0.042 | 0.091 | 0.129 | 1.172 | 144 |
| ECMWF soil moisture forecast 7-28 cm | 0.151 | -0.017 | 0.061 | 0.072 | 0.112 | 0.998 | 144 |
| persistence | 0.116 | -0.428 |  | 0.058 | 0.115 | 1.000 | 144 |
| split model, ECMWF weather forecast | 0.005 | -0.410 | 0.002 | 0.073 | 0.125 | 1.180 | 144 |
| split model, observed weather (upper bound) | 0.235 | -0.199 | 0.400 | 0.059 | 0.106 | 1.000 | 144 |

### 1-14 days

| forecast | rmse / persistence |
|---|---|
| ECMWF soil moisture forecast 0-7 cm | 1.052 |
| ECMWF soil moisture forecast 7-28 cm | 0.993 |
| persistence | 1.000 |
| split model, ECMWF weather forecast | 1.103 |
| split model, observed weather (upper bound) | 1.019 |
