"""C kernel (T1): SPEC 5 hand cases, properties, Monte Carlo and line-integral cross-checks.

All parameter values are invented for testing.
"""
import itertools
import math
import os
import subprocess
import sys
import textwrap
import time
from dataclasses import replace

import numpy as np
import pytest

from rx1 import kernels
from rx1.contracts import LINE_U, NFAC, NVAR, Injury, Kernel, LSParams, VType

C_, N_, L_, U_ = VType.CONST, VType.NORMAL, VType.LOGNORMAL, VType.UNIFORM
INF = math.inf
ALL = list(Kernel)

# (type, p1, p2, lo, hi) per variable
VARS = {
    Kernel.CROSSING: [(N_, 11, 1.5, 3, 14), (U_, 20, 45, 10, 60), (N_, 2.5, 1, 0.2, 6), (L_, 1.4, 0.3, 0.3, 4),
                      (N_, 3.5, 0.3, 2.5, 5), (L_, 6, 0.8, 0.3, 60), (L_, 0.5, 0.3, 0.1, 2), (N_, 6, 1, 2, 9),
                      (U_, 6, 85, 6, 85), (L_, 35, 0.5, 2, 150)],
    Kernel.REAR_END: [(N_, 11, 2, 3, 14), (L_, 1.2, 0.45, 0.2, 5), (U_, 4, 9, 4, 9), (L_, 1.0, 0.5, 0.2, 3),
                      (C_, 0, 0, 0, 0), (N_, 0.5, 1, -5, 5), (N_, 6, 1.2, 2, 9), (C_, 0, 0, 0, 0),
                      (U_, 18, 80, 18, 80), (L_, 1.3, 0.45, 0.3, 6)],
    Kernel.OBSTACLE: [(N_, 12, 1.5, 3, 14), (U_, 30, 120, 20, 150), (C_, 0, 0, 0, 0), (L_, 90, 0.6, 15, 200),
                      (C_, 0, 0, 0, 0), (N_, 1, 1, -5, 5), (L_, 0.8, 0.3, 0.2, 3), (N_, 5, 1, 2, 8),
                      (U_, 18, 80, 18, 80), (L_, 45, 0.6, 3, 200)],
    Kernel.LATERAL: [(N_, 11, 2, 3, 14), (L_, 0.8, 0.4, 0.1, 2.5), (L_, 0.5, 0.4, 0.1, 2), (N_, 1.5, 0.3, 0.5, 3),
                     (N_, 11, 2, 3, 16), (N_, -0.5, 1, -5, 5), (C_, 0, 0, 0, 0), (C_, 0, 0, 0, 0),
                     (U_, 18, 80, 18, 80), (L_, 1.0, 0.5, 0.2, 5)],
    Kernel.FALSE_START: [(U_, 1, 6, 0.5, 8), (N_, 2, 0.4, 0.8, 3), (L_, 3, 0.4, 0.5, 10), (C_, 0, 0, 0, 0),
                         (C_, 0, 0, 0, 0), (N_, 1, 1, -5, 5), (C_, 0, 0, 0, 0), (N_, 6, 1, 2, 9),
                         (U_, 6, 85, 6, 85), (L_, 1.2, 0.5, 0.2, 5)],
}
INJ = {Kernel.CROSSING: Injury.PED, Kernel.REAR_END: Injury.OCC_REAR_FRONT, Kernel.OBSTACLE: Injury.OCC_REAR_FRONT,
       Kernel.LATERAL: Injury.OCC_FRONT_FRONT, Kernel.FALSE_START: Injury.PED}


def block(kernel, **changes) -> LSParams:
    """A plausible parameter block with correlation, a factor network, multipliers and caps."""
    cols = list(zip(*VARS[kernel]))
    corr = np.eye(NVAR)
    for i, j, rho in ((0, 1, 0.3), (0, 7, -0.2), (2, 3, 0.4), (5, 6, -0.3)):
        corr[i, j] = corr[j, i] = rho
    parent = np.array([-1, 0, -1, -1, 2, -1, -1, -1], np.int32)
    mult = np.ones((NFAC, NVAR))
    mult[0, 9], mult[1, 7], mult[2, 6], mult[3, 0], mult[4, 9] = 0.7, 0.7, 1.3, 1.05, 0.8
    cap_f, p_cap = np.full(NFAC, INF), np.zeros(NFAC)
    cap_f[0], p_cap[0] = 9.0, 0.8
    cap_f[2], p_cap[2] = 7.0, 0.5
    kw = dict(ls="LS-test", kernel=kernel, harm_group="pedestrian", injury=INJ[kernel],
              vtype=np.array(cols[0], np.int32), p1=np.array(cols[1], float), p2=np.array(cols[2], float),
              lo=np.array(cols[3], float), hi=np.array(cols[4], float), chol=np.linalg.cholesky(corr),
              p_on=np.array([0.3, 0.6, 0.2, 0.4, 0.5, 0.1, 0.0, 1.0]),
              p_off=np.array([0.3, 0.1, 0.2, 0.4, 0.05, 0.1, 0.0, 1.0]),
              parent=parent, mult=mult, cap=13.0, cap_f=cap_f, p_cap=p_cap,
              beta=0.3 if kernel in (Kernel.CROSSING, Kernel.OBSTACLE) else 0.0)
    kw.update(changes)
    return LSParams(**kw)


