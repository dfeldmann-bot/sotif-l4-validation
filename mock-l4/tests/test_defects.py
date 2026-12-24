"""Planted defects (M7) and scorecard: shape, decision rule, and that nothing is 'met' without evidence. The programmes run behind the CLIs."""
import dataclasses
import json

import numpy as np
import pytest

from rx1 import kernels, nature, trace, world
from rx1.audit import defects as D, scorecard as S
from rx1.audit.sealed import NAMES, PRIOR, Context
from rx1.process import credibility, run as process_run, strategy, unknown

HOURS = 4_000


@pytest.fixture(scope="module")
def logs():
    return nature.drive("R1.1", HOURS, 11, PRIOR)


@pytest.fixture(scope="module")
def plan():
    return {"release": "R1.1", "seeds": {"field": 5}, "surprise": {"scope": list(D.ENCOUNTER), "levels": {ls: {"x9": -7.0, "g": -7.0} for ls in D.ENCOUNTER}}}


def test_twelve_open_defects_in_the_words_of_the_spec():
    assert list(D.DEFECTS) == [f"D{i}" for i in range(1, 13)]
    for d in [*D.DEFECTS.values(), *D.VARIANTS.values()]:
        assert all(d[k] for k in ("title", "clause", "reading", "harm", "world", "release")) and d["clause"] in range(5, 14)
        ctx = d["apply"](Context())
        assert {name for name, _ in ctx.hooks} <= set(NAMES) and (ctx.hooks or d["around"])
    assert not set(D.SEEDS) & set(D.CLEAN_SEEDS) and len(set(D.CLEAN_SEEDS)) == 200


@pytest.mark.parametrize("key", ["D1", "D2", "D3"])
def test_work_product_defects_change_the_file_and_nothing_else(key):
    ctx = D.DEFECTS[key]["apply"](Context())
    with D._trace_reads(ctx):
        wp = trace.load_all()
    gaps, overlaps = trace.mece(wp)
    assert (bool(gaps), bool(overlaps)) == (key == "D3", key == "D2")
    assert any("HE-7.1" in ac["he"] for ac in wp["cl06_hazards"]["acceptance_criteria"].values()) == (key != "D1")
    assert trace.mece(trace.load_all()) == ([], [])


def test_frames_are_rows_of_the_same_encounters(logs, plan):
    for ls in ("LS-01", "LS-05"):
        log, frames = logs[ls], D._as_frames(logs[ls], plan, count_too=True)
        assert (frames.n, frames.per_drive[:, 1].sum()) == (10 * log.n, 10 * log.n) and frames.hours == log.hours
        assert len(frames.sample) == min(10 * log.n, 100_000) == len(frames.sample_f) == len(frames.sample_c)
        assert {tuple(r) for r in frames.sample} <= {tuple(r) for r in log.sample}
        assert len(frames.extremes) == len(frames.reviewed) and [r["row"] for r in frames.reviewed] == list(range(len(frames.reviewed)))
        rows = D._as_frames(log, plan, count_too=False)
        assert rows.n == log.n and np.array_equal(rows.per_drive, log.per_drive) and len(np.unique(rows.sample, axis=0)) < len(rows.sample)


def test_defects_on_the_log(logs, plan):
    open_tickets = D.DEFECTS["D12"]["apply"](Context()).apply("logs", logs, plan)
    assert all(r["unlisted"] is None for log in open_tickets.values() for r in log.reviewed) and logs["LS-01"].reviewed[0]["unlisted"] is False
    twice = D.DEFECTS["D2"]["apply"](Context()).apply("logs", logs, plan)
    assert twice["LS-01"].n == logs["LS-01"].n + logs["LS-02"].n == twice["LS-01"].per_drive[:, 1].sum()
    find = dataclasses.replace(logs["LS-01"], reviewed=({**logs["LS-01"].reviewed[0], "unlisted": True}, *logs["LS-01"].reviewed[1:]))
    changed = {**plan, "surprise": json.loads(json.dumps(plan["surprise"]))}
    changed["surprise"]["levels"]["LS-01"] = {"x9": 0.0, "g": 0.0}
    D.DEFECTS["D8"]["apply"](Context()).apply("logs", {**logs, "LS-01": find}, changed)
    assert changed["surprise"]["levels"]["LS-01"]["x9"] < 0 and changed["surprise"]["levels"]["LS-02"] == plan["surprise"]["levels"]["LS-02"]


