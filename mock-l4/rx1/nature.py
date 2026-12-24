"""The only door from process code to the world: a drive on the road and runs on the proving ground.

Nothing here says which hidden conditions exist or when they were present, except the review of surprises
(`EncounterLog.reviewed`), which is what a reviewer would write after looking at the raw data.
"""
from __future__ import annotations

import numpy as np

from rx1 import kernels, twin, world as definitions
from rx1.audit import nature_params as _nature
from rx1.contracts import LINE, NFAC, NVAR, EncounterLog, Kernel, ProvingGround

__all__ = ["drive", "proving_ground"]

DRIVE_HOURS = 8.0
MAX_SAMPLE = 100_000
N_EXTREME = 2_000            # most dangerous residuals of variable 9; the same number of margin residuals is added
N_COMBO = 100                # encounters kept of every combination of listed factors: the first ones of the drive
RUN_NOISE = 0.03             # spread of ln(deceleration) and ln(latency) between proving-ground runs (ASSUMPTION)
BLOCK = 262_144              # encounters evaluated at a time
HB2 = "LS-05"                # LS-05 and LS-06 log the same HB-2 events
COUNT, ENCOUNTER, SAMPLE, REVIEW, TRACK = range(5)     # purposes of random streams


def _stream(seed: int, ls: str, purpose: int) -> np.random.Generator:
    return np.random.default_rng([seed, int(ls[3:]), purpose])


def _drive_hours(hours: float) -> np.ndarray:
    """Drives of 8 h; the last one is shorter if needed."""
    n = int(np.ceil(hours / DRIVE_HOURS - 1e-9))
    out = np.full(n, DRIVE_HOURS)
    out[-1] = hours - DRIVE_HOURS * (n - 1)
    return out


def _counts(ls: str, ls_def: dict, lam: float, shape: float, hours: np.ndarray, seed: int) -> np.ndarray:
    """Encounters per drive: Poisson(lam hours G), G ~ Gamma with mean 1. LS-10: HB-7 events, each with
    Poisson(vehicles_per_standstill) approaching vehicles."""
    rng = _stream(seed, HB2 if ls_def["hb"] == "HB-2" else ls, COUNT)
    g = np.ones(len(hours)) if np.isinf(shape) else rng.gamma(shape, 1.0 / shape, len(hours))
    per_event = ls_def["lam_plan"].get("vehicles_per_standstill")
    if per_event is None:
        return rng.poisson(lam * hours * g)
    return rng.poisson(per_event * rng.poisson(lam / per_event * hours * g))


def _log(release: str, ls: str, hours: np.ndarray, counts: np.ndarray, seed: int, side: float, power: float, world) -> EncounterLog:
    p, texts = _nature.nature_params(release, ls, world), _nature.review_texts(ls, world)
    hidden = list(p.hidden)
    n, drive_id = int(counts.sum()), np.repeat(np.arange(len(counts)), counts)
    seeds = _stream(seed, ls, ENCOUNTER)
    chosen = np.sort(_stream(seed, ls, SAMPLE).choice(n, min(n, MAX_SAMPLE), replace=False))
    n_hb = n_coll = 0
    combos, met = [], np.zeros(1 << NFAC, int)       # (rows, listed factors) and number kept per combination
    sample, cand = [], []          # tuples (rows, listed factors, recognised) and (rows, factors, danger of x9, margin residual)
    for start in range(0, max(n, 1), BLOCK):
        m = min(BLOCK, n - start)
        U, F, C = kernels.sample(p, m, int(seeds.integers(2**63)))
        o = kernels.eval_u(p, U, F, C)
        n_hb += int(o["hb"].sum())
        n_coll += int(o["coll"].sum())
        listed = F.copy()
        listed[:, hidden] = False
        r9, rg = twin.residuals(ls, o["x"], listed, o["g"])
        danger = side * r9

        def rows(i):
            return np.column_stack([o["x"][i], o["g"][i], o["hb"][i], o["coll"][i], drive_id[start + i]])

        code = listed @ (1 << np.arange(NFAC))
        for c in np.unique(code[met[code] < N_COMBO]):
            i = np.flatnonzero(code == c)[:N_COMBO - met[c]]
            met[c] += len(i)
            combos.append((rows(i), listed[i]))
        a, b = np.searchsorted(chosen, (start, start + m))
        i = chosen[a:b] - start
        sample.append((rows(i), listed[i], C[i] & listed[i]))
        # every row that can be among the extremes of the whole drive
        i = np.union1d(_largest(danger, N_EXTREME), _largest(-rg, 2 * N_EXTREME))
        cand.append((rows(i), F[i], danger[i], rg[i]))
    X, X_f, X_c = (np.concatenate(v) for v in zip(*sample))
    K, K_f = (np.concatenate(v) for v in zip(*combos)) if combos else (X[:0], X_f[:0])
    E, E_f, danger, rg = (np.concatenate(v) for v in zip(*cand))
    first = np.argsort(-danger, kind="stable")[:N_EXTREME]
    order = np.argsort(rg, kind="stable")
    pick = np.concatenate([first, order[~np.isin(order, first)][:N_EXTREME]])
    E, E_f = E[pick], E_f[pick]
    seen = _stream(seed, ls, REVIEW).random(len(E)) < power
    reviewed = tuple(_review(i, [p.factor_names[h] for h in hidden if E_f[i, h]] if seen[i] else [], texts) for i in range(len(E)))
    E_f[:, hidden] = False
    return EncounterLog(ls=ls, release=release, hours=float(hours.sum()), n=n, n_hb=n_hb, n_coll=n_coll, sample=X, sample_f=X_f,
                        extremes=E, extremes_f=E_f, per_drive=np.column_stack([hours, counts]).astype(float), reviewed=reviewed, sample_c=X_c,
                        combos=K, combos_f=K_f)


