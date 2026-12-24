"""Clauses 10 to 13 and the loop, on toy worlds only (never the world of RX-1)."""
import ast
import copy
import dataclasses
import json
import pathlib

import numpy as np
import pytest

from rx1 import kernels, nature, trace, twin, world
from rx1.contracts import EVIDENCE_STEPS, GROUPS, TIERS, ProgrammeResult, Verdict
from rx1.process import credibility as cr, known, operation, run, strategy, unknown, verdict

PRIOR = {"id": "prior", "ls": {}}
GLARE = dict(key="toy_glare", text="Something shines into the camera on a wet road", parent=1, p_on=6e-4, p_off=0.0, mult={9: 0.22}, p_novelty=0.6, p_found=0.9)
HIDDEN = {"id": "toy", "ls": {"LS-01": {"hidden": {5: GLARE}}, "LS-02": {"hidden": {5: dict(GLARE)}}}}
SEED = 9_002


@pytest.fixture(scope="module")
def small_pools():
    old = cr.CANDIDATES, cr.KEPT
    cr.CANDIDATES, cr.KEPT = 30_000, 4_000
    cr._POOLS.clear()
    yield
    cr.CANDIDATES, cr.KEPT = old
    cr._POOLS.clear()


@pytest.fixture(scope="module")
def plan():
    return strategy.plan("R1.1", 2, seed=SEED)


@pytest.fixture(scope="module")
def logs(plan):
    return nature.drive("R1.1", 200_000, plan["seeds"]["drive"], HIDDEN)


# ---- separation from nature --------------------------------------------------------------------------------------------------------

def test_process_code_does_not_reach_the_audit():
    folder = pathlib.Path(run.__file__).parent
    for f in folder.glob("*.py"):
        text = f.read_text(encoding="utf-8")
        assert "rx1.audit" not in text and "nature_params" not in text, f.name
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.ImportFrom) and node.module == "rx1.nature":
                assert {a.name for a in node.names} <= {"drive", "proving_ground"}, f.name
            names = [a.name for a in node.names] if isinstance(node, (ast.Import, ast.ImportFrom)) else []
            assert "nature" not in names and "audit" not in names and "rx1.nature" not in names, f.name


# ---- Clause 10 -----------------------------------------------------------------------------------------------------------------------

def test_motion_of_k1_is_the_kernel():
    for ls in ("LS-02", "LS-04"):
        p = twin.params("R1.1", ls)
        o = kernels.eval_u(p, *kernels.sample(p, 200_000, 4))
        assert np.array_equal(known.in_path(known.crossing(p, o["x"]), 2.0), o["hb"])


def test_points_and_test_ids_follow_the_catalogue(plan):
    tests, conditions = (world.read_yaml(world.WORKPRODUCTS / f"{f}.yaml")[k] for f, k in (("cl10_tests", "tests"), ("cl07_triggers", "triggering_conditions")))
    for tc, d in conditions.items():
        t = tests[f"TEST-4{tc[3:]}"]
        assert t["tc"] == [tc] and len(known.points(twin.params("R1.1", d["ls"]), d["region"])) == t["points"]
    assert sorted(plan["tests"]["executed"] + plan["tests"]["not_executed"]) == sorted(tests) and len(plan["tests"]["not_executed"]) == 27


def test_a_contact_without_the_function_in_the_twin_is_not_judged(plan):
    d = world.read_yaml(world.WORKPRODUCTS / "cl07_triggers.yaml")["triggering_conditions"]["TC-17"]
    r = known.corner_test("TC-17", d, cr.planning_estimates(plan, "LS-09"), plan["scenarios"]["LS-09"], 1, "R1.1")
    assert known.judge("TC-17", r)[0] == known.NOT_DECIDED and known.judge("TC-05", r)[0] == known.judge("TC-18", r)[0] == "failed"
    assert all(set(q) >= {"p_hb", "p_contact", "p_serious", "p_fatal", "margin_m"} for q in r["points"])


# ---- Clause 11 -----------------------------------------------------------------------------------------------------------------------

