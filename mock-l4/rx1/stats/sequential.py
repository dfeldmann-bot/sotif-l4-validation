"""Sequential monitoring of a Poisson rate: SPRT and e-processes. k events in T hours.

Why e-processes: E_t is a non-negative supermartingale with E_0 = 1 under every rate <= lam0, so by Ville's
inequality P(E_t >= 1/alpha at any time t) <= alpha, however often one looks and whenever one stops.
"""
from __future__ import annotations

import numpy as np
from scipy.special import gammaincc, gammaln
from scipy.stats import poisson


def _check_sprt(lam0, lam1, alpha, beta):
    if not (0 < lam0 < lam1 and alpha > 0 and beta > 0 and alpha + beta < 1):
        raise ValueError("need 0 < lam0 < lam1, alpha > 0, beta > 0, alpha + beta < 1")


def sprt_poisson(k, T, lam0, lam1, alpha, beta):
    """Wald's sequential probability ratio test of H0: rate = lam0 against H1: rate = lam1 > lam0.

    Returns "reject_h0" (alarm), "accept_h0" or "continue". alpha: target false alarm, beta: target miss.
    Statement   Stop when LLR = k ln(lam1/lam0) - (lam1 - lam0) T leaves
                (ln(beta/(1-alpha)), ln((1-beta)/alpha)).
    Assumptions Poisson process with constant rate; hypotheses fixed in advance; looked at continuously.
    Derivation  Wald 1945. His thresholds give actual error rates a <= alpha/(1-beta),
                b <= beta/(1-alpha) and a + b <= alpha + beta, not exactly alpha and beta.
    Fails       Changing rate; rates between lam0 and lam1 (no error statement, long duration).
    """
    _check_sprt(lam0, lam1, alpha, beta)
    llr = k * np.log(lam1 / lam0) - (lam1 - lam0) * T
    if llr >= np.log((1 - beta) / alpha):
        return "reject_h0"
    if llr <= np.log(beta / (1 - alpha)):
        return "accept_h0"
    return "continue"


def sprt_zero_failure_time(lam0, lam1, alpha, beta):
    """Event-free hours after which sprt_poisson accepts H0: ln((1-alpha)/beta) / (lam1 - lam0).

    Derivation: set k = 0 in the accept condition. Assumptions as sprt_poisson.
    """
    _check_sprt(lam0, lam1, alpha, beta)
    return float(np.log((1 - alpha) / beta) / (lam1 - lam0))


def e_value_simple(k, T, lam0, lam1):
    """Likelihood ratio e-value (lam1/lam0)^k exp(-(lam1 - lam0) T) for a fixed alternative lam1 >= lam0.

    Statement   E_t is a supermartingale for every true rate lam <= lam0.
    Proof       Independent increments, and E[E_t] for a Poisson(lam t) count is
                exp(t (lam (lam1/lam0 - 1) - (lam1 - lam0))) = exp(t (lam1 - lam0)(lam/lam0 - 1)) <= 1.
    Fails       lam1 < lam0 (then E_t grows on average when lam < lam0; rejected here); non-Poisson events.
    """
    if not 0 < lam0 <= lam1:
        raise ValueError("need 0 < lam0 <= lam1")
    with np.errstate(over="ignore"):
        return np.exp(np.asarray(k) * np.log(lam1 / lam0) - (lam1 - lam0) * np.asarray(T))[()]


def _log_gammaincc(s, x):
    """ln of the regularised upper incomplete gamma Q(s, x), also where Q underflows."""
    s, x = np.broadcast_arrays(np.asarray(s, dtype=float), np.asarray(x, dtype=float))
    out = np.empty(s.shape)
    far = x > s + 1.0
    out[~far] = np.log(gammaincc(s[~far], x[~far]))
    if far.any():       # Legendre continued fraction, modified Lentz method
        s, x = s[far], x[far]
        tiny = 1e-300
        b = x + 1.0 - s
        c = np.full(x.shape, 1.0 / tiny)
        d = 1.0 / b
        h = d.copy()
        for i in range(1, 1000):
            an = -i * (i - s)
            b = b + 2.0
            d = an * d + b
            d = 1.0 / np.where(np.abs(d) < tiny, tiny, d)
            c = b + an / c
            c = np.where(np.abs(c) < tiny, tiny, c)
            step = d * c
            h = h * step
            if np.all(np.abs(step - 1.0) < 1e-12):
                break
        else:
            raise ArithmeticError("continued fraction did not converge")
        out[far] = -x + s * np.log(x) - gammaln(s) + np.log(h)
    return out


