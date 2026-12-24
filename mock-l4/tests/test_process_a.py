"""Clause 9 and Annex C.1: frozen plan, estimation from the drive, line integration, parameter factor, paired runs. Toy worlds only."""
import copy
import dataclasses
import math

import numpy as np
import pytest

from rx1 import kernels, nature, twin, world
from rx1.contracts import LINE, NFAC, NVAR, TIERS
from rx1.process import credibility as cr, strategy

PRIOR = {"id": "prior", "ls": {}}
SEED = 9_001


def deviating(nu=6, beta=0.08, short=0.95, wet=0.67):
    """Nature with other numbers than the prior: heavier tail, speed effect, shorter detection, less grip on markings, clusters."""
    w = {"id": "toy", "ls": {}}
    for ls in ("LS-01", "LS-02", "LS-03", "LS-04", "LS-09"):
        w["ls"][ls] = {"set": {"vars": {9: {"p1": twin.prior(ls)["vars"][9]["p1"] * short}}, "beta": beta, "line": {"family": "t", "nu": nu}, "cluster": 4.0}}
        if ls in ("LS-01", "LS-02"):
            w["ls"][ls]["set"]["factors"] = {1: {"mult": {7: wet}}}
    return w


@pytest.fixture(scope="module", autouse=True)
def small_pools():
    """Fewer candidates for the line integration: enough for tests at 3 %."""
    old = cr.CANDIDATES, cr.KEPT, dict(cr._POOLS)
    cr.CANDIDATES, cr.KEPT = 30_000, 4_000
    cr._POOLS.clear()
    yield
    cr.CANDIDATES, cr.KEPT = old[:2]
    cr._POOLS.clear()


@pytest.fixture(scope="module")
def plan():
    return strategy.plan("R1.1", 2, seed=SEED)


@pytest.fixture(scope="module")
def toy_logs(plan):
    return nature.drive("R1.1", 200_000, plan["seeds"]["drive"], deviating())


# ---- plan ----------------------------------------------------------------------------------------------------------------------

def test_budgets_and_errors_follow_the_work_products(plan):
    rules, shares = world.read_yaml(world.WORKPRODUCTS / "cl09_strategy.yaml"), world.read_yaml(world.WORKPRODUCTS / "cl06_scenarios.yaml")["budget_shares"]
    for ls, s in plan["scenarios"].items():
        assert s["share"] == pytest.approx(shares[ls]["share"], abs=1e-4)
        a = next(c["limit"] for c in plan["criteria"].values() if (c["group"], c["tier"]) == (s["group"], "serious"))
        assert s["limit"]["serious"] / a == pytest.approx(shares[ls]["most"], abs=1e-3) and s["limit"]["fatal"] == pytest.approx(3 * s["b"]["fatal"], rel=1e-5)
    e = plan["errors"]
    assert {g: v["count"] for g, v in e["groups"].items()} == rules["error_spending"]["bounds_per_criterion"]
    assert e["alpha"] == 0.02 and all(v["per_bound"] * v["count"] == pytest.approx(0.02, rel=1e-5) for v in e["groups"].values())
    for ls, r in e["parameter_region"].items():
        assert r["per_part"] * len(r["parts"]) == pytest.approx(e["groups"][plan["scenarios"][ls]["group"]]["per_bound"], rel=1e-5)
    assert {g: v["power_cells"] for g, v in e["groups"].items()} == {"pedestrian": 4, "two_wheeler": 2, "occupant": 4}


def test_plan_is_reproducible_and_seeds_differ(plan):
    assert strategy.plan("R1.1", 2, seed=SEED) == plan and strategy.freeze(plan) == strategy.freeze(copy.deepcopy(plan))
    others = [strategy.plan(r, a, seed=s)["seeds"] for r, a, s in (("R1.0", 1, SEED), ("R1.2", 3, SEED), ("R1.1", 2, SEED + 1))]
    assert len({s["drive"] for s in [plan["seeds"], *others]}) == 4


