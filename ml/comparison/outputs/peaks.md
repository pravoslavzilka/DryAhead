# Wetting peak per rain event

Written by peaks.py; rules in PEAK_RULE.md.

HYDRUS library: 2000 soils, 50 failed runs.

## Events split at 24 h dry (9 rain events, 21 node-events)

### Peak height

| model | RMSE / no rise | vs E1 (95 %) | RMSE node 1 | RMSE node 4 | RMSE node 5 | bias |
|---|---|---|---|---|---|---|
| no rise | 1.00 | 1.19 (0.61-1.88) | 149.67 | 173.94 | 539.14 | -177.80 |
| current as is (24 h target) | 0.68 | 0.81 (0.17-1.34) | 148.59 | 72.28 | 416.01 | -109.25 |
| current refitted on peak | 0.63 | 0.75 (0.18-1.21) | 137.90 | 74.88 | 346.69 | -87.57 |
| E1 total rain | 0.84 | 1.00 | 298.05 | 81.85 | 343.68 | -20.05 |
| E2 hourly store | 0.41 | 0.48 (0.09-0.69) | 135.32 | 20.15 | 348.12 | -89.01 |
| E3 hourly store + delay | 0.41 | 0.48 (0.09-0.69) | 135.24 | 20.15 | 343.79 | -84.76 |
| E4 rain x dryness before | 0.57 | 0.68 (0.33-1.09) | 135.36 | 56.37 | 343.68 | -91.21 |
| SWI hourly | 0.57 | 0.67 (0.19-1.03) | 127.09 | 75.96 | 264.39 | -19.89 |
| HYDRUS-1D H1 (soil on events) | 0.43 | 0.51 (0.18-0.85) | 143.65 | 29.57 | 258.34 | -82.79 |
| HYDRUS-1D H2 (soil on all days) | 0.76 | 0.90 (0.41-1.47) | 145.08 | 111.51 | 381.87 | -102.90 |

### Peak time (hours)

| model | responded events | with a predicted time | median error h | within 3 h | rain clock, same events: median error h | rain clock: within 3 h |
|---|---|---|---|---|---|---|
| E2 hourly store | 10 | 10 | 1.50 | 6 | 5.65 | 5.00 |
| E3 hourly store + delay | 10 | 10 | 29.37 | 3 | 5.65 | 5.00 |
| SWI hourly | 10 | 10 | 48.50 | 0 | 5.65 | 5.00 |
| HYDRUS-1D H1 (soil on events) | 10 | 9 | 17.00 | 0 | 2.67 | 5.00 |
| HYDRUS-1D H2 (soil on all days) | 10 | 9 | 7.00 | 2 | 2.67 | 5.00 |
| rain clock, all | 10 | 10 | 5.65 | 5 |  |  |

## Events split at 12 h dry (10 rain events, 24 node-events)

### Peak height

| model | RMSE / no rise | vs E1 (95 %) | RMSE node 1 | RMSE node 4 | RMSE node 5 | bias |
|---|---|---|---|---|---|---|
| no rise | 1.00 | 1.40 (1.03-1.82) | 102.22 | 166.07 | 483.57 | -159.16 |
| current as is (24 h target) | 0.79 | 1.11 (0.30-1.27) | 100.75 | 108.24 | 376.50 | -89.61 |
| current refitted on peak | 0.75 | 1.04 (0.35-1.17) | 94.54 | 111.98 | 321.41 | -70.21 |
| E1 total rain | 0.72 | 1.00 | 93.67 | 103.07 | 311.10 | -61.86 |
| E2 hourly store | 0.76 | 1.06 (0.28-1.20) | 92.73 | 121.44 | 319.22 | -65.76 |
| E3 hourly store + delay | 0.75 | 1.06 (0.28-1.20) | 94.40 | 115.80 | 323.02 | -64.92 |
| E4 rain x dryness before | 0.65 | 0.91 (0.65-1.03) | 93.67 | 78.52 | 311.10 | -65.76 |
| SWI hourly | 0.78 | 1.09 (0.65-1.28) | 82.39 | 190.10 | 247.44 | -15.06 |
| HYDRUS-1D H1 (soil on events) | 0.53 | 0.74 (0.24-0.88) | 99.02 | 45.27 | 271.01 | -76.13 |
| HYDRUS-1D H2 (soil on all days) | 0.73 | 1.02 (0.60-1.22) | 100.90 | 97.59 | 323.04 | -85.63 |

### Peak time (hours)

