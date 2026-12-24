"""World API: definitions + numbers -> LSParams, line tables, speed policy, twin."""
import copy
import math
import re
from dataclasses import replace

import numpy as np
import pytest
from scipy import stats

from rx1 import kernels, twin, world
from rx1.contracts import LINE, LINE_U, NFAC, NVAR, Injury, Kernel, VType

LS = sorted(world.load_ls())
DEFS = world.load_ls()


def numbers(ls="LS-01", **over):
    return world.merge(twin.prior(ls), over)

@pytest.fixture
def no_finds(monkeypatch):
    """The list of finds as it was before the official run, which fills rx1/params/findings.yaml."""
    monkeypatch.setattr(world, "findings", lambda release, ls: [])


# ---- definitions, prior and releases fit together ------------------------------------------------------------

@pytest.mark.parametrize("release", world.RELEASES)
@pytest.mark.parametrize("ls", LS)
def test_every_ls_and_release_round_trip(ls, release, no_finds):
    d, n, p = DEFS[ls], twin.prior(ls), twin.params(release, ls)
    assert (p.ls, p.kernel, p.injury) == (ls, Kernel(d["kernel"]), Injury[d["injury"]])
    assert p.L_e == d["L_e"] and p.L_p == d.get("L_p", 0.0) and p.hb_event == (d["mode"] == "hb_event")
    for i, v in d["variables"].items():
        assert p.hi[i] == v["hi"]
        assert p.lo[i] == v["lo"] or (v["lo"] == 0 and 0 < p.lo[i] <= 1e-3)
        if v["used"]:
            assert (VType(p.vtype[i]).name.lower(), p.p1[i]) == (n["vars"][i]["type"], n["vars"][i]["p1"])
        else:
            assert (p.vtype[i], p.p1[i]) == (VType.CONST, 1.0)
    for f, v in d["factors"].items():
        if v["name"] == "reserved":
            assert p.p_on[f] == p.p_off[f] == 0 and p.factor_names[f] == ""
        else:
            assert p.factor_names[f] == v["name"] and p.p_on[f] == n["factors"][f]["p_on"]
            assert p.parent[f] == (-1 if v["parent"] is None else v["parent"])
    assert p.hidden == () and p.line_table is None and p.beta == 0
    out = kernels.eval_u(p, *kernels.sample(p, 2000, 1))                # the kernel accepts the block
    assert np.isfinite(out["g"]).all()


@pytest.mark.parametrize("ls", LS)
def test_prior_follows_the_work_product(ls):
    """lam = lam_plan, no model-form extras, multipliers only on the variables and in the direction of `affects`."""
    n, d = twin.prior(ls), DEFS[ls]
    assert n["lam"] == d["lam_plan"]["value"] and n["line"] == {"family": "normal"} and n["beta"] == 0 and n["cluster"] == math.inf
    assert "label" in n
    for f, v in n["factors"].items():
        assert set(v.get("mult", {})) == set(d["factors"][f]["affects"]), f
        for i, m in v["mult"].items():
            assert (m < 1) == (d["factors"][f]["affects"][i] == "down"), (f, i, m)


def test_policy_values_are_inside_the_design_ranges():
    measures = world.read_yaml(world.WORKPRODUCTS / "cl08_measures.yaml")["measures"]
    kmh = {m: [v / 3.6 for v in measures[m]["design_range"]["cap_kmh"]] for m in measures}
    allowed = {}
    for m, e in measures.items():
        for a in e["acts_on"]:
            allowed[a["ls"], a.get("factor", a["policy"])] = (kmh[m], e["release"])
    seen = set()
    for release in world.RELEASES:
        for ls in LS:
            p = world.speed_policy(release, ls)
            assert p["cap"] is None                                    # a fixed cap was considered and not chosen
            caps = {**p.get("cap_f", {}), **({"cap_novelty": p["novelty_cap"]} if "novelty_cap" in p else {})}
            for f, v in caps.items():
                (a, b), first = allowed[ls, f]
                assert a <= v <= b and release >= first
                seen.add((release, ls, f))
    want = {(r, *k) for k, (_, first) in allowed.items() for r in world.RELEASES if r >= first}
    assert seen == want


# ---- merge ---------------------------------------------------------------------------------------------------

