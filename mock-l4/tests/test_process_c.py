"""The automatic checks: each passes on a clean programme and fails on a corrupted input. Toy worlds only.

The fast tests use one small release (fewer hours, smaller pools and check samples); the heavy one uses full releases."""
import copy
import dataclasses
import json
from unittest import mock

import numpy as np
import pytest
import yaml

from rx1 import kernels, trace
from rx1.contracts import LINE, LOG_COLUMNS
from rx1.process import checks, credibility as cr, run

PRIOR = {"id": "prior", "ls": {}}
OTHER = {"id": "toy", "ls": {ls: {"set": {"beta": 0.08, "line": {"family": "t", "nu": 6}, "cluster": 4.0}} for ls in ("LS-01", "LS-02", "LS-03", "LS-04", "LS-09")}}
HOURS = 100_000
CANDIDATES, KEPT, CRUDE_ROWS, OUTCOME_RUNS = cr.CANDIDATES, cr.KEPT, checks.CRUDE_ROWS, checks.OUTCOME_RUNS


@pytest.fixture(scope="module")
def clean():
    with mock.patch.multiple(cr, CANDIDATES=12_000, KEPT=2_000), mock.patch.multiple(checks, CRUDE_ROWS=10_000, OUTCOME_RUNS=100_000):
        cr._POOLS.clear()
        done = run.run_release("R1.1", 9_100, 2, "replicate", PRIOR, hours=HOURS, findings=[])
        ev = json.loads(json.dumps(done.evidence))
        yield ev, trace.load_all(), checks.context_from_nature(done.plan, PRIOR)
        cr._POOLS.clear()


def test_clean_programme_passes_every_check(clean):
    out = checks.run_checks(*clean)
    assert len(out) >= 20 and {k: m for k, (ok, m) in out.items() if not ok} == {}
    assert all(f.clause and f.reason for f in checks.CHECKS.values())


def test_few_events_in_the_twin_are_no_alarm(clean):
    with mock.patch.object(checks, "OUTCOME_RUNS", 5_000):
        passed, message = only("twin_outcomes_match_log", *clean)
    assert passed, message


# ---- corruptions ---------------------------------------------------------------------------------------------------------------
# Each takes private copies of (evidence, work products, context) and spoils them.

def result(ev, step):
    return ev[step]["result"]


def log(ctx, ls, **change):
    ctx["logs"][ls] = dataclasses.replace(ctx["logs"][ls], **change)


def no_criterion(ev, wp, ctx):                  # D1
    wp["cl06_hazards"]["acceptance_criteria"]["AC-ped-fatal"]["he"].remove("HE-1.1")


def overlap(ev, wp, ctx):                       # D2
    table = wp["cl06_scenarios"]["encounter_rule"]["table"]
    table.append(dict(table[0]))


def gap(ev, wp, ctx):                           # D3
    wp["cl06_scenarios"]["encounter_rule"]["table"].pop(0)


def dead_link(ev, wp, ctx):
    wp["cl07_triggers"]["triggering_conditions"]["TC-01"]["fi"] = "FI-99"


def condition_not_tested(ev, wp, ctx):
    del result(ev, "known")["tests"]["TEST-403"]


def plan_changed(ev, wp, ctx):                  # D8
    result(ev, "plan")["plan"]["surprise"]["harm_cap"]["pedestrian"]["fatal"] /= 2


def plan_changed_and_rehashed(ev, wp, ctx):
    plan_changed(ev, wp, ctx)
    for f in ev.values():
        f["plan_hash"] = checks.strategy.freeze(result(ev, "plan")["plan"])


def earlier_file_edited(ev, wp, ctx):
    result(ev, "exposure")["hours"] += 1


def reserve_spent(ev, wp, ctx):
    result(ev, "plan")["plan"]["scenarios"]["LS-02"]["b"]["fatal"] *= 1.3


def shares_too_large(ev, wp, ctx):
    result(ev, "plan")["plan"]["errors"]["groups"]["pedestrian"]["per_bound"] *= 2


def step_skipped(ev, wp, ctx):
    ev["random"]["result"] = {"status": "not performed"}


def previous_release(ev, wp, ctx):              # D9
    ev["known"]["release"] = "R1.0"


def carried_over(ev, wp, ctx):
    ctx["other_releases"] = {"R1.0": copy.deepcopy(ev)}


def count_typed(ev, wp, ctx):
    result(ev, "exposure")["scenarios"]["LS-03"]["count"] -= 10


def frames(ev, wp, ctx):                        # D10
    old = ctx["logs"]["LS-01"]
    log(ctx, "LS-01", n=10 * old.n, per_drive=old.per_drive * [1, 10], sample=np.repeat(old.sample[:2_000], 10, axis=0))


def narrow_bound(ev, wp, ctx):
    s = result(ev, "exposure")["scenarios"]["LS-01"]
    s["rate_upper"] = s["rate"] * 1.001


def day_route(ev, wp, ctx):                     # D4
    F = ctx["logs"]["LS-01"].sample_f.copy()
    F[:, 0] &= np.arange(len(F)) % 2 == 0
    log(ctx, "LS-01", sample_f=F)


