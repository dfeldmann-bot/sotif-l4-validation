"""The model step of stage 5: from the drive and the proving ground to the numbers of the twin, with their uncertainty.

estimate       every number of the twin that the log can show, with covariance; three tail families for variable 9
paired_runs    offset of the twin from 120 runs, equivalence test with the 120 others
rows, integrate   encounters placed where harm happens, with their outcome as a function of variable 9, and q from them
q_bounds       parameter factor on q: delta method for ln q, exact bounds for rare frequencies and recognition rates

Everything follows the frozen rules of s5_strategy. SI units; probabilities per encounter or HB event.
"""
from __future__ import annotations

import dataclasses
import functools
import itertools
import math
from dataclasses import dataclass, field

import numpy as np
from scipy.special import gammaln, log_ndtr, ndtr, ndtri, stdtr
from scipy.stats import chi2, norm, t as student

from rx1 import kernels, twin, world
from rx1.contracts import LINE, LINE_U, LOG_COLUMNS, NFAC, NVAR, TIERS, EncounterLog, Kernel, LSParams, VType
from rx1.nature import proving_ground
from rx1.process import strategy
from rx1.stats.bounds import clopper_pearson_lower, clopper_pearson_upper
from rx1.stats.credibility import delta_inflation

TOP = 2_000                  # the first 2,000 extremes are the most dangerous residuals of variable 9 (contracts.EncounterLog)
ETA = (1e-3, 0.45)           # range of 1/nu
XI = (-0.45, 0.45)
BETA_CLIP = 0.3              # |beta| up to which a detection distance that was clipped before the speed effect is recognised
FEW_ROWS = 30                # a multiplier with fewer rows stays at the plan value
FEW_FINDS = 3                # the same for a condition found in the field
TOLERANCE = 1e-3             # gain in ln likelihood that is given away; 1 is one standard error, and the gpd density has a kink
CENSORED = 0.2               # above this share of capped rows the dependence of a variable is not learned
G = LOG_COLUMNS.index("g")


# ---- tail families in the danger coordinate T (large = dangerous) -----------------------------------------------------------

@functools.lru_cache(maxsize=8)
def _gpd(tail: float) -> tuple[float, float]:
    """Start of the tail and scale of the exceedance (as in rx1.world.line_table: the density is continuous)."""
    t0 = -float(ndtri(tail))
    return t0, tail / float(norm.pdf(t0))


def _xi(shape: float) -> float:
    return shape if abs(shape) > 1e-6 else 1e-6


