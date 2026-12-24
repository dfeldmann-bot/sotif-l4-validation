"""Tests of the NumPy reference kernels (SPEC 5): time-stepping integration, hand calculations, invariants."""
import numpy as np
import pytest

from rx1.contracts import LINE_U, NFAC, NVAR, Injury, Kernel, LSParams, VType
from rx1.kernels_ref import eval_u, eval_x, factor_states, injury_probability, recognition_states

DT = 1e-4          # integration step, s
N_SIM = 1000       # random cases per integrated kernel
N_SIGN = 100_000


def params(kernel, injury=Injury.PED, **kw):
    """LSParams with neutral defaults: all variables constant 1, no factors, no caps."""
    base = dict(
        ls="LS-00", kernel=kernel, harm_group="pedestrian", injury=injury,
        vtype=np.zeros(NVAR, np.int32), p1=np.ones(NVAR), p2=np.zeros(NVAR),
        lo=np.full(NVAR, -1e9), hi=np.full(NVAR, 1e9), chol=np.eye(NVAR),
        p_on=np.zeros(NFAC), p_off=np.zeros(NFAC), parent=np.full(NFAC, -1, np.int32),
        mult=np.ones((NFAC, NVAR)), cap=1e9, cap_f=np.full(NFAC, 1e9), p_cap=np.zeros(NFAC))
    base.update(kw)
    return LSParams(**base)


def row(*values):
    return np.array([values], float)


def uniform_cases(seed, n, *ranges):
    """[n, NVAR] with column i uniform on ranges[i]."""
    rng = np.random.default_rng(seed)
    return np.stack([rng.uniform(lo, hi, n) for lo, hi in ranges], axis=1)


# Plausible ranges per kernel, variables 0..9.
RANGES = {
    Kernel.CROSSING: [(3, 14), (8, 60), (0, 6), (0.8, 5), (2, 4), (0.5, 12), (0.2, 1.2), (3, 9), (5, 90), (5, 60)],
    Kernel.REAR_END: [(3, 14), (0.3, 2.5), (4, 9), (0.2, 3), (1, 1), (-0.2, 1), (3, 9), (5, 90), (5, 90), (0.3, 2.5)],
    Kernel.OBSTACLE: [(2, 14), (5, 80), (0, 6), (10, 80), (1, 1), (-0.2, 1), (0.2, 1.5), (3, 9), (5, 90), (3, 80)],
    Kernel.LATERAL: [(3, 14), (0.3, 2), (0.1, 1.5), (0.5, 4), (3, 14), (-0.5, 1), (1, 1), (1, 1), (5, 90), (0.2, 2)],
    Kernel.FALSE_START: [(0.3, 8), (0.5, 3), (0.5, 6), (1, 1), (1, 1), (-0.2, 1), (1, 1), (3, 9), (5, 90), (0.2, 3)],
}


def cases(kernel, seed, n):
    return uniform_cases(seed, n, *RANGES[kernel])


# ---- 1. direct numerical integration of the motion --------------------------------------------------------

def step_ego(s, v, t, t_brake, a):
    """One step of constant speed, then braking at a from time t_brake to standstill."""
    frac = np.clip(t + DT - t_brake, 0.0, DT)
    v_new = np.maximum(v - a * frac, 0.0)
    return s + v * (DT - frac) + (v + v_new) / 2 * frac, v_new


def crossing_time(s_old, s_new, v_old, v_new, target, t):
    """Time and speed at which the position passes `target` inside the step (linear interpolation)."""
    w = np.clip((target - s_old) / np.maximum(s_new - s_old, 1e-300), 0.0, 1.0)
    return t + w * DT, v_old + w * (v_new - v_old)