def test_merge_is_deep_and_does_not_mutate():
    a = {"x": {"y": 1, "z": [1, 2]}, "w": 0}
    b = {"x": {"z": [3]}, "v": {"k": 1}}
    a0, b0 = copy.deepcopy(a), copy.deepcopy(b)
    c = world.merge(a, b)
    assert c == {"x": {"y": 1, "z": [3]}, "w": 0, "v": {"k": 1}}
    c["x"]["z"].append(9)
    c["v"]["k"] = 2
    assert a == a0 and b == b0


def test_callers_cannot_change_the_files():
    twin.prior("LS-01")["vars"][0]["p1"] = -1
    world.load_ls()["LS-01"]["factors"].clear()
    assert twin.prior("LS-01")["vars"][0]["p1"] > 0 and world.load_ls()["LS-01"]["factors"]


# ---- errors --------------------------------------------------------------------------------------------------

BAD = {
    "unknown key": dict(speed=1),
    "unknown variable": dict(vars={10: {"type": "const", "p1": 1}}),
    "string index": dict(vars={"0": {"type": "const", "p1": 9}}),
    "unknown key in variable": dict(vars={0: {"p3": 1}}),
    "unknown type": dict(vars={0: {"type": "gamma"}}),
    "median above range": dict(vars={0: {"p1": 99.0}}),
    "median below range": dict(vars={0: {"p1": 0.1}}),
    "spread": dict(vars={0: {"p2": 0.0}}),
    "not a number": dict(vars={0: {"p1": float("nan")}}),
    "uniform upper end": dict(vars={1: {"type": "uniform", "p1": 20.0, "p2": 500.0}}),
    "line variable not lognormal": dict(vars={9: {"type": "normal", "p1": 70.0, "p2": 5.0}}),
    "probability": dict(factors={0: {"p_on": 1.2}}),
    "reserved factor": dict(factors={5: {"p_on": 0.1}}),
    "unknown key in factor": dict(factors={0: {"p": 0.5}}),
    "recognition rate": dict(factors={0: {"p_cap": 1.5}}),
    "parent after child": dict(factors={0: {"parent": 1}}),
    "multiplier": dict(factors={0: {"mult": {9: 0.0}}}),
    "multiplier index": dict(factors={0: {"mult": {10: 0.5}}}),
    "correlation with line": dict(corr=[[0, 9, 0.3]]),
    "correlation size": dict(corr=[[0, 1, 1.0]]),
    "correlation twice": dict(corr=[[0, 1, 0.3], [1, 0, 0.2]]),
    "not positive definite": dict(corr=[[0, 1, 0.9], [1, 2, 0.9], [0, 2, -0.9]]),
    "line family": dict(line={"family": "cauchy"}),
    "line key": dict(line={"family": "normal", "nu": 5}),
    "rate": dict(lam=0.0),
    "rate without release": dict(lam={"R1.1": 1.0}),
    "cluster": dict(cluster=0.0),
    "beta": dict(beta=float("inf")),
}


@pytest.mark.parametrize("what", BAD)
def test_bad_numbers_raise(what):
    with pytest.raises(ValueError):
        world.build(DEFS["LS-01"], "R1.0", numbers(**BAD[what]))


def test_missing_numbers_raise():
    for part, i in (("vars", 0), ("factors", 0)):
        n = numbers()
        del n[part][i]
        with pytest.raises(ValueError):
            world.build(DEFS["LS-01"], "R1.0", n)


def test_other_structural_errors():
    with pytest.raises(ValueError, match="unknown release"):
        world.build(DEFS["LS-01"], "R9.9", numbers())
    with pytest.raises(ValueError, match="unused"):
        world.build(DEFS["LS-05"], "R1.0", numbers("LS-05", factors={0: {"mult": {4: 0.5}}}))
    with pytest.raises(ValueError, match="beta"):                       # variable 0 is the speed of another driver
        world.build(DEFS["LS-10"], "R1.0", numbers("LS-10", beta=0.1))
    with pytest.raises(ValueError, match="exactly one"):
        world.build(DEFS["LS-02"], "R1.0", numbers("LS-02", factors={4: {"p_off": 0.5}}))
    for policy in ({"cap": 99.0}, {"cap": 0.5}, {"cap_f": {1: 8.0}}, {"cap_f": {5: 8.0}, "p_cap": {5: 1.0}}, {"speed": 3.0},
                   {"cap_f": {1: 8.0}, "p_cap": {1: 1.5}}):
        with pytest.raises(ValueError):
            world.build(DEFS["LS-01"], "R1.0", numbers(), policy)
    with pytest.raises(ValueError, match="speed policy"):
        world.build(DEFS["LS-10"], "R1.0", numbers("LS-10"), {"cap": 10.0})


