"""HYDRUS-1D with hourly weather: the same column and soils as hydrus.py, for
the peak wetting test.

    python hydrus_hourly.py      builds (or resumes) the library; WORKERS=2

Results are saved every CHUNK soils, so a stopped run loses at most one chunk.
theta[i, k] is the water content at 10 cm at the end of the hour that starts at
rain_h.index[k]; NaN everywhere if a run failed.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

import hydrus as H

SEED, CHUNK = 0, 100
TEMPLATE = (H.SELECTOR.replace("0.25 1.3 0.7 3 7 {days}", "0.041667 1.3 0.7 3 7 {mpl}")
            .replace("tInit tMax\n0 {days}", "tInit tMax\n0 {tmax}"))
assert "{days}" not in TEMPLATE


def forcing(ctx_data) -> tuple[np.ndarray, np.ndarray]:
    """Hourly rain and ET0 in cm."""
    rain = ctx_data["rain_h"]
    et = ctx_data["et_h"].reindex(rain.index).fillna(0.0).clip(lower=0.0)
    return rain.fillna(0.0).to_numpy() / 10, et.to_numpy() / 10


def run(soil: dict, rain_cm: np.ndarray, et_cm: np.ndarray, workdir: str) -> np.ndarray:
    n = len(rain_cm)
    stamps = [f"{(k + 1) / 24:.6f}" for k in range(n)]
    out = np.full(n, np.nan, np.float32)
    selector = TEMPLATE.format(theta_r=soil["theta_r"], theta_s=soil["theta_s"], alpha=10 ** soil["log_alpha"],
                               n=soil["n"], Ks=10 ** soil["log_Ks"], mpl=n, tmax=stamps[-1],
                               times=" ".join(stamps))
    # rates in cm/day over one-hour intervals
    atmosphere = H._atmosphere(rain_cm * 24, soil["kc"] * et_cm * 24, soil["soil_evap"]).split("\n")
    first = next(i for i, line in enumerate(atmosphere) if line.startswith(" tAtm")) + 1
    for k in range(n):
        atmosphere[first + k] = stamps[k] + " " + atmosphere[first + k].split(" ", 1)[1]
    obs_path = os.path.join(workdir, "OBS_NODE.OUT")
    if os.path.exists(obs_path):
        os.remove(obs_path)
    for name, text in (("SELECTOR.IN", selector), ("PROFILE.DAT", H._profile()),
                       ("ATMOSPH.IN", "\n".join(atmosphere))):
        with open(os.path.join(workdir, name), "w") as f:
            f.write(text)
    try:
        subprocess.run([H.EXE, workdir, "-1"], capture_output=True, timeout=90, cwd=workdir)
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
                    values[round(float(p[0]) * 24)] = float(p[2])
                except ValueError:
                    pass
    if all(k + 1 in values for k in range(n)):
        out[:] = [values[k + 1] for k in range(n)]
    return out


def key(rain: np.ndarray, et: np.ndarray) -> str:
    blob = np.concatenate([rain, et]).round(6).tobytes() + f"{SEED}|{H.LIBRARY_SIZE}|{H.BOUNDS}|{TEMPLATE}".encode()
    return hashlib.sha1(blob).hexdigest()[:16]


def library(ctx_data, workers: int = 2, build: bool = True) -> tuple[np.ndarray, np.ndarray]:
    """(theta (soils, hours), soils (soils, 7))."""
    rain, et = forcing(ctx_data)
    folder = os.path.join(H.LIB_DIR, f"hourly_{key(rain, et)}")
    os.makedirs(folder, exist_ok=True)
    soils = H.sample(SEED)
    local = threading.local()
    with tempfile.TemporaryDirectory(prefix="hydh_") as tmp:
        def one(i):
            if not hasattr(local, "dir"):  # one folder per worker, overwritten each run
                local.dir = tempfile.mkdtemp(dir=tmp)
            return run(soils[i], rain, et, local.dir)

        with ThreadPoolExecutor(workers) as ex:
            for a in range(0, len(soils), CHUNK):
                path = os.path.join(folder, f"part_{a:04d}.npy")
                if os.path.exists(path):
                    continue
                if not build:
                    raise RuntimeError("hourly HYDRUS library is not complete: run hydrus_hourly.py")
                t = time.time()
                theta = np.array(list(ex.map(one, range(a, min(a + CHUNK, len(soils))))))
                with open(path + ".tmp", "wb") as f:
                    np.save(f, theta)
                os.replace(path + ".tmp", path)
                failed = int(np.isnan(theta).any(1).sum())
                print(f"  soils {a}-{a + len(theta) - 1}: {time.time() - t:.0f}s, {failed} failed", flush=True)
    theta = np.concatenate([np.load(os.path.join(folder, f"part_{a:04d}.npy"))
                            for a in range(0, len(soils), CHUNK)])
    return theta, np.array([[q[k] for k in H.BOUNDS] for q in soils])


if __name__ == "__main__":
    import models as M
    import weather as W
    from run_a import load_dataset

    data = load_dataset()
    ctx = M.Context(data, W.load_all(data)["zajezova"])
    theta, _ = library(ctx.data, workers=int(os.environ.get("WORKERS", "2")))
    print(f"library complete: {theta.shape}, {int(np.isnan(theta).any(1).sum())} failed runs")