def unassigned(ev, wp, ctx):
    result(ev, "exposure")["encounters_without_scenario"] = 0      # a constant where nothing can be measured


def optimistic_detection(ev, wp, ctx):          # D5
    for numbers in result(ev, "credibility")["scenarios"]["LS-02"]["twin"].values():
        numbers["vars"][str(LINE)]["p1"] *= 1.15


def braking_too_late_in_the_twin(ev, wp, ctx):
    for numbers in result(ev, "credibility")["scenarios"]["LS-02"]["twin"].values():
        numbers["vars"]["6"]["p1"] *= 3.0


def wet_result_ignored(ev, wp, ctx):            # D6: the proving ground braked 8 % less on wet markings, the twin does not know
    real = ctx["proving_ground"]
    wet = real.factors[:, 1]
    ctx["proving_ground"] = dataclasses.replace(real, a_real=np.where(wet, 0.92 * real.a_real, real.a_real))


def no_family_fits(ev, wp, ctx):
    for f in result(ev, "credibility")["scenarios"]["LS-03"]["families"].values():
        f["p_value"] = 1e-9


def at_a_limit(ev, wp, ctx):
    result(ev, "credibility")["scenarios"]["LS-09"]["families"]["gpd"]["shape"] = cr.XI[1]


def missed_region(ev, wp, ctx):                 # D7: the rows behind q miss most of a second region
    for t in result(ev, "random")["scenarios"]["LS-07"]["tiers"].values():
        t["q_by_family_rows"] = {k: 0.2 * v for k, v in t["q_by_family_rows"].items()}


def bound_shaved(ev, wp, ctx):
    result(ev, "random")["scenarios"]["LS-02"]["tiers"]["fatal"]["q_upper"] *= 0.5


def curves_swapped(ev, wp, ctx):                # D11, in the numbers
    v = result(ev, "random")["scenarios"]["LS-05"]["tiers"]
    v["serious"], v["fatal"] = v["fatal"], v["serious"]


def passed_without_number(ev, wp, ctx):
    result(ev, "known")["tests"]["TEST-301"] = {"result": "passed"}


def not_reviewed(ev, wp, ctx):                  # D12
    s = result(ev, "surprise")["scenarios"]["LS-01"]
    s["reviewed"] -= 1


def power_claimed(ev, wp, ctx):
    result(ev, "surprise")["power"]["LS-01, shorter detection distance"]["lower"] = 0.999


def unknown_term_small(ev, wp, ctx):
    result(ev, "surprise")["terms"]["pedestrian, fatal"]["U"] *= 0.5


def verdict_edited(ev, wp, ctx):
    result(ev, "verdict")["criteria"]["AC-ped-fatal"]["total_upper"] *= 0.8


def failed_test_dropped(ev, wp, ctx):
    result(ev, "known")["tests"]["TEST-404"]["result"] = "failed"
    for c in result(ev, "verdict")["critical_checks"].values():
        c["passed"] = True


def not_rehearsed(ev, wp, ctx):
    result(ev, "operation")["tests"]["TEST-902"]["result"] = "failed"


def seed_in_the_log(ev, wp, ctx):
    X = ctx["logs"]["LS-02"].sample.copy()
    X[0, LINE] *= 0.2
    log(ctx, "LS-02", sample=X)


def no_number(ev, wp, ctx):
    result(ev, "random")["scenarios"]["LS-04"]["tiers"]["fatal"]["q_upper"] = float("nan")


def rows_disagree(ev, wp, ctx):
    result(ev, "random")["scenarios"]["LS-04"]["rows_against_simulation"] = {"t, serious": {"rows": 1.0e-8, "simulation": 1.3e-8, "z": -9.0, "rows_se": 1.0e-10}}


def factor_hardly_met(ev, wp, ctx):
    F = ctx["logs"]["LS-01"].combos_f.copy()
    F[:, 2] &= np.arange(len(F)) < 50
    log(ctx, "LS-01", combos_f=F)


def combinations_not_stored(ev, wp, ctx):
    old = ctx["logs"]["LS-09"]
    log(ctx, "LS-09", combos=old.combos[:50], combos_f=old.combos_f[:50])


def thin_condition_dropped(ev, wp, ctx):
    result(ev, "known")["tests"]["TEST-101"]["conditions"].append("TEST-101: combinations of factors with fewer than 30 rows carry 40% of q in LS-09, limit 10%")


def combination_not_judged(ev, wp, ctx):
    result(ev, "known")["tests"]["TEST-101"]["observed"]["LS-09"]["with_own_estimate"] -= 1


def new_condition_not_tested(ev, wp, ctx):
    result(ev, "plan")["plan"]["conditions"]["findings"].append({"key": "k", "ls": ["LS-01"], "index": 5})


def driven_through_the_gate(ev, wp, ctx):
    result(ev, "plan")["gate"] = {"passed": False, "scenarios_over_the_limit": ["LS-02 fatal: 9 b"], "failed_tests": []}


