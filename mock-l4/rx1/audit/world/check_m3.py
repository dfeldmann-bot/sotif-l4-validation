"""Metric M3: line integration (rx1.audit.truth) against brute force (kernels.run_mc), per scenario and release.

Run from mock-l4/:  tools/heavy.sh python3 -m rx1.audit.world.check_m3        (resumable: finished cells are kept in m3.json)

Rule, fixed before the first run:
  - Nature with its hidden factors, findings.yaml as it is. Releases that give a scenario the same block share one cell.
  - Batches of BATCH runs until at least 1,600 collisions AND a relative standard error of the fatal sum of at most 2.5 %, but
    at most 2e9 runs. The number of runs depends on the data; with at least 1,600 collisions the bias of that is below 0.1 %.
  - Pass: ratio within 0.9 to 1.1 and |z| <= 4 for collisions and for serious harm. Fatal harm and hazardous behaviour are
    reported and flagged in the same way; z uses the errors of both sides.
  - A cell with fewer than 1,600 collisions at the cap is repeated in the noisier world of `noisier`.
  - One scenario per kernel is repeated with the NumPy kernel (own draws, independent of the C code), in the noisier world so
    that 1,600 collisions need fewer runs.
"""
from __future__ import annotations

import json
import pathlib
import time
from dataclasses import replace

import numpy as np

from rx1 import kernels, kernels_ref, world as definitions
from rx1.audit import truth
from rx1.contracts import NFAC, NVAR, LSParams, VType

OUT = pathlib.Path(__file__).with_name("m3.json")
BATCH, CAP = 100_000_000, 2_000_000_000
COLLISIONS, FATAL_ERROR = 1_600, 0.025
NUMPY_SCENARIOS = ("LS-02", "LS-05", "LS-10", "LS-08", "LS-07")      # kernels 1 to 5
NUMPY_BATCH, NUMPY_CAP = 1_000_000, 200_000_000


def noisier(p: LSParams) -> LSParams:
    """The same block with all spreads times 1.4 (uniform ranges stay): same code path, more collisions."""
    wide = np.isin(p.vtype, (VType.NORMAL, VType.LOGNORMAL))
    return replace(p, p2=np.where(wide, 1.4 * p.p2, p.p2))


def numpy_batch(p: LSParams, n: int, rng: np.random.Generator) -> np.ndarray:
    """Sums over n encounters with the reference kernel: hb, coll, serious, fatal, serious^2, fatal^2."""
    F = np.zeros((n, NFAC), bool)
    for f in range(NFAC):
        q = np.where(F[:, p.parent[f]], p.p_on[f], p.p_off[f]) if p.parent[f] >= 0 else p.p_on[f]
        F[:, f] = rng.random(n) < q
    o = kernels_ref.eval_u(p, rng.standard_normal((n, NVAR)), F, F & (rng.random((n, NFAC)) < p.p_cap))
    s, f = o["p_serious"], o["p_fatal"]
    return np.array([o["hb"].sum(), o["coll"].sum(), s.sum(), f.sum(), (s * s).sum(), (f * f).sum()], float)


def c_batch(p: LSParams, n: int, seed: int) -> np.ndarray:
    r = kernels.run_mc(p, n, seed)
    return np.array([r.n_hb, r.n_coll, r.sum_serious, r.sum_fatal, r.sum_serious2, r.sum_fatal2], float)


def cell(p: LSParams, engine: str, seed: int) -> dict:
    """Brute force until the rule is met, then the comparison with the line integration."""
    batch, cap = (BATCH, CAP) if engine == "C" else (NUMPY_BATCH, NUMPY_CAP)
    start, n, total, k, rng = time.time(), 0, np.zeros(6), 0, np.random.default_rng([seed, 3])
    while n < cap and (total[1] < COLLISIONS or np.sqrt(total[5]) > FATAL_ERROR * total[3]):
        total += c_batch(p, batch, 1_000_003 * seed + k) if engine == "C" else numpy_batch(p, batch, rng)
        n, k = n + batch, k + 1
    e = truth._cached(p, None, 0)
    mean = total[:4] / n
    second = np.r_[mean[:2], total[4:] / n]                     # of a flag, the square is the flag itself
    se = np.sqrt(np.maximum(second - mean**2, 0) / n)
    out = {"engine": engine, "runs": n, "collisions": int(total[1]), "seconds": round(time.time() - start)}
    for i, name in enumerate(truth.OUTPUTS):
        q, sq = e[f"q_{name}"], e[f"se_{name}"]
        err = float(np.hypot(se[i], sq))
        if name == "hb" and p.hb_event:                         # q = 1 by definition; the C sum has no error
            err = max(err, 1e-9)
        out[name] = {"truth": q, "truth_rse": sq / q, "brute": float(mean[i]), "brute_rse": float(se[i] / mean[i]),
                     "ratio": float(mean[i] / q), "z": float((mean[i] - q) / err)}
        out[name]["ok"] = abs(out[name]["ratio"] - 1) <= 0.1 and abs(out[name]["z"]) <= 4
    out["enough"] = out["collisions"] >= COLLISIONS
    out["pass"] = out["coll"]["ok"] and out["serious"]["ok"] and out["enough"]
    return out


def main() -> None:
    done = json.loads(OUT.read_text()) if OUT.exists() else {"cells": {}}
    cells = done["cells"]

    def save() -> None:
        OUT.write_text(json.dumps({"note": "CONFIDENTIAL: contains the true risk of the fictional RX-1", "inputs": truth.input_hashes(),
                                   "use": use, "cells": cells}, indent=1))

    def run(p: LSParams, engine: str, seed: int) -> str:
        key = f"{p.ls}:{truth.digest(p)[:16]}:{engine}"
        if key not in cells:
            cells[key] = cell(p, engine, seed)
            save()
            print(key, "pass" if cells[key]["pass"] else "NOT PASSED", cells[key]["runs"], cells[key]["seconds"], flush=True)
        return key

    use: dict = {}
    scenarios = list(definitions.load_ls())
    for ls in NUMPY_SCENARIOS:
        use[f"{ls} R1.1 noisier world, NumPy kernel"] = run(noisier(truth.block("R1.1", ls)), "NumPy", 100 + int(ls[3:]))
    for release in definitions.RELEASES:
        for ls in scenarios:
            p, seed = truth.block(release, ls), 10 * int(ls[3:]) + definitions.RELEASES.index(release)
            use[f"{ls} {release}"] = key = run(p, "C", seed)
            if not cells[key]["enough"]:
                use[f"{ls} {release} noisier world"] = run(noisier(p), "C", 500 + seed)
    save()
    print("all cells done:", "PASS" if all(cells[k]["pass"] for name, k in use.items()
          if cells[k]["enough"] or "noisier" in name) else "NOT PASSED")


if __name__ == "__main__":
    main()