def student_table():
    """A monotone heavy-tail line table."""
    return LINE_U * (1 + 0.04 * LINE_U**2)


def row(*values):
    return np.array([values], float)


def logistic(t):
    return 1 / (1 + math.exp(-t))


def ped(v, age, a, b, c):
    return logistic(a + b * v * 3.6 + c * age)


def occupant(v, a, b):
    dv = min(v / 2 / 0.44704, 40.0)
    return (logistic(a + b * dv) - logistic(a)) / (1 - logistic(a))


FRONT = ((-6.9774, 0.1620), (-9.0422, 0.1571))
REAR = ((-8.0329, 0.1793), (-12.1982, 0.2255))


def rear_front(v, tier):
    return 1 - (1 - occupant(v, *REAR[tier])) * (1 - occupant(v, *FRONT[tier]))


def front_front(v, tier):
    return 1 - (1 - occupant(v, *FRONT[tier]))**2


def check(out, g, coll, v_imp, hb):
    assert out["g"][0] == pytest.approx(g, abs=1e-9)
    assert out["coll"][0] == coll
    assert out["v_imp"][0] == pytest.approx(v_imp, abs=1e-9)
    assert out["hb"][0] == hb
    if not coll or v_imp == 0:
        assert out["p_serious"][0] == 0 and out["p_fatal"][0] == 0


# ---- hand-computed cases --------------------------------------------------------------------------------

#        v0 s0 t_arr v_act W y_open t_sys a age D            L_e  g                     coll  v_imp        hb
S31, S51, S101, S116 = (math.sqrt(s) for s in (31, 51, 101, 116))   # closing speed sqrt(vz^2 + v_act^2)
S30, S50 = math.sqrt(30), math.sqrt(50)
TZ_D = 2.5 + (10 - S50) / 5
K1 = [
    ((10, 20, 1, 1, 4, 10, 1.0, 5, 40, 5), 0.0, -10.0, True, S101, True),            # brakes too late
    ((10, 20, 1, 1, 4, 10, 0.5, 5, 40, 17), 0.0, 2.0, False, 0.0, False),            # stops 2 m short
    ((10, 20, 1, 1, 4, 10, 0.5, 5, 40, 15), 0.0, 0.0, True, 1.0, True),              # stops exactly at the zone
    ((10, 20, 1, 1, 4, 10, 0.5, 5, 40, 12), 0.0, -3.0, True, S31, True),             # partial braking
    ((10, 30, 3, 1, 4, 1, 0.5, 5, 40, 50), 0.0, 10 * (3 - TZ_D), True, S51, True),   # emerges from occlusion
    ((10, 20, 4, 2, 4, 10, 10, 5, 40, 50), 4.8, 11.2, False, 0.0, True),             # in the path < 2 s before
    ((10, 20, 5, 2, 4, 10, 10, 5, 40, 50), 4.8, 21.2, False, 0.0, False),            # gone 2 s before the actor
]


@pytest.mark.parametrize("x,L_e,g,coll,v,hb", K1)
def test_k1_hand(x, L_e, g, coll, v, hb):
    out = kernels.eval_x(block(Kernel.CROSSING, L_e=L_e), row(*x))
    check(out, g, coll, v, hb)
    if v * 3.6 >= 5:
        assert out["p_serious"][0] == pytest.approx(ped(v, 40, -6.190, 0.078, 0.038), abs=1e-12)
        assert out["p_fatal"][0] == pytest.approx(ped(v, 40, -10.204, 0.099, 0.053), abs=1e-12)


def test_k1_partner_length():
    x = row(10, 20, 0.5, 4, 4, 10, 10, 5, 40, 50)                # ego front arrives at 2 s
    check(kernels.eval_x(block(Kernel.CROSSING), x), 5.0, False, 0.0, False)       # actor gone at 1.5 s
    check(kernels.eval_x(block(Kernel.CROSSING, L_p=4.5), x), -6.25, True, S116, True)     # gone at 2.625 s


@pytest.mark.parametrize("injury", list(Injury))
def test_k1_closing_speed_for_every_injury_type(injury):
    out = kernels.eval_x(block(Kernel.CROSSING, injury=injury), row(10, 20, 1, 5, 10, 10, 1.0, 5, 40, 5))
    assert out["v_imp"][0] == pytest.approx(math.sqrt(125), abs=1e-12)


def test_k1_front_front_harm():
    p = block(Kernel.CROSSING, injury=Injury.OCC_FRONT_FRONT)
    out = kernels.eval_x(p, row(10, 20, 1, 5, 10, 10, 1.0, 5, 40, 5))
    v = math.sqrt(125)
    assert out["v_imp"][0] == pytest.approx(v, abs=1e-12)
    assert out["p_serious"][0] == pytest.approx(front_front(v, 0), abs=1e-12)
    assert out["p_fatal"][0] == pytest.approx(front_front(v, 1), abs=1e-12)


#       v h a_e T_b - x5 a_f - age t_r                  g     coll   v_imp
K2 = [
    ((20, 1.0, 5, 1, 0, 1, 5, 0, 40, 1.0), 15.0, False, 0.0),            # interior minimum above zero
    ((20, 0.5, 10, 2, 0, 1, 5, 0, 40, 1.5), -1.0, True, 10 * math.sqrt(2)),   # hit while both brake phases start
    ((20, 0.5, 10, 2, 0, -1, 5, 0, 40, 1.5), 1.0, False, 0.0),           # no follower
    ((10, 1.0, 5, 1, 0, 10, 5, 0, 40, 3.0), -5.0, True, 5.0),            # hit before the follower brakes
    ((10, 2.0, 5, 1, 0, 10, 5, 0, 40, 3.0), 5.0, False, 0.0),            # same, long gap
    ((10, 1.3, 5, 1, 0, 10, 5, 0, 40, 3.0), -2.0, True, 5 * math.sqrt(0.8)),  # hit while follower brakes
]


