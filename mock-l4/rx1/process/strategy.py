"""Clause 9: everything that is fixed before the confirmatory drive, and the hash that keeps it fixed.

plan(release, attempt, listed_findings, seed) computes the numbers of workproducts/cl09_strategy.yaml: budgets, error shares,
runs, surprise levels, seeds. freeze(plan) is the SHA-256 of the plan and of the files it relies on. Planning uses the twin
prior, which stands for the result of the 5,000 h pilot; no result of the drive enters. Rates per hour, SI units.
"""
from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import json
import math
import numbers

import numpy as np
import scipy

from rx1 import kernels, twin, world
from rx1.contracts import ALPHA_PER_ATTEMPT, GROUPS, LINE, TIERS, LSParams

OFFICIAL_SEED = 1            # programme seed of the one official run; every other seed is for development and replicates
HOURS = 800_000
BATCHES = 10                 # the random simulation runs in 10 batches with their own seeds; `make verify` repeats one of them
COUNT_AT_BUDGET = 70         # thinned harm counts expected if a scenario uses exactly its budget b (tighter tier) (ASSUMPTION)
MIN_RUNS = 20_000_000
STORAGE = 2_000              # encounters that the log keeps per scenario and residual (contracts.EncounterLog)
CAPACITY = 300               # false surprises per scenario and residual if the drive deviates from the prior as far as the plan allows.
#                              0.15 of the storage: a factor of 6.7 is room for errors that nobody has planned (shorter detection, heavier
#                              tail). Not less, because the level must stay about one standard deviation of ln D in front of the weakest
#                              seed (30 % of the detection distance = 8.6 in LS-09; level 7.8), else a condition of the claimed size is
#                              found only by luck; at 200 the distance is 0.2 (ASSUMPTION)
PLANNING_NU = 5              # heavier tail than the twin prior, used only to place the surprise levels (ASSUMPTION)
SPEED_EFFECT = 0.2           # |beta| that must not reject a release for lack of storage: between 5 and 14 m/s it changes the detection
#                              distance by -13 to +7 %, about one standard deviation of ln D; more would be a new finding (ASSUMPTION)
ROUTE_LIMIT, ROUTE_SIGMAS = 0.10, 3.0    # shares of night and wet road against the trip plan: relative limit (R-12), sampling error on top
THIN_ROWS, THIN_SHARE = 30, 0.10         # TEST-101: combinations of factors with fewer rows, and the share of q they may carry (R-12)
ROWS_SIGMAS, ROWS_RATIO, ROWS_ERROR = 4.0, 0.10, 0.20     # line integration against random simulation: one of the first two must hold
#                                                         (R-12), and the claimed error of the rows is at most the third
GOF_LEVEL = 1e-3             # a tail family is rejected below this p-value (ASSUMPTION)
P_CAP_TARGET = 0.90          # design target of the recognition rate of a condition found in the field, gate only (cl10 TEST-203, vehicles)
UNKNOWN_SIZE = {"p_on": 1e-5, "mult": {LINE: 0.25}}   # planning numbers of a finding without data (ASSUMPTION)
SEED_USES = ("drive", "proving_ground", "split", "random", "anomalies", "review", "corners", "field", "count")

WORK_PRODUCTS = ("cl05_specification", "cl06_hazards", "cl06_scenarios", "cl07_triggers", "cl08_measures", "cl08_requirements",
                 "cl09_strategy", "cl10_tests", "cl12_argument", "cl13_operation", "interfaces")
CODE = ("contracts.py", "kernels.c", "kernels.py", "twin.py", "world.py", "params/twin_prior.yaml", "params/releases.yaml",
        "stats/bounds.py", "stats/credibility.py", "stats/sequential.py", "stats/unknown.py", "process/strategy.py",
        "process/credibility.py", "process/known.py", "process/unknown.py", "process/verdict.py", "process/operation.py", "process/run.py",
        "trace.py", "nature.py")


class PlanChanged(RuntimeError):
    """The plan or one of its input files is not the one that was frozen."""


# ---- canonical form and hashes ----------------------------------------------------------------------------------------

def rounded(v):
    """JSON-ready copy: floats with 6 significant digits, numpy types as Python types, keys as text."""
    if isinstance(v, dict):
        return {str(k): rounded(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, np.ndarray)):
        return [rounded(x) for x in v]
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, numbers.Integral):
        return int(v)
    if isinstance(v, numbers.Real):
        return float(f"{v:.6g}") if math.isfinite(v) else str(float(v))
    return v


