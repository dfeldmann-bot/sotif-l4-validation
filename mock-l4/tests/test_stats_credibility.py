"""Simulator-credibility corrections."""
import numpy as np
import pytest
from scipy.stats import norm, t

from rx1.stats import bounds as B
from rx1.stats import credibility as C


@pytest.mark.parametrize("conf", (0.95, 0.998))
@pytest.mark.parametrize("m,z", [(10, 0.5), (240, 1.0), (240, 3.0)])
def test_normal_margin_is_an_exact_tolerance_bound(m, z, conf):
    """Share of samples whose margin exceeds mu_true + z sigma_true (here 0 and 1)."""
    rng = np.random.default_rng(11)
    reps = 100000
    mu = rng.standard_normal(reps) / np.sqrt(m)
    sd = np.sqrt(rng.chisquare(m - 1, reps) / (m - 1))
    cover = np.mean(C.normal_margin(mu, sd, m, z, conf) >= z)
    assert cover == pytest.approx(conf, abs=4 * np.sqrt(conf * (1 - conf) / reps))


def test_normal_margin_rejects_unsafe_input():
    for args in ((0, 1, 10, -3.0, 0.95), (0, 1, 1, 3.0, 0.95), (0, -1, 10, 3.0, 0.95), (0, 1, 10, 3.0, 1.0)):
        with pytest.raises(ValueError):
            C.normal_margin(*args)


@pytest.mark.parametrize("d", (1, 2, 10))
def test_corner_region_covers_all_parameters_together(d):
    sd = np.arange(1.0, d + 1)
    theta = np.arange(d) - 2.0
    lo, hi = C.corner_region(theta, np.diag(sd**2), 0.95)
    np.testing.assert_allclose(hi - theta, norm.ppf(1 - 0.05 / (2 * d)) * sd)
    np.testing.assert_allclose(theta - lo, hi - theta)
    lo, hi = C.corner_region(np.zeros(d), np.diag(sd**2), 0.95)
    err = np.random.default_rng(12).standard_normal((40000, d)) * sd
    joint = np.mean(np.all((err >= lo) & (err <= hi), axis=1))
    assert 0.95 - 0.004 <= joint <= 0.958


def test_bootstrap_inflation_ranks():
    """99 samples ln 1 .. ln 99 at conf 0.95: ranks 95 and 5."""
    s = np.log(np.arange(1.0, 100.0))[::-1]
    assert C.bootstrap_inflation(s, 0.95, np.log(50.0)) == pytest.approx(10.0)   # basic 50/5 > 95/50
    assert C.bootstrap_inflation(s, 0.95, np.log(10.0)) == pytest.approx(9.5)    # percentile 95/10
    assert C.bootstrap_inflation(np.zeros(99), 0.95, 1.0) == pytest.approx(np.e)
    assert C.bootstrap_inflation(np.ones(99), 0.95, 1.0) == 1.0
    assert C.bootstrap_inflation(np.r_[[-np.inf] * 5, s[:94]], 0.95, np.log(50.0)) == np.inf


def test_bootstrap_inflation_needs_enough_samples():
    assert C.bootstrap_inflation(np.zeros(19), 0.95, 0.0) == 1.0
    assert C.bootstrap_inflation(np.zeros(499), 0.998, 0.0) == 1.0
    for b, conf in ((18, 0.95), (498, 0.998), (200, 0.9997)):
        with pytest.raises(ValueError):
            C.bootstrap_inflation(np.zeros(b), conf, 0.0)
    with pytest.raises(ValueError):
        C.bootstrap_inflation(np.zeros(99), 0.95, -np.inf)
    with pytest.raises(ValueError):
        C.bootstrap_inflation(np.r_[np.nan, np.zeros(99)], 0.95, 0.0)


def test_delta_inflation():
    cov = np.array([[0.04, 0.01], [0.01, 0.09]])
    want = np.exp(norm.ppf(0.998) * np.sqrt(4 * 0.04 + 2 * 2 * 3 * 0.01 + 9 * 0.09))
    assert C.delta_inflation([2.0, 3.0], cov, 0.998) == pytest.approx(want)
    with pytest.raises(ValueError):
        C.delta_inflation([2.0, 3.0], cov, 0.3)


