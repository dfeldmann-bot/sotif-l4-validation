"""NumPy reference of the RX-1 world kernels (SPEC 5), written independently of the C kernel.

All quantities SI (m, s, m/s, m/s^2), float64. Rows are encounters. Variable meanings per kernel: SPEC 5.
"""
from __future__ import annotations

from itertools import product

import numpy as np
from scipy.special import expit, ndtr

from .contracts import LINE, LINE_U, NFAC, NVAR, T_HB, V_FLOOR_KMH, Injury, Kernel, LSParams, VType

MPH = 0.44704          # m/s per mile per hour
KMH = 3.6              # km/h per m/s
DV_CAP_MPH = 40.0      # cap of the occupant delta v

# logit = a + b*speed + c*age; (serious, fatal). PED/CYC: Lubbe, Wu & Jeppsson 2022, speed in km/h.
VRU_CURVES = {
    Injury.PED: ((-6.190, 0.078, 0.038), (-10.204, 0.099, 0.053)),
    Injury.CYC: ((-7.467, 0.079, 0.047), (-10.674, 0.100, 0.053)),
}
# NHTSA DOT HS 813 219, delta v in mph, no age term; (serious, fatal).
REAR = ((-8.0329, 0.1793), (-12.1982, 0.2255))
FRONT = ((-6.9774, 0.1620), (-9.0422, 0.1571))


def _floor_removed(a, b, dv_mph):
    """P' = (P(dv) - P(0)) / (1 - P(0)), so that dv = 0 gives no injury."""
    p0 = expit(a)
    return (expit(a + b * dv_mph) - p0) / (1.0 - p0)


def injury_probability(injury, v_imp, age):
    """(p_serious, p_fatal) for impact speed v_imp (m/s) and age (years), given that a collision happens."""
    v_imp, age = np.broadcast_arrays(np.asarray(v_imp, float), np.asarray(age, float))
    injury = Injury(injury)
    if injury in VRU_CURVES:
        kmh = v_imp * KMH
        return tuple(np.where(kmh >= V_FLOOR_KMH, expit(a + b * kmh + c * age), 0.0)
                     for a, b, c in VRU_CURVES[injury])
    dv = np.minimum(v_imp / 2.0 / MPH, DV_CAP_MPH)
    out = []
    for tier in (0, 1):
        front = _floor_removed(*FRONT[tier], dv)
        other = _floor_removed(*REAR[tier], dv) if injury == Injury.OCC_REAR_FRONT else front
        out.append(1.0 - (1.0 - other) * (1.0 - front))
    return tuple(out)


def _k1_crossing(p, x):
    v0, s0, t_arr, v_act, w, y_open, t_sys, a, _, d = x.T
    t_vis = np.maximum(0.0, t_arr - y_open / v_act)
    t_b = np.maximum(t_vis, np.maximum(0.0, (s0 - d) / v0)) + t_sys
    t_e = s0 / v0
    t_out = t_arr + (w + p.L_p) / v_act          # the partner has left the path of RX-1
    unbraked = t_b >= t_e
    vz = np.where(unbraked, v0, np.sqrt(np.maximum(v0**2 - 2 * a * (s0 - v0 * t_b), 0.0)))
    tz = np.where(unbraked, t_e, t_b + (v0 - vz) / a)
    t_l = tz if p.L_e == 0 else tz + (w + p.L_e) / np.maximum(vz, 1.0)
    g1 = s0 - v0 * t_b - v0**2 / (2 * a)           # <= 0: RX-1 enters the zone
    g = np.maximum(g1, v0 * np.maximum(t_arr - t_l, tz - t_out))
    v_imp = np.sqrt(vz**2 + v_act**2)              # closing speed at right angles
    hb = (g1 <= 0) & (t_arr - T_HB < t_l) & (tz <= t_out)
    return g, v_imp, hb


def rear_end_motion(v, a_e, t_brake, a_f, t_r, t):
    """K2 positions and speeds at times t (ego starts at 0, follower starts at 0): x_e, v_e, x_f, v_f."""
    te = np.minimum(t_brake, v / a_e)              # ego braking time
    ve_end = np.maximum(v - a_e * te, 0.0)         # ego speed afterwards
    braked = np.minimum(t, te)
    x_e = v * braked - a_e * braked**2 / 2 + ve_end * np.maximum(t - te, 0.0)
    v_e = np.maximum(v - a_e * braked, 0.0)
    tau = np.clip(t - t_r, 0.0, v / a_f)           # follower braking time
    x_f = v * np.minimum(t, t_r) + v * tau - a_f * tau**2 / 2
    v_f = np.maximum(v - a_f * tau, 0.0)
    return x_e, v_e, x_f, v_f


