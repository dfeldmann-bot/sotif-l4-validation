"""Sequential tests and e-processes."""
import numpy as np
import pytest
from scipy.integrate import quad
from scipy.stats import gamma, poisson

from rx1.stats import sequential as S


def test_sprt_decisions():
    lam0, lam1 = 1e-3, 1e-2
    t = S.sprt_zero_failure_time(lam0, lam1, 0.05, 0.05)
    assert t == pytest.approx(np.log(19) / 9e-3)
    assert S.sprt_poisson(0, 0.999 * t, lam0, lam1, 0.05, 0.05) == "continue"
    assert S.sprt_poisson(0, 1.001 * t, lam0, lam1, 0.05, 0.05) == "accept_h0"
    assert S.sprt_poisson(2, 1.0, lam0, lam1, 0.05, 0.05) == "reject_h0"
    with pytest.raises(ValueError):
        S.sprt_poisson(0, 1.0, lam1, lam0, 0.05, 0.05)


def test_sprt_thresholds_with_alpha_different_from_beta():
    """alpha = 0.01, beta = 0.2: alarm at LLR >= ln(80), accept at LLR <= ln(0.2/0.99)."""
    lam0, lam1, a, b = 1.0, 2.0, 0.01, 0.2
    t0 = np.log(0.99 / 0.2)
    assert S.sprt_zero_failure_time(lam0, lam1, a, b) == pytest.approx(t0)
    assert S.sprt_poisson(0, t0 - 1e-6, lam0, lam1, a, b) == "continue"
    assert S.sprt_poisson(0, t0 + 1e-6, lam0, lam1, a, b) == "accept_h0"
    t_alarm = 10 * np.log(2) - np.log(80)                        # LLR at k = 10 equals ln 80 here
    assert S.sprt_poisson(10, t_alarm - 1e-6, lam0, lam1, a, b) == "reject_h0"
    assert S.sprt_poisson(10, t_alarm + 1e-6, lam0, lam1, a, b) == "continue"
    for bad in ((0.6, 0.5), (0.0, 0.1), (0.1, 0.0)):
        with pytest.raises(ValueError):
            S.sprt_poisson(0, 1.0, lam0, lam1, *bad)
        with pytest.raises(ValueError):
            S.sprt_zero_failure_time(lam0, lam1, *bad)


def sim_sprt(rate, lam0, lam1, alpha, beta, n_paths, seed):
    """Share of paths ending in (alarm, accept), looked at at every event and between events."""
    rng = np.random.default_rng(seed)
    alarms = accepts = 0
    for _ in range(n_paths):
        k, t = 0, 0.0
        while True:
            t_next = t + rng.exponential(1 / rate)
            t_accept = (k * np.log(lam1 / lam0) - np.log(beta / (1 - alpha))) / (lam1 - lam0)
            if t_next >= t_accept:                               # LLR falls to the lower limit first
                assert S.sprt_poisson(k, t_accept + 1e-9, lam0, lam1, alpha, beta) == "accept_h0"
                accepts += 1
                break
            k, t = k + 1, t_next
            if S.sprt_poisson(k, t, lam0, lam1, alpha, beta) == "reject_h0":
                alarms += 1
                break
    return alarms / n_paths, accepts / n_paths


@pytest.mark.heavy
def test_sprt_error_rates():
    alpha, beta = 0.01, 0.2
    false_alarm, _ = sim_sprt(1.0, 1.0, 2.0, alpha, beta, 20000, seed=21)
    _, miss = sim_sprt(2.0, 1.0, 2.0, alpha, beta, 20000, seed=22)
    assert 0.003 < false_alarm <= alpha / (1 - beta) + 3 * np.sqrt(alpha / 20000)
    assert 0.1 < miss <= beta / (1 - alpha) + 3 * np.sqrt(beta * 0.8 / 20000)


def test_e_value_simple():
    assert S.e_value_simple(0, 0.0, 1.0, 2.0) == 1.0
    assert S.e_value_simple(3, 2.0, 1.0, 2.0) == pytest.approx(8 * np.exp(-2))
    with pytest.raises(ValueError):
        S.e_value_simple(0, 1.0, 2.0, 1.0)


