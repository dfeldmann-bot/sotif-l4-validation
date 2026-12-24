"""One-sided confidence bounds; conf = 1 - alpha. Scalars give scalars, arrays broadcast.

A bound at level conf means: for every true value, P(bound holds) >= conf over repeated data, provided the
stated assumptions hold. Counts must come from a plan fixed in advance (see rx1.stats.sequential otherwise).
"""
from __future__ import annotations

import numpy as np
from scipy.stats import beta, chi2, t


def _conf(conf):
    if not np.all((np.asarray(conf) > 0) & (np.asarray(conf) < 1)):
        raise ValueError("conf must lie in (0, 1)")


def _count(k, n=None):
    k = np.asarray(k)
    if np.any(k < 0) or (n is not None and np.any(k > n)):
        raise ValueError("count out of range")
    return k


def poisson_factor(k, conf):
    """Upper bound on a Poisson mean after k events: chi2_conf(2k + 2) / 2.

    Assumptions and derivation: see poisson_upper (this is that bound times T).
    """
    _conf(conf)
    return (chi2.ppf(conf, 2 * _count(k) + 2) / 2.0)[()]


def poisson_upper(k, T, conf):
    """Upper bound on a rate (1/h) after k events in T hours (Garwood 1936).

    Statement   P(lam <= bound) >= conf for every lam.
    Assumptions Events form a homogeneous Poisson process; T was fixed before the data were seen.
    Derivation  Invert the lower tail: the bound solves P(N <= k | lam T) = 1 - conf, and
                P(N <= k | mu) = P(chi2(2k+2) > 2 mu). Discreteness makes it conservative.
    Fails       Clustered events (over-dispersion), a rate that drifts, stopping when the count looks good,
                exposure that does not represent use.
    """
    if np.any(np.asarray(T) <= 0):
        raise ValueError("T must be positive")
    return (poisson_factor(k, conf) / T)[()]


def poisson_lower(k, T, conf):
    """Lower bound on a rate (1/h): chi2_{1-conf}(2k) / (2T), and 0 for k = 0.

    Statement   P(lam >= bound) >= conf.
    Assumptions Homogeneous Poisson process, T fixed in advance.
    Derivation  The bound solves P(N >= k | lam T) = 1 - conf (Garwood 1936).
    Fails       As poisson_upper.
    """
    _conf(conf)
    k = _count(k)
    if np.any(np.asarray(T) <= 0):
        raise ValueError("T must be positive")
    return (np.where(k > 0, chi2.ppf(1.0 - conf, 2 * np.maximum(k, 1)) / 2.0, 0.0) / T)[()]


CLUSTER_MIN = 10   # drives with at least one event below which clustered_rate_upper refuses


def clustered_rate_upper(counts, hours, conf):
    """Upper bound on a rate (1/h) of clustered events, from the counts and hours of each drive (arrays).

    The drive is the independent unit. Returns the larger of the Garwood bound on the total count and a
    skewness-corrected one-sided t bound on sum(counts) / sum(hours).

    Statement   APPROXIMATE: P(rate <= bound) is about conf or more.
    Assumptions Drives i.i.d. (hours and count together); finite third moment; rate = E count / E hours.
    Derivation  Ratio estimator R with residuals d = count - R hours, linearised: the pivot is the mean of d
                over its standard error. Skewness is removed with the monotone cubic transformation of
                Hall 1992 (J. R. Stat. Soc. B 54, 221-228), W + g W^2/3 + g^2 W^3/27 + g/(6n), inverted at
                -t_{n-1}(conf)/sqrt(n). The Garwood term guards against under-dispersed samples.
    When good   Simulated at conf 0.95 to 0.9995 from 2,000 drives and about 30 clusters upwards (Gamma-
                Poisson; rare clusters of mean size 3): coverage at nominal. With CLUSTER_MIN = 10 or more
                drives with events, no under-coverage was seen down to about 8 expected clusters (also
                geometric size 10).
    When not    Fewer than CLUSTER_MIN drives with events: raises ValueError, because a sample with few or
                no events cannot show the cluster size (without this rule coverage fell to 0.87 at nominal
                0.95). Unreliable too for heavier cluster-size tails than tested, dependence between
                drives, a drifting rate. poisson_upper is valid for few events only if clustering is ruled
                out by argument.
    """
    c, h = np.asarray(counts, dtype=float), np.asarray(hours, dtype=float)
    _conf(conf)
    if c.ndim != 1 or c.shape != h.shape or np.any(c < 0) or np.any(h <= 0):
        raise ValueError("need one count >= 0 and one positive duration per drive")
    if np.count_nonzero(c) < CLUSTER_MIN:
        raise ValueError(f"fewer than {CLUSTER_MIN} drives with events: cluster size cannot be estimated")
    d = c - c.sum() / h.sum() * h
    return float(_hall_ratio_upper(c.size, c.sum(), h.sum(), np.sum(d**2), np.sum(d**3), conf))


