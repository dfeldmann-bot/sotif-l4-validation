"""Operating characteristic of the risk outcome: metrics M5, M6 and M13 (SPEC 2). For the audit only: it knows the true risk.

One programme is repeated in two ways.
  full         the process itself (rx1.process.run, mode `replicate`), 20 to 26 s each: the reference
  accelerated  a programme is put together from parts that are independent of each other in the process
     1. Unit replicates. The scenarios fall into units (UNITS) whose drives have their own random streams. For one unit the real code of the
        process works on a real drive: estimation, paired runs, three tail families, parameter factors, goodness of fit, TEST-101, power of the
        surprise test. The rows of the line integration are the same in every replicate (common random numbers).
     2. Response surface. ln q and ln(parameter factor) per scenario, tail family and tier are drawn from a smoothed bootstrap of the unit
        replicates: replicate j at random, its deviation from the mean shrunk, plus normal noise with the same covariance (_smooth).
        What is discrete (family with the smallest AIC, failed checks, lower bounds of the power) comes along with j. The factor falls with the
        number of encounters: ln factor = a + b / sqrt(encounters), b per scenario from replicates at three exposures (exposure_slopes).
     3. Everything else is computed as in the process: number of encounters (sum of Gamma-Poisson drives), its bound, thinned count and
        Clopper-Pearson bound, encounters per listed factor (VT-18), finds of unlisted conditions, U, conditions (1) and (2), outcome.
  `validation` in the evidence file compares both on the same systems. The term with b and the exact count for VT-18 were added after the first
  comparison with 244 full programmes had shown totals 2 to 4 % too high in denser systems, and three accepts too many in the random worlds.

Reading of the metrics, fixed before the first run
  M5a  one criterion at r x A, hidden conditions included and of the claimed size (`truth.scale_to`), 5,000 programmes per ratio in every group of
       systems; missed if the 95 % upper limit of the share of `accept` exceeds 5 % at any ratio in any group. M5b: hidden conditions of any size.
  M6   decided by the lowest share over systems inside the domain of the metric: (a) the known risk of one harm group of RX-1 scaled until its largest
       ratio (risk / A, or risk of a scenario / limit of condition (2)) is 0.3, unlisted conditions at the rate of H3; (b) the same in the random
       worlds; (c) R1.2 of RX-1 as it is, with H1 and H2 listed. (c) stood beside the decision at first. It was moved into it after the first three
       programmes of R1.2 were `conditional`, because R1.2 is inside the domain; this can only make the metric harder.
  M13  a cell (scenario, release, tier) is covered if the envelope of the verdict, the largest q x parameter factor over the three families, is
       at least the true q of the listed conditions; the metric is the mean share of covered cells. The envelope without parameter factor beside it.
  A rejection is `risk` if a point estimate violates (1) or (2), else it is named after the check that failed.

    python3 -m rx1.audit.oc --stage units|worlds|full|rows|diagnosis|review|summary|all --procs 2 --work DIR       (resumable; DIR keeps the raw replicates)
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import functools
import json
import math
import multiprocessing
import os
import pathlib
import pickle
import re
import sys
import time

import numpy as np
from scipy.stats import beta as beta_distribution, poisson

from rx1 import nature, twin, world as definitions
from rx1.audit import nature_params, truth
from rx1.contracts import GROUPS, TIERS
from rx1.process import credibility, known, run, strategy, unknown
from rx1.stats.bounds import _hall_ratio_upper, clopper_pearson_lower, clopper_pearson_upper, poisson_upper

EVIDENCE = definitions.WORKPRODUCTS.parent / "evidence" / "audit"
WORK = pathlib.Path("/tmp/rx1-audit")
UNITS = {"crossing": ("LS-01", "LS-02"), "turn_queue": ("LS-03", "LS-04", "LS-09"), "braking": ("LS-05", "LS-06"), "false_start": ("LS-07",),
         "steering": ("LS-08",), "standstill": ("LS-10",)}
STAGED = ("crossing", "turn_queue")          # units whose scenarios are on the proving ground and in the surprise test
FAMILIES = ("normal", "t", "gpd")
ATTEMPT = {"R1.0": 1, "R1.1": 2, "R1.2": 3}
RATIOS = (0.1, 0.2, 0.3, 0.5, 0.9, 1.0, 1.1, 1.2, 1.5, 2.0, 3.0, 5.0)
M5_RATIOS = (1.0, 1.2, 2.0, 5.0)
PROGRAMMES = 5_000                           # accelerated programmes per point
SMOOTH = 0.5                                 # share of the standard deviation that is noise in the smoothed bootstrap
SEED = 5_000_000                             # programme seeds of this module start here; the official seed is 1
M6_RATIO, M6_UNLISTED = 0.3, 1e-7
T_DRIVE = float(strategy.HOURS)
FEW, THIN = "fewer than 100 encounters of a listed factor (VT-18)", "thin combinations of factors above 10 % of q, a found condition below 100 encounters, or routes (TEST-101, VT-18, DF-02)"


# ---- systems -----------------------------------------------------------------------------------------------------------------------------

def rx1_world(hidden=("glare_on_wet_road", "bulky_object", "worksite_crossing")) -> dict:
    """The frozen world, with the named hidden conditions only."""
    w = nature_params.load_world(None)
    for d in w["ls"].values():
        d["hidden"] = {i: h for i, h in d["hidden"].items() if h["key"] in hidden}
    return w


def scaled(world: dict, factor: dict[str, float]) -> dict:
    """The world with the rate of each named scenario multiplied by a factor (LS-05 and LS-06 need the same one)."""
    old = {ls: world["ls"][ls]["set"].get("lam", definitions.read_yaml(definitions.PARAMS / "twin_prior.yaml")["ls"][ls]["lam"]) for ls in factor}
    return definitions.merge(world, {"ls": {ls: {"set": {"lam": {k: v * c for k, v in old[ls].items()} if isinstance(old[ls], dict) else old[ls] * c}}
                                            for ls, c in factor.items()}})


@functools.lru_cache(maxsize=1)
def budget() -> dict:
    """Limits of the verdict: criteria {AC: {group, tier, limit}}, limit of condition (2) and harm group per scenario; vehicles per standstill (LS-10)."""
    ac, defs = strategy.criteria(), definitions.load_ls()
    return {"criteria": ac, "limit": {ls: b["limit"] for ls, b in strategy._budgets(defs, ac).items()}, "group": {ls: d["harm_group"] for ls, d in defs.items()},
            "vehicles": {ls: d["lam_plan"]["vehicles_per_standstill"] for ls, d in defs.items() if "vehicles_per_standstill" in d["lam_plan"]}}


def ratios(table: dict[str, dict]) -> dict[str, float]:
    """Largest ratio of each harm group: risk / A of its criteria and risk of a scenario / limit of condition (2). table: truth.truth()."""
    b, out = budget(), dict.fromkeys(GROUPS, 0.0)
    for c in b["criteria"].values():
        members = {ls: table[ls]["lam"] * table[ls][f"q_{c['tier']}"] for ls, g in b["group"].items() if g == c["group"]}
        out[c["group"]] = max(out[c["group"]], sum(members.values()) / c["limit"], *(v / b["limit"][ls][c["tier"]] for ls, v in members.items()))
    return out


def group_factor(group: str, factor: float) -> dict[str, float]:
    """Factors on the rates that scale one harm group, as in truth.scale_to: LS-05 and LS-06 share the rate of HB-2."""
    members = {ls for ls, g in budget()["group"].items() if g == group}
    members |= {"LS-05", "LS-06"} if members & {"LS-05", "LS-06"} else set()
    return dict.fromkeys(sorted(members), factor)


# ---- unit replicates ---------------------------------------------------------------------------------------------------------------------

def seeds_of(plan: dict, seed: int) -> dict:
    """The plan with the seeds that strategy.plan gives to programme `seed` (tested against it)."""
    state = np.random.SeedSequence([int(seed), definitions.RELEASES.index(plan["release"]), plan["attempt"]]).generate_state(len(strategy.SEED_USES), np.uint64)
    return {**plan, "seed": int(seed), "seeds": {use: int(s >> np.uint64(1)) for use, s in zip(strategy.SEED_USES, state)}}


def drive_some(release: str, names, hours: float, seed: int, world) -> dict:
    """nature.drive for some scenarios only. Random streams belong to a scenario, so the logs are the same (tested)."""
    rule = definitions.read_yaml(definitions.WORKPRODUCTS / "cl09_strategy.yaml")["surprise_test"]
    lam, blocks, length, out = nature_params.nature_rates(release, world), definitions.load_ls(), nature._drive_hours(hours), {}
    for ls in names:
        side = 1.0 if ls in rule["dangerous_side"]["x9_large"] else -1.0
        counts = nature._counts(ls, blocks[ls], lam[ls], nature_params.cluster(ls, world), length, seed)
        out[ls] = nature._log(release, ls, length, counts, seed, side, rule["review_power"]["value"], world)
    return out


def warm(release: str, findings=(), names=None) -> None:
    """Fill the caches of the process (surprise levels, rows of the line integration) from WORK/cache or by its own functions. They depend on the plan
    only, take a minute to compute, and every worker needs them. The file names hold the hash of the code and of the block."""
    folder, code = WORK / "cache", strategy.digest(strategy.input_hashes())[:12]
    folder.mkdir(parents=True, exist_ok=True)

    def stored(name: str, cache: dict, compute) -> None:
        path = folder / f"{code}-{name}.pickle"
        if path.exists():
            cache.update(pickle.loads(path.read_bytes()))
            return
        before = set(cache)
        compute()
        temporary = path.with_suffix(f".{os.getpid()}")
        temporary.write_bytes(pickle.dumps({k: v for k, v in cache.items() if k not in before}, protocol=5))
        os.replace(temporary, path)

    if not strategy._LEVELS:
        stored("levels", strategy._LEVELS, lambda: _plan("R1.1"))
    plan = strategy.plan(release, ATTEMPT[release], list(findings), SEED - 1, strategy.HOURS, "replicate", "report", False)
    for ls in names or budget()["group"]:
        key = strategy.block_key(strategy.planning_block(release, ls, plan["conditions"]["findings"], strategy.P_CAP_TARGET))
        if key not in credibility._POOLS:
            stored(f"rows-{key[:16]}", credibility._POOLS, lambda: credibility.rows(plan, ls))


class Bench:
    """Plan of one release and a reference programme. Steps of the process that want all scenarios get those outside a unit from the reference."""

    def __init__(self, release: str, findings: tuple = (), hours: float = strategy.HOURS):
        self.release, self.findings = release, list(findings)
        warm(release, self.findings)
        self.plan = strategy.plan(release, ATTEMPT[release], self.findings, SEED - 1, hours, "replicate", "report", False)
        world = rx1_world([f["key"] for f in self.findings])
        with strategy.listing(release, self.findings):
            self.logs = drive_some(release, budget()["group"], min(hours, strategy.HOURS), self.plan["seeds"]["drive"], world)
            est = {ls: credibility.estimate(log, ls, release, self.plan) for ls, log in self.logs.items()}
            self.est = credibility.paired_runs(est, self.plan, world)[0]
            self.pools = {ls: credibility.rows(self.plan, ls) for ls in est}
            self.integrals = {ls: self._integrate(ls, e) for ls, e in self.est.items()}

    def _integrate(self, ls: str, e) -> dict:
        return {f: credibility.integrate(self.pools[ls], e, f) for f in e.tails}

    def twin(self, unit: str, world: dict, seed: int) -> dict:
        """Drive of one unit in `world` and the twin that the process makes of it, with the other scenarios from the reference.
        Call it inside strategy.listing(release, findings)."""
        names, plan = UNITS[unit], seeds_of(self.plan, seed)
        logs = {**self.logs, **drive_some(self.release, names, plan["hours"], plan["seeds"]["drive"], world)}
        est = {**self.est, **{ls: credibility.estimate(logs[ls], ls, self.release, plan) for ls in names}}
        offset, paired = {}, None
        if unit in STAGED:
            est, offset, paired = credibility.paired_runs(est, plan, world)
        integrals = {**self.integrals, **{ls: self._integrate(ls, est[ls]) for ls in names}}
        return dict(plan=plan, logs=logs, est=est, offset=offset, paired=paired, integrals=integrals)

    def unit(self, unit: str, world: dict, seed: int) -> dict:
        """One replicate of a unit in `world`: everything in the scenarios of the unit that decides an outcome."""
        start, names, out = time.time(), UNITS[unit], {"unit": unit, "release": self.release, "seed": int(seed), "scenarios": {}}
        with strategy.listing(self.release, self.findings):
            v = self.twin(unit, world, seed)
            plan, logs, est, integrals = (v[k] for k in ("plan", "logs", "est", "integrals"))
            rates = unknown.exposure({k: x for k, x in logs.items() if k in (*names, "LS-05", "LS-06")}, plan)
            for ls in names:
                e, b, s = est[ls], credibility.q_bounds(est[ls], self.pools[ls], integrals[ls], plan, v["offset"].get(ls)), rates["scenarios"][ls]
                out["scenarios"][ls] = {
                    "n": s["count"], "hb": s["count_hb"], "rate": s["rate"], "rate_upper": s["rate_upper"], "q": [[b[t].q[f] for t in TIERS] for f in FAMILIES],
                    "factor": [[b[t].factor[f] for t in TIERS] for f in FAMILIES], "best": FAMILIES.index(e.best), "p_value": [e.tails[f].p_value for f in FAMILIES],
                    "shape": [e.tails[f].get("shape") for f in FAMILIES], "below_minimum": s["factors_below_minimum"], "routes_off": [x for x in rates["routes"]["outside"] if ls in x]}
            if unit in STAGED:
                mine = tuple(g for g, m in credibility.STAGE_GROUPS.items() if set(m) & set(names))
                out["equivalence"] = all(x["passed"] for k, t in v["paired"]["test"].items() if k.startswith(mine) for x in t.values())
                t101, found = known.detection_per_combination(logs, est, self.pools, integrals, plan), unknown.surprise(logs, plan)
                for ls in names:
                    x = found["scenarios"][ls]
                    out["scenarios"][ls] |= {"thin_share": t101["observed"][ls]["share_of_fewer_rows"], "deviating": [d for d in t101["deviating"] if d.startswith(ls)],
                                             "list_reaches_level": x["list_reaches_level"], "surprises": x["surprises"], "unlisted": x["unlisted"]}
                out["power"] = {k: [x["share"], x["lower"]] for k, x in found["power"].items() if k.split(",")[0] in names}
        out["seconds"] = round(time.time() - start, 1)
        return strategy.rounded(out)

    def rows_check(self, unit: str, world: dict, seed: int, rows: int = 8_192) -> dict:
        """Row method against the exact q of the same twin: {LS: {family: [ln(exact / rows) and its standard error, per tier]}}. The exact value
        is that of truth.estimate, which M3 checked against the random simulation."""
        out = {}
        with strategy.listing(self.release, self.findings):
            v = self.twin(unit, world, seed)
            for ls in UNITS[unit]:
                for f in FAMILIES:
                    exact, i = truth.estimate(v["est"][ls].block(f), 0, rows), v["integrals"][ls][f]
                    out.setdefault(ls, {})[f] = [[math.log(exact[f"q_{t}"] / i.q[f"p_{t}"]), exact[f"se_{t}"] / exact[f"q_{t}"], i.se[f"p_{t}"] / i.q[f"p_{t}"]] for t in TIERS]
        return strategy.rounded(out)


# ---- full programmes ----------------------------------------------------------------------------------------------------------------------

def kinds_of(decision: dict) -> list[str]:
    """What rejected a programme: 'risk' (known risk), 'finds' (unlisted conditions), or the checks that failed, in short words."""
    point, out = [v for t in decision["criteria"].values() for v in t["violated_by_point_estimates"]], []
    out += ["finds"] if any("unlisted conditions" in v for v in point) else []
    known_only = any(v.startswith("condition (2)") for v in point) or any(t["total_point"] - t["U_point"] > 0.9 * t["limit"] for t in decision["criteria"].values())
    out += ["risk"] if known_only or (point and not out) else []
    words = {"family": "no tail family fits", "surprise": "surprise list full", "quivalence": "equivalence", "test": "failed test", "vidence": "evidence", "Plan": "plan", "ncounter": "encounter rule"}
    return out + [next((short for word, short in words.items() if word in text), text) for text in decision["failed_checks"]]


def full(release: str, world: dict, seed: int, findings: tuple = ()) -> dict:
    """One programme by the process itself, with what the comparison needs."""
    warm(release, findings)
    warm("R1.0", (), ("LS-01", "LS-02"))                                                      # TEST-901 compares with the first release
    start = time.time()
    r = run.run_release(release, seed, ATTEMPT[release], "replicate", world, findings=list(findings), gate="report")
    d, e = r.evidence["verdict"]["result"], {k: v["result"] for k, v in r.evidence.items()}
    tests = {k: v["result"] for k, v in e["known"]["tests"].items()}
    out = {"release": release, "seed": int(seed), "outcome": d["outcome"], "why": kinds_of(d), "failed_checks": d["failed_checks"], "failed_tests": [k for k, v in tests.items() if v == "failed"],
           "named": [v for v in d["named_conditions"] if not v.startswith("condition (")], "bounds": [v.split(" total")[0] for v in d["named_conditions"] if v.startswith("condition (")],
           "upper": {ac: t["total_upper"] / t["limit"] for ac, t in d["criteria"].items()}, "point": {ac: t["total_point"] / t["limit"] for ac, t in d["criteria"].items()},
           "U": {ac: t["U"] / t["limit"] for ac, t in d["criteria"].items()}, "finds": e["surprise"]["unlisted_encounters"],
           "q_upper": {ls: [v["tiers"][t]["q_upper"] for t in TIERS] for ls, v in e["random"]["scenarios"].items()},
           "q": {ls: [v["tiers"][t]["q"] for t in TIERS] for ls, v in e["random"]["scenarios"].items()},
           "envelope": {ls: [v["tiers"][t]["q_by_family_rows"][v["tiers"][t]["deciding_family"]] * v["tiers"][t]["parameter_factor"] for t in TIERS] for ls, v in e["random"]["scenarios"].items()},
           "findings": list(r.findings), "seconds": round(time.time() - start, 1)}
    return strategy.rounded(out)


# ---- accelerated programmes ------------------------------------------------------------------------------------------------------------------

def _smooth(Y: np.ndarray, j: np.ndarray, noise: np.ndarray) -> np.ndarray:
    """Smoothed bootstrap of the K rows of Y [K, d]: mean + sqrt(1 - SMOOTH²) (Y_j - mean) + SMOOTH x noise with the covariance of Y.

    noise [n, K] standard normal: a combination of the K deviations has exactly the sample covariance, for any K and d, and the same noise for
    two scenarios of a unit keeps their dependence. Mean and covariance of the result are those of the sample. K = 1: the row itself."""
    if len(Y) == 1:
        return Y[j]
    d = Y - Y.mean(axis=0)
    return Y.mean(axis=0) + math.sqrt(1 - SMOOTH**2) * d[j] * math.sqrt(len(Y) / (len(Y) - 1)) + SMOOTH * noise @ d / math.sqrt(len(Y) - 1)


def rate_draws(ls: str, lam: float, shape: float, hours: float, conf: float, n: int, rng) -> tuple[np.ndarray, np.ndarray]:
    """(rates, their bounds) of n drives of `hours`: the total of independent Gamma-Poisson drives is Gamma-Poisson with shape x drives, exactly.
    The bound is that of unknown.rate_upper with the expected second and third moment of the counts per drive in place of their estimates."""
    drives, vehicles = hours / nature.DRIVE_HOURS, budget()["vehicles"].get(ls)
    m, v = lam * nature.DRIVE_HOURS / (vehicles or 1.0), vehicles
    k2, k3 = m + m * m / shape, m + 3 * m * m / shape + 2 * m**3 / shape**2                     # cumulants of a negative binomial count
    total = rng.poisson(m * drives * (rng.gamma(shape * drives, 1 / (shape * drives), n) if np.isfinite(shape) else np.ones(n)))
    if v is not None:                                                                         # LS-10: events, each with Poisson(v) vehicles
        total, k2, k3 = rng.poisson(v * total), v * m + v * v * k2, v * m + 3 * v * v * k2 + v**3 * k3
    total = np.maximum(total, 1)
    return total / hours, _hall_ratio_upper(int(drives), total, hours, drives * k2, drives * k3, conf)


def _finds_upper(k: np.ndarray, hours: float, conf: float) -> np.ndarray:
    """Bound on the rate of finds as in unknown.rate_upper: Poisson below 10 drives with finds, else one find per drive."""
    few = poisson_upper(np.minimum(k, 9), hours, conf)
    many = _hall_ratio_upper(int(hours / nature.DRIVE_HOURS), np.maximum(k, 10), hours, np.maximum(k, 10), np.maximum(k, 10), conf)
    return np.where(k < 10, few, many)


@functools.lru_cache(maxsize=1)
def listed_shares() -> dict[str, np.ndarray]:
    """{scenario: probability of each listed factor per encounter}, for VT-18; a wet road is left out where it is staged on the proving ground.
    Nature has the frequencies of the prior in every world of this module."""
    out, staged = {}, _plan("R1.1")["proving_ground"]["scenarios"]
    for ls, d in definitions.load_ls().items():
        P, F, _ = truth.strata(twin.params("R1.0", ls))
        out[ls] = np.array([P @ F[:, i] for i, f in d["factors"].items() if f["name"] != definitions.RESERVED and not (f["name"] == "wet_road" and ls in staged)])
    return out


def exposure_slopes(units: dict) -> dict[str, np.ndarray]:
    """{scenario: slope of ln(parameter factor) against 1 / sqrt(encounters), [family, tier]}, least squares over the replicates of the nodes. A longer or
    denser drive gives a smaller factor; without this term a system with more encounters than its replicates would look too risky."""
    out = {}
    for unit, names in UNITS.items():
        rec = [r for node in NODES for r in _records(units, f"{node} {unit}")]
        for ls in names:
            x = np.array([1 / math.sqrt(r["scenarios"][ls]["n"]) for r in rec])
            y = np.log([np.array(r["scenarios"][ls]["factor"]) for r in rec])
            out[ls] = np.tensordot(x - x.mean(), y, axes=1) / np.sum((x - x.mean()) ** 2)
    return out


def _vector(s: dict, ls: str, plan: dict) -> np.ndarray:
    """One scenario of a unit replicate as numbers: 12 logarithms (q, factor), best family, and the flags no fit, named condition, failed test, list full."""
    if "vector" not in s:
        missing = [k for k in s["below_minimum"] if k.startswith("finding")]                       # the other factors: exactly, in `programmes`
        s["vector"] = np.r_[np.log(np.maximum(np.r_[np.ravel(s["q"]), np.ravel(s["factor"])], 1e-300)), s["best"], max(s["p_value"]) < plan["tail"]["gof_level"],
                            bool(missing) or bool(s["routes_off"]) or s.get("thin_share", 0.0) > plan["thin_combinations"]["share_of_q"], bool(s.get("deviating")), not s.get("list_reaches_level", True)]
    return s["vector"]


def programmes(plan: dict, units: dict[str, list[dict]], lam: dict[str, float], shape: dict[str, float], n: int, seed: int, finds: float = 0.0,
               other_failures: float = 0.0, q_shift: dict | None = None, found=None, own: bool = False) -> dict:
    """n accelerated programmes. units: {unit: replicates} and, if the rates differ from those of the replicates, "slopes": exposure_slopes(); lam, shape: rates (1/h) and cluster shapes of the system; finds: expected number of
    reviewed encounters with an unlisted condition; other_failures: probability that a test outside the units fails (from the full programmes);
    q_shift: {LS: [[ln correction per tier] per family]} added to ln q, for the comparison with the random simulation; found: number of finds if it
    is known from a real drive (one number or one per programme); own: programme i uses replicate i of every unit as it is, so that no two programmes share
    a drive (n at most the number of replicates; a unit with one replicate gives it to all).

    Returns arrays: outcome (0 accept, 1 conditional, 2 reject), one flag per reason, upper and point totals in units of A, q_upper."""
    rng, b, T = np.random.default_rng([seed, 41]), budget(), plan["hours"]
    q_up, q_pt, rate, up, reasons, power = {}, {}, {}, {}, {}, {}
    flag = lambda name, v: reasons.__setitem__(name, reasons.get(name, np.zeros(n, bool)) | v)
    braking = None
    for unit, names in UNITS.items():
        rec = units[unit]
        j, noise = rng.integers(len(rec), size=n), rng.standard_normal((n, len(rec)))
        if own:
            definitions.require(len(rec) in (1, *range(n, 10**6)), f"{unit}: {len(rec)} replicates for {n} programmes")
            j = np.arange(n) % len(rec)
        pick = lambda f: np.array([f(r) for r in rec])[j]
        if unit in STAGED:
            flag("equivalence", ~pick(lambda r: r["equivalence"]))
            for cell in rec[0]["power"]:
                power[cell] = pick(lambda r: r["power"][cell])
        for ls in names:
            conf = 1 - plan["errors"]["groups"][b["group"][ls]]["per_bound"]
            if ls != "LS-06":
                state = rng.bit_generator.state
                rate[ls], up[ls] = rate_draws(ls, lam[ls], shape[ls], T, conf, n, rng)
                braking = state if ls == "LS-05" else braking
            else:                                                                              # the same events, the bound at its own confidence
                again = np.random.default_rng(0)
                again.bit_generator.state = braking
                rate[ls], up[ls] = rate_draws(ls, lam["LS-05"], shape["LS-05"], T, conf, n, again)
            V = np.array([_vector(r["scenarios"][ls], ls, plan) for r in rec])
            y, mine = V[j, :12] if own else _smooth(V[:, :12], j, noise), V[j]
            lnq, lnf = y[:, :6].reshape(n, 3, 2), np.maximum(y[:, 6:].reshape(n, 3, 2), 0.0)
            if q_shift is not None:
                lnq = lnq + np.array(q_shift[ls])
            if "slopes" in units:
                then = np.mean([1 / math.sqrt(r["scenarios"][ls]["n"]) for r in rec])
                lnf = np.maximum(lnf + units["slopes"][ls] * (1 / math.sqrt(lam["LS-05" if ls == "LS-06" else ls] * T) - then), 0.0)
            best, runs = mine[:, 12].astype(int), plan["scenarios"][ls]["runs"]
            q_up[ls], q_pt[ls] = np.empty((n, 2)), np.exp(lnq[np.arange(n), best])
            for t, tier in enumerate(TIERS):
                d, scale = np.argmax(lnq[:, :, t] + lnf[:, :, t], axis=1), plan["scenarios"][ls]["injury_sup"][tier]
                q, f = np.exp(lnq[np.arange(n), d, t]), np.exp(lnf[np.arange(n), d, t])
                k = rng.binomial(runs, np.minimum(q / scale, 1.0))
                q_up[ls][:, t] = scale * beta_distribution.ppf(conf, k + 1, runs - k) * f
            seen = rng.binomial(np.round(rate[ls] * T).astype(int)[:, None], np.clip(listed_shares()[ls], 0, 1))
            flag(FEW, (seen < unknown.MIN_FACTOR_ROWS).any(axis=1))
            for i, name in enumerate(("no tail family fits", THIN, "failed test", "surprise list full")):
                flag(name, mine[:, 13 + i] > 0)
    k = rng.poisson(finds, n) if found is None else np.broadcast_to(np.asarray(found), n).copy()
    flag("failed test", rng.random(n) < other_failures)
    out, point_broken, bound_broken = {"upper": {}, "point": {}, "U": {}}, np.zeros(n, bool), np.zeros(n, bool)
    for ac, c in b["criteria"].items():
        a, t, members = c["limit"], TIERS.index(c["tier"]), [ls for ls, g in b["group"].items() if g == c["group"]]
        cells = [power[f"{ls}, {kind}"] for ls, kind in plan["surprise"]["cells"][c["group"]]]
        share, low = (np.min([v[:, i] for v in cells], axis=0) for i in (0, 1))
        h, conf = plan["surprise"]["harm_cap"][c["group"]][c["tier"]], 1 - plan["errors"]["groups"][c["group"]]["per_bound"]
        U, U_point = _finds_upper(k, T, conf) * h / np.maximum(low, 1e-9), k / T * h / np.maximum(share, 1e-9)
        needed = poisson_upper(0, T, conf) * h / (plan["reserve"]["unlisted"] * a)
        flag("failed test", low < needed)                                                    # TEST-207
        per_u, per_p = (np.array([r[ls] * q[ls][:, t] for ls in members]) for r, q in ((up, q_up), (rate, q_pt)))
        limit = np.array([b["limit"][ls][c["tier"]] for ls in members])[:, None]
        known_risk = (per_p.sum(0) > 0.9 * a) | (per_p > limit).any(0)
        flag("risk", known_risk)
        flag("finds", U_point > 0.1 * a)
        point_broken |= known_risk | (U_point > 0.1 * a) | (per_p.sum(0) + U_point > 0.9 * a)
        bound_broken |= (per_u.sum(0) + U > 0.9 * a) | (U > 0.1 * a) | (per_u > limit).any(0)
        out["upper"][ac], out["point"][ac], out["U"][ac] = (per_u.sum(0) + U) / a, (per_p.sum(0) + U_point) / a, U / a
    open_points = {name: reasons.pop(name) for name in (FEW, THIN)}
    named = open_points[FEW] | open_points[THIN]
    technical = np.any([v for name, v in reasons.items() if name not in ("risk", "finds")], axis=0)
    out["outcome"] = np.where(point_broken | technical, 2, np.where(bound_broken | named, 1, 0))
    return out | {"reasons": reasons, "point_broken": point_broken, "bound_broken": bound_broken, "named": named, "not_accepted_because": {"a bound above its limit": bound_broken, **open_points, **reasons}, "finds": k, "q_upper": q_up}


def tally(outcome, reasons: dict, point_broken, unsafe: bool) -> dict:
    """Shares of the outcomes with 95 % Clopper-Pearson limits (one-sided each), and the rejections by reason.

    rejected_without_risk: no point estimate violates a condition, only a technical check failed. That is a false rejection of a safe system and
    a right answer for the wrong reason if the system is unsafe."""
    outcome = np.asarray(outcome)
    n, out = len(outcome), {"programmes": len(outcome), "unsafe": bool(unsafe)}
    for i, name in enumerate(("accept", "conditional", "reject")):
        k = int((outcome == i).sum())
        out[name] = {"count": k, "share": k / n, "lower_95": float(clopper_pearson_lower(k, n, 0.95)), "upper_95": float(clopper_pearson_upper(k, n, 0.95))}
    out["reject_reasons"] = {k: float(np.mean(v)) for k, v in reasons.items() if np.any(v)}
    out["rejected_without_risk"] = float(np.mean((outcome == 2) & ~np.asarray(point_broken)))
    return out


# ---- hidden conditions ----------------------------------------------------------------------------------------------------------------------

def condition(plan: dict, world: dict, ls: str, index: int, n: int = 20_000, rows: int | None = 2_048) -> dict:
    """What a hidden condition of `world` does in the release of the plan: rate (1/h), harm per encounter with it, probability that such an
    encounter is found by the surprise test and the review, and share of its encounters that is below the claimed 15 % of the distance."""
    release, h = plan["release"], world["ls"][ls]["hidden"][index]
    p = nature_params.nature_params(release, ls, world)
    i = p.factor_names.index(h["key"])
    prob = float(sum(w for w, F in zip(*truth.strata(p)[:2]) if F[i]))
    on, off = p.p_on.copy(), p.p_off.copy()
    others = [k for k in p.hidden if k != i]
    on[others] = off[others] = 0.0
    on[i] = off[i] = 1.0
    if p.parent[i] >= 0 and p.p_off[i] == 0:
        on[p.parent[i]] = off[p.parent[i]] = 1.0
    given = truth.replace(p, p_on=on, p_off=off)
    U, F, C = truth.kernels.sample(given, n, 60_000 + int(ls[3:]))
    o = truth.kernels.eval_u(given, U, F, C)
    F = F.copy()
    F[:, list(p.hidden)] = False
    r9, rg = truth.twin.residuals(ls, o["x"], F, o["g"])
    level = plan["surprise"]["levels"][ls]
    beyond = float(((r9 <= level["x9"]) | (rg <= level["g"])).mean())
    harm = truth._cached(given, rows, 0)
    left = np.exp(r9 * truth.twin.prior(ls)["vars"][truth.LINE]["p2"])
    return {"ls": ls, "key": h["key"], "rate": nature_params.nature_rates(release, world)[ls] * prob, "mult": h["mult"][truth.LINE], "parent": h["parent"],
            "power": beyond * plan["surprise"]["review_power"], "h": [harm["q_serious"], harm["q_fatal"]], "hb": harm["q_hb"], "below_claimed_size": float((left < 0.15).mean())}


def conditions(plan: dict, world: dict, **more) -> list[dict]:
    """All hidden conditions of a world."""
    return [condition(plan, world, ls, i, **more) for ls, d in world["ls"].items() for i in d["hidden"]]


# ---- stages -----------------------------------------------------------------------------------------------------------------------------------

def read_store(path: pathlib.Path) -> dict:
    """{key: record} of a JSON-lines file; a line that a stopped run left unfinished is ignored."""
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines() if path.exists() else []:
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        out[r["key"]] = r["value"]
    return out


def run_jobs(jobs: list[tuple], work, path: pathlib.Path, procs: int, seconds: float = math.inf) -> dict:
    """work(*job[1:]) for every job whose key job[0] is not in the store; each result is stored at once. No new job starts after `seconds`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    done, start = read_store(path), time.time()
    todo = [j for j in jobs if j[0] not in done]

    def pending():
        for j in todo:
            if time.time() - start > seconds:
                return
            yield (work, j)

    with path.open("a", encoding="utf-8") as f:
        if f.tell() and not path.read_bytes().endswith(b"\n"):
            f.write("\n")                                                                     # the last line was not finished
        def keep(result):
            key, value = result
            done[key] = value
            f.write(json.dumps({"key": key, "value": value}) + "\n")
            f.flush()

        if procs == 1:
            for item in pending():
                keep(_call(item))
        elif todo:
            with multiprocessing.get_context("fork").Pool(procs) as pool:
                running, source = [], pending()
                while True:
                    while len(running) < procs and (item := next(source, None)) is not None:
                        running.append(pool.apply_async(_call, (item,)))
                    if not running:
                        break
                    ready = [r for r in running if r.ready()]
                    running = [r for r in running if not r.ready()]
                    for r in ready:
                        keep(r.get())
                    time.sleep(0.02)
    return done