@pytest.mark.parametrize("x,g,coll,v", K2)
def test_k2_hand(x, g, coll, v):
    out = kernels.eval_x(block(Kernel.REAR_END), row(*x))
    check(out, g, coll, v, True)
    if v > 0:
        assert out["p_serious"][0] == pytest.approx(rear_front(v, 0), abs=1e-12)
        assert out["p_fatal"][0] == pytest.approx(rear_front(v, 1), abs=1e-12)


def test_k2_against_time_stepping():
    p = block(Kernel.REAR_END)
    X = kernels.eval_u(p, *kernels.sample(p, 200, 5))["x"]
    X[:, 5] = 1000.0                                     # follower present, no clamp on g
    out = kernels.eval_x(p, X)
    t = np.linspace(0, 16, 160001)                       # follower stops by t_r + v/a_f <= 13 s
    assert 0 < out["coll"].sum() < len(X)
    for x, g, coll, v_imp in zip(X, out["g"], out["coll"], out["v_imp"]):
        v, h, a_e, T_b, a_f, t_r = x[[0, 1, 2, 3, 6, 9]]
        te = np.minimum(t, min(T_b, v / a_e))
        xe = v * te - 0.5 * a_e * te**2 + (v - a_e * te) * (t - te)
        tf = np.clip(t - t_r, 0, v / a_f)
        xf = v * np.minimum(t, t_r) + v * tf - 0.5 * a_f * tf**2
        gap = h * v + xe - xf
        assert g == pytest.approx(gap.min(), abs=1e-6)
        if abs(gap.min()) > 1e-6:
            assert coll == (gap.min() < 0)              # the follower reaches the ego vehicle
        if coll:
            i = int(np.argmax(gap <= 0))
            closing = np.clip(v - a_f * np.maximum(t - t_r, 0), 0, None) - (v - a_e * te)
            assert v_imp == pytest.approx(closing[i], abs=2e-3)


#       v0 s0 v_lead D_sight - x5 t_sys a age D            g     coll   v_imp           hb
K3 = [
    ((20, 100, 0, 150, 0, 1, 1, 5, 40, 80), 20.0, False, 0.0, False),
    ((20, 100, 0, 150, 0, 1, 1, 5, 40, 50), -1.0, True, 10.0, True),
    ((20, 100, 0, 15, 0, 1, 1, 5, 40, 80), -1.0, True, 20.0, True),                  # sight limit, no braking
    ((5, 100, 8, 150, 0, 1, 1, 5, 40, 80), 80.0, False, 0.0, False),                 # not closing
    ((5, 100, 8, 150, 0, -90, 1, 5, 40, 80), 90.0, False, 0.0, False),               # not closing, g >= -x5
    ((20, 100, 0, 150, 0, -2, 1, 5, 40, 50), 2.0, False, 0.0, False),                # nothing there
    ((20, 100, 0, 150, 0, 1, 1, 5, 40, 59), -1.0, True, math.sqrt(10), True),
    ((20, 100, 0, 150, 0, 1, 1, 10, 40, 50), 10.0, False, 0.0, True),                # needs > 5 m/s^2
]


@pytest.mark.parametrize("x,g,coll,v,hb", K3)
def test_k3_hand(x, g, coll, v, hb):
    out = kernels.eval_x(block(Kernel.OBSTACLE), row(*x))
    check(out, g, coll, v, hb)
    if v > 0:
        assert out["p_serious"][0] == pytest.approx(rear_front(v, 0), abs=1e-12)


#       v0 m v_lat a_lat v_other x5 - - age t_c              g      coll; y = 0.5 + v_lat t_c + v_lat^2/(2 a_lat)
K4 = [
    ((14, 1.5, 0.5, 1, 14, 1, 0, 0, 40, 1), 0.375, False),
    ((14, 1.5, 0.5, 1, 14, 1, 0, 0, 40, 3), -0.625, True),
    ((14, 1.5, 0.5, 1, 14, 1, 0, 0, 40, 5), -1.0, True),
    ((14, 1.5, 0.5, 1, 14, -3, 0, 0, 40, 5), 3.0, False),
    ((14, 1.125, 0.5, 1, 14, 1, 0, 0, 40, 1), 0.0, True),
]


@pytest.mark.parametrize("x,g,coll", K4)
def test_k4_hand(x, g, coll):
    out = kernels.eval_x(block(Kernel.LATERAL), row(*x))
    check(out, g, coll, 28.0 if coll else 0.0, True)
    if coll:
        assert out["p_serious"][0] == pytest.approx(front_front(28, 0), abs=1e-12)
        assert out["p_fatal"][0] == pytest.approx(front_front(28, 1), abs=1e-12)