@pytest.mark.parametrize("k,T,lam0,a,b", [(0, 0, 0.5, 1, 2), (0, 5, 0.5, 1, 2), (7, 10, 0.5, 1, 2),
                                          (2, 3, 1.0, 0.5, 1), (50, 2000, 0.01, 1, 100), (0, 3000, 1.0, 1, 1),
                                          (900, 3000, 1.0, 2, 1)])
def test_e_value_mixture_equals_quadrature(k, T, lam0, a, b):
    """Integral over y = lam - lam0 of the simple e-value against the truncated Gamma density."""
    norm_const = gamma.sf(lam0, a, scale=1 / b)

    def log_f(y):
        lam = lam0 + y
        return k * np.log(lam / lam0) - y * T + gamma.logpdf(lam, a, scale=1 / b) - np.log(norm_const)

    peak = max((k + a - 1) / (T + b) - lam0, 0.0)
    width = max(np.sqrt(k + a) / (T + b), 1 / (T + b))
    ref = log_f(peak)
    pts = [p for p in (peak, peak + 10 * width) if p > 0]
    total = sum(quad(lambda y: np.exp(log_f(y) - ref), lo, hi, limit=200)[0]
                for lo, hi in zip([max(peak - 10 * width, 0.0)] + pts, pts + [peak + 60 * width + 50 / (T + b)]))
    assert np.log(S.e_value_mixture(k, T, lam0, a, b)) == pytest.approx(ref + np.log(total), abs=1e-6)


def event_paths(rate, t_end, n_paths, seed):
    """Event counts k and times t of Poisson paths, padded past t_end."""
    m = rate * t_end
    cols = int(m + 8 * np.sqrt(m) + 10)
    t = np.cumsum(np.random.default_rng(seed).exponential(1 / rate, (n_paths, cols)), axis=1)
    assert t[:, -1].min() > t_end
    return np.broadcast_to(np.arange(1, cols + 1), t.shape), t


@pytest.mark.parametrize("share", [1.0, 0.5])
@pytest.mark.parametrize("kind", ["simple", "mixture"])
def test_e_process_false_alarm_under_continuous_looking(share, kind):
    """E only rises at an event, so looking after every event sees its maximum."""
    lam0, t_end, alpha = 1.0, 100.0, 0.05
    k, t = event_paths(share * lam0, t_end, 20000, seed=7)
    inside = t <= t_end
    e = np.zeros(t.shape)
    e[inside] = (S.e_value_simple(k[inside], t[inside], lam0, 1.5) if kind == "simple"
                 else S.e_value_mixture(k[inside], t[inside], lam0, 1.0, 1.0))
    false_alarm = np.mean((e >= 1 / alpha).any(axis=1))
    assert false_alarm <= alpha
    if share == 1.0:
        assert false_alarm > 0.01          # the test is not vacuous


def test_repeated_fixed_test_inflates_false_alarms():
    """One look: at most alpha. Monthly looks for 5 years at the same limit rate: far above it."""
    once = S.repeated_fixed_test_false_alarm(1.0, 1.0, 0.05, 60.0, 1, 20000, seed=8)
    monthly = S.repeated_fixed_test_false_alarm(1.0, 1.0, 0.05, 1.0, 60, 20000, seed=8)
    assert once <= 0.05 + 3 * np.sqrt(0.05 * 0.95 / 20000)
    assert monthly > 0.15


@pytest.mark.parametrize("kind", ["fixed", "e_simple", "e_mixture"])
def test_alarm_count_is_the_first_alarming_count(kind):
    lam0, alpha = 2e-3, 0.01
    for T in (0.0, 100.0, 5000.0, 1e5):
        k = S.alarm_count(T, lam0, alpha, kind)

        def alarms(j):
            if kind == "fixed":
                return poisson.sf(j - 1, lam0 * T) <= alpha
            e = (S.e_value_simple(j, T, lam0, 2 * lam0) if kind == "e_simple"
                 else S.e_value_mixture(j, T, lam0, 1.0, 1 / lam0))
            return e >= 1 / alpha

        assert alarms(k) and (k == 0 or not alarms(k - 1))
    with pytest.raises(ValueError):
        S.alarm_count(1.0, lam0, alpha, "nope")
