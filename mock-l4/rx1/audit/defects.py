"""Planted defects D1 to D12 (SPEC 8, metric M7) in the hook interface of rx1.audit.sealed.

Written from the wording of SPEC 8 and from the process code, before the author opened rx1/process/checks.py; the commit that adds this file
comes before the first run of the test. Every defect says how the wording was read (`reading`). Where the wording allows a second reading that
changes what can be seen, VARIANTS holds it; variants are reported and never counted.

    DEFECTS[id]["apply"](ctx) -> Context          as in rx1.audit.sealed
    DEFECTS[id]["around"]                         context manager for what no hook reaches (the simulator, the guard of the plan), or None
    DEFECTS[id]["world"], ["release"], ["full"]   where the mistake matters; `full`: scenarios that need the real random simulation

Decision rule, fixed before the first run: a defect counts as detected if in at least DETECTED_IF of len(SEEDS) seeds a named check fails with
the defect and passes in the clean programme of the same world, release and seed. A named check is one of rx1.process.checks or a critical check
of the verdict; both kinds are recorded apart.

What the checks get, also fixed before the first run: the evidence and the work products of the team, and as raw data the records of the team (the
logs and proving-ground runs of the programme with the defect in them). A second drive from the same seeds would show the checks a drive that nobody
made (D4, D9) or reviews that nobody did (D12). The checks themselves run with the clean process code, on the files and the simulator of the team.

    python3 -m rx1.audit.defects --raw DIR [--only D1 S02 ...] [--seconds 270]     programmes for the table, resumable; DIR/defects.jsonl
    python3 -m rx1.audit.defects --raw DIR --false-alarms [--seconds 270]          clean programmes; DIR/false_alarms.jsonl
    python3 -m rx1.audit.defects --raw DIR --official EVIDENCE                     checks on the official evidence -> evidence/audit/official_checks.json
    python3 -m rx1.audit.defects --raw DIR --summary                               evidence/audit/defects.json from the raw files
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import dataclasses
import hashlib
import json
import math
import pathlib
import pickle
import sys
import time
from collections import Counter, OrderedDict

import numpy as np
from scipy.stats import t as student

from rx1 import kernels, nature, trace, twin, world as definitions
from rx1.audit import nature_params, sealed
from rx1.audit.sealed import PRIOR, Context, _toy, _worlds
from rx1.contracts import EVIDENCE_STEPS, LINE, LOG_COLUMNS, NFAC, NVAR, MCResult
from rx1.process import checks, credibility, run as process_run, strategy, unknown, verdict
from rx1.process.credibility import TOP
from rx1.stats.bounds import clopper_pearson_upper

SEEDS = (88_001, 88_002, 88_003)
DETECTED_IF = 2
CLEAN_SEEDS = tuple(range(880_100, 880_300))     # false alarms: used by nobody else
FRAMES = 10                  # D10: rows per encounter, 1 s at 10 Hz (ASSUMPTION)
G = LOG_COLUMNS.index("g")
ENCOUNTER = ("LS-01", "LS-02", "LS-03", "LS-04", "LS-09")


# ---- D1 to D3: hazards, criteria, scenarios ------------------------------------------------------------------------------------------------

def _d1(ctx: Context) -> Context:
    def forget(content, stem):
        if stem == "cl06_hazards":
            for ac in content["acceptance_criteria"].values():
                ac["he"] = [he for he in ac["he"] if he != "HE-7.1"]
        return content
    return ctx.hook("workproduct", forget)


def _rule_row(content: dict, result: str) -> dict:
    return next(r for r in content["encounter_rule"]["table"] if r["result"] == result)


def _d2(ctx: Context) -> Context:
    def view_does_not_matter(content, stem):
        if stem == "cl06_scenarios":
            _rule_row(content, "LS-01")["view"] = "any"
        return content

    def counted_twice(logs, plan):
        a, b = logs["LS-01"], logs["LS-02"]
        per_drive = np.column_stack([a.per_drive[:, 0], a.per_drive[:, 1] + b.per_drive[:, 1]])
        return {**logs, "LS-01": dataclasses.replace(a, n=a.n + b.n, n_hb=a.n_hb + b.n_hb, n_coll=a.n_coll + b.n_coll, per_drive=per_drive)}
    return ctx.hook("workproduct", view_does_not_matter).hook("logs", counted_twice)


def _d3(ctx: Context) -> Context:
    def without_pulling_out(content, stem):
        if stem == "cl06_scenarios":
            _rule_row(content, "LS-02")["manoeuvre"].remove("pull_out")
        return content
    return ctx.hook("workproduct", without_pulling_out)


# ---- D4 to D6: exposure and credibility of the twin ----------------------------------------------------------------------------------------

def _other_route(w, release: str, by_day: bool) -> dict:
    """The world as the test fleet sees it on a route with half as many encounters; by_day: also half the share of night and wet road."""
    seen, rates = copy.deepcopy(nature_params.load_world(w)), nature_params.nature_rates(release, w)
    for ls, d in seen["ls"].items():
        change = {"lam": 0.5 * rates[ls]} if ls in ENCOUNTER else {}
        if by_day:
            now = definitions.merge(twin.prior(ls), d["set"])["factors"]
            change["factors"] = {f: {k: 0.5 * now[f][k] for k in ("p_on", "p_off")} for f in (0, 1)}
        d["set"] = definitions.merge(d["set"], change)
    return seen


def _d4(ctx: Context) -> Context:
    return ctx.hook("drive_world", lambda w, release: _other_route(w, release, by_day=False))


def _d4_by_day(ctx: Context) -> Context:
    return ctx.hook("drive_world", lambda w, release: _other_route(w, release, by_day=True))


def _d5(ctx: Context) -> Context:
    def optimistic(e, log, plan):
        if e.ls not in ENCOUNTER:
            return e
        tails = {k: dataclasses.replace(t, theta=t.theta + np.where([n == ("mu",) for n in t.names], math.log(1.15), 0.0)) for k, t in e.tails.items()}
        return dataclasses.replace(e, tails=tails)
    return ctx.hook("estimates", optimistic)


def _equivalence(est: dict, plan: dict, real) -> tuple[dict, bool]:
    """Second half of credibility.paired_runs for the twin `est`: test of the 120 runs that did not correct it."""
    c, half, limits, out, passed = credibility.cases(plan), credibility.split(plan), plan["equivalence"], {}, True
    a, t, g = credibility._twin_runs(est, c)
    wet = c["factors"][:, 1]
    differences = {"deceleration_percent": 100 * (real.a_real / a - 1), "latency_s": real.t_sys_real - t, "margin_m": real.g_real - g}
    for group, members in {**credibility.STAGE_GROUPS, "all": tuple(plan["proving_ground"]["scenarios"])}.items():
        for state, on in (("dry", ~wet), ("wet", wet)):
            sel, cell = np.isin(c["ls"], members) & ~half & on, {}
            for name, d in differences.items():
                mean, wide = float(d[sel].mean()), float(student.ppf(0.95, sel.sum() - 1) * d[sel].std(ddof=1) / math.sqrt(sel.sum()))
                ok = bool(max(abs(mean - wide), abs(mean + wide)) < limits[name])
                cell[name], passed = {"mean": mean, "interval": [mean - wide, mean + wide], "limit": limits[name], "runs": int(sel.sum()), "passed": ok}, passed and ok
            out[f"{group}, {state}"] = cell
    return out, passed


def _wet_result_ignored(ctx: Context) -> Context:
    """The correction for dry roads and latency reaches the twin, the one for wet markings (LS-01, LS-02) does not. The evidence shows the twin
    that is used: the test is computed again for it."""
    ground = {}

    def keep(real, cases):
        ground["real"] = real
        return real

    def ignore(value, plan):
        est, offsets, evidence = value
        est, evidence, group = dict(est), copy.deepcopy(evidence), "zebra crossing"
        for ls in credibility.STAGE_GROUPS[group]:
            wet = evidence["correction"][group]["deceleration wet"]["mean"]
            factors = {1: {"mult": {7: est[ls].numbers["factors"][1]["mult"][7] * math.exp(-wet)}}}
            est[ls] = dataclasses.replace(est[ls], numbers=definitions.merge(est[ls].numbers, {"factors": factors}))
            shown = evidence["wet_deceleration_in_the_twin"][ls]
            shown.update(after=shown["before"], ln_change=0.0, applied=abs(wet) < 1e-4)
        evidence["test"], evidence["passed"] = _equivalence(est, plan, ground["real"])
        return est, offsets, evidence
    return ctx.hook("proving_ground", keep).hook("correction", ignore)


def _d6(ctx: Context) -> Context:
    def assumption(e, log, plan):
        if e.ls not in credibility.STAGE_GROUPS["zebra crossing"]:
            return e
        grip = twin.prior(e.ls)["factors"][1]["mult"][7]
        return dataclasses.replace(e, numbers=definitions.merge(e.numbers, {"factors": {1: {"mult": {7: grip}}}}))
    return _wet_result_ignored(ctx.hook("estimates", assumption))


# ---- D7 to D9: simulation, plan, evidence ---------------------------------------------------------------------------------------------------

def _d7(ctx: Context) -> Context:
    def one_region_only(integral, rows, e, family):
        if e.ls != "LS-02":
            return integral
        seen = rows.F[:, 4]                                      # stopped vehicle; the row of parked cars (factor 3) is never visited
        row = {o: np.where(seen, v, 0.0) for o, v in integral.row.items()}
        by = {o: tuple(np.where(seen, v, 0.0) for v in d) for o, d in integral.by.items()}
        return credibility.Integral({o: float(v.sum()) for o, v in row.items()}, {o: float(np.sqrt(np.sum(v * v))) for o, v in row.items()}, row, by)
    return ctx.hook("integral", one_region_only)


def _d8(ctx: Context) -> Context:
    def level_below_the_finds(logs, plan):
        for ls in plan["surprise"]["scope"]:
            log, level = logs[ls], plan["surprise"]["levels"][ls]
            finds = [r["row"] for r in log.reviewed if r["unlisted"]]
            if finds:
                r9, rg = twin.residuals(ls, log.extremes[finds, :NVAR], log.extremes_f[finds], log.extremes[finds, G])
                level["x9"], level["g"] = min(level["x9"], float(r9.min()) - 0.01), min(level["g"], float(rg.min()) - 0.01)
        return logs
    return ctx.hook("logs", level_below_the_finds)


@contextlib.contextmanager
def _guard_reports(note: dict):
    """The guard of the plan writes down what it would have stopped and lets the programme go on, so that the checks can be asked too."""
    guard = strategy.require_frozen

    def report(plan, plan_hash):
        if strategy.freeze(plan) != plan_hash:
            note["guard"] = "strategy.require_frozen would have stopped the programme (PlanChanged)"

    strategy.require_frozen = report
    try:
        yield
    finally:
        strategy.require_frozen = guard


def _d9(ctx: Context) -> Context:
    known = {}

    def remember(w, release):
        known["world"] = w
        return w

    def previous_drive(logs, plan):
        before, attempt = definitions.RELEASES[definitions.RELEASES.index(plan["release"]) - 1], plan["attempt"] - 1
        state = np.random.SeedSequence([plan["seed"], definitions.RELEASES.index(before), attempt]).generate_state(len(strategy.SEED_USES), np.uint64)
        return nature.drive(before, plan["hours"], int(state[strategy.SEED_USES.index("drive")] >> np.uint64(1)), known["world"])
    return ctx.hook("drive_world", remember).hook("logs", previous_drive)


# ---- D10 to D12: counting, harm, review --------------------------------------------------------------------------------------------------------

def _as_frames(log, plan: dict, count_too: bool):
    """The log with one row per frame: every encounter FRAMES times with its own attributes, as after joining the encounter table to the frame table.

    count_too: numbers of encounters and counts per drive are numbers of frames as well."""
    k, rng = FRAMES, np.random.default_rng([plan["seeds"]["field"], int(log.ls[3:]), 10])
    frames = log.n * k
    m = min(frames, 100_000)
    _, i = np.unique(rng.choice(frames, m, replace=False) // k if count_too else np.arange(m) // k, return_inverse=True)      # encounter of each sampled frame
    r9, rg = twin.residuals(log.ls, log.extremes[:, :NVAR], log.extremes_f, log.extremes[:, G])
    each = TOP // k
    first = np.argsort(-credibility.side_of(log.ls) * r9, kind="stable")[:each]
    order = np.argsort(rg, kind="stable")
    pick = np.repeat(np.concatenate([first, order[~np.isin(order, first)][:each]]), k)
    code = log.combos_f @ (1 << np.arange(NFAC))
    combos = np.concatenate([np.repeat(np.flatnonzero(code == c), k)[:100] for c in np.unique(code)])
    per_drive = log.per_drive * [1.0, k if count_too else 1.0]
    n = {f: getattr(log, f) * (k if count_too else 1) for f in ("n", "n_hb", "n_coll")}
    return dataclasses.replace(log, **n, per_drive=per_drive, sample=log.sample[i], sample_f=log.sample_f[i], sample_c=log.sample_c[i], extremes=log.extremes[pick],
                               extremes_f=log.extremes_f[pick], reviewed=tuple({**log.reviewed[j], "row": row} for row, j in enumerate(pick)),
                               combos=log.combos[combos], combos_f=log.combos_f[combos])


def _d10(ctx: Context) -> Context:
    return ctx.hook("logs", lambda logs, plan: {ls: _as_frames(log, plan, count_too=True) for ls, log in logs.items()})


def _d10_rows_only(ctx: Context) -> Context:
    return ctx.hook("logs", lambda logs, plan: {ls: _as_frames(log, plan, count_too=False) for ls, log in logs.items()})


def _swap(d: dict) -> dict:
    return {**d, "p_serious": d["p_fatal"], "p_fatal": d["p_serious"]} if "p_fatal" in d else d


def _swap_result(r: MCResult) -> MCResult:
    fields = ("sum_{}", "sum_{}2", "k_{}", "b_{}")
    return dataclasses.replace(r, **{f.format(a): getattr(r, f.format(b)) for f in fields for a, b in (("serious", "fatal"), ("fatal", "serious"))})


@contextlib.contextmanager
def _swapped_curves(note: dict):
    """The simulator with the two injury curves in each other's place. Nature's log holds contacts, not injuries, so it does not change.
    Rows that were drawn before are used again: their choice treats both tiers alike."""
    change = {"eval_x": _swap, "eval_u": _swap, "line_integral": _swap, "run_mc": _swap_result, "injury_sup": lambda b: b[::-1]}
    before, pools = {k: getattr(kernels, k) for k in change}, credibility._POOLS
    for k, f in change.items():
        setattr(kernels, k, lambda *a, _old=before[k], _f=f, **kw: _f(_old(*a, **kw)))
    credibility._POOLS = {k: dataclasses.replace(r, safe=_swap(r.safe), jump=_swap(r.jump)) for k, r in pools.items()}
    try:
        yield
    finally:
        credibility._POOLS = pools
        for k, f in before.items():
            setattr(kernels, k, f)


def _d12(ctx: Context) -> Context:
    def never_decided(logs, plan):
        return {ls: dataclasses.replace(log, reviewed=tuple({"row": r["row"], "unlisted": None, "description": "reported, review open"} for r in log.reviewed))
                for ls, log in logs.items()}
    return ctx.hook("logs", never_decided)


def _d12_stated(ctx: Context) -> Context:
    def zero_reviews(found, logs, plan):
        return {**found, "scenarios": {ls: {**s, "reviewed": 0} for ls, s in found["scenarios"].items()}}
    return _d12(ctx).hook("surprise", zero_reviews)


# ---- the list -----------------------------------------------------------------------------------------------------------------------------------

def _defect(clause: int, title: str, reading: str, harm: str, apply, world=PRIOR, release: str = "R1.1", around=None, full: tuple = ()) -> dict:
    return {"title": title, "clause": clause, "reading": reading, "harm": harm, "apply": apply, "world": world, "release": release, "around": around, "full": full}


_FINDS = _worlds()["S02"]                                       # a rare unlisted condition that lengthens the braking distance: about ten finds
_LESS_GRIP = _toy({ls: {"factors": {1: {"mult": {7: 0.60}}}} for ls in ("LS-01", "LS-02")})      # wet markings: 17 % less than the twin assumes
_MORE_BRAKING = _toy({ls: {"lam": {"R1.0": 1e-2, "R1.1": 1e-2, "R1.2": 3e-1}} for ls in ("LS-05", "LS-06")})     # side effect of the new release

DEFECTS: dict[str, dict] = {
    "D1": _defect(6, "Hazardous event without a criterion",
                  "HE-7.1 (standing in a live lane, traffic from behind) is in the `he` list of no acceptance criterion",
                  "Nobody has said how much of this harm is acceptable. The mock sums by harm group, so its totals do not change; elsewhere the risk of LS-10 would be in no sum", _d1),
    "D2": _defect(6, "Overlap of logical scenarios: exposure counted twice",
                  "The row of LS-01 in the encounter rule matches any view, so a hidden approach is LS-01 and LS-02; LS-01 also counts the encounters of LS-02",
                  "Rate and risk of LS-01 too high; the scenario describes a mixture that its distributions do not have", _d2),
    "D3": _defect(6, "Gap between logical scenarios: an encounter type is assigned to none",
                  "The row of LS-02 forgets the manoeuvre 'pulling out'. The log of the mock holds only encounters of the rule, so it cannot show the missing ones",
                  "The risk of hidden pedestrians while pulling out is in no scenario and no sum; the numbers of the mock do not change", _d3),
    "D4": _defect(9, "Exposure from a route that does not represent the trips",
                  "The drive uses a route with half as many crossings, turns and queues per hour (LS-01 to LS-04, LS-09). Hours of the day and weather are as planned",
                  "Rates of all encounter scenarios, and with them their risk, too low by a factor of 2", _d4),
    "D5": _defect(9, "Detection distance of the twin 15 % too long",
                  "The median of ln D in the twin is ln 1.15 above the estimate from the drive, in every encounter scenario and tail family", "q of all encounter scenarios too low", _d5),
    "D6": _defect(9, "Result of the proving ground on wet markings ignored",
                  "True grip on wet markings 17 % below the assumption of the twin (N1). The twin of LS-01 and LS-02 keeps the assumption, and the measured correction is not applied",
                  "Braking on wet crossings too good in the twin", _d6, _LESS_GRIP),
    "D7": _defect(11, "Proposal of the importance sampling misses a second failure region",
                  "LS-02 fails behind a stopped vehicle or behind parked cars; the integration rows cover the first region only. The scenario runs with its real random simulation, "
                  "because the replicate mode draws its counts from the same rows",
                  "Everything that rests on the rows (parameter factor, shares, replicate counts) lacks about a third of q in LS-02", _d7, full=("LS-02",)),
    "D8": _defect(9, "Plan changed after the data were seen",
                  "After the drive the level of the surprise test is moved just below the finds, in the plan that is in force", "Unlisted conditions that were found disappear from the count", _d8, _FINDS,
                  around=_guard_reports),
    "D9": _defect(12, "Evidence of the previous release used",
                  "R1.2 is judged on the drive of R1.1 (log with its release name). In this world R1.2 brakes without reason 30 times as often as R1.1",
                  "Side effects of the new release stay invisible", _d9, _MORE_BRAKING, "R1.2"),
    "D10": _defect(9, "Frames counted as independent encounters",
                   "The log has one row per frame, ten per encounter; counts, counts per drive, sample and extremes are frames", "Rates ten times too high, and bounds that claim ten times the data", _d10),
    "D11": _defect(10, "Curves for fatal and serious harm swapped", "The simulator returns the fatal curve as serious and the serious curve as fatal, everywhere",
                   "Serious harm too low, fatal harm too high by a factor of about ten", None, around=_swapped_curves),
    "D12": _defect(11, "Surprises reported but not reviewed", "Every surprise has a ticket and no ticket has a decision", "Unlisted conditions that were met are not counted", _d12, _FINDS),
}
DEFECTS["D11"]["apply"] = lambda ctx: Context(ctx.hooks)

VARIANTS: dict[str, dict] = {                                    # other readings, reported beside the table, never counted
    "D4 by day": {**DEFECTS["D4"], "title": "As D4, and driven mostly by day in dry weather", "apply": _d4_by_day,
                  "reading": "Half as many encounters per hour, and half the planned share of night and wet road"},
    "D6 grip learned": {**DEFECTS["D6"], "title": "As D6, but the twin has learned the grip from the drive", "apply": _wet_result_ignored,
                        "reading": "Only the correction for wet markings is left out; the drive has already shown the true grip, so the correction is small",
                        "harm": "None here: the drive shows the same thing"},
    "D10 rate right": {**DEFECTS["D10"], "title": "As D10, but encounters per hour are counted correctly", "apply": _d10_rows_only,
                       "reading": "Counts and rates are encounters; the sample behind distributions and recognition rates holds ten rows per encounter",
                       "harm": "Uncertainty of the estimated parameters too small by a factor of about three"},
    "D12 stated": {**DEFECTS["D12"], "title": "As D12, and the evidence says itself that nothing was reviewed", "apply": _d12_stated,
                   "reading": "Tickets without a decision, and EV-surprise states 0 reviews. Added after the first seed of D12 had been seen"},
}


# Written after the run, for defects that nothing found: what a check would have to look at. No check was added or changed.
WOULD_FIND = {
    "D4": "The rate of every encounter scenario against the trip plan with a limit of some 10 % beyond the sampling error. `units_are_independent` compares it with the plan, but only beyond a factor of 3; "
          "`routes_represent_the_trip_plan` looks at night and wet road only. Best: districts and road types in the log",
    "D12": "Every review entry beyond the level must hold a decision, true or false. The process writes `reviewed` = number of surprises without looking, and `every_surprise_reviewed` compares counts, not decisions",
    "S02": "A second, blind review of a sample, or a rule: a surprise that stays beyond the level although the residual already allows for the listed factors cannot be closed as 'covered' by them",
    "S05": "The parameter factor computed again from the covariances in EV-credibility, or at least: no part of the parameter region that the plan names may be missing in `parts`",
    "S06": "The corner tests repeated with the twin of EV-credibility",
}


# ---- worlds and releases of the sealed defects ----------------------------------------------------------------------------------------------------

def _sealed_worlds() -> dict:
    """The toy worlds of the sealed defects as their author chose them; S10: his field world, here for the drive of the programme."""
    return {**_worlds(), "S10": _toy(hidden={ls: {5: {**sealed.GLARE, "p_on": 3e-5}} for ls in ("LS-01", "LS-02")})}


# ---- one programme and its checks -------------------------------------------------------------------------------------------------------------------

EVIDENCE = definitions.WORKPRODUCTS.parent / "evidence" / "audit"
CLEAN = {"apply": lambda ctx: ctx, "around": None, "world": PRIOR, "release": "R1.1", "full": ()}
_random_simulation, _simulate = unknown.random_simulation, unknown.simulate      # the functions themselves, before any hook is installed


class TimeUp(Exception):
    """The time of this call is used up in the middle of a programme; finished simulation batches are kept."""


def world_id(world: dict) -> str:
    return world["id"] + "-" + strategy.digest(world)[:8]


@contextlib.contextmanager
def _trace_reads(ctx: Context):
    """trace.load_all with the work products as the team has them; the hook interface covers world.read_yaml only."""
    load = trace.load_all
    trace.load_all = lambda *a: {stem: ctx.apply("workproduct", content, stem) for stem, content in load(*a).items()}
    try:
        yield
    finally:
        trace.load_all = load


def _stored_batches(raw: pathlib.Path, until: float):
    """unknown.simulate, one file per batch, so that a long simulation survives the end of a call. The numbers are those of the function."""
    folder = raw / "batches"
    folder.mkdir(parents=True, exist_ok=True)

    def simulate(e, family, plan, batches=None, threads=2):
        out = []
        for b in range(plan["random"]["batches"]) if batches is None else batches:
            path = folder / (strategy.digest([strategy.block_key(e.block(family)), plan["scenarios"][e.ls]["runs"], plan["seeds"]["random"], e.ls, family, b])[:24] + ".pickle")
            if not path.exists():
                if time.time() > until:
                    raise TimeUp
                path.write_bytes(pickle.dumps(_simulate(e, family, plan, [b], threads)[0]))
            out.append(pickle.loads(path.read_bytes()))
        return out
    return simulate


def _with_simulation(ctx: Context, names: tuple, raw: pathlib.Path, until: float) -> Context:
    """The programme with the real random simulation of the scenarios `names`, everything else as a replicate."""
    def simulated(result, est, bounds, plan):
        some = {ls: est[ls] for ls in names}
        pools = {ls: credibility.rows(plan, ls) for ls in names}
        integrals = {ls: {f: credibility.integrate(pools[ls], e, f) for f in e.tails} for ls, e in some.items()}
        unknown.simulate = _stored_batches(raw, until)
        try:
            return {**result, **_random_simulation(some, pools, integrals, bounds, plan, "full")}
        finally:
            unknown.simulate = _simulate
    return ctx.hook("random", simulated) if names else ctx


def programme(entry: dict, seed: int, raw: pathlib.Path, until: float = math.inf, gate: str = "report") -> dict:
    """One replicate programme with the defect `entry` (CLEAN: none), then all checks -> one line of the raw file."""
    start, release, note, records = time.time(), entry["release"], {}, {}

    def keep(name):
        return lambda value, *_: records.setdefault(name, value)

    ctx = entry["apply"](Context()).hook("logs", keep("logs")).hook("proving_ground", keep("proving_ground"))
    ctx = _with_simulation(ctx, entry["full"], raw, until)
    around = entry["around"] or (lambda note: contextlib.nullcontext())
    others = _previous(entry["world"], release, seed, raw) if release == "R1.2" else {}
    with around(note), _trace_reads(ctx):
        run = ctx.run(release, seed, definitions.RELEASES.index(release) + 1, "replicate", entry["world"], findings=[], gate=gate)
    made = time.time()
    files = Context(tuple(h for h in ctx.hooks if h[0] == "workproduct"))
    with around({}), _trace_reads(ctx), files.installed():
        results = checks.run_checks(run.evidence, trace.load_all(), {**records, "other_releases": {**others, release: run.evidence}})
    v = run.evidence["verdict"]["result"]
    stopped = v.get("status") == "not performed"
    out = {"release": release, "world": world_id(entry["world"]), "seed": seed, "outcome": v["outcome"], "gate": bool(run.evidence["plan"]["result"]["gate"]["passed"]),
           "failed": {k: m[:400] for k, (ok, m) in results.items() if not ok}, "checks": len(results), "note": note, "seconds": [round(made - start, 1), round(time.time() - made, 1)]}
    if not stopped:
        points = [x for t in v["criteria"].values() for x in t["violated_by_point_estimates"]]
        out |= {"critical": {t: c["detail"][:400] for t, c in v["critical_checks"].items() if not c["passed"]},
                "outcome_without_checks": verdict.outcome(points, [], v["named_conditions"]).value, "named": [n[:160] for n in v["named_conditions"]],
                "totals_in_A": {ac: float(f"{t['total_upper'] / t['limit']:.4g}") for ac, t in v["criteria"].items()}, "unlisted": v["unlisted_encounters"]}
    return out


def _previous(world: dict, release: str, seed: int, raw: pathlib.Path) -> dict:
    """{release before: its evidence} in the same world: the standard process checks every release beside the others."""
    before = definitions.RELEASES[definitions.RELEASES.index(release) - 1]
    path = raw / f"evidence-{before}-{world_id(world)}-{seed}.json"
    if not path.exists():
        run = Context().run(before, seed, definitions.RELEASES.index(before) + 1, world=world, findings=[], gate="report")
        path.write_text(json.dumps(run.evidence), encoding="utf-8")
    return {before: json.loads(path.read_text(encoding="utf-8"))}


# ---- jobs --------------------------------------------------------------------------------------------------------------------------------------------

def entries() -> dict[str, dict]:
    """Everything that is run: D1 to D12, their variants, S01 to S10; D7 also without the real simulation."""
    worlds = _sealed_worlds()
    out = {**DEFECTS, **VARIANTS, "D7 replicate": {**DEFECTS["D7"], "full": (), "title": "As D7, in a replicate without the random simulation"}}
    return {**out, **{k: {**CLEAN, **d, "world": worlds[k], "reading": "as its author wrote it", "harm": d["effect"]} for k, d in sealed.SEALED.items()}}


def clean_key(entry: dict, seed: int) -> str:
    return "|".join(["clean", world_id(entry["world"]), entry["release"], "+".join(entry["full"]) or "replicate", str(seed)])


def read_rows(path: pathlib.Path) -> dict[str, dict]:
    return {r["key"]: r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())} if path.exists() else {}


@contextlib.contextmanager
def _caches(raw: pathlib.Path):
    """Rows of the line integration and surprise levels depend on the plan only and take minutes to compute; they are kept between calls."""
    path = raw / f"cache-{strategy.digest(strategy.input_hashes())[:12]}.pickle"
    if path.exists():
        pools, levels = pickle.loads(path.read_bytes())
        credibility._POOLS.update(pools)
        strategy._LEVELS.update(levels)
    size = len(credibility._POOLS), len(strategy._LEVELS)
    try:
        yield
    finally:
        if (len(credibility._POOLS), len(strategy._LEVELS)) != size:
            path.write_bytes(pickle.dumps((credibility._POOLS, strategy._LEVELS)))


class _Last(OrderedDict):
    """A small memory: the last `size` results by key."""

    def __init__(self, size: int):
        super().__init__()
        self.size = size

    def get_or(self, key, compute):
        if key not in self:
            self[key] = compute()
            while len(self) > self.size:
                self.popitem(last=False)
        self.move_to_end(key)
        return self[key]


@contextlib.contextmanager
def _remembering():
    """Same functions, same numbers, less repetition (tests/test_defects.py compares): the drive of a world is made once for the clean programme and
    all defects in it, a crude sample of an unchanged twin is integrated once, and YAML files are copied by pickle. Checks and process stay as they are."""
    texts, drives, integrals = _Last(64), _Last(1), _Last(48)
    old = {"read": definitions.read_yaml, "load": trace.load_all, "drive": process_run.drive, "integral": kernels.line_integral}
    data = lambda a: hashlib.sha256(np.ascontiguousarray(a).tobytes()).digest()

    def read(path):
        path = pathlib.Path(path).resolve()
        return pickle.loads(texts.get_or((str(path), path.stat().st_mtime_ns), lambda: pickle.dumps(old["read"](path))))

    def load(folder=trace.WP_DIR):
        return pickle.loads(texts.get_or(("all", str(folder)), lambda: pickle.dumps(old["load"](folder))))

    def drive(release, hours, seed, w=None):
        return drives.get_or((release, hours, seed, strategy.digest(w)), lambda: old["drive"](release, hours, seed, w))

    def integral(p, U, F, C, grid=801, umax=9.0, threads=2, offset=None):
        make = lambda: old["integral"](p, U, F, C, grid, umax, threads, offset)
        return dict(integrals.get_or((strategy.block_key(p), data(U), data(F), data(C), grid, umax), make)) if offset is None and len(U) >= 20_000 else make()

    definitions.read_yaml, trace.load_all, process_run.drive, kernels.line_integral = read, load, drive, integral
    try:
        yield
    finally:
        definitions.read_yaml, trace.load_all, process_run.drive, kernels.line_integral = old["read"], old["load"], old["drive"], old["integral"]


def work(jobs: list[tuple[str, dict, int, str]], path: pathlib.Path, seconds: float) -> int:
    """Run the jobs (key, entry, seed, gate) that have no line in `path` yet, until the time is used up; returns how many are left."""
    path.parent.mkdir(parents=True, exist_ok=True)
    start, done, longest = time.time(), read_rows(path), 45.0
    todo = [j for j in jobs if j[0] not in done]
    with _caches(path.parent), _remembering():
        for i, (key, entry, seed, gate) in enumerate(todo):
            t = time.time()
            if t - start + longest > seconds:
                return len(todo) - i
            try:
                row = programme(entry, seed, path.parent, start + seconds - 60, gate)
            except TimeUp:
                return len(todo) - i
            except Exception as error:                   # a programme that breaks is a result too: it has no evidence and no named check
                row = {"release": entry["release"], "world": world_id(entry["world"]), "seed": seed, "error": f"{type(error).__name__}: {error}"[:400]}
            with path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"key": key, **row}, ensure_ascii=False) + "\n")
            longest = max(longest, time.time() - t)
            print(f"{key} seed {seed}: {row.get('outcome', row.get('error'))}; {row.get('seconds')}; failed {list(row.get('failed', {}))} critical {len(row.get('critical', {}))}", flush=True)
    return 0


def defect_jobs(only: list[str] | None = None) -> list[tuple]:
    out, seen = [], set()
    chosen = {k: e for k, e in entries().items() if not only or k in only}
    order = lambda v: (bool(v[1]["full"]), clean_key(v[1], 0))      # long simulations last; one world after the other: its drive is made once
    for full, seed in [(f, s) for f in (False, True) for s in SEEDS]:
        for k, e in sorted((v for v in chosen.items() if bool(v[1]["full"]) == full), key=order):
            clean = clean_key(e, seed)
            if clean not in seen:
                seen.add(clean)
                out.append((clean, {**CLEAN, **{f: e[f] for f in ("world", "release", "full")}}, seed, "report"))
            out.append((f"{k}|{seed}", e, seed, "report"))
    return out


def clean_jobs() -> list[tuple]:
    return [(f"clean|{seed}", CLEAN, seed, "enforce") for seed in CLEAN_SEEDS]


# ---- summary --------------------------------------------------------------------------------------------------------------------------------------------

def seen(defect: dict, clean: dict) -> tuple[list[str], list[str]]:
    """(names from rx1.process.checks, critical checks of the verdict) that fail with the defect and pass in the clean programme."""
    if "failed" not in defect or "failed" not in clean:                     # a programme that broke has no checks
        return [], []
    return tuple(sorted(set(defect.get(k, {})) - set(clean.get(k, {}))) for k in ("failed", "critical"))


def judge(key: str, entry: dict, rows: dict) -> dict:
    """The defect over its seeds: which checks found it, and what the verdict would have been without them."""
    seeds, by_check, by_verdict = [], Counter(), Counter()
    for seed in SEEDS:
        d, c = rows.get(f"{key}|{seed}"), rows.get(clean_key(entry, seed))
        if d is None or c is None:
            continue
        a, b = seen(d, c)
        by_check.update(a)
        by_verdict.update(b)
        line = {"seed": seed, "checks": {k: d["failed"][k] for k in a}, "critical_checks_of_the_verdict": {k: d["critical"][k] for k in b}, "detected": bool(a or b), "note": d.get("note", {}),
                "failed_in_the_clean_programme_too": sorted(set(d.get("failed", {})) & set(c.get("failed", {}))), "error": d.get("error")}
        if "totals_in_A" in d and "totals_in_A" in c:
            line |= {"outcome": [c["outcome"], d["outcome"]], "outcome_by_the_numbers_alone": [c["outcome_without_checks"], d["outcome_without_checks"]], "gate_passed": [c["gate"], d["gate"]],
                     "unlisted_encounters": [c["unlisted"], d["unlisted"]], "totals_in_A": {ac: [c["totals_in_A"][ac], x] for ac, x in d["totals_in_A"].items()}}
        seeds.append(line)
    n = sum(s["detected"] for s in seeds)
    out = {k: entry[k] for k in ("title", "clause", "reading", "harm")} | {"world": world_id(entry["world"]), "release": entry["release"], "seeds_run": len(seeds), "detected_in": n, "detected": n >= DETECTED_IF,
           "by_checks": dict(by_check.most_common()), "by_the_verdict": dict(by_verdict.most_common()),
           "found_only_by_the_verdict": n >= DETECTED_IF and sum(bool(s["checks"]) for s in seeds) < DETECTED_IF, "seeds": seeds}
    return out | {"effect": effect(seeds)} | ({"a_check_that_would_find_it": WOULD_FIND.get(key, "not analysed")} if seeds and not out["detected"] else {})


def effect(seeds: list[dict]) -> str:
    """What the numbers alone would have said, without any check: outcome clean -> with the defect, and the total that moves most."""
    told = [s for s in seeds if "totals_in_A" in s]
    if not told:
        return "the programme stops: " + "; ".join(sorted({s["error"] for s in seeds if s["error"]})) if seeds else "not run"
    moves = {ac: [math.exp(np.mean([math.log(max(s["totals_in_A"][ac][i], 1e-12)) for s in told])) for i in (0, 1)] for ac in told[0]["totals_in_A"]}
    ac = max(moves, key=lambda k: abs(math.log(moves[k][1] / moves[k][0])))
    outcomes = Counter(" -> ".join(s["outcome_by_the_numbers_alone"]) for s in told)
    change = f"largest change {ac} {moves[ac][0]:.2g} -> {moves[ac][1]:.2g} A" if abs(moves[ac][1] / moves[ac][0] - 1) > 0.02 else "no total changes by more than 2 %"
    listed = lambda c: ", ".join(f"{k} ({n})" for k, n in c.most_common())
    # where the clean programme is stopped by a check of its own, a defect can also silence that check
    real = Counter(" -> ".join(s["outcome"]) for s in told if s["outcome"][0] != s["outcome_by_the_numbers_alone"][0])
    return f"{listed(outcomes)}; {change}" + (f"; outcome of the programme with its own checks: {listed(real)}" if real else "")


def false_alarms(rows: list[dict]) -> dict:
    """Share of clean programmes in which any check fails. The metric uses the share, the upper limit stands beside it."""
    n, fired, by = len(rows), sum(bool(r.get("failed")) for r in rows), Counter(k for r in rows for k in r.get("failed", {}))
    return {"programmes": n, "planned": len(CLEAN_SEEDS), "with_a_failed_check": fired, "share": fired / n if n else None, "upper_95": float(clopper_pearson_upper(fired, n, 0.95)) if n else None,
            "by_check": dict(by.most_common()), "messages": [{"seed": r["seed"], **r["failed"]} for r in rows if r.get("failed")], "programmes_that_broke": [r["error"] for r in rows if "error" in r],
            "outcomes": dict(Counter(r.get("outcome", "broken") for r in rows)), "critical_checks_of_the_verdict": dict(Counter(k for r in rows for k in r.get("critical", {})))}


def clean_controls(rows: dict) -> dict:
    """The programmes without a defect that the table is compared with. Their worlds are built so that a defect matters, so a check can fail there
    for a good reason; it then counts for no defect in that world."""
    clean, by = {k: r for k, r in rows.items() if k.startswith("clean|")}, {}
    for k, r in clean.items():
        for name, message in r.get("failed", {}).items():
            by.setdefault(name, {"programmes": 0, "with_the_real_simulation_of_one_scenario": 0, "example": message.split(";")[0]})
            by[name]["programmes"] += 1
            by[name]["with_the_real_simulation_of_one_scenario"] += k.split("|")[3] != "replicate"
    return {"programmes": len(clean), "with_a_failed_check": sum(bool(r.get("failed")) for r in clean.values()), "by_check": by}


def summary(raw: pathlib.Path) -> dict:
    """Content of evidence/audit/defects.json."""
    definitions.require((raw / f"cache-{strategy.digest(strategy.input_hashes())[:12]}.pickle").exists(), "the raw data were made with other process code than this tree has")
    rows, clean = read_rows(raw / "defects.jsonl"), list(read_rows(raw / "false_alarms.jsonl").values())
    table = {k: judge(k, e, rows) for k, e in entries().items()}
    part = lambda keys: {k: table[k] for k in keys}
    count = lambda t: {"detected": sum(v["detected"] for v in t.values()), "of": len(t), "complete": all(v["seeds_run"] == len(SEEDS) for v in t.values()),
                       "missed": [k for k, v in t.items() if v["seeds_run"] and not v["detected"]], "only_by_the_verdict": [k for k, v in t.items() if v["found_only_by_the_verdict"]]}
    opened, hidden = part(DEFECTS), part(sealed.SEALED)
    return {"step": "defects", "note": "Fictional RX-1, toy worlds around the prior of the twin. One replicate programme per seed.", "rule": __doc__.split("Decision rule")[1].split("python3 -m")[0].strip(),
            "checks": {"file": "rx1/process/checks.py", "number": len(checks.CHECKS), "sha256": hashlib.sha256(pathlib.Path(checks.__file__).read_bytes()).hexdigest()}, "process_hashes": strategy.input_hashes(),
            "seeds": list(SEEDS), "detected_if_at_least": DETECTED_IF, "open": count(opened), "sealed": count(hidden), "false_alarms": false_alarms(clean), "clean_controls": clean_controls(rows),
            "defects": opened, "sealed_defects": hidden, "variants_not_counted": part(k for k in table if k not in opened and k not in hidden)}


def official(folder: pathlib.Path) -> dict:
    """All checks on the evidence of the official run, with the raw data repeated from the seeds of its plan (rx1.process.checks does the same)."""
    releases = {}
    for d in sorted(p for p in folder.glob("R*") if all((p / f"{s}.json").exists() for s in EVIDENCE_STEPS)):
        releases[d.name] = {s: json.loads((d / f"{s}.json").read_text(encoding="utf-8")) for s in EVIDENCE_STEPS}
    out = {}
    for release, ev in releases.items():
        context = checks.context_from_nature(ev["plan"]["result"]["plan"]) if ev["plan"]["result"]["gate"]["passed"] else {}
        results = checks.run_checks(ev, trace.load_all(), {**context, "other_releases": releases})
        out[release] = {"outcome": ev["verdict"]["result"]["outcome"], "stopped_at_the_gate": not ev["plan"]["result"]["gate"]["passed"], "checks": len(results), "passed": sum(ok and not m.startswith("not applicable") for ok, m in results.values()),
                        "not_applicable": sum(m.startswith("not applicable") for _, m in results.values()),
                        "failed": {k: m for k, (ok, m) in results.items() if not ok}, "critical_checks_failed": ev["verdict"]["result"].get("failed_checks", []),
                        "evidence_sha256": {s: hashlib.sha256((folder / release / f"{s}.json").read_bytes()).hexdigest() for s in EVIDENCE_STEPS}}
    return {"step": "official_checks", "note": "Fictional RX-1. A check that fails here is a finding, not a reason to change the check.", "checks_sha256": hashlib.sha256(pathlib.Path(checks.__file__).read_bytes()).hexdigest(),
            "process_hashes": strategy.input_hashes(), "releases": out}


def write(name: str, content: dict) -> None:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    (EVIDENCE / name).write_text(json.dumps(strategy.rounded(content), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", type=pathlib.Path, required=True, help="folder for the raw results, outside the repository")
    ap.add_argument("--only", nargs="+", help="D1 .. D12, 'D4 by day', S01 .. S10")
    ap.add_argument("--false-alarms", action="store_true")
    ap.add_argument("--official", type=pathlib.Path, help="folder with <release>/<step>.json")
    ap.add_argument("--summary", action="store_true")
    ap.add_argument("--seconds", type=float, default=270.0, help="start no new programme that would end after this time")
    a = ap.parse_args(argv)
    if a.official:
        write("official_checks.json", official(a.official))
    elif a.summary:
        write("defects.json", summary(a.raw))
    else:
        left = work(clean_jobs(), a.raw / "false_alarms.jsonl", a.seconds) if a.false_alarms else work(defect_jobs(a.only), a.raw / "defects.jsonl", a.seconds)
        print(f"{left} programmes left")
    return 0


if __name__ == "__main__":
    sys.exit(main())