def _call(item):
    work, job = item
    return job[0], work(*job[1:])


_BENCH: dict = {}


def bench(release: str, findings=(), hours: float = strategy.HOURS, log: float = 1.0) -> Bench:
    """Bench from memory, from WORK/cache or new. log: factor of longer_log(), which the caller has set."""
    key = json.dumps([release, findings, hours] + [log] * (log != 1.0), sort_keys=True)
    if key not in _BENCH:
        if len(_BENCH) >= 4:
            _BENCH.pop(next(iter(_BENCH)))
        warm(release, tuple(findings))
        path = WORK / "cache" / f"{strategy.digest(strategy.input_hashes())[:12]}-bench-{strategy.digest(key)[:16]}.pickle"
        if not path.exists():
            made = Bench(release, tuple(findings), hours)
            made.pools = None                                                                  # from their own files
            temporary = path.with_suffix(f".{os.getpid()}")
            temporary.write_bytes(pickle.dumps(made.__dict__, protocol=5))
            os.replace(temporary, path)
        b = Bench.__new__(Bench)
        b.__dict__.update(pickle.loads(path.read_bytes()))
        b.pools = {ls: credibility.rows(b.plan, ls) for ls in b.est}
        _BENCH[key] = b
    return _BENCH[key]


def _unit_job(release: str, findings: list, world: dict, unit: str, seed: int, hours: float = strategy.HOURS) -> dict:
    return bench(release, findings, hours).unit(unit, world, seed)