def simulate_k1(p, x):
    """Time-stepped K1: RX-1 brakes t_sys after the partner is visible and the zone is within D.

    The partner's front enters the path of RX-1 at t_arr; he (length L_p) has left it when his rear is past
    the width W. With L_e = 0 only the front of RX-1 counts: it is in the partner's path at the instant tz.
    With L_e > 0 RX-1 does not stop in the zone (R-04): from tz it keeps max(vz, 1) until its rear has
    cleared W; contact and "in the path" are then collected step by step.
    """
    v0, s0, t_arr, v_act, w, y_open, t_sys, a, _, d = x.T
    n = len(x)
    s, v, t = np.zeros(n), v0.copy(), 0.0
    t_b = np.full(n, np.inf)
    tz, vz, t_l = np.full(n, np.nan), np.zeros(n), np.full(n, np.nan)
    contact, in_window = np.zeros(n, bool), np.zeros(n, bool)
    end = s0 + w + p.L_e                               # front position at which the rear has cleared
    while True:
        y = v_act * (t - t_arr)                        # partner front relative to the near edge of the path
        visible = y + v_act * DT >= -y_open
        near = s0 - (s + v * DT) <= d
        new = np.isinf(t_b) & visible & near
        if new.any():
            f_vis = np.clip(-(y + y_open) / (v_act * DT), 0.0, 1.0)
            f_near = np.clip((s0 - d - s) / (v * DT + 1e-300), 0.0, 1.0)
            t_b[new] = (t + np.maximum(f_vis, f_near) * DT + t_sys)[new]
        s_new, v_new = step_ego(s, v, t, t_b, a)
        inside = ~np.isnan(tz)
        if p.L_e > 0:
            s_new = np.where(inside, s + v * DT, s_new)
            v_new = np.where(inside, v, v_new)
        passed = ~inside & (s_new >= s0)
        if passed.any():
            tc, vc = crossing_time(s, s_new, v, v_new, s0, t)
            tz[passed], vz[passed] = tc[passed], vc[passed]
            if p.L_e > 0:
                v_new = np.where(passed, np.maximum(vc, 1.0), v_new)
                s_new = np.where(passed, s0 + v_new * (t + DT - tc), s_new)
        if p.L_e > 0:
            ego_in = (s_new >= s0) & (s_new <= end)
            y_new = v_act * (t + DT - t_arr)
            contact |= ego_in & (y_new >= 0) & (y_new - p.L_p <= w)
            in_window |= ego_in & (t + DT > t_arr - 2.0) & (y_new - p.L_p <= w)
            left = np.isnan(t_l) & (s_new >= end)
            t_l[left] = (t + (end - s) / np.maximum(s_new - s, 1e-300) * DT)[left]
        s, v, t = s_new, v_new, t + DT
        done = ~np.isnan(t_l) if p.L_e > 0 else ~np.isnan(tz)
        if np.all(done | (v == 0)):
            break
    reached = ~np.isnan(tz)
    tz[~reached] = (t_b + v0 / a)[~reached]            # standstill time, used only in the time term
    if p.L_e == 0:
        t_l = tz.copy()
        y_tz = v_act * (tz - t_arr)
        contact = reached & (y_tz >= 0) & (y_tz - p.L_p <= w)
        in_window = reached & (tz > t_arr - 2.0) & (y_tz - p.L_p <= w)
    if p.L_e > 0:                                      # as tz, only used in the time term
        t_l[~reached] = (tz + w + p.L_e)[~reached]
    stop_gap = s0 - v0 * t_b - v0**2 / (2 * a)
    stop_gap[~reached] = (s0 - s)[~reached]            # integrated stop position
    return {"tz": tz, "vz": vz, "t_l": t_l, "stop_gap": stop_gap, "contact": contact, "hb": in_window}


def assert_matches(out, g_sim, contact, v_sim):
    g = out["g"]
    assert np.max(np.abs(g - g_sim)) < 0.01
    clear = np.abs(g) >= 0.02
    assert np.array_equal(out["coll"][clear], contact[clear])
    both = out["coll"] & contact & clear
    assert both.sum() > 30, "too few collisions to test the impact speed"
    assert np.max(np.abs(out["v_imp"][both] - v_sim[both])) < 0.03


@pytest.mark.parametrize("l_e,l_p", [(0.0, 0.0), (4.8, 4.5)])
def test_k1_against_integration(l_e, l_p):
    p = params(Kernel.CROSSING, L_e=l_e, L_p=l_p)
    x = cases(Kernel.CROSSING, 11, N_SIM)
    sim = simulate_k1(p, x)
    v0, _, t_arr, v_act, w = x.T[:5]
    t_out = t_arr + (w + l_p) / v_act
    g_sim = np.maximum(sim["stop_gap"], v0 * np.maximum(t_arr - sim["t_l"], sim["tz"] - t_out))
    out = eval_x(p, x)
    assert_matches(out, g_sim, sim["contact"], np.sqrt(sim["vz"]**2 + v_act**2))
    # hb from the motion; cases within a few steps of a boundary of the definition are left out
    clear = ((np.abs(sim["stop_gap"]) >= 0.02) & (np.abs(sim["t_l"] - (t_arr - 2.0)) > 0.002)
             & (np.abs(sim["tz"] - t_out) > 0.002))
    assert np.array_equal(out["hb"][clear], sim["hb"][clear])
    assert sim["hb"].sum() > 100 and (~sim["hb"]).sum() > 100 and (sim["hb"] & ~sim["contact"]).sum() > 30


def test_k2_against_integration():
    p = params(Kernel.REAR_END, Injury.OCC_REAR_FRONT)
    x = cases(Kernel.REAR_END, 12, N_SIM)
    v, h, a_e, t_brake, _, x5, a_f, _, _, t_r = x.T
    x_e, v_e, x_f, v_f = np.zeros(len(x)), v.copy(), np.zeros(len(x)), v.copy()
    gap = h * v
    low, v_hit, t = gap.copy(), np.full(len(x), np.nan), 0.0
    while t < 16.0:
        frac_e = np.clip(t_brake - t, 0.0, DT)
        ve_new = np.maximum(v_e - a_e * frac_e, 0.0)
        x_e = x_e + (v_e + ve_new) / 2 * frac_e + ve_new * (DT - frac_e)
        xf_new, vf_new = step_ego(x_f, v_f, t, t_r, a_f)
        gap_new = h * v + x_e - xf_new
        hit = np.isnan(v_hit) & (gap_new <= 0)
        if hit.any():
            w = gap / np.maximum(gap - gap_new, 1e-300)
            v_hit[hit] = ((v_f - v_e) + w * ((vf_new - ve_new) - (v_f - v_e)))[hit]
        v_e, x_f, v_f, gap, t = ve_new, xf_new, vf_new, gap_new, t + DT
        low = np.minimum(low, gap)
    assert np.all(v_f == 0)
    g_sim = np.maximum(low, -x5)
    assert_matches(eval_x(p, x), g_sim, g_sim <= 0, np.nan_to_num(v_hit))