#       s0 a_s t_clear - - x5 - a age t_ov          g                        coll   v_imp
TZ_C = 1.5 + (3 - math.sqrt(1.5)) / 5
K5 = [
    ((2, 2, 3, 0, 0, 10, 0, 5, 40, 2), -3.6, True, math.sqrt(8)),            # reaches s0 before override
    ((10, 2, 3, 0, 0, 1, 0, 5, 40, 1), 8.6, False, 0.0),
    ((3, 2, 1, 0, 0, 1, 0, 5, 40, 1.5), 3 * (TZ_C - 1), False, 0.0),         # pedestrian gone
    ((3, 2, 5, 0, 0, 1, 0, 5, 40, 1.5), -0.15, True, math.sqrt(1.5)),
    ((3, 2, 5, 0, 0, -1, 0, 5, 40, 1.5), 1.0, False, 0.0),
    ((3, 2, 5, 0, 0, 0.1, 0, 5, 40, 1.5), -0.1, True, math.sqrt(1.5)),
]


@pytest.mark.parametrize("x,g,coll,v", K5)
def test_k5_hand(x, g, coll, v):
    out = kernels.eval_x(block(Kernel.FALSE_START), row(*x))
    check(out, g, coll, v, True)
    if v * 3.6 >= 5:
        assert out["p_serious"][0] == pytest.approx(ped(v, 40, -6.190, 0.078, 0.038), abs=1e-12)


def test_injury_floor_cyclist_and_cap():
    p = block(Kernel.LATERAL, injury=Injury.CYC)
    for v0, v_other in ((0.5, 0.8), (0.7, 0.7), (10, 5)):     # 4.68, 5.04, 54 km/h
        out = kernels.eval_x(p, row(v0, 0.1, 1, 1, v_other, 5, 0, 0, 30, 3))
        k = (v0 + v_other) * 3.6
        assert out["coll"][0]
        assert out["p_serious"][0] == pytest.approx(logistic(-7.467 + 0.079 * k + 0.047 * 30) if k >= 5 else 0)
        assert out["p_fatal"][0] == pytest.approx(logistic(-10.674 + 0.100 * k + 0.053 * 30) if k >= 5 else 0)
    occ = block(Kernel.LATERAL)
    fast = kernels.eval_x(occ, np.vstack([row(v, 0.1, 1, 1, v, 5, 0, 0, 30, 3) for v in (36, 60)]))
    assert fast["p_serious"][0] == fast["p_serious"][1] == pytest.approx(front_front(72, 0))


def test_hb_event_sets_hb_in_every_row_and_nothing_else():
    p = block(Kernel.OBSTACLE, lo=np.where(np.arange(NVAR) == 2, 0.0, block(Kernel.OBSTACLE).lo))
    X = np.array([x for x, *_ in K3], float)
    plain, event = (kernels.eval_x(q, X) for q in (p, replace(p, hb_event=True)))
    assert not plain["hb"].all() and event["hb"].all()
    for key in ("g", "coll", "v_imp", "p_serious", "p_fatal"):
        assert np.array_equal(plain[key], event[key])


# ---- properties -----------------------------------------------------------------------------------------

def collision_event(p, x):
    """The physical collision on final variables x [n, NVAR], written from the motion and not from g."""
    x0, x1, x2, x3, x4, x5, x6, x7, _, x9 = x.T
    present = x5 > 0
    if p.kernel == Kernel.CROSSING:
        v0, s0, t_arr, v_act, W, y_open, t_sys, a, D = x0, x1, x2, x3, x4, x5, x6, x7, x9
        t_b = np.maximum(np.maximum(t_arr - y_open / v_act, 0), np.maximum((s0 - D) / v0, 0)) + t_sys
        reaches = v0 * t_b + v0**2 / (2 * a) >= s0              # distance at standstill
        # arrival time: still at v0, or the root of s0 = v0 t_b + v0 tau - a tau^2/2
        tau = (v0 - np.sqrt(np.maximum(v0**2 - 2 * a * (s0 - v0 * t_b), 0))) / a
        tz = np.where(v0 * t_b >= s0, s0 / v0, t_b + tau)
        v = np.where(v0 * t_b >= s0, v0, v0 - a * tau)
        t_leave = tz + (W + p.L_e) / np.maximum(v, 1) if p.L_e else tz
        return reaches & (tz <= t_arr + (W + p.L_p) / v_act) & (t_arr <= t_leave)     # both there at once
    if p.kernel == Kernel.REAR_END:
        v, h, a_e, T_b, a_f, t_r = x0, x1, x2, x3, x6, x9
        te = np.minimum(T_b, v / a_e)
        # the one time where the follower stops being faster than the ego vehicle
        t = np.where(a_f * (te - t_r) >= a_e * te, a_f * t_r / np.where(a_f == a_e, 1, a_f - a_e),
                     t_r + a_e * te / a_f)
        braking = np.minimum(t, te)
        ego = v * braking - 0.5 * a_e * braking**2 + (v - a_e * braking) * (t - braking)
        follower = v * t - 0.5 * a_f * np.maximum(t - t_r, 0)**2
        return present & (follower >= h * v + ego)
    if p.kernel == Kernel.OBSTACLE:
        u, d = x0 - x2, np.minimum(x1, np.minimum(x3, x9))
        return present & (u > 0) & (u * x6 + u**2 / (2 * x7) >= d)          # cannot stop within d
    if p.kernel == Kernel.LATERAL:
        return present & (0.5 + x2 * x9 + x2**2 / (2 * x3) >= x1)           # excursion reaches the margin
    s0, a_s, t_clear, a, t_ov = x0, x1, x2, x7, x9
    d1, v1 = a_s * t_ov**2 / 2, a_s * t_ov
    early = d1 >= s0                                             # at the pedestrian before the override acts
    reaches = early | (d1 + v1**2 / (2 * a) >= s0)
    tau = (v1 - np.sqrt(np.maximum(v1**2 - 2 * a * (s0 - d1), 0))) / a
    tz = np.where(early, np.sqrt(2 * s0 / a_s), t_ov + tau)
    return present & reaches & (tz <= t_clear)                  # pedestrian still there