def test_rates_use_the_drive_as_unit(plan, logs):
    e = unknown.exposure(logs, plan)
    for ls, s in e["scenarios"].items():
        assert s["rate"] < s["rate_upper"] < 1.35 * s["rate"] and s["sum_of_drives_equals_count"] and s["method"].startswith("clustered")
        assert s["confidence"] == pytest.approx(1 - plan["errors"]["groups"][plan["scenarios"][ls]["group"]]["per_bound"])
    assert e["one_rate_for"]["counts_equal"] and e["scenarios"]["LS-05"]["rate"] == e["scenarios"]["LS-06"]["rate"]
    assert unknown.rate_upper(np.r_[1, np.zeros(999)], np.full(1000, 8.0), 0.99)[1].startswith("Poisson")


def test_shares_of_night_and_wet_road_are_compared_with_the_trip_plan(plan, logs):
    assert unknown.exposure(logs, plan)["routes"]["outside"] == []
    other = {"id": "w", "ls": {ls: {"set": {"factors": {0: {"p_on": 0.12, "p_off": 0.12}}}} for ls in ("LS-01", "LS-07")}}
    r = unknown.routes(nature.drive("R1.1", 200_000, 77_003, other), plan)
    assert [v.split(":")[0] for v in r["outside"]] == ["night in LS-01", "night in LS-07"] and r["district"] == "not in the log"


def test_a_finding_counts_as_a_listed_factor(plan):
    f = [{"key": "toy_glare", "ls": ["LS-01", "LS-02"], "index": 5, "planning": {}}]
    p = strategy.plan("R1.2", 3, f, seed=SEED)
    with strategy.listing("R1.2", f):
        e = unknown.exposure(nature.drive("R1.2", 200_000, 77_004, {"id": "w", "ls": {"LS-01": {"hidden": {5: GLARE}}}}), p)["scenarios"]
    log = nature.drive("R1.2", 20_000, 77_004, PRIOR)["LS-08"]                                     # 40 events: every number is exact
    small = unknown.exposure({**{ls: log for ls in ("LS-05", "LS-06")}, "LS-08": log}, p)["scenarios"]["LS-08"]["encounters_per_factor"]
    assert small["night"] == log.sample_f[:, 0].sum() and small["wet_road"] == log.sample_f[:, 1].sum()
    assert abs(e["LS-01"]["encounters_per_factor"]["finding toy_glare"] - 24) < 25 and set(e["LS-02"]["factors_below_minimum"]) == {"finding toy_glare"}


def test_combinations_without_enough_rows_are_named(small_pools, plan, logs):
    est = {ls: cr.planning_estimates(plan, ls) for ls in logs}
    pools = {ls: cr.rows(plan, ls) for ls in logs}
    integrals = {ls: {"normal": cr.integrate(pools[ls], e, "normal")} for ls, e in est.items()}
    r = known.detection_per_combination(logs, est, pools, integrals, plan)
    for ls, v in r["observed"].items():
        assert 0 <= v["share_of_fewer_rows"] <= 1 and all(x["rows"] < 30 for x in v["fewer_rows"].values())
        assert any(ls in c for c in r["conditions"]) == (v["share_of_fewer_rows"] > 0.10)
    # without the rows that the log keeps for each combination, more of them are thin (R-13)
    bare = {ls: dataclasses.replace(log, combos=log.combos[:0], combos_f=log.combos_f[:0]) for ls, log in logs.items()}
    less = known.detection_per_combination(bare, est, pools, integrals, plan)["observed"]
    assert less["LS-04"]["share_of_fewer_rows"] > r["observed"]["LS-04"]["share_of_fewer_rows"] and less["LS-09"]["with_own_estimate"] < r["observed"]["LS-09"]["with_own_estimate"]
    new = known.new_conditions(est, {"IQ-02": {"ls": "LS-02", "factors": [1, 4], "own_condition": True}, "IQ-03": {"ls": "LS-01", "factors": [0, 3], "own_condition": True},
                                     "IQ-01": {"ls": "LS-02", "factors": [2, 3], "own_condition": False}}, world.read_yaml(world.WORKPRODUCTS / "cl07_triggers.yaml")["triggering_conditions"], plan)
    assert set(new) == {"IQ-02", "IQ-03"} and new["IQ-03"]["result"] == "covered" and len(new["IQ-02"]["points"]) == 5