def _full_job(release: str, findings: list, world: dict, seed: int) -> dict:
    return full(release, world, seed, tuple(findings))


def _rows_job(release: str, findings: list, world: dict, unit: str, seed: int) -> dict:
    return bench(release, findings).rows_check(unit, world, seed)


# ---- which systems, how many ------------------------------------------------------------------------------------------------------------------

RANDOM_WORLDS, WORLD_SEED = 24, 20_261_223          # random worlds of truth.worlds, drawn after the freeze
WORLD_ROWS = 2_048                                  # rows per scramble for the truth of random worlds: 0.4 to 5 % error of q
NODES = {"clean": 1.0, "low": 0.44, "high": 3.0, "mid": 0.76}     # factors on all rates at which unit replicates of RX-1 without hidden conditions are made
REPLICATES = {("clean", u): 80 if u in STAGED else 240 for u in UNITS} | {(n, u): 24 for n in ("low", "mid") for u in UNITS} | {("high", "crossing"): 20, ("high", "false_start"): 20}
AS_IT_IS = 80                                       # drives of the crossings of R1.1 with H1 to H3
FULL = {"known 0.3": ("pedestrian", 0.3, 60), "known 0.42": ("pedestrian", 0.42, 80), "known 1.0": ("pedestrian", 1.0, 20), "known 0.2": ("pedestrian", 0.2, 20),
        "occupants 0.3": ("occupant", 0.3, 60)}     # programmes by the process itself: one harm group scaled to this ratio, number of programmes