def sim_tail_factor(m, conf, reps=20000, boot=1999, z=4.0, seed=23):
    """q = P(N > z) with mean and spread estimated from m normal data. Returns the share of replicates whose
    q_hat * factor is below q, for the parametric bootstrap and for the delta method."""
    rng = np.random.default_rng(seed)
    truth = norm.logsf(z)
    miss_boot = miss_delta = 0
    for _ in range(reps):
        mu = rng.standard_normal() / np.sqrt(m)
        sd = np.sqrt(rng.chisquare(m - 1) / (m - 1))
        x = (z - mu) / sd
        hat = norm.logsf(x)
        mu_b = mu + sd * rng.standard_normal(boot) / np.sqrt(m)
        sd_b = sd * np.sqrt(rng.chisquare(m - 1, boot) / (m - 1))
        samples = norm.logsf((z - mu_b) / sd_b)
        miss_boot += hat + np.log(C.bootstrap_inflation(samples, conf, hat)) < truth
        hazard = np.exp(norm.logpdf(x) - hat)                    # d ln q / d(mu, sd) = hazard (1, x) / sd
        factor = C.delta_inflation(hazard / sd * np.array([1.0, x]),
                                   np.diag([sd**2 / m, sd**2 / (2 * (m - 1))]), conf)
        miss_delta += hat + np.log(factor) < truth
    return miss_boot / reps, miss_delta / reps


@pytest.mark.heavy
@pytest.mark.parametrize("conf", (0.95, 0.998))
def test_bootstrap_miss_rate_for_a_tail_probability(conf):
    nominal = 1 - conf
    limit = 1.3 * nominal + 3 * np.sqrt(nominal * conf / 20000)
    for m in (240, 10000):
        boot, delta = sim_tail_factor(m, conf)
        print(f"m={m} conf={conf}: bootstrap miss {boot:.5f}, delta miss {delta:.5f}")
        if m == 10000:
            assert boot <= limit


def test_yes_no_data_with_few_disagreements_is_rejected():
    rng = np.random.default_rng(24)
    g = (rng.random(240) < 0.5).astype(float)
    f = g.copy()
    f[:9] = 1 - f[:9]
    extra = (rng.random(2000) < 0.5).astype(float)
    for fn in (C.control_variate, C.ppi_mean):
        with pytest.raises(ValueError):
            fn(f, g, extra)
        with pytest.raises(ValueError):
            fn(np.zeros(240), np.zeros(240), extra)
    f[9] = 1 - f[9]
    C.control_variate(f, g, extra), C.ppi_mean(f, g, extra)


def test_binary_transfer_upper():
    want = 0.01 + B.clopper_pearson_upper(2, 240, 0.975)
    assert C.binary_transfer_upper(2, 240, 0.01, 0.975) == pytest.approx(want)
    assert C.binary_transfer_upper(0, 10, 0.99, 0.95) == 1.0
    with pytest.raises(ValueError):
        C.binary_transfer_upper(0, 10, -0.1, 0.95)
    rng = np.random.default_rng(25)                       # real = simulator or a missed case (0.5 %)
    reps, p_g, p_miss = 20000, 0.01, 0.005
    p_sim = B.clopper_pearson_upper(rng.binomial(20000, p_g, reps), 20000, 0.975)
    bound = C.binary_transfer_upper(rng.binomial(240, p_miss, reps), 240, p_sim, 0.975)
    assert np.mean(bound >= p_g + p_miss) >= 0.95


def paired(rng, n, k):
    """Real = simulator + offset 0.7 + noise; simulator correlated with reality."""
    g = rng.normal(2.0, 1.0, n)
    f = 0.9 * g + 0.7 + rng.normal(0, 0.3, n)
    return f, g, rng.normal(2.0, 1.0, k), 0.9 * 2.0 + 0.7


