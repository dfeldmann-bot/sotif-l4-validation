"""Operating characteristic, blind zone and field study: the accelerated programmes against the process, and the statistics. No metric is checked here."""
import json
import math

import numpy as np
import pytest
from scipy.stats import binom

from rx1 import nature, world as definitions
from rx1.audit import blindzone, field, nature_params, oc, truth
from rx1.process import credibility, strategy, unknown
from rx1.stats.bounds import clopper_pearson_upper

LS = [ls for names in oc.UNITS.values() for ls in names]


@pytest.fixture(scope="module")
def plan():
    return oc._plan("R1.1")


def replicate(unit, plan, spread=0.0, rng=None, **change):
    """A made-up unit replicate: q of every scenario is a tenth of the q that uses up its share of A / 10."""
    rng, b = rng or np.random.default_rng(0), oc.budget()
    out = {"unit": unit, "scenarios": {}, "equivalence": True, "power": {}}
    for ls in oc.UNITS[unit]:
        q = [0.05 * plan["scenarios"][ls]["limit"][t] / plan["scenarios"][ls]["lam_plan"] * math.exp(spread * rng.standard_normal()) for t in oc.TIERS]
        out["scenarios"][ls] = {"q": [q, q, q], "factor": [[1.1, 1.1], [1.2, 1.2], [1.3, 1.3]], "n": plan["scenarios"][ls]["lam_plan"] * 8e5, "best": 1, "p_value": [0.0, 0.5, 0.2], "below_minimum": {}, "routes_off": [], "thin_share": 0.0,
                                "deviating": [], "list_reaches_level": True, "unlisted": 0} | change
    for g, cells in plan["surprise"]["cells"].items():
        out["power"] |= {f"{ls}, {kind}": [0.95, 0.9] for ls, kind in cells if ls in oc.UNITS[unit]}
    return out


def system(plan):
    lam = {ls: plan["scenarios"][ls]["lam_plan"] for ls in LS}
    return lam, dict.fromkeys(LS, 12.0)


def test_units_cover_every_scenario_once_and_seeds_are_those_of_the_plan(plan):
    assert sorted(LS) == sorted(definitions.load_ls())
    assert oc.seeds_of(plan, 7)["seeds"] == strategy.plan("R1.1", 2, [], 7, mode="replicate", gate="report")["seeds"]


def test_drive_of_some_scenarios_is_the_same_drive():
    whole, part = nature.drive("R1.1", 800.0, 11, oc.rx1_world()), oc.drive_some("R1.1", ("LS-02", "LS-06", "LS-10"), 800.0, 11, oc.rx1_world())
    for ls, log in part.items():
        assert np.array_equal(log.sample, whole[ls].sample) and np.array_equal(log.extremes, whole[ls].extremes) and log.reviewed == whole[ls].reviewed


def test_scaling_a_group_is_that_of_truth_scale_to():
    w, r = oc.rx1_world(()), 0.7
    one = truth.scale_to(w, "AC-occ-fatal", r)
    f = oc.group_factor("occupant", r / oc.risks(oc.table("R1.1", False))["AC-occ-fatal"])
    a, b = nature_params.nature_rates("R1.1", one), nature_params.nature_rates("R1.1", oc.scaled(w, f))
    assert all(a[ls] == pytest.approx(b[ls]) for ls in LS)
    assert oc.risks(oc.table("R1.1", False), f)["AC-occ-fatal"] == pytest.approx(r)


def test_within_brings_every_group_into_the_domain_of_m6():
    tab = oc.table("R1.0", False)
    for g in oc.GROUPS:
        f = oc.within(tab, g)
        now = oc.ratios({ls: v | {"lam": v["lam"] * f[ls]} for ls, v in tab.items()})
        assert now[g] == pytest.approx(0.3) and max(now.values()) < 0.33          # HB-2 is shared, so another group can move a little


def test_worlds_beyond_the_family_can_be_built():
    for name in oc.BEYOND:
        assert nature_params.nature_params("R1.1", "LS-02", oc.beyond_world(name)).hidden == ()
    for name in field.STEPS:
        assert nature_params.nature_params("R1.1", "LS-03", field.after_step(name)).ls == "LS-03"