def test_other_route_changes_rates_and_only_by_day_the_conditions():
    from rx1.audit.nature_params import nature_params, nature_rates
    for by_day in (False, True):
        seen = D._other_route(PRIOR, "R1.1", by_day)
        assert nature_rates("R1.1", seen)["LS-02"] == pytest.approx(0.5 * nature_rates("R1.1", PRIOR)["LS-02"])
        assert nature_rates("R1.1", seen)["LS-08"] == nature_rates("R1.1", PRIOR)["LS-08"]
        assert nature_params("R1.1", "LS-01", seen).p_on[0] == pytest.approx(0.15 if by_day else 0.30)


def test_swapped_curves_reach_the_simulator_and_are_put_back():
    from rx1 import twin
    p = twin.params("R1.1", "LS-05")
    X = kernels.eval_u(p, *kernels.sample(p, 20_000, 3))["x"]
    before, functions = kernels.eval_x(p, X), (kernels.eval_x, kernels.run_mc, credibility._POOLS)
    with D._swapped_curves({}):
        inside, sums = kernels.eval_x(p, X), kernels.run_mc(p, 200_000, 4)
        assert kernels.injury_sup(p)[0] < kernels.injury_sup(p)[1]
    assert np.array_equal(inside["p_serious"], before["p_fatal"]) and np.array_equal(inside["g"], before["g"])
    assert sums.sum_fatal == kernels.run_mc(p, 200_000, 4).sum_serious > sums.sum_serious
    assert functions == (kernels.eval_x, kernels.run_mc, credibility._POOLS)


def test_the_guard_of_the_plan_reports_and_is_put_back():
    note, guard = {}, strategy.require_frozen
    with D._guard_reports(note):
        strategy.require_frozen({"a": 1}, "another hash")
    assert "PlanChanged" in note["guard"] and strategy.require_frozen is guard


def test_memory_gives_the_same_numbers_and_is_put_back():
    functions = (world.read_yaml, trace.load_all, process_run.drive, kernels.line_integral)
    path = world.WORKPRODUCTS / "cl09_strategy.yaml"
    with D._remembering():
        a = process_run.drive("R1.1", 80, 5, PRIOR)
        assert a is process_run.drive("R1.1", 80, 5, PRIOR) and a is not process_run.drive("R1.1", 80, 6, PRIOR)
        content = world.read_yaml(path)
        content["meta"] = None
        assert world.read_yaml(path) == functions[0](path) and trace.load_all() == functions[1]()
    assert unknown.log_hash(a) == unknown.log_hash(nature.drive("R1.1", 80, 5, PRIOR))
    assert functions == (world.read_yaml, trace.load_all, process_run.drive, kernels.line_integral)


def _rows(found: int, clean_fails=()):
    """Raw lines of a defect that check 'a' finds in `found` of the seeds."""
    entry, rows = D.CLEAN | {"title": "t", "clause": 9, "reading": "r", "harm": "h"}, {}
    line = dict(critical={}, outcome="accept", outcome_without_checks="accept", gate=True, unlisted=0, totals_in_A={"AC": 0.3})
    for i, seed in enumerate(D.SEEDS):
        rows[D.clean_key(entry, seed)] = {**line, "failed": dict.fromkeys(clean_fails, "noise")}
        rows[f"X|{seed}"] = {**line, "failed": dict.fromkeys([*clean_fails, *(["a"] if i < found else [])], "text"), "totals_in_A": {"AC": 0.1}}
    return entry, rows


@pytest.mark.parametrize("found, detected", [(0, False), (1, False), (2, True), (3, True)])
def test_two_of_three_seeds_decide(found, detected):
    entry, rows = _rows(found, clean_fails=("always",))
    v = D.judge("X", entry, rows)
    assert (v["detected"], v["detected_in"], v["seeds_run"]) == (detected, found, 3) and "always" not in v["by_checks"]
    assert v["effect"] == "accept -> accept (3); largest change AC 0.3 -> 0.1 A"


def test_a_broken_programme_is_no_detection():
    entry, rows = _rows(0)
    rows[f"X|{D.SEEDS[0]}"] = {"error": "ValueError: x"}
    assert D.judge("X", entry, rows)["detected_in"] == 0


def test_false_alarms_use_the_share_and_show_the_limit():
    rows = [{"seed": i, "failed": {"a": "m"} if i < 3 else {}, "outcome": "accept"} for i in range(200)]
    f = D.false_alarms(rows)
    assert (f["share"], f["with_a_failed_check"]) == (0.015, 3) and 0.03 < f["upper_95"] < 0.04 and f["by_check"] == {"a": 3}