@pytest.mark.parametrize("kernel,L_e,L_p", [(k, 0.0, 0.0) for k in ALL] + [(Kernel.CROSSING, 4.8, 4.5)])
def test_collision_event_and_harm_order_on_a_million(kernel, L_e, L_p):
    p = block(kernel, L_e=L_e, L_p=L_p)
    out = kernels.eval_u(p, *kernels.sample(p, 10**6, 11))
    # K1 has no presence score: the actor is always there
    assert np.array_equal(out["coll"], collision_event(p, out["x"]))
    assert 0 < out["coll"].sum() < 10**6
    if kernel == Kernel.CROSSING:       # follows from the formulas, hb does not look at coll
        assert out["hb"][out["coll"]].all() and out["hb"].sum() > out["coll"].sum()
    for key in ("g", "v_imp", "p_serious", "p_fatal"):
        assert np.isfinite(out[key]).all()
    assert np.all(out["p_fatal"] <= out["p_serious"])
    for key in ("v_imp", "p_serious", "p_fatal"):
        assert np.all(out[key][~out["coll"]] == 0)


@pytest.mark.parametrize("kernel", ALL)
def test_finite_at_clip_limits(kernel):
    p = block(kernel)
    X = np.array(list(itertools.product(*zip(p.lo, p.hi))))
    out = kernels.eval_x(p, X)
    for key in ("g", "v_imp", "p_serious", "p_fatal"):
        assert np.isfinite(out[key]).all()
    assert np.all(out["p_fatal"] <= out["p_serious"])
    b_s, b_f = kernels.injury_sup(p)
    assert np.all(out["p_serious"] <= b_s) and np.all(out["p_fatal"] <= b_f)


@pytest.mark.parametrize("kernel", ALL)
def test_g_continuous_along_the_line_variable(kernel):
    """The largest step of g shrinks by at least 2.5 for a ten times finer grid: 10 where g is Lipschitz,
    sqrt(10) at the square-root cusp where the vehicle just stops (K1, K5); a jump would keep its size.
    This holds for the largest step over all rows; a single row can miss it when max() cuts its cusp off
    below the coarse step. So each row is also checked by zooming into its largest step."""
    p = block(kernel)
    U, F, C = kernels.sample(p, 200, 3)

    def along(i, u):
        V = np.tile(U[i], (len(u), 1))
        V[:, 9] = u
        g = kernels.eval_u(p, V, np.tile(F[i], (len(u), 1)), np.tile(C[i], (len(u), 1)))["g"]
        steps = np.abs(np.diff(g))
        return steps.max(), u[steps.argmax():steps.argmax() + 2]

    coarse, fine = (np.array([along(i, np.linspace(-6, 6, n))[0] for i in range(len(U))]) for n in (2001, 20001))
    assert coarse.max() > 1e-3
    assert fine.max() <= 0.4 * coarse.max()
    for i in np.flatnonzero(coarse > 1e-9):
        step, ends = along(i, np.linspace(-6, 6, 2001))
        for _ in range(4):                      # the interval shrinks to 6e-11
            step, ends = along(i, np.linspace(*ends, 101))
        assert step <= 1e-3 * coarse[i], i


@pytest.mark.parametrize("kernel", ALL)
def test_transform_against_numpy(kernel):
    from scipy.special import ndtr
    p = block(kernel, line_table=student_table())
    U, F, C = kernels.sample(p, 3000, 7)
    z = U @ p.chol.T
    z[:, 9] = np.interp(U[:, 9], LINE_U, p.line_table)
    X = np.select([p.vtype == N_, p.vtype == L_, p.vtype == U_],
                  [p.p1 + p.p2 * z, p.p1 * np.exp(p.p2 * z), p.p1 + (p.p2 - p.p1) * ndtr(z)],
                  np.broadcast_to(p.p1, z.shape))
    for f in range(NFAC):
        X *= np.where(F[:, f:f + 1], p.mult[f], 1.0)
    X = np.clip(X, p.lo, p.hi)
    if kernel in (Kernel.CROSSING, Kernel.OBSTACLE, Kernel.LATERAL):
        X[:, 0] = np.minimum(X[:, 0], p.cap)
        for f in range(NFAC):
            X[:, 0] = np.where(C[:, f] & F[:, f], np.minimum(X[:, 0], p.cap_f[f]), X[:, 0])
    if p.beta:
        X[:, 9] = np.clip(X[:, 9] * (X[:, 0] / 10)**p.beta, p.lo[9], p.hi[9])
    out = kernels.eval_u(p, U, F, C)
    np.testing.assert_allclose(out["x"], X, rtol=1e-12, atol=1e-12)
    ref = kernels.eval_x(p, out["x"])
    for key, value in ref.items():
        assert np.array_equal(out[key], value)


