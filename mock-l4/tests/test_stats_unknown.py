"""Unknown-scenario estimators."""
import numpy as np
import pytest

from rx1.stats import bounds as B
from rx1.stats import unknown as U

CONFS = (0.95, 0.998)
REPS = [2000, pytest.param(20000, marks=pytest.mark.heavy)]


def sim_missing(conf, reps, types, a, n, seed=9):
    """Zipf type probabilities (exponent a); returns bound and the missing mass of each replicate."""
    rng = np.random.default_rng(seed)
    p = 1.0 / np.arange(1, types + 1) ** a
    p /= p.sum()
    bound, truth = np.empty(reps), np.empty(reps)
    for start in range(0, reps, 2000):
        m = min(2000, reps - start)
        counts = rng.multinomial(n, p, size=m)
        bound[start:start + m] = U.missing_mass_upper((counts == 1).sum(axis=1), n, conf)
        truth[start:start + m] = (counts == 0) @ p
    return bound, truth


def test_reference_values():
    assert U.missing_mass_upper(0, 200000, 0.95) == pytest.approx(1.04e-2, rel=5e-3)
    assert U.good_turing(5, 100) == 0.05
    assert U.missing_mass_upper(3, 3, 0.95) == 1.0
    assert U.chao1(10, 4, 2) == pytest.approx(10 + 4 * 3 / 6)
    assert U.lincoln_petersen(20, 30, 10) == pytest.approx(21 * 31 / 11 - 1)
    assert U.lincoln_petersen(20, 30, 10, chapman=False) == 60.0
    assert U.lincoln_petersen(20, 30, 0, chapman=False) == np.inf
    with pytest.raises(ValueError):
        U.lincoln_petersen(5, 5, 6)


def test_field_formulas():
    assert U.unlisted_risk_upper(0, 1000.0, 0.01, 0.5, 0.95) == pytest.approx(B.poisson_upper(0, 1000.0, 0.95) * 0.02)
    assert U.blind_zone_release_probability(1e-4, 0.5, 2e4) == pytest.approx(np.exp(-1))
    assert U.surprise_power_lower(9, 10, 0.95) == pytest.approx(B.clopper_pearson_lower(9, 10, 0.95))
    with pytest.raises(ValueError):
        U.unlisted_risk_upper(0, 1000.0, 0.01, 0.0, 0.95)


def test_blind_zone_matches_simulation():
    rng = np.random.default_rng(10)
    found = rng.binomial(rng.poisson(2e-3 * 1000, 100000), 0.3)
    assert np.mean(found == 0) == pytest.approx(U.blind_zone_release_probability(2e-3, 0.3, 1000), abs=0.005)


@pytest.mark.parametrize("reps", REPS)
@pytest.mark.parametrize("conf", CONFS)
def test_coverage_missing_mass(conf, reps):
    for types, a, n in ((200, 1.0, 50), (1000, 1.5, 200), (1000, 1.0, 20000), (50, 0.0, 30)):
        bound, truth = sim_missing(conf, reps, types, a, n)
        assert np.mean(bound >= truth) >= conf - 3 * np.sqrt(conf * (1 - conf) / reps)


def test_naive_missing_mass_margin_is_not_what_the_proof_gives():
    """The rule f1/n + sqrt(ln(1/delta)/n) takes E[missing] <= f1/n for granted, but f1/n is itself random:
    it is below its own mean in about half of all samples. The valid margin is over twice as large.
    (In i.i.d. simulation the naive rule was not seen to undercover; it is unproven, not shown false.)"""
    n, conf = 2000, 0.95
    bound, _ = sim_missing(conf, 4000, 5000, 0.0, n)
    f1n = bound - (U.missing_mass_upper(0, n, conf))
    p = 1 / 5000
    mean_f1n = (1 - p) ** (n - 1)                                  # E[f1/n] for equal types
    assert 0.4 < np.mean(f1n < mean_f1n) < 0.6
    naive_margin = np.sqrt(np.log(1 / (1 - conf)) / n)
    assert U.missing_mass_upper(0, n, conf) / naive_margin > 2.4