def test_a_changed_plan_or_input_file_is_noticed(plan, monkeypatch):
    h = strategy.freeze(plan)
    strategy.require_frozen(plan, h)
    changed = copy.deepcopy(plan)
    changed["surprise"]["levels"]["LS-01"]["x9"] -= 0.5
    with pytest.raises(strategy.PlanChanged):
        strategy.require_frozen(changed, h)
    monkeypatch.setattr(strategy, "input_hashes", lambda real=strategy.input_hashes(): {**real, "workproducts/cl09_strategy.yaml": "0"})
    with pytest.raises(strategy.PlanChanged):
        strategy.require_frozen(plan, h)


def test_findings_are_listed_only_inside_the_block():
    before = world.findings("R1.2", "LS-01")
    f = [{"key": "k", "ls": ["LS-01"], "index": 5, "planning": {"LS-01": {"p_on": 1e-3, "p_off": 0.0, "parent": 1, "mult": {"9": 0.3}}}}]
    p = strategy.planning_block("R1.2", "LS-01", f, 0.9)
    assert (p.factor_names[5], p.p_on[5], p.p_off[5], p.parent[5], p.mult[5, 9], p.p_cap[5]) == ("k", 1e-3, 0.0, 1, 0.3, 0.9)
    assert world.findings("R1.2", "LS-01") == before


# ---- tail families ------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("family, shape", [("normal", 0.0), ("t", 0.2), ("t", 0.01), ("gpd", 0.15), ("gpd", -0.12)])
def test_density_survival_and_derivatives(family, shape):
    T = np.array([-3.0, -0.5, 0.7, 1.6, 1.7, 2.5, 3.9])
    h = 1e-5
    f, by_t, by_shape = cr.log_density(family, shape, T, 0.05)
    assert np.allclose(by_t, (cr.log_density(family, shape, T + h, 0.05)[0] - cr.log_density(family, shape, T - h, 0.05)[0]) / (2 * h), atol=1e-4)
    S, dens, Ss = cr.survival(family, shape, T, 0.05)
    assert np.allclose(dens, np.exp(f)) and np.allclose(dens, -(cr.survival(family, shape, T + h, 0.05)[0] - cr.survival(family, shape, T - h, 0.05)[0]) / (2 * h), rtol=1e-3)
    if family != "normal":
        assert np.allclose(by_shape, (cr.log_density(family, shape + h, T, 0.05)[0] - cr.log_density(family, shape - h, T, 0.05)[0]) / (2 * h), rtol=1e-3, atol=1e-5)
        assert np.allclose(Ss, (cr.survival(family, shape + h, T, 0.05)[0] - cr.survival(family, shape - h, T, 0.05)[0]) / (2 * h), rtol=5e-3, atol=1e-6)


def test_survival_is_the_tail_of_the_world_tables():
    u = np.array([-4.5, -3.0, -1.0, 0.5])
    for spec, family, shape in (({"family": "t", "nu": 5}, "t", 0.2), ({"family": "gpd", "xi": 0.1, "tail": 0.05, "side": "low"}, "gpd", 0.1)):
        z = np.interp(u, np.linspace(-9, 9, 3601), world.line_table(spec))
        assert np.allclose(cr.survival(family, shape, -z, 0.05)[0], [0.5 * math.erfc(-v / math.sqrt(2)) for v in u], rtol=2e-3)


# ---- estimation -------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ls", ["LS-01", "LS-02", "LS-07"])
def test_estimates_are_within_four_sigma_of_the_toy_truth(plan, toy_logs, ls):
    e, w = cr.estimate(toy_logs[ls], ls, "R1.1", plan), deviating()["ls"]
    truth = twin.params("R1.1", ls, w.get(ls, {}).get("set", {}) | {})
    p = e.block("t" if ls != "LS-07" else "normal")
    for names, cov in e.blocks:
        for name, sd in zip(names, np.sqrt(np.diag(cov))):
            kind, i, *more = name
            log = truth.vtype[i] == 2 if kind in ("loc", "scale", "mult") else False
            got, want = {"loc": lambda: (p.p1[i], truth.p1[i]), "scale": lambda: (p.p2[i], truth.p2[i]), "mult": lambda: (p.mult[more[0], i], truth.mult[more[0], i]),
                         "p_on": lambda: (p.p_on[i], truth.p_on[i]), "p_off": lambda: (p.p_off[i], truth.p_off[i]),
                         "corr": lambda: ((p.chol @ p.chol.T)[i, more[0]], (truth.chol @ truth.chol.T)[i, more[0]])}[kind]()
            error = math.log(got / want) if kind in ("scale", "mult") or (kind == "loc" and log) else got - want
            assert abs(error) < 4.5 * sd, (name, got, want, sd)
    if ls != "LS-07":
        fit = e.tails["t"]
        want = {("mu",): math.log(truth.p1[LINE]), ("beta",): truth.beta, ("sigma",): math.log(truth.p2[LINE]), ("shape",): 1 / 6}
        want |= {n: math.log(truth.mult[n[1], LINE]) for n in fit.names if n[0] == "mult"}
        assert e.best == "t" and fit.p_value > 1e-3
        for n, v, sd in zip(fit.names, fit.theta, np.sqrt(np.diag(fit.cov))):
            assert abs(v - want[n]) < 4.5 * sd, (n, v, want[n], sd)
        assert e.tails["normal"].p_value < 1e-6          # the data can tell a t tail with 6 degrees of freedom from a normal one


