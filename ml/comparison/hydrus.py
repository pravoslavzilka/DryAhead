"""HYDRUS-1D (public Fortran source, github.com/phydrus/source_code, built with
gfortran) as one of the part A forecasting models.

Build once:
    git clone https://github.com/phydrus/source_code data/hydrus_src
    gfortran -O2 -ffpe-summary=none -std=legacy -static \
        -o data/hydrus_build/hydrus.exe data/hydrus_src/source/*.FOR

Setup: 70 cm homogeneous column, 2 cm nodes, free drainage, atmospheric top
boundary, Feddes root uptake over the top 30 cm, observation node at 10 cm (the
sensor depth). The hydraulic functions are evaluated directly (ha = hb = 0): with
an interpolation table ending at 10 m suction, below the 150 m the surface may
reach, 12-20 % of soils diverged to NaN. Root uptake is uncompensated (OmegaC = 1).
With no solutes HYDRUS reads "iMoSink OmegaC"; an extra cRootMax value on that
line was read as OmegaC = 0, i.e. full compensation, which also divides 0/0 when
the whole root zone is near saturation (SINK.FOR line 97). Soil bounds cover loam and sandy loam, the textures the land-use
plan reports for the area's Cambisols.

A simulation depends on weather and soil only, not on the node. So for each
weather record we run one Latin-hypercube library of soils once, and each
(node, period) fit picks the member whose changes, scaled by a fitted gain,
best forecast its training readings (same loss as the other fitted models):
    reading(t+h) = reading(t) - gain * (theta10(t+h) - theta10(t))

    python hydrus.py        # prints one run and its water-balance error
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from scipy.stats import qmc

HERE = os.path.dirname(os.path.abspath(__file__))
EXE = os.path.join(HERE, "data", "hydrus_build", "hydrus.exe")
LIB_DIR = os.path.join(HERE, "data", "hydrus_lib")
LIBRARY_SIZE = 2000
SENSOR_CM = 10
DEPTH_CM, DZ_CM, ROOT_CM = 70, 2, 30

# name: (low, high); log10 for alpha [1/cm] and Ks [cm/day]
BOUNDS = {"theta_r": (0.04, 0.09), "theta_s": (0.38, 0.46), "log_alpha": (-1.82, -1.05),
          "n": (1.30, 2.00), "log_Ks": (0.70, 2.18),
          "kc": (0.02, 1.6),           # demand = kc * ET0
          "soil_evap": (0.0, 0.8)}     # share of demand evaporating from the surface

SELECTOR = """Pcp_File_Version=4
*** BLOCK A: BASIC INFORMATION ***
Heading
soil-moisture comparison
LUnit TUnit MUnit
cm
days
mmol
lWat  lChem  lTemp  lSink  lRoot  lShort  lWDep  lScreen  AtmInf  lEquil  lInverse
t  f  f  t  f  t  f  f  t  t  f
lSnow  lHP1  lMeteo  lVapor  lActRSU  lFlux  lIrrig
f  f  f  f  f  f  f
NMat NLay CosAlfa
1 1 1
*** BLOCK B: WATER FLOW INFORMATION ***
MaxIt  TolTh  TolH
20   0.0005   0.5
TopInf  WLayer  KodTop  lInitW
t f -1 f
BotInf  qGWLF  FreeD  SeepF  KodBot  qDrain  hSeep
f f t f -1 f 0
ha  hb
0 0
iModel  iHyst
0 0
  thr  ths  Alfa    n    Ks   l
{theta_r:.5f} {theta_s:.5f} {alpha:.6f} {n:.5f} {Ks:.4f} 0.5
*** BLOCK C: TIME INFORMATION ***
dt dtMin dtMax dMul dMul2 ItMin ItMax MPL
0.001 1e-06 0.25 1.3 0.7 3 7 {days}
tInit tMax
0 {days}
lPrint nPrintSteps tPrintInterval lEnter
f 1 1 f
TPrint(1),TPrint(2),...,TPrint(MPL)
{times}
*** BLOCK G: ROOT WATER UPTAKE INFORMATION ***
iMoSink OmegaC
0    1
P0 P2H P2L P3 r2H r2L
-10    -200    -800    -8000    0.5    0.1
POptm(1),POptm(2),...,POptm(NMat)
-25
*** END OF INPUT FILE SELECTOR.IN ***
"""


def _profile() -> str:
    z = np.arange(0, DEPTH_CM + 1, DZ_CM)
    beta = np.where(z <= ROOT_CM, np.maximum(1 - z / (ROOT_CM + 5), 0.0), 0.0)
    lines = ["Pcp_File_Version=4", "0", f"{len(z)} 0 0 0       x    h  Mat  Lay  Beta  Axz  Bxz  Dxz  Temp"]
    lines += [f"{i + 1:4d} {-float(d):7.1f} -300 1 1 {b:.4f} 1.0 1.0 1.0 20.0" for i, (d, b) in enumerate(zip(z, beta))]
    lines += ["1", str(SENSOR_CM // DZ_CM + 1)]  # one observation node
    return "\n".join(lines) + "\n"


def _atmosphere(rain_cm, demand_cm, soil_evap) -> str:
    lines = ["Pcp_File_Version=4", "*** BLOCK I: ATMOSPHERIC INFORMATION ***", "MaxAL", str(len(rain_cm)),
             "lDailyVar lSinusVar lLai lBCCycles lInterc", "f f f f f",
             "hCritS (max. allowed pressure head at the soil surface)", "1e+30",
             " tAtm     Prec  rSoil  rRoot   hCritA  rB  hB  ht  tTop  tBot  Ampl  cTop  cBot"]
    for t, (p, e) in enumerate(zip(rain_cm, demand_cm), 1):
        lines.append(f"{t} {p:.5f} {soil_evap * e:.5f} {(1 - soil_evap) * e:.5f} 15000 0 0 0 0 0 0 0 0")
    lines.append("end*** END OF INPUT FILE ATMOSPH.IN ***")
    return "\n".join(lines) + "\n"


def run(soil: dict, rain_cm: np.ndarray, et_cm: np.ndarray, workdir: str) -> np.ndarray:
    """theta at 10 cm at the start of day 0..len-1 (day i is reached after the
    forcing of days 0..i-1). NaN everywhere if the run fails or stops early."""
    steps = len(rain_cm) - 1
    out = np.full(steps + 1, np.nan)
    os.makedirs(workdir, exist_ok=True)
    obs_path = os.path.join(workdir, "OBS_NODE.OUT")
    if os.path.exists(obs_path):
        os.remove(obs_path)
    files = {
        "SELECTOR.IN": SELECTOR.format(theta_r=soil["theta_r"], theta_s=soil["theta_s"], alpha=10 ** soil["log_alpha"],
                                       n=soil["n"], Ks=10 ** soil["log_Ks"], days=steps,
                                       times=" ".join(str(t) for t in range(1, steps + 1))),
        "PROFILE.DAT": _profile(),
        "ATMOSPH.IN": _atmosphere(rain_cm[:steps], soil["kc"] * et_cm[:steps], soil["soil_evap"]),
    }
    for name, text in files.items():
        with open(os.path.join(workdir, name), "w") as f:
            f.write(text)
    try:
        subprocess.run([EXE, workdir, "-1"], capture_output=True, timeout=30, cwd=workdir)
    except subprocess.TimeoutExpired:
        return out
    if not os.path.exists(obs_path):
        return out
    values = {}
    with open(obs_path, errors="ignore") as f:
        for line in f:
            p = line.split()
            if len(p) >= 3:
                try:
                    values[round(float(p[0]), 4)] = float(p[2])
                except ValueError:
                    pass
    if all(float(t) in values for t in range(1, steps + 1)):
        out[1:] = [values[float(t)] for t in range(1, steps + 1)]
        out[0] = out[1]  # not printed; no forecast origin uses day 0
    return out


def sample(seed: int, size: int = LIBRARY_SIZE) -> list[dict]:
    lo, hi = np.array(list(BOUNDS.values())).T
    X = qmc.scale(qmc.LatinHypercube(d=len(BOUNDS), seed=seed).random(size), lo, hi)
    return [dict(zip(BOUNDS, map(float, x))) for x in X]


def forcing(s) -> tuple[np.ndarray, np.ndarray]:
    """Daily rain and ET0 in cm for the steps day i -> i+1."""
    return np.nan_to_num(s.rain_step) / 10, np.clip(np.nan_to_num(s.et_step), 0, None) / 10


def library_path(s, seed: int) -> str:
    rain, et = forcing(s)
    key = hashlib.sha1(np.concatenate([rain, et]).round(6).tobytes() + f"{seed}|{LIBRARY_SIZE}".encode()
                       + str(BOUNDS).encode() + SELECTOR.encode()).hexdigest()[:16]
    return os.path.join(LIB_DIR, f"lib_{key}.npz")


def build_library(s, seed: int, threads: int = 3) -> str:
    path = library_path(s, seed)
    if os.path.exists(path):
        return path
    rain, et = forcing(s)
    soils = sample(seed)
    with tempfile.TemporaryDirectory(prefix="hyd_") as tmp:
        def one(i):
            return run(soils[i], rain, et, os.path.join(tmp, str(i % 64), str(i)))

        with ThreadPoolExecutor(threads) as ex:
            theta = np.array(list(ex.map(one, range(len(soils)))))
    os.makedirs(LIB_DIR, exist_ok=True)
    np.savez_compressed(path, theta=theta, soils=np.array([[q[k] for k in BOUNDS] for q in soils]),
                        rain=rain, et=et)
    return path


if __name__ == "__main__":
    import time
    rng = np.random.default_rng(0)
    rain = np.where(rng.random(133) < 0.2, rng.random(133) * 2, 0)
    et = np.full(133, 0.25)
    mid = {k: (a + b) / 2 for k, (a, b) in BOUNDS.items()}
    with tempfile.TemporaryDirectory() as tmp:
        t = time.time()
        theta = run(mid, rain, et, tmp)
        print(f"{time.time() - t:.2f}s, theta10 min/mean/max {theta.min():.3f}/{theta.mean():.3f}/{theta.max():.3f}")
        dry = run(dict(mid, kc=0.2), rain, et, tmp)
        print(f"lower demand ends wetter: {dry[-1]:.3f} vs {theta[-1]:.3f}")
        with open(os.path.join(tmp, "BALANCE.OUT"), errors="ignore") as f:
            print([line.strip() for line in f if "WatBalR" in line][-1])