def test_the_log_hash_sees_a_change(logs):
    h = unknown.log_hash(logs)
    old = logs["LS-03"].sample[5, 9]
    logs["LS-03"].sample[5, 9] = old * 1.0001
    assert unknown.log_hash(logs) != h
    logs["LS-03"].sample[5, 9] = old
    assert unknown.log_hash(logs) == h


def test_the_level_stays_in_front_of_the_weakest_seed(plan):
    """Room in the storage and power at once: a detection distance at the upper end of the claimed size lies well beyond the level of x9."""
    for ls, level in plan["surprise"]["levels"].items():
        assert np.log(plan["surprise"]["size"][1]) / twin.prior(ls)["vars"][9]["p2"] < level["x9"] - 0.6, ls
    assert 6 * plan["surprise"]["capacity"] <= plan["surprise"]["storage"]


def test_a_large_claimed_error_is_no_agreement(plan):
    """The rule of the comparison on hand-made numbers: ratio 5.9 with an error of 90 % does not count."""
    r = plan["rows_against_simulation"]
    agree = lambda q, se, mean: (abs(q - mean) <= r["sigmas"] * se or abs(q / mean - 1) <= r["relative"]) and se <= r["claimed_error"] * q
    assert not agree(5.9, 5.3, 1.0) and agree(0.95, 0.03, 1.0) and agree(1.3, 0.1, 1.0) and not agree(0.8, 0.03, 1.0)


def test_seeds_have_the_frozen_size_and_leave_the_log_alone(plan, logs):
    for ls in ("LS-02", "LS-09"):
        log = logs[ls]
        before = log.sample.copy()
        for kind in plan["surprise"]["kinds"]:
            X, F, g, loss = unknown.seeded(log, ls, plan, kind)
            assert len(X) == 200 and loss.min() >= 1.0
            assert np.allclose(kernels.eval_x(twin.params("R1.1", ls), X)["g"], g)
            r9 = twin.residuals(ls, X, F, g)[0] * twin.prior(ls)["vars"][9]["p2"]
            if kind.startswith("shorter"):
                assert np.exp(r9).min() > 0.149 and np.exp(r9).max() < 0.301
        assert np.array_equal(before, log.sample)


def test_a_hidden_condition_is_found_and_counted(plan, logs):
    s = unknown.surprise(logs, plan)
    expected = 200_000 * 1.8 * 0.2 * 6e-4 * 0.95
    assert abs(s["unlisted_encounters"] - expected) < 5 * np.sqrt(expected) and {f["key"] for f in s["findings"]} == {"toy_glare"}
    assert s["scenarios"]["LS-03"]["unlisted"] == 0 and s["every_surprise_reviewed"]
    assert min(v["share"] for v in s["power"].values()) > 0.8 and all(v["lower"] < v["share"] for v in s["power"].values())
    t = s["terms"]["pedestrian, fatal"]
    assert t["U"] == pytest.approx(t["rate_upper"] * 1e-3 / t["power_lower"]) and t["U_blind_detection"] > t["U"] and t["rate_upper"] > s["unlisted_encounters"] / 200_000
    # rows below the level are never looked up: a level that nothing reaches finds nothing
    blind = copy.deepcopy(plan)
    for v in blind["surprise"]["levels"].values():
        v.update(x9=-1e3, g=-1e3)
    assert unknown.surprise(logs, blind)["unlisted_encounters"] == 0


def test_size_of_a_finding(plan, logs):
    e = cr.estimate(logs["LS-01"], "LS-01", "R1.1", plan)
    find = next(f for f in unknown.surprise(logs, plan)["findings"] if f["ls"] == "LS-01")
    s = unknown.size_of(find, logs["LS-01"], e)
    assert s["parent"] == 1 and s["p_off"] == 0 and s["mult"][9] == pytest.approx(0.22, rel=0.15) and s["p_on"] == pytest.approx(6e-4, rel=0.6)


# ---- Clause 12 ---------------------------------------------------------------------------------------------------------------------------

