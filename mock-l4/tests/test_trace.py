"""Work products and trace (metrics M1 and M2). Values asserted here are copied from SPEC sections 4 and 5."""
import copy
import itertools
import json
import math
import subprocess
import sys

import pytest

from rx1 import trace
from rx1.audit.hidden_words import HIDDEN_WORDS
from rx1.contracts import EVIDENCE_STEPS, GROUPS, NVAR, Injury, Kernel
from rx1.stats.bounds import clopper_pearson_lower

FILES = {
    "s1_specification", "s2_hazards", "s2_scenarios", "s3_triggers", "s4_measures", "s4_requirements",
    "s5_strategy", "s6_tests", "s8_argument", "s9_operation", "checklist", "interfaces",
}
SPEC_HE = {  # HE: (HB, harm group, LS), SPEC section 4
    "HE-1.1": ("HB-1", "pedestrian", {"LS-01", "LS-02"}),
    "HE-1.2": ("HB-1", "two_wheeler", {"LS-03"}),
    "HE-1.3": ("HB-1", "occupant", {"LS-04"}),
    "HE-2.1": ("HB-2", "occupant", {"LS-05"}),
    "HE-2.2": ("HB-2", "two_wheeler", {"LS-06"}),
    "HE-3.1": ("HB-3", "pedestrian", {"LS-07"}),
    "HE-4.1": ("HB-4", "occupant", {"LS-08"}),
    "HE-5.1": ("HB-5", "occupant", {"LS-09"}),
    "HE-7.1": ("HB-7", "occupant", {"LS-10"}),
}
SPEC_LS = {  # LS: (kernel, mode), SPEC section 4
    "LS-01": (1, "encounter"), "LS-02": (1, "encounter"), "LS-03": (1, "encounter"), "LS-04": (1, "encounter"),
    "LS-05": (2, "hb_event"), "LS-06": (2, "hb_event"), "LS-07": (5, "hb_event"), "LS-08": (4, "hb_event"),
    "LS-09": (3, "encounter"), "LS-10": (3, "hb_event"),
}
SPEC_A = {"AC-ped-serious": 1.6e-6, "AC-two-serious": 1.6e-6, "AC-occ-serious": 0.8e-6,
          "AC-ped-fatal": 1.2e-7, "AC-two-fatal": 1.1e-7, "AC-occ-fatal": 0.7e-7}
SPEC_HB_THRESHOLD = {"HB-1": {"t": 2.0}, "HB-2": {"a": 4.0}, "HB-3": {"a": 1.0}, "HB-4": {"y": 0.5},
                     "HB-5": {"gap": 1.0, "a_req": 5.0}, "HB-6": {}, "HB-7": {}}
# Variables that may start at zero or below: arrival time, speed of the vehicle ahead, presence score.
MAY_BE_ZERO = {1: {2}, 2: {5}, 3: {2, 5}, 4: {5}, 5: {5}}
UNUSED = {1: set(), 2: {4, 7}, 3: {4}, 4: {6, 7}, 5: {3, 4, 6}}
CHAIN = ("HB", "HE", "AC", "LS", "TC", "TEST", "EV", "CLAIM")


@pytest.fixture(scope="module")
def wp():
    return trace.load_all()


@pytest.fixture()
def broken(wp):
    return copy.deepcopy(wp)


# ---- files, schema, labels, forbidden terms ---------------------------------------------------------------

def test_all_files_load_and_are_valid(wp):
    assert set(wp) == FILES
    assert trace.validate(wp) == []
    assert trace.validate(wp, words=HIDDEN_WORDS) == []      # the process does not know the hidden conditions (SPEC 5)


def test_word_list_of_the_audit_is_optional_and_not_imported(broken):
    source = (trace.WP_DIR.parent / "rx1" / "trace.py").read_text(encoding="utf-8")
    assert "audit" not in "".join(line for line in source.splitlines() if "import" in line)
    broken["s3_triggers"]["triggering_conditions"]["TC-01"]["name"] = "Low sun"
    assert trace.validate(broken) == []                       # allowed after a find
    assert any("TC-01" in p and "forbidden" in p for p in trace.validate(broken, words=HIDDEN_WORDS))