def test_smoothed_bootstrap_keeps_mean_covariance_and_dependence():
    rng = np.random.default_rng(3)
    base = rng.standard_normal((9, 3)) @ np.array([[1, 0.8, 0], [0, 0.5, 0.2], [0, 0, 2.0]])
    Y, Z, n = base, base[:, :1] * -2 + 1, 400_000
    j, noise = rng.integers(9, size=n), rng.standard_normal((n, 9))
    y, z = oc._smooth(Y, j, noise), oc._smooth(Z, j, noise)
    assert np.allclose(y.mean(0), Y.mean(0), atol=0.02) and np.allclose(np.cov(y.T), np.cov(Y.T), rtol=0.03, atol=0.02)
    assert np.corrcoef(y[:, 0], z[:, 0])[0, 1] < -0.999
    assert np.array_equal(oc._smooth(Y[:1], np.zeros(5, int), np.ones((5, 1))), np.repeat(Y[:1], 5, axis=0))


@pytest.mark.parametrize("ls, lam, shape", [("LS-01", 1.0, 12.0), ("LS-08", 0.004, 0.5), ("LS-10", 0.01, 0.5), ("LS-03", 0.3, math.inf)])
def test_rates_and_their_bounds_are_those_of_real_drives(ls, lam, shape):
    hours, conf = 80_000.0, 0.99
    length, rate, up = nature._drive_hours(hours), [], []
    for s in range(400):
        c = nature._counts(ls, definitions.load_ls()[ls], lam, shape, length, s)
        rate.append(c.sum() / hours)
        up.append(unknown.rate_upper(c, length, conf)[0])
    a, b = oc.rate_draws(ls, lam, shape, hours, conf, 40_000, np.random.default_rng(1))
    se = np.std(rate) / 20
    assert abs(np.mean(rate) - a.mean()) < 4 * se and np.std(rate) == pytest.approx(a.std(), rel=0.15)
    assert np.mean(np.array(up) - rate) == pytest.approx(np.mean(b - a), rel=0.05)
    assert abs(np.mean(b >= lam) - np.mean(np.array(up) >= lam)) < 0.03


def test_outcomes_follow_the_rules_of_the_verdict(plan):
    lam, shape = system(plan)
    units = {u: [replicate(u, plan)] for u in oc.UNITS}
    good = oc.programmes(plan, units, lam, shape, 400, 1)
    # about 0.4 % of the programmes meet a rare listed factor fewer than 100 times by chance and are conditional (VT-18)
    assert (good["outcome"] == 0).mean() > 0.98 and not (good["outcome"] == 2).any() and not good["bound_broken"].any()
    assert good["not_accepted_because"][oc.FEW][good["outcome"] == 1].all()
    # upper total by hand for one criterion: rate bound x Clopper-Pearson x factor of the deciding (third) family + U
    U = 3.0 * 1e-3 / 0.9 / 8e5 / 1.2e-7
    assert np.all(good["upper"]["AC-ped-fatal"] > U) and good["U"]["AC-ped-fatal"][0] > U and (good["finds"] == 0).all()
    risky = oc.programmes(plan, units, {ls: 25 * v for ls, v in lam.items()}, shape, 200, 1)
    assert (risky["outcome"] == 2).all() and risky["reasons"]["risk"].all() and not risky["reasons"]["finds"].any()
    found = oc.programmes(plan, units, lam, shape, 200, 1, finds=100.0)
    assert (found["outcome"] == 2).all() and found["reasons"]["finds"].all() and not found["reasons"]["risk"].any()
    assert (oc.programmes(plan, units, lam, shape, 50, 1, found=1)["outcome"] > 0).all()              # one find already breaks the reserve of a fatal criterion
    for change, reason in (({"p_value": [0.0, 1e-4, 1e-9]}, "no tail family fits"), ({"list_reaches_level": False}, "surprise list full"), ({"deviating": ["LS-03: night"]}, "failed test")):
        bad = oc.programmes(plan, units | {"turn_queue": [replicate("turn_queue", plan, **change)]}, lam, shape, 50, 1)
        assert (bad["outcome"] == 2).all() and bad["reasons"][reason].all() and not bad["point_broken"].any()
    for change in ({"thin_share": 0.2}, {"below_minimum": {"finding x": 50}}, {"routes_off": ["night in LS-03"]}):
        named = oc.programmes(plan, units | {"turn_queue": [replicate("turn_queue", plan, **change)]}, lam, shape, 50, 1)
        assert (named["outcome"] == 1).all() and named["named"].all()