def test_k3_against_integration():
    p = params(Kernel.OBSTACLE, Injury.OCC_REAR_FRONT)
    x = cases(Kernel.OBSTACLE, 13, N_SIM)
    slow = (x[:, 0] > x[:, 2]) & (x[:, 0] - x[:, 2] < 1.0)
    x[slow, 2] = x[slow, 0] - 1.0                      # closing speed >= 1 m/s keeps the integration short
    v0, s0, v_lead, d_sight, _, x5, t_sys, a, _, d = x.T
    sight = np.minimum(d, d_sight)
    gap, v, t = s0.copy(), v0.copy(), 0.0
    t_b = np.where(gap <= sight, t_sys, np.inf)
    low, v_hit = gap.copy(), np.full(len(x), np.nan)
    while True:
        travelled, v_new = step_ego(0.0, v, t, t_b, a)
        gap_new = gap - travelled + v_lead * DT
        new = np.isinf(t_b) & (gap_new <= sight)
        if new.any():
            t_b[new] = (t + (gap - sight) / np.maximum(gap - gap_new, 1e-300) * DT + t_sys)[new]
        hit = np.isnan(v_hit) & (gap_new <= 0)
        if hit.any():
            w = gap / np.maximum(gap - gap_new, 1e-300)
            v_hit[hit] = (v + w * (v_new - v) - v_lead)[hit]
        gap, v, t = gap_new, v_new, t + DT
        low = np.minimum(low, gap)
        closing = (v > v_lead) & (~np.isinf(t_b) | (v0 > v_lead))
        if not closing.any():
            break
    g_sim = np.maximum(low, -x5)
    out = eval_x(p, x)
    opening = v0 <= v_lead
    assert opening.sum() > 30
    # SPEC: for u <= 0 the margin is min(s0, D') and not the integrated minimum gap; only the decision is compared
    assert not out["coll"][opening].any() and np.all(low[opening] > 0)
    part = {k: v_[~opening] for k, v_ in out.items()}
    assert_matches(part, g_sim[~opening], g_sim[~opening] <= 0, np.nan_to_num(v_hit)[~opening])


def test_k5_against_integration():
    p = params(Kernel.FALSE_START, Injury.PED)
    x = cases(Kernel.FALSE_START, 15, N_SIM)
    s0, a_s, t_clear, _, _, x5, _, a, _, t_ov = x.T
    n = len(x)
    s, v, t = np.zeros(n), np.zeros(n), 0.0
    tz, vz = np.full(n, np.nan), np.zeros(n)
    while True:
        acc = np.clip(t_ov - t, 0.0, DT)               # accelerating part of the step
        v_mid = v + a_s * acc
        v_new = np.maximum(v_mid - a * (DT - acc), 0.0)
        s_new = s + (v + v_mid) / 2 * acc + (v_mid + v_new) / 2 * (DT - acc)
        passed = np.isnan(tz) & (s_new >= s0)
        if passed.any():
            tc, vc = crossing_time(s, s_new, v, v_new, s0, t)
            tz[passed], vz[passed] = tc[passed], vc[passed]
        s, v, t = s_new, v_new, t + DT
        if np.all((t > t_ov) & (~np.isnan(tz) | (v == 0))):
            break
    v1 = a_s * t_ov
    stopped = np.isnan(tz)
    tz[stopped] = (t_ov + v1 / a)[stopped]
    stop_gap = s0 - a_s * t_ov**2 / 2 - v1**2 / (2 * a)
    stop_gap[stopped] = (s0 - s)[stopped]
    g_sim = np.maximum(np.maximum(stop_gap, v1 * (tz - t_clear)), -x5)
    contact = (stop_gap <= 0) & (tz <= t_clear) & (x5 > 0)
    assert_matches(eval_x(p, x), g_sim, contact, vz)


# ---- 2./3. K4 arithmetic and hand calculations ------------------------------------------------------------

def check(p, x, **expected):
    out = eval_x(p, x)
    for key, value in expected.items():
        assert out[key][0] == pytest.approx(value, abs=1e-9), key


def test_k4_arithmetic():
    x = cases(Kernel.LATERAL, 14, N_SIM)
    out = eval_x(params(Kernel.LATERAL, Injury.OCC_FRONT_FRONT), x)
    for i, (v0, m, v_lat, a_lat, v_other, x5, _, _, _, t_c) in enumerate(x):
        g = max(m - (0.5 + v_lat * t_c + v_lat * v_lat / (2 * a_lat)), -x5)
        assert out["g"][i] == pytest.approx(g, abs=1e-12)
        assert out["coll"][i] == (g <= 0) and out["hb"][i]
        assert out["v_imp"][i] == pytest.approx(v0 + v_other if g <= 0 else 0.0, abs=1e-12)


def k1(v0, s0, t_arr, v_act, w, y_open, t_sys, a, d):
    return row(v0, s0, t_arr, v_act, w, y_open, t_sys, a, 40, d)