def test_condition_from_the_field_can_be_recorded(broken):
    broken["s3_triggers"]["triggering_conditions"]["TC-01"]["route"] = "field"
    assert trace.validate(broken) == []


def test_duplicate_keys_are_rejected(tmp_path):
    (tmp_path / "x.yaml").write_text("a: 1\na: 2\n", encoding="utf-8")
    with pytest.raises(Exception, match="duplicate key"):
        trace.load_all(tmp_path)


def test_bad_id_is_found(broken):
    sec = broken["s3_triggers"]["triggering_conditions"]
    sec["TC-1"] = sec.pop("TC-01")
    assert any("TC-1" in p and "pattern" in p for p in trace.validate(broken))


def test_missing_field_is_found(broken):
    del broken["s4_requirements"]["requirements"]["REQ-001"]["test"]
    assert any("REQ-001" in p and "test" in p for p in trace.validate(broken))


def test_unlabelled_number_is_found_as_value_and_in_text(broken):
    del broken["s2_hazards"]["acceptance_criteria"]["AC-ped-serious"]["label"]
    broken["s8_argument"]["claims"]["C-1.1"]["text"] += " Seen within 30 m."     # a claim without a label
    problems = trace.validate(broken)
    assert any("AC-ped-serious" in p and "label" in p for p in problems)
    assert any("C-1.1" in p and "30 m" in p for p in problems)


def test_number_written_as_text_is_found(broken):
    broken["s2_scenarios"]["scenarios"]["LS-01"]["e_k"]["value"] = "1e-2"
    assert any("LS-01" in p and "1e-2" in p for p in trace.validate(broken))


def test_forbidden_term_is_found(broken):
    broken["s3_triggers"]["triggering_conditions"]["TC-01"]["name"] = "TODO"
    assert any("TC-01" in p and "forbidden" in p for p in trace.validate(broken))


def test_reserved_factors_say_nothing_else(wp):
    for ls in wp["s2_scenarios"]["scenarios"].values():
        assert set(ls["factors"]) == set(range(8))
        assert all(ls["factors"][i] == {"name": "reserved"} for i in (5, 6, 7))
        assert all(ls["factors"][i]["name"] != "reserved" for i in range(5))


# ---- agreement with the SPEC ------------------------------------------------------------------------------

def test_hb_and_he_equal_the_spec(wp):
    h = wp["s2_hazards"]
    assert {k: v["threshold"] for k, v in h["hazardous_behaviours"].items()} == SPEC_HB_THRESHOLD
    active = {k: v for k, v in h["hazardous_events"].items() if v["status"] == "active"}
    ls = wp["s2_scenarios"]["scenarios"]
    assert {k: (v["hb"], v["harm_group"], {i for i, s in ls.items() if s["he"] == k}) for k, v in active.items()} == SPEC_HE
    others = [v for v in h["hazardous_events"].values() if v["status"] != "active"]
    assert others and all(v["status"] in (trace.STIPULATED, "outside the claim") and v["reason"] for v in others)


def test_stipulated_events_have_a_row_in_the_encounter_rule(wp):
    """An event that is possible in reality may not vanish: the rule names it where its encounters land (CR-02)."""
    text = " ".join(r.get("reason", "") for r in wp["s2_scenarios"]["encounter_rule"]["table"])
    he = wp["s2_hazards"]["hazardous_events"]
    named = {k for k in he if k in text}
    assert named == {k for k, v in he.items() if v["status"] != "active"} - {"HE-7.2"}     # HE-7.2 harms nobody by contact


def test_acceptance_criteria_equal_the_spec(wp):
    ac = wp["s2_hazards"]["acceptance_criteria"]
    assert {k: v["limit"] for k, v in ac.items()} == SPEC_A
    he = wp["s2_hazards"]["hazardous_events"]
    for k, v in ac.items():
        assert set(v["he"]) == {i for i, e in he.items() if e["status"] == "active" and e["harm_group"] == v["harm_group"]}, k