def test_minimum_number_of_encounters_is_counted_exactly(plan):
    """VT-18: LS-07 has the rarest listed factor; below 100 expected encounters of it the outcome is conditional, wet roads of staged scenarios do not count."""
    lam, shape = system(plan)
    units = {u: [replicate(u, plan)] for u in oc.UNITS}
    rarest = oc.listed_shares()["LS-07"].min()
    few, enough = (oc.programmes(plan, units, lam | {"LS-07": n / rarest / 8e5}, dict.fromkeys(LS, math.inf), 300, 1) for n in (60, 160))
    assert (few["outcome"] == 1).all() and few["not_accepted_because"][oc.FEW].all() and (enough["outcome"] == 0).mean() > 0.95
    shares = {ls: len(v) for ls, v in oc.listed_shares().items()}
    assert shares["LS-01"] == 4 and shares["LS-07"] == sum(f["name"] != "reserved" for f in definitions.load_ls()["LS-07"]["factors"].values())


def test_factors_shrink_with_exposure(plan):
    b, store = 30.0, {}
    for node, c in oc.NODES.items():
        for u, names in oc.UNITS.items():
            r = replicate(u, plan)
            for ls in names:
                n = c * plan["scenarios"][ls]["lam_plan"] * 8e5
                r["scenarios"][ls] |= {"n": n, "factor": [[math.exp(0.1 + b / math.sqrt(n))] * 2] * 3}
            store[f"{node} {u} 0"] = r
    pool = oc._pool(store, "clean")
    assert all(np.allclose(v, b) for v in pool["slopes"].values())
    lam, shape = system(plan)
    r = [oc.programmes(plan, pool, {ls: c * v for ls, v in lam.items()}, shape, 2_000, 1)["q_upper"]["LS-07"][:, 0].mean() for c in (1.0, 4.0)]
    n = lam["LS-07"] * 8e5
    assert r[1] / r[0] == pytest.approx(math.exp(b / math.sqrt(4 * n) - b / math.sqrt(n)), rel=0.02)


def test_rate_of_hb2_is_shared(plan):
    lam, shape = system(plan)
    r = oc.programmes(plan, {u: [replicate(u, plan)] for u in oc.UNITS}, lam, shape, 50, 3)
    q5, q6 = r["q_upper"]["LS-05"][:, 0], r["q_upper"]["LS-06"][:, 0]
    assert len(np.unique(q5)) > 5 and len(np.unique(q6)) > 5
    a = oc.rate_draws("LS-05", lam["LS-05"], 12.0, 8e5, 0.99, 50, np.random.default_rng(5))[0]
    b = oc.rate_draws("LS-06", lam["LS-05"], 12.0, 8e5, 0.95, 50, np.random.default_rng(5))[0]
    assert np.array_equal(a, b)


def test_every_unit_takes_the_replicates_of_its_own_exposure(plan):
    """Pedestrians scaled by 0.2 / 0.228: the left turn keeps its exposure, so its thin combinations are those of the full drive. (One node for all gave 0 % accept.)"""
    pools = {}
    for node, thin in (("low", 0.15), ("mid", 0.11), ("clean", 0.05)):
        pools[node] = {u: [replicate(u, plan, **({"thin_share": thin} if u == "turn_queue" else {}))] for u in oc.UNITS} | {"slopes": {ls: np.zeros((3, 2)) for ls in LS}}
    lam, shape = system(plan)
    f = oc.group_factor("pedestrian", 0.876)
    chosen = oc._fitting(pools, f)
    assert chosen["turn_queue"] is pools["clean"]["turn_queue"] and chosen["crossing"] is pools["clean"]["crossing"]
    assert oc._fitting(pools, oc.group_factor("pedestrian", 0.44))["crossing"] is pools["low"]["crossing"] and oc._fitting(pools, oc.group_factor("occupant", 0.75))["turn_queue"] is pools["mid"]["turn_queue"]
    assert (oc.programmes(plan, chosen, {ls: v * f.get(ls, 1.0) for ls, v in lam.items()}, shape, 300, 1)["outcome"] == 0).mean() > 0.8          # VT-18 stops the rest
    assert (oc.programmes(plan, pools["low"], lam, shape, 300, 1)["outcome"] == 1).all()