def _hall_ratio_upper(n, count, hours, sum_d2, sum_d3, conf):
    """clustered_rate_upper from the sufficient statistics over n drives (arrays allowed), without the guard."""
    s = np.sqrt(sum_d2 / (n - 1))
    g = np.divide(sum_d3 / n, s**3, out=np.zeros(np.shape(s)), where=s > 0)
    y = -t.ppf(conf, n - 1) / np.sqrt(n) - g / (6 * n)
    w = np.divide(3 * (np.cbrt(1 + g * y) - 1), g, out=np.array(y, dtype=float), where=np.abs(g) > 1e-9)
    hall = count / hours - s / (hours / n) * w
    return np.maximum(hall, poisson_upper(count, hours, conf))[()]


def clopper_pearson_upper(k, n, conf):
    """Upper bound on a probability after k successes in n trials (Clopper & Pearson 1934).

    Statement   P(p <= bound) >= conf for every p.
    Assumptions Independent trials with the same p; n fixed in advance.
    Derivation  The bound solves P(Bin(n, p) <= k) = 1 - conf, the Beta(k+1, n-k) quantile at conf.
                k = 0 gives 1 - (1 - conf)^(1/n).
    Fails       Dependent trials (frames of one encounter), a sampling distribution that differs from use,
                a simulator that differs from reality (the bound is about the sampled model only).
    """
    _conf(conf)
    k = _count(k, n)
    return np.where(k < n, beta.ppf(conf, k + 1, np.maximum(n - k, 1)), 1.0)[()]


def clopper_pearson_lower(k, n, conf):
    """Lower bound on a probability: Beta(k, n-k+1) quantile at 1 - conf, and 0 for k = 0.

    Statement   P(p >= bound) >= conf.
    Assumptions and failure cases as clopper_pearson_upper.
    Derivation  The bound solves P(Bin(n, p) >= k) = 1 - conf.
    """
    _conf(conf)
    k = _count(k, n)
    return np.where(k > 0, beta.ppf(1.0 - conf, np.maximum(k, 1), n - k + 1), 0.0)[()]


def thinned_upper(k, n, b, conf):
    """Upper bound on a mean probability E[p] from thinned counts: b * Clopper-Pearson(k, n).

    Statement   P(E[p] <= bound) >= conf.
    Assumptions Runs are i.i.d.; run i draws harm yes/no with probability p_i / b, and p_i <= b always.
    Derivation  Each yes/no is then Bernoulli with probability E[p]/b, whatever the spread of p_i,
                so k is binomial and the Clopper-Pearson bound on E[p]/b is valid.
    Fails       b below the largest possible p (the draw saturates and E[p] is under-counted); runs that
                are not i.i.d. (stratified or quasi-random designs are not covered by this argument).
    """
    if not np.all((np.asarray(b) > 0) & (np.asarray(b) <= 1)):
        raise ValueError("b must lie in (0, 1]")
    return (b * np.asarray(clopper_pearson_upper(k, n, conf)))[()]


def bonferroni_conf(alpha_total, m):
    """Confidence per bound so that m bounds hold together with probability >= 1 - alpha_total.

    Assumptions None on dependence. Derivation: union bound, P(any of m fails) <= m * alpha_total / m.
    Fails when m is smaller than the number of bounds actually used (bounds added after seeing data).
    """
    if not 0 < alpha_total < 1 or m < 1:
        raise ValueError("need 0 < alpha_total < 1 and m >= 1")
    return 1.0 - alpha_total / m