def test_k1_hand():
    p = params(Kernel.CROSSING)
    # stops short: t_vis=0, (s0-D)/v0=0, t_b=0.5; stop gap = 30-10*0.5-100/10 = 15; vz=0, tz=0.5+2=2.5,
    # t_out=2+3/1=5, time term 10*max(2-2.5, 2.5-5) = -5; g = 15
    check(p, k1(10, 30, 2, 1, 3, 100, 0.5, 5, 50), g=15, coll=False, hb=False, v_imp=0)
    # never brakes: D=2, (20-2)/10=1.8, t_b=2.8 >= t_e=2: vz=10, tz=2; t_out=3+... time term
    # stop gap 20-28-10=-18; t_arr=1.5, t_out=4.5: 10*max(-0.5,-2.5) = -5; g=-5
    check(p, k1(10, 20, 1.5, 1, 3, 100, 1.0, 5, 2), g=-5, coll=True, hb=True, v_imp=np.sqrt(101))
    # brakes too late: t_b=1, r=100-10*(20-10)=0 with s0=20 -> use s0=18: r=100-10*8=20, vz=sqrt(20),
    # tz=1+(10-sqrt20)/5; stop gap 18-10-10=-2; t_arr=1, t_out=4: 10*max(1-tz, tz-4) = 10*(1-tz) < -2, g=-2
    check(p, k1(10, 18, 1, 1, 3, 100, 1.0, 5, 50), g=-2, coll=True, hb=True, v_imp=np.sqrt(21))
    # occlusion: t_vis = 2-1/1 = 1, t_b=1.5, stop gap 20-15-10=-5, r=100-10*5=50, vz=sqrt50,
    # tz = 1.5+(10-sqrt50)/5 = 2.0858; t_arr=2, t_out=5: 10*max(-0.0858, -2.91) = -0.8579
    tz = 1.5 + (10 - np.sqrt(50)) / 5
    check(p, k1(10, 20, 2, 1, 3, 1, 0.5, 5, 50), g=10 * (2 - tz), coll=True, hb=True, v_imp=np.sqrt(51))
    # passes before the pedestrian arrives: same braking, t_arr=8, y_open=100 -> t_vis=0, t_b=0.5,
    # D=50, s0=14: stop gap 14-5-10=-1, r=100-10*9=10, tz=0.5+(10-sqrt10)/5; g = 10*(8-tz) > 0; hb false
    tz = 0.5 + (10 - np.sqrt(10)) / 5
    check(p, k1(10, 14, 8, 1, 3, 100, 0.5, 5, 50), g=10 * (8 - tz), coll=False, hb=False)
    # near miss that counts as HB: never brakes, front passes 1 s before he arrives (t_b=3 >= t_e=2), vz=10, t_arr=3: tz=2 in (1, 6]; g=+10
    check(p, k1(10, 20, 3, 1, 3, 100, 3.0, 5, 50), g=10, coll=False, hb=True)


def test_k1_partner_length_hand():
    # never brakes (t_b=2 >= t_e=1.5): vz=10, tz=1.5, t_l = 1.5+(3.2+4.8)/10 = 2.3; t_arr=1.
    # L_p=4.5: t_out = 1+7.7/8 = 1.9625, g = max(-15, 10*max(-1.3, -0.4625)) = -4.625
    # L_p=0:   t_out = 1.4,              g = max(-15, 10*max(-1.3, 0.1)) = 1; still hb? tz=1.5 > t_out: no
    x = k1(10, 15, 1, 8, 3.2, 100, 1.0, 5, 5)
    check(params(Kernel.CROSSING, L_e=4.8, L_p=4.5), x, g=-4.625, coll=True, hb=True, v_imp=np.sqrt(164))
    check(params(Kernel.CROSSING, L_e=4.8), x, g=1.0, coll=False, hb=False)


def test_k1_side_impact_hand():
    p = params(Kernel.CROSSING, Injury.OCC_FRONT_FRONT, L_e=4.8)
    # never brakes: vz=10, tz=1, t_l = 1+(3.2+4.8)/10 = 1.8; t_arr=1.6, t_out=1.6+3.2/8=2.0:
    # g = max(10-20-10, 10*max(1.6-1.8, 1-2.0)) = -2; closing speed sqrt(10^2+8^2)
    check(p, k1(10, 10, 1.6, 8, 3.2, 100, 1.0, 5, 50), g=-2, coll=True, v_imp=np.sqrt(164))


def k2(v, h, a_e, t_brake, x5, a_f, t_r):
    return row(v, h, a_e, t_brake, 1, x5, a_f, 40, 40, t_r)


def test_k2_hand():
    p = params(Kernel.REAR_END, Injury.OCC_REAR_FRONT)
    # no contact: v=10, h=2 (gap 20), both brake 5; ego stops after 10 m at t=2, follower after 10+10=20 m
    # -> final gap 20+10-20 = 10
    check(p, k2(10, 2, 5, 9, 1, 5, 1), g=10, coll=False, hb=True, v_imp=0)
    # contact while both brake: gap 5, same motion; at t=1 gap=5+7.5-10=2.5, rate -5, both brake alike
    # (second derivative 0), zero at t=1.5 with closing speed 5
    check(p, k2(10, 0.5, 5, 9, 10, 5, 1), g=-5, coll=True, v_imp=5)
    # contact before the follower reacts: gap 2, t_r=3: gap = 2-2.5 t^2, zero at t=sqrt(0.8), speed 5t.
    # min: at t=3 x_e=10, x_f=30, gap -18; then follower 10 m more, x_f=40, gap -28; g = max(-28,-1) = -1
    check(p, k2(10, 0.2, 5, 9, 1, 5, 3), g=-1, coll=True, v_imp=5 * np.sqrt(0.8))
    # ego only brakes 1 s to 5 m/s, follower reacts at 1 s with 5 m/s^2: gap(1)=10-2.5=7.5, rate -5,
    # follower decelerates, ego constant: second derivative +5, vertex after 1 s: 7.5-25/10 = 5
    check(p, k2(10, 1, 5, 1, 1, 5, 1), g=5, coll=False)
    # no follower: x5=-0.5 -> g=+0.5 although the gap would close
    check(p, k2(10, 0.5, 5, 9, -0.5, 5, 1), g=0.5, coll=False, v_imp=0)