def test_scenarios_equal_the_spec(wp):
    ls = wp["s2_scenarios"]["scenarios"]
    assert {k: (v["kernel"], v["mode"]) for k, v in ls.items()} == SPEC_LS
    for k, v in ls.items():
        he = wp["s2_hazards"]["hazardous_events"][v["he"]]
        assert Kernel(v["kernel"]) and v["injury"] in Injury.__members__ and v["harm_group"] in GROUPS
        assert (v["hb"], v["harm_group"]) == (he["hb"], he["harm_group"]), k
        assert (v["L_e"], v.get("L_p", 0.0)) == ((4.8, 4.5) if k == "LS-04" else (0.0, 0.0)), k
    assert {k: ls[k]["lam_plan"]["value"] for k in ("LS-01", "LS-02", "LS-03", "LS-04", "LS-09")} == {
        "LS-01": 1.0, "LS-02": 0.8, "LS-03": 0.3, "LS-04": 2.0, "LS-09": 4.0}
    assert ls["LS-05"]["lam_plan"]["value"] == ls["LS-06"]["lam_plan"]["value"]      # one HB-2 rate, bounded once


def test_variable_ranges_are_physical(wp):
    for k, v in wp["s2_scenarios"]["scenarios"].items():
        assert set(v["variables"]) == set(range(NVAR)), k
        for i, x in v["variables"].items():
            if i in UNUSED[v["kernel"]] or (i == 8 and v["harm_group"] == "occupant"):   # occupant curves have no age term
                assert (x["used"], x["lo"], x["hi"]) == (False, 1.0, 1.0), (k, i)
            else:
                assert x["used"] and x["lo"] < x["hi"], (k, i)
                assert x["lo"] > 0 or i in MAY_BE_ZERO[v["kernel"]], (k, i)
                assert x["unit"] and x["meaning"], (k, i)
    ls = {k: v["variables"] for k, v in wp["s2_scenarios"]["scenarios"].items()}
    assert ls["LS-08"][1]["lo"] > 0.5 and ls["LS-05"][2]["lo"] >= 4.0                        # HB-4 and HB-2 thresholds
    assert ls["LS-01"][5]["lo"] == ls["LS-02"][5]["hi"] == wp["s2_scenarios"]["encounter_rule"]["view_limit"]["value"]


def test_no_speed_policy_on_the_human_driver(wp):
    """LS-10: variable 0 is the speed of the approaching human driver (SPEC 4)."""
    assert wp["s2_scenarios"]["scenarios"]["LS-10"]["speed_policy"] is False
    for m in wp["s4_measures"]["measures"].values():
        assert "LS-10" not in {a["ls"] for a in m.get("acts_on", [])}


def test_factor_parents_and_effects_resolve(wp):
    for k, v in wp["s2_scenarios"]["scenarios"].items():
        for i in range(5):
            f = v["factors"][i]
            assert f["parent"] is None or 0 <= f["parent"] < i, (k, i)
            assert f["affects"] and all(v["variables"][j]["used"] and d in ("up", "down") for j, d in f["affects"].items()), (k, i)


def test_derived_numbers_are_recomputed(wp):
    lam10 = wp["s2_scenarios"]["scenarios"]["LS-10"]["lam_plan"]
    assert lam10["value"] == pytest.approx(lam10["hb_rate"] * lam10["vehicles_per_standstill"])
    budget = wp["s1_specification"]["technical_supervision"]["latency_budget_s"]
    assert budget["sum"] == sum(budget["parts"].values()) < budget["limit"]
    assert budget["limit"] == wp["s2_hazards"]["hazardous_behaviours"]["HB-7"]["service_target"]["t_standstill"] == 60
    ac, frame = wp["s2_hazards"]["acceptance_criteria"], wp["s2_hazards"]["criteria_frame"]
    for tier in ("serious", "fatal"):
        total = sum(v["limit"] for v in ac.values() if v["tier"] == tier)
        assert frame["sums"][tier] == pytest.approx(total)
        assert frame["at_real_scale"][tier] == pytest.approx(total / 100)
    for row in wp["s1_specification"]["performance_targets"]["needed_detection_distance"]:
        v = {50: 13.9, 30: 8.33}[row["speed_kmh"]]
        assert (row["dry_m"], row["wet_m"]) == pytest.approx((v * 0.5 + v * v / 10.0, v * 0.5 + v * v / 7.0), abs=0.1)