@pytest.mark.parametrize("kernel", ALL)
def test_speed_policy_only_in_k1_k3_k4(kernel):
    p = block(kernel)
    low = replace(p, cap=2.0, cap_f=np.full(NFAC, 1.0), p_cap=np.ones(NFAC))
    U, F, C = kernels.sample(low, 2000, 1)
    x0 = kernels.eval_u(low, U, F, C)["x"][:, 0]
    free = kernels.eval_u(replace(p, cap=INF), U, F, np.zeros_like(C))["x"][:, 0]
    if kernel in (Kernel.REAR_END, Kernel.FALSE_START):
        assert np.array_equal(x0, free)
    else:
        assert np.array_equal(x0, np.where(C.any(axis=1), 1.0, 2.0))


def test_factor_network_and_recognition():
    p = block(Kernel.CROSSING)
    n = 400_000
    _, F, C = kernels.sample(p, n, 2)

    def near(hits, total, q):
        assert abs(hits / total - q) <= 5 * math.sqrt(q * (1 - q) / total) + 1e-15

    near(F[:, 0].sum(), n, 0.3)
    near(F[F[:, 0], 1].sum(), F[:, 0].sum(), 0.6)
    near(F[~F[:, 0], 1].sum(), (~F[:, 0]).sum(), 0.1)
    near(F[F[:, 2], 4].sum(), F[:, 2].sum(), 0.5)
    near(C[:, 0].sum(), F[:, 0].sum(), 0.8)
    assert not F[:, 6].any() and F[:, 7].all()
    assert not (C & ~F).any()


def test_normals_of_the_generator():
    from scipy.stats import kstest
    U = kernels.sample(block(Kernel.CROSSING), 200_000, 4)[0]
    for i in range(NVAR):
        assert kstest(U[:, i], "norm").pvalue > 1e-4
    assert np.abs(np.corrcoef(U.T) - np.eye(NVAR)).max() < 0.015


# ---- injury upper limit ---------------------------------------------------------------------------------

@pytest.mark.parametrize("kernel", ALL)
@pytest.mark.parametrize("injury", list(Injury))
def test_injury_sup_is_an_upper_limit(kernel, injury):
    p = block(kernel, injury=injury)
    b_s, b_f = kernels.injury_sup(p)
    out = kernels.eval_u(p, *kernels.sample(p, 100_000, 8))
    rng = np.random.default_rng(8)
    X = np.where(rng.random((100_000, NVAR)) < 0.5, p.lo, p.hi)
    corners = kernels.eval_x(p, X)
    for o in (out, corners):
        assert o["p_serious"].max() <= b_s <= 1 and o["p_fatal"].max() <= b_f <= 1


def test_injury_sup_values():
    p = block(Kernel.CROSSING)                                   # v0 <= 14 m/s, age <= 85
    top = math.hypot(14, 4)                                      # v_act <= 4
    assert kernels.injury_sup(p)[0] == pytest.approx(ped(top, 85, -6.190, 0.078, 0.038), rel=1e-9)
    k2 = block(Kernel.REAR_END, hi=np.where(np.arange(NVAR) == 3, 0.5, block(Kernel.REAR_END).hi))
    assert kernels.injury_sup(k2)[0] == pytest.approx(rear_front(4.5, 0), rel=1e-9)     # a_e T_b
    slow = block(Kernel.CROSSING, lo=np.full(NVAR, 0.1), hi=np.where(np.arange(NVAR) == 0, 1.0,
                                                                 np.where(np.arange(NVAR) == 3, 0.5, p.hi)))
    assert kernels.injury_sup(slow) == (0.0, 0.0)                # below 5 km/h
    r = kernels.run_mc(slow, 10_000, 1)
    assert r.k_serious == r.k_fatal == 0 and r.sum_serious == 0


# ---- Monte Carlo ----------------------------------------------------------------------------------------

def test_run_mc_independent_of_threads_and_fixed_by_seed():
    p = block(Kernel.CROSSING)
    n = 5 * 65536 + 123
    one = kernels.run_mc(p, n, 9, threads=1)
    assert one == kernels.run_mc(p, n, 9, threads=2) == kernels.run_mc(p, n, 9, threads=7)
    assert one.n == n
    assert one != kernels.run_mc(p, n, 10)
    empty = kernels.run_mc(p, 0, 9)
    assert empty.n == 0 and empty.sum_serious == 0
    a, b = kernels.run_mc(p, 65536, 9), kernels.run_mc(p, 131072, 9)
    assert b.sum_serious != 2 * a.sum_serious                    # blocks use different streams


@pytest.mark.parametrize("kernel", ALL)
def test_run_mc_agrees_with_sample_and_thinning(kernel):
    p = block(kernel)
    n = 2_000_000
    r = kernels.run_mc(p, n, 21)
    out = kernels.eval_u(p, *kernels.sample(p, n, 22))
    for total, key in ((r.n_hb, "hb"), (r.n_coll, "coll"), (r.sum_serious, "p_serious"), (r.sum_fatal, "p_fatal")):
        v = out[key].astype(float)
        assert abs(total / n - v.mean()) <= 4 * v.std() * math.sqrt(2 / n), key
    for k, b, s, s2 in ((r.k_serious, r.b_serious, r.sum_serious, r.sum_serious2),
                        (r.k_fatal, r.b_fatal, r.sum_fatal, r.sum_fatal2)):
        assert s2 <= s <= n
        q = k / n
        # b*k/n - sum/n has variance (b E p - E p^2)/n given the runs
        assert abs(b * q - s / n) <= 4 * math.sqrt((b * s - s2) / n / n)