FULL_R12 = 60                                       # the same for R1.2 as it is
LONGER = (3.0, 10.0)                                # diagnosis of M6: drives of R1.2 that are so many times longer
BEYOND = {"t tail, nu 4": {"line": {"family": "t", "nu": 4.0}}, "t tail, nu 3": {"line": {"family": "t", "nu": 3.0}},
          "gpd tail, xi 0.3": {"line": {"family": "gpd", "xi": 0.3, "tail": 0.05, "side": "low"}}, "speed effect +0.4": {"beta": 0.4},
          "speed effect -0.4": {"beta": -0.4}, "gpd from the 1 % quantile, xi 0.4": {"line": {"family": "gpd", "xi": 0.4, "tail": 0.01, "side": "low"}}}
# Conditions and tails that the reviewer of this study built to provoke a false release (2026-12-24): scenario, listed parent factor (0 night, 1 wet road),
# multipliers on variables (0 speed, 6 latency, 7 deceleration, 8 age, 9 detection distance). A 1 on variable 9: the condition acts on braking only.
CONSTRUCTED = [(ls, f, {9: 0.15}) for ls, f in (("LS-01", 0), ("LS-01", 1), ("LS-02", 0), ("LS-03", 0), ("LS-04", 0), ("LS-04", 1), ("LS-09", 0))] + [
    ("LS-01", 0, {9: 0.15, 7: 0.5}), ("LS-04", 1, {9: 0.15, 7: 0.5}), ("LS-01", 0, {9: 0.3, 0: 1.3}), ("LS-01", 0, {9: 0.2, 8: 1.8})] + [
    (ls, f, {9: 1.0, **m}) for ls, f, m in (("LS-01", 0, {7: 0.3}), ("LS-01", 0, {7: 0.2, 6: 2.0}), ("LS-01", 0, {6: 4.0}), ("LS-02", 0, {7: 0.3}), ("LS-03", 0, {7: 0.3}), ("LS-04", 1, {7: 0.3}),
                                            ("LS-04", 1, {7: 0.2, 6: 2.0}), ("LS-09", 0, {7: 0.3}), ("LS-01", 0, {7: 0.5}), ("LS-04", 1, {7: 0.5}), ("LS-09", 0, {7: 0.5}))]
REVIEWER_TAILS = {"gpd from the 0.1 % quantile, xi 0.49": {"line": {"family": "gpd", "xi": 0.49, "tail": 1e-3, "side": "low"}},
                  "gpd from the 0.01 % quantile, xi 0.49": {"line": {"family": "gpd", "xi": 0.49, "tail": 1e-4, "side": "low"}}}


@functools.lru_cache(maxsize=8)
def _plan(release: str) -> dict:
    """Plan of a release without findings; the surprise levels come from WORK/cache if they are there."""
    levels = WORK / "cache" / f"{strategy.digest(strategy.input_hashes())[:12]}-levels.pickle"
    if not strategy._LEVELS and levels.exists():
        strategy._LEVELS.update(pickle.loads(levels.read_bytes()))
    return strategy.plan(release, ATTEMPT[release], [], SEED - 1, strategy.HOURS, "replicate", "report", False)


@functools.lru_cache(maxsize=8)
def table(release: str, hidden: bool) -> dict:
    """True q and rates of RX-1 (from truth.json)."""
    return truth.truth(release, hidden)


def random_world(k: int, hidden: bool = True) -> dict:
    w = truth.worlds(WORLD_SEED, RANDOM_WORLDS)[k]
    return w if hidden else definitions.merge(w, {"ls": {}}) | {"ls": {ls: {**d, "hidden": {}} for ls, d in w["ls"].items()}}


def beyond_world(name: str) -> dict:
    """RX-1 without hidden conditions, with a tail or a speed effect outside the ranges of truth.FAMILY in every encounter scenario."""
    w = rx1_world(())
    for ls in truth.ENCOUNTERS:
        w["ls"][ls]["set"] |= copy.deepcopy((BEYOND | REVIEWER_TAILS)[name])                                     # replaces `line`; merging would mix two families
    return w


_BLOCKS: dict = {}


def quick_table(release: str, hidden: bool, world: dict) -> dict:
    """truth.truth with WORLD_ROWS; a block that truth.json holds, or that was computed before, is not computed again."""
    lam, out = nature_params.nature_rates(release, world), {}
    for ls in lam:
        p = truth.block(release, ls, hidden, world)
        key = truth._key(p)
        if key not in _BLOCKS:
            _BLOCKS[key] = truth._cached(p, None if key in truth._read_cache() else WORLD_ROWS, 0)
        out[ls] = {**_BLOCKS[key], "lam": lam[ls]}
    return out


def _world_truth(k: int) -> dict:
    """Tables of a random world with and without its hidden conditions, and what each condition does."""
    w = random_world(k)
    return {"clean": quick_table("R1.1", False, w), "all": quick_table("R1.1", True, w), "conditions": conditions(_plan("R1.1"), w),
            "line": w["ls"]["LS-01"]["set"]["line"], "shape": {ls: nature_params.cluster(ls, w) for ls in w["ls"]}}


def _ls03_truth(k: int) -> dict:
    """q of LS-03 in random world k from two independent full estimates. With WORLD_ROWS it was up to 40 % wrong: rare harm on a narrow ridge."""
    p, lam = truth.block("R1.1", "LS-03", False, random_world(k, False)), nature_params.nature_rates("R1.1", random_world(k, False))["LS-03"]
    e = [truth.estimate(p, seed) for seed in (1, 2)]
    return {name: float(np.mean([x[name] for x in e])) for name in e[0] if name.startswith("q_")} | {"lam": lam, "two_estimates_serious": [x["q_serious"] for x in e], "se_serious": [x["se_serious"] for x in e]}


def random_tables(work: pathlib.Path) -> dict:
    """The stored tables of the random worlds, LS-03 replaced by the better estimate. The harm of a hidden condition in LS-03 is added to it."""
    out = read_store(work / "worlds.jsonl")
    for k in range(RANDOM_WORLDS):
        better = out.pop(f"LS-03 {k}", None)
        if better is not None and f"truth {k}" in out:
            t = out[f"truth {k}"]
            for name in ("q_serious", "q_fatal"):
                extra = t["all"]["LS-03"][name] - t["clean"]["LS-03"][name] if any(c["ls"] == "LS-03" for c in t["conditions"]) else 0.0
                t["clean"]["LS-03"][name], t["all"]["LS-03"][name] = better[name], better[name] + extra
    return out


def _constructed_job(ls: str, parent: int, mult: dict) -> dict:
    """What a constructed condition does, and how often it is found in one drive if it alone lifts RX-1 (R1.1) to 1.0 A."""
    w, lam = rx1_world(()), table("R1.1", False)[ls]["lam"]
    p = 1e-5 / lam / twin.prior(ls)["factors"][parent]["p_on"]
    w["ls"][ls]["hidden"] = {5: {"key": "constructed", "text": "Built by the reviewer", "parent": parent, "mult": mult, "p_novelty": 0.5, "p_found": 0.95, "p_on": p, "p_off": 0.0}}
    c = condition(_plan("R1.1"), w, ls, 5, rows=WORLD_ROWS)
    rate, cap = rate_that_breaks(c, 1.0), strategy.HARM_CAP[budget()["group"][ls]]
    return c | {"mult": {str(k): v for k, v in mult.items()}, "harm_over_cap": max(h / cap[t] for h, t in zip(c["h"], TIERS)), "rate_at_1_A": rate, "expected_finds_at_1_A": rate * c["power"] * T_DRIVE,
                "possible": rate <= lam * twin.prior(ls)["factors"][parent]["p_on"]}


@contextlib.contextmanager
def longer_log(times: float):
    """The log keeps `times` as many extremes, as a team would store them for a longer drive. The mock keeps 2,000 per residual for any number of hours."""
    old = nature.N_EXTREME, credibility.TOP, unknown.TOP
    nature.N_EXTREME = credibility.TOP = unknown.TOP = round(old[0] * times)
    try:
        yield
    finally:
        nature.N_EXTREME, credibility.TOP, unknown.TOP = old


def _long_job(findings: list, world: dict, seed: int, times: float) -> dict:
    """Crossings of R1.2 after a drive `times` as long, with a log that has grown with it."""
    with longer_log(times):
        return bench("R1.2", findings, times * strategy.HOURS, times).unit("crossing", world, seed)


def thin_share_from_truth(times: tuple = (1, 3, 10, 15, 20)) -> dict:
    """Expected share of the true q of LS-01 in R1.2 in combinations of factors with fewer than 30 encounters, for drives `times` as long."""
    found = [{"key": k, "ls": ["LS-01", "LS-02"], "index": i} for i, k in ((5, "glare_on_wet_road"), (6, "bulky_object"))]
    with strategy.listing("R1.2", found):
        e, lam = truth.estimate(truth.block("R1.2", "LS-01", False), 1, WORLD_ROWS, detail=True), nature_params.nature_rates("R1.2")["LS-01"]
    P, Q = {}, {}
    for c in e["combos"]:
        P[tuple(c["index"])], Q[tuple(c["index"])] = P.get(tuple(c["index"]), 0.0) + c["prob"], Q.get(tuple(c["index"]), 0.0) + c["q_serious"]
    return {str(x): float(sum(q * poisson.cdf(29, P[k] * lam * T_DRIVE * x) for k, q in Q.items()) / sum(Q.values())) for x in times}


def rate_that_breaks(c: dict, r: float) -> float:
    """Rate (1/h) at which a hidden condition lifts the worse criterion of its harm group to r x A, known risk of RX-1 (R1.1) included."""
    b, now = budget(), risks(table("R1.1", False))
    return min((r - now[ac]) * v["limit"] / max(c["h"][TIERS.index(v["tier"])], 1e-300) for ac, v in b["criteria"].items() if v["group"] == b["group"][c["ls"]])


def _beyond_truth(name: str) -> dict:
    return {"clean": quick_table("R1.1", False, beyond_world(name))}


def within(tab: dict, group: str | None = None, ratio: float = M6_RATIO) -> dict[str, float]:
    """Factors on the rates that bring every group with a larger ratio down to `ratio`; `group` is scaled to exactly `ratio`, up or down."""
    now, out = ratios(tab), {}
    for g in sorted(GROUPS, key=lambda g: g == group):                                        # the scaled group last: it decides the shared rate of HB-2
        for ls, f in group_factor(g, ratio / now[g] if g == group else min(1.0, ratio / now[g])).items():
            out[ls] = f if g == group else min(out.get(ls, math.inf), f)
    return out


