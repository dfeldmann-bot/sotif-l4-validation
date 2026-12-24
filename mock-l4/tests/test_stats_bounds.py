"""Bounds: reference values, simulated coverage (M4), and wrong rules that must fail."""
import numpy as np
import pytest
from scipy.stats import beta, binom, nbinom, norm, poisson

from rx1.stats import bounds as B

CONFS = (0.95, 0.998)
REPS_FAST, REPS_HEAVY = 2000, 20000
REPS = [REPS_FAST, pytest.param(REPS_HEAVY, marks=pytest.mark.heavy)]


def check(bound, truth, conf):
    """Coverage >= conf - 3 binomial standard errors; returns (coverage, median bound / truth)."""
    cov = np.mean(bound >= truth)
    assert cov >= conf - 3 * np.sqrt(conf * (1 - conf) / bound.size), (cov, conf)
    return float(cov), float(np.median(bound) / truth)


# ---- simulations (also used to print the report table) ------------------------------------------------------

def sim_poisson(conf, reps, mu, seed=1):
    k = np.random.default_rng(seed).poisson(mu, reps)
    return B.poisson_upper(k, 1000.0, conf), mu / 1000.0


def sim_cp(conf, reps, n, p, seed=2):
    k = np.random.default_rng(seed).binomial(n, p, reps)
    return B.clopper_pearson_upper(k, n, conf), p


def sim_thinned(conf, reps, n, seed=3):
    """Harm probability differs from run to run: 0, small, or (rarely) close to the cap b."""
    rng = np.random.default_rng(seed)
    b, levels, share = 0.4, np.array([0.0, 0.01, 0.35]), np.array([0.90, 0.09, 0.01])
    k = np.empty(reps, dtype=int)
    for start in range(0, reps, 2000):
        m = min(2000, reps - start)
        p = levels[np.searchsorted(np.cumsum(share)[:-1], rng.random((m, n)))]
        k[start:start + m] = (rng.random((m, n)) * b < p).sum(axis=1)
    return B.thinned_upper(k, n, b, conf), float(levels @ share)


def sim_weighted(conf, reps, n, method="bernstein", seed=4):
    """Importance weights with a heavy skew: 0 mostly, small often, 50 with probability 2e-3."""
    rng = np.random.default_rng(seed)
    wmax, p_big, p_small = 50.0, 2e-3, 0.1
    truth = p_big * wmax + p_small * 0.5
    out = np.empty(reps)
    for start in range(0, reps, 2000):
        m = min(2000, reps - start)
        r = rng.random((m, n))
        v = np.where(r < p_big, wmax, 0.0)
        small = (r >= p_big) & (r < p_big + p_small)
        v[small] = rng.random(np.count_nonzero(small))
        out[start:start + m] = B.weighted_upper(v, wmax, conf, method=method)
    return out, truth


# ---- reference values ---------------------------------------------------------------------------------------

def test_poisson_factors_and_limits():
    np.testing.assert_allclose(B.poisson_factor([0, 1, 2], 0.95), [2.996, 4.744, 6.296], atol=5e-4)
    assert B.poisson_upper(2, 100.0, 0.95) == pytest.approx(6.296 / 100, abs=1e-5)
    assert B.poisson_lower(0, 100.0, 0.95) == 0.0
    assert B.poisson_lower(1, 1.0, 0.95) == pytest.approx(-np.log(0.95))
    assert np.ndim(B.poisson_upper(0, 1.0, 0.95)) == 0


def test_clopper_pearson_reference():
    for n in (1, 10, 1000, 10**7):
        assert B.clopper_pearson_upper(0, n, 0.95) == pytest.approx(1 - 0.05 ** (1 / n), rel=1e-9)
    assert B.clopper_pearson_upper(5, 5, 0.95) == 1.0
    assert B.clopper_pearson_lower(0, 5, 0.95) == 0.0
    assert B.clopper_pearson_lower(5, 5, 0.95) == pytest.approx(0.05 ** 0.2)
    np.testing.assert_allclose(B.clopper_pearson_upper([0, 5], 5, 0.95), [1 - 0.05 ** 0.2, 1.0])