# ---- encounter rule -----------------------------------------------------------------------------------------

def test_encounter_rule_is_mece(wp):
    rule = wp["s2_scenarios"]["encounter_rule"]
    combos = [dict(zip(rule["attributes"], c)) for c in itertools.product(*rule["attributes"].values())]
    assert len(combos) > 100
    for c in combos:
        assert len(trace.assign(rule, c)) == 1, c
    assert trace.mece(wp) == ([], [])
    assert {r["result"] for r in rule["table"]} == set(SPEC_LS) | {"absent"}


def test_gap_and_overlap_in_the_rule_are_found(broken):
    table = broken["s2_scenarios"]["encounter_rule"]["table"]
    row = next(r for r in table if r["result"] == "LS-02")
    table.append(dict(row, result="LS-01"))
    assert trace.mece(broken)[1]
    table[:] = [r for r in table if r["result"] not in ("LS-01", "LS-02")]
    gaps, overlaps = trace.mece(broken)
    assert gaps and not overlaps
    assert any("encounter rule" in p for p in trace.validate(broken))


# ---- triggering conditions ----------------------------------------------------------------------------------

def test_triggering_conditions(wp):
    ls = wp["s2_scenarios"]["scenarios"]
    tc = wp["s3_triggers"]["triggering_conditions"]
    assert len(tc) >= 14
    reaction = {1: {6, 9}, 2: {2, 3}, 3: {6, 9}, 4: {2, 3, 9}, 5: {1, 9}}     # what RX-1 does, by kernel (MA-11)
    for k, t in tc.items():
        s, reg = ls[t["ls"]], t["region"]
        assert t["hb"][0] == s["hb"], k
        assert all(0 <= i <= 4 and v in (0, 1) for i, v in reg["factors"].items()), k
        assert reg["variables"] and not set(reg["variables"]) & reaction[s["kernel"]], k
    assert {t["ls"] for t in tc.values()} == set(ls)
    assert sum(t["route"] == "misuse" for t in tc.values()) >= 2
    assert sum(bool(t.get("odd_exit")) for t in tc.values()) >= 2
    assert {t["route"] for t in tc.values()} == {"inductive", "deductive", "search", "misuse"}


def test_region_outside_the_scenario_and_wrong_share_are_found(broken):
    broken["s3_triggers"]["triggering_conditions"]["TC-04"]["region"]["variables"][5] = [4.0, 8.0]
    broken["s2_scenarios"]["budget_shares"]["LS-02"]["share"] = 0.5
    problems = trace.validate(broken)
    assert any("TC-04" in p and "not inside" in p for p in problems)
    assert any("budget share of LS-02" in p for p in problems)


def test_causal_graph_is_acyclic(wp):
    g = wp["s3_triggers"]["causal_graph"]
    nodes, edges = set(g["nodes"]), [tuple(e) for e in g["edges"]]
    assert all(a in nodes and b in nodes for a, b in edges)
    left = set(nodes)
    while left:
        roots = {n for n in left if not any(b == n and a in left for a, b in edges)}
        assert roots, "cycle"
        left -= roots


def test_insufficiencies_and_element_limitations_name_each_other(wp):
    el = wp["s1_specification"]["architecture"]
    for k, f in wp["s3_triggers"]["functional_insufficiencies"].items():
        assert all(k in el[e]["known_limitation"] for e in f["element"].split()), k


# ---- hazards: two methods, misuse ---------------------------------------------------------------------------