def stages(work: pathlib.Path, procs: int, only: str, seconds: float) -> None:
    """Run the stages one after the other; each continues where it stopped."""
    limit, start = lambda: seconds - (time.time() - start), time.time()
    clean, asis = rx1_world(()), rx1_world()
    if only in ("worlds", "all"):
        jobs = [(f"truth {k}", k) for k in range(RANDOM_WORLDS)]
        tables = run_jobs(jobs, _world_truth, work / "worlds.jsonl", procs, limit())
        run_jobs([(f"truth {n}", n) for n in BEYOND], _beyond_truth, work / "beyond.jsonl", procs, limit())
        jobs = []
        for i in range(6):
            for k in range(RANDOM_WORLDS):
                if f"truth {k}" in tables:
                    f = {ls: min(1.0, c) for ls, c in within(tables[f"truth {k}"]["clean"]).items()}
                    jobs += [(f"world {k} {u} {i}", "R1.1", [], scaled(random_world(k, False), f), u, SEED + 100_000 + 100 * k + i) for u in ("crossing", "turn_queue", "standstill")]
        jobs += [(f"beyond {n} {u} {i}", "R1.1", [], beyond_world(n), u, SEED + 190_000 + 10 * m + i) for i in range(3) for m, n in enumerate(BEYOND) for u in STAGED]
        run_jobs(jobs, _unit_job, work / "units.jsonl", procs, limit())
    if only in ("full", "units", "diagnosis", "all"):
        first = run_jobs([(f"as it is R1.1 {i}", "R1.1", [], asis, SEED + 10_000 + i) for i in range(3)], _full_job, work / "full.jsonl", procs, limit())
        lists = [first[f"as it is R1.1 {i}"]["findings"] for i in range(3) if f"as it is R1.1 {i}" in first]
    if only in ("units", "all"):
        jobs = [(f"{node} {u} {i}", "R1.1", [], scaled(clean, dict.fromkeys(budget()["group"], NODES[node])), u, SEED + 20_000 + 1_000 * list(NODES).index(node) + i)
                for i in range(max(REPLICATES.values())) for (node, u), n in REPLICATES.items() if i < n]
        jobs += [(f"R1.1 as it is crossing {i}", "R1.1", [], asis, "crossing", SEED + 30_000 + i) for i in range(AS_IT_IS)]
        jobs += [(f"R1.2 as it is crossing {i}", "R1.2", lists[i % 3], asis, "crossing", SEED + 31_000 + i) for i in sorted(range(81), key=lambda i: i % 3) if len(lists) == 3]
        jobs += [(f"R1.0 as it is {u} {i}", "R1.0", [], asis, u, SEED + 32_000 + i) for u in UNITS for i in range(12)]
        run_jobs(jobs, _unit_job, work / "units.jsonl", procs, limit())
    if only in ("diagnosis", "all"):
        jobs = [(f"R1.2 with {x:g} times the hours crossing {i}", "R1.2", lists[0], asis, "crossing", SEED + 35_000 + 100 * m + i, x * strategy.HOURS) for m, x in enumerate(LONGER) for i in range(6) if lists]
        run_jobs(jobs, _unit_job, work / "units.jsonl", procs, limit())
        run_jobs([(f"R1.2 with {x:g} times the hours and log crossing {i}", lists[0], asis, SEED + 35_000 + 100 * m + i, x) for m, x in enumerate(LONGER) for i in range(6) if lists],
                 _long_job, work / "units.jsonl", procs, limit())
    if only in ("review", "all"):
        run_jobs([(f"constructed {i}", *c) for i, c in enumerate(CONSTRUCTED)], _constructed_job, work / "constructed.jsonl", procs, limit())
        run_jobs([(f"truth {n}", n) for n in REVIEWER_TAILS], _beyond_truth, work / "beyond.jsonl", procs, limit())
        jobs = [(f"beyond {n} {u} {i}", "R1.1", [], beyond_world(n), u, SEED + 196_000 + 10 * m + i) for i in range(2) for m, n in enumerate(REVIEWER_TAILS) for u in STAGED]
        jobs += [(f"world with its conditions {k} {u} 0", "R1.1", [], random_world(k), u, SEED + 110_000 + k) for k in range(RANDOM_WORLDS) for u in STAGED]
        run_jobs(jobs, _unit_job, work / "units.jsonl", procs, limit())
        run_jobs([("expected thin share", )], thin_share_from_truth, work / "rx1.jsonl", 1, limit())
        run_jobs([(f"LS-03 {k}", k) for k in range(RANDOM_WORLDS)], _ls03_truth, work / "worlds.jsonl", procs, limit())
    if only in ("rows", "all"):
        run_jobs([(f"rows {u} {i}", "R1.1", [], clean, u, SEED + 20_000 + i) for i in range(2) for u in UNITS], _rows_job, work / "rows.jsonl", procs, limit())
    if only in ("full", "all"):
        jobs = [(f"R1.2 as it is {i}", "R1.2", lists[i % 3], asis, SEED + 41_000 + i) for i in range(FULL_R12) if len(lists) == 3]
        for m, (name, (group, r, n)) in enumerate(FULL.items()):
            w = scaled(clean, group_factor(group, r / ratios(table("R1.1", False))[group]))
            jobs += [(f"{name} {i}", "R1.1", [], w, SEED + 50_000 + 1_000 * m + i) for i in range(n)]
        tables = read_store(work / "worlds.jsonl")
        jobs += [(f"world {k} at 0.3", "R1.1", [], scaled(random_world(k, False), within(tables[f"truth {k}"]["clean"])), SEED + 60_000 + k) for k in range(RANDOM_WORLDS) if f"truth {k}" in tables]
        size = {name: sum(j[0].rsplit(" ", 1)[0] == name for j in jobs) for name in {j[0].rsplit(" ", 1)[0] for j in jobs}}
        part = lambda j: (int(j[0].split()[1]) + 0.5) / RANDOM_WORLDS if j[0].startswith("world") else (int(j[0].rsplit(" ", 1)[1]) + 0.5) / size[j[0].rsplit(" ", 1)[0]]
        run_jobs(sorted(jobs, key=part), _full_job, work / "full.jsonl", procs, limit())             # all systems grow in step, wherever the run stops


# ---- summary ----------------------------------------------------------------------------------------------------------------------------------------

OUTSIDE_UNITS = ("TEST-101", "TEST-207", *known.FOR_RECOMMENDATION)      # tests that the units show, or that do not count for the risk outcome


def _records(store: dict, name: str) -> list[dict]:
    """Records whose key is `name` followed by a number."""
    return [v for k, v in store.items() if k.startswith(name + " ") and k[len(name) + 1:].isdigit()]


def _pool(store: dict, node: str) -> dict:
    return {u: _records(store, f"{node} {u}") for u in UNITS} | {"slopes": exposure_slopes(store)}


def _fitting(pools: dict[str, dict], factor: dict[str, float]) -> dict:
    """Unit replicates for rates multiplied by `factor`: every unit takes the node (low, mid, clean) that is nearest to its own factor on a log scale.
    One node for all units would give a scenario that is not scaled the thin combinations of a much shorter drive."""
    out = {"slopes": pools["clean"]["slopes"]}
    for u, names in UNITS.items():
        c = min(factor.get(ls, 1.0) for ls in names)
        out[u] = pools[min((n for n in pools if pools[n][u]), key=lambda n: abs(math.log(c / NODES[n])))][u]
    return out


def independent_sets(plan: dict, units: dict, lam: dict, shape: dict, seed: int, sets: int, **more) -> dict:
    """Programmes that share no drive: programme i is made of replicate i of every unit, not smoothed. Only these support a confidence limit for the process:
    thousands of draws from the same replicates make the model precise, not the evidence."""
    r = programmes(plan, units | {u: units[u][:sets] for u in UNITS}, lam, shape, sets, seed, own=True, **more)
    k = int((r["outcome"] == 0).sum())
    return {"count": k, "sets": sets, "upper_95": float(clopper_pearson_upper(k, sets, 0.95)), "smallest_upper_total_in_A": {ac: float(v.min()) for ac, v in r["upper"].items()},
            "smallest_point_total_in_A": {ac: float(v.min()) for ac, v in r["point"].items()}}


def _rates(release: str, world: dict, factor: dict | None = None) -> tuple[dict, dict]:
    """Rates (times factors) and cluster shapes of the scenarios."""
    lam = nature_params.nature_rates(release, world)
    return {ls: v * (factor or {}).get(ls, 1.0) for ls, v in lam.items()}, {ls: nature_params.cluster(ls, world) for ls in lam}


def risks(tab: dict, factor: dict | None = None) -> dict[str, float]:
    """True risk per criterion in units of A, with factors on the rates."""
    b, f = budget(), factor or {}
    return {ac: sum(tab[ls]["lam"] * f.get(ls, 1.0) * tab[ls][f"q_{c['tier']}"] for ls, g in b["group"].items() if g == c["group"]) / c["limit"] for ac, c in b["criteria"].items()}


def _point(plan, units, lam, shape, unsafe, n=PROGRAMMES, seed=0, resamples=0, **more) -> dict:
    """Tally of n accelerated programmes. resamples > 0 adds the 5 and 95 % quantile of the share of `accept` over sets of unit replicates drawn
    with replacement: the part of the error that more programmes from the same replicates do not remove."""
    r = programmes(plan, units, lam, shape, n, seed, **more)
    out = tally(r["outcome"], r["reasons"], r["point_broken"], unsafe)
    out["median_upper_total_in_A"], out["smallest_upper_total_in_A"] = ({ac: float(f(v)) for ac, v in r["upper"].items()} for f in (np.median, np.min))
    out["not_accepted_because"] = {k: float(np.mean(v)) for k, v in r["not_accepted_because"].items() if v.any()}
    if resamples:
        rng, shares = np.random.default_rng([seed, 43]), []
        for b in range(resamples):
            again = units | {u: [units[u][i] for i in rng.integers(len(units[u]), size=len(units[u]))] for u in UNITS}
            shares.append(float(np.mean(programmes(plan, again, lam, shape, 1_000, seed + 1 + b, **more)["outcome"] == 0)))
        out["accept"] |= {"over_replicate_sets_5": float(np.quantile(shares, 0.05)), "over_replicate_sets_95": float(np.quantile(shares, 0.95))}
    return out


def _lower(p: dict) -> float:
    """95 % lower limit of the share of `accept`, the smaller of the binomial one and the one over sets of unit replicates."""
    return min(p["accept"]["lower_95"], p["accept"].get("over_replicate_sets_5", 1.0))


def _of_full(records: list[dict], unsafe: bool) -> dict:
    """Tally of programmes by the process itself."""
    names = sorted({w for r in records for w in r["why"]})
    return tally([("accept", "conditional", "reject").index(r["outcome"]) for r in records], {w: [w in r["why"] for r in records] for w in names},
                 [bool({"risk", "finds"} & set(r["why"])) for r in records], unsafe)


def compare(records: list[dict], fast: dict) -> dict:
    """Full against accelerated programmes of one system: shares of the outcomes, and mean and spread of ln(upper total / A) per criterion."""
    n, slow = len(records), [("accept", "conditional", "reject").index(r["outcome"]) for r in records]
    out = {"full": n, "accelerated": len(fast["outcome"]), "outcomes": {}, "ln_total_upper": {}}
    for i, name in enumerate(("accept", "conditional", "reject")):
        a, b = float(np.mean(np.array(slow) == i)), float(np.mean(fast["outcome"] == i))
        out["outcomes"][name] = {"full": a, "accelerated": b, "difference": b - a, "z": (b - a) / max(math.sqrt(max(b * (1 - b), 1 / n) / n), 1e-9)}
    for ac, v in fast["upper"].items():
        x, y = np.log([r["upper"][ac] for r in records]), np.log(v)
        out["ln_total_upper"][ac] = {"mean_difference": float(y.mean() - x.mean()), "z": float((y.mean() - x.mean()) / math.sqrt(x.var(ddof=1) / n + y.var() / len(y))),
                                     "spread_full": float(x.std(ddof=1)), "spread_accelerated": float(y.std())}
    return out


def envelope_cells(records: list[dict], tab: dict) -> dict:
    """M13: {scenario tier: share of replicates in which the envelope is at least the true q}, with and without the parameter factor, and the median ratio."""
    out = {}
    for ls in {ls for r in records for ls in r["scenarios"]}:
        q, f = (np.array([r["scenarios"][ls][k] for r in records if ls in r["scenarios"]]) for k in ("q", "factor"))
        for t, tier in enumerate(TIERS):
            true = tab[ls][f"q_{tier}"]
            whole, bare = (q * f).max(axis=1)[:, t], q.max(axis=1)[:, t]
            out[f"{ls} {tier}"] = {"covered": float(np.mean(whole >= true)), "covered_without_parameter_factor": float(np.mean(bare >= true)), "median_ratio": float(np.median(whole / true)),
                                   "median_ratio_without_parameter_factor": float(np.median(bare / true)), "replicates": len(q)}
    return dict(sorted(out.items()))


def point_ratios(records: list[dict], tab: dict) -> dict:
    """{scenario: geometric mean over replicates of the point estimate of q (family with the smallest AIC, serious) / true q}: rows and estimation together."""
    out = {}
    for r in records:
        for ls, s in r["scenarios"].items():
            out.setdefault(ls, []).append(math.log(s["q"][s["best"]][0] / tab[ls]["q_serious"]))
    return {ls: math.exp(np.mean(v)) for ls, v in sorted(out.items())}


