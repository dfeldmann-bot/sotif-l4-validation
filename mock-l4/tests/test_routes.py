"""Tests of the alternative routes (SPEC 7, M9). All routes run in quick mode; the committed evidence comes from the full mode.

No test says which route is good: a mark must follow from the stored numbers, and change with them."""
import ast
import copy
import inspect
import itertools
import json

import numpy as np
import pytest
from scipy.stats import norm

from rx1.audit import routes as R
from rx1.stats import bounds, sequential

FIELDS = {"id", "step", "status", "kind", "problem", "numbers", "score", "mark", "why", "bound", "effort", "sees", "cannot_see", "harmed_silently", "failure_case", "use_when",
          "insight", "favours"}
MANY = 200                   # repetitions behind a bound; the rare-event problems use fewer in quick mode


@pytest.fixture(scope="module")
def rows():
    return {r["id"]: r for r in R.run_all(quick=True)}


@pytest.fixture(scope="module")
def evidence():
    if not R.OUT.exists():
        pytest.skip("no evidence file; run python3 -m rx1.audit.routes")
    return json.loads(R.OUT.read_text(encoding="utf-8"))


def test_registry_equals_the_knowledge_base():
    listed = {k for k, where in R.catalogue() if where == "rx1.audit.routes"}
    assert listed == set(R.ROUTES)


def test_every_row_is_complete(rows):
    assert set(rows) == set(R.ROUTES)
    for key, r in rows.items():
        assert FIELDS <= set(r), key
        assert r["status"] == "executed" and "right" not in r and r["kind"] in R.RULES, key
        assert min(len(r[k]) for k in ("problem", "why", "failure_case", "use_when")) > 20 and r["numbers"], key
        assert set(r["sees"]) | set(r["cannot_see"]) == set(R.DEFECTS) and not set(r["sees"]) & set(r["cannot_see"]), key
        assert set(r["harmed_silently"]) <= set(r["cannot_see"]), key
        assert all(v == v and v >= 0 for k, v in r["effort"].items() if k != "note"), key
    json.dumps(rows, allow_nan=False)


def test_two_executed_routes_per_step(rows):
    steps = [r["step"] for r in rows.values()]
    assert all(steps.count(s) >= 2 for s in steps if s != "release_argument")     # it estimates no number


# ---- marks -----------------------------------------------------------------------------------------------------------------------

def check_marks(rows: dict):
    for key, r in rows.items():
        assert R.mark(r) == r["mark"] and r["mark"]["state"] in ("yes", "no", "none") and r["mark"]["word"], key
        assert r["kind"] == "release" or r["mark"]["state"] == "none", key                             # only a release rule can be safe or unsafe
        if r["bound"]:
            assert R.keeps(r["bound"]) == r["bound"]["valid"], key
            assert not r["bound"]["by_problem"] or r["bound"]["coverage"] == pytest.approx(min(v["coverage"] for v in r["bound"]["by_problem"].values())), key


def test_marks_follow_from_the_stored_numbers(rows):
    check_marks(rows)


def changed(row: dict) -> dict:
    """The row with one stored number changed, so that its mark must change."""
    r = copy.deepcopy(row)
    s = r["score"]
    if s["kind"] == "release":
        bad = [k for k, fine in s["acceptable"][s["covers"]].items() if not fine]
        unsafe = row["mark"]["state"] == "no"
        s["accepts"] |= dict.fromkeys(bad, 0.0) if unsafe else {bad[0]: 0.2}
    elif s["kind"] == "criterion":
        x = next(iter(s["allowed_over_limit"]))
        s["allowed_over_limit"][x] = 0.5 if s["allowed_over_limit"][x] >= 0.8 else 2.0
    elif s["kind"] == "split":
        s["largest_departure"] += 1
    elif s["kind"] == "measure":
        s["left"]["hidden"] = s["left"]["hidden"] / 2 + 0.01
    elif s["kind"] in ("estimate", "probability"):
        s["over_truth"][next(iter(s["over_truth"]))] = 77.0
    else:
        x = "n" if "n" in s["items"][0] else "share"
        s["items"][0][x] = s["items"][0][x] / 2 + 0.125
    return r