def test_independent_sets_share_no_drive(plan):
    lam, shape = system(plan)
    rng = np.random.default_rng(6)
    units = {u: [replicate(u, plan, spread=0.3, rng=rng) for _ in range(12)] for u in oc.UNITS}
    r = oc.programmes(plan, units, lam, shape, 12, 1, own=True)
    q = np.array([v["scenarios"]["LS-05"]["q"][2][0] for v in units["braking"]])
    assert np.corrcoef(np.log(q), np.log(r["q_upper"]["LS-05"][:, 0]))[0, 1] > 0.9                    # programme i is made of replicate i
    s = oc.independent_sets(plan, units, lam, shape, 1, 12, found=np.r_[np.full(11, 5), 0])
    assert s["count"] == 1 and s["upper_95"] == pytest.approx(clopper_pearson_upper(1, 12, 0.95))
    with pytest.raises(ValueError):
        oc.programmes(plan, units, lam, shape, 13, 1, own=True)


def test_longer_log_keeps_more_extremes_and_restores_the_mock():
    before = nature.N_EXTREME, credibility.TOP, unknown.TOP
    with oc.longer_log(3):
        assert nature.N_EXTREME == credibility.TOP == unknown.TOP == 6_000
        log = oc.drive_some("R1.1", ("LS-03",), 80_000.0, 1, oc.rx1_world(()))["LS-03"]
    assert (nature.N_EXTREME, credibility.TOP, unknown.TOP) == before and len(log.extremes) == 12_000


def test_tally_separates_risk_from_technical_rejections():
    t = oc.tally([0, 0, 1, 2, 2], {"risk": [0, 0, 0, 1, 0], "no tail family fits": [0, 0, 0, 1, 1]}, [0, 0, 0, 1, 0], unsafe=False)
    assert t["accept"]["count"] == 2 and t["rejected_without_risk"] == pytest.approx(0.2) and t["reject_reasons"]["no tail family fits"] == pytest.approx(0.4)
    assert t["accept"]["lower_95"] < 0.4 < t["accept"]["upper_95"]


def test_jobs_continue_where_they_stopped(tmp_path):
    path, calls = tmp_path / "s.jsonl", []
    work = lambda x: calls.append(x) or {"x": x}
    oc.run_jobs([("a", 1), ("b", 2)], work, path, 1)
    with path.open("a") as f:
        f.write('{"key": "c", "val')                                                              # a run that was killed while it wrote
    done = oc.run_jobs([("a", 1), ("b", 2), ("d", 4)], work, path, 1)
    assert calls == [1, 2, 4] and set(done) == set(oc.read_store(path)) == {"a", "b", "d"}
    oc.run_jobs([("e", 5)], work, path, 1, seconds=-1)
    assert 5 not in calls                                                                         # no new job after the time is over


def test_condition_knows_its_rate_power_and_harm(plan):
    """A condition that leaves a fifth of the distance is always beyond the level, so it is found whenever the review sees it."""
    w = blindzone.world_with({"ls": "LS-03", "rate": 2e-6, "hidden": {"key": "k", "text": "t", "parent": 0, "mult": {9: 0.2}, "p_novelty": 0.5, "p_found": 0.9}})
    c = oc.condition(plan, w, "LS-03", 5, n=4_000, rows=512)
    assert c["rate"] == pytest.approx(2e-6, rel=1e-6) and c["power"] == pytest.approx(0.95, abs=0.005) and 0 < c["h"][1] < c["h"][0] < 0.05
    seen = oc.drive_some("R1.1", ("LS-03",), 80_000.0, 5, blindzone.world_with({**blindzone.draw_condition("inside", 0), "ls": "LS-03", "rate": 2e-3}))["LS-03"]
    assert 100 < sum(r["unlisted"] for r in seen.reviewed) < 220                                       # 160 encounters, 95 % recognised