def inputs(plan, level=0.1, spread=1.5, k=0, unknown_share=0.05):
    """Exposure, random and surprise results in which every criterion is used to `level` by point estimates and `spread` times that by bounds."""
    a = {(c["group"], c["tier"]): c["limit"] for c in plan["criteria"].values()}
    share = {ls: s["share"] for ls, s in plan["scenarios"].items()}
    exposure = {"scenarios": {ls: {"rate": 1.0, "rate_upper": 1.0, "factors_below_minimum": {}} for ls in share}, "routes": {"outside": []}}
    random = {ls: {"tiers": {t: {"q": level * share[ls] * a[s["group"], t], "q_upper": spread * level * share[ls] * a[s["group"], t]} for t in TIERS}} for ls, s in plan["scenarios"].items()}
    surprise = {"terms": {f"{g}, {t}": {"U": unknown_share * a[g, t], "U_point": 0.1 * unknown_share * a[g, t], "U_blind_detection": 1.0, "power_lower": 0.8} for g in GROUPS for t in TIERS}, "unlisted_encounters": k}
    return exposure, random, surprise


FACTS = {k: (True, "") for k in ("plan", "evidence", "encounter_rule", "equivalence", "tails", "surprises")}


def results(plan, **change):
    tests = {t: {"result": "passed"} for t in plan["tests"]["executed"]} | {t: {"result": known.NOT_EXECUTED} for t in plan["tests"]["not_executed"]}
    tests["TEST-801"]["shares"], tests["TEST-802"]["shares"] = {"LS-02": {"below_3_s": 0.003}}, {}
    for t, v in change.items():
        tests[t.replace("_", "-")].update(v)
    return {"tests": tests, "groups_above_3_times": [], "new_conditions": {"IQ-02": {"result": "passed", "reason": ""}, "finding k, LS-01": {"result": "failed", "reason": "avoidable contact"}}}


def test_outcomes(plan):
    decide = lambda facts=FACTS, tests=None, **k: verdict.decide(plan, *inputs(plan, **k), facts, tests or results(plan))
    ok = decide()
    assert ok["outcome"] == "accept" and ok["recommendation"]["outcome"] == "conditional"
    text = " | ".join(ok["recommendation"]["conditions"])
    assert "TEST-801: less than 3 s in 0.003" in text and "finding k, LS-01" in text and "IQ-02" not in text and "readiness RC-04" in text and len(ok["readiness"]) == 12
    assert decide(level=0.5, spread=2.0)["outcome"] == "conditional" and decide(level=0.5, spread=2.0)["conditions"]
    assert decide(level=0.95)["outcome"] == "reject"
    assert decide(unknown_share=0.12)["outcome"] == "conditional" and decide(unknown_share=1.2)["outcome"] == "reject"
    broken = decide(facts={**FACTS, "tails": (False, "none fits")})
    assert broken["outcome"] == "reject" and broken["failed_checks"] == ["At least one tail family fits"]
    assert decide(facts={k: v for k, v in FACTS.items() if k != "plan"})["outcome"] == "reject"
    assert decide(tests=results(plan, TEST_801={"result": "failed"}))["outcome"] == "accept"          # counts for the recommendation only
    assert decide(tests=results(plan, TEST_901={"result": "failed"}))["outcome"] == "reject"
    thin = decide(tests=results(plan, TEST_101={"conditions": ["TEST-101: too thin"]}))
    assert thin["outcome"] == "conditional" and thin["conditions"] == ["TEST-101: too thin"]


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), 0.0, -1.0, None])
def test_no_number_that_is_not_a_bound_can_pass(plan, bad):
    def with_change(change):
        e, r, s = inputs(plan)
        change(e, r, s)
        try:
            return verdict.decide(plan, e, r, s, FACTS, results(plan))["outcome"]
        except TypeError:                                # None cannot be computed with: the programme stops
            return "reject"
    assert with_change(lambda e, r, s: r["LS-02"]["tiers"]["fatal"].update(q_upper=bad)) == "reject"
    assert with_change(lambda e, r, s: r["LS-02"]["tiers"]["serious"].update(q=bad)) == "reject"
    assert with_change(lambda e, r, s: e["scenarios"]["LS-04"].update(rate_upper=bad)) == "reject"
    assert with_change(lambda e, r, s: s["terms"]["pedestrian, fatal"].update(U=bad)) == "reject"