def test_small_functions():
    assert B.thinned_upper(3, 100, 0.2, 0.95) == pytest.approx(0.2 * B.clopper_pearson_upper(3, 100, 0.95))
    assert B.bonferroni_conf(0.05, 10) == pytest.approx(0.995)
    assert B.is_zero_failure_upper(1000, 2.0, 0.95) == pytest.approx(2.0 * np.log(20) / 1000)
    assert B.product_sum_upper([(2.0, 0.1), (3.0, 0.01)]) == pytest.approx(0.23)


def test_bad_input_is_rejected():
    with pytest.raises(ValueError):
        B.clopper_pearson_upper(6, 5, 0.95)
    with pytest.raises(ValueError):
        B.poisson_upper(0, 1.0, 1.0)
    with pytest.raises(ValueError):
        B.weighted_upper(np.array([0.0, 2.0]), 1.0, 0.95)
    with pytest.raises(ValueError):
        B.weighted_upper(np.array([0.0, 1.0]), 1.0, 0.95, method="clt")


def test_weighted_upper_formula():
    v = np.array([0.0, 0.0, 1.0, 0.5])
    log = np.log(2 / 0.05)
    want = v.mean() * 10 + 10 * (np.sqrt(2 * v.var(ddof=1) * log / 4) + 7 * log / 9)
    assert B.weighted_upper(v * 10, 10.0, 0.95) == pytest.approx(min(10.0, want))
    big = np.tile(v * 10, 1000)
    want = big.mean() + 10 * np.sqrt(np.log(20) / (2 * big.size))
    assert B.weighted_upper(big, 10.0, 0.95, method="hoeffding") == pytest.approx(want)


# ---- values and exact coverage that pin the formulas --------------------------------------------------------

def test_bernstein_margin_is_maurer_pontil_uncapped():
    """100 values with mean 0.2 wmax and variance 0.12 wmax^2 (divisor n - 1), ln(2/delta) in both terms."""
    v = np.tile([0.0, 0.0, 0.0, 8.0], 25)
    s2 = 0.12 * 100 / 99
    want = 10 * (0.2 + np.sqrt(2 * s2 * np.log(40) / 100) + 7 * np.log(40) / (3 * 99))
    assert want < 10
    assert B.weighted_upper(v, 10.0, 0.95) == pytest.approx(want, rel=1e-12)


def test_lower_bounds_between_the_ends():
    """Values from the defining tail equations."""
    for k, n in ((1, 10), (7, 10), (3, 1000)):
        assert binom.sf(k - 1, n, B.clopper_pearson_lower(k, n, 0.95)) == pytest.approx(0.05, rel=1e-6)
    for k in (2, 5, 40):
        assert poisson.sf(k - 1, B.poisson_lower(k, 4.0, 0.95) * 4.0) == pytest.approx(0.05, rel=1e-6)


@pytest.mark.parametrize("conf", (0.95, 0.998, 0.9997))
def test_exact_coverage_of_count_bounds(conf):
    """Coverage by summation over all counts, both sides."""
    for mu in (0.3, 3.0, 8.0, 30.0):
        k = np.arange(200)
        pmf = poisson.pmf(k, mu)
        assert pmf[B.poisson_upper(k, 1.0, conf) >= mu].sum() >= conf - 1e-12
        assert pmf[B.poisson_lower(k, 1.0, conf) <= mu].sum() >= conf - 1e-12
    for n, p in ((7, 0.3), (60, 0.05), (60, 0.9)):
        k = np.arange(n + 1)
        pmf = binom.pmf(k, n, p)
        assert pmf[B.clopper_pearson_upper(k, n, conf) >= p].sum() >= conf - 1e-12
        assert pmf[B.clopper_pearson_lower(k, n, conf) <= p].sum() >= conf - 1e-12