def test_poisson_binomial_and_its_interval():
    assert np.allclose(blindzone.poisson_binomial([0.3] * 20), binom.pmf(range(21), 20, 0.3))
    low, high = blindzone.central_interval([0.3] * 50)
    assert binom.cdf(low - 1, 50, 0.3) <= 0.005 < binom.cdf(low, 50, 0.3) and binom.sf(high, 50, 0.3) <= 0.005 < binom.sf(high - 1, 50, 0.3)
    assert blindzone.central_interval([0.0, 1.0, 1.0]) == (2, 2)


def test_bins_accept_a_right_prediction_and_reject_a_wrong_one():
    rng = np.random.default_rng(4)
    rate = np.exp(rng.uniform(np.log(1e-8), np.log(1e-4), 4_000))
    truth_ = rng.random(4_000) < np.exp(-rate * 0.95 * 8e5)
    rows = [{"rate": r, "released": bool(k), "finds": 0 if k else 1, "p": math.exp(-r * 0.95 * 8e5), "wrong": math.exp(-r * 0.3 * 8e5)} for r, k in zip(rate, truth_)]
    assert blindzone.judge(rows, "p")["all_inside"] and not blindzone.judge(rows, "wrong")["all_inside"]


def test_harm_before_an_alarm_does_not_depend_on_the_rate():
    a, b = (field.until_alarm([{"rate": r, "power": 0.5, "h": [0.01, 0.001]}]) for r in (1e-6, 1e-4))
    assert a["serious_harms_before_the_alarm"] == pytest.approx(0.02) and b["serious_harms_before_the_alarm"] == pytest.approx(0.02)
    assert a["median_hours"] == pytest.approx(math.log(2) / 5e-7) and b["serious_harms_during_the_review"] == pytest.approx(1e-6 * field.REVIEW)
    two = field.until_alarm([{"rate": 1e-6, "power": 0.5, "h": [0.01, 0.0]}, {"rate": 1e-6, "power": 1.0, "h": [0.0, 0.0]}])
    assert two["mean_hours"] == pytest.approx(1 / 1.5e-6) and two["power"] == pytest.approx(0.75)


def test_evidence_belongs_to_the_frozen_world():
    for name in ("oc", "blindzone", "field"):
        path = oc.EVIDENCE / f"{name}.json"
        if path.exists():
            e = json.loads(path.read_text(encoding="utf-8"))
            assert e["step"] == name and e["input_hashes"] == truth.input_hashes()


@pytest.mark.heavy
def test_a_unit_replicate_is_the_process_itself():
    """Same seed, same world: rates, q, factors, power of a unit and of the whole programme are identical."""
    from rx1.process import run
    w, seed, bench = oc.rx1_world(()), oc.SEED - 5, oc.Bench("R1.1")
    e = {k: v["result"] for k, v in run.run_release("R1.1", seed, 2, "replicate", w, findings=[], gate="report").evidence.items()}
    for unit, names in oc.UNITS.items():
        u = bench.unit(unit, w, seed)
        for ls in names:
            s, tiers = u["scenarios"][ls], e["random"]["scenarios"][ls]["tiers"]
            assert (s["rate"], s["rate_upper"]) == tuple(e["exposure"]["scenarios"][ls][k] for k in ("rate", "rate_upper"))
            for t, tier in enumerate(oc.TIERS):
                assert [s["q"][i][t] for i in range(3)] == [tiers[tier]["q_by_family_rows"][f] for f in oc.FAMILIES]
                assert [s["factor"][i][t] for i in range(3)] == [tiers[tier]["factor_by_family"][f] for f in oc.FAMILIES]
        for cell, v in u.get("power", {}).items():
            assert v == [e["surprise"]["power"][cell][k] for k in ("share", "lower")]