def test_a_changed_number_changes_the_mark(rows):
    for key, r in rows.items():
        assert R.mark(changed(r)) != r["mark"], key
        if r["kind"] == "release":
            assert (R.mark(changed(r))["state"] == "no") != (r["mark"]["state"] == "no"), key
        if r["bound"]:
            b = copy.deepcopy(r["bound"])
            for v in [b, *(b["by_problem"] or {}).values()]:
                v["coverage"] = 0.5 if r["bound"]["valid"] else 1.0
            assert R.keeps(b) != r["bound"]["valid"], key


def test_rule_for_a_release():
    """The published rule at its borders: at most 5 % for a release above the limit, and hardly ever for the safe one means no use."""
    def of(bad, good, covers="total", belief=None):
        r = {"score": {"kind": "release", "covers": covers, "accepts": {"R1.0": 0.0, "R1.1": bad, "R1.2": good}, "belief": belief,
                       "acceptable": {"total": {"R1.0": False, "R1.1": False, "R1.2": True}, "known": {"R1.0": False, "R1.1": True, "R1.2": True}}}}
        return R.mark(r)
    assert [of(b, 0.5)["state"] for b in (0.0, 0.05, 0.051, 1.0)] == ["yes", "yes", "no", "no"]
    assert of(0.0, 0.004)["word"] == "safe, but of no use here" and of(0.0, 0.006)["word"] == "safe"
    assert of(1.0, 1.0, "known")["word"] == "safe for the known risk" and "R1.1" in of(1.0, 1.0, "known")["more"][-1]
    false, true = {"R1.0": False, "R1.1": False, "R1.2": True}, {"R1.0": True, "R1.1": True, "R1.2": True}
    assert "belief is false" in of(0.5, 1.0, belief=false)["word"] and of(0.5, 1.0, belief=true)["word"] == "unsafe"


def test_no_mark_is_typed():
    """No route hands a constant True or False, or a constant share, to the score or to the bound."""
    tree = ast.parse(inspect.getsource(R))
    calls = [c for c in ast.walk(tree) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) and c.func.id in ("_bound", "_release", "_finds", "_watch")]
    assert len(calls) > 30
    for c in calls:
        assert c.args and not isinstance(c.args[0], ast.Constant), ast.unparse(c)[:100]
        inner = [*c.args, *(k.value for k in c.keywords)]
        assert not any(isinstance(n, ast.Constant) and isinstance(n.value, bool) for a in inner for n in ast.walk(a)), ast.unparse(c)[:100]
        assert not any(isinstance(v, ast.Constant) and isinstance(v.value, (int, float)) for a in inner for d in ast.walk(a) if isinstance(d, ast.Dict) for v in d.values), ast.unparse(c)[:100]


def test_bounds_have_enough_repetitions(rows):
    assert all(r["bound"]["reps"] >= MANY for r in rows.values() if r["bound"] and r["bound"]["how"] == "simulated" and r["step"] != "small_probability")


def test_summary_counts_the_marks(rows):
    total = {k: sum(s[k] for s in R.summary(list(rows.values())).values()) for k in ("executed", "release_rules", "release_unsafe", "release_no_use", "bound_valid", "bound_not_valid")}
    release = [r["mark"]["state"] for r in rows.values() if r["kind"] == "release"]
    assert total["executed"] == len(rows) and total["release_rules"] == len(release)
    assert total["release_unsafe"] == release.count("no") and total["release_no_use"] == release.count("none")
    assert total["bound_valid"] + total["bound_not_valid"] == sum(bool(r["bound"]) for r in rows.values())


# ---- what the comparison rests on ------------------------------------------------------------------------------------------------

def test_compared_methods_get_the_same_input(rows):
    release = [r["score"] for r in rows.values() if r["kind"] == "release"]
    assert all(s["acceptable"] == release[0]["acceptable"] and set(s["accepts"]) == set(R.RELEASES) for s in release)
    # rules that add up listed conditions are judged on the known risk, the others on all of it
    known = {k for k, r in rows.items() if r["kind"] == "release" and r["score"]["covers"] == "known"}
    assert known == {"validation_target.tc_union", "known_risk_structure.sum_over_ls", "known_risk_structure.modular", "known_risk_structure.tc_sum"}
    measures = [r for r in rows.values() if r["kind"] == "measure"]
    assert len(measures) == 3 and all(r["score"]["start"] == "R1.0" and set(r["score"]["left"]) == {"known", "hidden"} and r["numbers"]["risk_in_A"] == measures[0]["numbers"]["risk_in_A"]
                                      for r in measures)
    problems = [set(r["score"]["over_truth"]) for k, r in rows.items() if r["kind"] == "probability" and k != "small_probability.defensive_is_betting"]
    assert len(problems) == 8 and all(p == problems[0] and set(R.NAMES.values()) == p for p in problems)