@pytest.mark.parametrize("call", [
    lambda: B.weighted_upper(np.array([0.0, -0.5]), -1.0, 0.95),
    lambda: B.thinned_upper(0, 100, -0.1, 0.95),
    lambda: B.is_zero_failure_upper(-5, 1.0, 0.95),
    lambda: B.is_zero_failure_upper(5, -1.0, 0.95),
    lambda: B.clustered_rate_upper(np.ones(20), np.ones(19), 0.95),
    lambda: B.clustered_rate_upper(np.ones(20), np.zeros(20), 0.95),
])
def test_input_that_would_give_a_small_number_is_rejected(call):
    with pytest.raises(ValueError):
        call()


# ---- clustered rate -----------------------------------------------------------------------------------------

CLUSTER_CASES = ("gamma_poisson", "rare_geometric", "rare_poisson3", "poisson_5_events")


def cluster_pmf(case, drives, size=300):
    """Distribution of the event count of one drive."""
    k = np.arange(size)
    if case == "gamma_poisson":                      # shape 4, mean 32
        return nbinom.pmf(k, 4, 4 / 36)
    if case == "poisson_5_events":
        return poisson.pmf(k, 5 / drives)
    jump = poisson.pmf(k, 3) if case == "rare_poisson3" else np.r_[0.0, (1 / 3) * (2 / 3) ** (k[1:] - 1)]
    lam, f = 0.016, np.zeros(size)                   # compound Poisson by Panjer recursion
    f[0] = np.exp(lam * (jump[0] - 1))
    for m in range(1, size):
        f[m] = lam / m * np.dot(k[1:m + 1] * jump[1:m + 1], f[m - 1::-1])
    return f


def sim_clustered(conf, reps, case, drives, seed=16):
    """Drives of 1 h. The histogram of counts per drive is multinomial, so no drive is simulated singly.
    Returns bound (without the guard), truth, and the number of drives with events per replicate."""
    pmf = cluster_pmf(case, drives)
    pmf = pmf / pmf.sum()
    k = np.arange(pmf.size, dtype=float)
    hist = np.random.default_rng(seed).multinomial(drives, pmf, size=reps).astype(float)
    total = hist @ k
    d = k - (total / drives)[:, None]
    bound = B._hall_ratio_upper(drives, total, float(drives), (hist * d**2).sum(1), (hist * d**3).sum(1), conf)
    return bound, float(pmf @ k), drives - hist[:, 0]


def test_clustered_shortcut_equals_public_function():
    rng = np.random.default_rng(17)
    c = rng.poisson(rng.gamma(0.5, 2.0, 500))
    d = c - c.mean()
    want = B._hall_ratio_upper(500, c.sum(), 500.0, (d**2).sum(), (d**3).sum(), 0.998)
    assert B.clustered_rate_upper(c, np.ones(500), 0.998) == pytest.approx(want)
    assert want > B.poisson_upper(c.sum(), 500.0, 0.998)
    assert B.clustered_rate_upper(c, np.full(500, 4.0), 0.998) == pytest.approx(want / 4)


def test_clustered_refuses_few_event_drives():
    c = np.zeros(1000)
    c[:B.CLUSTER_MIN - 1] = 3
    with pytest.raises(ValueError):
        B.clustered_rate_upper(c, np.ones(1000), 0.95)
    c[B.CLUSTER_MIN - 1] = 3
    assert B.clustered_rate_upper(c, np.ones(1000), 0.95) > c.mean()


def test_clustered_coverage_with_unequal_drive_lengths():
    rng = np.random.default_rng(18)
    hits = []
    for _ in range(2000):
        h = rng.uniform(0.2, 3.0, 2000)
        c = rng.poisson(h * rng.gamma(0.25, 0.4, 2000))          # rate 0.1 per hour
        hits.append(B.clustered_rate_upper(c, h, 0.95) >= 0.1)
    assert np.mean(hits) >= 0.95 - 3 * np.sqrt(0.05 * 0.95 / 2000)