def k3(v0, s0, v_lead, d_sight, x5, t_sys, a, d):
    return row(v0, s0, v_lead, d_sight, 1, x5, t_sys, a, 40, d)


def test_k3_hand():
    p = params(Kernel.OBSTACLE, Injury.OCC_REAR_FRONT)
    # u=10, D'=50, rem=30-5=25, 25-100/10 = 15; no hb (g>1, 100 < 250)
    check(p, k3(10, 30, 0, 80, 1, 0.5, 5, 50), g=15, coll=False, hb=False, v_imp=0)
    # rem = 12-5 = 7, g=7-10=-3, v_imp = sqrt(100-70)
    check(p, k3(10, 12, 0, 80, 10, 0.5, 5, 50), g=-3, coll=True, hb=True, v_imp=np.sqrt(30))
    # sight 4 m: rem = 4-5 = -1, g=-11 -> max(-11, -1) = -1, full speed u
    check(p, k3(10, 40, 0, 4, 1, 0.5, 5, 50), g=-1, coll=True, hb=True, v_imp=10)
    # slower lead, u=10-4=6, D=20 limits: rem=20-3=17, g=17-36/12=14
    check(p, k3(10, 40, 4, 80, 1, 0.5, 6, 20), g=14, coll=False, hb=False)
    # hb by required deceleration: u=10, rem=14-5=9 (100 > 90), g=9-100/16=2.75
    check(p, k3(10, 14, 0, 80, 1, 0.5, 8, 50), g=2.75, coll=False, hb=True)
    # opening gap: u=-1, g=min(s0, D, D_sight)=25
    check(p, k3(3, 30, 4, 80, 1, 0.5, 5, 25), g=25, coll=False, hb=False, v_imp=0)
    # opening gap with x5=-30: g = max(25, 30)
    check(p, k3(3, 30, 4, 80, -30, 0.5, 5, 25), g=30, coll=False)
    # LS-10 mode: every row is an HB event, closing or not, partner or not; v_lead = 0
    event = params(Kernel.OBSTACLE, Injury.OCC_REAR_FRONT, hb_event=True)
    check(event, k3(10, 30, 0, 80, 1, 0.5, 5, 50), g=15, coll=False, hb=True)
    check(event, k3(3, 30, 4, 80, -1, 0.5, 5, 25), g=25, coll=False, hb=True)
    # nobody there: x5=-0.2
    check(p, k3(10, 12, 0, 80, -0.2, 0.5, 5, 50), g=0.2, coll=False, hb=False, v_imp=0)


def k4(v0, m, v_lat, a_lat, v_other, x5, t_c):
    return row(v0, m, v_lat, a_lat, v_other, x5, 1, 1, 40, t_c)


def test_k4_hand():
    p = params(Kernel.LATERAL, Injury.OCC_FRONT_FRONT)
    check(p, k4(10, 1.5, 0.5, 1, 8, 1, 1.0), g=0.375, coll=False, v_imp=0)      # y = 0.5+0.5+0.125
    check(p, k4(10, 1.5, 1.0, 1, 8, 1, 1.0), g=-0.5, coll=True, v_imp=18)       # y = 2.0
    check(p, k4(10, 0.8, 1.0, 2, 8, 0.1, 0.5), g=-0.1, coll=True, v_imp=18)     # y = 1.25, g = max(-0.45,-0.1)
    check(p, k4(10, 1.0, 1.0, 1, 8, -0.4, 1.0), g=0.4, coll=False, v_imp=0)     # nobody oncoming
    check(p, k4(5, 2.0, 1.0, 1, 4, 1, 1.0), g=0.0, coll=True, v_imp=9)          # y = 2.0 = m: touching


def k5(s0, a_s, t_clear, x5, a, t_ov):
    return row(s0, a_s, t_clear, 1, 1, x5, 1, a, 40, t_ov)


def test_k5_hand():
    p = params(Kernel.FALSE_START)
    # d1=1, v1=2; stop gap 5-1-4/10 = 3.6, second term 2*(1.4-3) < 0: g=3.6
    check(p, k5(5, 2, 3, 1, 5, 1), g=3.6, coll=False, hb=True, v_imp=0)
    # reached while accelerating: d1=4>=1, v1=4, tz=1, vz=2; stop gap 1-4-1.6=-4.6; 4*(1-3)=-8; g=max(..,-1)=-1
    check(p, k5(1, 2, 3, 1, 5, 2), g=-1, coll=True, v_imp=2)
    # reached while braking: d1=1, v1=2, s0=1.2: r=4-10*0.2=2, vz=sqrt2, tz=1+(2-sqrt2)/5; stop gap -0.2
    tz = 1 + (2 - np.sqrt(2)) / 5
    check(p, k5(1.2, 2, 3, 1, 5, 1), g=-0.2, coll=True, v_imp=np.sqrt(2))
    # same motion, path clear at 0.5 s: g = 2*(tz-0.5) > 0
    check(p, k5(1.2, 2, 0.5, 1, 5, 1), g=2 * (tz - 0.5), coll=False, v_imp=0)
    # nobody there
    check(p, k5(1, 2, 3, -0.1, 5, 2), g=0.1, coll=False, v_imp=0)