def test_points_of_the_brief(rows):
    n = {k: r["numbers"] for k, r in rows.items()}
    split = {k: n[f"budget_split.{k}"]["largest_allowed_concentration"]["times_average"] for k in ("equal_protection", "proportional_human", "equal_split")}
    assert split["equal_protection"] == pytest.approx(1, abs=1e-3)
    assert 1.5 < split["equal_split"] < split["proportional_human"]
    look = n["monitoring.fixed_poisson"]["rates"]["1 x limit"]
    assert look["fixed, every week"]["alarm"] > 0.15 and max(look[k]["alarm"] for k in ("SPRT", "e-process, mixture", "e-process, one alternative")) <= 0.06
    box = n["simulator_credibility.corner"]["scenario_box"]
    assert box["corners_with_contact"] == 0 < box["share_of_the_box_with_contact"]
    mass = n["unknowns.good_turing"]
    assert mass["missing_mass_truth_median"] < mass["bound_median"]["Poisson number of encounters"] < mass["bound_median"]["any sampling"] / 50
    assert all(v["coverage"] == 1 for v in n["coverage.t_wise"]["arrays"].values())
    hours = n["update_carry_over.not_worse"]["new_hours_by_phi"]
    assert hours["0.99"] < n["update_carry_over.not_worse"]["old_hours"] < hours["0.9"]
    # a flat prior says what the classical plan says; a prior from the twin weighs more than the whole drive
    flat, twin, plain = (n[f"validation_target.{k}"] for k in ("bayes", "bayes_twin", "zero_failure"))
    after = "share_accepted_after_the_hours_of_the_zero_failure_plan"
    assert all(flat[after][r] == pytest.approx(plain["share_accepted"][r], abs=0.02) for r in R.RELEASES)
    assert flat["weight_in_drives"] < 1e-6 and twin["weight_in_drives"] > 1 and twin["coverage_if_the_prior_is_right"] == pytest.approx(0.95, abs=0.01)
    believed = n["validation_target.cbi"]
    assert believed["share_accepted_if_the_belief_is_true"] > believed["share_accepted"]["R1.2"]


def test_structure_of_the_known_risk(rows):
    one, parts, conditions = (rows[f"known_risk_structure.{k}"]["numbers"] for k in ("sum_over_ls", "modular", "tc_sum"))
    price = [one["price_of_cutting_into_m_scenarios"][m]["bound_over_truth"] for m in ("1", "3", "10", "30", "100")]
    assert price == sorted(price) and price[0] == pytest.approx(one["pooled_count"]["bound_over_truth"], rel=0.05)
    assert all(v["coverage_with_the_gap"] < 0.5 for v in one["encounters_behind_a_stopped_vehicle_without_scenario"].values())
    # the five limits together are sufficient in the kernel; detection alone is not, not even a perfect one
    assert all(v["contacts_with_all_five_conditions_kept"] == 0 < v["share_of_harm_with_sufficient_detection"] for v in parts["detection_alone"].values())
    assert parts["perfect_detection"]["R1.0"]["true_known_risk_in_A"] > 1 > parts["perfect_detection"]["R1.0"]["claim_of_detection_alone_in_A"]
    assert min(parts["claimed_over_known_risk"].values()) > 100
    for r, v in conditions["known_harm_by_number_of_conditions"].items():
        assert sum(v.values()) == pytest.approx(1, abs=2e-3)
        # the sum counts harm in several regions more than once, and tests of single conditions leave it out
        assert conditions["variants"]["conditions and 'none of them'"]["sum_over_known_risk"][r] > 1 > conditions["variants"]["each condition tested alone"]["sum_over_known_risk"][r]


def test_five_limits_stop_the_vehicle(n=200_000):
    """No contact in K1 if detection, view, latency, braking and speed keep their limits, whatever the other road user does."""
    from rx1 import kernels
    from rx1.audit import truth
    p, rng = truth.block("R1.0", "LS-02", False), np.random.default_rng(9)
    x = p.lo + (p.hi - p.lo) * rng.random((n, len(p.lo)))
    v, t, a = 11.5, 0.7, 5.0
    need = R._needed(v, t, a)
    kept = (x[:, 0] <= v) & (x[:, 6] <= t) & (x[:, 7] >= a) & (x[:, 9] >= need) & (R._view(x) >= need)
    contact = kernels.eval_x(p, x)["coll"].astype(bool)
    assert kept.sum() > 1000 and not contact[kept].any() and contact[~kept].any()


