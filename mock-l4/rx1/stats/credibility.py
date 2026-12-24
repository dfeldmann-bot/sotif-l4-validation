"""Corrections for simulator error and parameter uncertainty."""
from __future__ import annotations

import numpy as np
from scipy.stats import nct, norm, t

from .bounds import _conf, clopper_pearson_upper

MIN_DISAGREE = 10   # yes/no pairs that differ, below which the CLT intervals refuse


def normal_margin(mu, sd, m, z, conf):
    """Pass margin that exceeds mu_true + z sigma_true with confidence conf, from m paired errors.

    mu, sd: mean and standard deviation (divisor m - 1) of (simulated - real) margin; z > 0 in units of sigma.

    Statement   P(margin >= mu_true + z sigma_true) = conf (exact one-sided normal tolerance bound).
    Assumptions Errors i.i.d. normal, the same in every scenario and near the pass/fail boundary.
    Derivation  sqrt(m) (mu_true + z sigma_true - mu) / sd is noncentral t with m - 1 degrees of freedom and
                noncentrality z sqrt(m): margin = mu + sd nct.ppf(conf, m-1, z sqrt m) / sqrt m.
    Fails       Non-normal errors: Phi(-z) is only as good as the normal tail, which m pairs cannot show for
                large z. (The earlier form mu + z sigma_upper ignores the error of mu and under-covers:
                0.72, 0.84, 0.93 at conf 0.95, m = 240, z = 0.5, 1, 3.)
    """
    _conf(conf)
    if not (np.all(np.asarray(z) > 0) and np.all(np.asarray(m) >= 2) and np.all(np.asarray(sd) >= 0)):
        raise ValueError("need z > 0, m >= 2, sd >= 0")
    return (mu + np.asarray(sd) * nct.ppf(conf, m - 1, z * np.sqrt(m)) / np.sqrt(m))[()]


def corner_region(theta_hat, cov, conf):
    """Box (lo, hi) that contains all d parameters together with probability >= conf.

    lo, hi = theta_hat -/+ z_{1 - (1-conf)/(2d)} sqrt(diag cov).
    Derivation  Bonferroni over d parameters and two sides; any correlation allowed.
    Assumptions Estimator approximately normal, unbiased, cov known.
    Fails       Small samples, bounded or skewed parameters. The box covers parameters; the largest q over
                the box is at a corner only if q is monotone in each parameter.
    """
    _conf(conf)
    theta_hat = np.asarray(theta_hat, dtype=float)
    half = norm.ppf(1.0 - (1.0 - conf) / (2 * theta_hat.size)) * np.sqrt(np.diag(np.atleast_2d(cov)))
    return theta_hat - half, theta_hat + half


def bootstrap_inflation(ln_q_samples, conf, ln_q_hat):
    """Parameter-uncertainty factor for q_hat from B parametric-bootstrap values ln q*.

    factor = max(1, exp(u - ln q_hat), exp(ln q_hat - l)), with u, l the order statistics of rank
    ceil((B+1) conf) and floor((B+1)(1-conf)): the larger of the percentile and the basic bootstrap bound.
    Needs (B+1)(1-conf) >= 1. A sample q* = 0 in the lower tail gives an infinite factor.

    Statement   APPROXIMATE: q_hat * factor is an upper bound on q at about level conf.
    Assumptions The fitted family is right; ln q smooth in the parameters.
    Fails       No finite-sample guarantee. The percentile factor alone adds the estimator bias again: for
                q = P(N > thr) at z = 4 it missed 5.6 / 1.8 times the nominal rate at m = 50 / 240 data
                (conf 0.998) and 1.6 / 1.25 times at 0.95; the basic factor missed at most 0.5 times in
                those four cases, which is not a general proof. Wrong family (handled by the tail envelope);
                q_hat = 0 (rejected). A level such as 0.9997 needs thousands of samples: see delta_inflation.
    """
    _conf(conf)
    s = np.sort(np.asarray(ln_q_samples, dtype=float))
    b = s.size
    if (b + 1) * (1 - conf) < 1 - 1e-9:
        raise ValueError(f"{b} bootstrap samples are too few for conf {conf}: need (B+1)(1-conf) >= 1")
    if not np.isfinite(ln_q_hat) or np.isnan(s).any():
        raise ValueError("ln q_hat must be finite and samples must not be NaN")
    rank = int(np.ceil((b + 1) * conf - 1e-9))
    percentile, basic = s[rank - 1] - ln_q_hat, ln_q_hat - s[b - rank]
    return float(np.exp(max(0.0, percentile, basic)))


def delta_inflation(grad, cov, conf):
    """Parameter-uncertainty factor exp(z_conf sqrt(grad' cov grad)) for q_hat, conf >= 0.5.

    grad: gradient of ln q in the parameters at the estimate; cov: covariance of the estimators.

    Statement   APPROXIMATE (delta method): q_hat * factor is an upper bound on q at about level conf.
    Assumptions Estimators about normal and unbiased, ln q close to linear within their spread.
    Fails       As bootstrap_inflation: no guarantee, small samples, curved ln q, wrong family, q_hat = 0.
                It can miss more often than nominal for tail probabilities from few data.
    """
    _conf(conf)
    g = np.asarray(grad, dtype=float)
    var = float(g @ np.atleast_2d(cov) @ g)
    if conf < 0.5 or not var >= 0:
        raise ValueError("need conf >= 0.5 and a positive semidefinite cov")
    return float(np.exp(norm.ppf(conf) * np.sqrt(var)))