def _k2_rear_end(p, x):
    """Exact minimum gap and first contact. SPEC 5 requires lo[2] >= 4 m/s^2 (not checked here).

    Between the times 0, end of ego braking, t_r and follower standstill both accelerations are constant,
    so the gap is a quadratic. After the last of these times the follower stands and the gap cannot shrink.
    With gap g0, gap rate r0 and second derivative c at the start of a piece, the rate at the first zero
    of the gap is -sqrt(r0^2 - 2 c g0), which is the impact speed.
    """
    v, h, a_e, t_brake, _, x5, a_f, _, _, t_r = x.T
    te = np.minimum(t_brake, v / a_e)
    stop_f = t_r + v / a_f
    times = np.sort(np.stack([np.zeros_like(v), te, t_r, stop_f], axis=1), axis=1)
    min_gap = h * v
    v_imp = np.zeros_like(v)
    hit = np.zeros(v.shape, bool)
    for k in range(3):
        t0, length = times[:, k], times[:, k + 1] - times[:, k]
        mid = t0 + length / 2
        x_e, v_e, x_f, v_f = rear_end_motion(v, a_e, t_brake, a_f, t_r, t0)
        g0 = h * v + x_e - x_f
        r0 = v_e - v_f
        c = np.where(mid < te, -a_e, 0.0) - np.where((mid > t_r) & (mid < stop_f), -a_f, 0.0)
        end = g0 + r0 * length + c * length**2 / 2
        low = np.minimum(g0, end)
        safe_c = np.where(c > 0, c, 1.0)
        vertex = -r0 / safe_c
        inside = (c > 0) & (vertex > 0) & (vertex < length)
        low = np.where(inside, np.minimum(low, g0 - r0**2 / (2 * safe_c)), low)
        first = (low <= 0) & ~hit
        v_imp = np.where(first, np.sqrt(np.maximum(r0**2 - 2 * c * g0, 0.0)), v_imp)
        hit |= first
        min_gap = np.minimum(min_gap, low)
    return np.maximum(min_gap, -x5), v_imp, np.ones(v.shape, bool)


def _k3_obstacle(p, x):
    v0, s0, v_lead, d_sight, _, x5, t_sys, a, _, d = x.T
    u = v0 - v_lead
    seen = np.minimum(s0, np.minimum(d, d_sight))
    rem = seen - u * t_sys
    closing = u > 0
    g = np.maximum(np.where(closing, rem - u**2 / (2 * a), seen), -x5)
    v_imp = np.where(rem <= 0, u, np.sqrt(np.maximum(u**2 - 2 * a * rem, 0.0)))
    v_imp = np.where(closing, v_imp, 0.0)
    hb = p.hb_event | (closing & (x5 > 0) & ((g < 1.0) | (u**2 > 10.0 * np.maximum(rem, 1e-9))))
    return g, v_imp, hb


def _k4_lateral(p, x):
    v0, m, v_lat, a_lat, v_other, x5, _, _, _, t_c = x.T
    y = 0.5 + v_lat * t_c + v_lat**2 / (2 * a_lat)   # the event starts 0.5 m off the path
    return np.maximum(m - y, -x5), v0 + v_other, np.ones(v0.shape, bool)


def _k5_false_start(p, x):
    s0, a_s, t_clear, _, _, x5, _, a, _, t_ov = x.T
    d1 = a_s * t_ov**2 / 2
    v1 = a_s * t_ov
    early = d1 >= s0                               # zone reached before the override
    vz = np.where(early, np.sqrt(2 * a_s * s0), np.sqrt(np.maximum(v1**2 - 2 * a * (s0 - d1), 0.0)))
    tz = np.where(early, np.sqrt(2 * s0 / a_s), t_ov + (v1 - vz) / a)
    g = np.maximum(np.maximum(s0 - d1 - v1**2 / (2 * a), v1 * (tz - t_clear)), -x5)
    return g, vz, np.ones(s0.shape, bool)