# ---- the tools written for the routes --------------------------------------------------------------------------------------------

def test_betting_bound_without_a_failure():
    n, wmax = 5000, 1 / 0.9
    b = R.betting_upper([], n, wmax, 0.95)
    assert np.log(20) * wmax / n < b < np.log(2 / 0.05) * wmax / n * 1.001                            # weight 1/2 on the full bet
    assert b < bounds.weighted_upper(np.zeros(n), wmax, 0.95) / 2


@pytest.mark.parametrize("a,b,n", [(0.1, 2.326, 3000), (0.9, 2.326, 1000), (0.5, 3.09, 20_000)])
def test_betting_bound_covers(a, b, n, reps=600):
    rng, p = np.random.default_rng(5), norm.sf(b)
    up = np.array([R.betting_upper(R._defensive_values(b, n, a, rng), n, 1 / a, 0.95) for _ in range(reps)])
    assert np.mean(up >= p) >= 0.95 - 3 * np.sqrt(0.95 * 0.05 / reps)


def test_betting_bound_covers_yes_no_data(reps=2000):
    rng, n, p = np.random.default_rng(6), 400, 0.01                                                   # the hardest case: every value is 0 or the largest
    k = rng.binomial(n, p, reps)
    up = {j: R.betting_upper(np.full(j, 1.0), n, 1.0, 0.95) for j in np.unique(k)}
    assert np.mean([up[j] >= p for j in k]) >= 0.95 - 3 * np.sqrt(0.95 * 0.05 / reps)
    assert all(up[j] >= bounds.clopper_pearson_upper(int(j), n, 0.95) * 0.98 for j in up)             # an exact bound cannot be beaten for each count


def test_betting_bound_rejects_values_above_the_limit():
    with pytest.raises(ValueError):
        R.betting_upper([1.2], 10, 1.0, 0.95)
    assert R.betting_upper([1.0] * 10, 10, 1.0, 0.95) == 1.0


def test_defensive_values_have_the_right_mean():
    rng, b, n = np.random.default_rng(7), 2.0, 400_000
    for a in (0.1, 0.5, 0.9):
        v = R._defensive_values(b, n, a, rng)
        assert v.sum() / n == pytest.approx(norm.sf(b), rel=0.03) and v.max() <= 1 / a


def test_crossover_theory_matches_simulation(reps=100):
    rng, p, a, np_ = np.random.default_rng(8), 1e-3, 0.5, 30
    b, n = float(norm.isf(p)), int(np_ / p)
    v = [R._defensive_values(b, n, a, rng) for _ in range(reps)]
    spread = np.mean([(w ** 2).sum() / n for w in v]) / p ** 2 - 1
    got = np.median([R.betting_upper(w, n, 1 / a, 0.95) for w in v]) / p
    assert got == pytest.approx(float(R._excess(np.array([np_]), a, "betting", spread, p)[0]), rel=0.05)


@pytest.mark.parametrize("p", [np.full(40, 1 / 40), 0.5 ** np.arange(1, 30), 1 / np.arange(1, 300) ** 1.5, np.r_[0.9, np.full(1000, 1e-4)]], ids=["equal", "geometric", "power", "one large"])
@pytest.mark.parametrize("n", [20, 1000])
def test_bound_on_the_missing_mass_for_a_poisson_number_of_draws(p, n, reps=2000):
    p = p / p.sum()
    counts = np.random.default_rng(11).poisson(n * p, (reps, len(p)))
    for conf in (0.8, 0.95):
        up = R.missing_mass_upper_poisson(counts, n, conf)
        assert np.mean(up >= (p * (counts == 0)).sum(1)) >= conf - 3 * np.sqrt(conf * (1 - conf) / reps)
    assert R.missing_mass_upper_poisson(counts[0][counts[0] > 0], n, 0.95) == pytest.approx(up[0])      # types not seen need not be listed
    assert np.all(R.missing_mass_upper_poisson(counts, n, 0.99) >= up)