def binary_transfer_upper(n_miss, n_pairs, p_sim_upper, conf):
    """Upper bound on a real yes/no probability: p_sim_upper + Clopper-Pearson_upper(n_miss, n_pairs, conf).

    n_miss: pairs where reality failed and the simulator did not; p_sim_upper: upper bound on the
    simulator's failure probability.

    Statement   P(F=1) <= bound with confidence >= 1 - (1 - conf) - (error rate of p_sim_upper).
    Assumptions n_pairs i.i.d. pairs from the distribution of use; p_sim_upper holds for that distribution.
    Derivation  P(F) <= P(G) + P(F, not G); union bound over the two bounds. To get total error alpha, give
                each bonferroni_conf(alpha, 2).
    Fails       Pairs placed by design (e.g. near the boundary) instead of drawn from use. Never below
                about ln(1/(1-conf)) / n_pairs.
    """
    if not np.all((np.asarray(p_sim_upper) >= 0) & (np.asarray(p_sim_upper) <= 1)):
        raise ValueError("p_sim_upper must lie in [0, 1]")
    return np.minimum(p_sim_upper + clopper_pearson_upper(n_miss, n_pairs, conf), 1.0)[()]


def _paired(real, sim_paired, sim_extra, conf):
    _conf(conf)
    real, sim_paired, sim_extra = (np.asarray(a, dtype=float) for a in (real, sim_paired, sim_extra))
    if real.ndim != 1 or real.shape != sim_paired.shape or real.size < 3 or sim_extra.size < 2:
        raise ValueError("need at least 3 pairs of equal length and 2 extra runs")
    yes_no = np.isin(real, (0, 1)).all() and np.isin(sim_paired, (0, 1)).all()
    if yes_no and np.count_nonzero(real != sim_paired) < MIN_DISAGREE:
        raise ValueError(f"yes/no data with fewer than {MIN_DISAGREE} disagreeing pairs: the CLT interval "
                         "is far too short; use binary_transfer_upper")
    return real, sim_paired, sim_extra


def _interval(mean, var, df, conf):
    half = t.ppf(conf, df) * np.sqrt(var)
    return float(mean), (float(mean - half), float(mean + half))


def control_variate(real, sim_paired, sim_extra, conf=0.95):
    """Mean of the real quantity from n paired runs and k extra simulator runs (Sim2Val, arXiv:2506.20553).

    mean = mean_n(real - beta sim_paired) + beta mean_k(sim_extra), beta = k/(n+k) b, b = least-squares slope
    of real on sim_paired. Returns (mean, (lo, hi)); lo and hi are EACH one-sided bounds at conf.

    Assumptions Pairs and extra runs i.i.d. from the same distribution; real linear in sim with normal
                residuals for small n, otherwise the CLT. Yes/no data need >= 10 disagreeing pairs.
    Derivation  The estimator is the double-sampling regression estimator mean(F) + b (mean_all(G) -
                mean_n(G)), mean_all over all n + k simulator runs. Variance
                b^2 var_all(G) / (n+k) + s^2 (1/n + (mean_all(G) - mean_n(G))^2 / SS_G), with s^2 the residual
                variance (divisor n - 2) and SS_G the sum of squares of G over the pairs; Student t, n - 2.
    Fails       Rare binary outcomes; heavy tails; a curved relation at small n; pairs from other
                conditions than the extra runs.
    """
    f, g, extra = _paired(real, sim_paired, sim_extra, conf)
    n = f.size
    dg = g - g.mean()
    ss = np.sum(dg**2)
    b = np.sum(dg * (f - f.mean())) / ss if ss > 0 else 0.0
    every = np.concatenate([g, extra])
    shift = every.mean() - g.mean()
    s2 = np.sum((f - f.mean() - b * dg) ** 2) / (n - 2)
    var = b**2 * every.var(ddof=1) / every.size + s2 * (1 / n + (shift**2 / ss if ss > 0 else 0.0))
    return _interval(f.mean() + b * shift, var, n - 2, conf)


def ppi_mean(real, sim_paired, sim_extra, conf=0.95):
    """Prediction-powered mean (Angelopoulos et al., arXiv:2301.09633): mean_k(sim_extra) +
    mean_n(real - sim_paired). Returns (mean, (lo, hi)); lo and hi are EACH one-sided bounds at conf.

    Assumptions As control_variate, without linearity; CLT for both means.
    Derivation  Sum of two independent means; variance v1 + v2 = var(real - sim_paired)/n + var(sim_extra)/k,
                Student t with Welch-Satterthwaite degrees of freedom.
    Fails       As control_variate; wider than the plain mean when the simulator correlates poorly.
    """
    f, g, extra = _paired(real, sim_paired, sim_extra, conf)
    diff = f - g
    v1, v2 = diff.var(ddof=1) / f.size, extra.var(ddof=1) / extra.size
    denom = v1**2 / (f.size - 1) + v2**2 / (extra.size - 1)
    df = (v1 + v2) ** 2 / denom if denom > 0 else f.size - 1
    return _interval(diff.mean() + extra.mean(), v1 + v2, df, conf)