# ---- eval_u order of operations, hb edge ------------------------------------------------------------------

def test_eval_u_order():
    vtype = np.array([VType.LOGNORMAL, VType.NORMAL, VType.UNIFORM] + [VType.CONST] * 6 + [VType.LOGNORMAL])
    p1, p2 = np.ones(NVAR), np.zeros(NVAR)
    p1[0], p2[0] = 10.0, 0.5
    p1[1], p2[1] = 20.0, 2.0
    p1[2], p2[2] = 1.0, 3.0
    p1[9], p2[9] = 30.0, 0.4
    chol = np.eye(NVAR)
    chol[1, :2] = 0.6, 0.8
    mult = np.ones((NFAC, NVAR))
    mult[2, 0], mult[2, 1], mult[2, 9] = 1.5, 10.0, 0.5
    cap_f = np.full(NFAC, 1e9)
    cap_f[2] = 7.0
    hi = np.full(NVAR, 1e9)
    hi[1] = 150.0
    p = params(Kernel.CROSSING, vtype=vtype, p1=p1, p2=p2, chol=chol, mult=mult, cap=9.0, cap_f=cap_f, hi=hi,
               beta=1.0, line_table=2 * LINE_U)
    u = np.zeros((2, NVAR))
    u[:, 0], u[:, 1], u[:, 9] = 1.0, -1.0, 0.5
    F = np.zeros((2, NFAC), bool)
    F[1, 2] = True
    x = eval_u(p, u, F, F)["x"]
    d_raw = 30 * np.exp(0.4 * 1.0)                                   # line table maps u=0.5 to z=1
    z1 = 0.6 * 1 - 0.8
    assert x[0, 1] == pytest.approx(20 + 2 * z1) and x[1, 1] == 150.0   # multiplier, then clip
    assert x[0, 2] == pytest.approx(2.0)                                # uniform at z = 0
    assert x[0, 0] == 9.0 and x[1, 0] == 7.0                            # cap, then recognised cap
    assert x[0, 9] == pytest.approx(d_raw * 0.9) and x[1, 9] == pytest.approx(d_raw * 0.5 * 0.7)
    off = eval_u(params(Kernel.FALSE_START, vtype=vtype, p1=p1, p2=p2, cap=2.0, beta=1.0), u, F, F)["x"]
    assert off[0, 0] == pytest.approx(10 * np.exp(0.5)) and off[0, 9] == pytest.approx(30 * np.exp(0.2))


# ---- 4. sign rule and physical meaning of a collision -----------------------------------------------------

def reach_time(s0, v0, t_b, a):
    """Time at which an ego braking from t_b reaches s0 (inf if it stops first): smaller root of the quadratic."""
    left = s0 - v0 * t_b
    disc = v0**2 - 2 * a * np.maximum(left, 0)
    braked = t_b + (v0 - np.sqrt(np.maximum(disc, 0))) / a
    return np.where(left <= 0, s0 / v0, np.where(disc >= 0, braked, np.inf))


def sign_check(p, x, contact):
    out = eval_x(p, x)
    assert np.array_equal(out["coll"], out["g"] <= 0)
    assert np.array_equal(out["coll"], contact)
    assert contact.sum() > 1000 and (~contact).sum() > 1000
    for key in ("v_imp", "p_serious", "p_fatal"):
        assert np.all(out[key][~out["coll"]] == 0) and np.all(np.isfinite(out[key]))


@pytest.mark.parametrize("l_e", [0.0, 4.8])
def test_sign_k1(l_e):
    x = cases(Kernel.CROSSING, 21, N_SIGN)
    v0, s0, t_arr, v_act, w, y_open, t_sys, a, _, d = x.T
    seen = np.maximum(np.maximum(t_arr - y_open / v_act, (s0 - d) / v0), 0)
    tz = reach_time(s0, v0, seen + t_sys, a)
    vz = np.where(np.isinf(tz), 0, v0 - a * np.clip(np.where(np.isinf(tz), 0, tz) - seen - t_sys, 0, None))
    leave = tz if l_e == 0 else tz + (w + l_e) / np.maximum(vz, 1)
    l_p = 4.5 if l_e else 0.0
    contact = np.isfinite(tz) & (tz <= t_arr + (w + l_p) / v_act) & (leave >= t_arr)
    sign_check(params(Kernel.CROSSING, L_e=l_e, L_p=l_p), x, contact)


@pytest.mark.parametrize("l_e,l_p", [(0.0, 0.0), (4.8, 4.5)])
def test_k1_every_collision_is_hb(l_e, l_p):
    """Follows from the definitions (hb does not use coll)."""
    out = eval_x(params(Kernel.CROSSING, L_e=l_e, L_p=l_p), cases(Kernel.CROSSING, 26, 1_000_000))
    assert out["coll"].sum() > 10_000
    assert np.all(out["hb"][out["coll"]])