def test_work_goes_on_where_it_stopped(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(D, "programme", lambda entry, seed, raw, until, gate: calls.append(seed) or {"failed": {}, "outcome": "accept"})
    jobs = [(f"clean|{s}", D.CLEAN, s, "enforce") for s in (1, 2, 3)]
    assert D.work(jobs[:2], tmp_path / "r.jsonl", 1e6) == 0 and D.work(jobs, tmp_path / "r.jsonl", 1e6) == 0
    assert calls == [1, 2, 3] and D.work(jobs, tmp_path / "s.jsonl", 0.0) == 3


# ---- scorecard ------------------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def empty(tmp_path, monkeypatch):
    """A tree without audit evidence."""
    thresholds = S.spec_thresholds()
    monkeypatch.setattr(S, "AUDIT", tmp_path / "evidence" / "audit")
    monkeypatch.setattr(S, "EVIDENCE", tmp_path / "evidence")
    monkeypatch.setattr(S, "ROOT", tmp_path)
    monkeypatch.setattr(S, "spec_thresholds", lambda: thresholds)
    return tmp_path


def test_every_metric_of_the_spec_has_a_sentence():
    assert set(S.spec_thresholds()) == set(S.SENTENCES) and all(S.spec_thresholds().values())


def test_nothing_is_met_without_evidence(empty, monkeypatch):
    rows = [S.m3(), S.m4(), S.m5a(), S.m5b(), S.m6(), S.m7(), S.m8(), S.m9(), S.m11(), S.m12(), S.m13(), S.m14(), S.m1(S.trace_evidence()), S.m2(S.trace_evidence()), S.m10(S.trace_evidence())]
    assert len(rows) == 15 and {r["status"] for r in rows} == {S.OPEN} and all(r["reason"] for r in rows)


def _put(folder, name, content):
    path = folder / "evidence" / "audit" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(content))


def test_evidence_of_other_code_is_not_measured_and_a_miss_is_a_miss(empty):
    m8 = {"met": True, "value": 5, "bins": [1] * 5, "worlds": 240, "largest_undetected_part_in_A": 0.2, "bins_in_which_drives_without_a_find_fit": 5, "reason": "Some drives without a find are not accepted (M6)"}
    _put(empty, "blindzone.json", {"process_hashes": {"other": "x"}, "M8": m8})
    assert S.m8()["status"] == S.OPEN
    _put(empty, "blindzone.json", {"process_hashes": strategy.input_hashes(), "M8": m8})
    assert S.m8()["status"] == S.MET
    _put(empty, "blindzone.json", {"process_hashes": strategy.input_hashes(), "M8": m8 | {"met": False, "value": 4}})
    row = S.m8()
    assert row["status"] == S.MISSED and "in 4 of 5 bins" in row["value"] and "fits in 5 of 5 bins. The metric counts releases and stays missed" in row["reason"] and "(M6)" in row["reason"]


OC = {"M5a": {"value": 0.0006, "where": "random worlds, ratio 1.0", "met": True},
      "M6": {"value": 0.0, "where": "R1.2 of RX-1 as it is", "met": False, "lower_limits": {"pedestrian at 0.3": 0.9, "pedestrian at 0.3, exact q instead of rows": 0.6}, "lowest_lower_limit_random_worlds": None,
             "rx1": {"R1.2 of RX-1 as it is": {"true_risk_in_A": {"AC-ped-fatal": 0.27}}}, "beside": {"R1.2 of RX-1 as it is, full programmes": {"programmes": 60, "accept": {"count": 0}}}},
      "M13": {"covered": 0.95, "covered_without_parameter_factor": 0.7, "cells": {r: {"LS-01 serious": {"covered": 0.95, "covered_without_parameter_factor": c}} for r, c in (("R1.0", 0.95), ("R1.1", 0.45))},
              "outside_the_family": {k: {"covered": v, "drives_rejected_by_a_check": {"no tail family fits in a scenario": 0.5}} for k, v in (("gpd tail, xi 0.3", 0.87), ("gpd from the 1 % quantile, xi 0.4", 0.2))}}}