def test_lower_limits_must_be_positive():
    d = copy.deepcopy(DEFS["LS-01"])
    d["variables"][3]["lo"] = 0.0                                       # a speed
    with pytest.raises(ValueError, match="lo must be > 0"):
        world.build(d, "R1.0", numbers())


# ---- line tables ---------------------------------------------------------------------------------------------

@pytest.mark.parametrize("spec", [{"family": "t", "nu": 3.5}, {"family": "t", "nu": 6}, {"family": "t", "nu": 30}])
def test_t_table_has_mean_0_variance_1_and_the_right_quantiles(spec):
    z = world.line_table(spec)
    w = np.exp(-LINE_U**2 / 2)
    w /= w.sum()
    assert abs((w * z).sum()) < 1e-9
    assert (w * z * z).sum() == pytest.approx(1.0, abs=0.02 if spec["nu"] < 4 else 2e-3)      # nu = 3.5: slow tail
    assert np.all(np.diff(z) > 0) and np.isfinite(z).all()
    nu, u = spec["nu"], np.array([-4.0, -2.0, 0.0, 1.0, 5.0])
    p = stats.t.cdf(np.interp(u, LINE_U, z) * math.sqrt(nu / (nu - 2)), nu)
    assert p == pytest.approx(stats.norm.cdf(u), rel=1e-3)


@pytest.mark.parametrize("xi", [-0.2, 0.0, 0.15, 0.4])
def test_gpd_table(xi):
    tail = 0.05
    low = world.line_table({"family": "gpd", "xi": xi, "tail": tail, "side": "low"})
    high = world.line_table({"family": "gpd", "xi": xi, "tail": tail, "side": "high"})
    assert np.array_equal(high, -low[::-1]) and np.all(np.diff(low) > 0)
    z0 = stats.norm.ppf(tail)
    body = LINE_U > z0
    assert np.array_equal(low[body], LINE_U[body])
    s = tail / stats.norm.pdf(z0)                                       # density continuous at the threshold
    for p in (1e-2, 1e-4, 1e-8):
        z = np.interp(stats.norm.ppf(p), LINE_U, low)
        assert tail * stats.genpareto.sf(z0 - z, xi, scale=s) == pytest.approx(p, rel=2e-3)


def test_line_table_reaches_the_kernel_and_normal_is_the_identity():
    assert world.line_table({"family": "normal"}) is None and world.line_table(None) is None
    p = twin.params("R1.0", "LS-01", {"line": {"family": "t", "nu": 4}, "factors": {f: {"p_on": 0.0} for f in range(5)}})
    U, F, C = kernels.sample(p, 1000, 3)
    z = np.interp(U[:, LINE], LINE_U, p.line_table)
    want = np.clip(p.p1[LINE] * np.exp(p.p2[LINE] * z), p.lo[LINE], p.hi[LINE])
    assert kernels.eval_u(p, U, F, C)["x"][:, LINE] == pytest.approx(want, rel=1e-9)


@pytest.mark.parametrize("spec", [{"family": "t", "nu": 2}, {"family": "t"}, {"family": "gpd", "xi": 0.1, "tail": 0.05},
                                  {"family": "gpd", "xi": 0.7, "tail": 0.05, "side": "low"},
                                  {"family": "gpd", "xi": 0.1, "tail": 0.6, "side": "low"},
                                  {"family": "gpd", "xi": 0.1, "tail": 0.05, "side": "left"}])
def test_bad_line_specs(spec):
    with pytest.raises(ValueError):
        world.line_table(spec)


# ---- correlation, policy, final variables --------------------------------------------------------------------

def test_correlation_and_independent_line_variable():
    p = twin.params("R1.0", "LS-01", {"corr": [[0, 1, 0.4], [3, 8, -0.3]]})
    r = p.chol @ p.chol.T
    assert r[0, 1] == pytest.approx(0.4) and r[8, 3] == pytest.approx(-0.3) and np.allclose(np.diag(r), 1)
    assert np.array_equal(p.chol[LINE], np.eye(NVAR)[LINE])