def weighted_upper(values, wmax, conf, method="bernstein"):
    """Upper bound on the mean of i.i.d. values in [0, wmax], e.g. importance weight times failure flag.

    values: samples along the last axis (leading axes are separate data sets).

    Statement   P(E[V] <= bound) >= conf, at finite n, for any distribution on [0, wmax].
    Assumptions i.i.d. samples from a proposal frozen before they were drawn; 0 <= V <= wmax everywhere,
                including where no sample fell.
    Derivation  With Z = V/wmax, delta = 1 - conf, sample variance s2 (divisor n - 1):
                "bernstein"  E Z <= mean + sqrt(2 s2 ln(2/delta) / n) + 7 ln(2/delta) / (3 (n - 1))
                             (empirical Bernstein, Maurer & Pontil 2009, Theorem 4, arXiv:0907.3740)
                "hoeffding"  E Z <= mean + sqrt(ln(1/delta) / (2n))   (Hoeffding 1963)
                The result is capped at wmax. Choose the method before seeing the data: taking the smaller
                of the two afterwards needs delta/2 each.
    Fails       wmax smaller than the true largest weight (a region the proposal under-covers); a
                proposal adapted on the same samples. Very loose when the mean is far below wmax / n.
    """
    _conf(conf)
    if not wmax > 0:
        raise ValueError("wmax must be positive")
    z = np.asarray(values, dtype=float) / wmax
    if np.any(z < 0) or np.any(z > 1):
        raise ValueError("values must lie in [0, wmax]")
    n, delta = z.shape[-1], 1.0 - conf
    if method == "bernstein":
        log = np.log(2.0 / delta)
        margin = np.sqrt(2.0 * z.var(axis=-1, ddof=1) * log / n) + 7.0 * log / (3.0 * (n - 1))
    elif method == "hoeffding":
        margin = np.sqrt(np.log(1.0 / delta) / (2.0 * n))
    else:
        raise ValueError(f"unknown method {method!r}")
    return (wmax * np.minimum(z.mean(axis=-1) + margin, 1.0))[()]


def is_zero_failure_upper(n, wmax, conf):
    """Upper bound on p after n importance samples without any failure: p <= wmax * L / n, L = ln(1/(1-conf)).

    wmax must bound the weight f/q on every possible failure region, also regions nobody has discovered.
    A wmax taken from the sampled or the known regions is not enough, and no sample can check it.

    Statement   If no failure occurred: p <= bound, with confidence conf.
    Assumptions n i.i.d. draws from a frozen proposal q; f/q <= wmax on the whole failure set F (so q > 0
                wherever f > 0 and failure is possible).
    Derivation  p = int_F (f/q) q <= wmax q(F). Zero failures in n draws give the Clopper-Pearson bound
                q(F) <= 1 - (1-conf)^(1/n) <= L/n.
    Fails       A failure region with weight above wmax: the proposal rarely visits it, so "no failure"
                is likely and the bound is far too small.
    """
    _conf(conf)
    if np.any(np.asarray(n) < 1) or not wmax > 0:
        raise ValueError("need n >= 1 and wmax > 0")
    return np.minimum(wmax * np.log(1.0 / (1.0 - conf)) / n, 1.0)[()]


def product_sum_upper(terms):
    """Upper bound on sum_k lam_k * q_k from terms [(lam_upper_k, q_upper_k)], all non-negative.

    Statement   sum lam_k q_k <= bound whenever every input bound holds at the same time.
    Assumptions Each input is a valid upper bound. The joint confidence is at least 1 - (sum of the error
                rates of the distinct input bounds), by the union bound; choose them with bonferroni_conf.
    Derivation  Products and sums of non-negative numbers are monotone.
    Fails       Quoting the confidence of one input for the sum; negative terms.
    """
    t = np.asarray(terms, dtype=float).reshape(-1, 2)
    if np.any(t < 0):
        raise ValueError("bounds must be non-negative")
    return float(np.sum(t[:, 0] * t[:, 1]))