_KERNELS = {
    Kernel.CROSSING: _k1_crossing,
    Kernel.REAR_END: _k2_rear_end,
    Kernel.OBSTACLE: _k3_obstacle,
    Kernel.LATERAL: _k4_lateral,
    Kernel.FALSE_START: _k5_false_start,
}


def eval_x(p: LSParams, X) -> dict:
    """Outcome of encounters with final variables X[n, NVAR]; no caps, clipping or beta are applied here."""
    x = np.asarray(X, float).reshape(-1, NVAR)
    g, v_imp, hb = _KERNELS[Kernel(p.kernel)](p, x)
    coll = g <= 0
    v_imp = np.where(coll, v_imp, 0.0)
    serious, fatal = injury_probability(p.injury, v_imp, x[:, 8])
    return {"g": g, "hb": hb, "coll": coll, "v_imp": v_imp,
            "p_serious": np.where(coll, serious, 0.0), "p_fatal": np.where(coll, fatal, 0.0)}


def variables(p: LSParams, U, F, C) -> np.ndarray:
    """Final variables [n, NVAR] from standard normals U, factor states F and recognition states C."""
    u = np.asarray(U, float).reshape(-1, NVAR)
    F = np.asarray(F, bool).reshape(-1, NFAC)
    C = np.asarray(C, bool).reshape(-1, NFAC)
    z = u @ np.asarray(p.chol, float).T
    z[:, LINE] = u[:, LINE]
    if p.line_table is not None:
        z[:, LINE] = np.interp(u[:, LINE], LINE_U, p.line_table)
    x = np.empty_like(z)
    for i in range(NVAR):
        kind, p1, p2 = VType(p.vtype[i]), p.p1[i], p.p2[i]
        if kind == VType.CONST:
            x[:, i] = p1
        elif kind == VType.NORMAL:
            x[:, i] = p1 + p2 * z[:, i]
        elif kind == VType.LOGNORMAL:
            x[:, i] = p1 * np.exp(p2 * z[:, i])
        else:
            x[:, i] = p1 + (p2 - p1) * ndtr(z[:, i])
    for f in range(NFAC):
        x = np.where(F[:, f, None], x * p.mult[f], x)
    x = np.clip(x, p.lo, p.hi)
    kernel = Kernel(p.kernel)
    if kernel in (Kernel.CROSSING, Kernel.OBSTACLE, Kernel.LATERAL):
        x[:, 0] = np.minimum(x[:, 0], p.cap)
        for f in range(NFAC):
            x[:, 0] = np.where(C[:, f], np.minimum(x[:, 0], p.cap_f[f]), x[:, 0])
    if kernel in (Kernel.CROSSING, Kernel.OBSTACLE) and p.beta != 0:
        x[:, LINE] = np.clip(x[:, LINE] * (x[:, 0] / 10.0) ** p.beta, p.lo[LINE], p.hi[LINE])
    return x


def eval_u(p: LSParams, U, F, C) -> dict:
    """eval_x of the variables built from (U, F, C); the result also holds them as 'x'."""
    x = variables(p, U, F, C)
    return {**eval_x(p, x), "x": x}


def factor_states(p: LSParams) -> list[tuple[tuple[bool, ...], float]]:
    """All factor states with non-zero probability in the network (parent index < own index)."""
    states = [((), 1.0)]
    for f in range(NFAC):
        parent = int(p.parent[f])
        grown = []
        for state, prob in states:
            p1 = float(p.p_on[f] if parent < 0 or state[parent] else p.p_off[f])
            grown += [(state + (on,), prob * q) for on, q in ((False, 1.0 - p1), (True, p1)) if prob * q > 0]
        states = grown
    return states


def recognition_states(p: LSParams, F) -> list[tuple[tuple[bool, ...], float]]:
    """All recognition states C with non-zero probability given factor state F; C_f needs F_f."""
    choices = []
    for f in range(NFAC):
        q = float(p.p_cap[f]) if F[f] else 0.0
        choices.append([(on, w) for on, w in ((False, 1.0 - q), (True, q)) if w > 0])
    return [(tuple(on for on, _ in combo), float(np.prod([w for _, w in combo])))
            for combo in product(*choices)]
