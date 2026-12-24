/* The crossing kernel K1 of SPEC section 5, the pedestrian injury curve and the Poisson bound in JavaScript. SI units.
   tests/test_site.py compares them with rx1/kernels_ref.py and rx1/stats/bounds.py. */
(function (root) {
  "use strict";
  /* x: {v0, s0, t_arr, v_act, W, y_open, t_sys, a, D}; L_e and L_p as in LSParams */
  function crossing(x, L_e, L_p) {
    L_e = L_e || 0; L_p = L_p || 0;
    const t_vis = Math.max(0, x.t_arr - x.y_open / x.v_act);
    const seen = Math.max(t_vis, Math.max(0, (x.s0 - x.D) / x.v0));
    const t_b = seen + x.t_sys, t_e = x.s0 / x.v0, t_out = x.t_arr + (x.W + L_p) / x.v_act;
    let vz = x.v0, tz = t_e;
    if (t_b < t_e) {
      vz = Math.sqrt(Math.max(x.v0 * x.v0 - 2 * x.a * (x.s0 - x.v0 * t_b), 0));
      tz = t_b + (x.v0 - vz) / x.a;
    }
    const t_l = L_e === 0 ? tz : tz + (x.W + L_e) / Math.max(vz, 1);
    const g1 = x.s0 - x.v0 * t_b - x.v0 * x.v0 / (2 * x.a);
    const g = Math.max(g1, x.v0 * Math.max(x.t_arr - t_l, tz - t_out));
    return { g, g1, coll: g <= 0, hb: g1 <= 0 && x.t_arr - 2 < t_l && tz <= t_out, v_imp: Math.hypot(vz, x.v_act), t_vis, seen, t_b, t_out, vz, tz };
  }
  /* probability of serious and of fatal harm; curve = [[a, b, c], [a, b, c]], speed in m/s, age in years */
  function injury(v, age, curve) {
    const kmh = 3.6 * v;
    return curve.map(([a, b, c]) => kmh < 5 ? 0 : 1 / (1 + Math.exp(-(a + b * kmh + c * age))));
  }
  /* upper bound on a Poisson mean after k events: P(N <= k | mean) = alpha */
  function poissonUpper(k, alpha) {
    const below = m => { let ln = -m, top = ln, s = 1; for (let i = 1; i <= k; i++) { ln += Math.log(m / i); if (ln > top) { s = s * Math.exp(top - ln) + 1; top = ln; } else s += Math.exp(ln - top); } return s * Math.exp(top); };
    let lo = 0, hi = k + 10;
    while (below(hi) > alpha) hi *= 2;
    for (let i = 0; i < 80; i++) { const m = (lo + hi) / 2; if (below(m) > alpha) lo = m; else hi = m; }
    return (lo + hi) / 2;
  }
  /* budget per scenario: share x A x e_k / sum of e */
  function budgets(A, share, e) { const sum = e.reduce((a, b) => a + b, 0); return e.map(v => sum > 0 ? share * A * v / sum : 0); }
  root.RX1 = { crossing, injury, poissonUpper, budgets };
})(typeof globalThis !== "undefined" ? globalThis : this);