SPOILED = {
    "work_products_complete": [dead_link], "criteria_and_events_linked": [no_criterion], "encounter_rule_closed": [overlap, gap],
    "triggering_conditions_tested": [condition_not_tested, new_condition_not_tested], "plan_hash_unchanged": [plan_changed], "plan_follows_rules": [plan_changed_and_rehashed],
    "files_in_order": [earlier_file_edited], "budgets_and_reserves": [reserve_spent], "error_shares_add_up": [shares_too_large],
    "gate_and_missing_steps_consistent": [step_skipped, driven_through_the_gate], "evidence_of_this_release": [previous_release, carried_over],
    "counts_follow_from_logs": [count_typed], "units_are_independent": [frames], "rate_bounds_carry_the_clusters": [narrow_bound],
    "routes_represent_the_trip_plan": [day_route], "no_encounter_without_scenario": [unassigned],
    "twin_detection_matches_log": [optimistic_detection], "twin_outcomes_match_log": [braking_too_late_in_the_twin],
    "proving_ground_correction_applied": [wet_result_ignored], "twin_equivalent_on_test_runs": [wet_result_ignored],
    "a_tail_family_fits": [no_family_fits], "parameters_away_from_limits": [at_a_limit], "fatal_not_above_serious": [curves_swapped],
    "crude_sample_agrees": [missed_region], "simulation_bounds_follow_counts": [bound_shaved],
    "every_executed_test_has_a_quantity": [passed_without_number], "every_surprise_reviewed": [not_reviewed],
    "seed_power_is_measured": [power_claimed, seed_in_the_log], "unknown_term_follows": [unknown_term_small], "verdict_follows_from_inputs": [verdict_edited],
    "failures_reach_the_verdict": [failed_test_dropped], "field_process_ready": [not_rehearsed], "every_number_is_finite": [no_number], "rows_agree_with_simulation": [rows_disagree],
    "rare_factors_are_named": [factor_hardly_met], "rare_combinations_are_stored": [combinations_not_stored],
    "thin_combinations_are_carried": [thin_condition_dropped, combination_not_judged],
}


def only(name, ev, wp, ctx):
    with mock.patch.dict(checks.CHECKS, {name: checks.CHECKS[name]}, clear=True):
        return checks.run_checks(ev, wp, ctx)[name]


@pytest.mark.parametrize("name, spoil", [(n, s) for n, many in SPOILED.items() for s in many])
def test_a_corrupted_input_is_caught(clean, name, spoil):
    ev, wp, ctx = copy.deepcopy(clean[0]), copy.deepcopy(clean[1]), {**clean[2], "logs": dict(clean[2]["logs"])}
    spoil(ev, wp, ctx)
    passed, message = only(name, ev, wp, ctx)
    assert not passed and "could not be run" not in message, message


def test_injury_curves_swapped_in_the_simulator(clean):    # D11, in the code
    real = kernels.eval_x

    def swapped(p, X):
        o = real(p, X)
        return {**o, "p_serious": o["p_fatal"], "p_fatal": o["p_serious"]}

    with mock.patch.object(kernels, "eval_x", swapped):
        passed, message = only("severity_function_is_the_contract", *clean)
    assert not passed and "contract" in message


def test_every_check_has_a_corruption():
    assert set(checks.CHECKS) == set(SPOILED) | {"severity_function_is_the_contract"}


def test_missing_raw_data_and_broken_files_fail(clean):
    ev, wp, _ = clean
    assert not only("counts_follow_from_logs", ev, wp, None)[0]
    broken = copy.deepcopy(ev)
    del broken["plan"]["result"]
    assert not any(ok for ok, _ in checks.run_checks(broken, wp, None).values())


def test_a_release_stopped_at_the_gate(clean):
    done = run.run_release("R1.0", 9_002, 1, "replicate", PRIOR, hours=HOURS, findings=[])
    out = checks.run_checks(json.loads(json.dumps(done.evidence)), clean[1])
    assert {k: m for k, (ok, m) in out.items() if not ok} == {}


@pytest.mark.heavy
@pytest.mark.parametrize("release, seed, world", [("R1.1", 9_100, PRIOR), ("R1.1", 9_207, OTHER), ("R1.2", 9_400, PRIOR)])
def test_full_replicates_pass_from_the_command_line(release, seed, world, tmp_path, capsys):
    full_size = mock.patch.multiple(cr, CANDIDATES=CANDIDATES, KEPT=KEPT), mock.patch.multiple(checks, CRUDE_ROWS=CRUDE_ROWS, OUTCOME_RUNS=OUTCOME_RUNS)
    with full_size[0], full_size[1]:             # the small numbers of the fixture above may still be in place
        cr._POOLS.clear()
        run.run_release(release, seed, 2, "replicate", world, findings=[], out=tmp_path)
        (tmp_path / "world.yaml").write_text(yaml.safe_dump(world))
        assert checks.main([str(tmp_path), "--world", str(tmp_path / "world.yaml")]) == 0, capsys.readouterr().out
        cr._POOLS.clear()
