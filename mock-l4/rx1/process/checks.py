"""Automatic checks of the standard process: what an assessor can see in the files of one release (Clauses 5 to 13).

    CHECKS                                      {name: function}; every function has .clause and .reason
    run_checks(evidence, workproducts, context) {name: (passed, message)}
    context_from_nature(plan, world)            raw data that the evidence refers to: the logs and the proving-ground runs
    python3 -m rx1.process.checks <evidence folder> [--world file.yaml]

evidence: {step: content of the evidence file} of one release. workproducts: rx1.trace.load_all().
context: {"logs": {LS: EncounterLog}, "proving_ground": ProvingGround, "other_releases": {release: evidence}}; the last one is optional.
A check never reads the truth. A check that cannot run (file or raw data missing, broken content) fails.

False alarms: comparisons of recorded numbers and arithmetic are deterministic. Checks that compare with chance state their rate in
`reason`; each is at most 1e-3 per release, under the model that the check names.
"""
from __future__ import annotations

import argparse
import contextlib
import hashlib
import json
import math
import pathlib
import sys

import numpy as np
import yaml
from scipy.stats import binom

from rx1 import kernels, kernels_ref, trace, twin, world
from rx1.contracts import ALPHA_PER_ATTEMPT, EVIDENCE_STEPS, LINE, LOG_COLUMNS, TIERS
from rx1.nature import drive, proving_ground
from rx1.process import credibility, strategy, unknown, verdict
from rx1.stats.bounds import thinned_upper
from rx1.stats.unknown import surprise_power_lower

CHECKS: dict = {}
G, DRIVE = LOG_COLUMNS.index("g"), LOG_COLUMNS.index("drive")
CRUDE_ROWS = 50_000          # rows of the independent crude sample per scenario; variable 9 is integrated exactly
OUTCOME_RUNS = 500_000     # runs of the twin that is held against the log
SHARE_OFF, SHARE_SIGMAS = 0.10, 3.0   # shares of night and wet road against the trip plan: relative limit (R-12) and sampling errors on top
THIN_ROWS, THIN_SHARE, FACTOR_ROWS = 30, 0.10, 100   # R-12: rows of a combination (TEST-101), share of q of the thinner ones; VT-18
ROWS_SIGMAS, ROWS_RATIO, ROWS_ERROR = 4.0, 0.10, 0.20   # row method against simulation and the claimed error of the rows (R-12)
RATE_OFF = 3.0               # factor between a measured rate and the planned one that needs an explanation (ASSUMPTION)
MEDIAN_OFF = 0.03            # difference of ln x9 between twin and log that is accepted; the planted defect of SPEC 8 is 0.14 (ASSUMPTION)
OUTCOME_OFF = 1.5            # factor between P(HB) or P(collision) of twin and log that is accepted (ASSUMPTION)
FEW_EVENTS = 20              # fewer events than this in the log and in the twin's expectation are not compared
REL = 1e-4                   # evidence files hold 6 significant digits


def check(clause: str, reason: str, needs: tuple[str, ...] = ()):
    """Register a check. needs: steps whose results it reads; a release that stopped at the gate has none, then it does not apply."""
    def add(f):
        f.clause, f.reason, f.needs = clause, reason, needs
        CHECKS[f.__name__] = f
        return f
    return add


def run_checks(evidence: dict[str, dict], workproducts: dict, context: dict | None = None) -> dict[str, tuple[bool, str]]:
    """{check name: (passed, message)} for one release."""
    context, out = dict(context or {}), {}
    try:
        plan = evidence["plan"]["result"]["plan"]
        stopped = not evidence["plan"]["result"]["gate"]["passed"] and all(evidence[s]["result"].get("status") == "not performed" for s in EVIDENCE_STEPS[1:])
        listed = strategy.listing(plan["release"], plan["conditions"]["findings"])
    except (KeyError, TypeError, AttributeError) as error:
        return {name: (False, f"no readable plan in the evidence: {error!r}") for name in CHECKS}
    with listed:
        for name, f in CHECKS.items():
            if stopped and f.needs:
                out[name] = (True, "not applicable: the release stopped at the gate before the drive")
                continue
            try:
                problems = list(f(evidence, workproducts, context))
            except Exception as error:                      # broken evidence must never pass
                problems = [f"could not be run: {type(error).__name__}: {error}"]
            out[name] = (not problems, "; ".join(problems[:6]) + (f"; and {len(problems) - 6} more" if len(problems) > 6 else "") if problems else "ok")
    return out


def context_from_nature(plan: dict, world_=None) -> dict:
    """The raw data of one release, repeated from the seeds of its plan: what the assessor would get from the data store."""
    with strategy.listing(plan["release"], plan["conditions"]["findings"]):
        return {"logs": drive(plan["release"], plan["hours"], plan["seeds"]["drive"], world_),
                "proving_ground": proving_ground(plan["release"], credibility.cases(plan), plan["seeds"]["proving_ground"], world_)}


# ---- helpers -----------------------------------------------------------------------------------------------------------------

def _plan(ev):
    return ev["plan"]["result"]["plan"]


def _close(a, b, rel: float = REL) -> bool:
    return math.isclose(a, b, rel_tol=rel, abs_tol=1e-15)