def test_caps_lower_the_speed():
    n, d = numbers(), DEFS["LS-01"]
    free = world.build(d, "R1.0", n, {"cap": None})
    assert free.cap == d["variables"][0]["hi"]
    U, F, C = kernels.sample(free, 5000, 1)
    v = kernels.eval_u(free, U, F, C)["x"][:, 0]
    capped = kernels.eval_u(world.build(d, "R1.0", n, {"cap": 5.0}), U, F, C)["x"][:, 0]
    assert np.array_equal(capped, np.minimum(v, 5.0)) and (v > 5.0).any()
    p = world.build(d, "R1.0", n, {"cap": None, "cap_f": {1: 5.0}, "p_cap": {1: 0.5}})
    U, F, C = kernels.sample(p, 5000, 1)
    v = kernels.eval_u(p, U, F, C)["x"][:, 0]
    assert v[F[:, 1] & C[:, 1]].max() <= 5.0 < v[F[:, 1] & ~C[:, 1]].max()


@pytest.mark.parametrize("ls", LS)
def test_final_x_is_the_rule_of_the_kernel(ls):
    over = {"beta": 0.2} if DEFS[ls]["speed_policy"] and Kernel(DEFS[ls]["kernel"]) in world.SPEED_IN_D else {}
    p = twin.params("R1.1", ls, over)
    U, F, C = kernels.sample(p, 3000, 2)
    z = U @ p.chol.T
    value = {VType.CONST: lambda i: np.full(len(U), p.p1[i]), VType.NORMAL: lambda i: p.p1[i] + p.p2[i] * z[:, i],
             VType.LOGNORMAL: lambda i: p.p1[i] * np.exp(p.p2[i] * z[:, i]),
             VType.UNIFORM: lambda i: p.p1[i] + (p.p2[i] - p.p1[i]) * stats.norm.cdf(z[:, i])}
    values = np.column_stack([value[VType(t)](i) for i, t in enumerate(p.vtype)])
    assert world.final_x(p, values, F, C) == pytest.approx(kernels.eval_u(p, U, F, C)["x"], rel=1e-9)


# ---- twin ----------------------------------------------------------------------------------------------------

def book(monkeypatch, tmp_path, text):
    for name in ("twin_prior.yaml", "releases.yaml"):
        (tmp_path / name).write_text((world.PARAMS / name).read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "findings.yaml").write_text(text)
    monkeypatch.setattr(world, "PARAMS", tmp_path)


def test_estimates_override_the_prior():
    p = twin.params("R1.0", "LS-09", {"vars": {9: {"p1": 77.0}}, "factors": {1: {"mult": {7: 0.61}}}, "beta": 0.1})
    q = twin.params("R1.0", "LS-09")
    assert p.p1[9] == 77.0 and p.p2[9] == q.p2[9] and p.mult[1, 7] == 0.61 and p.mult[1, 9] == q.mult[1, 9] and p.beta == 0.1


def test_a_measured_recognition_rate_replaces_the_design_value():
    est = {"factors": {3: {"p_cap": 0.9}}}
    a, b = twin.params("R1.1", "LS-02"), twin.params("R1.1", "LS-02", est)
    assert b.p_cap[3] == 0.9 != a.p_cap[3] and np.array_equal(np.delete(a.p_cap, 3), np.delete(b.p_cap, 3))
    assert np.array_equal(a.cap_f, b.cap_f) and not twin.params("R1.0", "LS-02", est).p_cap.any()      # no cap, no effect