def test_collectors_read_the_format_of_the_verdict_audit(empty):
    """Shapes as rx1.audit.oc, blindzone and field write them (summary functions); invented numbers."""
    code = {"process_hashes": strategy.input_hashes()}
    excess = {r: {"conditions": n + 10, "released": 4, "upper_95": 0.22, "outside_the_claimed_size": {"conditions": n, "released": 3, "upper_95": top}} for r, n, top in (("1.0", 30, 0.24), ("2.0", 28, 0.26))}
    blind = code | {"M8": {"met": True, "value": 5, "bins": [1] * 5, "worlds": 240, "largest_undetected_part_in_A": 0.2, "bins_in_which_drives_without_a_find_fit": 5, "reason": ""}, "M5b": {"threshold": "none", "one_condition_of_any_size_carries_the_excess": excess}}
    find = {"sum": 0.05, "median_hours": 12_000.0, "median_years": 0.03, "met": True}
    away = {"conditions": 120, "can_escape_and_break_A": 7, "smallest_harm_before_the_alarm": 0.4, "any_meets_the_limit": False}
    field = code | {"M14": {"value": 0.05, "met": True, "conditions": {"glare_on_wet_road": find, "worksite_crossing": find | {"sum": 0.000002, "median_years": 38.0}}, "escaped_conditions": {"inside": away, "outside": away | {"can_escape_and_break_A": 0, "smallest_harm_before_the_alarm": None}}},
                    "false_alarms": {"SPI-11_over_many_plans": {ls: {"error_rate_of_the_plan": 0.0125, "alarm_within_one_year": x} for ls, x in (("LS-01", 0.2), ("LS-02", 0.17))}}}
    for name, content in (("oc.json", code | OC), ("blindzone.json", blind), ("field.json", field)):
        _put(empty, name, content)
    rows = {r["id"]: r for r in (S.m5a(), S.m5b(), S.m6(), S.m8(), S.m13(), S.m14())}
    assert {k: r["status"] for k, r in rows.items()} == {"M5a": S.MET, "M5b": S.REPORTED, "M6": S.MISSED, "M8": S.MET, "M13": S.MISSED, "M14": S.MET}
    assert "3 of 30 at 1.0 A, 3 of 28 at 2.0 A; at most 24 to 26 % at 95 %" in rows["M5b"]["value"] and rows["M5b"]["value"] in rows["M5a"]["reason"]                  # the stricter number, beside M5a too
    assert "4 of 40 at 1.0 A, 4 of 38 at 2.0 A; at most 22 % at 95 %" in rows["M5b"]["reason"] and "no proof for anything else" in rows["M5b"]["reason"]
    assert "accepted in 0 of 60 programmes" in rows["M6"]["in_short"] and "7 of 120" in rows["M14"]["reason"] and "none meets" in rows["M14"]["reason"]
    assert "worksite crossing raises an alarm only after 38 fleet years, and until then 2e-06 serious harms" in rows["M14"]["reason"] and "17 to 20 % of the field plans instead of 1.25 %" in rows["M14"]["reason"]


def test_m5a_states_the_limit_of_the_independent_drives(empty):
    """R-17 no. 3: the value comes from sets of drives that share nothing. The file from before the review says that it is one."""
    code = {"process_hashes": strategy.input_hashes()}
    _put(empty, "oc.json", code | OC)
    assert S.m5a()["reason"].startswith(S.BEFORE) and "no limit for the process" in S.m5a()["value"]
    one = {"count": 0, "sets": 80, "upper_95": 0.0368}
    new = {"value": 0.0368, "where": "known risk, AC-ped-fatal, ratio 1.0, 0 of 80 independent sets of drives", "met": True, "smallest_upper_total_in_A": 1.21, "allowed_total_in_A": 0.9,
           "independent_sets": {"known risk, AC-ped-fatal": {"1.0": one, "5.0": one}, "random worlds": {"1.0": {"count": 0, "sets": 24, "upper_95": 0.117}}}, "assumes": "every surprise is really reviewed",
           "complete_programmes_with_an_unsafe_system": {"count": 0, "programmes": 23, "upper_95": 0.122}}
    _put(empty, "oc.json", code | OC | {"M5a": new, "constructed_by_the_reviewer": {}})
    row = S.m5a()
    assert row["status"] == S.MET and row["value"] == "0 of 80 independent sets of drives per criterion accepted; at most 3.7 % at 95 %" and S.BEFORE not in row["reason"]
    assert all(w in row["reason"] for w in ("1.21 A", "0 of 23 accepted, upper limit 12%", "really reviewed", "M5b"))
    assert S.BEFORE not in S.m13()["reason"] and S.BEFORE not in S.m6()["reason"]


