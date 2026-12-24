"""Estimators and bounds for what has not been seen: missing mass, richness, surprises, blind zones."""
from __future__ import annotations

import numpy as np

from .bounds import clopper_pearson_lower, poisson_upper


def good_turing(f1, n):
    """Good-Turing estimate f1/n of the missing mass (probability of a type not yet seen), from f1 types
    seen exactly once in n draws. Point estimate, not a bound; needs i.i.d. draws over fixed types."""
    return (np.asarray(f1) / n)[()]


def missing_mass_upper(f1, n, conf):
    """Upper bound on the missing mass U: f1/n + (1 + sqrt 2) sqrt(ln(2/delta)/n), delta = 1 - conf.

    Statement   P(U <= bound) >= conf for every distribution over types.
    Assumptions n i.i.d. draws from a fixed distribution; type labels fixed before looking at the data.
    Derivation  (1) Berend & Kontorovich 2013, Theorem 1: P(U >= E U + t) <= exp(-n t^2); so with
                    probability 1 - delta/2, U <= E U + sqrt(ln(2/delta)/n).
                (2) E U = sum p (1-p)^n <= sum p (1-p)^(n-1) = E[f1/n].
                (3) Changing one draw changes f1 by at most 2. McDiarmid: P(E[f1/n] - f1/n >= t)
                    <= exp(-n t^2 / 2); so with probability 1 - delta/2,
                    E[f1/n] <= f1/n + sqrt(2 ln(2/delta)/n).
                The union bound adds the two margins. Capped at 1.
    Fails       Autocorrelated frames or drives, triggered or curated logs, types refined afterwards, a
                changed ODD or software. The margin shrinks only as 1/sqrt(n): useless for small targets.
                The mass of unseen types is not their risk.
    """
    if not 0 < conf < 1:
        raise ValueError("conf must lie in (0, 1)")
    margin = (1 + np.sqrt(2)) * np.sqrt(np.log(2 / (1 - conf)) / n)
    return np.minimum(np.asarray(f1) / n + margin, 1.0)[()]


def chao1(s_obs, f1, f2):
    """Bias-corrected Chao1 estimate of the number of types: s_obs + f1 (f1 - 1) / (2 (f2 + 1)).

    f1, f2: types seen once, twice. It estimates a LOWER bound on richness (Chao 1984), says nothing about
    risk, and fails for non-i.i.d. sampling or a search that cannot reach some types."""
    return s_obs + f1 * (f1 - 1) / (2.0 * (f2 + 1))


def lincoln_petersen(n1, n2, m, chapman=True):
    """Capture-recapture estimate of the total number of items: two analyses find n1 and n2, m in common.

    chapman=True: (n1+1)(n2+1)/(m+1) - 1 (Chapman 1951, finite for m = 0); else n1 n2 / m.
    Assumes a closed set, independent analyses and equally findable items. Shared training, checklists or
    data make findings correlated and bias the total LOW. A warning sign, not a bound."""
    if not 0 <= m <= min(n1, n2):
        raise ValueError("need 0 <= m <= min(n1, n2)")
    if chapman:
        return (n1 + 1) * (n2 + 1) / (m + 1) - 1
    return n1 * n2 / m if m else float("inf")


def unlisted_risk_upper(k_unlisted, hours, hbar, power_lower, conf):
    """Upper bound (1/h) on the harm rate from unlisted conditions: Poisson_upper(k, hours) * hbar / power.

    k_unlisted: reviewed surprises with an unlisted condition; hbar: cap on harm probability per such
    encounter; power_lower: lower bound on P(surprise test and review see it | condition present).

    Statement   P(harm rate <= bound) >= conf, GIVEN that hbar and power_lower are true. An error rate
                used for power_lower adds to 1 - conf (union bound).
    Assumptions Encounters with the condition are Poisson; each is detected independently with probability
                pi >= power_lower, for every unlisted condition; harm probability <= hbar.
    Derivation  Detections are a thinned Poisson process with rate lam pi, so lam pi <= Poisson bound;
                divide by power_lower, multiply by hbar.
    Fails       A condition that leaves no residual (pi near 0, the blind zone), a harm cap that does not
                hold, hours that do not represent use.
    """
    if not (0 < power_lower <= 1 and hbar >= 0):
        raise ValueError("need 0 < power_lower <= 1 and hbar >= 0")
    return (poisson_upper(k_unlisted, hours, conf) * hbar / power_lower)[()]


def blind_zone_release_probability(f, power, T):
    """Probability that a hidden condition met at rate f (1/h), detected with probability power per
    encounter, produces no detection in T hours: exp(-f power T). Poisson encounters, independent
    detections; fails for clustered exposure (then the probability of seeing nothing is higher)."""
    return np.exp(-np.asarray(f) * power * np.asarray(T))[()]


def surprise_power_lower(k_found, n_seeded, conf):
    """Lower bound on detection power: Clopper-Pearson for k_found of n_seeded seeded anomalies.

    Statement   P(power >= bound) >= conf, for the population the seeds were drawn from.
    Assumptions Independent seeds, representative of real unlisted conditions, reviewers blind to them.
    Fails       Seeds easier to see than real conditions; this cannot be tested from the data."""
    return clopper_pearson_lower(k_found, n_seeded, conf)