def test_a_finding_needs_numbers_and_becomes_a_listed_factor(monkeypatch, tmp_path):
    book(monkeypatch, tmp_path, "R1.2: [{key: toy_key, ls: [LS-01, LS-02], index: 6}]")
    assert twin.params("R1.1", "LS-01").factor_names[6] == "" and twin.params("R1.2", "LS-03").factor_names[6] == ""
    with pytest.raises(ValueError, match="toy_key"):
        twin.params("R1.2", "LS-01")
    est = {"factors": {6: {"p_on": 0.01, "p_off": 0.0, "parent": 1, "mult": {9: 0.5}}}}
    p = twin.params("R1.2", "LS-01", est)
    cap = world.speed_policy("R1.2", "LS-01")["finding_measure"]["cap"]
    assert (p.factor_names[6], p.parent[6], p.p_on[6], p.mult[6, 9], p.cap_f[6]) == ("toy_key", 1, 0.01, 0.5, cap)
    assert p.p_cap[6] == 0.0                                            # no credit without a measured recognition rate
    est["factors"][6]["p_cap"] = 0.9
    assert twin.params("R1.2", "LS-01", est).p_cap[6] == 0.9 and est["factors"][6]["p_cap"] == 0.9
    with pytest.raises(ValueError):
        twin.params("R1.1", "LS-01", est)                               # not listed yet


def test_bad_findings(monkeypatch, tmp_path):
    for text in ("R1.2: [{key: a, ls: [LS-01], index: 6, extra: 1}]", "R1.2: [{key: a, ls: [LS-01]}]", "R2: []",
                 "R1.2: [{key: a, ls: [LS-01], index: 6}, {key: b, ls: [LS-01], index: 6}]"):
        book(monkeypatch, tmp_path, text)
        with pytest.raises(ValueError):
            world.findings("R1.2", "LS-01")


def test_twin_takes_no_credit_for_the_novelty_cap(no_finds):
    """SPEC 4: detector and novelty monitor can fail together."""
    for ls in ("LS-01", "LS-02", "LS-03"):
        assert "novelty_cap" in world.speed_policy("R1.2", ls)
        a, b = twin.params("R1.2", ls), twin.params("R1.1", ls)
        assert np.array_equal(a.cap_f, b.cap_f) and np.array_equal(a.p_cap, b.p_cap) and a.cap == b.cap


@pytest.mark.parametrize("ls", LS)
def test_residuals_against_the_prior(ls):
    """r9 is standard normal in the prior itself; rg vanishes when the system variables are at their medians."""
    p = twin.params("R1.0", ls)
    U, F, C = kernels.sample(p, 200_000, 4)
    o = kernels.eval_u(p, U, F, C)
    r9, rg = twin.residuals(ls, o["x"], F, o["g"])
    inside = (o["x"][:, LINE] > p.lo[LINE]) & (o["x"][:, LINE] < p.hi[LINE])
    assert r9[inside] == pytest.approx(U[inside, LINE], abs=1e-9)
    system = list(twin.SYSTEM_VARIABLES[p.kernel])
    values = p.p1 * np.ones((1000, 1))
    for i in range(NVAR):
        if i not in system:
            values[:, i] = o["x"][:1000, i]
    q = np.ones((NFAC, NVAR))
    q[:, system] = p.mult[:, system]
    x = world.final_x(replace(p, mult=q), values, F[:1000], C[:1000])
    g = kernels.eval_x(p, x)["g"]
    assert twin.residuals(ls, x, F[:1000], g)[1] == pytest.approx(0, abs=1e-9)


def test_twin_and_world_do_not_know_the_audit_package():
    for name in ("twin.py", "world.py"):
        text = (world.PARAMS.parent / name).read_text(encoding="utf-8")
        assert not re.search(r"rx1[./]audit|from\s+\.*audit|import\s+audit|nature\.yaml", text), name


@pytest.mark.parametrize("ls", ["LS-01", "LS-03", "LS-04", "LS-09"])
def test_margin_residual_sees_longer_braking(ls):
    """R-10: rg is divided by its spread and keeps the logged x9, so that weak braking is not hidden by the spread of D."""
    p = twin.params("R1.0", ls)
    U, F, C = kernels.sample(p, 200_000, 11)
    x = kernels.eval_u(p, U, F, C)["x"]
    weak = x.copy()
    weak[:, 7] = np.maximum(weak[:, 7] * 0.45, p.lo[7])
    g, g_weak = kernels.eval_x(p, x)["g"], kernels.eval_x(p, weak)["g"]
    rg, rg_weak = twin.residuals(ls, x, F, g)[1], twin.residuals(ls, weak, F, g_weak)[1]
    level = np.quantile(rg, 1e-3)
    hit = g - g_weak > 1.0
    assert hit.any() and np.mean(rg_weak[hit] < level) > 0.8
