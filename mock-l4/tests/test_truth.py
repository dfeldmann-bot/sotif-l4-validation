"""Truth layer: estimator against closed forms and brute force, cache, freeze, random worlds. No value of the truth here."""
import json
import shutil
from dataclasses import replace

import numpy as np
import pytest
from scipy.stats import norm

from rx1 import kernels, twin, world as definitions
from rx1.audit import nature_params, truth
from rx1.contracts import LINE, NFAC, NVAR, VType

FROZEN = truth.CACHE.with_name("FROZEN.json")


def constant(p, **keep):
    """The block with every variable constant except those named in keep = {x9: (type, p1, p2)}."""
    vtype, p1, p2 = np.zeros(NVAR, np.int32), p.p1.copy(), np.zeros(NVAR)
    vtype[LINE], p2[LINE] = VType.LOGNORMAL, p.p2[LINE]
    for name, (t, a, b) in keep.items():
        i = int(name[1:])
        vtype[i], p1[i], p2[i] = t, a, b
    return replace(p, vtype=vtype, p1=p1, p2=p2, chol=np.eye(NVAR))


def test_strata_are_the_joint_distribution_of_factors_and_lowest_cap():
    p = twin.params("R1.1", "LS-02")
    P, F, C = truth.strata(p)
    assert P.sum() == pytest.approx(1, abs=1e-12) and not (C & ~F).any()
    assert P[F[:, 3]].sum() == pytest.approx(0.8) and not (F[:, 3] & F[:, 4]).any()
    _, Fs, Cs = kernels.sample(p, 400_000, 5)
    cap = lambda f, c: np.where(f & c, p.cap_f, np.inf).min(1)
    a, b = cap(F, C), cap(Fs, Cs)
    for level in np.unique(a):
        share = P[a == level].sum()
        assert abs((b == level).mean() - share) < 5 * np.sqrt(share * (1 - share) / 400_000)


def test_closed_form_with_factors_cap_and_presence():
    """K4 with constants except presence and t_c: collision if the partner is there and t_c exceeds a fixed time."""
    p = constant(twin.params("R1.0", "LS-08"), x5=(VType.NORMAL, -2.1, 1.0), x9=(VType.LOGNORMAL, 0.7, 0.28))
    p = replace(p, p_on=np.r_[0.3, 0.2, np.zeros(6)], p_off=np.r_[0.3, 0.05, np.zeros(6)], parent=np.r_[-1, 0, -np.ones(6)].astype(np.int32),
                mult=np.vstack([np.r_[np.ones(9), 1.5], np.r_[np.ones(9), 1.3], np.ones((6, NVAR))]),
                cap_f=np.r_[5.0, np.full(7, p.hi[0])], p_cap=np.r_[0.9, np.zeros(7)])
    limit = (p.p1[1] - 0.5 - p.p1[2] ** 2 / (2 * p.p1[3])) / p.p1[2]
    P, F, C = truth.strata(p)
    coll = norm.sf(2.1) * norm.sf(np.log(limit / (0.7 * np.where(F[:, 0], 1.5, 1) * np.where(F[:, 1], 1.3, 1))) / 0.28)
    speed = np.where(C[:, 0], 5.0, p.p1[0])
    x = np.tile(p.p1, (len(P), 1))
    x[:, 0], x[:, 5], x[:, 9] = speed, 1.0, 9.0
    harm = kernels.eval_x(p, x)
    e = truth.estimate(p, rows=1024)
    assert e["q_hb"] == 1 and e["se_hb"] == 0
    for name, exact in (("coll", P @ coll), ("serious", P @ (coll * harm["p_serious"])), ("fatal", P @ (coll * harm["p_fatal"]))):
        assert abs(e[f"q_{name}"] - exact) < 4 * e[f"se_{name}"] + 1e-3 * exact, name
        assert e[f"se_{name}"] < 0.01 * exact


def test_crossing_against_dense_quadrature():
    """K1 with t_arr, y_open and D random: midpoint rule over both normals times a fine line integral."""
    p = constant(twin.params("R1.0", "LS-03"), x2=(VType.LOGNORMAL, 2.5, 0.8), x5=(VType.LOGNORMAL, 10.0, 0.3), x9=(VType.LOGNORMAL, 12.0, 0.3))
    p = replace(p, p_on=np.zeros(NFAC), p_off=np.zeros(NFAC))
    n = 1200
    u = (np.arange(n) + 0.5) / n * 12 - 6
    w = norm.pdf(u) * 12 / n
    U = np.zeros((n * n, NVAR))
    U[:, 2], U[:, 5] = np.repeat(u, n), np.tile(u, n)
    keep = np.outer(w, w).ravel() > 1e-12
    off = np.zeros((keep.sum(), NFAC), bool)
    o = kernels.line_integral(p, U[keep], off, off, grid=401, offset=np.random.default_rng(1).random(keep.sum()))
    e = truth.estimate(p, rows=8192)
    for name, key in (("hb", "hb"), ("coll", "coll"), ("serious", "p_serious"), ("fatal", "p_fatal")):
        exact = np.outer(w, w).ravel()[keep] @ o[key]
        assert abs(e[f"q_{name}"] - exact) < 4 * e[f"se_{name}"] + 0.003 * exact, name