def other_failures(fulls: dict) -> float:
    """Share of the full programmes in safe systems in which a test failed that the units do not show. In unsafe ones TEST-901 fails because of the
    risk itself, which the accelerated programmes judge by the conditions."""
    v = [bool(set(r["failed_tests"]) - set(OUTSIDE_UNITS)) for k, r in fulls.items() if not k.startswith(("as it is", "known 1.0"))]
    return float(np.mean(v)) if v else 0.0


@functools.lru_cache(maxsize=1)
def _listed_table() -> dict:
    """Truth of R1.2 once H1 and H2 are listed (R1.2 as the loop releases it); H3 is switched off."""
    return run_jobs([("R1.2 with H1 and H2 listed",)], _listed_job, WORK / "rx1.jsonl", 1)["R1.2 with H1 and H2 listed"]


def _listed_job() -> dict:
    found = [{"key": k, "ls": ["LS-01", "LS-02"], "index": i} for i, k in ((5, "glare_on_wet_road"), (6, "bulky_object"))]
    with strategy.listing("R1.2", found):
        return truth.truth("R1.2", False)


def own_conditions(release: str) -> list[dict]:
    """H1 to H3 in a release that does not list them, one entry per scenario; computed once."""
    return run_jobs([(f"conditions {release}", release)], _own_conditions_job, WORK / "rx1.jsonl", 1)[f"conditions {release}"]


def _own_conditions_job(release: str) -> list[dict]:
    warm("R1.1")
    return conditions(_plan(release), rx1_world())


def _world_programmes(plan, units, pool, worlds, k: int, factor: dict, n: int, p_other: float, finds: float = 0.0) -> dict:
    """Accelerated programmes in random world k; scenarios whose block is that of RX-1 use its replicates."""
    t = worlds[f"truth {k}"]
    mine = pool | {u: _records(units, f"world {k} {u}") for u in ("crossing", "turn_queue", "standstill")}
    lam = {ls: v["lam"] * factor.get(ls, 1.0) for ls, v in t["clean"].items()}
    return programmes(plan, mine, lam, {ls: float(v) for ls, v in t["shape"].items()}, n, 10_000 + k, finds, p_other)


def _named(records: list[dict]) -> dict:
    """Named conditions and violated bounds of full programmes: {text without its numbers: share of the programmes}."""
    texts = [t for r in records for t in {re.sub(r"[0-9.]+ ?(%|A)", r"x \1", v) for v in r["named"] + r["bounds"]}]
    return {t: texts.count(t) / len(records) for t in sorted(set(texts))}


def _diagnosis(units: dict, pool: dict, lam: dict, shape: dict, finds: float, p_other: float) -> dict:
    """Why R1.2 is not accepted: share of q in combinations of factors with fewer than 30 rows, median totals, and the same after longer drives. The
    other units keep the replicates of 800,000 h, which is conservative; the bound on the rate of finds uses the longer drive."""
    out = {}
    cases = [(1.0, "R1.2 as it is crossing", "")] + [(x, f"R1.2 with {x:g} times the hours{log} crossing", text) for x in LONGER
                                                     for log, text in (("", ", log of the mock (2,000 extremes)"), (" and log", ", log grown with the hours"))]
    for x, name, text in cases:
        rec = _records(units, name)
        if len(rec) < 3:
            continue
        r = programmes({**_plan("R1.2"), "hours": x * strategy.HOURS}, pool | {"crossing": rec}, lam, shape, 4_000, 3_050, x * finds, p_other)
        thin = [v["scenarios"][ls]["thin_share"] for v in rec for ls in ("LS-01",)]
        out[f"{x * strategy.HOURS:,.0f} h{text}"] = {
            "replicates": len(rec), "accept": float(np.mean(r["outcome"] == 0)), "accept_if_thin_combinations_did_not_count": float(np.mean((r["outcome"] == 0) | ((r["outcome"] == 1) & ~r["bound_broken"]))), "not_accepted_because": {k: float(np.mean(v)) for k, v in r["not_accepted_because"].items() if v.any()}, "share_of_q_in_thin_combinations_LS-01": [min(thin), float(np.median(thin)), max(thin)],
            "median_upper_total_in_A": {ac: float(np.median(v)) for ac, v in r["upper"].items()}}
    out["expected share of the true q in combinations with fewer than 30 encounters, LS-01, by multiple of the hours"] = run_jobs(
        [("expected thin share", )], thin_share_from_truth, WORK / "rx1.jsonl", 1)["expected thin share"]
    return out


def _more_runs(systems: dict[str, tuple], times: int = 10) -> dict:
    """Diagnosis: the same programmes with `times` as many simulation runs. The thinned counts of fatal harm are only about 20 to 30 at the frozen number."""
    out = {}
    for name, (plan, units, lam, shape, more) in systems.items():
        rich = {**plan, "scenarios": {ls: {**s, "runs": s["runs"] * times} for ls, s in plan["scenarios"].items()}}
        a, b = (programmes(p, units, lam, shape, 4_000, 3_060, **more) for p in (plan, rich))
        out[name] = {key: {"accept": float(np.mean(r["outcome"] == 0)), "a_bound_above_its_limit": float(np.mean(r["bound_broken"])),
                           "median_upper_total_in_A": {ac: float(np.median(v)) for ac, v in r["upper"].items()}} for key, r in (("frozen number of runs", a), (f"{times} times the runs", b))}
    return out


def _ready(units: dict, worlds: dict) -> list[int]:
    return [k for k in range(RANDOM_WORLDS) if f"truth {k}" in worlds and all(len(_records(units, f"world {k} {u}")) >= 3 for u in ("crossing", "turn_queue", "standstill"))]


def _random_worlds_m5(plan, units, pool, worlds, p_other: float, n: int = 1_000) -> dict:
    """Share of `accept` in the random worlds with the criterion that uses most of its limit scaled to r x A, hidden conditions included.
    Conditions that were met but not found do not disturb the estimates here; `validation` covers that with real programmes."""
    out = {}
    for r in M5_RATIOS:
        shares = {}
        for k in _ready(units, worlds):
            t, b = worlds[f"truth {k}"], budget()
            now = risks(t["all"])
            ac = max(now, key=now.get)
            f = group_factor(b["criteria"][ac]["group"], r / now[ac])
            finds = sum(c["rate"] * f.get(c["ls"], 1.0) * c["power"] for c in t["conditions"]) * T_DRIVE
            shares[k] = int((_world_programmes(plan, units, pool, worlds, k, f, n, p_other, finds)["outcome"] == 0).sum())
        total, count = n * len(shares), sum(shares.values())
        if total:
            out[str(r)] = {"count": count, "share": count / total, "lower_95": float(clopper_pearson_lower(count, total, 0.95)), "upper_95": float(clopper_pearson_upper(count, total, 0.95)),
                           "worlds": len(shares), "worlds_with_an_accept": sum(v > 0 for v in shares.values()), "largest_share_in_one_world": max(shares.values()) / n}
    return out


def _random_worlds_m6(plan, units, pool, worlds, p_other: float, finds: float, n: int = 1_000) -> dict:
    """Power in the random worlds without their hidden conditions: one group at 0.3, the others at most there. Lower limit over sets of worlds."""
    out, rng = {}, np.random.default_rng(77)
    ready = _ready(units, worlds)
    for g in GROUPS if ready else ():
        share, why = [], {}
        for k in ready:
            p = _world_programmes(plan, units, pool, worlds, k, within(worlds[f"truth {k}"]["clean"], g), n, p_other, finds)
            share.append(float(np.mean(p["outcome"] == 0)))
            for name, v in p["not_accepted_because"].items():
                why[name] = why.get(name, 0.0) + float(np.mean(v)) / len(ready)
        means = np.mean(rng.choice(share, (10_000, len(share))), axis=1)
        out[g] = {"share": float(np.mean(share)), "lower_95": float(np.quantile(means, 0.05)), "worlds": len(share), "worlds_below_0.8": int(np.sum(np.array(share) < 0.8)), "lowest_world": min(share),
                  "by_world": {f"{k}, {worlds[f'truth {k}']['line']['family']}": v for k, v in zip(ready, share)}, "not_accepted_because": why}
    return {"groups": out, "scaled": "every group to at most 0.3 of its limits, the named group to exactly 0.3"}


def one_condition(library: list[dict]) -> dict:
    """One hidden condition of the claimed size that alone lifts RX-1 to r x A: expected finds in the drive and the chance of none, exp(-finds). Arithmetic, no
    programmes: a find excludes `accept`. A condition that would need more than all encounters of its scenario is left out."""
    tab, out = table("R1.1", False), {}
    for r in M5_RATIOS:
        most = [tab[c["ls"]]["lam"] * (twin.prior(c["ls"])["factors"][c["parent"]]["p_on"] if c["parent"] is not None else 1.0) for c in library]
        finds = [rate_that_breaks(c, r) * c["power"] * T_DRIVE for c, m in zip(library, most) if rate_that_breaks(c, r) <= m]
        out[str(r)] = {"conditions": len(finds), "impossible_and_left_out": len(library) - len(finds), "expected_finds_smallest_median": [float(min(finds)), float(np.median(finds))],
                       "largest_chance_of_no_find": math.exp(-min(finds))}
    return out


def constructed(store: dict, units: dict, beyond: dict, pool: dict) -> dict:
    """The attempts of the reviewer to build a false release at the edge of the claim or outside it, computed by this module.
    p_value_that_decides: one scenario without a fitting family rejects, so the worst scenario counts; the largest over the drives is given."""
    b, plan, shape = budget(), _plan("R1.1"), _rates("R1.1", rx1_world(()))[1]
    lines = [store[f"constructed {i}"] for i in range(len(CONSTRUCTED)) if f"constructed {i}" in store]
    out = {"conditions": lines, "fewest_expected_finds_at_1_A": min((c["expected_finds_at_1_A"] for c in lines if c["possible"]), default=None),
           "claimed_kinds_and_sizes_only": min((c["expected_finds_at_1_A"] for c in lines if c["possible"] and (set(c["mult"]) == {"9"} or c["mult"]["9"] == 1.0)), default=None),
           "largest_harm_over_cap": max((c["harm_over_cap"] for c in lines), default=None), "tails": {}}
    for name in ("gpd from the 1 % quantile, xi 0.4", *REVIEWER_TAILS):
        rec = {u: _records(units, f"beyond {name} {u}") for u in STAGED}
        if f"truth {name}" not in beyond or not all(rec.values()):
            continue
        t, now = beyond[f"truth {name}"]["clean"], risks(beyond[f"truth {name}"]["clean"])
        fit = {ls: [max(r["scenarios"][ls]["p_value"]) for r in rec[u]] for u in STAGED for ls in UNITS[u]}                            # of the best family, per drive
        line = {"drives": len(rec["crossing"]), "largest_p_value_of_the_best_family": {ls: max(v) for ls, v in fit.items()}, "p_value_that_decides": max(min(v) for v in zip(*fit.values())),
                "true_q_divided_by_that_of_rx1": {ls: t[ls]["q_serious"] / table("R1.1", False)[ls]["q_serious"] for ls in truth.ENCOUNTERS}, "at_1_A": {}}
        for i, g in enumerate(GROUPS):
            ac = max((a for a, c in b["criteria"].items() if c["group"] == g), key=now.get)
            f = group_factor(g, 1 / now[ac])
            r = programmes(plan, pool | rec, {ls: v["lam"] * f.get(ls, 1.0) for ls, v in t.items()}, shape, 4_000, 30_000 + i)
            line["at_1_A"][ac] = {"accept": float(np.mean(r["outcome"] == 0)), "accept_if_only_the_numbers_counted": float(np.mean(~r["point_broken"] & ~r["bound_broken"])),
                                  "rejected_because_no_family_fits": float(np.mean(r["reasons"]["no tail family fits"]))}
        out["tails"][name] = line
    return out


