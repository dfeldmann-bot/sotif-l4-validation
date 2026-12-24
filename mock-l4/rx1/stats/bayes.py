"""Bayesian and conservative Bayesian rules. These are credible statements given a prior, not frequentist
confidence bounds: coverage over repeated data is not guaranteed."""
from __future__ import annotations

import numpy as np
from scipy.stats import gamma


def gamma_posterior_upper(k, T, a, b, conf):
    """Upper credible bound on a Poisson rate with a Gamma(shape a, rate b) prior.

    Statement   P(lam <= bound | k events in T) = conf under that prior.
    Derivation  Conjugacy: the posterior is Gamma(a + k, b + T). a = 1, b = 0 gives the Garwood bound.
    Fails       An optimistic prior (large b against small a) produces the claim by itself; non-Poisson data.
    """
    return gamma.ppf(conf, a + np.asarray(k), scale=1.0 / (b + np.asarray(T)))[()]


def cbi_zero_failure_requirement(p, c, theta, eps):
    """Failure-free exposure n such that P(rate <= p | no failure in n) >= c for EVERY prior that has
    P(rate <= eps) = theta (conservative Bayesian inference; Zhao, Robu, Flynn, Salako, Strigini,
    arXiv:1908.06540). Units of n are those of 1/p (miles, hours).

    n >= ln[(1 - theta) c / (theta (1 - c))] / (p - eps)

    Derivation  Likelihood of no failure L(x) = exp(-n x). The posterior share of {x <= p} is smallest
                when the mass theta on [0, eps] sits where L is smallest (x = eps), and the mass
                1 - theta sits above p where L is largest (x just above p); mass in (eps, p] would only
                help. So the worst confidence is theta L(eps) / (theta L(eps) + (1-theta) L(p)); setting
                it >= c and solving gives the rule.
    Approximation The paper uses a per-mile Bernoulli likelihood (1 - x)^n, where p - eps is replaced by
                ln((1-eps)/(1-p)) >= p - eps. The form here is exact for a Poisson process and, for the
                Bernoulli model, too large by a relative (p + eps)/2: conservative.
    Range       0 <= eps < p, 0 < theta < 1. If c <= theta the prior alone suffices (returns 0).
    Fails       theta or eps not justified by engineering evidence; a rate that changes over the exposure.
    """
    if not (0 <= eps < p and 0 < theta < 1 and 0 < c < 1):
        raise ValueError("need 0 <= eps < p and theta, c in (0, 1)")
    return max(0.0, float(np.log((1 - theta) * c / (theta * (1 - c))) / (p - eps)))


def update_carry_over(phi, n_old, p, c, theta, eps):
    """New failure-free exposure n needed for P(new rate <= p | data) >= c, when the old release ran n_old
    without failure and its evidence counts only through P(new rate <= old rate) >= phi.

    Prior knowledge: P(old rate <= eps) = theta and P(new rate <= old rate) >= phi; nothing about their
    dependence. Returns inf if no amount of new exposure is enough (phi <= 1 - theta).

    Derivation  x = old rate, y = new rate, L = exp(-n_old x - n y). The claim holds for every prior iff
                the smallest E[L (1{y <= p} - c)] is >= 0: a linear programme over priors. Split by
                I = {x <= eps} and J = {y <= x}; in each of the four cells the smallest integrand is
                  I J    ( 1-c) e^{-(n_old + n) eps}   at x = y = eps
                  I ~J      -c  e^{-n p}               at x = 0, y = p+
                  ~I J      -c  e^{-(n_old + n) p}     at x = y = p+
                  ~I ~J     -c  e^{-n_old eps - n p}   at x = eps+, y = p+
                The adversary avoids J but must put mass >= phi there. Doing so costs least inside ~I, so
                P(~I J) = min(phi, 1 - theta) and P(I J) = m = max(0, phi + theta - 1). If m = 0 the sum of
                mass * cell is negative for every n. If m > 0, then phi > 1 - theta, so ~I J takes all of
                1 - theta and ~I ~J is empty. Solving sum(mass * cell) >= 0 for n:
                  n >= ln{ c [1 - phi + (1 - theta) e^{-n_old p}] / [m (1-c) e^{-n_old eps}] } / (p - eps).
                phi = 1 gives cbi_zero_failure_requirement - n_old (full carry-over).
    Assumptions Poisson failures in both releases, constant rates, same operating profile; theta, eps and
                phi justified before the data.
    Fails       phi not justified (e.g. an update that adds a failure mode); a changed ODD. If the new
                release has its own prior evidence, cbi_zero_failure_requirement is a separate claim.
    """
    if not (0 <= phi <= 1 and n_old >= 0 and 0 <= eps < p and 0 < theta < 1 and 0 < c < 1):
        raise ValueError("argument out of range")
    both = phi + theta - 1
    if both <= 1e-12:
        return float("inf")
    against = 1 - phi + (1 - theta) * np.exp(-n_old * p)
    log = np.log(c * against / (both * (1 - c))) + n_old * eps
    return max(0.0, float(log / (p - eps)))
