"""Clause 12: conditions (1) and (2) for every criterion, critical checks, risk outcome and release recommendation (SPEC 4, cl12_argument).

    (1)  sum_k lam_k^U q_k,s^U + U_s <= 0.9 A_s   and   U_s <= 0.1 A_s
    (2)  lam_k^U q_k,s^U <= 3 b_k,s   for every scenario k

Two sensitivities stand beside every total and change no outcome: U_s for blind detection (DF-18), and the total if RX-1 misses wet roads and
occluders exactly where its detection is worst (DF-05).

reject: a point estimate violates (1) or (2), or a critical check fails. accept: both hold with their bounds and nothing that counts for
the risk outcome is open. conditional: everything else, with named conditions. Rates per hour.
"""
from __future__ import annotations

import math
import numbers

from rx1 import world
from rx1.contracts import TIERS, ACResult, Verdict
from rx1.process.known import FOR_RECOMMENDATION, NOT_DECIDED, NOT_EXECUTED


def _cl12() -> dict:
    return world.read_yaml(world.WORKPRODUCTS / "cl12_argument.yaml")


def terms(plan: dict, exposure: dict, random: dict, surprise: dict) -> dict:
    """Both sides of the two conditions for every criterion, with bounds and with point estimates."""
    out = {}
    for ac, c in plan["criteria"].items():
        a, tier, unknown = c["limit"], c["tier"], surprise["terms"][f"{c['group']}, {c['tier']}"]
        members = [ls for ls, s in plan["scenarios"].items() if s["group"] == c["group"]]
        upper = {ls: exposure["scenarios"][ls]["rate_upper"] * random[ls]["tiers"][tier]["q_upper"] for ls in members}
        point = {ls: exposure["scenarios"][ls]["rate"] * random[ls]["tiers"][tier]["q"] for ls in members}
        limit = {ls: plan["scenarios"][ls]["limit"][tier] for ls in members}
        dependent = sum(v * random[ls]["tiers"][tier].get("factor_full_dependence", 1.0) for ls, v in upper.items()) + unknown["U"]
        most, spare = (1 - plan["reserve"]["hb6"]) * a, plan["reserve"]["unlisted"] * a

        def violated(values, u):                         # `not (x <= limit)`: a value that is no number violates every limit
            total = sum(values.values()) + u
            return ([] if total <= most else [f"condition (1): {ac} total {total / a:.2f} A, limit {most / a:.2f} A"]) \
                + ([] if u <= spare else [f"condition (1): {ac} unlisted conditions {u / a:.2f} A, limit {spare / a:.2f} A"]) \
                + [f"condition (2): {ac} {ls} {values[ls] / a:.2f} A, limit {limit[ls] / a:.2f} A" for ls in members if not values[ls] <= limit[ls]]

        out[ac] = {"group": c["group"], "tier": tier, "limit": a, "per_ls_upper": upper, "per_ls_point": point, "ls_limit": limit, "U": unknown["U"],
                   "U_point": unknown["U_point"], "U_blind_detection": unknown["U_blind_detection"],
                   "total_upper_if_recognition_fails_with_detection": dependent, "total_upper": sum(upper.values()) + unknown["U"],
                   "total_point": sum(point.values()) + unknown["U_point"], "violated_by_bounds": violated(upper, unknown["U"]),
                   "violated_by_point_estimates": violated(point, unknown["U_point"]),
                   "share_of_A": {**{ls: v / a for ls, v in upper.items()}, "unlisted conditions": unknown["U"] / a, "reserve HB-6": plan["reserve"]["hb6"],
                                  "margin": 1 - plan["reserve"]["hb6"] - (sum(upper.values()) + unknown["U"]) / a}}
    return out


def critical_checks(facts: dict) -> dict[str, dict]:
    """The critical checks of cl12_argument, in its words: {text: {passed, detail}}. A check without a fact fails."""
    texts = _cl12()["outcomes"]["risk_outcome"]["critical_checks"]
    keys = ("plan", "evidence", "encounter_rule", "equivalence", "tails", "surprises", "tests")
    world.require(len(texts) == len(keys), "cl12_argument: the critical checks have changed")
    return {t: {"passed": facts.get(k, (False, ""))[0] is True, "detail": facts.get(k, (False, "no result"))[1]} for t, k in zip(texts, keys)}