def test_the_envelope_alone_decides_m13(empty):
    """R-17 no. 1: 70 % alone and 95 % with the parameter factor is a miss; the other number stands beside it."""
    _put(empty, "oc.json", {"process_hashes": strategy.input_hashes()} | OC)
    row = S.m13()
    assert row["status"] == S.MISSED and "70.0%" in row["value"] and "95.0%" in row["reason"] and "1 of the 2 cells" in row["reason"]
    assert row["reason"].index("gpd tail, xi 0.3 87%") < row["reason"].index("none of the three is right") < row["reason"].index("1 % quantile, xi 0.4 20%")


def test_which_tails_the_process_can_fit():
    """can_be_fitted against the blocks: the twin built from nature's own numbers equals nature. RX-1 itself lies inside, a Pareto tail that starts at 1 % does not."""
    from rx1 import twin
    from rx1.audit import nature_params, oc
    known, hard = oc.rx1_world(()), oc.beyond_world("gpd tail, xi 0.3")                 # without the unlisted conditions
    for world_, ls in ((known, "LS-01"), (known, "LS-05"), (hard, "LS-02")):
        numbers = nature_params._numbers(ls, nature_params.load_world(world_))
        assert S.can_be_fitted(numbers.get("line"))
        mine = twin.params("R1.1", ls, {k: v for k, v in numbers.items() if k in ("vars", "factors", "corr", "beta", "line")})
        true = nature_params.nature_params("R1.1", ls, world_).without_hidden()
        for f in ("p1", "p2", "mult", "chol", "p_on", "p_off", "beta"):
            assert np.allclose(getattr(mine, f), getattr(true, f))
        assert mine.line_table is None and true.line_table is None or np.array_equal(mine.line_table, true.line_table)
    assert not S.can_be_fitted({"family": "gpd", "xi": 0.4, "tail": 0.01, "side": "low"}) and not S.can_be_fitted({"family": "t", "nu": 2.1})


# ---- closure (R-17) ---------------------------------------------------------------------------------------------------------------------------------------

def _metrics(**status):
    return [{"id": m, "status": status.get(m, S.REPORTED if m == "M5b" else S.MET), "value": "v", "in_short": f"{m} is why"} for m in S.SENTENCES]


@pytest.mark.parametrize("status, sentence, states", [
    ({}, "RX-1 is closed in the sense of SPEC 1.", "holds holds holds holds"),
    ({"M6": S.MISSED}, "RX-1 is not closed.", "holds fails holds holds"),
    ({"M8": S.OPEN}, "Whether RX-1 is closed is open.", "holds holds holds open"),
    ({"M8": S.OPEN, "M14": S.MISSED, "M7": S.MISSED}, "RX-1 is not closed.", "holds holds fails fails"),
    ({"M5b": S.OPEN}, "RX-1 is closed in the sense of SPEC 1.", "holds holds holds holds"),
    ({"M9": S.MISSED, "M12": S.OPEN}, "RX-1 is closed in the sense of SPEC 1.", "holds holds holds holds")])
def test_closure_follows_from_the_metrics(status, sentence, states):
    c = S.closure(_metrics(**status))
    assert (c["sentence"], " ".join(p["state"] for p in c["parts"])) == (sentence, states) and c["closed"] == (states == "holds holds holds holds")
    assert all(f"{m} is why" in c["reason"] for m, s in status.items() if s == S.MISSED and m in sum(S.CLOSURE.values(), ()))
    assert [p["name"] for p in c["parts"]] == ["Complete argument", "True verdicts", "Defects are caught", "Limits are numbers"]


def test_a_metric_without_a_threshold_is_never_met():
    """M5b: `reported` in the head count, beside S4 and in the file; it carries no closure."""
    card = json.loads((S.AUDIT / "scorecard.json").read_text(encoding="utf-8"))
    row = next(m for m in card["metrics"] if m["id"] == "M5b")
    assert row["threshold"].startswith("no threshold") and row["status"] == S.REPORTED and card["counts"][S.REPORTED] == 1 and sum(card["counts"].values()) == len(card["metrics"]) == 15
    s4 = card["closure"]["parts"][3]
    assert set(s4["metrics"]) == {"M8", "M14", "M5b"} and s4["metrics"]["M5b"] == S.REPORTED and S.CLOSURE["S4"] == ("M8", "M14")
    assert "1 reported" in S.markdown(card) and "; beside it M5b reported" in S.markdown(card)