def test_recognition_is_counted(plan, toy_logs):
    e = cr.estimate(toy_logs["LS-02"], "LS-02", "R1.1", plan)
    for f, design in ((1, 0.97), (3, 0.99), (4, 0.97)):
        hits, trials = e.exact["recognition"][f]
        assert trials > 5_000 and abs(hits / trials - design) < 5 * math.sqrt(design * (1 - design) / trials)


# ---- line integration --------------------------------------------------------------------------------------------------------------------------

def test_line_integration_equals_the_kernel_function(plan):
    """Same rows, same block: cells of ln x9 against kernels.line_integral."""
    for ls in ("LS-01", "LS-05"):
        e, r = cr.planning_estimates(plan, ls), cr.rows(plan, ls)
        z = cr._ln_density(r.p, r.y, r.F)[1]
        U = np.column_stack([np.linalg.solve(r.p.chol[:9, :9], z.T).T, np.zeros(len(z))])
        h = kernels.line_integral(r.p, U, r.F, r.C, grid=1601)
        w, mine = np.exp(r.ln_w + cr._ln_factors(r.p, r.F, r.C)), cr.integrate(r, e, "normal")
        for t in TIERS:
            assert mine.q[f"p_{t}"] == pytest.approx(float(w @ h[f"p_{t}"]), rel=0.01)


def test_line_integration_agrees_with_random_simulation(plan, toy_logs):
    """At estimates that differ from the planning block on which the rows were drawn."""
    for ls, n in (("LS-02", 8_000_000), ("LS-07", 1_000_000)):
        e = cr.estimate(toy_logs[ls], ls, "R1.1", plan)
        i, m = cr.integrate(cr.rows(plan, ls), e, e.best), kernels.run_mc(e.block(), n, 5)
        error = math.hypot(math.sqrt(m.sum_serious2) / n, i.se["p_serious"])
        assert abs(i.q["p_serious"] - m.sum_serious / n) < 4 * error and error < 0.15 * i.q["p_serious"]


def test_recognition_that_fails_with_detection(plan):
    """dependent=True against crude simulation in which the cap is missed exactly in the worst share of ln x9."""
    e, r = cr.planning_estimates(plan, "LS-02"), cr.rows(plan, "LS-02")
    p, i = e.block(), cr.integrate(r, e, "normal", dependent=True)
    U, F, _ = kernels.sample(p, 6_000_000, 8)
    u = np.array([-math.inf if q == 0 else cr.ndtri(1 - q) for q in p.p_cap])
    h = kernels.eval_u(p, U, F, F & (p.cap_f < p.hi[0]) & (U[:, 9:] > u))["p_serious"]
    assert abs(i.q["p_serious"] - h.mean()) < 4 * math.hypot(h.std() / math.sqrt(len(h)), i.se["p_serious"])