def bad_numbers(plan: dict, exposure: dict, random: dict, surprise: dict) -> list[str]:
    """Bounds and rates that are not finite and positive, and scenarios without a result."""
    out, good = [], lambda v: isinstance(v, numbers.Real) and math.isfinite(v) and v > 0
    for ls in plan["scenarios"]:
        rate, tiers = exposure["scenarios"].get(ls, {}), random.get(ls, {}).get("tiers", {})
        out += [f"{ls} {k}" for k in ("rate", "rate_upper") if not good(rate.get(k))]
        out += [f"{ls} {t} {k}" for t in TIERS for k in ("q", "q_upper") if not good(tiers.get(t, {}).get(k))]
    for c in plan["criteria"].values():
        t = surprise["terms"].get(f"{c['group']}, {c['tier']}", {})
        out += [] if good(t.get("U")) and good(t.get("power_lower")) else [f"U or power for {c['group']}, {c['tier']}"]
    return out


def rows_that_disagree(random: dict) -> list[str]:
    """Scenarios in which line integration and random simulation differ beyond the frozen limits (serious harm, full mode)."""
    return [f"{ls} ({k}: ratio {v['ratio']:.2f}, z {v['z']:.1f})" for ls, r in random.items() for k, v in r.get("rows_against_simulation", {}).items()
            if k.endswith("serious") and not v["agree"]]


def test_facts(plan: dict, tests: dict) -> tuple[bool, str]:
    """Every executed test has a result and none that counts for the risk outcome has failed."""
    results = {t: tests.get(t, {}).get("result") for t in plan["tests"]["executed"]}
    missing = [t for t, r in results.items() if r not in ("passed", "failed", NOT_DECIDED)]
    failed = [t for t, r in results.items() if r == "failed" and t not in FOR_RECOMMENDATION]
    return not (missing or failed), "; ".join([f"failed: {failed}"] * bool(failed) + [f"without a result: {missing}"] * bool(missing)) or "no failed test, none without a result"


def named_conditions(plan: dict, exposure: dict, table: dict, known: dict) -> list[str]:
    """What stands between the numbers and 'accept' without rejecting the release."""
    named = [v for t in table.values() for v in t["violated_by_bounds"]]
    named += [f"open item {k}" for k, v in _cl12()["open_items"].items() if v["state"] != "closed" and v["counts_for"] == "risk outcome"]
    staged = plan["proving_ground"]["scenarios"]         # wet roads are commanded there; conditions found in the field are not
    named += [f"VT-18: {f} met in {n} encounters of {ls}, at least 100 needed" for ls, s in exposure["scenarios"].items() for f, n in s["factors_below_minimum"].items()
              if not (f == "wet_road" and ls in staged)]
    named += [f"DF-02: {v}" for v in exposure["routes"]["outside"]]
    return named + list(known["tests"].get("TEST-101", {}).get("conditions", []))


def outcome(by_points: list, failed_checks: list, named: list) -> Verdict:
    """The rule of SPEC 4 and cl12_argument."""
    return Verdict.REJECT if by_points or failed_checks else Verdict.CONDITIONAL if named else Verdict.ACCEPT


def readiness(checks: dict, table: dict, named: list, known: dict, still_open: list, undecided: list) -> dict[str, dict]:
    """Answers to RC-01 to RC-12: {id: {"answer": yes | no, "reason"}}."""
    tests, passed = known["tests"], lambda *ids: all(known["tests"].get(t, {}).get("result") == "passed" for t in ids)
    not_run = lambda *ids: [t for t in ids if tests.get(t, {}).get("result") != "passed"]
    bound = [v for t in table.values() for v in t["violated_by_bounds"]]
    new = [k for k, v in known.get("new_conditions", {}).items() if v["result"] not in ("passed", "covered")]
    answers = {
        "RC-01": (not new and not named, f"new conditions without a passed corner test: {new}" if new else "conditions of the verdict are open" if named else "all known conditions evaluated"),
        "RC-02": (passed("TEST-901"), "TEST-901"),
        "RC-03": (not not_run("TEST-504", "TEST-603", "TEST-701", "TEST-702"), f"without a pass: {not_run('TEST-504', 'TEST-603', 'TEST-701', 'TEST-702')}"),
        "RC-04": (False, "information of people in an MRC (REQ-020) has no executed test"),
        "RC-05": (not not_run(*(t for t in tests if t[5] in "456")), f"without a pass: {not_run(*(t for t in tests if t[5] in '456'))}"),
        "RC-06": (all(t["U"] < float("inf") for t in table.values()), "power measured with seeded anomalies"),
        "RC-07": (not bound and not named, "bounds and targets" if not named else f"{len(named)} conditions"),
        "RC-08": (not any("(2)" in v for v in bound), "condition (2)"),
        "RC-09": (passed("TEST-902", "TEST-206"), f"without a pass: {not_run('TEST-902', 'TEST-206')}"),
        "RC-10": (all(c["passed"] for t, c in checks.items() if t.startswith(("Plan", "Evidence"))), "hashes"),
        "RC-11": (not undecided, f"not decided in the mock: {undecided}; accepted limits need the written decision of the safety manager"),
        "RC-12": (not still_open, f"open: {still_open}")}
    return {k: {"answer": "yes" if ok else "no", "reason": why} for k, (ok, why) in answers.items()}