# ---- line integral --------------------------------------------------------------------------------------

@pytest.mark.parametrize("kernel", ALL)
def test_line_integral_is_the_weighted_sum_of_eval_u(kernel):
    p = block(kernel, line_table=student_table())
    U, F, C = kernels.sample(p, 150, 13)
    grid = 101
    res = kernels.line_integral(p, U, F, C, grid=grid, umax=8.0)
    u = np.linspace(-8, 8, grid)
    w = np.exp(-u * u / 2)
    w[[0, -1]] /= 2
    w /= w.sum()
    V = np.repeat(U, grid, axis=0)
    V[:, 9] = np.tile(u, len(U))
    out = kernels.eval_u(p, V, np.repeat(F, grid, axis=0), np.repeat(C, grid, axis=0))
    for key in res:
        np.testing.assert_allclose(res[key], out[key].reshape(len(U), grid) @ w, atol=1e-12)
    one = kernels.line_integral(p, U, F, C, grid=grid, umax=8.0, threads=1)
    for key in res:
        assert np.array_equal(res[key], one[key])


@pytest.mark.parametrize("kernel", ALL)
def test_line_integral_against_monte_carlo(kernel):
    p = block(kernel)
    U, F, C = kernels.sample(p, 20, 17)
    res = kernels.line_integral(p, U, F, C, grid=20001)      # quadrature error <= 2e-4
    rng = np.random.default_rng(17)
    n = 200_000
    for i in range(len(U)):
        V = np.tile(U[i], (n, 1))
        V[:, 9] = rng.standard_normal(n)
        out = kernels.eval_u(p, V, np.tile(F[i], (n, 1)), np.tile(C[i], (n, 1)))
        for key, value in res.items():
            v = out[key].astype(float)
            q = value[i]
            # an event with probability q may be unseen in n draws: allow the binomial error of q as well
            se = max(v.std(), math.sqrt(q * (1 - q)) if key in ("hb", "coll") else 0) / math.sqrt(n)
            assert abs(v.mean() - q) <= 4 * se + 2e-4, (i, key)


@pytest.mark.parametrize("kernel", ALL)
def test_offset_zero_and_threads(kernel):
    p = block(kernel, line_table=student_table())
    U, F, C = kernels.sample(p, 200, 19)
    plain = kernels.line_integral(p, U, F, C, grid=101)
    zero = kernels.line_integral(p, U, F, C, grid=101, offset=np.zeros(200))
    offset = np.random.default_rng(19).random(200)
    one, two = (kernels.line_integral(p, U, F, C, grid=101, offset=offset, threads=t) for t in (1, 2))
    for key in plain:
        np.testing.assert_allclose(zero[key], plain[key], atol=1e-12)
        assert np.array_equal(one[key], two[key])
    assert not np.array_equal(one["coll"], plain["coll"])


@pytest.mark.parametrize("kernel", ALL)
def test_line_integral_mean_over_offsets_is_the_integral(kernel):
    p = block(kernel)
    U, F, C = kernels.sample(p, 20, 23)
    fine = kernels.line_integral(p, U, F, C, grid=10001)        # 100 times finer; error <= 4e-4
    m = 4000
    offset = np.random.default_rng(23).random(m)
    for i in range(len(U)):
        res = kernels.line_integral(p, np.tile(U[i], (m, 1)), np.tile(F[i], (m, 1)), np.tile(C[i], (m, 1)),
                                    grid=101, offset=offset)
        for key, value in res.items():
            assert abs(value.mean() - fine[key][i]) <= 4 * value.std() / math.sqrt(m) + 4e-4, (i, key)


def test_offset_removes_the_bias_of_a_fixed_jump():
    """One jump at the same place in every row: the plain rule keeps its error, random offsets average it out."""
    p = block(Kernel.LATERAL, p_on=np.zeros(NFAC), p_off=np.zeros(NFAC))
    base = np.array([14, 1.5, 0.5, 1, 14, 1, 0, 0, 40, 1.0])
    p = replace(p, vtype=np.where(np.arange(NVAR) == 9, L_, C_).astype(np.int32), p1=base,
                p2=np.where(np.arange(NVAR) == 9, 0.7, 0.0), lo=np.where(np.arange(NVAR) == 5, -5, 0.01),
                hi=np.full(NVAR, 100.0))
    n = 100_000
    U, F, C = np.zeros((n, NVAR)), np.zeros((n, NFAC), bool), np.zeros((n, NFAC), bool)
    jump = math.log((1.5 - 0.5 - 0.125) / 0.5 / 1.0) / 0.7       # y = m at this u9
    truth = 0.5 * math.erfc(jump / math.sqrt(2))                 # collision for t_c above it
    plain = kernels.line_integral(p, U[:1], F[:1], C[:1], grid=101)["coll"][0]
    shifted = kernels.line_integral(p, U, F, C, grid=101, offset=np.random.default_rng(1).random(n))["coll"]
    se = shifted.std() / math.sqrt(n)
    assert abs(plain - truth) > 20 * se
    assert abs(shifted.mean() - truth) <= 4 * se


# ---- random streams -------------------------------------------------------------------------------------

