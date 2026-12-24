"""Clause 11 (and the exposure of Clause 9): rates from the drive, random simulation, surprise test with review, discovery log.

exposure            rate of every scenario with its bound; the drive is the independent unit
random_simulation   q^U = scaled Clopper-Pearson bound on thinned counts x parameter factor of the deciding tail family
surprise            both residuals against the frozen twin, review look-up, power from seeded anomalies, U_s
Rates per hour, SI units.
"""
from __future__ import annotations

import hashlib
import re

import numpy as np

from rx1 import kernels, twin, world
from rx1.contracts import GROUPS, LINE, LOG_COLUMNS, NVAR, TIERS, EncounterLog, MCResult, VType
from rx1.process import credibility, strategy
from rx1.process.credibility import TOP, Estimates, QBound
from rx1.stats.bounds import CLUSTER_MIN, clustered_rate_upper, poisson_upper, thinned_upper
from rx1.stats.unknown import surprise_power_lower, unlisted_risk_upper

G, DRIVE = LOG_COLUMNS.index("g"), LOG_COLUMNS.index("drive")
MIN_FACTOR_ROWS = 100        # VT-18
FACTOR_KEY = re.compile(r"\[([^\]]+)\]")


# ---- exposure ------------------------------------------------------------------------------------------------------------------

def rate_upper(counts: np.ndarray, hours: np.ndarray, conf: float) -> tuple[float, str]:
    """Upper bound on a rate from the counts per drive, and the method that gave it."""
    if np.count_nonzero(counts) >= CLUSTER_MIN:
        return clustered_rate_upper(counts, hours, conf), "clustered (drive = unit)"
    return float(poisson_upper(int(counts.sum()), hours.sum(), conf)), "Poisson (fewer than 10 drives with events; clusters excluded by argument)"


def exposure(logs: dict[str, EncounterLog], plan: dict) -> dict:
    """Rates with bounds at the error share of the criterion that uses them. LS-05 and LS-06 share the events of HB-2: one rate, one
    count. The rate of LS-10 is counted directly as approaching vehicles per hour, so its product needs one bound only.

    Listed factors, with the conditions found by earlier drives, are counted for VT-18; shares of night and wet road are compared with
    the trip plan (R-12). The log keeps the first 100 encounters of every combination of factors, so a number below 100 is exact; above
    it is the share in the sample x encounters."""
    out, findings = {"scenarios": {}, "hours": plan["hours"]}, plan["conditions"]["findings"]
    for ls, log in logs.items():
        s, per = plan["scenarios"][ls], log.per_drive
        conf = 1 - plan["errors"]["groups"][s["group"]]["per_bound"]
        upper, method = rate_upper(per[:, 1], per[:, 0], conf)
        mean = per[:, 1].sum() / per[:, 0].sum()
        spread = np.mean((per[:, 1] - mean * per[:, 0]) ** 2) / max(mean * per[:, 0].mean(), 1e-300)
        names = {i: f["name"] for i, f in world.load_ls()[ls]["factors"].items() if f["name"] != world.RESERVED}
        names |= {f["index"]: f"finding {f['key']}" for f in findings if ls in f["ls"]}
        kept = log.combos_f.sum(axis=0)
        factors = {name: int(kept[i]) if kept[i] < MIN_FACTOR_ROWS else max(round(float(log.sample_f[:, i].mean()) * log.n), int(kept[i])) for i, name in names.items()}
        out["scenarios"][ls] = {
            "count": log.n, "count_hb": log.n_hb, "hours": float(per[:, 0].sum()), "drives": len(per), "drives_with_events": int(np.count_nonzero(per[:, 1])),
            "rate": float(mean), "rate_upper": upper, "confidence": conf, "method": method, "variance_over_poisson": float(spread),
            "planned_rate": s["lam_plan"], "sum_of_drives_equals_count": bool(per[:, 1].sum() == log.n),
            "encounters_per_factor": factors, "factors_below_minimum": {k: v for k, v in factors.items() if v < MIN_FACTOR_ROWS}}
    out["routes"] = routes(logs, plan)
    out["one_rate_for"] = {"HB-2": ["LS-05", "LS-06"], "counts_equal": bool(np.array_equal(logs["LS-05"].per_drive, logs["LS-06"].per_drive))}
    out["encounters_without_scenario"] = "stipulated, not observable in the mock: the log holds only encounters of the rule (AS-05)"
    return out