def test_method_comparison_covers_every_finding_once(wp):
    h = wp["s2_hazards"]
    assert len(h["stpa"]["unsafe_control_actions"]) >= 12 and len(h["misuse"]) >= 5
    seen = []
    for c in h["comparison"]["findings"]:
        hz, uca = c.get("hazop", []), c.get("stpa", [])
        assert c["found_by"] == ("both" if hz and uca else "only HAZOP" if hz else "only STPA")
        seen += hz + uca
    expected = [k for k, r in h["hazop"].items() if r["hb"] != "none"] + list(h["stpa"]["unsafe_control_actions"])
    assert sorted(seen) == sorted(expected)
    assert {c["found_by"] for c in h["comparison"]["findings"]} == {"both", "only HAZOP", "only STPA"}


# ---- requirements, strategy, evidence -----------------------------------------------------------------------

def test_requirements_have_the_agreed_form(wp):
    req = wp["s4_requirements"]["requirements"]
    assert len(req) >= 20
    for k, r in req.items():
        assert trace.REQ_FORM.fullmatch(r["text"]), k


def test_surprise_test_measures_power_per_scenario(wp):
    """R-09: 200 seeds per kind in every encounter scenario; nothing is pooled; the required shares are recomputed."""
    s = wp["s5_strategy"]["surprise_test"]
    ls = wp["s2_scenarios"]["scenarios"]
    encounter = {k: v["harm_group"] for k, v in ls.items() if v["mode"] == "encounter"}
    seeds = s["seeds"]
    assert seeds["number"] == seeds["per_kind_and_scenario"] * len(seeds["kinds"]) * len(encounter)
    assert all(k in s["scope"] for k in encounter)
    bounds = wp["s5_strategy"]["error_spending"]["bounds_per_criterion"]
    ac = wp["s2_hazards"]["acceptance_criteria"]
    cap = {("serious", "occupant"): 5e-3, ("fatal", "occupant"): 5e-4}
    for g, share in (("two_wheeler", 0.86), ("pedestrian", 0.84), ("occupant", 0.79)):
        need = max(math.log(bounds[g] / 0.01) / 8e5 * cap.get((a["tier"], g), {"serious": 1e-2, "fatal": 1e-3}[a["tier"]]) / (0.1 * a["limit"])
                   for a in ac.values() if a["harm_group"] == g)
        cells = len(seeds["kinds"]) * sum(x == g for x in encounter.values())
        n = seeds["per_kind_and_scenario"]
        assert clopper_pearson_lower(round(share * n), n, 1 - 0.01 / bounds[g] / cells) >= need, g
        assert str(share) in wp["s5_strategy"]["validation_targets"]["VT-17"]["rule"]


def test_children_are_not_hurt_less_and_ice_is_in_range(wp):
    ls = wp["s2_scenarios"]["scenarios"]
    for k, v in ls.items():
        child = [f for f in v["factors"].values() if f["name"] == "child"]
        assert all(8 not in f["affects"] for f in child), k                                   # N-04
        if v["kernel"] in (1, 3, 5):
            assert v["variables"][7]["lo"] == 1.0, k                                          # MA-09


def test_open_items_say_what_they_count_for(wp):
    items = wp["s8_argument"]["open_items"]
    assert {v["counts_for"] for v in items.values()} == {"risk outcome", "release recommendation"}
    assert set(wp["s8_argument"]["outcomes"]) >= {"risk_outcome", "release_recommendation"}


def test_evidence_items_match_the_contract(wp):
    ev = wp["s5_strategy"]["evidence"]
    assert [v["step"] for v in ev.values()] == list(EVIDENCE_STEPS)
    assert list(ev) == [f"EV-{s}" for s in EVIDENCE_STEPS]


def test_error_spending_counts(wp):
    """Bounds per criterion = rates + q bounds + parameter regions + unlisted rate + review power."""
    e = wp["s5_strategy"]["error_spending"]
    assert e["per_attempt"] == {1: 0.01, 2: 0.02, 3: 0.02}
    ls = wp["s2_scenarios"]["scenarios"]
    n = {g: 3 * sum(v["harm_group"] == g for v in ls.values()) + 2 for g in GROUPS}
    assert e["bounds_per_criterion"] == n