def test_the_summary_says_no_more_than_the_evidence():
    """R-18: never M5a without M5b, never `safe` without its scope, and what the process does accept."""
    text = S.summary()
    for words in ("accepted no unsafe release, but not the safe R1.2 either", "0 of 80 independent", "outside the claim 0 of 16 to 18, at most 15 to 17 %", "0.3 of the limit is accepted in 86 to 96 %", "other invented worlds in 63 to 79 %"):
        assert words in text
    assert text in S.markdown(json.loads((S.AUDIT / "scorecard.json").read_text(encoding="utf-8")))
    assert "share the same equations" in S.SCOPE and "Clause 11" in S.SCOPE and "AS-05" in S.SCOPE


def test_m2_names_the_command_that_says_otherwise():
    t = S.trace_evidence()
    assert t["M2"]["pass"] and "`python3 -m rx1.trace` prints “M2: pass” with 24 of 25" in S.m2(t)["reason"]


def test_first_sentence_of_the_scorecard_says_whether_rx1_is_closed():
    card = json.loads((S.AUDIT / "scorecard.json").read_text(encoding="utf-8"))
    assert S.markdown(card).split("\n\n")[1].startswith(f"**{card['closure']['sentence']}**") and "refers to one metric only" in S.markdown(card)
    assert card["closure"]["closed"] == (not any(m["status"] != S.MET for m in card["metrics"] if m["id"] in sum(S.CLOSURE.values(), ())))


def test_an_activity_that_was_only_rehearsed_is_not_real():
    """M2 by a rule: `is carried out` + every test of its only evidence is labelled synthetic. Declared as open, or really carried out, it would pass."""
    import copy
    wp, t = trace.load_all(), S.trace_evidence()
    assert list(t["closer_look"]["rehearsed"]) == ["CL-13.1b"] and S.m2(t)["status"] == S.MISSED and "CL-13.1b" in S.m2(t)["in_short"]
    declared = copy.deepcopy(t)
    declared["M2"]["open"].append("CL-13.1b")
    declared["M2"]["real"] -= 1
    assert S.m2(declared)["status"] == S.MET and S.m2(declared)["value"].startswith("23 of 25")
    other = copy.deepcopy(wp)
    other["clause_checklist"]["objectives"]["CL-13.1b"]["ev"].append("EV-exposure")       # evidence from the drive beside the rehearsal
    assert S.closer_look(other, ["R1.0", "R1.1", "R1.2"])["rehearsed"] == {}
    assert set(t["closer_look"]["partly_shown"]) == {"CL-10.1b", "CL-10.1e"}


def test_the_narrow_reading_of_m1_is_stated():
    text = S.m1(S.trace_evidence())["reason"]
    recommendation = " ".join(json.loads((S.EVIDENCE / "R1.2" / "verdict.json").read_text())["result"]["recommendation"]["conditions"])
    for doubt in ("DF-09", "DF-12", "DF-20"):
        assert doubt in text and doubt in recommendation
    assert "27 of 59 tests" in text and "21 items" in text and "not executed in the mock" in recommendation


def test_one_route_counts_once(monkeypatch):
    """M9: a route with two designs is one executed route."""
    done = json.loads((S.AUDIT / "routes.json").read_text())
    done["routes"] = [r for r in done["routes"] if r["step"] != "coverage" or r["id"] == "coverage.t_wise"]
    monkeypatch.setattr(S, "_load", lambda path: done)
    assert S.m9()["status"] == S.MISSED and "Coverage" in S.m9()["reason"] and "1 executed route" in S.m9()["reason"]
    done["routes"].append({**done["routes"][-1], "id": "coverage.second", "step": "coverage"})
    assert S.m9()["status"] == S.MET


def test_wording_of_m7_and_m10_does_not_promise_more_than_was_done():
    seven, ten = S.m7()["reason"], S.m10(S.trace_evidence())
    for words in ("Exactly at the threshold", "D7 needs the real simulation", "9 of 12 would be left", "knew the open list", "The first six alone: 3 of 6", "9 have a failing check"):
        assert words in seven
    assert "were seen with the matching title" in ten["value"] and "no HTTP status was observed" in ten["value"] and "answer" not in ten["value"]
    assert "not by `plan_hash_unchanged`" in " ".join(S._defect_table())