def test_a_missing_result_fails(plan):
    for t in ("TEST-207", "TEST-404", "TEST-902"):
        r = results(plan)
        del r["tests"][t]
        assert verdict.decide(plan, *inputs(plan), FACTS, r)["outcome"] == "reject"
    e, r, s = inputs(plan)
    r["LS-04"]["rows_against_simulation"] = {"t, serious": {"ratio": 0.8, "z": -5.0, "agree": False}, "t, fatal": {"ratio": 0.8, "z": -5.0, "agree": False}}
    d = verdict.decide(plan, e, r, s, FACTS, results(plan))
    assert d["outcome"] == "reject" and "LS-04" in next(c["detail"] for t, c in d["critical_checks"].items() if t.startswith("Evidence"))


def test_routes_and_rare_findings_are_named_conditions(plan):
    e, r, s = inputs(plan)
    e["routes"]["outside"], e["scenarios"]["LS-02"]["factors_below_minimum"] = ["night in LS-01: 0.12 of the encounters, trip plan 0.30"], {"finding k": 40}
    e["scenarios"]["LS-01"]["factors_below_minimum"] = {"wet_road": 50}                                # commanded on the proving ground
    d = verdict.decide(plan, e, r, s, FACTS, results(plan))
    assert d["outcome"] == "conditional" and len(d["conditions"]) == 2 and any("finding k met in 40" in c for c in d["conditions"]) and any("DF-02" in c for c in d["conditions"])


def test_condition_two_acts_on_one_scenario(plan):
    exposure, random, surprise = inputs(plan, level=0.05)
    a = plan["criteria"]["AC-occ-serious"]["limit"]
    random["LS-10"]["tiers"]["serious"]["q_upper"] = 0.2 * a                # limit 0.17 A, total far below 0.9 A
    d = verdict.decide(plan, exposure, random, surprise, FACTS, results(plan))
    assert d["outcome"] == "conditional" and [c for c in d["conditions"] if "(2)" in c and "LS-10" in c] and not [c for c in d["conditions"] if "(1)" in c]
    assert [r.passed for r in verdict.ac_results(d)].count(False) == 1


# ---- Clause 13 ------------------------------------------------------------------------------------------------------------------------------

def test_the_e_process_keeps_its_error_rate_with_clusters():
    rng, hours, alarms = np.random.default_rng(3), np.full(4_000, 8.0), 0
    for _ in range(400):
        counts = 3 * rng.poisson(0.002 / 3 * hours)                          # clusters of three, rate exactly at the limit
        alarms += operation.betting(counts, hours, 0.002).max() >= np.log(20)
    assert alarms / 400 <= 0.05 + 3 * np.sqrt(0.05 * 0.95 / 400)
    assert operation.betting(rng.poisson(0.006 * hours), hours, 0.002).max() > np.log(20)


def test_monitor_reports_finds_and_higher_rates(plan, logs):
    rates, s = unknown.exposure(logs, plan), unknown.surprise(logs, plan)
    clean = nature.drive("R1.1", 200_000, 77_001, PRIOR)
    field = operation.field_plan(plan, rates, {}, s, clean)
    assert {a["spi"] for a in operation.monitor(clean, field)} <= {"SPI-02"}
    found = operation.monitor(logs, field)
    first = next(a for a in found if a["spi"] == "SPI-01")
    assert first["kind"] == "single find" and "toy_glare" in first["what"] and first["hour"] < 60_000 and found == sorted(found, key=lambda a: a["hour"])
    more = nature.drive("R1.1", 200_000, 77_002, {"id": "w", "ls": {"LS-07": {"set": {"lam": 0.006}}}})
    assert any(a["spi"] == "SPI-05" and a["what"] == "HB-3" for a in operation.monitor(more, field))
    assert len(operation.monitor([clean, more], field)) >= 1 and operation.rehearsal(plan)["result"] in ("passed", "failed")


# ---- the programme ------------------------------------------------------------------------------------------------------------------------------