@pytest.mark.parametrize("reps", REPS)
@pytest.mark.parametrize("conf", (0.95, 0.998, 0.9995))
def test_coverage_clustered(conf, reps):
    for case in CLUSTER_CASES:
        for drives in (100000, 2000):
            bound, truth, _ = sim_clustered(conf, reps, case, drives)
            check(bound, truth, conf)


def test_poisson_bound_undercovers_clustered_events():
    bound, truth, _ = sim_clustered(0.95, 4000, "rare_geometric", 2000)
    total = np.random.default_rng(19).poisson(32, 4000)
    total = total + np.random.default_rng(20).negative_binomial(np.maximum(total, 1), 1 / 3) * (total > 0)
    assert np.mean(B.poisson_upper(total, 2000.0, 0.95) >= truth) < 0.85      # nominal 0.95
    assert np.mean(bound >= truth) >= 0.94


# ---- coverage (M4) ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("reps", REPS)
@pytest.mark.parametrize("conf", CONFS)
def test_coverage_poisson(conf, reps):
    for mu in (0.05, 1.0, 3.0, 40.0):
        check(*sim_poisson(conf, reps, mu), conf)


@pytest.mark.parametrize("reps", REPS)
@pytest.mark.parametrize("conf", CONFS)
def test_coverage_clopper_pearson(conf, reps):
    for n, p in ((50, 0.01), (1000, 0.003), (100000, 1e-4)):
        check(*sim_cp(conf, reps, n, p), conf)


@pytest.mark.parametrize("reps", REPS)
@pytest.mark.parametrize("conf", CONFS)
def test_coverage_thinned_heterogeneous(conf, reps):
    check(*sim_thinned(conf, reps, 2000), conf)


@pytest.mark.parametrize("reps", REPS)
@pytest.mark.parametrize("conf", CONFS)
def test_coverage_weighted_heavy_skew(conf, reps):
    for method in ("bernstein", "hoeffding"):
        check(*sim_weighted(conf, reps, 1000, method), conf)


# ---- wrong rules that must fail -----------------------------------------------------------------------------

def test_clt_interval_undercovers_skewed_weights():
    rng = np.random.default_rng(5)
    reps, n, wmax, p_big = 4000, 500, 1000.0, 1e-3
    k = rng.binomial(n, p_big, reps)                      # number of large weights per replicate
    v = np.where(np.arange(n) < k[:, None], wmax, 0.0) + rng.random((reps, n))
    truth = p_big * wmax + 0.5
    clt = v.mean(axis=1) + norm.ppf(0.95) * v.std(axis=1, ddof=1) / np.sqrt(n)
    assert np.mean(clt >= truth) < 0.70                   # nominal 0.95
    check(B.weighted_upper(v, wmax + 1.0, 0.95), truth, 0.95)


def test_wmax_that_ignores_a_hidden_region_undercovers():
    """Proposal q covers region 1 with weight <= 0.01; in region 2 the weight is 10 and nobody knows."""
    rng = np.random.default_rng(6)
    n, reps = 1000, 20000
    p1, w1, p2, w2 = 1e-6, 0.01, 1e-4, 10.0               # probability under f, weight f/q
    truth, q_fail = p1 + p2, p1 / w1 + p2 / w2
    zero = rng.binomial(n, q_fail, reps) == 0             # the rule is used only when nothing failed
    for wmax, ok in ((w1, False), (w2, True)):
        covered = np.mean(~zero | (B.is_zero_failure_upper(n, wmax, 0.95) >= truth))
        assert (covered >= 0.95) == ok, (wmax, covered)


def test_zero_failure_rule_is_conservative_form_of_exact():
    n = 1000
    assert B.is_zero_failure_upper(n, 1.0, 0.95) >= beta.ppf(0.95, 1, n)


def test_clustered_rate_allows_for_unequal_hours():
    """Counts exactly proportional to hours show no scatter between drives: only the Garwood term is left."""
    hours = np.tile([1.0, 100.0], 10)
    counts = 10 * hours
    assert B.clustered_rate_upper(counts, hours, 0.95) == pytest.approx(
        B.poisson_upper(counts.sum(), hours.sum(), 0.95))