def digest(v) -> str:
    """SHA-256 of the canonical JSON of v."""
    return hashlib.sha256(json.dumps(rounded(v), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def input_hashes() -> dict[str, str]:
    """SHA-256 of every file the plan relies on. findings.yaml is not among them: its entries are part of the plan."""
    root = world.WORKPRODUCTS.parent
    files = [f"workproducts/{n}.yaml" for n in WORK_PRODUCTS] + [f"rx1/{n}" for n in CODE]
    return {f: hashlib.sha256((root / f).read_bytes()).hexdigest() for f in files if (root / f).exists()}


def freeze(plan: dict) -> str:
    """Hash of the plan and its input files."""
    return digest({"plan": plan, "inputs": input_hashes()})


def require_frozen(plan: dict, plan_hash: str) -> None:
    """Called after every step: no result counts if the plan is not the frozen one."""
    if freeze(plan) != plan_hash:
        raise PlanChanged("the plan or one of its input files changed after it was frozen")


# ---- conditions found in the field ------------------------------------------------------------------------------------

@contextlib.contextmanager
def listing(release: str, findings: list[dict] | None):
    """Inside the block, `findings` are the listed conditions of `release` for twin and logs (R-03); None = findings.yaml.

    Replicates need this: each has its own findings, and the file belongs to the official run."""
    if findings is None:
        yield
        return
    before = world.findings
    world.findings = lambda r, ls: [{k: f[k] for k in ("key", "ls", "index")} for f in findings if r == release and ls in f["ls"]]
    try:
        yield
    finally:
        world.findings = before


def planning_estimates(ls: str, findings: list[dict], p_cap: float = 0.0) -> dict:
    """Twin numbers for the listed findings of one LS, from the drive that found them. For planning only."""
    out = {}
    for f in findings:
        if ls in f["ls"]:
            size = f.get("planning", {}).get(ls) or UNKNOWN_SIZE
            out[f["index"]] = {"p_on": size["p_on"], "p_off": size.get("p_off", size["p_on"]), "p_cap": p_cap,
                               "parent": size.get("parent"), "mult": {int(i): m for i, m in size["mult"].items()}}
    return {"factors": out} if out else {}


def planning_block(release: str, ls: str, findings: list[dict], p_cap: float = 0.0) -> LSParams:
    with listing(release, findings):
        return twin.params(release, ls, planning_estimates(ls, findings, p_cap))


# ---- the plan ---------------------------------------------------------------------------------------------------------

def scenario_groups() -> dict[str, list[str]]:
    """{harm group: its scenarios}."""
    ls = world.load_ls()
    return {g: [k for k, d in ls.items() if d["harm_group"] == g] for g in GROUPS}


def criteria() -> dict[str, dict]:
    """{AC id: {group, tier, limit}}, limit A in 1/h."""
    ac = world.read_yaml(world.WORKPRODUCTS / "cl06_hazards.yaml")["acceptance_criteria"]
    return {k: {"group": v["harm_group"], "tier": v["tier"], "limit": float(v["limit"])} for k, v in ac.items()}


def _budgets(defs: dict, ac: dict) -> dict[str, dict]:
    """b_k,s = 0.8 A_s e_k / sum of e_j over the harm group; limit of condition (2) = 3 b."""
    out = {}
    for ls, d in defs.items():
        share = d["e_k"]["value"] / sum(x["e_k"]["value"] for x in defs.values() if x["harm_group"] == d["harm_group"])
        a = {c["tier"]: c["limit"] for c in ac.values() if c["group"] == d["harm_group"]}
        out[ls] = {"share": share, "b": {t: 0.8 * a[t] * share for t in TIERS}, "limit": {t: 2.4 * a[t] * share for t in TIERS}}
    return out


def _errors(release: str, attempt: int, defs: dict, findings: list[dict], cells: dict) -> dict:
    """Error rate of one criterion and attempt, divided over all bounds that the criterion uses. The bounds are counted here."""
    alpha, out = ALPHA_PER_ATTEMPT[attempt], {}
    for g, members in scenario_groups().items():
        names = [f"{kind} {ls}" for ls in members for kind in ("rate", "q", "parameter region")] + ["rate of unlisted conditions", "power"]
        out[g] = {"bounds": names, "count": len(names), "per_bound": alpha / len(names),
                  "power_cells": len(cells[g]), "per_power_cell": alpha / len(names) / len(cells[g])}
    regions = {}
    for ls, d in defs.items():
        parts = ["twin parameters"]
        parts += ["offset of the paired runs"] if d["mode"] == "encounter" else []
        capped = sorted(world.speed_policy(release, ls).get("cap_f", {}))
        listed = [f["index"] for f in findings if ls in f["ls"]]
        # recognition rates (two-sided, because q may rise or fall) and the frequency of conditions found in the field
        exact = [f"recognition of factor {i}" for i in capped + listed] + [f"frequency of factor {i}" for i in listed]
        parts += ["exact bounds"] if exact else []
        share = out[d["harm_group"]]["per_bound"] / len(parts)
        regions[ls] = {"parts": parts, "per_part": share, "exact": exact, "per_exact_side": share / (2 * len(exact)) if exact else None}
    return {"alpha": alpha, "groups": out, "parameter_region": regions}


_LEVELS: dict[tuple, tuple[float, float]] = {}


def block_key(p: LSParams) -> str:
    """Hash of the content of a parameter block."""
    return digest([str(getattr(p, f.name).tobytes() if isinstance(getattr(p, f.name), np.ndarray) else getattr(p, f.name)) for f in dataclasses.fields(p)])


def allowed_deviations(p: LSParams) -> list[LSParams]:
    """The planning twin with everything that the plan lets pass, on the dangerous side: 5 % less deceleration and 0.05 s more latency
    (equivalence limits), a wet road on which the 5 % quantile of the deceleration is just the 3.5 m/s² of TEST-302, a speed effect of
    either sign, and the planning tail."""
    rules = world.read_yaml(world.WORKPRODUCTS / "cl09_strategy.yaml")["frozen_before_the_drive"]["equivalence"]["limits"]
    wet = world.read_yaml(world.WORKPRODUCTS / "cl05_specification.yaml")["performance_targets"]["planning_deceleration"]["wet"]
    p1, p2, mult = p.p1.copy(), p.p2.copy(), p.mult.copy()
    less = 1 - rules["deceleration_percent"] / 100
    p1[7], p2[7], p1[6] = p1[7] * less, p2[7] * less, p1[6] + rules["latency_s"]
    mult[1, 7] = min(mult[1, 7], wet / (p1[7] - 1.645 * p2[7]))
    tail = world.line_table({"family": "t", "nu": PLANNING_NU})
    return [dataclasses.replace(p, p1=p1, p2=p2, mult=mult, beta=b, line_table=tail) for b in (SPEED_EFFECT, -SPEED_EFFECT)]


def _levels(release: str, ls: str, findings: list[dict], n_plan: float) -> tuple[float, float]:
    """Levels of both residuals: the lower one of the two allowed deviations at which CAPACITY surprises are expected in n_plan encounters
    (a million simulated ones each). Danger is the low side in every scenario of the surprise test. Listed findings are left out."""
    p = planning_block(release, ls, findings)
    off = np.array([i in {f["index"] for f in findings if ls in f["ls"]} for i in range(len(p.p_on))])
    p = dataclasses.replace(p, p_on=np.where(off, 0.0, p.p_on), p_off=np.where(off, 0.0, p.p_off))
    key = (block_key(p), n_plan)
    if key not in _LEVELS:
        found = []
        for q in allowed_deviations(p):
            U, F, C = kernels.sample(q, 1_000_000, 90_000 + int(ls[3:]))
            o = kernels.eval_u(q, U, F, C)
            found.append([float(np.quantile(r, CAPACITY / n_plan)) for r in twin.residuals(ls, o["x"], F, o["g"])])
        _LEVELS[key] = tuple(np.min(found, axis=0).tolist())
    return _LEVELS[key]


def plan(release: str, attempt: int, listed_findings: list[dict] = (), seed: int = OFFICIAL_SEED, hours: float = HOURS, mode: str = "full",
         gate: str = "enforce", official_world: bool = False) -> dict:
    """All choices that are frozen before the drive. listed_findings: [{key, ls, index, description, planning}] of earlier drives."""
    world.require(release in world.RELEASES and attempt in ALPHA_PER_ATTEMPT, "unknown release or attempt")
    findings = sorted((rounded(dict(f)) for f in listed_findings), key=lambda f: f["index"])
    rules = world.read_yaml(world.WORKPRODUCTS / "cl09_strategy.yaml")
    frozen, surprise = rules["frozen_before_the_drive"], rules["surprise_test"]
    defs, ac = world.load_ls(), criteria()
    budgets, scope = _budgets(defs, ac), [ls for ls, d in defs.items() if d["mode"] == "encounter"]
    kinds = surprise["seeds"]["kinds"]
    cells = {g: [[ls, k] for ls in m if ls in scope for k in kinds] for g, m in scenario_groups().items()}
    scenarios, levels = {}, {}
    for ls, d in defs.items():
        lam, sup = d["lam_plan"]["value"], kernels.injury_sup(planning_block(release, ls, findings))
        need = max(COUNT_AT_BUDGET * b * lam / budgets[ls]["b"][t] for t, b in zip(TIERS, sup))
        step = 10 ** (math.floor(math.log10(need)) - 1)
        runs = max(MIN_RUNS, math.ceil(need / step) * step)
        scenarios[ls] = {"group": d["harm_group"], "mode": d["mode"], "hb": d["hb"], "lam_plan": lam, **budgets[ls],
                         "runs": int(math.ceil(runs / BATCHES) * BATCHES), "injury_sup": dict(zip(TIERS, sup))}
        if ls in scope:
            a, b = _levels(release, ls, findings, lam * HOURS)
            levels[ls] = {"x9": a, "g": b}
    state = np.random.SeedSequence([int(seed), world.RELEASES.index(release), attempt]).generate_state(len(SEED_USES), np.uint64)
    seeds = {use: int(s >> np.uint64(1)) for use, s in zip(SEED_USES, state)}
    tests = world.read_yaml(world.WORKPRODUCTS / "cl10_tests.yaml")["tests"]
    executed = {"TEST-101", "TEST-207", "TEST-301", "TEST-302", "TEST-801", "TEST-802", "TEST-804", "TEST-805", "TEST-901", "TEST-902"}
    executed |= {f"TEST-4{i:02d}" for i in range(1, 23)}
    return rounded({
        "release": release, "attempt": attempt, "seed": int(seed), "seeds": seeds, "hours": hours,
        "run": {"mode": mode, "gate": gate, "official_world": bool(official_world), "numpy": np.__version__, "scipy": scipy.__version__},
        "pilot": {"hours": 5000, "use": "planning only; its result is the twin prior (rx1/params/twin_prior.yaml)", "label": "synthetic"},
        "criteria": ac, "reserve": {"unlisted": 0.1, "hb6": 0.1}, "scenarios": scenarios,
        "errors": _errors(release, attempt, defs, findings, cells),
        "conditions": {"triggering_conditions": sorted(world.read_yaml(world.WORKPRODUCTS / "cl07_triggers.yaml")["triggering_conditions"]),
                       "factors": {ls: [f["name"] for f in d["factors"].values() if f["name"] != world.RESERVED] for ls, d in defs.items()},
                       "findings": findings},
        "estimators": {k: frozen[k] for k in ("rates", "probabilities", "parameters", "parameter_uncertainty", "tail_rule", "recognition")},
        "tail": {"families": ["normal", "t", "gpd"], "gpd_quantile": 0.05, "gof_level": GOF_LEVEL,
                 "point_estimate": "the family with the smallest AIC", "bound": "the largest q times its own parameter factor, over all families"},
        "random": {"runs": sum(s["runs"] for s in scenarios.values()), "batches": BATCHES, "count_at_budget": COUNT_AT_BUDGET},
        "proving_ground": {"runs": 240, "per_scenario": 48, "scenarios": scope, "wet_share": 0.5, "correct": 120, "test": 120},
        "equivalence": frozen["equivalence"]["limits"],
        "exclusions": frozen["exclusions"],
        "routes": {"relative_limit": ROUTE_LIMIT, "sampling_errors": ROUTE_SIGMAS, "factors": {"0": "night", "1": "wet_road"}},
        "thin_combinations": {"rows": THIN_ROWS, "share_of_q": THIN_SHARE},
        "rows_against_simulation": {"sigmas": ROWS_SIGMAS, "relative": ROWS_RATIO, "claimed_error": ROWS_ERROR},
        "surprise": {"scope": scope, "levels": levels, "capacity": CAPACITY, "storage": STORAGE,
                     "level_rule": {"tail": f"Student-t, nu {PLANNING_NU}", "deceleration": "5 % less", "latency": "0.05 s more", "wet road": "5 % quantile of the deceleration at 3.5 m/s²",
                                    "speed_effect": [SPEED_EFFECT, -SPEED_EFFECT]},
                     "review_power": surprise["review_power"]["value"], "kinds": kinds, "cells": cells,
                     "seeds_per_cell": surprise["seeds"]["per_kind_and_scenario"],
                     "size": [surprise["seeds"]["size"]["detection_distance_at_least"], surprise["seeds"]["size"]["detection_distance_at_most"]],
                     "margin_loss_at_least_m": surprise["seeds"]["size"]["margin_loss_at_least_m"], "harm_cap": HARM_CAP, "reference": "twin prior, frozen with this plan"},
        "tests": {"executed": sorted(executed & set(tests)), "not_executed": sorted(set(tests) - executed)},
        "labels": {"scenarios": "derived (cl06_scenarios, cl09_strategy)", "runs": "derived", "levels": "derived (planning twin)",
                   "capacity": "ASSUMPTION", "gof_level": "ASSUMPTION", "seeds": "synthetic"},
    })


# cap on the mean harm per encounter with an unlisted condition (SPEC 4, ASSUMPTION AS-02)
HARM_CAP = {"pedestrian": {"serious": 1e-2, "fatal": 1e-3}, "two_wheeler": {"serious": 1e-2, "fatal": 1e-3},
            "occupant": {"serious": 5e-3, "fatal": 5e-4}}