def routes(logs: dict[str, EncounterLog], plan: dict) -> dict:
    """Do the routes of the drive represent the trip plan (DF-02)? Shares of night and wet road per scenario; outside if they differ by more
    than the frozen relative limit beyond the sampling error."""
    rule, out, off = plan["routes"], {}, []
    for i, name in rule["factors"].items():
        for ls, log in logs.items():
            planned, share, n = twin.prior(ls)["factors"][int(i)]["p_on"], float(log.sample_f[:, int(i)].mean()), len(log.sample_f)
            error = float(np.sqrt(planned * (1 - planned) / n))
            ok = bool(abs(share - planned) <= rule["relative_limit"] * planned + rule["sampling_errors"] * error)
            out.setdefault(name, {})[ls] = {"share": share, "trip_plan": planned, "standard_error": error, "inside": ok}
            off += [] if ok else [f"{name} in {ls}: {share:.2f} of the encounters, trip plan {planned:.2f}"]
    return {"shares": out, "outside": off, "district": "not in the log", "hour": "not in the log"}


# ---- random simulation -------------------------------------------------------------------------------------------------------------

def batch_seed(plan: dict, ls: str, family: int, batch: int) -> int:
    return plan["seeds"]["random"] + 1_000 * int(ls[3:]) + 100 * family + batch


