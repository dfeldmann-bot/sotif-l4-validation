"""Bayesian and conservative Bayesian rules."""
import numpy as np
import pytest
from scipy.optimize import linprog

from rx1.stats import bayes as Y
from rx1.stats import bounds as B

P, EPS = 1.09e-8, 1.09e-10


def test_gamma_posterior():
    assert Y.gamma_posterior_upper(2, 100.0, 1.0, 0.0, 0.95) == pytest.approx(B.poisson_upper(2, 100.0, 0.95))
    assert Y.gamma_posterior_upper(2, 100.0, 1.0, 100.0, 0.95) < B.poisson_upper(2, 100.0, 0.95)


@pytest.mark.parametrize("theta,miles", [(0.9, 69e6), (0.1, 476e6)])
def test_cbi_reference_values(theta, miles):
    assert Y.cbi_zero_failure_requirement(P, 0.95, theta, EPS) == pytest.approx(miles, rel=0.02)


def test_cbi_worst_case_prior_reaches_exactly_c():
    """The two-point prior {eps: theta, just above p: 1 - theta} has posterior confidence c at n."""
    c, theta = 0.95, 0.5
    n = Y.cbi_zero_failure_requirement(P, c, theta, EPS)
    good, bad = theta * np.exp(-n * EPS), (1 - theta) * np.exp(-n * P)
    assert good / (good + bad) == pytest.approx(c)
    assert Y.cbi_zero_failure_requirement(P, 0.5, 0.9, EPS) == 0.0


def test_carry_over_limits():
    full = Y.cbi_zero_failure_requirement(P, 0.95, 0.9, EPS)
    assert Y.update_carry_over(1.0, 2e7, P, 0.95, 0.9, EPS) == pytest.approx(full - 2e7)
    assert Y.update_carry_over(1.0, 2 * full, P, 0.95, 0.9, EPS) == 0.0
    assert Y.update_carry_over(0.1, 1e9, P, 0.95, 0.9, EPS) == np.inf      # phi <= 1 - theta
    n = [Y.update_carry_over(f, full, P, 0.95, 0.9, EPS) for f in (1.0, 0.99, 0.9, 0.8)]
    assert n == sorted(n) and n[0] == pytest.approx(0, abs=1)
    # numbers reported for arXiv:2008.09510 (same p, c, theta, old exposure 69e6 miles)
    assert Y.update_carry_over(0.99, 69e6, P, 0.95, 0.9, EPS) == pytest.approx(19e6, rel=0.05)
    assert Y.update_carry_over(0.8, 69e6, P, 0.95, 0.9, EPS) == pytest.approx(170e6, rel=0.05)


@pytest.mark.parametrize("phi,theta,n_old", [(0.99, 0.9, 60.0), (0.8, 0.9, 60.0), (0.7, 0.5, 30.0),
                                             (0.95, 0.2, 200.0), (0.99, 0.5, 5.0)])
def test_carry_over_is_the_worst_prior(phi, theta, n_old):
    """Linear programme over all priors on a grid of (rate old, rate new), in units of p = 1."""
    p, eps, c = 1.0, 0.01, 0.9
    n = Y.update_carry_over(phi, n_old, p, c, theta, eps)
    grid = np.array([0.0, 0.005, eps, eps + 1e-7, 0.1, 0.5, p, p + 1e-7, 1.5, 3.0])
    xa, xb = (g.ravel() for g in np.meshgrid(grid, grid))

    def worst(n_new):
        g = np.exp(-n_old * xa - n_new * xb) * ((xb <= p) - c)     # >= 0 for all priors <=> confidence >= c
        res = linprog(g, A_ub=-(xb <= xa)[None, :].astype(float), b_ub=[-phi],
                      A_eq=np.vstack([np.ones_like(xa), (xa <= eps).astype(float)]), b_eq=[1.0, theta],
                      method="highs")
        assert res.status == 0
        return res.fun * np.exp(n_new * p)

    assert worst(n) >= -1e-5
    if n > 0:
        assert worst(0.99 * n) < -1e-6