def far_world(ls, k):
    """Toy numbers of one scenario: medians 3 to 10 % off in random directions, spreads 5 to 20 % wider, D multipliers x 0.93, nu 5, speed
    effect 0.1 (k = 1), or twice as far with nu 4 (k = 2); variable 9 always toward danger."""
    rng, q, high, v = np.random.default_rng([1, int(ls[3:])]), twin.prior(ls), cr.side_of(ls) > 0, {}
    for i, s in q["vars"].items():
        if s["type"] in ("normal", "lognormal"):
            off, up = 1 + k * rng.uniform(0.03, 0.10), rng.random() < 0.5
            up = high if i == LINE else up
            v[i] = {"p1": s["p1"] * (off if up else 1 / off), "p2": s["p2"] * (1 + k * rng.uniform(0.05, 0.20))}
    worse = {f: {"mult": {LINE: x["mult"][LINE] * (0.93 ** (-k if high else k))}} for f, x in q["factors"].items() if LINE in x.get("mult", {})}
    d = world.load_ls()[ls]
    speed = {"beta": 0.1 * k} if d["speed_policy"] and d["kernel"] in (1, 3) else {}
    return world.merge(q, {"vars": v, "factors": worse, "line": {"nu": {1: 5, 2: 4}[k]}, **speed}) | {"line": {"family": "t", "nu": {1: 5, 2: 4}[k]}}


def exact_estimates(ls, n):
    """An Estimates object that holds exactly these numbers."""
    for f, c in world.speed_policy("R1.1", ls).get("p_cap", {}).items():
        n["factors"][f]["p_cap"] = c
    fs = [f for f in n["factors"] if LINE in n["factors"][f].get("mult", {})]
    names = (("mu",), *(("mult", f) for f in fs), ("beta",), ("sigma",), ("shape",))
    line = n["vars"][LINE]
    theta = np.r_[math.log(line["p1"]), [math.log(n["factors"][f]["mult"][LINE]) for f in fs], n.get("beta", 0.0), math.log(line["p2"]), 1 / n["line"]["nu"]]
    numbers = {"vars": n["vars"], "factors": {f: {**x, "mult": dict(x.get("mult", {}))} for f, x in n["factors"].items()}, "corr": n["corr"]}
    return cr.Estimates(ls, "R1.1", numbers, (), {"t": cr.Tail("t", names, theta, None, 0.0, 1.0, [])}, cr.side_of(ls), 0.05, 1, {})