def simulate(e: Estimates, family: str, plan: dict, batches=None, threads: int = 2) -> list[MCResult]:
    """Random simulation of one scenario with the frozen seeds, in batches; every batch can be repeated alone."""
    s, setup = plan["scenarios"][e.ls], plan["random"]
    index = plan["tail"]["families"].index(family)
    return [kernels.run_mc(e.block(family), s["runs"] // setup["batches"], batch_seed(plan, e.ls, index, b), threads)
            for b in (range(setup["batches"]) if batches is None else batches)]


def random_simulation(est: dict[str, Estimates], pools: dict, integrals: dict, bounds: dict, plan: dict, mode: str) -> dict:
    """q and q^U of every scenario and tier.

    mode "full": the frozen number of runs of the deciding tail family (bound) and of the family with the smallest AIC (point estimate). The
    result is compared with the line integration, which gave the parameter factors. mode "replicate": the thinned count is drawn from
    Binomial(n, q / b) with q from line integration, which is its exact distribution (R-03 no. 4); the point estimate is that q.
    For scenarios with caps `factor_full_dependence` says how much larger q would be if RX-1 missed a wet road or an occluder exactly in
    the encounters with the worst detection (DF-05)."""
    out, rng, rule = {}, np.random.default_rng(plan["seeds"]["count"]), plan["rows_against_simulation"]
    for ls, e in est.items():
        s, n = plan["scenarios"][ls], plan["scenarios"][ls]["runs"]
        block = e.block()
        dependent = credibility.integrate(pools[ls], e, e.best, dependent=True) if (block.cap_f < block.hi[0]).any() else None
        conf = 1 - plan["errors"]["groups"][s["group"]]["per_bound"]
        families = {e.best} | {bounds[ls][t].deciding for t in TIERS}
        runs, tiers, compare = {f: simulate(e, f, plan) for f in sorted(families)} if mode == "full" else {}, {}, {}
        for f, r in runs.items():
            for tier in TIERS:
                q, se = integrals[ls][f].q[f"p_{tier}"], integrals[ls][f].se[f"p_{tier}"]
                mean, square = (sum(getattr(x, f"sum_{tier}{v}") for x in r) / n for v in ("", "2"))
                z, ratio = (q - mean) / max(float(np.hypot(np.sqrt(max(square - mean**2, 0.0) / n), se)), 1e-300), q / mean if mean > 0 else float("inf")
                compare[f"{f}, {tier}"] = {"rows": q, "rows_se": se, "simulation": mean, "ratio": ratio, "z": z,
                                           "agree": bool((abs(z) <= rule["sigmas"] or abs(ratio - 1) <= rule["relative"]) and se <= rule["claimed_error"] * q)}
        for tier in TIERS:
            b: QBound = bounds[ls][tier]
            q = integrals[ls][b.deciding].q[f"p_{tier}"]
            if mode == "full":
                k, scale = sum(getattr(x, f"k_{tier}") for x in runs[b.deciding]), getattr(runs[b.deciding][0], f"b_{tier}")
                point = compare[f"{b.best}, {tier}"]["simulation"]
            else:
                scale = kernels.injury_sup(e.block(b.deciding))[TIERS.index(tier)]
                k, point = int(rng.binomial(n, min(q / scale, 1.0))), b.q[b.best]
            mc = float(thinned_upper(k, n, scale, conf))
            tiers[tier] = {"q": point, "q_upper": mc * b.factor[b.deciding], "runs": n, "count": k, "scale": scale, "bound_of_simulation": mc,
                           "parameter_factor": b.factor[b.deciding], "parts": b.parts, "tail_factor": b.envelope, "best_family": b.best, "deciding_family": b.deciding,
                           "q_by_family_rows": b.q, "factor_by_family": b.factor, "exact_bounds": b.exact,
                           "factor_full_dependence": dependent.q[f"p_{tier}"] / integrals[ls][e.best].q[f"p_{tier}"] if dependent else 1.0}
        out[ls] = {"tiers": tiers, "confidence": conf, "point_estimate_from": "simulation" if mode == "full" else "line integration"}
        if mode == "full":
            r = runs[e.best]
            out[ls] |= {"p_hb": sum(x.n_hb for x in r) / n, "p_collision": sum(x.n_coll for x in r) / n, "rows_against_simulation": compare,
                        "batches": {f: [[x.n, x.n_hb, x.n_coll, x.k_serious, x.k_fatal] for x in v] for f, v in runs.items()}}
    return out


# ---- surprise test --------------------------------------------------------------------------------------------------------------------

def _found_by_test(ls: str, X, F, g, plan: dict, log: EncounterLog) -> tuple[np.ndarray, np.ndarray]:
    """(beyond the frozen level in one of the residuals, residuals [n, 2]). An encounter that would not be among the stored extremes of
    this drive is not found, whatever its residual."""
    level = plan["surprise"]["levels"][ls]
    r = np.column_stack(twin.residuals(ls, X, F, g))
    hit = np.zeros(len(r), bool)
    for c, key, stored in ((0, "x9", slice(0, TOP)), (1, "g", slice(TOP, None))):
        edge = np.inf
        if log.n > len(log.extremes):
            edge = twin.residuals(ls, log.extremes[stored, :NVAR], log.extremes_f[stored], log.extremes[stored, G])[c].max()
        hit |= r[:, c] <= min(level[key], edge)
    return hit, r


def seeded(log: EncounterLog, ls: str, plan: dict, kind: str) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Seeded anomalies of one kind: (X, F, g, loss of margin). They are copies of random encounters of the drive and go to test and
    review only, never into an estimation.

    'shorter detection distance': 15 to 30 % of what the twin expects. 'longer braking distance': friction is lowered, then latency
    raised, until the margin has lost as much as with the shorter distance (or the limits of both are reached). Encounters in which the
    condition takes less than 1 m of margin are not used (R-10)."""
    setup, kinds = plan["surprise"], plan["surprise"]["kinds"]
    n, p = setup["seeds_per_cell"], twin.params(plan["release"], ls, strategy.planning_estimates(ls, plan["conditions"]["findings"]))
    rng = np.random.default_rng([plan["seeds"]["anomalies"], int(ls[3:]), kinds.index(kind)])
    i = rng.choice(len(log.sample), min(20 * n, len(log.sample)), replace=False)
    X, F, g = log.sample[i, :NVAR].copy(), log.sample_f[i], log.sample[i, G]
    margin = lambda **change: kernels.eval_x(p, np.column_stack([change.get(f"x{v}", X[:, v]) for v in range(NVAR)]))["g"]
    r9 = twin.residuals(ls, X, F, g)[0]
    size = rng.uniform(*setup["size"], len(i))
    short = np.clip(X[:, LINE] * np.exp(-r9 * p.p2[LINE]) * size, p.lo[LINE], p.hi[LINE])     # x9 / exp(r9 p2) = expected distance
    loss = g - margin(x9=short)
    if kind == kinds[0]:
        X[:, LINE] = short
    else:
        good, bad = X[:, 7].copy(), np.full(len(i), p.lo[7])
        for _ in range(30):
            mid = (good + bad) / 2
            enough = g - margin(x7=mid) >= loss
            good, bad = np.where(enough, good, mid), np.where(enough, mid, bad)
        a, fast, slow = bad.copy(), X[:, 6].copy(), np.full(len(i), p.hi[6])
        for _ in range(30):
            mid = (fast + slow) / 2
            enough = g - margin(x7=a, x6=mid) >= loss
            fast, slow = np.where(enough, fast, mid), np.where(enough, mid, slow)
        X[:, 7], X[:, 6] = a, np.where(g - margin(x7=a) >= loss, X[:, 6], slow)
    new = margin()
    use = np.flatnonzero(g - new >= setup["margin_loss_at_least_m"])[:n]
    return X[use], F[use], new[use], (g - new)[use]


def log_hash(logs: dict[str, EncounterLog]) -> str:
    """SHA-256 over all numbers in the logs."""
    h = hashlib.sha256()
    for ls in sorted(logs):
        for a in (logs[ls].sample, logs[ls].sample_f, logs[ls].sample_c, logs[ls].extremes, logs[ls].extremes_f, logs[ls].per_drive, logs[ls].combos, logs[ls].combos_f):
            h.update(np.ascontiguousarray(a).tobytes())
        h.update(f"{ls} {logs[ls].n} {logs[ls].n_hb}".encode())
    return h.hexdigest()


def surprise(logs: dict[str, EncounterLog], plan: dict) -> dict:
    """Reviewed surprises, rate of unlisted conditions, power and U_s = lam_unl^U h_s / power^L for every criterion.

    'Unlisted' refers to the list that was frozen before this drive. Only rows beyond the level are looked up in the review."""
    setup, shares = plan["surprise"], plan["errors"]["groups"]
    per_ls, finds, drives = {}, {}, []
    for ls in setup["scope"]:
        log = logs[ls]
        X, F = log.extremes, log.extremes_f
        beyond, r = _found_by_test(ls, X[:, :NVAR], F, X[:, G], plan, log)
        level, complete = setup["levels"][ls], True
        if log.n > len(X):
            complete = bool(r[:TOP, 0].max() > level["x9"] and r[TOP:, 1].max() > level["g"])
        rows, unlisted = np.flatnonzero(beyond), 0
        for i in rows:
            review = log.reviewed[i]
            if review["unlisted"]:
                unlisted += 1
                drives.append(int(X[i, DRIVE]))
                for key in FACTOR_KEY.findall(review["description"]):
                    d = finds.setdefault((key, ls), {"key": key, "ls": ls, "count": 0, "first_hour": np.inf, "rows": [], "description": review["description"]})
                    d["count"] += 1
                    d["first_hour"] = min(d["first_hour"], float(X[i, DRIVE]) * log.per_drive[0, 0])
                    d["rows"].append(int(i))
        per_ls[ls] = {"surprises": len(rows), "by_x9": int((r[rows, 0] <= level["x9"]).sum()), "by_g": int((r[rows, 1] <= level["g"]).sum()),
                      "reviewed": len(rows), "unlisted": unlisted, "expected_false": 2 * setup["capacity"], "level": level, "list_reaches_level": complete}
    power, chance = {}, np.random.default_rng(plan["seeds"]["review"])
    for g, cells in setup["cells"].items():
        for ls, kind in cells:
            X, F, m, loss = seeded(logs[ls], ls, plan, kind)
            hit = _found_by_test(ls, X, F, m, plan, logs[ls])[0]
            found = int((hit & (chance.random(len(X)) < setup["review_power"])).sum())
            lower = float(surprise_power_lower(found, len(X), 1 - shares[g]["per_power_cell"])) if len(X) else 0.0
            power[f"{ls}, {kind}"] = {"group": g, "seeds": len(X), "beyond_level": int(hit.sum()), "found": found, "share": found / max(len(X), 1), "lower": lower,
                                      "median_loss_of_margin_m": float(np.median(loss)) if len(X) else 0.0}
    hours = logs[setup["scope"][0]].per_drive[:, 0]
    k, counts = len(drives), np.bincount(np.array(drives, int), minlength=len(hours)) if drives else np.zeros(len(hours))
    blind, terms = blind_harm(plan), {}
    for g in GROUPS:
        cells = [v for v in power.values() if v["group"] == g]
        low, share = min(v["lower"] for v in cells), min(v["share"] for v in cells)
        lam, method = rate_upper(counts, hours, 1 - shares[g]["per_bound"])
        for tier in TIERS:
            h, limit = setup["harm_cap"][g][tier], next(c["limit"] for c in plan["criteria"].values() if (c["group"], c["tier"]) == (g, tier))
            needed = unlisted_risk_upper(0, hours.sum(), h, 1.0, 1 - shares[g]["per_bound"]) / (plan["reserve"]["unlisted"] * limit)
            terms[f"{g}, {tier}"] = {
                "rate_upper": lam, "method": method, "power_lower": low, "harm_cap": h, "U": lam * h / low if low > 0 else float("inf"),
                "U_point": k / hours.sum() * h / share if share > 0 else float("inf"), "power_needed_without_finds": needed,
                "harm_blind_detection": blind[g][tier], "U_blind_detection": lam * blind[g][tier] / low if low > 0 else float("inf"),
                "U_blind_detection_in_A": lam * blind[g][tier] / low / limit if low > 0 else float("inf")}
    return {"scenarios": per_ls, "power": power, "unlisted_encounters": k, "drives_with_unlisted": int(np.count_nonzero(counts)), "hours": float(hours.sum()),
            "terms": terms, "findings": sorted(({k_: v for k_, v in d.items()} for d in finds.values()), key=lambda d: d["first_hour"]),
            "every_surprise_reviewed": all(v["list_reaches_level"] for v in per_ls.values())}


def blind_harm(plan: dict) -> dict:
    """Harm per encounter if the detector fails completely (variable 9 at its lower limit), largest scenario of each group."""
    out = {g: dict.fromkeys(TIERS, 0.0) for g in GROUPS}
    for ls in plan["surprise"]["scope"]:
        p = strategy.planning_block(plan["release"], ls, plan["conditions"]["findings"], 0.0)
        X = kernels.eval_u(p, *kernels.sample(p, 100_000, 70_000 + int(ls[3:])))["x"]
        X[:, LINE] = p.lo[LINE]
        o = kernels.eval_x(p, X)
        for tier in TIERS:
            out[p.harm_group][tier] = max(out[p.harm_group][tier], float(o[f"p_{tier}"].mean()))
    return out


def size_of(find: dict, log: EncounterLog, e: Estimates) -> dict:
    """Planning numbers of a condition found in this drive (cl08 template, line 'size'): frequency per encounter, multipliers, parent.

    Compared with the twin as estimated from the same drive. A multiplier is kept for variable 9 and for every other variable that
    moves by more than four standard errors; the parent is a listed factor that was present every time although it is not common."""
    i, p, defined = np.array(find["rows"]), e.block(), world.load_ls()[find["ls"]]["factors"]
    X, F = log.extremes[i, :NVAR], log.extremes_f[i]
    centre = p.p1 * np.exp(F.astype(float) @ np.log(p.mult))
    mult = {LINE: float(np.exp(np.median(np.log(X[:, LINE] / centre[:, LINE]) - p.beta * np.log(X[:, 0] / 10.0))))}
    for v in np.flatnonzero(np.isin(p.vtype, (VType.NORMAL, VType.LOGNORMAL))):
        ratio, spread = np.log(np.maximum(X[:, v] / np.maximum(centre[:, v], 1e-9), 1e-9)), p.p2[v] if p.vtype[v] == VType.LOGNORMAL else p.p2[v] / abs(p.p1[v])
        if v not in (0, LINE) and len(i) >= 5 and abs(ratio.mean()) > 4 * spread / np.sqrt(len(i)):
            mult[int(v)] = float(np.exp(ratio.mean()))
    n, share = len(i) / log.n, log.sample_f.mean(axis=0)
    always = [f for f, d in defined.items() if share[f] > 0 and d.get("parent") is None and F[:, f].all() and share[f] ** len(i) < 1e-3]
    if not always:
        return {"p_on": n, "p_off": n, "parent": None, "mult": mult, "count": len(i)}
    parent = int(min(always, key=lambda f: share[f]))
    return {"p_on": float(n / share[parent]), "p_off": 0.0, "parent": parent, "mult": mult, "count": len(i)}