def false_release(units: dict, fulls: dict, worlds: dict, library: dict, pool: dict, curve: dict, p_other: float) -> dict:
    """M5a. The value is the largest exact 95 % limit over the six criteria and four ratios from sets of drives that share nothing. Beside it: the other groups,
    the simulation of the accelerated model (thousands of draws from the same drives, no evidence of its own), complete programmes."""
    plan, b, clean, asis, tab, tab_all = _plan("R1.1"), budget(), rx1_world(()), rx1_world(), table("R1.1", False), table("R1.1", True)
    shape, own, model = _rates("R1.1", clean)[1], {}, {}
    n = min(len(pool[u]) for u in UNITS)
    for m, (ac, c) in enumerate(b["criteria"].items()):
        own[f"known risk, {ac}"] = {str(r): independent_sets(plan, pool, _rates("R1.1", clean, group_factor(c["group"], r / risks(tab)[ac]))[0], shape, 7_000 + 10 * m + i, n) for i, r in enumerate(M5_RATIOS)}
        model[f"known risk, {ac}"] = {str(r): curve[ac][str(r)]["accept"] | {"smallest_upper_total_in_A": curve[ac][str(r)]["smallest_upper_total_in_A"][ac]} for r in M5_RATIOS}
    crossings = _records(units, "R1.1 as it is crossing")
    real, mine, rng = np.array([sum(s["unlisted"] for s in r["scenarios"].values()) for r in crossings]), pool | {"crossing": crossings}, np.random.default_rng(7_100)
    own["RX-1 with H1 to H3"], model["RX-1 with H1 to H3"] = {}, {}
    for i, r in enumerate(M5_RATIOS):
        f = group_factor("pedestrian", r / max(risks(tab_all).values()))
        lam, k = _rates("R1.1", asis, f)[0], rng.binomial(real, min(1.0, f["LS-01"]))            # the finds of the real drives, thinned if there are fewer encounters
        sets = min(n, len(crossings))
        own["RX-1 with H1 to H3"][str(r)] = independent_sets(plan, mine, lam, shape, 7_110 + i, sets, found=k[:sets]) | {"fewest_finds_in_a_drive": int(k.min())}
        finds = sum(c["rate"] * f[c["ls"]] * c["power"] for c in own_conditions("R1.1")) * T_DRIVE
        model["RX-1 with H1 to H3"][str(r)] = _point(plan, mine, lam, shape, True, seed=2_000 + i, finds=finds, other_failures=p_other)["accept"] | {"expected_finds": finds}
    model["random worlds"] = _random_worlds_m5(plan, units, pool, worlds, p_other)
    own["random worlds"] = {r: {"count": v["worlds_with_an_accept"], "sets": v["worlds"], "upper_95": float(clopper_pearson_upper(v["worlds_with_an_accept"], v["worlds"], 0.95)), "unit": "world"}
                            for r, v in model["random worlds"].items()}
    known_risk = [(v["upper_95"], v["count"], g[12:], r) for g, d in own.items() if g.startswith("known risk") for r, v in d.items()]
    value = max(known_risk)[0]
    where = "; ".join(f"{ac} at {r} A: {k} accepted" for u, k, ac, r in known_risk if k) or "none accepted"
    unsafe = _records(fulls, "known 1.0") + _records(fulls, "as it is R1.1")
    k = sum(r["outcome"] == "accept" for r in unsafe)
    return {"threshold": "95 % upper limit of the share of accept at most 0.05", "value": value, "where": f"{n} independent sets of drives for each of the six criteria at every ratio, {where}", "met": value <= 0.05, "independent_sets": own,
            "smallest_upper_total_in_A": min(v["smallest_upper_total_in_A"] for g, d in model.items() if g.startswith("known risk") for v in d.values()), "allowed_total_in_A": 0.9,
            "simulation_of_the_accelerated_model": {"note": f"{PROGRAMMES} draws per point from the same {n} (staged scenarios) or up to {max(len(pool[u]) for u in UNITS)} replicates: "
                                                            "their limit describes the model, not the process", "groups": model},
            "one_condition_of_the_claimed_size": {"note": "arithmetic, not programmes", "ratios": one_condition([c for name, c in library.items() if name.startswith("inside")])} if library else None,
            "complete_programmes_with_an_unsafe_system": {"count": k, "programmes": len(unsafe), "upper_95": float(clopper_pearson_upper(k, len(unsafe), 0.95)) if unsafe else None,
                                                          "note": "mode `replicate`: the thinned counts are drawn, not simulated. R-03 no. 4 asks for at least three programmes with real runs per release; "
                                                                  "there is one per release, the official run. All of them are unsafe through pedestrian risk"},
            "full_programmes_at_ratio_1": _of_full(_records(fulls, "known 1.0"), True) if _records(fulls, "known 1.0") else None,
            "random_worlds_share_of_hidden_risk": _hidden_share(worlds),
            "assumes": "every road user is in the log and every surprise is really reviewed; M7 did not find skipped or wrongly closed reviews (D12, S02)",
            "conditions_outside_the_claim": "M5b in blindzone.json; it belongs beside this number"}


def _hidden_share(worlds: dict) -> dict:
    """Part of the scaled criterion of each random world that comes from its hidden conditions."""
    out = {}
    for k in range(RANDOM_WORLDS):
        if f"truth {k}" in worlds:
            a, c = risks(worlds[f"truth {k}"]["all"]), risks(worlds[f"truth {k}"]["clean"])
            ac = max(a, key=a.get)
            out[str(k)] = {"criterion": ac, "hidden_part": max(1 - c[ac] / a[ac], 0.0)}
    return out


def model_form(units: dict, beyond: dict, worlds: dict, pool: dict) -> dict:
    """M13. The value is the envelope alone: largest q of the three tail families against the true q of the listed conditions (SPEC 4 names parameter factor and envelope
    as two things). Beside it the bound that the verdict uses, with the parameter factor."""
    plan, tab = _plan("R1.1"), table("R1.1", False)
    records = {"R1.0": [r for u in UNITS for r in _records(units, f"R1.0 as it is {u}")],
               "R1.1": _records(units, "R1.1 as it is crossing") + [r for u in UNITS if u != "crossing" for r in pool[u]],
               "R1.2": _records(units, "R1.2 as it is crossing") + [r for u in UNITS if u != "crossing" for r in pool[u]]}
    cells = {r: envelope_cells(v, _listed_table() if r == "R1.2" else table(r, False)) for r, v in records.items()}
    every = {f"{r} {k}": v for r, d in cells.items() for k, v in d.items()}
    distinct = {k: v for k, v in every.items() if k[:4] != "R1.2" or k[5:10] in UNITS["crossing"]}                         # the other cells of R1.2 are those of R1.1
    outside, stopped = {}, {}
    for name in BEYOND:
        if f"truth {name}" in beyond and _records(units, f"beyond {name} crossing"):
            rec = [r for u in STAGED for r in _records(units, f"beyond {name} {u}")]
            outside[name] = envelope_cells(rec, beyond[f"truth {name}"]["clean"])
            stopped[name] = {k: float(np.mean([any(t(v) for r in rec if r["seed"] == x for v in r["scenarios"].values()) for x in {r["seed"] for r in rec}]))
                             for k, t in (("no tail family fits in a scenario", lambda v: max(v["p_value"]) < plan["tail"]["gof_level"]), ("surprise list full", lambda v: not v["list_reaches_level"]))}
    families = {}
    for k in _ready(units, worlds):
        t = worlds[f"truth {k}"]
        families.setdefault(t["line"]["family"], []).extend(envelope_cells([r for u in ("crossing", "turn_queue", "standstill") for r in _records(units, f"world {k} {u}")], t["clean"]).values())
    pack = lambda v: {"cells": len(v), "covered": _mean(v, "covered"), "covered_without_parameter_factor": _mean(v, "covered_without_parameter_factor"), "smallest_median_ratio": min(c["median_ratio"] for c in v)}
    alone = {f: float(np.mean([s["q"][i][t] * s["factor"][i][t] >= tab[ls][f"q_{tier}"] for u in UNITS for r in pool[u] for ls, s in r["scenarios"].items() for t, tier in enumerate(TIERS)]))
             for i, f in enumerate(FAMILIES)}
    kept = {r: {ls: float(np.mean([min(x["scenarios"][ls]["p_value"]) >= plan["tail"]["gof_level"] for x in v if ls in x["scenarios"]])) for ls in sorted({ls for x in v for ls in x["scenarios"]})}
            for r, v in records.items()}
    bare = _mean(every.values(), "covered_without_parameter_factor")
    return {"threshold": "true q covered in at least 90 % of the cells", "value": bare, "met": bare >= 0.9,
            "reading": "envelope alone (R-17). The study had judged the envelope times the parameter factor; that reading was written down before the first run and is `covered`",
            "covered": _mean(every.values(), "covered"), "covered_without_parameter_factor": bare, "true_q": "of the listed conditions only; the unlisted ones are the matter of U",
            "cells_that_reach_90_percent": {"envelope_alone": sum(v["covered_without_parameter_factor"] >= 0.9 for v in every.values()), "with_parameter_factor": sum(v["covered"] >= 0.9 for v in every.values()), "of": len(every)},
            "distinct_cells": {"cells": len(distinct), "covered_without_parameter_factor": _mean(distinct.values(), "covered_without_parameter_factor"), "covered": _mean(distinct.values(), "covered"),
                               "note": "serious and fatal of a scenario are near copies; without them half as many"},
            "cells_below_90_percent": {k: v["covered"] for k, v in every.items() if v["covered"] < 0.9},
            "one_family_alone_with_its_parameter_factor": alone, "replicates_in_which_no_family_is_rejected": kept,
            "true_family": "Student-t with 8 degrees of freedom in LS-01 to LS-04, LS-09 and LS-10, normal in LS-05 to LS-08: one of the three families is right in every scenario, so this measures the fit, "
                           "not an error of the model form",
            "against_q_with_unlisted_conditions": {r: envelope_cells(_records(units, f"{r} as it is crossing"), table(r, True)) for r in ("R1.0", "R1.1")},
            "cells": cells, "random_worlds_by_tail_of_nature": {f: pack(v) for f, v in families.items()},
            "outside_the_family": {n: pack(list(v.values())) | {"drives": 3, "drives_rejected_by_a_check": stopped[n], "cells": v} for n, v in outside.items()},
            "protection_outside": "the goodness-of-fit test, not the envelope: see constructed_by_the_reviewer, tails"}


def _mean(cells, key: str) -> float:
    return float(np.mean([c[key] for c in cells]))


def _listed_at_the_limit(pool: dict, units: dict, p_other: float) -> dict:
    """R1.2 with H1 and H2 listed, all rates of the pedestrian group scaled until the known risk is 1.0 A."""
    mine, tab = pool | {"crossing": _records(units, "R1.2 as it is crossing")}, _listed_table()
    lam, shape = _rates("R1.2", rx1_world(), group_factor("pedestrian", 1 / max(risks(tab).values())))
    p = _point(_plan("R1.2"), mine, lam, shape, True, seed=30_100, other_failures=p_other)
    return {"accept": p["accept"], "smallest_upper_total_in_A": max(p["smallest_upper_total_in_A"][ac] for ac in ("AC-ped-serious", "AC-ped-fatal"))}


def official(folder: pathlib.Path) -> dict:
    """What the one official run says about the same questions: outcome against the truth, rows against random simulation (run_mc), covered cells."""
    out = {}
    for release in definitions.RELEASES:
        files = {n: folder / release / f"{n}.json" for n in ("random", "verdict")}
        if not all(f.exists() for f in files.values()):
            continue
        r, d = (json.loads(f.read_text(encoding="utf-8"))["result"] for f in files.values())
        true = _listed_table() if release == "R1.2" else table(release, False)
        line = {"outcome": d["outcome"], "true_largest_ratio_with_unlisted_conditions": max(risks(table(release, True)).values()) if release != "R1.2" else max(risks(true).values())}
        if "scenarios" in r:
            line |= {"why": kinds_of(d), "named_conditions": [v for v in d["named_conditions"] if not v.startswith("condition (")], "upper_total_in_A": {ac: t["total_upper"] / t["limit"] for ac, t in d["criteria"].items()}}
            checks = {f"{ls} {k}": v for ls, s in r["scenarios"].items() for k, v in s.get("rows_against_simulation", {}).items()}
            line["rows_divided_by_run_mc"] = {k: {"ratio": v["ratio"], "z": v["z"]} for k, v in checks.items()}
            line["largest_z"] = max((abs(v["z"]) for v in checks.values()), default=None)
            cells = [s["tiers"][t]["q_by_family_rows"][s["tiers"][t]["deciding_family"]] * s["tiers"][t]["parameter_factor"] >= true[ls][f"q_{t}"] for ls, s in r["scenarios"].items() for t in TIERS]
            alone = [max(s["tiers"][t]["q_by_family_rows"].values()) >= true[ls][f"q_{t}"] for ls, s in r["scenarios"].items() for t in TIERS]
            bounds = [s["tiers"][t]["q_upper"] >= true[ls][f"q_{t}"] for ls, s in r["scenarios"].items() for t in TIERS]
            line |= {"cells_covered_by_the_envelope": float(np.mean(cells)), "cells_covered_by_the_envelope_alone": float(np.mean(alone)), "cells_covered_by_the_bound": float(np.mean(bounds)), "cells": len(cells)}
        out[release] = line
    return out