def _largest(v: np.ndarray, k: int) -> np.ndarray:
    return np.arange(len(v)) if len(v) <= k else np.argpartition(-v, k)[:k]


def _review(row: int, keys: list[str], texts: dict) -> dict:
    text = "; ".join(f"{texts[k]} [{k}]" for k in keys) or "nothing unlisted"
    return {"row": row, "unlisted": bool(keys), "description": text}


def drive(release: str, hours: float, seed: int, world=None) -> dict[str, EncounterLog]:
    """Drive `hours` in Musterstadt with `release` and log every encounter: {LS: EncounterLog}.

    Drives last 8 h and are the independent unit; per_drive holds hours and count of each. LS-05 and LS-06 have the same
    counts, because each HB-2 event is in both logs; x5 > 0 says whether that partner was there (drawn independently).
    `sample` is a simple random sample; `extremes` are the 2,000 most dangerous residuals of x9 (most dangerous first), then
    the 2,000 smallest residuals of g that are not among them. Both residuals are those of `twin.residuals`, which refers to
    the twin prior: fixed before the drive, and the process can compute them again from the rows.
    `combos` are the first 100 encounters of every combination of listed factors; they need no random number, so nothing else changes.
    `reviewed` is a lookup, one entry per row of `extremes`: what the review WOULD say about this case. A review sees an
    unlisted condition with probability 0.95 (cl09_strategy). The process may use only the rows beyond its frozen level.
    Rows of unlisted conditions are not marked anywhere else. The same seed gives the same random numbers for every release,
    so independent drives need different seeds."""
    if not (np.isfinite(hours) and hours > 0):
        raise ValueError("hours must be > 0")
    lam, blocks = _nature.nature_rates(release, world), definitions.load_ls()
    rule = definitions.read_yaml(definitions.WORKPRODUCTS / "cl09_strategy.yaml")["surprise_test"]
    length, out = _drive_hours(hours), {}
    for ls, d in blocks.items():
        side = 1.0 if ls in rule["dangerous_side"]["x9_large"] else -1.0
        counts = _counts(ls, d, lam[ls], _nature.cluster(ls, world), length, seed)
        out[ls] = _log(release, ls, length, counts, seed, side, rule["review_power"]["value"], world)
    return out


def proving_ground(release: str, cases: dict, seed: int, world=None) -> ProvingGround:
    """Staged runs: cases = {'ls': str [n], 'case': [n, NVAR], 'factors': bool [n, NFAC]}.

    case = variables before factor multipliers, as the test engineer commands them. Nature adds its own multipliers, its
    median of latency, deceleration and variable 9 relative to the twin prior, and 3 % run-to-run noise on the first two.
    Clip, caps and beta follow as in the kernel. A commanded factor counts as recognised if the release has a cap for it, so
    the twin of the same case is world.final_x(p, case, F, F & (p.p_cap > 0)).
    Unlisted conditions never occur here. That is a property of proving grounds, not of this function: only what somebody
    has thought of can be staged. So these runs cannot show that nothing is missing.
    Scenarios whose variables 6, 7 or 9 describe another driver, and unintended steering, are not staged. a_real and
    t_sys_real are variables 7 and 6 of the run; a variable that the kernel does not use is NaN."""
    ls, case = np.asarray(cases["ls"], str), np.asarray(cases["case"], float)
    F = np.asarray(cases["factors"], bool)
    n, blocks = len(ls), definitions.load_ls()
    if case.shape != (n, NVAR) or F.shape != (n, NFAC):
        raise ValueError("cases: need ls [n], case [n, 10], factors [n, 8]")
    a, t, g = np.full(n, np.nan), np.full(n, np.nan), np.empty(n)
    for name in sorted(set(ls)):
        p = _nature.nature_params(release, name, world)
        if p.kernel != Kernel.FALSE_START and not (blocks[name]["speed_policy"] and p.kernel in definitions.SPEED_IN_D):
            raise ValueError(f"{name} cannot be staged on the proving ground")
        i = np.flatnonzero(ls == name)
        listed = np.array([bool(f) and k not in p.hidden for k, f in enumerate(p.factor_names)])
        if F[i][:, ~listed].any():
            raise ValueError(f"{name}: a commanded factor is not on the list of {release}")
        used = [blocks[name]["variables"][v]["used"] for v in range(NVAR)]
        ratio = np.ones(NVAR)
        prior = twin.prior(name)["vars"]
        for v in (6, 7, LINE):
            ratio[v] = p.p1[v] / prior[v]["p1"] if used[v] else 1.0
        x = case[i] * ratio
        noise = np.exp(RUN_NOISE * _stream(seed, name, TRACK).standard_normal((len(i), 2)))
        x[:, 6:8] *= np.where(used[6:8], noise, 1.0)
        x = definitions.final_x(p, x, F[i], F[i] & (p.p_cap > 0))
        g[i] = kernels.eval_x(p, x)["g"]
        t[i], a[i] = (x[:, v] if used[v] else np.nan for v in (6, 7))
    return ProvingGround(ls=ls, case=case.copy(), factors=F.copy(), a_real=a, t_sys_real=t, g_real=g)