| model | responded events | with a predicted time | median error h | within 3 h | rain clock, same events: median error h | rain clock: within 3 h |
|---|---|---|---|---|---|---|
| E2 hourly store | 12 | 12 | 2.50 | 7 | 6.95 | 6.00 |
| E3 hourly store + delay | 12 | 12 | 26.88 | 0 | 6.95 | 6.00 |
| SWI hourly | 12 | 12 | 37.50 | 0 | 6.95 | 6.00 |
| HYDRUS-1D H1 (soil on events) | 12 | 12 | 13.50 | 0 | 6.95 | 6.00 |
| HYDRUS-1D H2 (soil on all days) | 12 | 10 | 7.00 | 3 | 6.95 | 5.00 |
| rain clock, all | 12 | 12 | 6.95 | 6 |  |  |

## Events split at 48 h dry (7 rain events, 17 node-events)

### Peak height

| model | RMSE / no rise | vs E1 (95 %) | RMSE node 1 | RMSE node 4 | RMSE node 5 | bias |
|---|---|---|---|---|---|---|
| no rise | 1.00 | 0.80 (0.32-1.75) | 142.47 | 88.55 | 532.67 | -152.85 |
| current as is (24 h target) | 0.99 | 0.79 (0.16-1.38) | 141.02 | 129.93 | 359.27 | -83.69 |
| current refitted on peak | 0.81 | 0.64 (0.18-1.00) | 110.74 | 131.68 | 242.15 | -56.91 |
| E1 total rain | 1.25 | 1.00 | 318.30 | 160.29 | 259.33 | 33.99 |
| E2 hourly store | 0.73 | 0.58 (0.19-0.97) | 101.00 | 99.84 | 259.33 | -52.64 |
| E3 hourly store + delay | 0.63 | 0.50 (0.16-0.87) | 100.35 | 99.84 | 166.03 | -35.71 |
| E4 rain x dryness before | 0.69 | 0.55 (0.31-0.84) | 100.51 | 83.13 | 259.33 | -51.42 |
| SWI hourly | 0.61 | 0.49 (0.13-1.01) | 86.73 | 129.95 | 135.97 | 15.34 |
| HYDRUS-1D H1 (soil on events) | 0.56 | 0.45 (0.15-0.70) | 105.68 | 83.17 | 135.10 | -42.72 |
| HYDRUS-1D H2 (soil on all days) | 0.90 | 0.72 (0.28-1.11) | 105.68 | 139.84 | 335.94 | -57.60 |

### Peak time (hours)

| model | responded events | with a predicted time | median error h | within 3 h | rain clock, same events: median error h | rain clock: within 3 h |
|---|---|---|---|---|---|---|
| E2 hourly store | 8 | 8 | 19.50 | 2 | 13.88 | 2.00 |
| E3 hourly store + delay | 8 | 8 | 24.99 | 2 | 13.88 | 2.00 |
| SWI hourly | 8 | 8 | 37.00 | 0 | 13.88 | 2.00 |
| HYDRUS-1D H1 (soil on events) | 8 | 8 | 28.00 | 0 | 13.88 | 2.00 |
| HYDRUS-1D H2 (soil on all days) | 8 | 8 | 16.50 | 2 | 13.88 | 2.00 |
| rain clock, all | 8 | 8 | 13.88 | 2 |  |  |

## Noise check: the same measurement without rain

| node | dry windows | median peak rise | 90th percentile | share above threshold | median 24 h rise | threshold |
|---|---|---|---|---|---|---|
| 1 | 24.00 | 25.62 | 280.87 | 0.33 | 7.75 | 43.30 |
| 4 | 21.00 | 0.00 | 50.25 | 0.14 | 0.00 | 30.80 |
| 5 | 23.00 | 6.75 | 28.55 | 0.13 | 0.50 | 18.46 |

## Soils HYDRUS chose