def test_gate_stops_the_first_release(small_pools, tmp_path):
    r = run.run_release("R1.0", SEED, 1, "replicate", PRIOR, findings=[], out=tmp_path)
    assert r.result.verdict == Verdict.REJECT and r.result.failed_checks == ("gate before the drive",) and trace.evidence_problems(tmp_path) == {}
    following, listed, why = run.way_on(r, [])
    assert following == "R1.1" and listed == [] and "MOD-01" in why
    assert run.verify(tmp_path) == []


def test_a_plan_changed_after_the_drive_stops_the_programme(small_pools, monkeypatch):
    real = run.drive

    def tampering(release, hours, seed, w):
        out = real(release, 2_000, seed, w)
        monkeypatch.setattr(strategy, "GOF_LEVEL", 0.0)
        monkeypatch.setattr(strategy, "input_hashes", lambda h=strategy.input_hashes(): {**h, "workproducts/cl06_hazards.yaml": "changed"})
        return out

    monkeypatch.setattr(run, "drive", tampering)
    with pytest.raises(strategy.PlanChanged):
        run.programme("R1.1", SEED, 2, "replicate", PRIOR, findings=[])


def test_the_evidence_folder_is_protected(tmp_path, capsys):
    for args in (["--mode", "replicate"], ["--world", "w.yaml"], ["--seed", "7"]):
        with pytest.raises(SystemExit):
            run.main(args)
    (tmp_path / "R1.0").mkdir()
    (tmp_path / "R1.0" / "plan.json").write_text("{}")
    with pytest.raises(SystemExit):
        run.main(["--mode", "replicate", "--seed", "7", "--out", str(tmp_path)])
    assert "overwrite" in capsys.readouterr().err


def test_rules_of_the_loop():
    def after(release, attempt, outcome, failing=(), finds=()):
        ac = ProgrammeResult(release, 1, attempt, Verdict(outcome), ())
        return run.way_on(run.Run(ac, {}, {"verdict": {"result": {"failing_scenarios": list(failing)}}}, tuple(finds)), [])
    find = {"key": "k", "ls": ["LS-01"], "index": 5}
    assert after("R1.1", 2, "accept", finds=[find])[0] is None
    assert after("R1.1", 2, "reject", finds=[find])[:2] == ("R1.2", [find])
    assert after("R1.1", 2, "conditional")[0] is None and after("R1.2", 3, "reject", finds=[find])[0] is None
    assert after("R1.0", 1, "reject", ["LS-04"])[0] is None and after("R1.0", 1, "reject", ["LS-02"])[0] == "R1.1"


def test_findings_file_round_trip(tmp_path, monkeypatch):
    path = tmp_path / "findings.yaml"
    path.write_text("# head stays\nR1.2: []\n")
    f = {"key": "k", "ls": ["LS-01", "LS-02"], "index": 5, "planning": {}}
    runs = [run.Run(ProgrammeResult(r, 1, i + 1, Verdict.REJECT, ()), {"conditions": {"findings": fs}}, {}, ()) for i, (r, fs) in enumerate((("R1.0", []), ("R1.1", []), ("R1.2", [f])))]
    run.write_findings(runs, path)
    assert path.read_text().startswith("# head stays")
    monkeypatch.setattr(world, "PARAMS", tmp_path)
    assert world.findings("R1.2", "LS-02") == [{"key": "k", "ls": ["LS-01", "LS-02"], "index": 5}] and world.findings("R1.1", "LS-02") == []


@pytest.mark.heavy
def test_toy_world_equal_to_the_prior_is_not_rejected(tmp_path):
    r = run.run_release("R1.1", 9_100, 2, "replicate", PRIOR, findings=[], out=tmp_path)
    assert r.result.verdict in (Verdict.ACCEPT, Verdict.CONDITIONAL) and r.result.recommendation == Verdict.CONDITIONAL and len(r.result.ac) == 6
    assert set(r.result.evidence) == set(EVIDENCE_STEPS) and trace.evidence_problems(tmp_path) == {} and r.findings == ()
    again = run.run_release("R1.1", 9_100, 2, "replicate", PRIOR, findings=[])
    assert again.result == r.result
    p = tmp_path / "R1.1" / "random.json"
    e = json.loads(p.read_text())
    e["result"]["scenarios"]["LS-02"]["tiers"]["fatal"]["q_upper"] *= 3
    p.write_text(json.dumps(e))
    problems = " ".join(run.verify(tmp_path))
    assert "hash" in problems and "AC-ped-fatal" in problems and "q bound of LS-02 fatal" in problems


