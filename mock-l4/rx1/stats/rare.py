"""Rare-event methods on one interface (SPEC 7, "Small probability").

A Problem lives in independent standard normals u: failure where g(u) <= 0, harm h(u) in [0, h_max].
The target is p = E[h]. Every method is `method(problem, budget, conf, seed, **options) -> Estimate`;
Estimate.n counts every model evaluation. valid=True only if the upper bound holds without assuming that
no failure region was missed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
from scipy.optimize import brentq
from scipy.stats import chi2, ncx2, norm, t as student

from rx1 import kernels, twin
from rx1.contracts import LINE, NFAC, NVAR, Estimate, Injury, Kernel, LSParams
from rx1.stats.bounds import is_zero_failure_upper, thinned_upper, weighted_upper

CHUNK = 2_000_000       # numbers (rows x dim) generated at a time


@dataclass(frozen=True)
class Problem:
    """A limit state in independent standard normals U [n, dim].

    limit_state: U -> g [n], failure if g <= 0. harm: U -> h [n] in [0, h_max], 0 where g > 0
    (default 1 if g <= 0). truth: E[h]. direction: important direction for line sampling (default e0).
    both: U -> (g, h) from one model call, where g and h come from the same model.
    """
    name: str
    dim: int
    limit_state: Callable | None = None
    harm: Callable | None = None
    truth: float | None = None
    h_max: float = 1.0
    direction: np.ndarray | None = None
    both: Callable | None = None

    def evaluate(self, U):
        """(g, h) of the rows of U: one model evaluation per row."""
        if self.both is not None:
            return self.both(U)
        g = self.limit_state(U)
        return g, (g <= 0).astype(float) if self.harm is None else self.harm(U)


class _Model:
    """A problem plus the count of evaluated rows."""

    def __init__(self, problem):
        self.problem, self.n = problem, 0

    def __call__(self, U):
        self.n += len(U)
        return self.problem.evaluate(U)


def _sizes(n, dim):
    step = max(CHUNK // dim, 1)
    return [step] * (n // step) + ([n % step] if n % step else [])


def _clt_upper(x, conf):
    """mean + t quantile x standard error. Approximate; says nothing about values never drawn."""
    return float(x.mean() + student.ppf(conf, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x)))


def _bounded_upper(v, wmax, conf):
    """Upper bound on E[v] for i.i.d. v in [0, wmax] with E[v] = 0 only if no failure; holds at finite n.

    If every v is 0: wmax L / n, L = ln(1/delta) (is_zero_failure_upper; needs P(v > 0) >= E[v]/wmax).
    Else: empirical Bernstein (weighted_upper) at delta' = delta - (delta/2)^(7/3).
    Why the choice after seeing the data is allowed: the Bernstein bound is at least
    wmax 7 ln(2/delta) / (3 n). Below that value of E[v] it cannot miss, so only the zero branch can
    (probability <= delta). Above it, all-zero data have probability <= (delta/2)^(7/3) and the
    Bernstein branch misses with probability <= delta'. The sum is <= delta in both cases.
    """
    if not np.any(v):
        return float(is_zero_failure_upper(len(v), wmax, conf))
    delta = 1.0 - conf
    return float(weighted_upper(np.minimum(v, wmax), wmax, 1.0 - delta + (delta / 2) ** (7 / 3)))


def _result(method, p_hat, upper, conf, n, valid, assumptions, **diagnostics):
    return Estimate(method, float(p_hat), float(upper), conf, int(n), valid, tuple(assumptions), diagnostics)


def _two_bounds(method, v, wmax, conf, n, bound, assumptions, **diagnostics):
    """Estimate from i.i.d. weighted values v, with the CLT and the bounded-weight bound."""
    both = {"clt": _clt_upper(v, conf), "bounded": _bounded_upper(v, wmax, conf)}
    valid = bound == "bounded"
    extra = ("i.i.d. draws from a proposal frozen before them", f"every value in [0, {wmax:.4g}]") if valid \
        else ("normal approximation", "no failure region that the proposal practically never visits")
    return _result(method, v.mean(), both[bound], conf, n, valid, (*assumptions, *extra),
                   upper_clt=both["clt"], upper_bounded=both["bounded"], n_nonzero=int(np.count_nonzero(v)),
                   wmax=wmax, **diagnostics)


# ---- methods ------------------------------------------------------------------------------------------------

def crude_mc(problem, budget, conf, seed):
    """Plain sampling; thinned Clopper-Pearson bound (harm yes/no with probability h/h_max). Valid."""
    rng, model = np.random.default_rng(seed), _Model(problem)
    total, k = 0.0, 0
    for m in _sizes(budget, problem.dim):
        h = model(rng.standard_normal((m, problem.dim)))[1]
        total += h.sum()
        k += int(np.count_nonzero(rng.random(m) * problem.h_max < h))
    return _result("crude_mc", total / budget, thinned_upper(k, budget, problem.h_max, conf), conf, model.n,
                   True, ("i.i.d. draws", f"harm <= {problem.h_max:.4g}"), k=k)


def _boundary(model, x, steps=12, reach=2.0):
    """Point closest to the origin on the ray through x with g <= 0 (bisection), or None."""
    scale = np.linspace(0.0, reach, 17)[1:]
    fail = np.flatnonzero(model(scale[:, None] * x)[0] <= 0)
    if not len(fail):
        return None
    hi = scale[fail[0]]
    lo = hi - scale[0]
    for _ in range(steps):
        mid = 0.5 * (lo + hi)
        lo, hi = (lo, mid) if model((mid * x)[None])[0][0] <= 0 else (mid, hi)
    return hi * x


def _design_point(model, rng, n_level, max_levels=15, elite=0.1):
    """Pilot search: move the mean to the 10 % of samples with the smallest g (cross-entropy levels) until
    they fail, then project the mean onto g = 0 along its ray. Finds ONE region, the one g leads to."""
    mu = np.zeros(model.problem.dim)
    k = max(int(elite * n_level), 1)
    for _ in range(max_levels):
        Z = mu + rng.standard_normal((n_level, len(mu)))
        g = model(Z)[0]
        best = np.argsort(g, kind="stable")[:k]
        mu = Z[best].mean(axis=0)
        if g[best[-1]] <= 0:
            break
    point = _boundary(model, mu)
    return mu if point is None else point


def _level_size(budget, dim):
    """Samples per pilot level: budget/100 in [100, 2000], raised to 20 dim (at most budget/20), because the
    noise of the elite mean across the failure direction grows like sqrt(dim / elite)."""
    return int(max(np.clip(budget // 100, 100, 2000), min(20 * dim, budget // 20)))


def _density_ratio(Z, centres, a):
    """q/f of the mixture a N(0, I) + (1 - a)/K sum N(mu_k, I)."""
    with np.errstate(over="ignore"):
        shifted = sum(np.exp(Z @ mu - 0.5 * mu @ mu) for mu in centres)
    return a + (1.0 - a) / len(centres) * shifted


def _draw_mixture(rng, m, centres, a):
    """m i.i.d. draws of the mixture."""
    means = np.vstack([np.zeros_like(centres[0]), *centres])
    share = np.r_[a, np.full(len(centres), (1.0 - a) / len(centres))]
    return rng.standard_normal((m, means.shape[1])) + means[rng.choice(len(share), m, p=share)]


def _mixture_values(model, rng, n, centres, a):
    """v = h f/q for n draws from the frozen mixture."""
    out = []
    for m in _sizes(n, model.problem.dim):
        Z = _draw_mixture(rng, m, centres, a)
        h = model(Z)[1]
        out.append(h / _density_ratio(Z, centres, a))
    return np.concatenate(out)


def mean_shift_is(problem, budget, conf, seed, design=None):
    """Proposal N(mu*, I) with mu* from the pilot (or `design`); CLT bound. Not valid: weights are unbounded."""
    rng, model = np.random.default_rng(seed), _Model(problem)
    mu = _design_point(model, rng, _level_size(budget, problem.dim)) if design is None else np.asarray(design, float)
    n = budget - model.n
    out = []
    for m in _sizes(n, problem.dim):
        Z = mu + rng.standard_normal((m, problem.dim))
        h = model(Z)[1]
        out.append(h * np.exp(0.5 * mu @ mu - Z @ mu))
    v = np.concatenate(out)
    return _result("mean_shift_is", v.mean(), _clt_upper(v, conf), conf, model.n, False,
                   ("one failure region, at the design point", "normal approximation"),
                   design=mu, n_nonzero=int(np.count_nonzero(v)))


def defensive_is(problem, budget, conf, seed, a=0.1, bound="bounded", design=None):
    """Mixture a f + (1 - a) N(mu*, I): weights <= 1/a. bound = "bounded" (valid) or "clt".

    With no failure seen the bounded bound is h_max L / (a n), L = ln(1/(1 - conf))."""
    rng, model = np.random.default_rng(seed), _Model(problem)
    mu = _design_point(model, rng, _level_size(budget, problem.dim)) if design is None else np.asarray(design, float)
    v = _mixture_values(model, rng, budget - model.n, [mu], a)
    return _two_bounds(f"defensive_is_{bound}", v, problem.h_max / a, conf, model.n, bound,
                       (f"defensive share {a}",), design=mu)


def _clusters(X, max_k=6, min_cos=0.3, iterations=5):
    """Spherical k-means on the directions of the rows of X; seeds by farthest point. Returns labels."""
    D = X / np.linalg.norm(X, axis=1, keepdims=True)
    centres = [D[0]]
    while len(centres) < max_k:
        near = np.max(D @ np.array(centres).T, axis=1)
        i = int(np.argmin(near))
        if near[i] >= min_cos:
            break
        centres.append(D[i])
    C = np.array(centres)
    for _ in range(iterations):
        label = np.argmax(D @ C.T, axis=1)
        for j in range(len(C)):
            s = D[label == j].sum(axis=0)
            if np.linalg.norm(s) > 0:
                C[j] = s / np.linalg.norm(s)
    return np.argmax(D @ C.T, axis=1)


def _design_points(model, rng, budget, spread=3.0, margin=4.0):
    """The level-search point plus one point per direction cluster of failures of a wide N(0, spread^2 I)
    pilot; points more than `margin` further out than the nearest one, and duplicates, are dropped."""
    n_level = _level_size(budget, model.problem.dim)
    found = [_design_point(model, rng, n_level)]
    Z = spread * rng.standard_normal((4 * n_level, model.problem.dim))
    fail = Z[model(Z)[0] <= 0]
    if len(fail) >= 2:
        label = _clusters(fail)
        for j in np.unique(label):
            members = fail[label == j]
            point = _boundary(model, members.mean(axis=0))
            found.append(members[np.argmin(np.linalg.norm(members, axis=1))] if point is None else point)
    found.sort(key=np.linalg.norm)
    nearest = np.linalg.norm(found[0])
    kept = []
    for x in found:
        if np.linalg.norm(x) <= nearest + margin and all(np.linalg.norm(x - y) > 1.0 for y in kept):
            kept.append(x)
    return kept


def multi_is(problem, budget, conf, seed, a=0.1, bound="bounded"):
    """Defensive mixture with several design points from a clustered pilot; the bounds of defensive_is."""
    rng, model = np.random.default_rng(seed), _Model(problem)
    centres = _design_points(model, rng, budget)
    v = _mixture_values(model, rng, budget - model.n, centres, a)
    return _two_bounds(f"multi_is_{bound}", v, problem.h_max / a, conf, model.n, bound,
                       (f"defensive share {a}",), designs=np.array(centres))


def stratified_mc(problem, budget, conf, seed, r=None, a=0.1, core_share=0.5):
    """Core |u| < r (default: 90 % of the probability) by crude sampling, the outside by defensive IS
    conditioned on |u| >= r. Upper bound = sum of a Clopper-Pearson part and a bounded-weight part, each at
    delta/2 (union bound). Valid."""
    rng, model = np.random.default_rng(seed), _Model(problem)
    d, h_max = problem.dim, problem.h_max
    r = float(np.sqrt(chi2.ppf(0.9, d))) if r is None else float(r)
    core = float(chi2.cdf(r * r, d))
    mu = _design_point(model, rng, _level_size(budget, problem.dim))
    n_core = int(core_share * (budget - model.n))
    n_out = budget - model.n - n_core

    total, k = 0.0, 0
    for m in _sizes(n_core, d):
        direction = rng.standard_normal((m, d))
        direction /= np.linalg.norm(direction, axis=1, keepdims=True)
        radius = np.sqrt(chi2.ppf(rng.random(m) * core, d))
        h = model(radius[:, None] * direction)[1]
        total += h.sum()
        k += int(np.count_nonzero(rng.random(m) * h_max < h))

    z = float(a * chi2.sf(r * r, d) + (1 - a) * (ncx2.sf(r * r, d, mu @ mu) if mu @ mu > 0 else chi2.sf(r * r, d)))
    out, have = [], 0
    while have < n_out:                                  # rejection: i.i.d. draws of the mixture outside the core
        Z = _draw_mixture(rng, max(min(int((n_out - have) / z * 1.05) + 10, CHUNK // d), 1), [mu], a)
        Z = Z[np.einsum("ij,ij->i", Z, Z) >= r * r][:n_out - have]
        out.append(z * model(Z)[1] / _density_ratio(Z, [mu], a))
        have += len(Z)
    v = np.concatenate(out)

    half = 1.0 - (1.0 - conf) / 2
    upper = core * thinned_upper(k, n_core, h_max, half) + _bounded_upper(v, z * h_max / a, half)
    return _result("stratified_mc", core * total / n_core + v.mean(), upper, conf, model.n, True,
                   (f"core radius {r:.3g}", f"defensive share {a}", f"harm <= {h_max:.4g}", "union of two bounds"),
                   k_core=k, n_nonzero_out=int(np.count_nonzero(v)))


def _subset_run(model, rng, budget, p0, kernel, rho):
    """One run of subset simulation with at most `budget` evaluations: (estimate, levels)."""
    dim = model.problem.dim
    chains = max(budget // 60, 10)                       # room for six levels
    length = int(round(1 / p0))
    n = chains * length
    start = model.n
    U = rng.standard_normal((n, dim))
    g, h = model(U)
    weight, levels = 1.0, 1
    while True:
        order = np.argsort(g, kind="stable")[:chains]
        level = g[order[-1]]
        if level <= 0 or model.n - start + chains * (length - 1) > budget:
            return weight * h.mean(), levels
        inside = g <= level
        weight *= inside.mean()                          # ties can put more than p0 inside
        seeds = rng.choice(np.flatnonzero(inside), chains, replace=False)
        x, gx, hx = U[seeds], g[seeds], h[seeds]
        out = [(x, gx, hx)]
        for _ in range(length - 1):
            if kernel == "pcn":                          # preconditioned Crank-Nicolson, keeps N(0, I)
                y = rho * x + np.sqrt(1 - rho * rho) * rng.standard_normal(x.shape)
            else:                                        # component-wise Metropolis (Au & Beck 2001)
                y = x + rng.uniform(-1.0, 1.0, x.shape)
                y = np.where(np.log(rng.random(x.shape)) < 0.5 * (x * x - y * y), y, x)
            gy, hy = model(y)
            ok = gy <= level
            x = np.where(ok[:, None], y, x)
            gx, hx = np.where(ok, gy, gx), np.where(ok, hy, hx)
            out.append((x, gx, hx))
        U, g, h = (np.concatenate(z) for z in zip(*out))
        levels += 1


def subset_simulation(problem, budget, conf, seed, kernel="pcn", p0=0.1, rho=0.8, runs=5):
    """Subset simulation (Au & Beck 2001, Probab. Eng. Mech. 16, 263-277); kernel "pcn" or "cw".

    Upper bound: t interval over `runs` independent runs. Not valid (chains can lose a region)."""
    rng, model = np.random.default_rng(seed), _Model(problem)
    each = [_subset_run(model, rng, budget // runs, p0, kernel, rho) for _ in range(runs)]
    p = np.array([e[0] for e in each])
    return _result("subset_simulation" if kernel == "pcn" else "subset_cw", p.mean(), _clt_upper(p, conf), conf,
                   model.n, False, ("the score g leads to every failure region", "normal approximation over runs"),
                   levels=max(e[1] for e in each), runs=p)


def _gpd_pwm(y):
    """Generalised Pareto (shape xi, scale) of excesses y [.., k] sorted ascending, by probability weighted
    moments (Hosking & Wallis 1987, Technometrics 29, 339-349)."""
    k = y.shape[-1]
    a0 = y.mean(axis=-1)
    a1 = (y * (1 - (np.arange(1, k + 1) - 0.35) / k)).mean(axis=-1)
    d = a0 - 2 * a1
    return 2 - a0 / d, 2 * a0 * a1 / d


def _gpd_tail(x, xi, scale):
    """P(excess > x)."""
    xi = np.where(np.abs(xi) < 1e-9, 1e-9, xi)
    base = np.maximum(1 + xi * x / scale, 0.0)           # 0 beyond the end point of a short tail (xi < 0)
    with np.errstate(divide="ignore"):
        return np.where(base > 0, base ** (-1 / xi), 0.0)


def evt_gpd(problem, budget, conf, seed, tail=0.02, boot=200):
    """Fit a generalised Pareto tail to y = -g above its (1 - tail) quantile and extrapolate to y = 0.

    Harm is P(g <= 0) times the mean harm of the failures seen (h_max if none). Upper bound: parametric
    bootstrap quantile. Not valid: assumes that the failures continue the tail of the observed margins."""
    rng, model = np.random.default_rng(seed), _Model(problem)
    ys, total, fails = [], 0.0, 0
    for m in _sizes(budget, problem.dim):
        g, h = model(rng.standard_normal((m, problem.dim)))
        ys.append(-g)
        total += h.sum()
        fails += int(np.count_nonzero(g <= 0))
    y = np.sort(np.concatenate(ys))
    k = max(int(tail * budget), 20)
    threshold = y[-k - 1]
    scale_h = total / fails if fails else problem.h_max
    diagnostics = {"threshold": float(threshold), "failures": fails}
    if threshold >= 0:                                   # failures are not rare: count them
        upper = thinned_upper(min(int(round(total / problem.h_max)), budget), budget, problem.h_max, conf)
        return _result("evt_gpd", total / budget, upper, conf, model.n, False, ("plain counting",), **diagnostics)
    xi, scale = _gpd_pwm(y[-k:] - threshold)
    p = k / budget * _gpd_tail(-threshold, xi, scale) * scale_h
    m = min(k, 2000)                                     # bootstrap on m excesses, spread shrunk to k
    q = rng.random((boot, m))
    sim = np.sort(scale / xi * ((1 - q) ** (-xi) - 1) if abs(xi) > 1e-9 else -scale * np.log1p(-q), axis=1)
    xi_b, scale_b = _gpd_pwm(sim)
    shrink = np.sqrt(m / k)
    pb = (rng.binomial(budget, k / budget, boot) / budget * scale_h
          * _gpd_tail(-threshold, xi + shrink * (xi_b - xi), np.maximum(scale + shrink * (scale_b - scale), 1e-12)))
    return _result("evt_gpd", p, np.quantile(pb, conf), conf, model.n, False,
                   ("generalised Pareto tail holds up to g = 0", "failures come from the same mechanism as near misses"),
                   xi=float(xi), **diagnostics)


def line_sampling(problem, budget, conf, seed, direction=None, strata=40, bound="bounded"):
    """Sample orthogonally to `direction`, integrate along it (default: problem.direction, else e0).

    Each line has one point per stratum of the line coordinate c (edges -inf, -6 .. 6, inf), drawn from
    N(0, 1) inside the stratum and weighted with its probability: unbiased, and the line result lies in
    [0, h_max] whatever the direction. bound = "bounded" (valid) or "clt" (over lines)."""
    rng, model = np.random.default_rng(seed), _Model(problem)
    d = problem.dim
    e = direction if direction is not None else problem.direction
    e = np.eye(d)[0] if e is None else np.asarray(e, float) / np.linalg.norm(e)
    edges = np.r_[-np.inf, np.linspace(-6, 6, strata - 1), np.inf]
    lo, hi = edges[:-1], edges[1:]
    flip = lo >= 0                                       # mirror upper strata: full precision in the tail
    a, b = norm.cdf(np.where(flip, -hi, lo)), norm.cdf(np.where(flip, -lo, hi))
    prob = b - a
    lines = budget // strata
    out = []
    for m in _sizes(lines, d * strata):
        Z = rng.standard_normal((m, d))
        Z -= np.outer(Z @ e, e)
        c = norm.ppf(a + prob * rng.random((m, strata)))
        c = np.where(flip, -c, c)
        X = (Z[:, None, :] + c[:, :, None] * e).reshape(-1, d)
        out.append(model(X)[1].reshape(m, strata) @ prob)
    v = np.minimum(np.concatenate(out), problem.h_max)
    return _two_bounds(f"line_sampling_{bound}", v, problem.h_max, conf, model.n, bound,
                       (f"{strata} strata per line",), lines=lines)


# ---- problems -----------------------------------------------------------------------------------------------

def _unit(dim, i=0):
    return np.eye(dim)[i]


def linear(dim, beta=4.0):
    """g = beta - u0; p = Phi(-beta)."""
    return Problem(f"linear_d{dim}", dim, lambda U: beta - U[:, 0], truth=float(norm.sf(beta)))


def rotated_linear(dim=10, beta=4.0):
    """g = beta - (u0 + ... + u_{d-1}) / sqrt(d). Line sampling is left on the axis u0, the wrong direction."""
    return Problem(f"rotated_d{dim}", dim, lambda U: beta - U.sum(axis=1) / np.sqrt(dim), truth=float(norm.sf(beta)))


def two_sided():
    """Failure if u0 > 4 or u0 < -4.5; p = Phi(-4) + Phi(-4.5) = 3.507e-5."""
    return Problem("two_sided", 2, lambda U: np.minimum(4.0 - U[:, 0], U[:, 0] + 4.5),
                   truth=float(norm.sf(4.0) + norm.sf(4.5)))


def four_branch():
    """Series system of four branches (Schueremans & Van Gemert 2005 form, k = 7):
    g = min(3 + (x1-x2)^2/10 -+ (x1+x2)/sqrt 2, +-(x1-x2) + 7/sqrt 2).
    With s = (x1+x2)/sqrt 2, t = (x1-x2)/sqrt 2: failure if |s| >= 3 + 0.2 t^2 or |t| >= 3.5, so
    p = P(|t| >= 3.5) + int_{|t|<3.5} phi(t) 2 Phi(-3 - 0.2 t^2) dt."""
    def g(U):
        diff, s = U[:, 0] - U[:, 1], (U[:, 0] + U[:, 1]) / np.sqrt(2)
        return np.minimum(3 + 0.1 * diff**2 - np.abs(s), 7 / np.sqrt(2) - np.abs(diff))

    x = np.linspace(-3.5, 3.5, 20001)
    f = norm.pdf(x) * 2 * norm.sf(3 + 0.2 * x**2)
    truth = 2 * norm.sf(3.5) + (f.sum() - 0.5 * (f[0] + f[-1])) * (x[1] - x[0])
    return Problem("four_branch", 2, g, truth=float(truth), direction=np.array([1.0, 1.0]) / np.sqrt(2))


ISLAND_X = 6.0          # centre of the island at (-6, 0)


def hidden_island(p_island=1e-6, beta=4.5):
    """Main region u0 > 4.5 (3.40e-6) and a disc of probability 1e-6 around (-6, 0). The disc's score is
    steep, so g near the origin leads to the main region only."""
    radius = np.sqrt(brentq(lambda q: ncx2.cdf(q, 2, ISLAND_X**2) - p_island, 1e-3, ISLAND_X**2))

    def g(U):
        return np.minimum(beta - U[:, 0], 3 * (np.hypot(U[:, 0] + ISLAND_X, U[:, 1]) - radius))

    return Problem("hidden_island", 2, g, truth=float(norm.sf(beta) + p_island))


def bimodal(beta=4.0):
    """Frequent near misses that never fail (g_A = 0.5 + exp(-u0)) and a separate failure mechanism
    g_B = beta - u1. The smallest margins seen come from A, the failures from B."""
    return Problem("bimodal", 2, lambda U: np.minimum(0.5 + np.exp(-U[:, 0]), beta - U[:, 1]),
                   truth=float(norm.sf(beta)), direction=_unit(2, 1))


def ls_problem(p: LSParams, tier="serious", truth=None):
    """One encounter of the logical scenario p; p = E[injury probability of `tier`], or P(collision) for
    tier "coll".

    z has NVAR + 2 NFAC = 26 independent normals. z[0:10] are the kernel's U (eval_u applies the Cholesky
    factor and the inverse CDFs). Factor f is present if Phi(z[10+f]) > 1 - P, P = p_on or p_off by the
    state of its parent; it is recognised if present and Phi(z[18+f]) > 1 - p_cap[f].
    """
    h_max = 1.0 if tier == "coll" else min(kernels.injury_sup(p)[("serious", "fatal").index(tier)], 1.0)

    def both(z):
        u, zf, zc = z[:, :NVAR], z[:, NVAR:NVAR + NFAC], z[:, NVAR + NFAC:]
        F = np.zeros((len(z), NFAC), bool)
        for f in range(NFAC):
            par = int(p.parent[f])
            prob = p.p_on[f] if par < 0 else np.where(F[:, par], p.p_on[f], p.p_off[f])
            F[:, f] = norm.sf(zf[:, f]) < prob
        C = F & (norm.sf(zc) < p.p_cap)
        out = kernels.eval_u(p, u, F, C)
        return out["g"], out["coll"].astype(float) if tier == "coll" else out[f"p_{tier}"]

    return Problem(p.ls, NVAR + 2 * NFAC, truth=truth, h_max=float(h_max), direction=_unit(NVAR + 2 * NFAC, LINE),
                   both=both)


def ls_truth(p: LSParams, n, seed, tier="serious"):
    """(mean, standard error) of the harm probability from n runs of the C kernel (its own sampler)."""
    m = kernels.run_mc(p, n, seed)
    mean = getattr(m, f"sum_{tier}") / n
    return mean, float(np.sqrt(max(getattr(m, f"sum_{tier}2") / n - mean**2, 0.0) / n))


def ls02_example() -> LSParams:
    """A pedestrian emerging from occlusion, K1. All numbers synthetic (ASSUMPTION): a stand-in of the
    same structure as LS-02 until the twin exists; not the twin of release R1.0."""
    #        v0         s0        t_arr      v_act      W          y_open     t_sys      a          age        D
    cols = [(1, 9, 1.2), (3, 15, 60), (3, 1, 6), (2, 1.4, .25), (0, 6.6, 0), (2, 4.0, .6), (2, .5, .25),
            (1, 7, .8), (3, 6, 85), (2, 40, .25)]
    vtype, p1, p2 = (np.array(c) for c in zip(*cols))
    corr = np.eye(NVAR)
    for i, j, rho in ((0, 1, 0.3), (3, 8, -0.3)):
        corr[i, j] = corr[j, i] = rho
    p_on, p_off, p_cap, cap_f = np.zeros(NFAC), np.zeros(NFAC), np.zeros(NFAC), np.full(NFAC, 99.0)
    mult, parent = np.ones((NFAC, NVAR)), np.full(NFAC, -1, np.int32)
    p_on[0], p_off[0], mult[0, 7] = 0.25, 0.25, 0.7                 # wet road: less deceleration
    p_on[1], p_off[1], parent[1], mult[1, 9] = 0.5, 0.2, 0, 0.7     # poor light: shorter detection
    p_cap[0], cap_f[0] = 0.9, 8.0
    return LSParams(ls="LS-02-example", kernel=Kernel.CROSSING, harm_group="pedestrian", injury=Injury.PED,
                    vtype=vtype.astype(np.int32), p1=p1.astype(float), p2=p2.astype(float),
                    lo=np.array([1, 2, 0.1, 0.3, 1, 0.1, 0.1, 2, 3, 3.0]),
                    hi=np.array([14, 80, 10, 4, 12, 20, 2, 10, 90, 150.0]), chol=np.linalg.cholesky(corr),
                    p_on=p_on, p_off=p_off, parent=parent, mult=mult, cap=14.0, cap_f=cap_f, p_cap=p_cap)


# ---- score --------------------------------------------------------------------------------------------------

METHODS = {
    "crude_mc": (crude_mc, {}), "mean_shift_is": (mean_shift_is, {}), "defensive_is": (defensive_is, {}),
    "multi_is": (multi_is, {}), "stratified_mc": (stratified_mc, {}), "subset_simulation": (subset_simulation, {}),
    "subset_cw": (subset_simulation, {"kernel": "cw"}), "evt_gpd": (evt_gpd, {}), "line_sampling": (line_sampling, {}),
}
TWO_BOUNDS = ("defensive_is", "multi_is", "line_sampling")      # one run gives the CLT and the bounded row
LS02_TRUTH = 4.5701e-4   # ls_truth(ls02_example(), 500_000_000, 20261222), standard error 3.2e-7


LS02_R10_TRUTH = 7.7458e-6   # ls_truth(twin.params("R1.0", "LS-02"), 500_000_000, 20261222), standard error 3.1e-8


def ls02_twin():
    """LS-02 of release R1.0 as the twin has it before any data (serious harm per encounter)."""
    return ls_problem(twin.params("R1.0", "LS-02"), truth=LS02_R10_TRUTH)


def problems():
    """The benchmark problems with known truth."""
    return [linear(2), linear(10), linear(100), two_sided(), four_branch(), hidden_island(), rotated_linear(),
            bimodal(), ls_problem(ls02_example(), truth=LS02_TRUTH),
            ls02_twin()]


def benchmark(budget, reps, seed, probs=None, methods=None, conf=0.95) -> list[dict]:
    """Score per method and problem over `reps` runs: median and mean p_hat / truth, share of runs with the
    upper bound below the truth (miss), median upper / truth, mean evaluations, failure note."""
    rows = []
    for problem in problems() if probs is None else probs:
        if not problem.truth:
            raise ValueError(f"{problem.name}: benchmark needs a positive truth")
        for name in METHODS if methods is None else methods:
            method, options = METHODS[name]
            runs = [method(problem, budget, conf, seed + i, **options) for i in range(reps)]
            p = np.array([r.p_hat for r in runs]) / problem.truth
            variants = [(name, [r.upper for r in runs], runs[0].valid)]
            if name in TWO_BOUNDS:
                variants = [(f"{name}_{b}", [r.diagnostics[f"upper_{b}"] for r in runs], b == "bounded")
                            for b in ("clt", "bounded")]
            for label, upper, valid in variants:
                ratio = np.array(upper) / problem.truth
                miss = float(np.mean(ratio < 1))
                notes = []
                if np.mean(p == 0) > 0:
                    notes.append(f"estimate 0 in {np.mean(p == 0):.0%}")
                if miss > 1 - conf + 3 * np.sqrt(conf * (1 - conf) / reps):
                    notes.append("bound misses")
                if np.median(p) < 0.8 or np.median(p) > 1.25:
                    notes.append("biased")
                if np.median(ratio) > 10:
                    notes.append("loose")
                rows.append({"problem": problem.name, "method": label, "valid": valid, "budget": budget, "reps": reps,
                             "median_ratio": float(np.median(p)), "mean_ratio": float(p.mean()), "mean_se": float(p.std(ddof=1) / np.sqrt(reps)) if reps > 1 else None,
                             "miss": miss,
                             "upper_ratio": float(np.median(ratio)), "evals": float(np.mean([r.n for r in runs])),
                             "note": ", ".join(notes)})
    return rows


def table(rows) -> str:
    """Rows of benchmark as a Markdown table."""
    head = "| problem | method | valid | p/truth median | p/truth mean | miss | upper/truth | evals | note |"
    lines = [head, "|" + "---|" * 9]
    for r in rows:
        lines.append(f"| {r['problem']} | {r['method']} | {'yes' if r['valid'] else 'no'} | {r['median_ratio']:.3g} "
                     f"| {r['mean_ratio']:.3g} | {r['miss']:.3f} | {r['upper_ratio']:.3g} | {r['evals']:.3g} "
                     f"| {r['note']} |")
    return "\n".join(lines)


if __name__ == "__main__":
    import sys
    budget, reps, names = int(float(sys.argv[1])), int(sys.argv[2]), sys.argv[3:]
    for problem in problems():
        if not names or problem.name in names:
            print(table(benchmark(budget, reps, 0, probs=[problem])), flush=True)