def test_sign_k2():
    """Contact from dense sampling of the two trajectories; sampling can only miss grazing contacts."""
    p = params(Kernel.REAR_END, Injury.OCC_REAR_FRONT)
    x = cases(Kernel.REAR_END, 22, N_SIGN)
    out = eval_x(p, x)
    assert np.array_equal(out["coll"], out["g"] <= 0)
    sampled = np.empty(len(x))
    t = np.linspace(0.0, 10.0, 2001)
    for i in range(0, len(x), 5000):
        v, h, a_e, t_brake, _, _, a_f, _, _, t_r = x[i:i + 5000].T[:, :, None]
        braked = np.minimum(t, np.minimum(t_brake, v / a_e))
        x_e = v * braked - a_e * braked**2 / 2 + (v - a_e * np.minimum(t_brake, v / a_e)) * (t - braked)
        tau = np.clip(t - t_r, 0, v / a_f)
        x_f = v * np.minimum(t, t_r) + v * tau - a_f * tau**2 / 2
        sampled[i:i + 5000] = (h * v + x_e - x_f).min(axis=1)
    present = x[:, 5] > 0
    assert np.all(out["coll"][present & (sampled <= 0)])
    assert not np.any(out["coll"] & (~present | (sampled > 0.05)))
    assert 1000 < out["coll"].sum() < N_SIGN - 1000
    assert np.all(out["v_imp"][~out["coll"]] == 0) and np.all(out["v_imp"] >= 0)
    assert np.all(out["v_imp"] <= x[:, 0] + 1e-9)


def test_sign_k3():
    x = cases(Kernel.OBSTACLE, 23, N_SIGN)
    v0, s0, v_lead, d_sight, _, x5, t_sys, a, _, d = x.T
    u = v0 - v_lead
    room = np.minimum(np.minimum(s0, d), d_sight)
    contact = (x5 > 0) & (u > 0) & (u * t_sys + u * np.abs(u) / (2 * a) >= room)
    sign_check(params(Kernel.OBSTACLE, Injury.OCC_REAR_FRONT), x, contact)


def test_sign_k4():
    x = cases(Kernel.LATERAL, 24, N_SIGN)
    _, m, v_lat, a_lat, _, x5, _, _, _, t_c = x.T
    contact = (x5 > 0) & (0.5 + v_lat * t_c + v_lat**2 / (2 * a_lat) >= m)
    sign_check(params(Kernel.LATERAL, Injury.OCC_FRONT_FRONT), x, contact)


def test_sign_k5():
    x = cases(Kernel.FALSE_START, 25, N_SIGN)
    s0, a_s, t_clear, _, _, x5, _, a, _, t_ov = x.T
    v1, d1 = a_s * t_ov, a_s * t_ov**2 / 2
    left = s0 - d1
    disc = v1**2 - 2 * a * np.maximum(left, 0)
    tz = np.where(left <= 0, np.sqrt(2 * s0 / a_s),
                  np.where(disc >= 0, t_ov + (v1 - np.sqrt(np.maximum(disc, 0))) / a, np.inf))
    sign_check(params(Kernel.FALSE_START), x, (x5 > 0) & (tz <= t_clear))


# ---- 5. continuity of g along variable 9 ------------------------------------------------------------------

VAR9 = {Kernel.CROSSING: (1, 90), Kernel.REAR_END: (0.05, 4), Kernel.OBSTACLE: (1, 90),
        Kernel.LATERAL: (0.05, 3), Kernel.FALSE_START: (0.05, 4)}


def largest_step(p, base, lo, hi, n, lag=1):
    """Largest |g(D + lag * h) - g(D)| on a grid of n points over [lo, hi] (h = grid spacing)."""
    x = np.repeat(base[None], n, axis=0)
    x[:, 9] = np.linspace(lo, hi, n)
    g = eval_x(p, x)["g"]
    return np.abs(g[lag:] - g[:-lag]).max()


@pytest.mark.heavy
@pytest.mark.parametrize("kernel,l_e", [(k, 0.0) for k in Kernel] + [(Kernel.CROSSING, 4.8)])
def test_g_continuous_in_variable_9(kernel, l_e):
    """A jump keeps its size under refinement; continuous g shrinks by at least 2.5 per 10 x finer spacing.

    The coarse step is taken at every offset (lag 10 on the fine grid), so the result does not depend on
    where the points of a coarse grid fall relative to a square-root cusp (ratio sqrt(10) there). The grid is
    fine (200001 points) because next to a fold of max(t_arr - t_l, tz - t_out) a cusp shows the sqrt(10)
    only once the spacing is small (see the pre-asymptotic case in test_g_fold_next_to_cusp).
    """
    p = params(kernel, L_e=l_e, L_p=4.5 if l_e else 0.0)
    for base in cases(kernel, 31, 200):
        coarse = largest_step(p, base, *VAR9[kernel], 200001, lag=10)
        assert largest_step(p, base, *VAR9[kernel], 200001) <= coarse / 2.5 + 1e-12


def test_g_has_square_root_kink_k1():
    """Finding: where the ego just reaches the zone (r -> 0+), g ~ sqrt(D* - D): continuous, not Lipschitz.

    v0=10, s0=20, t_sys=0.5, a=5: r = 0 at D = v0*t_sys + v0^2/(2a) = 15. The pedestrian arrives at 8 s, so
    g is the time term and its step at D* shrinks like the square root of the spacing.
    """
    p = params(Kernel.CROSSING)
    base = k1(10, 20, 8, 1, 3, 100, 0.5, 5, 0)[0]
    steps = [largest_step(p, base, 14.0, 15.0, n + 1) for n in (1000, 100_000)]
    assert steps[0] / steps[1] == pytest.approx(10.0, rel=0.05)      # 100 x finer grid, 10 x smaller step