@pytest.mark.parametrize("fn", [C.control_variate, C.ppi_mean])
def test_corrected_mean_covers_truth_and_beats_plain_mean(fn):
    rng = np.random.default_rng(13)
    hits, widths = [], []
    for _ in range(1000):
        f, g, extra, truth = paired(rng, 50, 2000)
        mean, (lo, hi) = fn(f, g, extra)
        assert lo <= mean <= hi
        hits.append((truth <= hi, truth >= lo))
        widths.append(hi - lo)
    assert np.all(np.mean(hits, axis=0) >= 0.95 - 3 * np.sqrt(0.05 * 0.95 / 1000))   # each side
    assert np.mean(widths) < 2 * 1.677 * np.std(f, ddof=1) / np.sqrt(50)


def test_ppi_is_beta_one():
    f, g, extra, _ = paired(np.random.default_rng(14), 40, 500)
    assert C.ppi_mean(f, g, extra)[0] == pytest.approx(np.mean(f - g) + extra.mean())
    beta = 500 / 540 * np.cov(f, g)[0, 1] / np.var(g, ddof=1)
    assert C.control_variate(f, g, extra)[0] == pytest.approx(np.mean(f - beta * g) + beta * extra.mean())


def test_sim_only_interval_misses_the_offset():
    f, g, extra, truth = paired(np.random.default_rng(15), 50, 2000)
    assert extra.mean() + 1.645 * extra.std(ddof=1) / np.sqrt(extra.size) < truth


def sides(fn, n, k, reps, seed):
    """Share of replicates with truth <= upper, and truth >= lower."""
    rng = np.random.default_rng(seed)
    hits = []
    for _ in range(reps):
        f, g, extra, truth = paired(rng, n, k)
        _, (lo, hi) = fn(f, g, extra)
        hits.append((truth <= hi, truth >= lo))
    return np.mean(hits, axis=0)


@pytest.mark.parametrize("fn,n,k", [(C.control_variate, 5, 2000), (C.control_variate, 10, 20),
                                    (C.ppi_mean, 50, 3), (C.ppi_mean, 240, 5)])
def test_small_sample_coverage(fn, n, k):
    assert np.all(sides(fn, n, k, 8000, seed=26) >= 0.95 - 3 * np.sqrt(0.05 * 0.95 / 8000))


def test_control_variate_interval_formula():
    """Six pairs by hand: regression estimator, its variance, t with n - 2 degrees of freedom."""
    f = np.array([1.0, 2.0, 2.0, 4.0, 5.0, 7.0])
    g = np.array([1.0, 1.0, 2.0, 3.0, 4.0, 4.0])
    extra = np.array([2.0, 6.0])
    b = np.sum((g - 2.5) * (f - 3.5)) / np.sum((g - 2.5) ** 2)
    every = np.r_[g, extra]
    shift = every.mean() - 2.5
    s2 = np.sum((f - 3.5 - b * (g - 2.5)) ** 2) / 4
    var = b**2 * every.var(ddof=1) / 8 + s2 * (1 / 6 + shift**2 / np.sum((g - 2.5) ** 2))
    mean, (lo, hi) = C.control_variate(f, g, extra, conf=0.9)
    assert mean == pytest.approx(3.5 + b * shift)
    assert hi - mean == pytest.approx(mean - lo) == pytest.approx(t.ppf(0.9, 4) * np.sqrt(var))


def test_paired_input_checks():
    f, g, extra, _ = paired(np.random.default_rng(27), 20, 50)
    for fn in (C.control_variate, C.ppi_mean):
        for args in ((f, g[:1], extra), (f[:2], g[:2], extra), (f, g, extra[:1])):
            with pytest.raises(ValueError):
                fn(*args)
        with pytest.raises(ValueError):
            fn(f, g, extra, conf=1.5)
    with pytest.raises(ValueError):
        C.corner_region([0.0], [[1.0]], 1.0)


def test_bootstrap_rank_uses_b_plus_one():
    """B = 9, conf 0.85: rank ceil(10 * 0.85) = 9, not ceil(9 * 0.85) = 8."""
    s = np.arange(9.0) * 0.1
    assert C.bootstrap_inflation(s, 0.85, 0.3) == pytest.approx(np.exp(0.8 - 0.3))