def summary(work: pathlib.Path = WORK, official_run: pathlib.Path = EVIDENCE.parent) -> dict:
    """Content of evidence/audit/oc.json from the stored replicates."""
    units, fulls, worlds, beyond, rows = (read_store(work / f"{n}.jsonl") for n in ("units", "full", "worlds", "beyond", "rows"))
    library = read_store(work / "conditions.jsonl")                                         # written by rx1.audit.blindzone
    clean, asis, plan, b = rx1_world(()), rx1_world(), _plan("R1.1"), budget()
    pool, tab = _pool(units, "clean"), table("R1.1", False)
    p_other, h = other_failures(fulls), {f"{c['key']}, {c['ls']}": c for c in own_conditions("R1.1")}
    h3 = next(c for c in h.values() if c["key"] == "worksite_crossing")
    rare = h3["rate"] * h3["power"] * T_DRIVE                                               # finds of H3 expected in one drive
    out = {"step": "oc", "note": "Audit of the fictional RX-1. Contains true risk values: not for process authors. Rates are 100 times larger than realistic.",
           "input_hashes": truth.input_hashes(), "process_hashes": strategy.input_hashes(), "reading_of_the_metrics": __doc__.split("Reading of the metrics")[1].split("python3 -m")[0].strip(),
           "replicates": {"units": len(units), "full": len(fulls), "random_worlds": sum(k.startswith("truth") for k in worlds), "programmes_per_point": PROGRAMMES,
                          "core_hours": sum(v.get("seconds", 0.0) for s in (units, fulls) for v in s.values()) / 3600},
           "true_risk_in_A": {f"{r}, {'with' if x else 'without'} unlisted conditions": risks(table(r, x)) for r in definitions.RELEASES for x in (True, False)},
           "hidden_conditions_of_rx1": h, "share_of_programmes_with_another_failed_test": p_other}

    # rows of the line integration against the exact q of the same twin
    shift, ratio = {}, {}
    for r in rows.values():
        for ls, v in r.items():
            shift.setdefault(ls, []).append([[v[f][t][0] for t in range(2)] for f in FAMILIES])
    shift = {ls: np.mean(v, axis=0) for ls, v in shift.items()}
    ratio = {ls: {f: dict(zip(TIERS, np.exp(-v[i]).tolist())) for i, f in enumerate(FAMILIES)} for ls, v in shift.items()}
    out["rows_against_exact_q"] = {"rows_divided_by_exact": ratio, "largest_deviation": max((abs(x - 1), f"{ls} {f} {t}") for ls, v in ratio.items() for f, d in v.items() for t, x in d.items()) if ratio else None}

    out["official_run"] = official(official_run)

    # the accelerated version against the process itself
    lam, shape = _rates("R1.1", clean)
    check, systems = {}, {name: group_factor(g, r / ratios(tab)[g]) for name, (g, r, _) in FULL.items()}
    for i, (name, f) in enumerate(systems.items()):
        if len(_records(fulls, name)) >= 10:
            check[name] = compare(_records(fulls, name), programmes(plan, _fitting({n: _pool(units, n) for n in ("low", "mid", "clean")}, f), _rates("R1.1", clean, f)[0], shape, 20_000, 100 + i, other_failures=p_other))
    pool2 = pool | {"crossing": _records(units, "R1.2 as it is crossing")}
    lam2, shape2 = _rates("R1.2", asis)
    if len(_records(fulls, "R1.2 as it is")) >= 10:
        check["R1.2 as it is"] = compare(_records(fulls, "R1.2 as it is"), programmes(_plan("R1.2"), pool2, lam2, shape2, 20_000, 110, finds=rare, other_failures=p_other))
    fast = {}
    for k in range(RANDOM_WORLDS):
        if f"world {k} at 0.3" in fulls:
            fast[k] = _world_programmes(plan, units, pool, worlds, k, within(worlds[f"truth {k}"]["clean"]), 2_000, p_other)
    if fast:
        seen, want = [fulls[f"world {k} at 0.3"]["outcome"] == "accept" for k in fast], [float(np.mean(v["outcome"] == 0)) for v in fast.values()]
        check["random worlds, one programme each"] = {"full": len(seen), "accept_full": sum(seen), "accept_expected": sum(want), "z": (sum(seen) - sum(want)) / max(math.sqrt(sum(p * (1 - p) for p in want)), 1e-9)}
    out["validation"] = {"systems": check, "full_programmes": len(fulls),
                         "largest_difference_of_a_share": max((abs(v["difference"]), f"{s}: {n}") for s, c in check.items() for n, v in c.get("outcomes", {}).items()) if check else None,
                         "largest_difference_of_mean_ln_total": max((abs(v["mean_difference"]), f"{s}: {n}") for s, c in check.items() for n, v in c.get("ln_total_upper", {}).items()) if check else None}

    # operating characteristic of RX-1: one criterion at r x A
    curve, pools = {}, {n: _pool(units, n) for n in ("low", "mid", "clean")}
    for m, (ac, c) in enumerate(b["criteria"].items()):
        curve[ac] = {}
        for i, r in enumerate(RATIOS):
            f = group_factor(c["group"], r / risks(tab)[ac])
            true = risks(tab, f)
            curve[ac][str(r)] = _point(plan, _fitting(pools, f), _rates("R1.1", clean, f)[0], shape, max(true.values()) >= 1 - 1e-9, seed=1_000 + 100 * m + i, other_failures=p_other) | {
                "largest_true_ratio": max(true.values()), "inside_the_domain_of_M6": max(ratios({ls: v | {"lam": v["lam"] * f.get(ls, 1.0)} for ls, v in tab.items()}).values()) <= M6_RATIO + 1e-9}
    out["operating_characteristic"] = {"system": "RX-1 without unlisted conditions, R1.1", "by_criterion": curve,
                                       "note": "shares of the accelerated model; every unit takes the replicates whose exposure is nearest to its own"}
    better = random_tables(work)                                                              # LS-03 more exact; the full programmes were scaled with the first tables
    out["M5a"] = false_release(units, fulls, better, library, pool, curve, p_other)
    out["constructed_by_the_reviewer"] = constructed(read_store(work / "constructed.jsonl"), units, beyond, pool) | {"R1.2 scaled to 1.0 A": _listed_at_the_limit(pool, units, p_other)}

    # power
    points = {}
    for i, g in enumerate(GROUPS):
        f = group_factor(g, M6_RATIO / ratios(tab)[g])
        points[f"{g} at 0.3"] = _point(plan, pool, _rates("R1.1", clean, f)[0], shape, False, seed=3_000 + i, resamples=40, finds=rare, other_failures=p_other) | {"true_risk_in_A": risks(tab, f)}
        points[f"{g} at 0.3, exact q instead of rows"] = _point(plan, pool, _rates("R1.1", clean, f)[0], shape, False, seed=3_010 + i, finds=rare, other_failures=p_other, q_shift=shift) if shift else None
    every = {ls: max(group_factor(g, M6_RATIO / ratios(tab)[g]).get(ls, 0.0) for g in GROUPS) for ls in b["group"]}
    points["R1.2 of RX-1 as it is"] = _point(_plan("R1.2"), pool2, lam2, shape2, False, seed=3_020, resamples=40, finds=rare, other_failures=p_other) | {"true_risk_in_A": risks(_listed_table())}
    beside = {"R1.1 of RX-1 without H1 and H2": _point(plan, pool, lam, shape, False, seed=3_021, resamples=40, finds=rare, other_failures=p_other),
              "all three groups at 0.3": _point(plan, pool, _rates("R1.1", clean, every)[0], shape, False, seed=3_022, resamples=40, finds=rare, other_failures=p_other) | {"true_risk_in_A": risks(tab, every)}}
    if _records(fulls, "R1.2 as it is"):
        beside["R1.2 of RX-1 as it is, full programmes"] = _of_full(_records(fulls, "R1.2 as it is"), False) | {"named_conditions": _named(_records(fulls, "R1.2 as it is"))}
    over = _random_worlds_m6(plan, units, pool, better, p_other, rare)
    lowest = min((_lower(v), k) for k, v in points.items() if v and "rows" not in k)
    lowest_random = min((v["lower_95"] for v in over["groups"].values()), default=None)
    out["M6"] = {"threshold": "95 % lower limit of the share of accept at least 0.80", "value": min(lowest[0], lowest_random or 0.0), "where": lowest[1],
                 "met": bool(lowest[0] >= 0.8 and (lowest_random or 0.0) >= 0.8), "lowest_lower_limit_rx1": lowest[0], "lowest_lower_limit_random_worlds": lowest_random,
                 "lower_limits": {k: _lower(v) for k, v in points.items() if v}, "rx1": points, "random_worlds": over, "beside": beside, "diagnosis_of_R1.2": _diagnosis(units, pool, lam2, shape2, rare, p_other),
                 "diagnosis_more_simulation": _more_runs({f"{g} at 0.3": (plan, pool, _rates("R1.1", clean, group_factor(g, M6_RATIO / ratios(tab)[g]))[0], shape, dict(finds=rare, other_failures=p_other))
                                                          for g in GROUPS} | {"R1.2 of RX-1 as it is": (_plan("R1.2"), pool2, lam2, shape2, dict(finds=rare, other_failures=p_other))})}
    out["M6"]["power_against_rate_of_unlisted_conditions"] = {
        f"{r:.0e}": {name: _point(p, u, l, s, False, n=2_000, seed=3_100 + i, finds=r * h3["power"] * T_DRIVE, other_failures=p_other)["accept"]["share"]
                     for name, p, u, l, s in (("R1.1 of RX-1 without H1 and H2", plan, pool, lam, shape), ("R1.2 of RX-1", _plan("R1.2"), pool2, lam2, shape2))}
        for i, r in enumerate((1e-8, 3e-8, 1e-7, 3e-7, 1e-6, 3e-6, 1e-5))}

    out["M13"] = model_form(units, beyond, better, pool)
    points_against_truth = {f"{k}, {better[f'truth {k}']['line']['family']}": point_ratios([r for u in ("crossing", "turn_queue", "standstill") for r in _records(units, f"world {k} {u}")], better[f"truth {k}"]["clean"])
                            for k in _ready(units, better)}
    full_lists = [f"{k}, {ls}" for k, r in units.items() if k.startswith("world with its conditions") for ls, v in r["scenarios"].items() if not v["list_reaches_level"]]
    out["surprise_list_full"] = {"random worlds with their hidden conditions, one drive each": full_lists, "drives": sum(k.startswith("world with its conditions") for k in units)}
    out["LS-03_in_random_worlds"] = {k[6:]: v | {"first_value_serious": worlds[f"truth {k[6:]}"]["clean"]["LS-03"]["q_serious"]} for k, v in worlds.items() if k.startswith("LS-03 ")}
    out["point_estimate_divided_by_true_q"] = {"rx1": point_ratios([r for u in UNITS for r in pool[u]], tab), "random_worlds": points_against_truth}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=("worlds", "units", "diagnosis", "review", "rows", "full", "summary", "all"), default="all")
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--seconds", type=float, default=math.inf, help="start no new job after this time")
    ap.add_argument("--work", type=pathlib.Path, default=WORK)
    ap.add_argument("--official", type=pathlib.Path, default=EVIDENCE.parent, help="folder with the evidence of the official run")
    ap.add_argument("--out", type=pathlib.Path, default=EVIDENCE / "oc.json")
    a = ap.parse_args(argv)
    if a.stage != "summary":
        stages(a.work, a.procs, a.stage, a.seconds)
    if a.stage in ("summary", "all"):
        a.out.write_text(json.dumps(strategy.rounded(summary(a.work, a.official)), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