def test_g_fold_next_to_cusp():
    """Finding: at practical spacings one refinement by 10 can shrink the step by much less than 2.5.

    The cusp of the time term is folded by the max(), which hides part of the coarse step. g is still
    continuous: at fine spacing the ratio returns to sqrt(10).
    """
    p = params(Kernel.CROSSING)
    base = cases(Kernel.CROSSING, 31, 200)[20]
    coarse = largest_step(p, base, 1, 90, 20001, lag=10)
    assert coarse / largest_step(p, base, 1, 90, 20001) < 1.7
    steps = [largest_step(p, base, 22.82, 22.84, n) for n in (200_001, 2_000_001)]
    assert steps[0] / steps[1] == pytest.approx(np.sqrt(10), rel=0.15)


def test_g_continuous_along_u9():
    """Through eval_u with a heavy-tailed line table, beta and clipping."""
    vtype = np.zeros(NVAR, np.int32)
    vtype[9] = VType.LOGNORMAL
    p1 = np.array([9, 30, 3, 1.5, 3, 4, 0.5, 6, 40, 35], float)
    p2 = np.zeros(NVAR)
    p2[9] = 0.5
    lo, hi = np.full(NVAR, 1e-3), np.full(NVAR, 1e3)
    lo[9], hi[9] = 5.0, 80.0
    table = LINE_U * np.sqrt(1 + LINE_U**2 / 10)
    p = params(Kernel.CROSSING, vtype=vtype, p1=p1, p2=p2, lo=lo, hi=hi, beta=0.7, line_table=table)
    steps = []
    for n in (2001, 20001):
        u = np.zeros((n, NVAR))
        u[:, 9] = np.linspace(-6, 6, n)
        none = np.zeros((n, NFAC), bool)
        steps.append(np.abs(np.diff(eval_u(p, u, none, none)["g"])).max())
    assert steps[0] > 0 and steps[1] <= steps[0] / 2.5


# ---- 6. injury model --------------------------------------------------------------------------------------

def test_injury_anchors():
    assert injury_probability(Injury.PED, 29 / 3.6, 46)[0] == pytest.approx(0.10, abs=0.005)
    assert injury_probability(Injury.CYC, 44 / 3.6, 38)[0] == pytest.approx(0.10, abs=0.005)
    for kind in (Injury.PED, Injury.CYC):
        assert all(p == 0 for p in injury_probability(kind, 4.999 / 3.6, 80))
        assert all(p > 0 for p in injury_probability(kind, 5.001 / 3.6, 80))
    for kind in (Injury.OCC_REAR_FRONT, Injury.OCC_FRONT_FRONT):
        assert all(p == 0 for p in injury_probability(kind, 0.0, 40))
        assert all(p > 0 for p in injury_probability(kind, 0.5, 40))     # no 5 km/h floor for occupants
        assert injury_probability(kind, 100.0, 40) == injury_probability(kind, 2 * 40 * 0.44704, 40)


def test_occupant_hand():
    # v_imp = 17.8816 m/s -> delta v = 20 mph
    def removed(a, b):
        p0, p = 1 / (1 + np.exp(-a)), 1 / (1 + np.exp(-(a + 20 * b)))
        return (p - p0) / (1 - p0)

    rear, front = removed(-8.0329, 0.1793), removed(-6.9774, 0.1620)
    assert injury_probability(Injury.OCC_REAR_FRONT, 17.8816, 40)[0] == pytest.approx(1 - (1 - rear) * (1 - front))
    assert injury_probability(Injury.OCC_FRONT_FRONT, 17.8816, 40)[0] == pytest.approx(1 - (1 - front) ** 2)


@pytest.mark.parametrize("kind", list(Injury))
def test_fatal_not_above_serious(kind):
    """Used range: impact speed up to 100 km/h (two 50 km/h vehicles), age 0 to 100."""
    v = np.linspace(0, 100 / 3.6, 2001)[:, None]
    serious, fatal = injury_probability(kind, v, np.linspace(0, 100, 101))
    assert np.all(fatal <= serious)


# ---- 7. factor and recognition states ---------------------------------------------------------------------

def test_factor_states():
    rng = np.random.default_rng(7)
    parent = np.array([-1, 0, -1, 2, 2, -1, 5, 0], np.int32)
    p = params(Kernel.CROSSING, p_on=rng.uniform(0, 1, NFAC), p_off=rng.uniform(0, 1, NFAC), parent=parent)
    states = factor_states(p)
    assert len(states) == 2**NFAC and abs(sum(q for _, q in states) - 1) < 1e-12
    # marginal of factor 1 (child of 0)
    marginal = sum(q for s, q in states if s[1])
    assert marginal == pytest.approx(p.p_on[0] * p.p_on[1] + (1 - p.p_on[0]) * p.p_off[1], abs=1e-12)
    # deterministic network: only one state has probability
    p = params(Kernel.CROSSING, p_on=np.r_[1.0, 1.0, np.zeros(6)], parent=np.r_[-1, 0, [-1] * 6].astype(np.int32))
    assert factor_states(p) == [((True, True) + (False,) * 6, 1.0)]


def test_recognition_states():
    p_cap = np.zeros(NFAC)
    p_cap[:3] = 0.9, 1.0, 0.5
    p = params(Kernel.CROSSING, p_cap=p_cap)
    F = (True, True, False) + (False,) * 5
    states = dict(recognition_states(p, F))
    assert states == pytest.approx({(False, True) + (False,) * 6: 0.1, (True, True) + (False,) * 6: 0.9})
    assert recognition_states(p, (False,) * NFAC) == [((False,) * NFAC, 1.0)]