| model | node | training events | soil | gain | theta_r | theta_s | log_alpha | n | log_Ks | kc | soil_evap |
|---|---|---|---|---|---|---|---|---|---|---|---|
| HYDRUS-1D H1 (soil on events) | 1 | 4 | 815 | 2095.55 | 0.05 | 0.39 | -1.10 | 1.59 | 0.77 | 0.29 | 0.21 |
| HYDRUS-1D H2 (soil on all days) | 1 | 4 | 815 | 2095.55 | 0.05 | 0.39 | -1.10 | 1.59 | 0.77 | 0.29 | 0.21 |
| HYDRUS-1D H1 (soil on events) | 1 | 6 | 815 | 813.76 | 0.05 | 0.39 | -1.10 | 1.59 | 0.77 | 0.29 | 0.21 |
| HYDRUS-1D H2 (soil on all days) | 1 | 6 | 815 | 813.76 | 0.05 | 0.39 | -1.10 | 1.59 | 0.77 | 0.29 | 0.21 |
| HYDRUS-1D H1 (soil on events) | 1 | 7 | 815 | 671.34 | 0.05 | 0.39 | -1.10 | 1.59 | 0.77 | 0.29 | 0.21 |
| HYDRUS-1D H2 (soil on all days) | 1 | 7 | 815 | 671.34 | 0.05 | 0.39 | -1.10 | 1.59 | 0.77 | 0.29 | 0.21 |
| HYDRUS-1D H1 (soil on events) | 1 | 9 | 815 | 682.19 | 0.05 | 0.39 | -1.10 | 1.59 | 0.77 | 0.29 | 0.21 |
| HYDRUS-1D H2 (soil on all days) | 1 | 9 | 815 | 682.19 | 0.05 | 0.39 | -1.10 | 1.59 | 0.77 | 0.29 | 0.21 |
| HYDRUS-1D H1 (soil on events) | 1 | 11 | 909 | 940.07 | 0.08 | 0.42 | -1.74 | 1.33 | 1.75 | 0.03 | 0.04 |
| HYDRUS-1D H2 (soil on all days) | 1 | 11 | 815 | 682.19 | 0.05 | 0.39 | -1.10 | 1.59 | 0.77 | 0.29 | 0.21 |
| HYDRUS-1D H1 (soil on events) | 4 | 4 | 383 | 5941.28 | 0.07 | 0.39 | -1.11 | 1.58 | 1.87 | 0.58 | 0.49 |
| HYDRUS-1D H2 (soil on all days) | 4 | 4 | 503 | 5846.79 | 0.06 | 0.38 | -1.16 | 1.92 | 1.72 | 0.08 | 0.56 |
| HYDRUS-1D H1 (soil on events) | 4 | 6 | 383 | 5941.28 | 0.07 | 0.39 | -1.11 | 1.58 | 1.87 | 0.58 | 0.49 |
| HYDRUS-1D H2 (soil on all days) | 4 | 6 | 523 | 5846.79 | 0.09 | 0.43 | -1.24 | 1.87 | 1.22 | 0.08 | 0.68 |
| HYDRUS-1D H1 (soil on events) | 4 | 7 | 383 | 5941.28 | 0.07 | 0.39 | -1.11 | 1.58 | 1.87 | 0.58 | 0.49 |
| HYDRUS-1D H2 (soil on all days) | 4 | 7 | 825 | 6134.87 | 0.04 | 0.45 | -1.12 | 1.52 | 1.51 | 0.06 | 0.67 |
| HYDRUS-1D H1 (soil on events) | 4 | 9 | 990 | 7802.74 | 0.06 | 0.42 | -1.28 | 1.61 | 0.91 | 0.50 | 0.70 |
| HYDRUS-1D H2 (soil on all days) | 4 | 9 | 825 | 6037.30 | 0.04 | 0.45 | -1.12 | 1.52 | 1.51 | 0.06 | 0.67 |
| HYDRUS-1D H1 (soil on events) | 4 | 10 | 990 | 7802.74 | 0.06 | 0.42 | -1.28 | 1.61 | 0.91 | 0.50 | 0.70 |
| HYDRUS-1D H2 (soil on all days) | 4 | 10 | 825 | 5941.28 | 0.04 | 0.45 | -1.12 | 1.52 | 1.51 | 0.06 | 0.67 |
| HYDRUS-1D H1 (soil on events) | 5 | 4 | 815 | 3230.68 | 0.05 | 0.39 | -1.10 | 1.59 | 0.77 | 0.29 | 0.21 |
| HYDRUS-1D H2 (soil on all days) | 5 | 4 | 947 | 2344.44 | 0.08 | 0.42 | -1.20 | 1.76 | 0.89 | 0.15 | 0.33 |
| HYDRUS-1D H1 (soil on events) | 5 | 6 | 653 | 3916.04 | 0.06 | 0.40 | -1.09 | 1.41 | 0.85 | 0.44 | 0.43 |
| HYDRUS-1D H2 (soil on all days) | 5 | 6 | 671 | 2708.34 | 0.05 | 0.41 | -1.06 | 1.74 | 1.11 | 0.17 | 0.76 |
| HYDRUS-1D H1 (soil on events) | 5 | 7 | 1510 | 4746.80 | 0.05 | 0.46 | -1.20 | 1.69 | 0.72 | 0.74 | 0.49 |
| HYDRUS-1D H2 (soil on all days) | 5 | 7 | 1647 | 3030.00 | 0.06 | 0.45 | -1.14 | 1.75 | 1.02 | 0.06 | 0.07 |
| HYDRUS-1D H1 (soil on events) | 5 | 9 | 1510 | 4746.80 | 0.05 | 0.46 | -1.20 | 1.69 | 0.72 | 0.74 | 0.49 |
| HYDRUS-1D H2 (soil on all days) | 5 | 9 | 1647 | 2981.81 | 0.06 | 0.45 | -1.14 | 1.75 | 1.02 | 0.06 | 0.07 |