@pytest.mark.parametrize("ls", ["LS-01", "LS-02", "LS-04", "LS-09"])
def test_brute_force_in_a_wide_world(ls):
    """All variables, factors and caps together, with spreads that make collisions common."""
    p = twin.params("R1.1", ls)
    p = replace(p, p2=np.where(np.isin(p.vtype, (VType.NORMAL, VType.LOGNORMAL)), 2.2 * p.p2, p.p2), beta=-0.1)
    r = kernels.run_mc(p, 12_000_000, 77)
    e = truth.estimate(p, rows=4096)
    assert r.n_coll > 300
    for name, total, square in (("coll", r.n_coll, r.n_coll), ("serious", r.sum_serious, r.sum_serious2), ("fatal", r.sum_fatal, r.sum_fatal2)):
        se = np.hypot(np.sqrt(square) / r.n, e[f"se_{name}"])
        assert abs(total / r.n - e[f"q_{name}"]) < 4 * se, name


def test_scrambles_are_independent_and_the_error_is_honest():
    p = twin.params("R1.0", "LS-08")
    runs = [truth.estimate(p, seed=s, rows=1024, detail=True) for s in range(12)]
    S = np.array([r["scrambles"][:, 2] for r in runs])               # [seeds, scrambles]
    assert len(np.unique(S)) == S.size
    q, se = np.array([r["q_serious"] for r in runs]), np.array([r["se_serious"] for r in runs])
    chi2 = np.sum((q - np.average(q, weights=se**-2.0)) ** 2 / se**2)
    assert 2.0 < chi2 < 30.0                                         # 11 degrees of freedom: 0.2 % to 99.8 %
    first, second = S[:, :8].mean(1) - q.mean(), S[:, 8:].mean(1) - q.mean()
    assert abs(np.corrcoef(first, second)[0, 1]) < 0.85


def test_same_seed_same_result():
    p = twin.params("R1.0", "LS-07")
    assert truth.estimate(p, seed=3, rows=256) == truth.estimate(p, seed=3, rows=256)


def test_cache_is_used_only_for_exactly_this_block(monkeypatch, tmp_path):
    p = twin.params("R1.0", "LS-07")
    fake = {**{f"q_{k}": 0.5 for k in truth.OUTPUTS}, **{f"se_{k}": 0.0 for k in truth.OUTPUTS}}
    path = tmp_path / "truth.json"
    path.write_text(json.dumps({"cells": {truth._key(p): fake}}))
    monkeypatch.setattr(truth, "CACHE", path)
    called = []
    monkeypatch.setattr(truth, "estimate", lambda q, *a: called.append(1) or {**fake, "q_serious": 0.25})
    assert truth._cached(p, None, 0)["q_serious"] == 0.5 and not called
    assert truth._cached(replace(p, p1=p.p1 * (1 + 1e-15 * (np.arange(NVAR) == 9) * 1e3)), None, 0)["q_serious"] == 0.25 and len(called) == 1
    monkeypatch.setattr(truth, "_sha", lambda path: "another kernel")
    truth._cached(p, None, 0)
    assert len(called) == 2


def test_world_is_frozen():
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))["sha256"]
    assert set(frozen) == set(truth.input_hashes()) and len(frozen) == 5
    assert truth.input_hashes() == frozen, "the world was changed after the freeze (SPEC 3, rule 7)"


def test_table_of_the_truth_is_up_to_date():
    """R1.2 is left out: its blocks change when the process lists a finding, and are then computed again."""
    cells = truth._read_cache()
    for release in ("R1.0", "R1.1"):
        for hidden in (True, False):
            for ls in definitions.load_ls():
                e = cells[truth._key(truth.block(release, ls, hidden))]
                assert e["se_serious"] <= 0.02 * e["q_serious"] and e["se_fatal"] <= 0.04 * e["q_fatal"]


def test_hidden_conditions_add_risk():
    with_, without = truth.risk("R1.1"), truth.risk("R1.1", hidden=False)
    assert set(with_) == set(truth.criteria())
    assert all(with_[ac] >= without[ac] for ac in with_)
    assert with_["AC-ped-serious"] > without["AC-ped-serious"]


def _ratio(risks):
    return {ac: v / truth.criteria()[ac]["limit"] for ac, v in risks.items()}