def _file_hash(content: dict) -> str:
    """SHA-256 of an evidence file as rx1.process.run writes it."""
    text = json.dumps(content, indent=1, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    return hashlib.sha256(text.encode()).hexdigest()


def _block(ev, ls: str, family: str | None = None):
    """Block of the twin, rebuilt from the numbers in EV-credibility."""
    scenario = ev["credibility"]["result"]["scenarios"][ls]
    return twin.params(_plan(ev)["release"], ls, credibility.from_json(scenario["twin"][family or scenario["best_family"]]))


def _random(ev):
    return ev["random"]["result"]["scenarios"]


def _members(plan, group: str) -> list[str]:
    return [ls for ls, s in plan["scenarios"].items() if s["group"] == group]


# ---- Clauses 5 to 7: definitions ---------------------------------------------------------------------------------------------

@check("5-13", "A dead link, a missing label or an item without a neighbour means that part of the argument carries nothing")
def work_products_complete(ev, wp, ctx):
    yield from trace.validate(wp)
    yield from (f"{k}: {why}" for k, why in trace.orphans(trace.graph(wp)))


@check("6.5", "A hazardous event without a serious and a fatal criterion is never counted against anything")
def criteria_and_events_linked(ev, wp, ctx):
    hazards, scenarios, plan = wp["cl06_hazards"], wp["cl06_scenarios"]["scenarios"], _plan(ev)
    events, criteria = hazards["hazardous_events"], hazards["acceptance_criteria"]
    active = {k for k, v in events.items() if v["status"] == "active"}
    for he in sorted(active):
        for tier in TIERS:
            if not any(he in c["he"] and c["tier"] == tier and c["harm_group"] == events[he]["harm_group"] for c in criteria.values()):
                yield f"{he} has no {tier} criterion of its harm group"
        if not any(he == s["he"] for s in scenarios.values()):
            yield f"{he} has no scenario"
    yield from (f"{k} names {he}, which is no active event" for k, c in criteria.items() for he in c["he"] if he not in active)
    yield from (f"{ls} belongs to {s['he']}, which is no active event of its group" for ls, s in scenarios.items()
                if s["he"] not in active or events[s["he"]]["harm_group"] != s["harm_group"])
    if set(plan["criteria"]) != set(criteria) or any(not _close(plan["criteria"][k]["limit"], float(criteria[k]["limit"])) for k in plan["criteria"]):
        yield "the criteria of the plan are not those of cl06_hazards"
    judged = ev["verdict"]["result"].get("criteria")
    if judged is not None and set(judged) != set(plan["criteria"]):
        yield "the verdict does not judge every criterion"


@check("6, 9", "A gap leaves an encounter without budget; an overlap counts it twice")
def encounter_rule_closed(ev, wp, ctx):
    rule, scenarios = wp["cl06_scenarios"]["encounter_rule"], wp["cl06_scenarios"]["scenarios"]
    gaps, overlaps = trace.mece(wp)
    if gaps:
        yield f"{len(gaps)} combinations without a row, first {gaps[0]}"
    if overlaps:
        yield f"{len(overlaps)} combinations with several rows, first {overlaps[0][0]}"
    results = {row["result"] for row in rule["table"]}
    yield from (f"the rule names {r}, which is no scenario" for r in sorted(results - set(scenarios) - {"absent"}))
    yield from (f"no row of the rule leads to {ls}" for ls, s in scenarios.items() if ls not in results and s["mode"] == "encounter")
    if set(_plan(ev)["scenarios"]) != set(scenarios):
        yield "the plan does not have the scenarios of cl06_scenarios"


@check("7, 10", "A triggering condition without a test result is known and not treated", ("known",))
def triggering_conditions_tested(ev, wp, ctx):
    tests = ev["known"]["result"]["tests"]
    for tc in wp["cl07_triggers"]["triggering_conditions"]:
        t = tests.get(f"TEST-4{tc[3:]}")
        if not t or t.get("tc") != tc or t.get("result") not in ("passed", "failed", "not decided in the mock"):
            yield f"{tc} has no result of its corner test"
        elif len(t.get("points", ())) < 3:
            yield f"{tc}: {len(t.get('points', ()))} points, at least 3 are needed"
    new = ev["known"]["result"]["new_conditions"]
    wanted = [f"finding {f['key']}, {ls}" for f in _plan(ev)["conditions"]["findings"] for ls in f["ls"]]
    wanted += [k for k, v in ev["known"]["result"].get("interactions", {}).items() if v["own_condition"]]
    yield from (f"{k}: no corner test" for k in wanted if new.get(k, {}).get("result") not in ("passed", "failed", "covered", "not decided in the mock"))
    if tc_missing := sorted(set(wp["cl07_triggers"]["triggering_conditions"]) - set(_plan(ev)["conditions"]["triggering_conditions"])):
        yield f"not on the frozen list: {tc_missing}"


# ---- Clause 9: plan, budgets, error rates ------------------------------------------------------------------------------------

@check("9", "A plan changed after data were seen makes every bound worthless")
def plan_hash_unchanged(ev, wp, ctx):
    plan, stored = _plan(ev), ev["plan"]["plan_hash"]
    if strategy.freeze(plan) != stored:
        yield "the plan or an input file is not the one that was hashed"
    yield from (f"{s} carries another plan hash" for s, f in ev.items() if f["plan_hash"] != stored)


@check("9", "A plan that was edited and hashed again still differs from what the frozen rules give")
def plan_follows_rules(ev, wp, ctx):
    plan = _plan(ev)
    run = plan["run"]
    again = strategy.plan(plan["release"], plan["attempt"], plan["conditions"]["findings"], plan["seed"], plan["hours"], run["mode"], run["gate"],
                          run["official_world"])
    yield from (f"'{k}' differs from what the rules give" for k in sorted(set(plan) | set(again)) if plan.get(k) != again.get(k))


@check("9, 12", "Files carry no clock; the order plan before data before verdict is shown only by the chain of hashes")
def files_in_order(ev, wp, ctx):
    if ev["plan"]["input_hashes"] != strategy.input_hashes():
        yield "plan: the input files have changed since it was written"
    for i, step in enumerate(EVIDENCE_STEPS[1:], 1):
        for before in EVIDENCE_STEPS[:i]:
            if ev[step]["input_hashes"].get(before) != _file_hash(ev[before]):
                yield f"{step} was not made from this {before}"
                break


@check("9", "Budgets set by test effort, or reserves that were spent, hide concentrated risk")
def budgets_and_reserves(ev, wp, ctx):
    plan, defs = _plan(ev), wp["cl06_scenarios"]["scenarios"]
    if plan["reserve"] != {"hb6": 0.1, "unlisted": 0.1}:
        yield f"reserves are {plan['reserve']}, not 0.1 and 0.1"
    for ac, c in plan["criteria"].items():
        members = _members(plan, c["group"])
        total = sum(defs[k]["e_k"]["value"] for k in members)
        for ls in members:
            b = 0.8 * c["limit"] * defs[ls]["e_k"]["value"] / total
            if not (_close(plan["scenarios"][ls]["b"][c["tier"]], b) and _close(plan["scenarios"][ls]["limit"][c["tier"]], 3 * b)):
                yield f"budget of {ls} {c['tier']} is not 0.8 A e_k / sum e"
        if not _close(sum(plan["scenarios"][k]["b"][c["tier"]] for k in members), 0.8 * c["limit"]):
            yield f"{ac}: the budgets do not add up to 0.8 A"
        judged = ev["verdict"]["result"].get("criteria", {}).get(ac)
        if judged and any(not _close(judged["ls_limit"][k], plan["scenarios"][k]["limit"][c["tier"]]) for k in members):
            yield f"{ac}: the verdict uses other limits of condition (2) than the plan"


@check("9, 12", "Bounds that together use more error rate than the attempt has do not hold at the stated confidence")
def error_shares_add_up(ev, wp, ctx):
    plan = _plan(ev)
    alpha, errors = ALPHA_PER_ATTEMPT[plan["attempt"]], plan["errors"]
    if not _close(errors["alpha"], alpha):
        yield f"alpha {errors['alpha']} is not that of attempt {plan['attempt']}"
    for g, e in errors["groups"].items():
        needed = {f"{kind} {ls}" for ls in _members(plan, g) for kind in ("rate", "q", "parameter region")} | {"rate of unlisted conditions", "power"}
        if set(e["bounds"]) != needed or e["count"] != len(needed) or len(e["bounds"]) != len(needed):
            yield f"{g}: the list of bounds is not complete"
        if e["per_bound"] * len(needed) > alpha * (1 + REL) or e["per_power_cell"] * e["power_cells"] > e["per_bound"] * (1 + REL) or e["power_cells"] != len(plan["surprise"]["cells"][g]):
            yield f"{g}: the shares add up to more than alpha"
    for ls, r in errors["parameter_region"].items():
        if r["per_part"] * len(r["parts"]) > errors["groups"][plan["scenarios"][ls]["group"]]["per_bound"] * (1 + REL):
            yield f"{ls}: the shares of the parameter region are too large"
    if "status" in ev["exposure"]["result"]:
        return
    for ls, s in plan["scenarios"].items():
        conf = 1 - errors["groups"][s["group"]]["per_bound"]
        for step, used in (("exposure", ev["exposure"]["result"]["scenarios"][ls]["confidence"]), ("random", _random(ev)[ls]["confidence"])):
            if not used >= conf - 1e-7:
                yield f"{step} {ls}: bound at {used:.6g}, the plan asks {conf:.6g}"


@check("9, 12", "A release that stopped must be rejected and have no results; one that did not stop must have all of them")
def gate_and_missing_steps_consistent(ev, wp, ctx):
    passed = ev["plan"]["result"]["gate"]["passed"]
    skipped = [s for s in EVIDENCE_STEPS[1:] if ev[s]["result"].get("status") == "not performed"]
    over = ev["plan"]["result"]["gate"]["scenarios_over_the_limit"] + ev["plan"]["result"]["gate"]["failed_tests"]
    if passed != (not over):
        yield "the gate result contradicts its own list"
    if passed and skipped:
        yield f"gate passed, but not performed: {skipped}"
    if not passed and not skipped and _plan(ev)["run"]["gate"] == "enforce":
        yield "the gate is closed and enforced, but the release was driven"
    if not passed and skipped and (skipped != list(EVIDENCE_STEPS[1:]) or ev["verdict"]["result"].get("outcome") != "reject"):
        yield "gate closed, but the release is not rejected with all later steps empty"


@check("9, 12", "Evidence of another release, seed or attempt, or a result carried over, says nothing about this release")
def evidence_of_this_release(ev, wp, ctx):
    plan = _plan(ev)
    for step in EVIDENCE_STEPS:
        f = ev[step]
        wrong = [k for k in ("release", "seed", "attempt") if f[k] != plan[k]] + (["step"] if f["step"] != step else [])
        if wrong or not f["input_hashes"] or not f["result"]:
            yield f"{step}: {', '.join(wrong) or 'no inputs or no result'} not of this release"
    for release, other in ctx.get("other_releases", {}).items():
        if release == plan["release"]:
            continue
        for step in ("exposure", "credibility", "known", "random", "surprise"):
            if "status" not in ev[step]["result"] and ev[step]["result"] == other[step]["result"]:
                yield f"{step}: result equal to that of {release}"
        for ls, v in _random(ev).items() if "status" not in ev["random"]["result"] else ():
            old = other["random"]["result"].get("scenarios", {}).get(ls)
            if old and all(v["tiers"][t]["q"] == old["tiers"][t]["q"] for t in TIERS):
                yield f"random {ls}: q equal to that of {release}"


# ---- Clause 9 and 11: data of the drive --------------------------------------------------------------------------------------

@check("9, 11.4", "Numbers that do not follow from the logs were typed, taken from elsewhere or mixed with seeded cases", ("exposure",))
def counts_follow_from_logs(ev, wp, ctx):
    plan, logs, rates = _plan(ev), ctx["logs"], ev["exposure"]["result"]
    for ls in plan["scenarios"]:
        log, s = logs[ls], rates["scenarios"][ls]
        counts, hours = log.per_drive[:, 1], log.per_drive[:, 0]
        if log.release != plan["release"] or not _close(hours.sum(), plan["hours"]):
            yield f"{ls}: the log is not the drive of the plan"
        if (s["count"], s["count_hb"], s["drives"], s["drives_with_events"]) != (log.n, log.n_hb, len(counts), int(np.count_nonzero(counts))):
            yield f"{ls}: counts of EV-exposure differ from the log"
        if not (_close(s["hours"], hours.sum()) and _close(s["rate"], counts.sum() / hours.sum())):
            yield f"{ls}: rate is not count / hours"
        if ev["credibility"]["counts"].get(ls) != log.n or ev["exposure"]["counts"].get(ls) != log.n:
            yield f"{ls}: a later step uses another number of encounters than the log has"
        if len(log.sample) != min(log.n, len(log.sample)) or (log.n <= 100_000 and len(log.sample) != log.n):
            yield f"{ls}: the sample has {len(log.sample)} rows for {log.n} encounters"
        if ev["random"]["counts"].get(ls) != plan["scenarios"][ls]["runs"]:
            yield f"{ls}: not the planned number of simulation runs"


@check("9", "Frames or repeated rows counted as encounters shrink every bound; independent encounters do not come in equal blocks. "
       "False alarm below 2^-30", ("exposure",))
def units_are_independent(ev, wp, ctx):
    plan = _plan(ev)
    for ls, log in ctx["logs"].items():
        counts = log.per_drive[:, 1].astype(np.int64)
        if counts.sum() != log.n:
            yield f"{ls}: the drives add up to {counts.sum()}, the log counts {log.n}"
        busy = counts[counts > 0]
        if len(busy) >= 30 and np.gcd.reduce(busy) > 1:
            yield f"{ls}: every drive count is a multiple of {np.gcd.reduce(busy)}"
        rows = log.sample[:, :LINE + 1]
        repeated = len(rows) - len(np.unique(rows, axis=0))
        if repeated:
            yield f"{ls}: {repeated} rows of the sample are copies"
        ratio = counts.sum() / log.per_drive[:, 0].sum() / plan["scenarios"][ls]["lam_plan"]
        expected = plan["scenarios"][ls]["lam_plan"] * plan["hours"]
        if expected >= 100 and not 1 / RATE_OFF <= ratio <= RATE_OFF:
            yield f"{ls}: rate {ratio:.2g} times the planned one"


@check("9", "Clustering in drives makes a rate less certain than its total count suggests; the bound has to carry it", ("exposure",))
def rate_bounds_carry_the_clusters(ev, wp, ctx):
    plan = _plan(ev)
    for ls, log in ctx["logs"].items():
        s, counts, hours = ev["exposure"]["result"]["scenarios"][ls], log.per_drive[:, 1], log.per_drive[:, 0]
        mean = counts.sum() / hours.sum()
        spread = np.mean((counts - mean * hours) ** 2) / max(mean * hours.mean(), 1e-300)
        if not _close(s["variance_over_poisson"], spread, 1e-3):
            yield f"{ls}: over-dispersion {s['variance_over_poisson']:.3g} stated, {spread:.3g} in the log"
        upper, method = unknown.rate_upper(counts, hours, 1 - plan["errors"]["groups"][plan["scenarios"][ls]["group"]]["per_bound"])
        if s["method"] != method or s["rate_upper"] < upper * (1 - REL) or not s["rate_upper"] > s["rate"]:
            yield f"{ls}: bound {s['rate_upper']:.6g}, the drives give {upper:.6g} ({method})"


@check("9", f"Routes that do not represent the trips give rates for another operation. Shares of night and wet road off by more than "
       f"{SHARE_OFF:.0%} plus {SHARE_SIGMAS:g} standard errors fail; false alarm below 1e-3 for the smallest logs, far less for large ones. "
       "The mock log has no districts and no hour", ("exposure",))
def routes_represent_the_trip_plan(ev, wp, ctx):
    stated = ev["exposure"]["result"]["routes"]
    for ls, log in ctx["logs"].items():
        prior = twin.prior(ls)["factors"]
        for i, name in ((0, "night"), (1, "wet_road")):
            planned, share = prior[i]["p_on"], float(log.sample_f[:, i].mean())
            if abs(share - planned) > SHARE_OFF * planned + SHARE_SIGMAS * math.sqrt(planned * (1 - planned) / len(log.sample_f)):
                yield f"{ls}: {name} in {share:.3f} of the encounters, trip plan {planned:.3f}"
            if not _close(stated["shares"][name][ls]["share"], share, 1e-3):
                yield f"{ls}: EV-exposure states {stated['shares'][name][ls]['share']:.3f} for {name}, the log has {share:.3f}"
    if stated["outside"]:
        yield f"EV-exposure itself reports: {stated['outside'][0]}"


def _rare_factors(ev, ctx):
    """{LS: {factor name: encounters}} below the minimum of VT-18, counted in the stored rows of the logs; found conditions included.
    The log keeps the first 100 encounters of every combination, so a factor with fewer than 100 stored rows is counted exactly."""
    out = {}
    for ls, log in ctx["logs"].items():
        names = {i: f["name"] for i, f in world.load_ls()[ls]["factors"].items() if f["name"] != world.RESERVED}
        names |= {f["index"]: f"finding {f['key']}" for f in _plan(ev)["conditions"]["findings"] if ls in f["ls"]}
        kept = log.combos_f.sum(axis=0)
        out[ls] = {name: int(kept[i]) for i, name in names.items() if kept[i] < FACTOR_ROWS}
    return out


@check("9, 12", "A factor or found condition met in fewer than 100 encounters has numbers that were not learned from data; it must stand "
       "in EV-exposure and in the verdict (VT-18, R-12)", ("exposure",))
def rare_factors_are_named(ev, wp, ctx):
    named, staged = ev["verdict"]["result"]["named_conditions"], _plan(ev)["proving_ground"]["scenarios"]
    for ls, rare in _rare_factors(ev, ctx).items():
        stated = ev["exposure"]["result"]["scenarios"][ls]["factors_below_minimum"]
        if stated != rare:
            yield f"{ls}: below {FACTOR_ROWS} encounters are {rare}, stated {stated}"
        yield from (f"{ls}: {f} met in {n} encounters and the verdict does not name it" for f, n in rare.items()
                    if not (f == "wet_road" and ls in staged) and not any(c.startswith(f"VT-18: {f} met") and f" of {ls}," in c for c in named))


@check("9, 10", "A rare combination of factors without rows of its own is judged on nothing: the log has to keep its first 100 "
       "encounters (R-13); deterministic", ("exposure",))
def rare_combinations_are_stored(ev, wp, ctx):
    for ls, log in ctx["logs"].items():
        if log.combos is None or log.combos_f is None or len(log.combos) != len(log.combos_f):
            yield f"{ls}: no stored combinations"
            continue
        power = 1 << np.arange(log.sample_f.shape[1])
        sampled, stored = (np.bincount(F @ power, minlength=int(power.sum()) + 1) for F in (log.sample_f, log.combos_f))
        short = np.flatnonzero(stored < np.minimum(sampled, FACTOR_ROWS))
        if len(short):
            yield f"{ls}: {len(short)} combinations of the sample have too few stored rows"
        if stored.max() > FACTOR_ROWS or (log.n <= len(log.sample) and not np.array_equal(stored, np.minimum(sampled, FACTOR_ROWS))):
            yield f"{ls}: the stored rows are not the first {FACTOR_ROWS} of each combination"


@check("10", "Detection can be wrong for one combination of factors only. TEST-101 has to judge every combination with 30 rows and to "
       "name the others with their share of q; above 10 % the verdict carries the condition", ("known", "exposure"))
def thin_combinations_are_carried(ev, wp, ctx):
    plan, test = _plan(ev), ev["known"]["result"]["tests"]["TEST-101"]
    if plan["thin_combinations"] != {"rows": THIN_ROWS, "share_of_q": THIN_SHARE}:
        yield "other limits than 30 rows and 10 %"
    for ls, seen in test["observed"].items():
        log = ctx["logs"][ls]
        power = 1 << np.arange(log.sample_f.shape[1])
        sampled, stored = log.sample_f @ power, log.combos_f @ power
        counts = np.bincount(sampled, minlength=int(power.sum()) + 1)
        rows = np.concatenate([sampled[counts[sampled] >= THIN_ROWS], stored[counts[stored] < THIN_ROWS]])
        own = int((np.unique(rows, return_counts=True)[1] >= THIN_ROWS).sum())
        if seen["with_own_estimate"] != own:
            yield f"{ls}: {own} combinations have {THIN_ROWS} rows, TEST-101 judged {seen['with_own_estimate']}"
        share = sum(v["share_of_q"] for v in seen["fewer_rows"].values())
        if not _close(seen["share_of_fewer_rows"], share, 1e-3):
            yield f"{ls}: the shares of the thin combinations do not add up"
        if share > THIN_SHARE and not any(f"of q in {ls}," in c for c in test["conditions"]):
            yield f"{ls}: thin combinations carry {share:.0%} of q and there is no condition"
    named = ev["verdict"]["result"]["named_conditions"]
    yield from (f"not in the verdict: {c}" for c in test["conditions"] if c not in named)


@check("9, 11", "Events without a scenario are risk that nobody counts. The mock logs only encounters of the rule, so their absence "
       "is a stipulation and no measurement; repeated here are the rule, the scenarios with data and the one count of HB-2", ("exposure",))
def no_encounter_without_scenario(ev, wp, ctx):
    rates = ev["exposure"]["result"]
    if not str(rates["encounters_without_scenario"]).startswith("stipulated"):      # a number here would be a constant, not a measurement
        yield f"encounters without a scenario: '{rates['encounters_without_scenario']}', the log of the mock cannot measure this"
    if any(trace.mece(wp)):
        yield "the encounter rule is not closed"
    if set(rates["scenarios"]) != set(wp["cl06_scenarios"]["scenarios"]) or set(ctx["logs"]) != set(rates["scenarios"]):
        yield "a scenario has no exposure"
    if not np.array_equal(ctx["logs"]["LS-05"].per_drive, ctx["logs"]["LS-06"].per_drive):
        yield "LS-05 and LS-06 have to share the HB-2 events"


# ---- Clause 9, Annex C.1: the twin -------------------------------------------------------------------------------------------

@check("9, C.1", f"A twin that detects better than RX-1 did on the road underrates every risk. Median of x9 off by more than {MEDIAN_OFF} in "
       "ln and 5 standard errors fails; false alarm below 1e-5", ("credibility",))
def twin_detection_matches_log(ev, wp, ctx):
    for ls, log in ctx["logs"].items():
        p, X, F = _block(ev, ls), log.sample, log.sample_f
        centre = p.p1[LINE] * np.exp(F.astype(float) @ np.log(p.mult[:, LINE])) * (X[:, 0] / 10.0) ** p.beta
        ratio = np.where(X[:, LINE] >= p.hi[LINE], np.inf, X[:, LINE] / centre)      # a clipped row is above, whatever its value
        off, limit = math.log(float(np.median(ratio))), max(MEDIAN_OFF, 5 * 1.2533 * p.p2[LINE] / math.sqrt(len(X)))
        if abs(off) > limit:
            yield f"{ls}: log / twin = {math.exp(off):.3f} in the median of variable 9, limit {math.exp(limit):.3f}"


@check("9, C.1", f"The twin has to produce hazardous behaviours and collisions about as often as the road. Fails beyond a factor of "
       f"{OUTCOME_OFF} fails, tested on both counts (binomial share of the log in their sum, p below 1e-5), so that few events in either "
       "cannot fire it; false alarm below 2e-4", ("credibility",))
def twin_outcomes_match_log(ev, wp, ctx):
    for k, (ls, log) in enumerate(sorted(ctx["logs"].items())):
        r = kernels.run_mc(_block(ev, ls), OUTCOME_RUNS, 31_000 + k)
        for name, seen, got in (("hazardous behaviour", log.n_hb, r.n_hb), ("collision", log.n_coll, r.n_coll)):
            p = got / r.n
            if max(seen, p * log.n) < FEW_EVENTS:          # one collision against none says nothing
                continue
            # given the sum of both counts, the log's one is binomial; this carries the sampling noise of the twin (it may have no event)
            most, least = (k * log.n / (k * log.n + r.n) for k in (OUTCOME_OFF, 1 / OUTCOME_OFF))
            if binom.sf(seen - 1, seen + got, most) < 5e-6 or binom.cdf(seen, seen + got, least) < 5e-6:
                yield f"{ls}: {name} in {seen / log.n:.3g} of the log ({seen}), {p:.3g} of the twin ({got} in {r.n} runs)"


def _paired(ev, ctx):
    """(cases, correction half, real runs, deceleration, latency and margin of the same cases in the twin of the evidence)."""
    plan, real = _plan(ev), ctx["proving_ground"]
    cases = credibility.cases(plan)

    class Twin:
        def __init__(self, ls):
            self.ls = ls

        def block(self):
            return _block(ev, self.ls)

    runs = credibility._twin_runs({ls: Twin(ls) for ls in plan["proving_ground"]["scenarios"]}, cases)
    return cases, credibility.split(plan), real, runs


@check("9, C.1", "A proving-ground result that is not fed back leaves the twin with a braking it does not have. After the correction "
       "the runs that made it agree with the twin; deterministic", ("credibility",))
def proving_ground_correction_applied(ev, wp, ctx):
    cases, half, real, (a, t, _) = _paired(ev, ctx)
    wet = cases["factors"][:, 1]
    for group, members in credibility.STAGE_GROUPS.items():
        on = np.isin(cases["ls"], members) & half
        for name, sel, value in (("deceleration dry", on & ~wet, np.log(real.a_real / a)), ("deceleration wet", on & wet, np.log(real.a_real / a)),
                                 ("latency", on, np.log(real.t_sys_real / t))):
            left = float(value[sel].mean())
            if abs(left) > 0.005:
                yield f"{group}: {name} of the twin is off by {left:+.3f} (ln) on the correction runs"
        for ls in members:
            stated, p = ev["credibility"]["result"]["paired_runs"]["wet_deceleration_in_the_twin"][ls], _block(ev, ls)
            if not (stated["applied"] is True and _close(stated["after"], p.p1[7] * p.mult[1, 7], 1e-4)
                    and abs(stated["ln_change"] - stated["ln_ratio_measured"]) < 1e-4):
                yield f"{ls}: the wet deceleration of the twin is not the corrected one"


@check("9, C.1", "Without equivalence on runs that did not tune it, the twin is not shown to fit, dry or wet, for any group",
       ("credibility",))
def twin_equivalent_on_test_runs(ev, wp, ctx):
    cases, half, real, (a, t, g) = _paired(ev, ctx)
    plan, stated = _plan(ev), ev["credibility"]["result"]["paired_runs"]
    wet, limits = cases["factors"][:, 1], plan["equivalence"]
    if stated["runs"] != {"correct": plan["proving_ground"]["correct"], "test": plan["proving_ground"]["test"]} or int((~half).sum()) != plan["proving_ground"]["test"]:
        yield "not the planned number of correction and test runs"
    differences = {"deceleration_percent": 100 * (real.a_real / a - 1), "latency_s": real.t_sys_real - t, "margin_m": real.g_real - g}
    for group, members in {**credibility.STAGE_GROUPS, "all": tuple(plan["proving_ground"]["scenarios"])}.items():
        for state, on in (("dry", ~wet), ("wet", wet)):
            sel = np.isin(cases["ls"], members) & ~half & on
            for name, d in differences.items():
                mean, wide = float(d[sel].mean()), 1.70 * float(d[sel].std(ddof=1)) / math.sqrt(sel.sum())
                if sel.sum() < 2 or max(abs(mean - wide), abs(mean + wide)) >= limits[name] * 1.001:
                    yield f"{group}, {state}: {name} {mean:+.3g} +- {wide:.2g}, limit {limits[name]}"
                if stated["test"][f"{group}, {state}"][name]["passed"] is not True:
                    yield f"{group}, {state}: {name} is stated as not passed"
    if stated["passed"] is not True:
        yield "EV-credibility states that equivalence failed"


@check("9, C.1", "A tail that no family fits is extrapolated from nothing", ("credibility",))
def a_tail_family_fits(ev, wp, ctx):
    plan = _plan(ev)
    for ls, s in ev["credibility"]["result"]["scenarios"].items():
        if set(s["families"]) != set(plan["tail"]["families"]) or set(s["twin"]) != set(plan["tail"]["families"]):
            yield f"{ls}: not all tail families were kept"
        elif all(f["p_value"] < plan["tail"]["gof_level"] for f in s["families"].values()):
            yield f"{ls}: every family is rejected"


@check("9", "A parameter that ends at a limit of its range was stopped there, not estimated. For a tail shape only the heavy end counts: "
       "the light end of t and gpd is no risk, the other families cover it", ("credibility",))
def parameters_away_from_limits(ev, wp, ctx):
    for ls, s in ev["credibility"]["result"]["scenarios"].items():
        for family, numbers in s["twin"].items():
            p = _block(ev, ls, family)
            for i, v in numbers["vars"].items():
                i = int(i)
                if v["type"] in ("normal", "lognormal") and i != LINE and not (p.lo[i] < v["p1"] < p.hi[i] and v["p2"] > 0):
                    yield f"{ls} {family}: variable {i} at {v['p1']:.4g}, range {p.lo[i]:.4g} to {p.hi[i]:.4g}"
            if abs(numbers.get("beta", 0.0)) >= credibility.BETA_CLIP:
                yield f"{ls} {family}: beta {numbers['beta']:.3g} at its limit"
            yield from (f"{ls} {family}: multiplier {m:.3g} of factor {f}" for f, v in numbers["factors"].items()
                        for m in v.get("mult", {}).values() if not 0.05 < m < 20)
        for family, limits in (("t", credibility.ETA), ("gpd", credibility.XI)):
            shape = s["families"][family]["shape"]
            if shape is not None and not shape < limits[1] - 1e-6:
                yield f"{ls}: tail shape of {family} at {shape:.4g}"


# ---- Clauses 10 and 11: simulation -------------------------------------------------------------------------------------------

@check("10", "Swapped or altered injury curves move harm between the tiers. Points of every block against the independent "
       "implementation of the contract; deterministic", ("credibility",))
def severity_function_is_the_contract(ev, wp, ctx):
    defs = wp["cl06_scenarios"]["scenarios"]
    for ls in ev["credibility"]["result"]["scenarios"]:
        p = _block(ev, ls)
        if p.injury.name.lower() != str(defs[ls]["injury"]).lower() or p.harm_group != defs[ls]["harm_group"]:
            yield f"{ls}: injury model {p.injury.name}, the scenario has {defs[ls]['injury']}"
        X = kernels.eval_u(p, *kernels.sample(p, 4_000, 8))["x"]
        own, ref = kernels.eval_x(p, X), kernels_ref.eval_x(p, X)
        for tier in TIERS:
            if not np.allclose(own[f"p_{tier}"], ref[f"p_{tier}"], rtol=1e-9, atol=1e-12):
                yield f"{ls}: p_{tier} differs from the contract"


@check("10", "A fatal injury is also a serious one, so no scenario has more fatal than serious risk", ("random", "surprise"))
def fatal_not_above_serious(ev, wp, ctx):
    for ls, v in _random(ev).items():
        s, f = v["tiers"]["serious"], v["tiers"]["fatal"]
        if f["q"] > s["q"] or f["q_upper"] > s["q_upper"] or any(f["q_by_family_rows"][k] > s["q_by_family_rows"][k] for k in s["q_by_family_rows"]):
            yield f"{ls}: fatal above serious"
    for ac, t in ev["verdict"]["result"]["criteria"].items():
        if t["tier"] == "fatal":
            other = ev["verdict"]["result"]["criteria"][ac.replace("fatal", "serious")]
            yield from (f"{ac} {ls}: fatal above serious" for ls, v in t["per_ls_upper"].items() if v > other["per_ls_upper"][ls])


@check("10, 11", "Weighted rows can miss a second region of failures, so an independent crude sample of the same block (variable 9 integrated "
       "exactly) must not find more harm than was used, by 5 standard errors plus 10 % (the limit of R-12); false alarm below 1e-4. One-sided: where failures "
       "are rare in the other variables the sample sees almost none and cannot speak (in the toy programmes LS-03, LS-04)", ("random",))
def crude_sample_agrees(ev, wp, ctx):
    for k, (ls, v) in enumerate(sorted(_random(ev).items())):
        samples = {}
        for tier in TIERS:
            t = v["tiers"][tier]
            family = t["deciding_family"]
            if family not in samples:
                p = _block(ev, ls, family)
                samples[family] = kernels.line_integral(p, *kernels.sample(p, CRUDE_ROWS, 57_000 + k))
            x, q = samples[family][f"p_{tier}"], t["q_by_family_rows"][family]
            mean, se = float(x.mean()), float(x.std(ddof=1)) / math.sqrt(len(x))
            if mean - q > 5 * se + 0.10 * q:
                yield f"{ls} {tier}: crude sample {mean:.3g} +- {se:.1g}, used {q:.3g}"


@check("10", "Line integration and random simulation are two ways to the same number; where they disagree on serious harm by more than "
       "4 standard errors and 10 %, or the rows claim an error above 20 %, one is wrong or says nothing (R-12). A replicate has no simulation and nothing to compare", ("random",))
def rows_agree_with_simulation(ev, wp, ctx):
    plan, mode = _plan(ev), ev["random"]["result"]["mode"]
    rule = plan["rows_against_simulation"]
    if mode != plan["run"]["mode"]:
        yield f"mode '{mode}', planned '{plan['run']['mode']}'"
    if rule["sigmas"] > ROWS_SIGMAS or rule["relative"] > ROWS_RATIO or rule["claimed_error"] > ROWS_ERROR:
        yield "wider limits than 4 standard errors, 10 % and a claimed error of 20 %"
    for ls, v in _random(ev).items():
        compare = v.get("rows_against_simulation", {})
        if mode == "full" and not (compare and v.get("batches") and any(k.endswith("serious") for k in compare)):
            yield f"{ls}: full mode without the comparison"
        for k, c in compare.items():
            ratio = c["rows"] / c["simulation"] if c["simulation"] > 0 else math.inf
            if k.endswith("serious") and not (abs(c["z"]) <= rule["sigmas"] or abs(ratio - 1) <= rule["relative"] * (1 + REL)):
                yield f"{ls} {k}: rows {c['rows']:.3g}, simulation {c['simulation']:.3g}"
            if k.endswith("serious") and not c["rows_se"] <= ROWS_ERROR * c["rows"] * (1 + REL):
                yield f"{ls} {k}: the rows claim an error of {c['rows_se']:.2g} on {c['rows']:.3g}"


@check("10", "The bound must be the one that the counts give: all families, their factors, bounded weights and no credit without it. "
       "The count is held against the simulated mean (full mode) or the line integral (replicate), of which it is a draw; false alarm "
       "below 4e-4", ("random",))
def simulation_bounds_follow_counts(ev, wp, ctx):
    plan = _plan(ev)
    for ls, v in _random(ev).items():
        s = plan["scenarios"][ls]
        conf = 1 - plan["errors"]["groups"][s["group"]]["per_bound"]
        for i, tier in enumerate(TIERS):
            t = v["tiers"][tier]
            family = t["deciding_family"]
            if set(t["q_by_family_rows"]) != set(plan["tail"]["families"]):
                yield f"{ls} {tier}: not every tail family was used"
            rows = t["q_by_family_rows"]
            worst = max(rows[f] * t["factor_by_family"][f] for f in rows)
            if rows[family] * t["factor_by_family"][family] < worst * (1 - REL):
                yield f"{ls} {tier}: the deciding family is not the worst"
            if t["runs"] != s["runs"] or not _close(t["scale"], kernels.injury_sup(_block(ev, ls, family))[i]):
                yield f"{ls} {tier}: other runs or weight bound than planned"
            if not (_close(t["parameter_factor"], t["factor_by_family"][family]) and t["parameter_factor"] >= 1):
                yield f"{ls} {tier}: the parameter factor is not that of the family"
            mc = float(thinned_upper(t["count"], t["runs"], t["scale"], conf))
            if not (_close(t["bound_of_simulation"], mc) and t["q_upper"] >= mc * t["parameter_factor"] * (1 - REL)):
                yield f"{ls} {tier}: q_upper {t['q_upper']:.6g}, the count gives {mc * t['parameter_factor']:.6g}"
            full = plan["run"]["mode"] == "full"
            drawn = v["rows_against_simulation"][f"{family}, {tier}"]["simulation"] if full else rows[family]
            point = v["rows_against_simulation"][f"{t['best_family']}, {tier}"]["simulation"] if full else rows[t["best_family"]]
            if not _close(t["q"], point):
                yield f"{ls} {tier}: point estimate {t['q']:.6g}, the {'simulation' if full else 'line integral'} gives {point:.6g}"
            p = min(drawn / t["scale"], 1.0)
            if not binom.ppf(1e-5, t["runs"], p) <= t["count"] <= binom.isf(1e-5, t["runs"], p):
                yield f"{ls} {tier}: count {t['count']} does not fit q = {drawn:.3g}"
            stored = v.get("batches", {}).get(family)
            if stored and (sum(b[0] for b in stored) != t["runs"] or sum(b[3 + i] for b in stored) != t["count"]):
                yield f"{ls} {tier}: the batches do not add up to the count"


@check("10", "'Passed' without a number cannot be judged, and a test that was not executed is never passed", ("known", "surprise", "operation"))
def every_executed_test_has_a_quantity(ev, wp, ctx):
    plan = _plan(ev)
    tests = {**ev["known"]["result"]["tests"], **ev["surprise"]["result"]["tests"], **ev["operation"]["result"]["tests"]}
    yield from (f"{t} is planned and has no result" for t in plan["tests"]["executed"] if t not in tests)
    yield from (f"{t}: not executed in the mock, but '{tests[t]['result']}'" for t in plan["tests"]["not_executed"]
                if t in tests and tests[t]["result"] != "not executed in the mock")

    def numbers(x):
        if isinstance(x, dict):
            return any(numbers(v) for v in x.values())
        if isinstance(x, list):
            return any(numbers(v) for v in x)
        return isinstance(x, (int, float)) and not isinstance(x, bool)

    for t in plan["tests"]["executed"]:
        r = tests.get(t)
        if r is None:
            continue
        if r["result"] not in ("passed", "failed", "not decided in the mock"):
            yield f"{t}: result '{r['result']}'"
        quantities = {k: v for k, v in r.items() if k not in ("result", "reason", "criterion", "tc")}
        if t == "TEST-805" and not numbers(quantities):
            quantities = ev["credibility"]["result"]["paired_runs"]["test"]      # it points to the paired runs
        if not numbers(quantities):
            yield f"{t}: no quantity, only '{r['result']}'"


# ---- Clause 11: surprise test ------------------------------------------------------------------------------------------------

@check("11.4", "A surprise that nobody reviewed may be the unlisted condition. Beyond the frozen level, counted again from the log; "
       "deterministic", ("surprise",))
def every_surprise_reviewed(ev, wp, ctx):
    plan, found = _plan(ev), ev["surprise"]["result"]
    total, per_drive = 0, set()
    for ls in plan["surprise"]["scope"]:
        log, s, level = ctx["logs"][ls], found["scenarios"][ls], plan["surprise"]["levels"][ls]
        X = log.extremes
        r9, rg = twin.residuals(ls, X[:, :LINE + 1], log.extremes_f, X[:, G])
        beyond = np.flatnonzero((r9 <= level["x9"]) | (rg <= level["g"]))
        unlisted = [i for i in beyond if log.reviewed[i]["unlisted"]]
        total += len(unlisted)
        per_drive |= {int(X[i, DRIVE]) for i in unlisted}
        if log.n > len(X) and not (r9[:credibility.TOP].max() > level["x9"] and rg[credibility.TOP:].max() > level["g"]):
            yield f"{ls}: more surprises than stored encounters"
        if not s["reviewed"] == s["surprises"] == len(beyond):
            yield f"{ls}: {len(beyond)} encounters beyond the level, {s['surprises']} reported, {s['reviewed']} reviewed"
        if s["unlisted"] != len(unlisted):
            yield f"{ls}: review finds {len(unlisted)} unlisted conditions, the file has {s['unlisted']}"
    if found["unlisted_encounters"] != total or found["drives_with_unlisted"] != len(per_drive):
        yield f"{total} unlisted encounters in {len(per_drive)} drives, stated {found['unlisted_encounters']} in {found['drives_with_unlisted']}"


@check("11.4", "A power claimed from too few, missing or uncounted seeds makes the unknown term too small. Seeds found against the "
       "review probability has a false alarm below 2e-4", ("surprise",))
def seed_power_is_measured(ev, wp, ctx):
    plan, found = _plan(ev), ev["surprise"]["result"]
    setup = plan["surprise"]
    cells = {f"{ls}, {kind}": g for g, m in setup["cells"].items() for ls, kind in m}
    if set(found["power"]) != set(cells):
        yield "not every kind and scenario has its seeds"
    for name, c in found["power"].items():
        g = cells.get(name, c["group"])
        if not 0.9 * setup["seeds_per_cell"] <= c["seeds"] <= setup["seeds_per_cell"]:
            yield f"{name}: {c['seeds']} seeds, {setup['seeds_per_cell']} planned"
        if not 0 <= c["found"] <= c["beyond_level"] <= c["seeds"] or c["found"] < binom.ppf(1e-5, c["beyond_level"], setup["review_power"]):
            yield f"{name}: {c['found']} found of {c['beyond_level']} beyond the level"
        lower = float(surprise_power_lower(c["found"], c["seeds"], 1 - plan["errors"]["groups"][g]["per_power_cell"]))
        if not (_close(c["share"], c["found"] / max(c["seeds"], 1)) and c["lower"] <= lower * (1 + REL)):
            yield f"{name}: lower bound {c['lower']:.4g}, {c['found']}/{c['seeds']} give {lower:.4g}"
    hashes, now = found["log_hash"], unknown.log_hash(ctx["logs"])
    if not hashes["before_the_estimation"] == hashes["after_the_seeds"] == now:
        yield "the log before the estimation, after the seeds and as drawn again are not the same: seeds or edits reached it"


@check("11.4", "The unknown term has to follow from the finds, the hours, the worst power and the cap of the plan", ("surprise",))
def unknown_term_follows(ev, wp, ctx):
    plan, found = _plan(ev), ev["surprise"]["result"]
    hours = ctx["logs"][plan["surprise"]["scope"][0]].per_drive[:, 0]
    if not _close(found["hours"], hours.sum()):
        yield "other hours than the drive has"
    for name, t in found["terms"].items():
        g, tier = name.split(", ")
        low = min(c["lower"] for c in found["power"].values() if c["group"] == g)
        conf = 1 - plan["errors"]["groups"][g]["per_bound"]
        least = unknown.rate_upper(np.r_[found["unlisted_encounters"], np.zeros(len(hours) - 1)], hours, conf)[0]
        if not (_close(t["power_lower"], low) and _close(t["harm_cap"], plan["surprise"]["harm_cap"][g][tier])):
            yield f"{name}: other power or cap than measured and planned"
        if t["rate_upper"] < least * (1 - REL) or not _close(t["U"], t["rate_upper"] * t["harm_cap"] / t["power_lower"]):
            yield f"{name}: U {t['U']:.6g} does not follow from the finds"


# ---- Clause 12: verdict ------------------------------------------------------------------------------------------------------

@check("12", "A bound that is missing, zero or no number passes every comparison (R-12); deterministic", ("exposure", "random", "surprise"))
def every_number_is_finite(ev, wp, ctx):
    def walk(x, where):
        if isinstance(x, dict):
            for k, v in x.items():
                yield from walk(v, f"{where}.{k}")
        elif isinstance(x, list):
            for v in x:
                yield from walk(v, where)
        elif isinstance(x, float) and not math.isfinite(x):
            yield f"{where} is {x}"

    for step in EVIDENCE_STEPS[1:]:
        yield from walk(ev[step]["result"], step)
    plan = _plan(ev)
    positive = lambda x: isinstance(x, (int, float)) and math.isfinite(x) and x > 0
    for ls in plan["scenarios"]:
        rate = ev["exposure"]["result"]["scenarios"].get(ls, {})
        yield from (f"{ls}: {k} is {rate.get(k)}" for k in ("rate", "rate_upper") if not positive(rate.get(k)))
        for tier in TIERS:
            q = _random(ev).get(ls, {}).get("tiers", {}).get(tier, {})
            yield from (f"{ls} {tier}: {k} is {q.get(k)}" for k in ("q", "q_upper") if not positive(q.get(k)))
    for c in plan["criteria"].values():
        t = ev["surprise"]["result"]["terms"].get(f"{c['group']}, {c['tier']}", {})
        yield from (f"{c['group']}, {c['tier']}: {k} is {t.get(k)}" for k in ("U", "power_lower") if not positive(t.get(k)))


@check("12", "A verdict that does not follow from its inputs was written, not computed", ("exposure", "random", "surprise", "known"))
def verdict_follows_from_inputs(ev, wp, ctx):
    plan, v, rates, found = _plan(ev), ev["verdict"]["result"], ev["exposure"]["result"]["scenarios"], ev["surprise"]["result"]
    point_broken, bound_broken = False, False
    for ac, c in plan["criteria"].items():
        a, tier, t, u = c["limit"], c["tier"], v["criteria"][ac], found["terms"][f"{c['group']}, {c['tier']}"]
        for label, rate, q, extra, total in (("bound", "rate_upper", "q_upper", u["U"], t["total_upper"]), ("point", "rate", "q", u["U_point"], t["total_point"])):
            values = {ls: rates[ls][rate] * _random(ev)[ls]["tiers"][tier][q] for ls in _members(plan, c["group"])}
            if not _close(sum(values.values()) + extra, total, 1e-3):
                yield f"{ac}: {label} total {sum(values.values()) + extra:.6g} from the steps, {total:.6g} in the verdict"
            broken = (sum(values.values()) + extra > (1 - plan["reserve"]["hb6"]) * a or extra > plan["reserve"]["unlisted"] * a
                      or any(x > plan["scenarios"][ls]["limit"][tier] for ls, x in values.items()))
            stated = bool(t["violated_by_bounds" if label == "bound" else "violated_by_point_estimates"])
            if broken != stated:
                yield f"{ac}: conditions by {label} {'violated' if broken else 'met'}, the verdict says otherwise"
            point_broken, bound_broken = point_broken or (broken and label == "point"), bound_broken or (broken and label == "bound")
    failed = [k for k, c in v["critical_checks"].items() if not c["passed"]]
    if len(v["critical_checks"]) != len(wp["cl12_argument"]["outcomes"]["risk_outcome"]["critical_checks"]) or v["failed_checks"] != failed:
        yield "the critical checks are not complete or not counted"
    named = v["named_conditions"]
    owed = [c for c in ev["known"]["result"]["tests"]["TEST-101"]["conditions"]]
    owed += [f"DF-02: {x}" for x in ev["exposure"]["result"]["routes"]["outside"]]
    owed += [x for t in v["criteria"].values() for x in t["violated_by_bounds"]]
    staged = plan["proving_ground"]["scenarios"]
    owed += [f"VT-18: {f} met in {n} encounters of {ls}, at least {FACTOR_ROWS} needed" for ls, s in rates.items()
             for f, n in s["factors_below_minimum"].items() if not (f == "wet_road" and ls in staged)]
    yield from (f"condition not named: {c}" for c in owed if c not in named)
    due = "reject" if point_broken or failed else "conditional" if bound_broken or named or owed else None
    if (due == "reject" and v["outcome"] != "reject") or (due == "conditional" and v["outcome"] == "accept") or (v["outcome"] == "reject" and due != "reject"):
        yield f"outcome '{v['outcome']}' does not follow"
    if v["recommendation"]["outcome"] == "accept":
        yield "the recommendation is never better than conditional in the mock (R-08)"


@check("10, 12", "A failed test or a failed check of a step that the verdict does not mention is lost", ("known", "surprise", "credibility"))
def failures_reach_the_verdict(ev, wp, ctx):
    checks = list(ev["verdict"]["result"]["critical_checks"].values())
    words = wp["cl12_argument"]["outcomes"]["risk_outcome"]["critical_checks"]
    result = lambda text: ev["verdict"]["result"]["critical_checks"][next(w for w in words if text in w)]["passed"]
    tests = {**ev["known"]["result"]["tests"], **ev["surprise"]["result"]["tests"]}
    failed = sorted(t for t, r in tests.items() if r["result"] == "failed" and t not in ("TEST-801", "TEST-802"))
    if failed and result("No failed test"):
        yield f"failed, and the critical check passed: {failed}"
    for step in ("exposure", "credibility"):
        for name, ok in ev[step]["checks"].items():
            if ok:
                continue
            if name == "routes represent the trip plan":           # a named condition, not a rejection (R-12)
                if not any(c.startswith("DF-02") for c in ev["verdict"]["result"]["named_conditions"]):
                    yield "the routes do not represent the trip plan and the verdict does not name it"
            elif all(c["passed"] for c in checks):
                yield f"{step}: '{name}' failed and no critical check did"
    if ev["verdict"]["checks"] != {k: c["passed"] for k, c in ev["verdict"]["result"]["critical_checks"].items()}:
        yield "the header of the verdict states other checks than its result"


# ---- Clause 13 ----------------------------------------------------------------------------------------------------------------

@check("13", "A field process that was not rehearsed, or that misses the finds of the drive, will not stop the fleet", ("operation", "surprise"))
def field_process_ready(ev, wp, ctx):
    o = ev["operation"]["result"]
    if o["tests"]["TEST-902"]["result"] != "passed":
        yield "the rehearsal did not pass"
    if not o["field_plan"]:
        yield "no field plan"
    alarms = {a["spi"] for a in o["alarms_on_the_drive"]}
    if ev["surprise"]["result"]["unlisted_encounters"] and "SPI-01" not in alarms:
        yield "the drive has unlisted conditions and the indicator for them raised no alarm"


# ---- command line ------------------------------------------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="rx1.process.checks", description="Run the automatic checks on a folder of evidence files.")
    ap.add_argument("folder", help="holds <release>/<step>.json")
    ap.add_argument("--world", help="YAML file of the world that the evidence was made in (development); default: the RX-1 world")
    a = ap.parse_args(argv)
    world_ = yaml.safe_load(pathlib.Path(a.world).read_text(encoding="utf-8")) if a.world else None
    releases = {}
    for d in sorted(p for p in pathlib.Path(a.folder).glob("*") if p.is_dir()):
        with contextlib.suppress(FileNotFoundError):
            releases[d.name] = {s: json.loads((d / f"{s}.json").read_text(encoding="utf-8")) for s in EVIDENCE_STEPS}
    if not releases:
        print(f"no release with all evidence files in {a.folder}")
        return 1
    wp, bad = trace.load_all(), 0
    for release, ev in releases.items():
        context = {}
        if ev["plan"]["result"]["gate"]["passed"]:
            context = context_from_nature(_plan(ev), world_)
        results = run_checks(ev, wp, {**context, "other_releases": releases})
        failed = {k: m for k, (ok, m) in results.items() if not ok}
        bad += len(failed)
        print(f"{release}: {len(results) - len(failed)} of {len(results)} checks passed")
        for name, message in failed.items():
            print(f"  FAILED {name} (Clause {CHECKS[name].clause}): {message}")
    return int(bad > 0)


if __name__ == "__main__":
    sys.exit(main())