def log_density(family: str, shape: float, T: np.ndarray, tail: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(ln f, d ln f / dT, d ln f / d shape). shape = 1/nu for t (variance 1), xi for gpd, unused for normal."""
    T = np.asarray(T, float)
    if family == "t":
        nu, h = 1.0 / shape, 1e-4 / shape
        r = T * T / (nu - 2.0)
        ln = np.log1p(r)
        half = lambda v: gammaln((v + 1) / 2) - gammaln(v / 2)
        by_nu = (half(nu + h) - half(nu - h)) / (2 * h) - 0.5 / (nu - 2) - 0.5 * ln + 0.5 * (nu + 1) * r / (1 + r) / (nu - 2)
        return half(nu) - 0.5 * math.log((nu - 2) * math.pi) - 0.5 * (nu + 1) * ln, -(nu + 1) * T / (nu - 2 + T * T), -nu * nu * by_nu
    f, by_t, by_shape = -0.5 * T * T - 0.5 * math.log(2 * math.pi), -T, np.zeros(T.shape)
    if family == "gpd":
        t0, s = _gpd(tail)
        i = np.flatnonzero(T > t0)
        xi, y = _xi(shape), T[i] - t0
        a = 1 + xi * y / s
        with np.errstate(invalid="ignore", divide="ignore"):
            ln = np.log(a)
            f[i] = np.where(a > 0, math.log(tail / s) - (1 / xi + 1) * ln, -np.inf)
            by_t[i], by_shape[i] = -(1 + xi) / (s * a), ln / xi**2 - (1 / xi + 1) * y / (s * a)
    return f, by_t, by_shape


def survival(family: str, shape: float, T: np.ndarray, tail: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(P(T > t), density, derivative of P(T > t) by the shape)."""
    T = np.asarray(T, float)
    if family == "t":
        def sf(eta):
            nu = 1.0 / eta
            return stdtr(nu, -T * math.sqrt(nu / (nu - 2.0)))
        h = 0.01 * shape
        return sf(shape), np.exp(log_density(family, shape, T, tail)[0]), (sf(shape + h) - sf(shape - h)) / (2 * h)
    S, f, by_shape = ndtr(-T), np.exp(-0.5 * T * T) / math.sqrt(2 * math.pi), np.zeros(T.shape)
    if family == "gpd":
        t0, s = _gpd(tail)
        i = np.flatnonzero(T > t0)
        xi, y = _xi(shape), T[i] - t0
        a = 1 + xi * y / s
        inside = a > 0                                   # beyond the end point of a tail with xi < 0 nothing is left
        a = np.where(inside, a, 1.0)
        ln = np.log(a)
        S[i] = np.where(inside, tail * np.exp(-ln / xi), 0.0)
        f[i], by_shape[i] = S[i] / (s * a), S[i] * (ln / xi**2 - y / (xi * s * a))
    return S, f, by_shape


def below(family: str, shape: float, T: np.ndarray, tail: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(P(T <= t), density, derivative by the shape), precise where P is small: by symmetry; the gpd family is normal on this side."""
    if family != "gpd":
        return survival(family, shape, -np.asarray(T, float), tail)
    S, f, by_shape = survival(family, shape, T, tail)
    return np.where(T <= _gpd(tail)[0], ndtr(T), 1 - S), f, -by_shape


def _maximise(grad, value, x0, scale, limit, lower, upper):
    """Newton on a log likelihood: Hessian from differences of the gradient over `scale`; no step is longer than `limit`; bounds
    are kept by clamping. Where the likelihood is not concave the absolute curvature is used, so the step still goes uphill.

    It ends when the step promises less than TOLERANCE, or when five steps together have gained less (a kink of the likelihood can stop
    the last bit). Returns (x, covariance = inverse of the observed information, value); raises if neither happens."""
    x = np.clip(np.asarray(x0, float), lower, upper)
    best = value(x)
    path = [best]
    for _ in range(100):
        g, H = grad(x), np.empty((x.size, x.size))
        for i in range(x.size):
            for sign in (1, -1) if x[i] + scale[i] <= upper[i] else (-1, 1):
                y = x.copy()
                y[i] += sign * scale[i]
                H[i] = (grad(y) - g) / (y[i] - x[i])
                if np.isfinite(H[i]).all():              # not beyond the end point of a tail with a limit
                    break
        H = -(H + H.T) / 2
        w, V = np.linalg.eigh(H * np.outer(scale, scale))
        cov = np.outer(scale, scale) * ((V / np.maximum(np.abs(w), 1e-8 * np.abs(w).max())) @ V.T)
        held = ((x <= lower) & (g < 0)) | ((x >= upper) & (g > 0))       # at a bound and pushed against it
        step = np.zeros(x.size)
        step[~held] = np.linalg.solve(H[np.ix_(~held, ~held)], g[~held]) if held.any() else cov @ g
        if abs(float(step @ g)) < TOLERANCE or (len(path) > 5 and path[-1] - path[-6] < TOLERANCE):
            return x, cov, best
        step *= min(1.0, float(np.min(limit / np.maximum(np.abs(step), 1e-300))))
        for _ in range(30):
            y = np.clip(x + step, lower, upper)
            v = value(y)
            if np.isfinite(v) and v > best - 1e-10 * abs(best):
                break
            step *= 0.5
        x, best = y, v
        path.append(best)
    raise RuntimeError("maximum likelihood did not converge")


# ---- estimation from the log ------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Tail:
    """Fit of one family to ln x9 = mu + sum_f F_f ln m_f + beta ln(x0/10) + sigma Z."""
    family: str
    names: tuple                 # ("mu",), ("mult", f), ("beta",), ("sigma",), ("shape",)
    theta: np.ndarray            # mu, ln m_f, beta, ln sigma, then 1/nu or xi
    cov: np.ndarray
    loglik: float
    p_value: float               # goodness of fit in the dangerous tail
    bins: list                   # [expected, observed] per tail bin, from far out to the middle

    @property
    def aic(self) -> float:
        return 2 * len(self.theta) - 2 * self.loglik

    def get(self, *name) -> float:
        return float(self.theta[self.names.index(name)]) if name in self.names else 0.0


@dataclass(frozen=True)
class Estimates:
    ls: str
    release: str
    numbers: dict                # twin format, without variable 9 and `line` (those depend on the family)
    blocks: tuple                # ((names, covariance), ...) of variables 0 to 8, probabilities, correlations; independent of each other
    tails: dict                  # {family: Tail}
    side: int                    # -1: small x9 is dangerous, +1: large
    tail_quantile: float
    n: int
    exact: dict                  # {"recognition" | "frequency": {factor: (hits, trials)}}
    not_learned: tuple = ()      # numbers that stay at the prior or plan value, with the reason
    _blocks: dict = field(default_factory=dict, init=False, repr=False, compare=False)

    @property
    def best(self) -> str:
        return min(self.tails, key=lambda k: self.tails[k].aic)

    def twin_numbers(self, family: str | None = None) -> dict:
        """The `estimates` argument of twin.params for one tail family (default: smallest AIC)."""
        fit, out = self.tails[family or self.best], world.merge(self.numbers, {})
        out["vars"][LINE] = {"type": "lognormal", "p1": math.exp(fit.get("mu")), "p2": math.exp(fit.get("sigma"))}
        for name, v in zip(fit.names, fit.theta):
            if name[0] == "mult":
                out["factors"][name[1]]["mult"][LINE] = math.exp(v)
        out["beta"], shape = fit.get("beta"), fit.get("shape")
        out["line"] = {"normal": {"family": "normal"}, "t": {"family": "t", "nu": 1 / max(shape, ETA[0])},
                       "gpd": {"family": "gpd", "xi": shape, "tail": self.tail_quantile, "side": "low" if self.side < 0 else "high"}}[fit.family]
        return out

    def block(self, family: str | None = None) -> LSParams:
        """Block of the twin from the numbers as they stand in the evidence file (6 significant digits), so it can be rebuilt from it."""
        family = family or self.best
        if family not in self._blocks:
            self._blocks[family] = twin.params(self.release, self.ls, from_json(strategy.rounded(self.twin_numbers(family))))
        return self._blocks[family]


def from_json(numbers: dict) -> dict:
    """Twin numbers with integer indices again after a round trip through JSON."""
    index = lambda d: {int(k): v for k, v in d.items()}
    return {**numbers, "vars": index(numbers["vars"]), "factors": {k: {**v, "mult": index(v["mult"])} for k, v in index(numbers["factors"]).items()}}


def planning_estimates(plan: dict, ls: str) -> Estimates:
    """The planning twin as an Estimates object with one tail family: for the gate before the drive, no uncertainty."""
    findings = plan["conditions"]["findings"]
    n = world.merge(twin.prior(ls), strategy.planning_estimates(ls, findings, strategy.P_CAP_TARGET))
    fs = [f for f in n["factors"] if LINE in n["factors"][f].get("mult", {})]
    line, speed = n["vars"][LINE], bool(n.get("beta"))
    names = (("mu",), *(("mult", f) for f in fs), *([("beta",)] if speed else []), ("sigma",))
    theta = np.r_[math.log(line["p1"]), [math.log(n["factors"][f]["mult"][LINE]) for f in fs], [n["beta"]] * speed, math.log(line["p2"])]
    numbers = {"vars": {i: v for i, v in n["vars"].items()}, "factors": {f: {**v, "mult": dict(v.get("mult", {}))} for f, v in n["factors"].items()}, "corr": n.get("corr", [])}
    fit = Tail("normal", names, theta, np.zeros((len(theta), len(theta))), 0.0, 1.0, [])
    return Estimates(ls, plan["release"], numbers, (), {"normal": fit}, side_of(ls), plan["tail"]["gpd_quantile"], 0, {"recognition": {}, "frequency": {}})


@functools.lru_cache(maxsize=1)
def _high_side() -> tuple:
    return tuple(world.read_yaml(world.WORKPRODUCTS / "s5_strategy.yaml")["surprise_test"]["dangerous_side"]["x9_large"])


def side_of(ls: str) -> int:
    """+1 if a large variable 9 is dangerous, else -1."""
    return 1 if ls in _high_side() else -1


def _ln_mult(factors: dict, i: int) -> np.ndarray:
    """ln of the multiplier of each factor on variable i."""
    return np.array([math.log(factors.get(f, {}).get("mult", {}).get(i, 1.0)) for f in range(NFAC)])


def _marginal(x, F, log: bool, start: dict, fs: list[int], mult: dict, lo, hi):
    """Maximum likelihood of one lognormal (log) or normal variable with multipliers of the factors fs.

    lo, hi: limit of each row; a value at a limit is censored. Returns (theta, covariance, normal scores with NaN where censored);
    theta = location (ln median or mean), ln spread, ln multipliers. Equal rows are pooled, so the cost does not depend on n."""
    y, a, b = (np.log(x), np.log(lo), np.log(hi)) if log else (x, lo, hi)
    state = np.where(x >= hi * (1 - 1e-12), 1, np.where(x <= lo * (1 + 1e-12), -1, 0))
    W = F[:, fs].astype(float)
    key = np.column_stack([W, state, np.where(state == 1, b, np.where(state == -1, a, 0.0))])
    _, first, group = np.unique(key, axis=0, return_index=True, return_inverse=True)
    group = group.ravel()
    n, s1, s2 = (np.bincount(group, v) for v in (np.ones(len(y)), y, y * y))
    w, st, lim = W[first], state[first], key[first, -1]

    def loglik(theta):
        loc, s, m = theta[0], math.exp(theta[1]), w @ theta[2:]
        k = 1.0 if log else np.exp(-m)                   # normal: x k ~ N(loc, s); lognormal: y - m ~ N(loc, s)
        at = loc + m if log else loc
        rows = -n * (theta[1] + (0.0 if log else m)) - 0.5 * (s2 * k * k - 2 * at * s1 * k + n * at * at) / s**2
        return float(np.sum(np.where(st == 0, rows, n * log_ndtr(-st * (lim * k - at) / s))))

    theta0 = np.r_[math.log(start["p1"]) if log else start["p1"], math.log(start["p2"]), [math.log(mult[f]) for f in fs]]
    share = np.r_[1.0, 1.0, W.mean(axis=0)] * max(int((state == 0).sum()), 10)
    scale = 0.5 * np.r_[start["p2"], 1.0, np.full(len(fs), start["p2"] / (1 if log else start["p1"]))] / np.sqrt(share)

    def grad(th):
        steps = np.diag(scale)
        return np.array([(loglik(th + d) - loglik(th - d)) / (2 * d.max()) for d in steps])

    none = np.full(theta0.size, np.inf)
    limit = np.r_[start["p2"], 0.5, np.full(len(fs), 0.5)]
    theta, cov, _ = _maximise(grad, loglik, theta0, scale, limit, -none, none)
    m = W @ theta[2:]
    z = ((y - m if log else y * np.exp(-m)) - theta[0]) / math.exp(theta[1])
    return theta, cov, np.where(state == 0, z, np.nan)


def beyond_cut(log: EncounterLog, ls: str, side: int) -> tuple[float, np.ndarray]:
    """(cut, sample rows beyond it): every encounter whose danger residual reaches the cut is among the first TOP extremes."""
    if log.n <= len(log.sample):
        return math.inf, np.zeros(len(log.sample), bool)
    danger = lambda X, F: side * twin.residuals(ls, X[:, :NVAR], F, X[:, G])[0]
    cut = float(danger(log.extremes[:TOP], log.extremes_f[:TOP]).min())
    return cut, danger(log.sample, log.sample_f) >= cut


def _tail_data(log: EncounterLog, ls: str, side: int, fs: list[int], speed: bool, lo: float, hi: float, cut: float, beyond) -> dict:
    """Rows and weights of the likelihood of ln x9. All encounters beyond the cut are known exactly (extremes), the others from the
    random sample or only as 'not beyond the cut'. So the tail is learned from all encounters, not from the sample alone."""
    def columns(X, F):
        v = np.log(X[:, 0] / 10.0)
        return np.column_stack([np.ones(len(X)), F[:, fs], *([v] if speed else [])]).astype(float), v

    prior = twin.prior(ls)
    ln_mult, mu, sigma = _ln_mult(prior["factors"], LINE), math.log(prior["vars"][LINE]["p1"]), prior["vars"][LINE]["p2"]
    line_of = lambda F, v: mu + F @ ln_mult + prior.get("beta", 0.0) * v + side * cut * sigma     # ln x9 at the cut
    X, F = log.sample[~beyond], log.sample_f[~beyond]
    W, v = columns(X, F)
    d = dict(cells=None, at=None, share=None, rest=0, own_cut=None, extreme=np.zeros(len(X), bool))
    if math.isfinite(cut):
        E, EF = log.extremes[:TOP], log.extremes_f[:TOP]
        bins = np.searchsorted(np.quantile(v, np.linspace(0, 1, 13)[1:-1]), v) if speed else np.zeros(len(v), int)
        _, group = np.unique(np.column_stack([F, bins]), axis=0, return_inverse=True)
        group = group.ravel()
        count = np.bincount(group)
        WE, vE = columns(E, EF)
        d.update(cells=np.column_stack([np.bincount(group, c) / count for c in W.T]), at=np.bincount(group, line_of(F, v)) / count,
                 share=count / count.sum(), rest=log.n - len(E) - len(X), own_cut=line_of(EF, vE), extreme=np.r_[d["extreme"], np.ones(len(E), bool)])
        X, W, v = np.vstack([X, E]), np.vstack([W, WE]), np.r_[v, vE]
    y = np.log(X[:, LINE])
    slack = BETA_CLIP * np.abs(v) if speed else np.zeros(len(v))      # clipped before the speed effect: the value is not at the limit any more
    limit = math.log(hi) - slack if side < 0 else math.log(lo) + slack
    clipped = (y >= limit - 1e-9 if side < 0 else y <= limit + 1e-9) & ~d["extreme"]
    return d | dict(y=y, W=W, limit=limit, clipped=clipped)


def _thinned(d: dict, step: int) -> dict:
    """The same data with every `step`-th row of the random sample; the others count as 'not beyond the cut'. Also a valid likelihood."""
    keep = d["extreme"] | (np.arange(len(d["y"])) % step == 0)
    return d | {k: d[k][keep] for k in ("y", "W", "limit", "clipped", "extreme")} | {"rest": d["rest"] + int((~keep).sum())}


def _fit_tail(d: dict, side: int, family: str, names: tuple, start: np.ndarray, tail: float) -> Tail:
    """Maximum likelihood of one family; Newton with the analytic gradient. Large samples start from a fit to a tenth of the rows."""
    if d["rest"] and len(d["y"]) > 50_000:
        first = _maximum(_thinned(d, 10), side, family, start, tail)[0]
        theta, cov, value = _maximum(d, side, family, first, tail)
    else:
        theta, cov, value = _maximum(d, side, family, start, tail)
    return Tail(family, names + (("shape",),) * (family != "normal"), theta, cov, value, *_fit_check(d, side, family, theta, d["W"].shape[1], tail))


def _maximum(d: dict, side: int, family: str, start: np.ndarray, tail: float) -> tuple[np.ndarray, np.ndarray, float]:
    """(parameters, covariance, ln likelihood). start: without the shape, or with it from an earlier fit."""
    k, shaped = d["W"].shape[1], family != "normal"
    We, ye, Wc, yc = d["W"][~d["clipped"]], d["y"][~d["clipped"]], d["W"][d["clipped"]], d["limit"][d["clipped"]]

    def evaluate(theta, with_grad):
        b, s, shape = theta[:k], math.exp(theta[k]), theta[k + 1] if shaped else 0.0
        T = side * (ye - We @ b) / s
        f, by_t, by_shape = log_density(family, shape, T, tail)
        value, g = f.sum() - len(ye) * theta[k], None
        if with_grad:
            g = np.r_[-side / s * (by_t @ We), -(T @ by_t) - len(ye), by_shape.sum()]
        if len(yc):                                                   # clipped rows: T is below u
            u = side * (yc - Wc @ b) / s
            P, dens, by_shape = below(family, shape, u, tail)
            P = np.maximum(P, 1e-300)
            value += np.log(P).sum()
            if with_grad:
                g += np.r_[-side / s * ((dens / P) @ Wc), -(u @ (dens / P)), (by_shape / P).sum()]
        if d["rest"]:                                                 # rest of the drive: not beyond the cut
            u = side * (d["at"] - d["cells"] @ b) / s
            S, dens, Ss = survival(family, shape, u, tail)
            P, r = float(d["share"] @ (1 - S)), d["share"] * dens
            value += d["rest"] * math.log(P)
            if with_grad:
                g += d["rest"] / P * np.r_[-side / s * (r @ d["cells"]), -(u @ r), -(d["share"] @ Ss)]
        return g[:k + 1 + shaped] if with_grad else float(value)

    sigma, n = math.exp(start[k]), max(len(ye), 10)
    share = np.maximum(np.mean(np.abs(d["W"]) > 0, axis=0), 1 / n)
    scale = np.r_[0.3 * sigma / np.sqrt(n * share), 0.3 / math.sqrt(n), [0.002 if n > 20_000 else 0.01] * shaped]
    upper = np.full(k + 1 + shaped, np.inf)
    lower = -upper
    if shaped:
        lower[-1], upper[-1] = ETA if family == "t" else XI
        t0, s = _gpd(tail)
        far = float(np.max(side * (ye - We @ start[:k]) / sigma)) - t0
        shape = start[k + 1] if len(start) > k + 1 else 0.1 if family == "t" else -0.1
        start = np.r_[start[:k + 1], shape if family == "t" else max(shape, -0.8 * s / max(far, s))]
    with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
        return _maximise(lambda th: evaluate(th, True), lambda th: evaluate(th, False), start, scale,
                          np.r_[np.full(k, sigma), 0.3, [0.05] * shaped], lower, upper)


def _fit_check(d: dict, side: int, family: str, theta, k: int, tail: float) -> tuple[float, list]:
    """Chi-square test of the dangerous tail: u = P(T > t) / P(T > cut) is uniform over the extremes if the family is right (over all
    rows if there is no cut). The first bins expect 5, 5, 10, 30 rows, so a few encounters far out are noticed."""
    b, s, shape = theta[:k], math.exp(theta[k]), theta[k + 1] if family != "normal" else 0.0
    i = d["extreme"] if d["rest"] else np.ones(len(d["y"]), bool)
    u = survival(family, shape, side * (d["y"][i] - d["W"][i] @ b) / s, tail)[0]
    if d["rest"]:
        u = u / survival(family, shape, side * (d["own_cut"] - d["W"][i] @ b) / s, tail)[0]
    n = len(u)
    edges = np.array([0.0] + [c / n for c in (5, 10, 20, 50, 100, 200, 500, 1000) if c < 0.7 * n] + [1.0])
    observed = np.histogram(np.minimum(u, 1.0), edges)[0]
    expected = n * np.diff(edges)
    return float(chi2.sf(np.sum((observed - expected) ** 2 / expected), len(expected) - 1)), [[float(e), int(o)] for e, o in zip(expected, observed)]


def encounters_with(log: EncounterLog, f: int, beyond) -> tuple[np.ndarray, np.ndarray, int]:
    """(rows, their factors, encounters they come from) of a rare listed factor.

    With a short detection distance all its encounters are among the extremes; then every one of the drive is known. If the sample shows
    that some are not, only the sample counts. Encounters that are neither stored as extreme nor sampled are not seen."""
    F = log.sample_f
    if log.n <= len(F) or F[~beyond, f].any():
        return log.sample[F[:, f]], F[F[:, f]], len(F)
    E, EF = log.extremes[:TOP], log.extremes_f[:TOP]
    return E[EF[:, f]], EF[EF[:, f]], log.n


def _finding(out: dict, plan_value: dict, f: int, parent: int, log: EncounterLog, beyond, cap: float | None) -> tuple:
    """Frequency and recognition of a condition that an earlier drive found: ((hits, trials), (recognised, met) or None).

    Recognised = driven exactly at the cap; encounters that were slower anyway say nothing."""
    on, (X, FF, trials) = log.sample_f[:, parent].mean() if parent >= 0 else 1.0, encounters_with(log, f, beyond)
    p, on_plan, off_plan = max(len(X), 0.5) / trials, plan_value["p_on"], plan_value.get("p_off", plan_value["p_on"])
    if parent >= 0 and len(X):
        share = FF[:, parent].mean()
        out["p_on"], out["p_off"] = min(p * share / max(on, 1e-12), 1.0), min(p * (1 - share) / max(1 - on, 1e-12), 1.0)
    else:
        ratio = p / max(on_plan * on + off_plan * (1 - on), 1e-300)
        out["p_on"], out["p_off"] = min(on_plan * ratio, 1.0), min(off_plan * ratio, 1.0)
    if cap is None:
        return (len(X), trials), None
    at_cap = np.abs(X[:, 0] / cap - 1) < 1e-9
    return (len(X), trials), (int(at_cap.sum()), int((at_cap | (X[:, 0] > cap)).sum()))


def _share(hits: int, trials: int) -> float:
    """hits / trials, kept away from 0 and 1 by half an event, so that both outcomes keep a weight."""
    return min(max(hits, 0.5), trials - 0.5) / trials if trials else 0.0


def estimate(log: EncounterLog, ls: str, release: str, plan: dict) -> Estimates:
    """All numbers of the twin that the log of one LS shows (frozen estimators of s5_strategy).

    Caps and clipping censor a value. Factors: relative frequency given the parent. Dependence: correlation of normal scores for the
    pairs of the prior and for every other pair that is five standard errors away from zero."""
    definition, findings = world.load_ls()[ls], [f for f in plan["conditions"]["findings"] if ls in f["ls"]]
    base = world.merge(twin.prior(ls), strategy.planning_estimates(ls, findings))
    block, side = twin.params(release, ls, {"factors": base["factors"]}), side_of(ls)
    X, F, C = log.sample, log.sample_f, log.sample_c
    numbers = {"vars": {}, "factors": {f: {**v, "mult": dict(v.get("mult", {}))} for f, v in base["factors"].items()}, "corr": []}
    blocks, not_learned, scores, exact = [], [], {}, {"recognition": {}, "frequency": {}}
    capped, listed = block.cap_f < block.hi[0], {f["index"] for f in findings}
    cut, beyond = beyond_cut(log, ls, side)

    # variables 0 to 8
    exclusive = [k for k, v in definition["factors"].items() if v["name"] in definition.get("exactly_one_of", ())]
    for i, spec in base["vars"].items():
        if i == LINE:
            continue
        x, kind = X[:, i], spec["type"]
        numbers["vars"][i] = dict(spec)
        if kind == "uniform":                            # ends of the range; their error is of the order range / n and is neglected
            wide = (x.max() - x.min()) / len(x)
            a, b = max(x.min() - wide, block.lo[i]), min(x.max() + wide, block.hi[i])
            numbers["vars"][i].update(p1=float(a), p2=float(b))
            scores[i] = ndtri(np.clip((x - a) / (b - a), 1e-9, 1 - 1e-9))
        if kind not in ("normal", "lognormal"):
            continue
        fs = [f for f in base["factors"] if i in base["factors"][f].get("mult", {})]
        few = [f for f in fs if F[:, f].sum() < FEW_ROWS]
        not_learned += [f"multiplier of factor {f} on variable {i}: fewer than {FEW_ROWS} rows" for f in few]
        fixed = few + ([exclusive[0]] if set(exclusive) and set(exclusive) <= set(fs) - set(few) else [])   # one of the two is always present
        shift = np.exp(F[:, fixed] @ np.array([math.log(base["factors"][f]["mult"][i]) for f in fixed])) if fixed else np.ones(len(x))
        fs, hi = [f for f in fs if f not in fixed], np.full(len(x), block.hi[i])
        if i == 0 and definition["speed_policy"]:
            hi = np.minimum(np.minimum(hi, block.cap), np.where(F & C & capped, block.cap_f, np.inf).min(axis=1))
        theta, cov, scores[i] = _marginal(x / shift, F, kind == "lognormal", spec, fs, {f: base["factors"][f]["mult"][i] for f in fs}, block.lo[i] / shift, hi / shift)
        numbers["vars"][i].update(p1=float(math.exp(theta[0]) if kind == "lognormal" else theta[0]), p2=math.exp(theta[1]))
        for f, v in zip(fs, theta[2:]):
            numbers["factors"][f]["mult"][i] = math.exp(v)
        blocks.append(((("loc", i), ("scale", i), *(("mult", i, f) for f in fs)), cov))

    # factors: presence, recognition
    for f, v in base["factors"].items():
        parent, out = int(block.parent[f]), numbers["factors"][f]
        if f in listed:
            exact["frequency"][f], seen = _finding(out, v, f, parent, log, beyond, float(block.cap_f[f]) if capped[f] else None)
            if seen is not None:
                exact["recognition"][f], out["p_cap"] = seen, _share(*seen)
            if exact["frequency"][f][0] == 0:
                not_learned.append(f"factor {f} was not met; its frequency is set to half an event, its size stays at the plan value")
            continue
        on = F[:, parent] if parent >= 0 else np.ones(len(F), bool)
        for key, rows_ in (("p_on", on), ("p_off", ~on)):
            old, p = v.get(key, v["p_on"]), float(F[rows_, f].mean()) if rows_.any() else math.nan
            if parent < 0 and key == "p_off":
                out[key] = out["p_on"]
            elif old in (0.0, 1.0) and (p == old or math.isnan(p)):
                out[key] = old                           # excluded or certain by definition, and the log agrees
            else:
                out[key] = p
                blocks.append((((key, f),), np.array([[max(p * (1 - p), 1 / rows_.sum()) / rows_.sum()]])))
        if capped[f]:
            exact["recognition"][f] = (int((C[:, f] & F[:, f]).sum()), int(F[:, f].sum()))
            out["p_cap"] = _share(*exact["recognition"][f])

    # dependence
    prior_pairs = {(min(i, j), max(i, j)) for i, j, _ in base.get("corr", [])}
    for i, j in itertools.combinations(sorted(scores), 2):
        ok = ~(np.isnan(scores[i]) | np.isnan(scores[j]))
        if ok.mean() < 1 - CENSORED or ok.sum() < 100:
            not_learned.append(f"dependence of variables {i} and {j}: too many capped or too few rows")
            continue
        r, se = float(np.corrcoef(scores[i][ok], scores[j][ok])[0, 1]), 1 / math.sqrt(ok.sum())
        if (i, j) in prior_pairs or abs(r) > 5 * se:
            numbers["corr"].append([i, j, r])
            blocks.append(((("corr", i, j),), np.array([[((1 - r * r) * se) ** 2]])))

    # variable 9
    fs = [f for f in base["factors"] if LINE in base["factors"][f].get("mult", {})]
    seen = {f: int(F[~beyond, f].sum()) + (int(log.extremes_f[:TOP, f].sum()) if math.isfinite(cut) else 0) for f in fs}
    lost = [f for f in fs if seen[f] < (FEW_FINDS if f in listed else FEW_ROWS)]
    not_learned += [f"multiplier of factor {f} on variable 9: only {seen[f]} rows" for f in lost]
    fs, speed = [f for f in fs if f not in lost], bool(definition["speed_policy"] and block.kernel in world.SPEED_IN_D)
    d = _tail_data(log, ls, side, fs, speed, block.lo[LINE], block.hi[LINE], cut, beyond)
    names = (("mu",), *(("mult", f) for f in fs), *([("beta",)] if speed else []), ("sigma",))
    line = base["vars"][LINE]
    start = np.r_[math.log(line["p1"]), [math.log(base["factors"][f]["mult"][LINE]) for f in fs], [base.get("beta", 0.0)] * speed, math.log(line["p2"])]
    quantile = plan["tail"]["gpd_quantile"]
    tails = {family: _fit_tail(d, side, family, names, start, quantile) for family in plan["tail"]["families"]}
    return Estimates(ls, release, numbers, tuple(blocks), tails, side, quantile, log.n, exact, tuple(not_learned))


# ---- encounters where harm happens, and q by line integration ----------------------------------------------------------------

@dataclass(frozen=True)
class Rows:
    """Encounters from a proposal, fixed in the space of the physical variables, with their outcome as a function of variable 9.

    A new parameter set changes only the weight of a row, never its outcome: q(theta) = sum of f_theta(row) / g(row) x harm(row)."""
    p: LSParams                  # planning block
    y: np.ndarray                # [n, 9] variables 0 to 8 after the factor multipliers, before clipping and caps
    F: np.ndarray
    C: np.ndarray
    ln_w: np.ndarray             # ln of f_p(y) / (probability that this row was drawn and kept), without P(F) and P(C | F)
    x: np.ndarray                # final variables; column 9 is not used
    edges: np.ndarray            # [cells + 1] edges of the cells of ln x9
    safe: dict                   # {outcome: value at the harmless limit of x9, per row}
    jump: dict                   # {outcome: [n, cells + 1] change from one cell to the next}


OUTCOMES = ("p_serious", "p_fatal")
CANDIDATES, KEPT, NODES = 100_000, 10_000, 256
WIDE, NEAR, CENTRES, FLIP, SPREAD_OUT = 1.4, 0.8, 300, 0.2, 0.1     # proposal: see _propose (checked against run_mc in the tests)


def _ln_factors(p: LSParams, F, C) -> np.ndarray:
    """ln P(F) + ln P(C | F) under block p, or ln P(F) without C. C matters only for factors with a cap."""
    out = np.zeros(len(F))
    with np.errstate(divide="ignore"):
        for f in range(NFAC):
            q = np.where(F[:, p.parent[f]], p.p_on[f], p.p_off[f]) if p.parent[f] >= 0 else p.p_on[f]
            out += np.log(np.where(F[:, f], q, 1 - q))
            if C is not None and p.cap_f[f] < p.hi[0]:
                out += np.where(F[:, f], np.log(np.where(C[:, f], p.p_cap[f], 1 - p.p_cap[f])), 0.0)
    return out


def physical(p: LSParams, U, F) -> np.ndarray:
    """All ten variables after the factor multipliers, before clipping, caps and the speed effect, from standard normals U."""
    z = U @ p.chol.T
    if p.line_table is not None:
        z[:, LINE] = np.interp(U[:, LINE], LINE_U, p.line_table)
    y = np.where(p.vtype == VType.LOGNORMAL, p.p1 * np.exp(np.where(p.vtype == VType.LOGNORMAL, p.p2 * z, 0.0)), p.p1 + np.where(p.vtype == VType.NORMAL, p.p2 * z, 0.0))
    y = np.where(p.vtype == VType.UNIFORM, p.p1 + (p.p2 - p.p1) * ndtr(z), y)
    return y * np.exp(np.asarray(F, float) @ np.log(p.mult))


def _ln_density(p: LSParams, y, F) -> tuple[np.ndarray, np.ndarray]:
    """(ln density of the variables 0 to 8 after the multipliers, given F, up to terms that depend on y only; their normal scores)."""
    n, z, ln = len(y), np.zeros((len(y), LINE)), np.zeros(len(y))
    for i in np.flatnonzero(p.vtype[:LINE] != VType.CONST):
        m = np.exp(F @ np.log(p.mult[:, i]))
        if p.vtype[i] == VType.UNIFORM:
            v = (y[:, i] / m - p.p1[i]) / (p.p2[i] - p.p1[i])
            inside = (v > 0) & (v < 1)
            z[:, i] = ndtri(np.where(inside, v, 0.5))
            ln += np.where(inside, 0.5 * z[:, i] ** 2, -np.inf) - math.log(p.p2[i] - p.p1[i]) - np.log(m)
        else:
            log = p.vtype[i] == VType.LOGNORMAL
            z[:, i] = (np.log(y[:, i] / (p.p1[i] * m)) if log else y[:, i] / m - p.p1[i]) / p.p2[i]
            ln -= math.log(p.p2[i]) + (0.0 if log else np.log(m))
    L = p.chol[:LINE, :LINE]
    u = np.linalg.solve(L, z.T).T
    return ln - 0.5 * np.sum(u * u, axis=1) - float(np.sum(np.log(np.diag(L)))), z


def _propose(p: LSParams, n: int, rng, centres=None):
    """n rows from a mixture. With centres (U_j, F_j), harmful rows of the round before: U ~ N(U_j, NEAR^2), factors as in F_j with
    FLIP of them changed. A share SPREAD_OUT (all rows without centres) has U ~ N(0, WIDE^2) and factors with raised probability.
    A factor that is certain or impossible given its parent is never changed; every second cap is missed. In K1 the visible
    path and the arrival of the partner are drawn afterwards, mostly so that a conflict is possible (_conflict)."""
    act = np.flatnonzero((p.vtype != VType.CONST) & ~np.isin(np.arange(NVAR), (LINE, 2, 5) if p.kernel == Kernel.CROSSING else (LINE,)))
    k, wide = len(act), np.full(n, True) if centres is None else rng.random(n) < SPREAD_OUT
    U0, F0 = (np.zeros((1, NVAR)), np.zeros((1, NFAC), bool)) if centres is None else centres
    j, Z, U = rng.integers(len(U0), size=n), rng.standard_normal((n, NVAR))[:, act], np.zeros((n, NVAR))
    U[:, act] = np.where(wide[:, None], WIDE * Z, U0[j][:, act] + NEAR * Z)
    F, C, free = np.zeros((n, NFAC), bool), np.zeros((n, NFAC), bool), np.zeros((n, NFAC), bool)
    for f in range(NFAC):
        q = np.where(F[:, p.parent[f]], p.p_on[f], p.p_off[f]) if p.parent[f] >= 0 else np.full(n, p.p_on[f])
        free[:, f] = (q > 0) & (q < 1)
        F[:, f] = rng.random(n) < np.where(free[:, f], np.where(wide, 0.3, np.where(F0[j, f], 1 - FLIP, FLIP)), q)
        C[:, f] = F[:, f] & (rng.random(n) < 0.5) & (p.cap_f[f] < p.hi[0])
    on, off, V = (free & F).astype(float), (free & ~F).astype(float), U[:, act]
    r2 = np.sum(V * V, axis=1)
    ln_g = -0.5 * r2 / WIDE**2 - k * math.log(WIDE) + on.sum(1) * math.log(0.3) + off.sum(1) * math.log(0.7)
    if centres is not None:
        ln1, ln0, V0, near = np.where(F0, math.log(1 - FLIP), math.log(FLIP)).T, np.where(F0, math.log(FLIP), math.log(1 - FLIP)).T, U0[:, act], np.empty(n)
        for a in range(0, n, 20_000):
            i = slice(a, a + 20_000)
            m = (V[i] @ V0.T - 0.5 * r2[i, None] - 0.5 * np.sum(V0 * V0, axis=1)) / NEAR**2 + on[i] @ ln1 + off[i] @ ln0
            top = m.max(axis=1)
            near[i] = top + np.log(np.exp(m - top[:, None]).mean(axis=1))
        ln_g = np.logaddexp(math.log(SPREAD_OUT) + ln_g, math.log(1 - SPREAD_OUT) + near - k * math.log(NEAR))
    ln_w = -0.5 * r2 - ln_g + (F & (p.cap_f < p.hi[0])).sum(axis=1) * math.log(2.0) - math.log(n)
    if p.kernel == Kernel.CROSSING:
        ln_w += _conflict(p, U, F, C, rng)
    return U, F, C, ln_w


def _conflict(p: LSParams, U, F, C, rng) -> np.ndarray:
    """Draw variables 5 (visible path) and 2 (arrival) of K1 into U; returns ln(density / proposal).

    Three ways to draw. Seen too late (40 %): the visible path is short enough that a conflict can happen at all, and the arrival is
    uniform over the interval in which RX-1 cannot stop any more and is still in the zone when the partner arrives. With c = W + L_e
    (0 if only the front counts) and vz = speed at the zone, the partner arrives in time if y/v_act - t_sys < (v0 - vz)/a + c/max(vz, 1);
    that gives the largest vz, and the interval is vz^2 / (2 a v0) long. Any visible path (45 %): uniform over all times at which both
    can be in the zone. No condition (15 %)."""
    n, way = len(U), rng.random(len(U))
    x = kernels.eval_u(p, U, F, C)["x"]                               # U[:, 5] = 0: x5 is the median given the factors
    arrive, stop, v = x[:, 1] / x[:, 0], x[:, 0] / (2 * x[:, 7]), x[:, 3]
    v0, a, c = x[:, 0], x[:, 7], x[:, 4] + p.L_e if p.L_e > 0 else np.zeros(n)
    begin = np.maximum(arrive - (x[:, 4] + p.L_p) / v, p.lo[2])
    last = np.maximum(arrive + stop + c, begin + 0.1)
    median = p.p1[5] * np.exp(F @ np.log(p.mult[:, 5]))
    most = np.log(np.maximum(v * (x[:, 6] + v0 / a + c), 1e-9) / median) / p.p2[5]
    U[:, 5] = np.where(way < 0.4, ndtri(np.maximum(rng.random(n) * ndtr(most), 1e-300)), WIDE * rng.standard_normal(n))
    path = np.clip(median * np.exp(p.p2[5] * U[:, 5]), p.lo[5], p.hi[5]) / v
    lead = path - x[:, 6]
    slow = np.clip(v0 - a * (lead - c), 0.0, 1.0)                     # vz up to 1 m/s
    b = a * lead - v0
    fast = (-b + np.sqrt(b * b + 4 * a * c)) / 2
    vz = np.clip(np.where(fast > 1, fast, slow) if p.L_e > 0 else v0 - a * lead, 0.0, v0)
    late = np.maximum(arrive - stop + lead, p.lo[2])
    end = np.maximum(np.where(vz < v0, late + vz * vz / (2 * a * v0), arrive + c / v0), late + 1e-4)
    first, until = np.where(way < 0.4, late, begin), np.where(way < 0.4, end, last)
    t = first + (until - first) * rng.random(n)
    U[:, 2] = np.where(way < 0.85, np.log(t / p.p1[2]) / p.p2[2], WIDE * rng.standard_normal(n))
    t = p.p1[2] * np.exp(p.p2[2] * U[:, 2])
    per_u = math.sqrt(2 * math.pi) * t * p.p2[2]                      # density of u2 = density of t x this
    uniform = lambda i, j: np.where((t >= i - 1e-9) & (t <= j + 1e-9), per_u / (j - i), 0.0)
    seen_late = np.where(U[:, 5] <= most + 1e-9, 1 / np.maximum(ndtr(most), 1e-300), 0.0)
    path_wide = np.exp(0.5 * U[:, 5] ** 2 * (1 - 1 / WIDE**2)) / WIDE  # density of the wide draw of u5 / standard normal
    g = 0.4 * seen_late * uniform(late, end) + path_wide * (0.45 * uniform(begin, last) + 0.15 / WIDE * np.exp(-0.5 * (U[:, 2] / WIDE) ** 2))
    return -0.5 * U[:, 2] ** 2 - np.log(g)


_POOLS: dict[str, Rows] = {}     # by content of the planning block: scenarios that a release does not change keep their rows


def _deviations(p: LSParams, toward: np.ndarray) -> list[tuple[LSParams, LSParams]]:
    """[(block for the variables 0 to 8 and the factors, block for variable 9)]: the planning twin and worlds that differ from it. The rows
    are placed so that they serve all of them alike. toward [10]: sign of the direction in which harm lies, 0 if there is none.

    1 the twin · 2 heavier tail · 3 less grip and more latency · 4 and 5 every variable 0.4 or 1 standard deviation toward harm, wider spreads,
    rare factors more frequent · 6 every spread 1.5 times as wide; variable 9 with a t tail (nu 4), in 3, 5 and 6 also 25 % worse and 20 % wider."""
    side, tail = side_of(p.ls), world.line_table({"family": "t", "nu": 4})
    random = np.isin(p.vtype, (VType.NORMAL, VType.LOGNORMAL)) & (np.arange(NVAR) != LINE)

    def moved(steps: float, wider: float, often: float) -> LSParams:
        shift = steps * toward * p.p2
        p1 = np.where(random, np.where(p.vtype == VType.LOGNORMAL, p.p1 * np.exp(np.where(random, shift, 0.0)), p.p1 + shift), p.p1)
        rare = lambda q: np.where((q > 0) & (q < 1), np.minimum(q * often, 0.5 + q / 2), q)
        return dataclasses.replace(p, p1=p1, p2=np.where(random, p.p2 * wider, p.p2), p_on=rare(p.p_on), p_off=rare(p.p_off))

    p1, mult = p.p1.copy(), p.mult.copy()
    for i, factor in {Kernel.CROSSING: ((7, 0.9), (6, 1.1)), Kernel.OBSTACLE: ((7, 0.9), (6, 1.1)), Kernel.FALSE_START: ((7, 0.9),), Kernel.REAR_END: ((6, 0.9), (2, 1.1)),
                      Kernel.LATERAL: ((3, 0.9), (2, 1.1))}[p.kernel]:
        p1[i] *= factor
        mult[1, i] *= factor if mult[1, i] < 1 else 1.0
    grip = dataclasses.replace(p, p1=p1, mult=mult)
    heavy = dataclasses.replace(p, line_table=tail)
    bad = p.p1.copy(), p.p2.copy()
    bad[0][LINE], bad[1][LINE] = bad[0][LINE] * (0.75 if side < 0 else 1.3), bad[1][LINE] * 1.2
    worse = dataclasses.replace(p, p1=bad[0], p2=bad[1], line_table=tail)
    return [(p, p), (p, heavy), (grip, worse), (moved(0.4, 1.15, 1.2), heavy), (moved(1.0, 1.3, 1.5), worse), (moved(0.0, 1.5, 1.5), worse)]


def _draw_rows(p: LSParams) -> Rows:
    """Candidates in four rounds; the last one is thinned to about KEPT rows, each kept with a probability proportional to its share of the
    harm, averaged over the worlds of _deviations. In K1 harm can need a narrow band of variable 9, hence the finer grid there: a row
    whose band is missed would be lost without a trace."""
    side, rng, toward = side_of(p.ls), np.random.default_rng([77, int(p.ls[3:])]), np.zeros(NVAR)
    fine = 6 if p.L_e > 0 else 3 if p.kernel == Kernel.CROSSING else 1
    nodes = NODES * (2 if p.L_e > 0 else 1)

    def harm(U, F, C, ln_w, grid):
        """Share of each row in the harm, mean over the worlds and both tiers. The row keeps its variables 0 to 8; the worlds differ in density."""
        y, out, integral, worlds = physical(p, U, F), np.zeros(len(U)), {}, _deviations(p, toward)
        own = _ln_density(p, y[:, :LINE], F)[0]
        for density, line in worlds:
            if id(line) not in integral:
                integral[id(line)] = kernels.line_integral(line, U, F, C, grid=grid * fine + 1, umax=8.0)
            w = np.exp(ln_w + _ln_density(density, y[:, :LINE], F)[0] - own + _ln_factors(density, F, C))
            for t in TIERS:
                r = w * integral[id(line)][f"p_{t}"]
                out += r / max(r.sum(), 1e-300) / (len(TIERS) * len(worlds))
        return out

    centres = None
    for n, grid in ((CANDIDATES // 3, 40), (CANDIDATES // 6, 40), (CANDIDATES // 6, 40), (CANDIDATES, 80)):
        U, F, C, ln_w = _propose(p, n, rng, centres)
        r = harm(U, F, C, ln_w, grid)
        i = rng.choice(n, CENTRES, p=r / r.sum())
        centres, mean = (U[i], F[i]), r @ U
        toward = np.where(np.abs(mean) > 0.2, np.sign(mean), 0.0)
    i = rng.random(CANDIDATES) < np.minimum(1.0, KEPT * r)
    U, F, C, ln_w = U[i], F[i], C[i], ln_w[i] - np.log(np.minimum(1.0, KEPT * r[i]))
    y = physical(p, U, F)[:, :LINE]
    x, edges = kernels.eval_u(p, U, F, C)["x"], np.linspace(math.log(p.lo[LINE]), math.log(p.hi[LINE]), nodes + 1)
    n, step, out = len(x), edges[1] - edges[0], {k: np.empty((len(x), nodes + 2), np.float32) for k in OUTCOMES}
    for a in range(0, n, 1_000):       # one point in every cell, at a random place per row, so that the error of a jump averages out
        m = min(1_000, n - a)
        at = np.column_stack([np.full(m, edges[0]), edges[None, :-1] + step * rng.random((m, 1)), np.full(m, edges[-1])])
        X = np.repeat(x[a:a + m], nodes + 2, axis=0)
        X[:, LINE] = np.exp(at).ravel()
        o = kernels.eval_x(p, X)
        for k in out:
            out[k][a:a + m] = o[k].reshape(at.shape)
    return Rows(p, y, F, C, ln_w, x, edges, {k: v[:, -1 if side < 0 else 0].astype(float) for k, v in out.items()}, {k: np.diff(v, axis=1) for k, v in out.items()})


def rows(plan: dict, ls: str) -> Rows:
    """Encounters for the line integration of one LS: the same for every parameter set and every replicate of a plan.

    Rows without harm in all worlds of _deviations are dropped. For a twin far beyond them q can be too low, and the error bar does not
    show it; so every full run compares q with the random simulation, and a study with replicates has to do that for its world."""
    p = strategy.planning_block(plan["release"], ls, plan["conditions"]["findings"], strategy.P_CAP_TARGET)
    key = strategy.block_key(p)
    if key not in _POOLS:
        if len(_POOLS) >= 40:                            # about 40 MB each
            _POOLS.pop(next(iter(_POOLS)))
        _POOLS[key] = _draw_rows(p)
    return _POOLS[key]


@dataclass(frozen=True)
class Integral:
    """Line integral of one tail family. `row` holds weighted values, so their sum is the probability."""
    q: dict                      # {outcome: probability}. The rows are chosen for harm: P(HB) cannot be computed from them
    se: dict                     # its standard error from the choice of rows
    row: dict
    by: dict                     # {outcome: derivatives of `row` by the centre of ln x9, ln sigma and the shape}


_AT = np.arange(-10.0, 60.0, 0.01)


def integrate(r: Rows, e: Estimates, family: str, dependent: bool = False) -> Integral:
    """Probability of each outcome under the estimates: sum over cells of outcome x probability of the cell under the fitted family,
    written as a sum over the jumps, so that only P(T > edge) is needed. Same quantity as kernels.line_integral (tests).

    dependent: recognition fails exactly in the encounters with the most dangerous variable 9 (DF-05), not independently of it. A row in
    which factor f was recognised then counts only for T below the point t_f with P(T > t_f) = 1 - p_cap, the other rows only above it.
    Values only, no derivatives."""
    p, fit, numbers = e.block(family), e.tails[family], e.twin_numbers(family)
    centre = fit.get("mu") + r.F @ _ln_mult(numbers["factors"], LINE) + fit.get("beta") * np.log(r.x[:, 0] / 10.0)
    sigma = math.exp(fit.get("sigma"))
    T = (e.side * (r.edges[None, :] - centre[:, None]) / sigma).astype(np.float32)
    at = np.clip((T - _AT[0]) * 100.0, 0, len(_AT) - 1.01)
    k = at.astype(np.int32)
    part = at - k
    S, f, Ss = (v[k] + part * (v[k + 1] - v[k]) for v in (c.astype(np.float32) for c in survival(family, fit.get("shape"), _AT, e.tail_quantile)))
    ln_w = r.ln_w + _ln_density(p, r.y, r.F)[0] - _ln_density(r.p, r.y, r.F)[0]
    if dependent:
        most, least = np.ones(len(r.F)), np.zeros(len(r.F))           # P(T > t) at the lower and the upper end of the interval of a row
        for f in np.flatnonzero(p.cap_f < p.hi[0]):
            missed = 1 - p.p_cap[f]
            most = np.where(r.F[:, f] & ~r.C[:, f], np.minimum(most, missed), most)
            least = np.where(r.F[:, f] & r.C[:, f], np.maximum(least, missed), least)
        inside, w = most > least, np.exp(ln_w + _ln_factors(p, r.F, None))
        S = np.clip(S, least[:, None], np.maximum(most, least)[:, None]) - least[:, None]
        row = {o: np.where(inside, w * ((most - least) * r.safe[o] + e.side * np.einsum("ij,ij->i", S, r.jump[o])), 0.0) for o in OUTCOMES}
        return Integral({o: float(v.sum()) for o, v in row.items()}, {o: float(np.sqrt(np.sum(v * v))) for o, v in row.items()}, row, {})
    w = np.exp(ln_w + _ln_factors(p, r.F, r.C))
    row = {o: w * (r.safe[o] + e.side * np.einsum("ij,ij->i", S, r.jump[o])) for o in OUTCOMES}
    by = {o: (w * np.einsum("ij,ij->i", f, r.jump[o]) / sigma, e.side * w * np.einsum("ij,ij,ij->i", f, T, r.jump[o]),
              e.side * w * np.einsum("ij,ij->i", Ss, r.jump[o])) for o in OUTCOMES}
    return Integral({o: float(v.sum()) for o, v in row.items()}, {o: float(np.sqrt(np.sum(v * v))) for o, v in row.items()}, row, by)


# ---- parameter uncertainty -----------------------------------------------------------------------------------------------------

def _scores(p: LSParams, r: Rows, names) -> np.ndarray:
    """d ln(density of a row) / d parameter, for variables 0 to 8, their correlations and the factor probabilities.

    d q / d parameter = sum of (weighted harm x score), so the same rows serve every parameter without a new simulation."""
    z, inv = _ln_density(p, r.y, r.F)[1], np.linalg.inv(p.chol[:LINE, :LINE] @ p.chol[:LINE, :LINE].T)
    s, out = z @ inv, np.empty((len(z), len(names)))
    for c, (kind, i, *more) in enumerate(names):
        if kind == "corr":
            v = s[:, i] * s[:, more[0]] - inv[i, more[0]]
        elif kind in ("p_on", "p_off"):
            q = max(p.p_on[i] if kind == "p_on" else p.p_off[i], 1e-12)
            v = np.where(r.F[:, i], 1 / q, -1 / max(1 - q, 1e-12))
            if p.parent[i] >= 0:
                v = np.where(r.F[:, p.parent[i]] == (kind == "p_on"), v, 0.0)
        elif kind == "loc":
            v = s[:, i] / p.p2[i]
        elif kind == "scale":
            v = z[:, i] * s[:, i] - 1
        else:                                            # ln of a multiplier: of a factor, of dry or wet rows, of all rows
            v = s[:, i] / p.p2[i] if p.vtype[i] == VType.LOGNORMAL else (p.p1[i] / p.p2[i] + z[:, i]) * s[:, i] - 1
            v = v * (r.F[:, more[0]] if kind == "mult" else {"all": 1.0, "dry": ~r.F[:, 1], "wet": r.F[:, 1]}[kind])
        out[:, c] = v
    return out


def ln_q_variance(r: Rows, e: Estimates, family: str, integral: Integral, tier: str) -> dict[str, float]:
    """Variance of ln q from the errors of the estimated parameters, by block (delta method)."""
    o, fit, p = f"p_{tier}", e.tails[family], e.block(family)
    h, q, var = integral.row[o], max(integral.q[o], 1e-300), {}
    for names, cov in e.blocks:
        g = h @ _scores(p, r, names) / q
        kind, *index = names[0]
        var[f"variable {index[0]}" if kind == "loc" else f"{kind} {index}"] = float(g @ cov @ g)
    by_centre, by_sigma, by_shape = integral.by[o]
    g = [{"sigma": by_sigma, "shape": by_shape, "mu": by_centre, "beta": by_centre * np.log(r.x[:, 0] / 10.0)}[k].sum() if k != "mult"
         else by_centre @ r.F[:, i[0]] for k, *i in fit.names]
    var["variable 9"] = float(np.array(g) @ fit.cov @ np.array(g)) / q**2
    return var


def exact_factor(r: Rows, e: Estimates, integral: Integral, tier: str, conf: float) -> tuple[float, dict]:
    """Largest q over the box of Clopper-Pearson bounds (`conf` per side) of recognition rates and rare frequencies, divided by q.

    q is linear in each of them, so the largest value is at a corner; no direction is assumed (K1 is not monotone)."""
    p, h, axes, where = e.block(), integral.row[f"p_{tier}"], [], []
    for kind in ("recognition", "frequency"):
        for f, (hits, trials) in e.exact[kind].items():
            ends = (float(clopper_pearson_lower(hits, trials, conf)), float(clopper_pearson_upper(hits, trials, conf))) if trials else (0.0, 1.0)
            if kind == "recognition" and trials == 0:
                ends = (0.0, 0.0)                        # nothing seen: no credit for the cap
            now = p.p_cap[f] if kind == "recognition" else max(hits, 0.5) / trials
            if kind == "recognition":
                axes.append([np.where(r.F[:, f], np.where(r.C[:, f], v / max(now, 1e-12), (1 - v) / (1 - now)), 1.0) for v in ends])
            else:
                axes.append([np.where(r.F[:, f], v / now, 1.0) for v in ends])
            where.append((kind, f, *ends))
    if not axes:
        return 1.0, {}
    corners = {c: float(np.sum(h * np.prod([axes[k][j] for k, j in enumerate(c)], axis=0))) for c in itertools.product((0, 1), repeat=len(axes))}
    worst = max(corners, key=corners.get)
    return max(corners[worst] / max(h.sum(), 1e-300), 1.0), {
        f"{kind} of factor {f}": {"lower": a, "upper": b, "used": ("lower", "upper")[j]} for (kind, f, a, b), j in zip(where, worst)}


@dataclass(frozen=True)
class QBound:
    """q of one scenario and tier with everything that multiplies it."""
    best: str                    # family with the smallest AIC: point estimate
    deciding: str                # family with the largest q times parameter factor: bound
    q: dict                      # {family: q}
    factor: dict                 # {family: parameter factor}
    parts: dict                  # factors of the deciding family by part of the parameter region
    variance: dict               # variance of ln q by block, deciding family
    exact: dict                  # bounds of recognition rates and rare frequencies, and which end was used

    @property
    def envelope(self) -> float:
        """Tail factor: q of the deciding family over q of the best one."""
        return self.q[self.deciding] / max(self.q[self.best], 1e-300)


def q_bounds(e: Estimates, r: Rows, integrals: dict, plan: dict, offset: dict | None) -> dict[str, QBound]:
    """{tier: QBound}. The error share of the parameter region is split over its parts as the plan says."""
    region, out = plan["errors"]["parameter_region"][e.ls], {}
    for tier in TIERS:
        q = {fam: v.q[f"p_{tier}"] for fam, v in integrals.items()}
        factor, parts, var, exact = {}, {}, {}, {}
        for fam, integral in integrals.items():
            var[fam], exact[fam] = ln_q_variance(r, e, fam, integral, tier), {}
            parts[fam] = {"twin parameters": delta_inflation([1.0], [[sum(var[fam].values())]], 1 - region["per_part"])}
            if offset is not None:
                g = integral.row[f"p_{tier}"] @ _scores(e.block(fam), r, offset["names"]) / max(q[fam], 1e-300)
                parts[fam]["offset of the paired runs"] = delta_inflation(g, np.array(offset["cov"]), 1 - region["per_part"])
            if region["exact"]:
                parts[fam]["exact bounds"], exact[fam] = exact_factor(r, e, integral, tier, 1 - region["per_exact_side"])
            factor[fam] = float(np.prod(list(parts[fam].values())))
        deciding = max(q, key=lambda k: q[k] * factor[k])
        out[tier] = QBound(e.best, deciding, q, factor, parts[deciding], var[deciding], exact[deciding])
    return out


# ---- proving ground -------------------------------------------------------------------------------------------------------------

STAGE_GROUPS = {"zebra crossing": ("LS-01", "LS-02"), "turn or queue": ("LS-03", "LS-04", "LS-09")}
OFFSETS = (("dry", 7), ("wet", 7), ("all", 6))           # deceleration on dry and wet roads, latency


def cases(plan: dict) -> dict:
    """240 staged cases, 48 per encounter scenario, half of them wet. The speed varies as in the twin prior; RX-1 starts far away and
    detects the partner late enough to need the brake, so that braking decides the margin."""
    rng, setup, names, X, F = np.random.default_rng([plan["seeds"]["proving_ground"], 1]), plan["proving_ground"], [], [], []
    for ls in setup["scenarios"]:
        n, p = setup["per_scenario"], strategy.planning_block(plan["release"], ls, plan["conditions"]["findings"])
        x = np.tile(np.where(p.vtype == VType.UNIFORM, (p.p1 + p.p2) / 2, p.p1), (n, 1))
        x[:, 0] = np.clip(p.p1[0] + p.p2[0] * rng.uniform(-1.5, 1.5, n), p.lo[0], p.hi[0])
        x[:, 1], x[:, LINE] = p.p2[1], p.p2[1] * rng.uniform(0.45, 0.6, n)
        if p.kernel == Kernel.CROSSING:
            x[:, 2], x[:, 5] = x[:, 1] / x[:, 0], p.hi[5]
        f = np.zeros((n, NFAC), bool)
        f[:round(n * setup["wet_share"]), 1] = True
        f[:, 3] = ls == "LS-02"                          # one of its two occluders is always there
        names, X, F = names + [ls] * n, X + [x], F + [f]
    return {"ls": np.array(names), "case": np.vstack(X), "factors": np.vstack(F)}


def split(plan: dict) -> np.ndarray:
    """True = the run corrects the twin, False = it tests it. Drawn before the start, balanced by scenario and road state."""
    rng, setup = np.random.default_rng([plan["seeds"]["split"], 2]), plan["proving_ground"]
    wet = round(setup["per_scenario"] * setup["wet_share"])
    return np.concatenate([rng.permutation(np.arange(m) < m // 2) for _ in setup["scenarios"] for m in (wet, setup["per_scenario"] - wet)])


def _twin_runs(est: dict[str, Estimates], c: dict) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Deceleration, latency and margin of the same cases in the twin."""
    a, t, g = (np.empty(len(c["ls"])) for _ in range(3))
    for ls in np.unique(c["ls"]):
        i, p, prior, ratio = np.flatnonzero(c["ls"] == ls), est[ls].block(), twin.prior(ls)["vars"], np.ones(NVAR)
        for v in (6, 7, LINE):
            ratio[v] = p.p1[v] / prior[v]["p1"]
        x = world.final_x(p, c["case"][i] * ratio, c["factors"][i], c["factors"][i] & (p.cap_f < p.hi[0]))
        a[i], t[i], g[i] = x[:, 7], x[:, 6], kernels.eval_x(p, x)["g"]
    return a, t, g


def paired_runs(est: dict[str, Estimates], plan: dict, world_=None) -> tuple[dict[str, Estimates], dict, dict]:
    """(corrected estimates, offsets per scenario, evidence).

    120 runs give the ratio of real to simulated deceleration (dry, wet) and latency per group of scenarios; the twin is multiplied
    with it. The margin has no number of its own in the twin: its offset is reported and, after the correction, tested. The other
    120 runs test the corrected twin: 90 % interval of the mean difference inside the frozen limits, per group and road state."""
    c, half = cases(plan), split(plan)
    real, (a, t, g) = proving_ground(plan["release"], c, plan["seeds"]["proving_ground"], world_), _twin_runs(est, c)
    wet, corrected, offsets, evidence = c["factors"][:, 1], dict(est), {}, {"correction": {}, "test": {}}
    for group, members in STAGE_GROUPS.items():
        use, found = np.isin(c["ls"], members) & half, {}
        for name, sel, value in (("deceleration dry", use & ~wet, np.log(real.a_real / a)), ("deceleration wet", use & wet, np.log(real.a_real / a)),
                                 ("latency", use, np.log(real.t_sys_real / t)), ("margin_m", use, real.g_real - g)):
            v = value[sel]
            found[name] = {"mean": float(v.mean()), "se": float(v.std(ddof=1) / math.sqrt(len(v))), "runs": len(v)}
        evidence["correction"][group] = found
        dry, wet_, late = (found[k]["mean"] for k in ("deceleration dry", "deceleration wet", "latency"))
        for ls in members:
            v7, v6, m = est[ls].numbers["vars"][7], est[ls].numbers["vars"][6], est[ls].numbers["factors"][1]["mult"][7]
            change = {"vars": {7: {"p1": v7["p1"] * math.exp(dry), "p2": v7["p2"] * (math.exp(dry) if v7["type"] == "normal" else 1.0)},
                               6: {"p1": v6["p1"] * math.exp(late)}}, "factors": {1: {"mult": {7: m * math.exp(wet_ - dry)}}}}
            corrected[ls] = dataclasses.replace(est[ls], numbers=world.merge(est[ls].numbers, change))
            offsets[ls] = {"names": OFFSETS, "cov": np.diag([found[k]["se"] ** 2 for k in ("deceleration dry", "deceleration wet", "latency")]).tolist()}
    evidence["wet_deceleration_in_the_twin"] = {}        # measured on the blocks: did the correction arrive?
    for group, members in STAGE_GROUPS.items():
        for ls in members:
            before, after = (float(np.log(b.p1[7] * b.mult[1, 7])) for b in (est[ls].block(), corrected[ls].block()))
            want = evidence["correction"][group]["deceleration wet"]["mean"]
            evidence["wet_deceleration_in_the_twin"][ls] = {"before": math.exp(before), "after": math.exp(after), "ln_change": after - before, "ln_ratio_measured": want,
                                                            "applied": abs(after - before - want) < 1e-4}
    evidence["margin"] = "the offset of the margin is reported and tested, and has no term in q: the twin has no number for it once deceleration and latency are corrected"
    (a, t, g), limits, passed = _twin_runs(corrected, c), plan["equivalence"], True
    differences = {"deceleration_percent": 100 * (real.a_real / a - 1), "latency_s": real.t_sys_real - t, "margin_m": real.g_real - g}
    for group, members in {**STAGE_GROUPS, "all": tuple(plan["proving_ground"]["scenarios"])}.items():
        for state, on in (("dry", ~wet), ("wet", wet)):
            out, sel = {}, np.isin(c["ls"], members) & ~half & on
            for name, d in differences.items():
                mean, wide = float(d[sel].mean()), float(student.ppf(0.95, sel.sum() - 1) * d[sel].std(ddof=1) / math.sqrt(sel.sum()))
                ok = bool(max(abs(mean - wide), abs(mean + wide)) < limits[name])
                out[name], passed = {"mean": mean, "interval": [mean - wide, mean + wide], "limit": limits[name], "runs": int(sel.sum()), "passed": ok}, passed and ok
            evidence["test"][f"{group}, {state}"] = out
    evidence |= {"passed": passed, "runs": {"correct": int(half.sum()), "test": int((~half).sum())},
                 "latency_real": {"mean": float(real.t_sys_real.mean()), "sd": float(real.t_sys_real.std(ddof=1)), "runs": len(real.t_sys_real)}}
    return corrected, offsets, evidence