def test_cells_hold_every_encounter_once():
    """Rates of the cells against the truth table and the product of the trip plan; harm against the truth."""
    from rx1.audit import truth
    c, levels = R._cells("R1.0", True), [len(v) for v in R.ATTRIBUTES.values()]
    table = {h: truth.truth("R1.0", h) for h in (True, False)}
    assert c["rate"].sum() == pytest.approx(sum(table[True][ls]["lam"] for ls in ("LS-01", "LS-02")))
    assert (c["rate"] > 0).sum() == 2 ** 5 * 9 + 2 ** 3 * 2 * 9                                       # clear view; two kinds of occluder without clothing and group
    p, middle = truth.block("R1.0", "LS-01"), (norm.cdf(1.645 / 2) - norm.cdf(-1.645 / 2)) * (norm.cdf(0.5) - norm.cdf(-0.5))
    plan = np.prod([1 - p.p_on[i] for i in range(5)]) * middle * table[True]["LS-01"]["lam"]          # day, dry, adult, normal clothing, one person, medians
    assert c["rate"][np.ravel_multi_index((0, 0, 0, 0, 0, 0, 1, 1), levels)] == pytest.approx(plan, rel=0.02)
    known = sum(table[False][ls]["lam"] * table[False][ls]["q_serious"] for ls in ("LS-01", "LS-02"))
    assert c["known"].sum() == pytest.approx(known, rel=0.25)                                         # some hundred contacts in quick mode


def test_data_coverage_and_covering_arrays_use_the_same_tests(rows):
    data, arrays = (rows[f"coverage.{k}"]["numbers"] for k in ("data_coverage", "t_wise"))
    assert data["cells_of_the_suite"] <= arrays["arrays"]["3-wise"]["tests"] and data["hidden_conditions_among_the_labels"] == arrays["hidden_conditions_among_the_attributes"]
    for k in ("share_of_the_cells", "share_of_the_driving", "share_of_the_known_harm", "share_of_the_hidden_harm"):
        grows = [v[k] for v in data["recorded_cells"].values()]
        assert grows == sorted(grows) and 0 < grows[0] and grows[-1] <= 1
        assert all(0 <= v[k] <= 1 for v in data["sets_of_tests"].values())


@pytest.mark.parametrize("t", [2, 3])
def test_covering_array_is_complete(t):
    levels = [2, 2, 3, 3, 2]
    rows = R.covering_array(levels, t, seed=1)
    for s in itertools.combinations(range(5), t):
        assert {tuple(r[list(s)]) for r in rows} == set(itertools.product(*(range(levels[i]) for i in s)))
    assert len(rows) < np.prod(levels)


def test_sprt_paths_agree_with_the_library():
    lam0, lam1, alpha, beta = 0.3, 1.0, 0.2, 0.05
    low, high = np.log(beta / (1 - alpha)), np.log((1 - beta) / alpha)
    ok, hours = R._sprt_paths(1.0, 200, 3, low, high, np.log(lam1 / lam0), lam1 - lam0)
    gaps = np.random.default_rng(3).exponential(1.0, (200, 400))
    for i in range(200):
        t = np.cumsum(gaps[i])
        k = int(np.sum(t <= hours[i] * (1 + 1e-12)))
        assert sequential.sprt_poisson(k, hours[i] * (1 + 1e-9 if ok[i] else 1), lam0, lam1, alpha, beta) == ("accept_h0" if ok[i] else "reject_h0")


# ---- evidence of the full run ----------------------------------------------------------------------------------------------------

def test_evidence_is_complete_and_of_this_world(evidence):
    from rx1.audit import truth
    assert {r["id"] for r in evidence["routes"]} == set(R.ROUTES)
    assert evidence["input_hashes"] == truth.input_hashes()
    assert evidence["rules"] == R.RULES and evidence["summary"] == R.summary(evidence["routes"])
    check_marks({r["id"]: r for r in evidence["routes"]})
    assert set(evidence["documented_only"]) == {k for k, where in R.catalogue() if not where}
    assert all(r["bound"]["reps"] >= 200 for r in evidence["routes"] if r["bound"] and r["bound"]["how"] == "simulated")


def test_quick_mode_agrees_with_the_evidence(rows, evidence):
    """The marks of the release rules and criteria, and every bound; the rare-event methods have too few repetitions in quick mode."""
    def says(r):
        return r["mark"]["state"], r["mark"]["word"] if r["kind"] in ("release", "criterion") else "", bool(r["bound"]) and r["bound"]["valid"]
    different = {r["id"] for r in evidence["routes"] if says(r) != says(rows[r["id"]])}
    assert {k for k in different if not k.startswith("small_probability.")} == set()