def test_requirements_on_the_world_before_any_finding():
    """SPEC 5, truth requirements for R1.0 and R1.1."""
    first, table = _ratio(truth.risk("R1.0")), truth.truth("R1.0")
    part = {ls: table[ls]["lam"] * table[ls]["q_serious"] for ls in ("LS-01", "LS-02", "LS-07")}
    assert first["AC-ped-serious"] >= 3 and part["LS-02"] > 0.5 * sum(part.values())
    assert max(_ratio(truth.risk("R1.1", hidden=False)).values()) <= 0.3
    assert _ratio(truth.risk("R1.1"))["AC-ped-serious"] > 1
    ls_defs = definitions.load_ls()
    for release in definitions.RELEASES:
        table = {ls: t for ls, t in truth.truth(release, hidden=False).items() if ls_defs[ls]["mode"] == "hb_event"}
        assert max(_ratio(truth.total(table)).values()) <= 0.03
    rate = {}
    for ls, lam in nature_params.nature_rates("R1.1").items():
        P, F, _ = truth.strata(p := truth.block("R1.1", ls))
        for f in p.hidden:
            rate[p.factor_names[f]] = rate.get(p.factor_names[f], 0) + lam * P[F[:, f]].sum()
    rare, *frequent = sorted(rate.values())
    assert len(frequent) == 2 and min(frequent) * 800_000 >= 5 and rare <= 1e-7


@pytest.mark.heavy
def test_requirements_on_the_last_release_after_the_findings(monkeypatch, tmp_path):
    """The three conditions of M6 for R1.2, if the two frequent conditions have been found and listed."""
    for f in ("twin_prior.yaml", "releases.yaml"):
        shutil.copy(definitions.PARAMS / f, tmp_path / f)
    hidden = {ls: w["hidden"] for ls, w in nature_params.load_world()["ls"].items()}
    where = {}
    for ls, conditions in hidden.items():
        for i, h in conditions.items():
            where.setdefault(h["key"], (i, []))[1].append(ls)
    lam = nature_params.nature_rates("R1.2")
    rates = {k: sum(lam[ls] * truth.strata(p := truth.block("R1.2", ls))[0][truth.strata(p)[1][:, p.factor_names.index(k)]].sum() for ls in v[1])
             for k, v in where.items()}
    rare = min(rates, key=rates.get)
    book = [f"  - {{key: {k}, ls: [{', '.join(ls)}], index: {i}}}" for k, (i, ls) in where.items() if k != rare]
    (tmp_path / "findings.yaml").write_text("R1.2:\n" + "\n".join(book) + "\n")
    monkeypatch.setattr(definitions, "PARAMS", tmp_path)
    table, ls_defs = truth.truth("R1.2"), definitions.load_ls()
    assert max(_ratio(truth.total(table)).values()) <= 0.3 and rates[rare] <= 1e-7
    for a in truth.criteria().values():
        e_k = {ls: d["e_k"]["value"] for ls, d in ls_defs.items() if d["harm_group"] == a["harm_group"]}
        for ls, e in e_k.items():
            limit = 3 * 0.8 * a["limit"] * e / sum(e_k.values())
            assert table[ls]["lam"] * table[ls][f"q_{a['tier']}"] <= 0.3 * limit, (ls, a["tier"])


@pytest.fixture
def no_finds(monkeypatch):
    """The list of finds as it was before the official run, which fills rx1/params/findings.yaml."""
    monkeypatch.setattr(definitions, "findings", lambda release, ls: [])


def test_random_worlds_are_valid_reproducible_and_different(no_finds):
    many = truth.worlds(4, 30)
    assert many == truth.worlds(4, 30) and many[:5] == truth.worlds(4, 5) and many[0] != truth.worlds(5, 1)[0]
    families, conditions = set(), 0
    for w in many:
        families.add(w["ls"]["LS-01"]["set"]["line"]["family"])
        nature_params.nature_rates("R1.2", w)
        for ls in definitions.load_ls():
            p = nature_params.nature_params("R1.2", ls, w)
            conditions += len(p.hidden)
            assert all(0.15 <= p.mult[f, LINE] <= 0.30 for f in p.hidden)
    assert families == {"normal", "t", "gpd"} and conditions >= 20


@pytest.mark.parametrize("ac", ["AC-two-fatal", "AC-occ-serious"])
def test_scaling_reaches_the_requested_ratio(ac):
    w = truth.scale_to(truth.worlds(9, 1)[0], ac, 1.2, release="R1.0", rows=256)
    group, lam = truth.criteria()[ac]["harm_group"], nature_params.nature_rates("R1.0", w)
    risk = sum(lam[ls] * truth._cached(truth.block("R1.0", ls, True, w), 256, 0)[f"q_{truth.criteria()[ac]['tier']}"]
               for ls, d in definitions.load_ls().items() if d["harm_group"] == group)
    assert risk == pytest.approx(1.2 * truth.criteria()[ac]["limit"], rel=1e-9)
    assert lam["LS-05"] == lam["LS-06"]


@pytest.mark.heavy
def test_one_full_cell_of_the_brute_force_check():
    """Metric M3 for the scenario that carries most of the risk of the first release."""
    from rx1.audit.world import check_m3
    out = check_m3.cell(truth.block("R1.0", "LS-02"), "C", 9)
    assert out["enough"] and out["pass"], {k: v["z"] for k, v in out.items() if isinstance(v, dict)}