@pytest.mark.heavy
def test_loop_with_a_strong_hidden_condition():
    runs = run.loop_runs(9_101, "replicate", HIDDEN)
    assert [r.result.release for r in runs] == ["R1.0", "R1.1", "R1.2"]
    assert runs[1].result.verdict == Verdict.REJECT and runs[1].evidence["verdict"]["result"]["way_back"] == "unlisted condition"
    listed = runs[2].plan["conditions"]["findings"]
    assert [(f["key"], f["ls"], f["index"]) for f in listed] == [("toy_glare", ["LS-01", "LS-02"], 5)]
    assert runs[2].evidence["surprise"]["result"]["unlisted_encounters"] == 0
    factor = runs[2].evidence["credibility"]["result"]["scenarios"]["LS-01"]["twin"]["normal"]["factors"]["5"]
    assert factor["mult"]["9"] == pytest.approx(0.22, rel=0.1) and factor["p_cap"] == pytest.approx(0.9, abs=0.12)
    assert world.findings("R1.2", "LS-01") == []             # the file is not touched


@pytest.mark.heavy
def test_replicate_and_full_give_the_same_bound(plan, logs):
    ls = "LS-09"
    small = copy.deepcopy(plan)
    small["scenarios"] = {ls: small["scenarios"][ls]}
    e = cr.estimate(logs[ls], ls, "R1.1", plan)
    pools = cr.rows(plan, ls)
    integrals = {ls: {f: cr.integrate(pools, e, f) for f in e.tails}}
    bounds = {ls: cr.q_bounds(e, pools, integrals[ls], plan, {"names": cr.OFFSETS, "cov": np.zeros((3, 3))})}
    full = unknown.random_simulation({ls: e}, {ls: pools}, integrals, bounds, small, "full")[ls]
    draws = []
    for s in range(200):
        small["seeds"] = {**plan["seeds"], "count": s}
        draws.append(unknown.random_simulation({ls: e}, {ls: pools}, integrals, bounds, small, "replicate")[ls]["tiers"])
    for t in TIERS:
        assert full["rows_against_simulation"][f"{e.best}, {t}"]["agree"] and full["tiers"][t]["q"] == full["rows_against_simulation"][f"{e.best}, {t}"]["simulation"]
        b = np.array([d[t]["q_upper"] for d in draws])
        assert abs(full["tiers"][t]["q_upper"] - b.mean()) < 4 * b.std()
    assert sum(b[0] for b in next(iter(full["batches"].values()))) == plan["scenarios"][ls]["runs"]


@pytest.mark.heavy
def test_bounds_cover_the_toy_truth():
    """q^U and the rate bound against the numbers of a toy world with another tail, speed effect, shorter detection and less grip."""
    toy, missed, ratio = {"id": "toy", "ls": {}}, 0, []
    for ls in ("LS-01", "LS-02", "LS-03", "LS-04", "LS-09"):
        toy["ls"][ls] = {"set": {"vars": {9: {"p1": twin.prior(ls)["vars"][9]["p1"] * 0.95}}, "beta": 0.08, "line": {"family": "t", "nu": 6}, "cluster": 4.0}}
    truth = {}
    for ls in world.load_ls():
        p = twin.params("R1.1", ls, toy["ls"].get(ls, {}).get("set", {}))
        m = kernels.run_mc(p, 100_000_000 if ls in ("LS-01", "LS-04") else 30_000_000, 3)
        truth[ls] = {t: getattr(m, f"sum_{t}") / m.n for t in TIERS}
    for s in range(4):
        r = run.run_release("R1.1", 9_200 + s, 2, "replicate", toy, findings=[])
        for ls, v in r.evidence["random"]["result"]["scenarios"].items():
            for t in TIERS:
                missed += v["tiers"][t]["q_upper"] < truth[ls][t]
                ratio.append(v["tiers"][t]["q_upper"] / truth[ls][t])
    assert missed == 0 and np.median(ratio) < 3, (missed, np.median(ratio))