# ---- trace ----------------------------------------------------------------------------------------------------

def _reach(g, start, forward=True, chain=CHAIN):
    """Ids reached from `start` when the walk follows the chain of types one step at a time."""
    level = {start}
    order = chain if forward else chain[::-1]
    for a, b in zip(order, order[1:]):
        step = {(s, d) if forward else (d, s) for s, d in g["edges"]}
        level = {d for s, d in step if s in level and g["nodes"][s]["type"] == a and g["nodes"][d]["type"] == b}
    return level


def test_chain_closes_forward_and_backward(wp):
    g = trace.graph(wp)
    for hb, v in wp["s2_hazards"]["hazardous_behaviours"].items():
        if v["status"] == "active":
            assert _reach(g, hb), hb
    assert wp["s2_hazards"]["hazardous_behaviours"]["HB-6"]["status"] == "interface"
    for claim in _reach(g, "HB-1"):
        assert {"HB-1", "HB-5"} <= _reach(g, claim, forward=False)
    # the chain through the validation targets (M1: ... LS -> target -> evidence -> claim)
    for ls in SPEC_LS:
        assert _reach(g, ls, chain=("LS", "VT", "EV", "CLAIM")), ls


def test_every_rule_names_a_kind_that_exists():
    """A rule for a kind that no file defines would never fire, for example after a renaming."""
    kinds = {kind for _, _, kind, _ in trace.SCHEMA}
    used = {k for k, _ in trace.ALLOWED} | set(trace.NEEDS) | {n for rules in trace.NEEDS.values() for _, ns in rules for n in ns}
    assert used <= kinds, sorted(used - kinds)
    assert {(f, s) for f, s, _, _ in trace.LINKS} <= {(f, s) for f, s, _, _ in trace.SCHEMA}


def test_no_orphans(wp):
    assert trace.orphans(trace.graph(wp)) == []


def test_finding_that_leads_nowhere_is_found(broken):
    h = broken["s2_hazards"]
    h["hazop"]["HZ-12"]["leads_to"], h["stpa"]["unsafe_control_actions"]["UCA-15"]["leads_to"] = [], []
    lost = [o[0] for o in trace.orphans(trace.graph(broken))]
    assert lost == ["HZ-12", "UCA-15"]


def test_planted_orphan_is_found(broken):
    """D1: a hazardous event that feeds no criterion."""
    for ac in broken["s2_hazards"]["acceptance_criteria"].values():
        ac["he"] = [h for h in ac["he"] if h != "HE-5.1"]
    assert any(o[0] == "HE-5.1" and "AC" in o[1] for o in trace.orphans(trace.graph(broken)))
    assert not trace.coverage(broken)["M1"]["definitions"]


def test_missing_link_target_is_found(broken):
    broken["s6_tests"]["tests"]["TEST-401"]["tc"] = ["TC-99"]
    problems = trace.validate(broken)
    assert any("TC-99" in p and "does not exist" in p for p in problems)
    m1 = trace.coverage(broken)["M1"]
    assert m1["links_resolved"] < m1["links_total"] and not m1["definitions"]
    assert any("TC-01 needs one corner test" in p for p in problems)


def test_malformed_link_target_is_found(broken):
    broken["s4_requirements"]["requirements"]["REQ-001"]["tc"] = ["TC-1"]
    assert any("TC-1 does not exist" in p for p in trace.validate(broken))


def test_trigger_without_any_test_is_an_orphan(broken):
    for t in broken["s6_tests"]["tests"].values():
        t["tc"] = [c for c in t.get("tc", []) if c != "TC-01"]
    assert ("TC-01", "no link to TEST") in trace.orphans(trace.graph(broken))


def test_open_item_rules(broken):
    item = next(i for i in broken["s8_argument"]["open_items"].values() if i["state"] != "closed")
    item["owner"] = ""
    assert not trace.coverage(broken)["M1"]["definitions"]
    item["owner"], item["release_condition"] = "safety manager", False
    assert not trace.coverage(broken)["M1"]["definitions"]