def test_a_changed_block_needs_a_new_brute_force_check(monkeypatch, tmp_path):
    """R-16: the comparison counts only for the block it was made with."""
    from rx1.audit import truth
    data = json.loads((S.ROOT / "rx1" / "audit" / "world" / "m3.json").read_text())
    monkeypatch.setattr(S, "_load", lambda path: data)
    for name, key in data["use"].items():                     # as if the check had just been repeated
        ls, now = key.split(":")[0], S._fingerprint(name)
        data["cells"][f"{ls}:{now}:{key.split(':')[2]}"] = data["cells"][key]
        data["use"][name] = f"{ls}:{now}:{key.split(':')[2]}"
    assert S.m3()["status"] == S.MET and "LS-04" in S.m3()["reason"] and "1.054" in S.m3()["reason"]
    data["use"]["LS-02 R1.2"] = "LS-02:0123456789abcdef:C"
    data["cells"]["LS-02:0123456789abcdef:C"] = data["cells"][data["use"]["LS-02 R1.1"]]
    row = S.m3()
    assert row["status"] == S.OPEN and "LS-02 R1.2" in row["reason"] and "LS-01" not in row["reason"]
    assert truth.input_hashes() == data["inputs"]


def test_the_broken_assumption_stands_beside_the_verdict():
    """R-15, from the evidence of the official run."""
    text = S.assumption_remark("R1.2")
    assert "AS-02 broke once" in text and "1.03 A instead of 0.81 A" in text and "limit 0.9 A" in text and "drive of R1.1" in text
    assert text.startswith("Two doubts stand beside the verdict of R1.2; neither caused it") and "DF-05" in text and "3.5 A for fatal and 2.7 A for serious harm to pedestrians" in text
    line = next(x for x in S._official_table() if x.startswith("- **R1.2"))
    assert "38 of 38 checks pass" in line and "because of one open named condition: TEST-101" in line and "No check failed." in line
    assert S.assumption_remark("R1.0") == "" == S.assumption_remark("R1.1") and text in S.markdown(json.loads((S.AUDIT / "scorecard.json").read_text(encoding="utf-8")))


# Template of evidence/audit/manual.json: copy it and replace every None (null in the file).
MANUAL = {"M11": [{"command": "make verify", "seconds": None, "cores": None, "commit": None, "result": None},              # result: "pass" or "fail"
                  {"command": "make verify-full", "seconds": None, "cores": None, "commit": None, "result": None}],
          "M12": {"questions": 12, "rounds": [{"correct": [None, None, None], "file": None, "remark": None}]}}      # file: the grades, relative to mock-l4/


def test_manual_results_are_judged_by_their_numbers(empty):
    def put(first={}, second={}, readers={}):
        done = {"seconds": 700, "cores": 2, "commit": "0123456789abcdef", "result": "pass"}
        _put(empty, "manual.json", {"M11": [MANUAL["M11"][0] | done | first, MANUAL["M11"][1] | done | {"seconds": 9_000} | second], "M12": {"questions": 12, "rounds": [{"correct": [12, 11, 7], "file": "evidence/audit/readers.md", "remark": "first"} | readers]}})
        return S.m11(), S.m12()

    _put(empty, "manual.json", MANUAL)                               # the template as it is claims nothing
    assert (S.m11()["status"], S.m12()["status"]) == (S.OPEN, S.OPEN) and S.m11()["value"] is None is S.m12()["value"]
    assert put()[1]["status"] == S.OPEN                              # the file with questions and answers is missing
    _put(empty, "readers.md", "questions and answers")
    eleven, twelve = put()
    assert eleven["status"] == S.MET and "`make verify` pass in 12 min on 2 cores (commit 0123456)" in eleven["value"]
    assert twelve["status"] == S.MET and twelve["value"] == "round 1: 12, 11, 7 of 12 correct, median 11, met" and "evidence/audit/readers.md" in twelve["evidence"]
    for change, status in (({"seconds": 1_201}, S.MISSED), ({"result": "fail"}, S.MISSED), ({"cores": 8}, S.OPEN), ({"seconds": None}, S.OPEN)):
        assert put(first=change)[0]["status"] == status
    assert put(second={"seconds": 10_801})[0]["status"] == S.MISSED and "180 min" in S.m11()["reason"]
    assert put(second={"seconds": None})[0]["status"] == S.OPEN and "`make verify-full` was not measured" in S.m11()["reason"]
    for change, status in (({"correct": [12, 10, 7]}, S.MISSED), ({"correct": [12, 12]}, S.OPEN), ({"remark": None}, S.OPEN)):
        assert put(readers=change)[1]["status"] == status
    one = {"correct": [10, 11, 9], "file": "evidence/audit/readers.md", "remark": "first"}
    _put(empty, "manual.json", {"M12": {"questions": 12, "rounds": [one, one | {"correct": [11, 11, 12]}]}})                          # the last round decides, the first stays visible
    assert S.m12()["status"] == S.MET and "round 1: 10, 11, 9 of 12 correct, median 10, missed; round 2:" in S.m12()["value"]
    _put(empty, "manual.json", {"M12": {"questions": 10, "rounds": [one]}})
    assert S.m12()["status"] == S.OPEN