def e_value_mixture(k, T, lam0, a, b):
    """e-value averaged over alternatives lam ~ Gamma(shape a, rate b) truncated to lam > lam0.

    E = int_{lam0}^inf (lam/lam0)^k exp(-(lam - lam0) T) pi(lam) dlam
      = lam0^-k exp(lam0 T) b^a Gamma(k+a) Q(k+a, (T+b) lam0) / (Gamma(a) Q(a, b lam0) (T+b)^(k+a)),
    Q = regularised upper incomplete gamma function.

    Statement   E_t is a supermartingale for every true rate lam <= lam0 (E_0 = 1).
    Proof       Every lam1 in the support has lam1 > lam0, so each e_value_simple is a non-negative
                supermartingale under every rate <= lam0; a mixture with fixed weights pi is one too
                (Fubini). The untruncated mixture is NOT: its parts with lam1 < lam0 are submartingales
                for rates below lam0.
    Assumptions Poisson process; a, b, lam0 fixed before the data.
    Fails       Over-dispersed events; a, b or lam0 tuned on the monitored data.
    """
    k, T = np.broadcast_arrays(np.asarray(k, dtype=float), np.asarray(T, dtype=float))
    log_e = (-k * np.log(lam0) + lam0 * T + a * np.log(b) - gammaln(a) - _log_gammaincc(a, b * lam0)
             + gammaln(k + a) + _log_gammaincc(k + a, (T + b) * lam0) - (k + a) * np.log(T + b))
    with np.errstate(over="ignore"):
        return np.exp(log_e)[()]


def alarm_count(T, lam0, alpha, kind):
    """Smallest event count at exposure T (hours, scalar) that raises an alarm against the limit rate lam0.

    kind "fixed"      one-look Poisson test: P(N >= k | lam0 T) <= alpha. Valid for ONE pre-planned look.
         "e_simple"   e_value_simple with lam1 = 2 lam0 reaches 1/alpha. Valid at any time.
         "e_mixture"  e_value_mixture with a = 1, b = 1/lam0 reaches 1/alpha. Valid at any time.
    """
    if kind == "fixed":
        return int(poisson.isf(alpha, lam0 * T)) + 1
    if kind == "e_simple":
        def value(k):
            return e_value_simple(k, T, lam0, 2.0 * lam0)
    elif kind == "e_mixture":
        def value(k):
            return e_value_mixture(k, T, lam0, 1.0, 1.0 / lam0)
    else:
        raise ValueError(f"unknown kind {kind!r}")
    if value(0) >= 1.0 / alpha:
        return 0
    lo, hi = 0, 1                                   # e increases with k: double, then bisect
    while value(hi) < 1.0 / alpha:
        lo, hi = hi, 2 * hi
    while hi - lo > 1:
        mid = (lo + hi) // 2
        lo, hi = (lo, mid) if value(mid) >= 1.0 / alpha else (mid, hi)
    return hi


def repeated_fixed_test_false_alarm(lam, lam0, alpha, look_hours, n_looks, n_paths, seed):
    """Share of simulated Poisson(lam) histories in which the one-look test, repeated n_looks times every
    look_hours on the cumulative count, alarms at least once. Shows the inflation above alpha."""
    counts = np.random.default_rng(seed).poisson(lam * look_hours, (n_paths, n_looks)).cumsum(axis=1)
    limit = np.array([alarm_count(look_hours * j, lam0, alpha, "fixed") for j in range(1, n_looks + 1)])
    return float(np.mean((counts >= limit).any(axis=1)))