def test_streams_are_distinct():
    states = {kernels._stream_state(seed, block, is_sample)
              for seed in range(256) for block in range(256) for is_sample in (False, True)}
    assert len(states) == 2 * 65536             # none shared between seeds, blocks, run_mc and sample


def test_run_mc_blocks_of_different_seeds_differ():
    p = block(Kernel.CROSSING)
    size = 65536

    def block_sums(seed, b):
        lower, upper = (kernels.run_mc(p, k * size, seed) for k in (b, b + 1))
        return (upper.n_hb - lower.n_hb, upper.n_coll - lower.n_coll,
                upper.k_serious - lower.k_serious, upper.sum_serious - lower.sum_serious)

    assert block_sums(5, 3)[3] != pytest.approx(block_sums(3, 5)[3], rel=1e-9)
    diagonal = [block_sums(s, s)[3] for s in (1, 2, 3, 7)]
    assert np.diff(np.sort(diagonal)).min() > 1e-6


# ---- input checks ---------------------------------------------------------------------------------------

def bad(p, name, index, value):
    a = np.array(getattr(p, name), copy=True)
    a[index] = value
    return replace(p, **{name: a})


def test_validation():
    p = block(Kernel.CROSSING)
    broken = [
        bad(p, "lo", 0, 0.0), bad(p, "lo", 7, -1.0), bad(p, "lo", 9, 0.0), bad(p, "hi", 8, 1.0),
        bad(p, "parent", 1, 1), bad(p, "parent", 0, -2), bad(p, "chol", (2, 3), 0.1), bad(p, "chol", (9, 0), 0.1),
        bad(p, "chol", (9, 9), 0.5), bad(p, "p_on", 0, 1.2), bad(p, "vtype", 0, 4), bad(p, "p1", 0, math.nan),
        bad(p, "cap_f", 0, 0.0), replace(p, cap=0.0), replace(p, p1=p.p1[:5]), replace(p, L_e=-1.0),
        replace(p, line_table=LINE_U[:10]), replace(p, line_table=-LINE_U), replace(p, L_p=-1.0),
        bad(block(Kernel.REAR_END), "lo", 2, 3.9),
    ]
    for kernel in ALL[1:]:
        q = block(kernel)
        broken.append(bad(bad(q, "lo", 5, 0.0), "hi", 5, 0.0))
    for q in broken:
        with pytest.raises(ValueError):
            kernels.run_mc(q, 10, 1)
    U, F, C = kernels.sample(p, 5, 1)
    for args in ((U[:, :9], F, C), (U, F[:4], C), (U * math.nan, F, C)):
        with pytest.raises(ValueError):
            kernels.eval_u(p, *args)
    with pytest.raises(ValueError):
        kernels.eval_x(p, np.full((1, NVAR), math.nan))
    with pytest.raises(ValueError):
        kernels.run_mc(p, 10, -1)
    for kwargs in ({"grid": 1}, {"offset": np.zeros(4)}, {"offset": np.full(5, 1.0)}, {"offset": np.full(5, -0.1)}):
        with pytest.raises(ValueError):
            kernels.line_integral(p, U, F, C, **kwargs)
    kernels.run_mc(bad(block(Kernel.OBSTACLE), "lo", 2, 0.0), 10, 1)      # a stationary lead is allowed


# ---- build, sanitizers, speed ---------------------------------------------------------------------------

def test_sanitizer_clean(tmp_path):
    """All entry points under AddressSanitizer and UndefinedBehaviorSanitizer, in a separate process."""
    asan = subprocess.run(["gcc", "-print-file-name=libasan.so"], capture_output=True, text=True).stdout.strip()
    code = textwrap.dedent(f"""
        import pathlib
        from rx1 import kernels
        from test_kernels import ALL, block, student_table
        kernels._SO = pathlib.Path({str(tmp_path / 'san.so')!r})
        kernels._CFLAGS += ["-Wno-error=maybe-uninitialized", "-g", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]
        for k in ALL:
            p = block(k, line_table=student_table())
            U, F, C = kernels.sample(p, 70000, 1)
            kernels.eval_x(p, kernels.eval_u(p, U, F, C)["x"])
            kernels.line_integral(p, U[:200], F[:200], C[:200], grid=51, threads=3)
            kernels.line_integral(p, U[:200], F[:200], C[:200], grid=51, threads=3, offset=U[:200, 0] % 1)
            kernels.run_mc(p, 200000, 1, threads=3)
            kernels.injury_sup(p)
        print("clean")
    """)
    here = os.path.dirname(os.path.abspath(__file__))
    env = dict(os.environ, LD_PRELOAD=asan, ASAN_OPTIONS="detect_leaks=0",
               PYTHONPATH=os.pathsep.join([os.path.dirname(here), here]))
    done = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
    assert done.returncode == 0 and done.stdout.strip() == "clean", done.stderr[-4000:]


def test_speed_k1(request):
    """Target 2e6 runs/s per core (CPU time of one thread), checked with --heavy on a free machine. The fast run
    only guards against a build without optimisation, because other machines are slower."""
    p = block(Kernel.CROSSING)
    kernels.run_mc(p, 1000, 0)

    def rate():
        t = time.process_time()
        kernels.run_mc(p, 10**6, 1, threads=1)
        return 10**6 / (time.process_time() - t)

    best = max(rate() for _ in range(5))
    print(f"\nK1 {best:.3g} runs/s per core")
    assert best >= (2e6 if request.config.getoption("--heavy") else 3e5)