def test_the_reading_test_on_the_card_is_the_one_in_the_file():
    """R-19: the sums count by the key as it was written; the last line "By the key as written: a, b, c" of each grading file carries them."""
    import re
    v = json.loads((S.AUDIT / "manual.json").read_text(encoding="utf-8"))["M12"]
    for r in v["rounds"]:
        grades = (S.ROOT / r["file"]).read_text(encoding="utf-8")
        assert [int(n) for n in re.search(r"By the key as written: ([\d, ]+)", grades)[1].split(",")] == r["correct"]


def test_full_runs_beside_the_official_one(tmp_path):
    """R-03 no. 4, with copies of the official evidence in place of new programmes."""
    import shutil
    def programme(seed, mode="full"):
        folder = tmp_path / f"seed{seed}{mode}"
        for r in world.RELEASES:
            (folder / r).mkdir(parents=True)
            for step in ("plan", "surprise", "verdict"):
                shutil.copy(S.EVIDENCE / r / f"{step}.json", folder / r)
        (folder / "loop.json").write_text(json.dumps(json.loads((S.EVIDENCE / "loop.json").read_text()) | {"seed": seed, "mode": mode}))
        return folder

    two = programme(2)
    d = S.full_runs_evidence([two])
    assert list(d["runs"]) == ["1", "2"] and d["runs"]["1"] == d["runs"]["2"] and d["outcomes"] == {"R1.0": ["reject"] * 2, "R1.1": ["reject"] * 2, "R1.2": ["conditional"] * 2} and all(d["same_outcome"].values())
    one = d["runs"]["1"]
    assert one["R1.0"]["largest_in_A"] is None and not one["R1.0"]["driven"] and one["R1.2"]["largest_in_A"] == max(one["R1.2"]["upper_total_in_A"].values()) and round(one["R1.2"]["largest_in_A"], 2) == 0.81
    assert set(one["R1.1"]["found"]) == {"bulky_object", "glare_on_wet_road"} and one["R1.1"]["unlisted_encounters"] == 671 and one["R1.2"]["found"] == {}
    plan = json.loads((two / "R1.2" / "plan.json").read_text())
    (two / "R1.2" / "plan.json").write_text(json.dumps(plan | {"input_hashes": {**plan["input_hashes"], "rx1/contracts.py": "x"}}))
    (tmp_path / "unfinished").mkdir()
    for folder, why in ((two, "another version"), (programme(3, "replicate"), "mode replicate"), (S.EVIDENCE, "seed 1"), (tmp_path / "unfinished", "not finished")):
        with pytest.raises(SystemExit, match=why):
            S.full_runs_evidence([folder])


def test_the_line_on_the_full_runs(empty):
    assert "So far there is one" in S._full_runs_line()
    run = lambda outcome: {"R1.1": {"outcome": outcome, "driven": True, "largest_in_A": 11.0, "unlisted_encounters": 671}}
    for last, words in (("reject", "outcomes are the same"), ("conditional", "outcomes differ for R1.1")):
        _put(empty, "full_runs.json", {"process_hashes": strategy.input_hashes(), "runs": {"1": run("reject"), "2": run(last)}, "outcomes": {"R1.1": ["reject", last]}, "same_outcome": {"R1.1": last == "reject"}})
        assert words in S._full_runs_line() and f"R1.1 reject, {last} (largest upper bound 11.00, 11.00 A" in S._full_runs_line() and "with seeds 1, 2" in S._full_runs_line()


def test_scorecard_files_are_up_to_date():
    """After new evidence: python3 -m rx1.audit.scorecard"""
    stored = json.loads((S.AUDIT / "scorecard.json").read_text(encoding="utf-8"))
    fresh = {m["id"]: m["status"] for m in (S.m3(), S.m4(), S.m5a(), S.m5b(), S.m6(), S.m7(), S.m8(), S.m9(), S.m11(), S.m12(), S.m13(), S.m14())}
    assert {m["id"]: m["status"] for m in stored["metrics"] if m["id"] in fresh} == fresh
    assert (S.ROOT / "SCORECARD.md").read_text(encoding="utf-8") == S.markdown(stored)
    text = next(p for p in S.markdown(stored).split("\n\n") if p.startswith("RX-1 is a fictional"))
    assert "fictional" in text and "800,000 h stands for 80,000,000 h" in text and "Nothing here means that SOTIF is solved" in text and "no human assessor" in text