@pytest.mark.heavy
@pytest.mark.parametrize("ls, n", [("LS-01", 60_000_000), ("LS-02", 60_000_000), ("LS-04", 250_000_000), ("LS-05", 20_000_000)])
def test_rows_agree_with_the_simulation_in_far_worlds(plan, monkeypatch, ls, n):
    """The frozen rule (|z| <= 4 or 10 %) with the full number of rows, in two worlds that differ from the planning twin in every number."""
    monkeypatch.setattr(cr, "CANDIDATES", 100_000)
    monkeypatch.setattr(cr, "KEPT", 10_000)
    monkeypatch.setattr(cr, "_POOLS", {})
    for k in (1, 2):
        e = exact_estimates(ls, far_world(ls, k))
        i, m = cr.integrate(cr.rows(plan, ls), e, "t"), kernels.run_mc(e.block(), n // k**2, 11)
        q = m.sum_serious / m.n
        z = (i.q["p_serious"] - q) / math.hypot(math.sqrt(m.sum_serious2) / m.n, i.se["p_serious"])
        assert abs(z) <= 4 or abs(i.q["p_serious"] / q - 1) <= 0.10, (k, i.q["p_serious"] / q, z)
        assert k == 2 or i.se["p_serious"] < 0.08 * q, i.se["p_serious"] / q


def test_gradient_of_ln_q_equals_a_difference_quotient(plan, toy_logs):
    """The likelihood-ratio derivative against q computed again at shifted parameters (same rows)."""
    ls = "LS-01"
    e, r = cr.estimate(toy_logs[ls], ls, "R1.1", plan), cr.rows(plan, ls)
    base = cr.integrate(r, e, "t")
    names = (("loc", 0), ("scale", 7), ("mult", 7, 1), ("p_on", 0), ("corr", 3, 8))
    g = base.row["p_serious"] @ cr._scores(e.block("t"), r, names) / base.q["p_serious"]
    for name, v in zip(names, g):
        h, q = 1e-3, []
        for sign in (1, -1):
            n = world.merge(e.numbers, {})
            if name[0] == "loc":
                n["vars"][0]["p1"] += sign * h
            elif name[0] == "scale":
                n["vars"][7]["p2"] *= math.exp(sign * h)
            elif name[0] == "mult":
                n["factors"][1]["mult"][7] *= math.exp(sign * h)
            elif name[0] == "p_on":
                n["factors"][0]["p_on"] += sign * h
                n["factors"][0]["p_off"] += sign * h
            else:
                n["corr"] = [[i, j, rho + sign * h] for i, j, rho in n["corr"]]
            q.append(cr.integrate(r, dataclasses.replace(e, numbers=n), "t").q["p_serious"])
        assert v == pytest.approx(math.log(q[0] / q[1]) / (2 * h), rel=0.03, abs=0.02), name
    fit = e.tails["t"]
    for k, name in enumerate(fit.names):
        q, h = [], 1e-3 if name[0] != "shape" else 2e-3
        for sign in (1, -1):
            theta = fit.theta.copy()
            theta[k] += sign * h
            q.append(cr.integrate(r, dataclasses.replace(e, tails={"t": dataclasses.replace(fit, theta=theta)}), "t").q["p_serious"])
        want = math.log(q[0] / q[1]) / (2 * h)
        c, s, sh = (x.sum() / base.q["p_serious"] for x in base.by["p_serious"])
        got = {"mu": c, "sigma": s, "shape": sh, "beta": base.by["p_serious"][0] @ np.log(r.x[:, 0] / 10) / base.q["p_serious"]}.get(name[0])
        if got is None:
            got = base.by["p_serious"][0] @ r.F[:, name[1]] / base.q["p_serious"]
        assert got == pytest.approx(want, rel=0.03, abs=0.05), name


@pytest.mark.heavy
def test_delta_method_against_a_parametric_bootstrap(plan):
    """Spread of ln q over 40 independent drives in the world of the prior against the delta method in each of them. The recognition
    rate is held at its true value: its error is covered by exact bounds, not by the delta method."""
    ls, r, spread, claimed = "LS-01", cr.rows(plan, "LS-01"), [], []
    for s in range(40):
        e = cr.estimate(nature.drive("R1.1", 60_000, 40_000 + s, PRIOR)[ls], ls, "R1.1", plan)
        e = dataclasses.replace(e, numbers=world.merge(e.numbers, {"factors": {1: {"p_cap": 0.97}}}))
        i = cr.integrate(r, e, "normal")
        spread.append(math.log(i.q["p_serious"]))
        claimed.append(math.sqrt(sum(cr.ln_q_variance(r, e, "normal", i, "serious").values())))
    ratio = np.std(spread, ddof=1) / np.mean(claimed)
    assert 0.7 < ratio < 1.35, ratio                     # 40 drives: the spread itself is known to about 11 %


# ---- proving ground ------------------------------------------------------------------------------------------------------------------------------

def test_paired_runs_are_split_and_pass_when_the_twin_is_right(plan, toy_logs):
    half = cr.split(plan)
    c = cr.cases(plan)
    assert half.sum() == 120 and len(half) == 240 and all((half & (c["ls"] == ls)).sum() == 24 for ls in plan["proving_ground"]["scenarios"])
    est = {ls: cr.estimate(toy_logs[ls], ls, "R1.1", plan) for ls in plan["proving_ground"]["scenarios"]}
    corrected, offset, evidence = cr.paired_runs(est, plan, deviating())
    assert evidence["passed"] and evidence["runs"] == {"correct": 120, "test": 120} and set(offset) == set(est)
    # a twin that ignores the wet markings fails before the correction and is repaired by it
    wrong = {ls: dataclasses.replace(e, numbers=world.merge(e.numbers, {"factors": {1: {"mult": {7: e.numbers["factors"][1]["mult"][7] * 1.12}}}})) if ls in ("LS-01", "LS-02") else e
             for ls, e in est.items()}
    fixed, _, again = cr.paired_runs(wrong, plan, deviating())
    assert again["passed"] and again["correction"]["zebra crossing"]["deceleration wet"]["mean"] == pytest.approx(-math.log(1.12), abs=0.03)
    assert fixed["LS-01"].numbers["factors"][1]["mult"][7] == pytest.approx(0.67, rel=0.03)


def test_unused_arrays_have_the_contract_shape(plan):
    c = cr.cases(plan)
    assert c["case"].shape == (240, NVAR) and c["factors"].shape == (240, NFAC)