def test_open_item_may_not_support_the_verdict(broken):
    for item in broken["s8_argument"]["open_items"].values():
        item["claims"] = ["C-1.5"]
    m1 = trace.coverage(broken)["M1"]
    assert m1["open_supporting_verdict"] and not m1["definitions"]


def test_open_defeater_counts(broken):
    broken["s8_argument"]["defeaters"]["DF-01"]["status"] = "open"
    m1 = trace.coverage(broken)["M1"]
    assert m1["open_defeaters"] == ["DF-01"] and not m1["definitions"]


def test_m1_and_m2_hold(wp):
    c = trace.coverage(wp)
    assert c["M1"]["definitions"] and c["M1"]["links_resolved"] == c["M1"]["links_total"] > 300
    assert c["M1"]["orphans"] == 0 and c["M1"]["real_share"] >= 0.9
    assert c["M2"]["pass"] and c["M2"]["real_share"] >= 0.9
    assert c["M2"]["objectives"] == 25     # stages 1 to 9


def test_every_stage_has_objectives(wp):
    rows = [v for v in wp["checklist"]["objectives"].values() if v["kind"] == "objective"]
    assert {v["stage"] for v in rows} == set(range(1, 10)) and [v["stage"] for v in rows] == sorted(v["stage"] for v in rows)


def _write_evidence(folder, name, **over):
    (folder / name).mkdir(parents=True, exist_ok=True)
    for s in EVIDENCE_STEPS:
        e = {"release": name, "step": s, "input_hashes": {"plan": "0" * 64}, "result": {"n": 1}, **over}
        (folder / name / f"{s}.json").write_text(json.dumps(e), encoding="utf-8")


def test_m1_needs_valid_evidence_of_the_right_release(wp, tmp_path):
    assert not trace.coverage(wp)["M1"]["pass"]                                      # definitions alone are not enough
    assert set(trace.coverage(wp, tmp_path)["M1"]["evidence_problems"]) == set(EVIDENCE_STEPS)
    _write_evidence(tmp_path, "R1.0")
    assert trace.coverage(wp, tmp_path)["M1"]["pass"]
    (tmp_path / "R1.0" / "random.json").write_text("", encoding="utf-8")             # empty file
    assert list(trace.coverage(wp, tmp_path)["M1"]["evidence_problems"]) == ["random"]
    _write_evidence(tmp_path, "R1.0")
    _write_evidence(tmp_path, "R1.1", release="R1.0")                                # evidence of the previous release (D9)
    m1 = trace.coverage(wp, tmp_path)["M1"]
    assert not m1["pass"] and "belongs to R1.0" in m1["evidence_problems"]["plan"][0]
    _write_evidence(tmp_path, "R1.1", result={})
    assert not trace.coverage(wp, tmp_path)["M1"]["pass"]


def test_command_line(tmp_path):
    root = trace.WP_DIR.parent
    ok = subprocess.run([sys.executable, "-m", "rx1.trace", "--no-evidence"], cwd=root, capture_output=True, text=True)
    assert ok.returncode == 0, ok.stdout + ok.stderr
    assert "M1" in ok.stdout and "M2" in ok.stdout
    assert "warning" in ok.stdout or trace.known_sources() is not None
    for f in trace.WP_DIR.glob("*.yaml"):
        (tmp_path / f.name).write_text(f.read_text(encoding="utf-8").replace("[TC-05]", "[TC-98]"), encoding="utf-8")
    bad = subprocess.run([sys.executable, "-m", "rx1.trace", str(tmp_path), "--no-evidence"], cwd=root,
                         capture_output=True, text=True)
    assert bad.returncode == 1 and "TC-98" in bad.stdout


def test_sources_resolve_in_the_knowledge_base(wp):
    known = trace.known_sources()
    if known is None:
        pytest.skip("knowledge/sources.yaml is not in this tree")
    assert trace.used_sources(wp) <= known


def test_audit_folder_is_not_a_release(tmp_path):
    (tmp_path / "audit").mkdir()
    assert all(p == ["no release folder"] for p in trace.evidence_problems(tmp_path).values())
