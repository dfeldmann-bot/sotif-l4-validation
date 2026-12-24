"""Rare-event methods: problem truths, evaluation counts, and the statements about their bounds."""
import numpy as np
import pytest
from scipy.stats import chi2, norm

from rx1.stats import rare

CONF = 0.95
VALID = [("crude_mc", "upper"), ("defensive_is", "bounded"), ("multi_is", "bounded"), ("stratified_mc", "upper"),
         ("line_sampling", "bounded")]


def run(name, problem, budget, seed, **more):
    method, options = rare.METHODS[name]
    return method(problem, budget, CONF, seed, **options, **more)


def miss_limit(reps):
    return 1 - CONF + 3 * np.sqrt(CONF * (1 - CONF) / reps)


def never():
    return rare.Problem("never", 3, lambda U: 40.0 - U[:, 0], truth=None)


# ---- problem truths -----------------------------------------------------------------------------------------

def test_truths_closed_form():
    assert rare.two_sided().truth == pytest.approx(3.507e-5, rel=1e-3)
    assert rare.linear(10).truth == pytest.approx(norm.sf(4))
    assert rare.four_branch().truth == pytest.approx(2.22e-3, rel=3e-3)


def test_four_branch_truth_by_quadrature_in_the_original_coordinates():
    x = np.linspace(-8, 8, 3201)
    h = x[1] - x[0]
    total = sum(np.sum(norm.pdf(a) * norm.pdf(x)
                       * (rare.four_branch().limit_state(np.column_stack([np.full_like(x, a), x])) <= 0)) for a in x)
    assert total * h * h == pytest.approx(rare.four_branch().truth, rel=0.01)


def test_island_truth_in_polar_coordinates():
    problem = rare.hidden_island()
    c = -rare.ISLAND_X
    radius = None
    for r in np.linspace(0.1, 4, 39001):                     # radius where the score of the disc changes sign
        if problem.limit_state(np.array([[c + r, 0.0]]))[0] > 0:
            radius = r
            break
    r = (np.arange(2000) + 0.5) / 2000 * radius
    a = (np.arange(720) + 0.5) / 720 * 2 * np.pi
    x, y = c + np.outer(r, np.cos(a)), np.outer(r, np.sin(a))
    brute = np.sum(norm.pdf(x) * norm.pdf(y) * r[:, None]) * (radius / 2000) * (2 * np.pi / 720)
    assert problem.truth - norm.sf(4.5) == pytest.approx(brute, rel=2e-3)
    assert brute == pytest.approx(1e-6, rel=2e-3)


# ---- the logical scenario -----------------------------------------------------------------------------------

def test_ls_problem_agrees_with_the_kernel_sampler():
    """Independent normals -> (U, F, C) against the sampler of the C kernel, and the stored truth."""
    block = rare.ls02_example()
    problem = rare.ls_problem(block)
    assert problem.dim == 26
    n = 1_000_000
    g, h = problem.evaluate(np.random.default_rng(1).standard_normal((n, problem.dim)))
    mean, se = rare.ls_truth(block, 2 * n, 2)
    assert h.mean() == pytest.approx(mean, abs=5 * se * np.sqrt(3))
    assert mean == pytest.approx(rare.LS02_TRUTH, abs=5 * se)
    assert np.all(h <= problem.h_max) and np.all(h[g > 0] == 0)
    coll = rare.ls_problem(block, tier="coll")
    assert coll.h_max == 1.0
    assert set(np.unique(coll.evaluate(np.random.default_rng(1).standard_normal((1000, 26)))[1])) <= {0.0, 1.0}


def test_ls02_of_the_twin():
    """The stored truth still belongs to the twin's block of LS-02, R1.0."""
    block = rare.twin.params("R1.0", "LS-02")
    mean, se = rare.ls_truth(block, 4_000_000, 3)
    assert mean == pytest.approx(rare.LS02_R10_TRUTH, abs=5 * se)
    assert rare.ls02_twin().truth == rare.LS02_R10_TRUTH and rare.ls02_twin().name == "LS-02"


def test_ls_problem_factor_network():
    block = rare.ls02_example()
    seen = {}

    def spy(p, U, F, C):
        seen.update(F=F, C=C)
        return {"g": np.ones(len(U)), "p_serious": np.zeros(len(U))}

    real, rare.kernels.eval_u = rare.kernels.eval_u, spy
    try:
        rare.ls_problem(block).evaluate(np.random.default_rng(3).standard_normal((400_000, 26)))
    finally:
        rare.kernels.eval_u = real
    F, C = seen["F"], seen["C"]
    assert F[:, 0].mean() == pytest.approx(0.25, abs=0.005)
    assert F[F[:, 0], 1].mean() == pytest.approx(0.5, abs=0.01)
    assert F[~F[:, 0], 1].mean() == pytest.approx(0.2, abs=0.005)
    assert C[F[:, 0], 0].mean() == pytest.approx(0.9, abs=0.01)
    assert not C[~F[:, 0], 0].any()


# ---- interface ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name", rare.METHODS)
@pytest.mark.parametrize("make", [lambda: rare.linear(10), lambda: rare.ls_problem(rare.ls02_example())])
def test_counts_every_evaluation_and_repeats_with_the_seed(name, make):
    problem = make()
    rows = []

    def both(U):
        rows.append(len(U))
        return problem.evaluate(U)

    counted = rare.Problem("counted", problem.dim, h_max=problem.h_max, direction=problem.direction, both=both)
    a = run(name, counted, 20_000, 5)
    assert a.n == sum(rows) <= 20_000
    assert a.n >= 0.4 * 20_000
    b = run(name, problem, 20_000, 5)
    assert (a.p_hat, a.upper, a.n) == (b.p_hat, b.upper, b.n)
    assert a.upper >= 0 and a.conf == CONF
    assert a.valid == (name in dict(VALID))