def decide(plan: dict, exposure: dict, random: dict, surprise: dict, facts: dict, known: dict) -> dict:
    """Risk outcome with reasons, release recommendation with named conditions, and everything the verdict table shows."""
    table, argument, wrong = terms(plan, exposure, random, surprise), _cl12(), bad_numbers(plan, exposure, random, surprise)
    ok, detail = facts.get("evidence", (False, "no result"))
    for problem, text in ((wrong, "not finite and positive"), (rows_that_disagree(random), "line integration and simulation disagree")):
        ok, detail = ok and not problem, detail + (f"; {text}: {problem}" if problem else "")
    checks = critical_checks({**facts, "evidence": (ok, detail), "tests": test_facts(plan, known["tests"])})
    failed, point = [t for t, c in checks.items() if not c["passed"]], [v for t in table.values() for v in t["violated_by_point_estimates"]]
    named = named_conditions(plan, exposure, table, known)
    result = outcome(point, failed, named)
    tests, still_open = known["tests"], [k for k, v in argument["open_items"].items() if v["state"] != "closed"]
    by_result = lambda r: sorted(k for k, v in tests.items() if v["result"] == r)
    undecided = [k for k, v in argument["defeaters"].items() if v["status"] == "not decided in the mock"]
    legal = [f"{k}: failed at the corner points" for k in FOR_RECOMMENDATION if tests.get(k, {}).get("result") == "failed"] + [
        f"{k}: less than 3 s in {v['below_3_s']:.2g} of the encounters of {ls}" for k in FOR_RECOMMENDATION for ls, v in tests.get(k, {}).get("shares", {}).items() if v["below_3_s"] > 0]
    new = [f"new condition {k}: corner test {v['result']} ({v['reason']}); to be added to cl07" for k, v in known.get("new_conditions", {}).items() if v["result"] not in ("passed", "covered")]
    ready = readiness(checks, table, named, known, still_open, undecided)
    recommendation = {
        "conditions": named + [f"{NOT_EXECUTED}: {', '.join(by_result(NOT_EXECUTED))}"] + [f"{NOT_DECIDED}: {k}, {tests[k]['reason']}" for k in by_result(NOT_DECIDED)] + legal + new
        + [f"defeater not decided in the mock: {', '.join(undecided)}"] + [f"written decision of the safety manager: {g}, more than 3 times the average" for g in known["groups_above_3_times"]]
        + ["written decision of the safety manager: accepted limits"] + [f"readiness {k}: no, {v['reason']}" for k, v in ready.items() if v["answer"] == "no"]
        + [f"open item {k}" for k in still_open if argument["open_items"][k]["counts_for"] != "risk outcome"],
        "outcome": (Verdict.REJECT if result == Verdict.REJECT else Verdict.CONDITIONAL).value}
    reason = "unlisted condition" if surprise["unlisted_encounters"] else "known risk" if point or any("condition (" in v for v in named) else "critical check" if failed else "named condition" if named else "none"
    return {"outcome": result.value, "reasons": point + [f"critical check: {t}" for t in failed], "conditions": named if result == Verdict.CONDITIONAL else [], "named_conditions": named,
            "criteria": table, "critical_checks": checks, "failed_checks": failed, "recommendation": recommendation, "readiness": ready, "way_back": reason,
            "unlisted_encounters": surprise["unlisted_encounters"], "attempt": plan["attempt"], "error_rate_of_attempt": plan["errors"]["alpha"],
            "not_learned_numbers": "numbers that the drive could not show stay at the plan value and enter q without uncertainty (EV-credibility, not_learned); the harm of a found condition depends "
                                   "strongly on its size, so a condition met in fewer than 100 encounters is a named condition"}


def ac_results(decision: dict) -> tuple[ACResult, ...]:
    return tuple(ACResult(t["group"], t["tier"], t["limit"], t["total_upper"], t["U"], t["per_ls_upper"], t["ls_limit"], not t["violated_by_bounds"])
                 for t in decision["criteria"].values())