# ---- statements about the bounds ----------------------------------------------------------------------------

def test_mean_shift_misses_one_side_and_looks_certain():
    problem = rare.two_sided()
    runs = [run("mean_shift_is", problem, 100_000, s) for s in range(100)]
    assert np.mean([r.upper < problem.truth for r in runs]) > 0.5
    assert np.median([r.upper / r.p_hat - 1 for r in runs]) < 0.05
    assert not runs[0].valid


def test_dimension_alone_does_not_break_mean_shift():
    problem = rare.linear(100)
    for design in (4.0 * np.eye(100)[0], None):
        runs = [run("mean_shift_is", problem, 20_000, s, design=design) for s in range(40)]
        assert np.median([r.p_hat / problem.truth for r in runs]) == pytest.approx(1, abs=0.05)
        assert np.mean([r.upper < problem.truth for r in runs]) <= miss_limit(40)


def valid_misses(budget, reps, problems):
    bad = []
    for problem in problems:
        for name, kind in VALID:
            runs = [run(name, problem, budget, s) for s in range(reps)]
            assert all(r.valid for r in runs)
            miss = np.mean([r.upper < problem.truth for r in runs])
            if miss > miss_limit(reps):
                bad.append((problem.name, name, miss))
    return bad


def test_valid_bounds_keep_their_confidence():
    assert valid_misses(4_000, 100, rare.problems()) == []


@pytest.mark.heavy
def test_valid_bounds_keep_their_confidence_large():
    assert valid_misses(100_000, 200, rare.problems()) == []


@pytest.mark.parametrize("budget", [2_000, 100_000])
def test_no_valid_bound_beats_crude_without_failures(budget):
    crude = run("crude_mc", never(), budget, 0)
    assert crude.upper == pytest.approx(1 - (1 - CONF) ** (1 / budget))
    for name, _ in VALID[1:]:
        for seed in range(5):
            other = run(name, never(), budget, seed)
            assert other.p_hat == 0 and other.upper > crude.upper, name


def test_zero_failure_bound_of_defensive_is():
    r = run("defensive_is", never(), 10_000, 0, design=np.array([4.0, 0, 0]))
    assert r.upper == pytest.approx(10 * np.log(20) / 10_000)


@pytest.mark.parametrize("mean", [1.0, 2.9, 3.1, 6.0, 9.0, 40.0])
def test_bounded_upper_coverage_across_the_switch(mean):
    """_bounded_upper chooses by the data; its miss rate stays within 1 - conf (worst case 0/wmax values)."""
    n, reps = 2_000, 4_000
    rng = np.random.default_rng(7)
    p = mean / n
    k = rng.binomial(n, p, reps)
    upper = {j: rare._bounded_upper(np.r_[np.ones(j), np.zeros(n - j)], 1.0, CONF) for j in np.unique(k)}
    assert np.mean([upper[j] < p for j in k]) <= miss_limit(reps)


# ---- shown failure cases and estimator checks ---------------------------------------------------------------

def test_evt_extrapolates_the_wrong_mechanism():
    problem = rare.bimodal()
    r = run("evt_gpd", problem, 100_000, 1)
    assert r.upper < 0.01 * problem.truth and r.diagnostics["failures"] > 0


def test_hidden_island_is_missed_by_a_single_design_point():
    problem = rare.hidden_island()
    runs = [run("mean_shift_is", problem, 20_000, s) for s in range(40)]
    assert np.mean([r.upper < problem.truth for r in runs]) > 0.5


@pytest.mark.parametrize("name", ["crude_mc", "defensive_is", "multi_is", "stratified_mc", "line_sampling"])
def test_unbiased_methods(name):
    problem = rare.four_branch()
    p = np.array([run(name, problem, 10_000, s).p_hat for s in range(200)])
    assert p.mean() == pytest.approx(problem.truth, abs=4 * p.std(ddof=1) / np.sqrt(len(p)))


def test_stratified_core_share_of_probability():
    r = run("stratified_mc", rare.linear(2, beta=1.0), 200_000, 2, r=float(np.sqrt(chi2.ppf(0.5, 2))))
    assert r.p_hat == pytest.approx(norm.sf(1.0), rel=0.02)
    assert r.upper >= norm.sf(1.0)


def test_gpd_fit_recovers_a_known_tail():
    q = np.random.default_rng(0).random(200_000)
    y = np.sort(2.0 / 0.2 * ((1 - q) ** -0.2 - 1))
    xi, scale = rare._gpd_pwm(y)
    assert (xi, scale) == pytest.approx((0.2, 2.0), rel=0.05)
    assert rare._gpd_tail(5.0, 0.2, 2.0) == pytest.approx(1.5 ** -5)


def test_benchmark_rows():
    rows = rare.benchmark(2_000, 5, 0, probs=[rare.two_sided()], methods=["crude_mc", "defensive_is"])
    assert [r["method"] for r in rows] == ["crude_mc", "defensive_is_clt", "defensive_is_bounded"]
    assert [r["valid"] for r in rows] == [True, False, True]
    assert rows[0]["evals"] == 2_000
    assert "| two_sided | crude_mc |" in rare.table(rows)
