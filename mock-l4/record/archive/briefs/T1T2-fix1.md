Historical record. Later corrections: see journal and ledger.

# Fix round after the kernel review (ruling R-06)

Merge `mock-l4` into your branch first (SPEC 2.3, contracts with the new fields `L_p` and `hb_event`; `V_HB` is gone). Changes in SPEC 5, for BOTH kernels:
1. K1: `t_out = t_arr + (W + L_p)/v_act`; `v_imp = sqrt(vz^2 + v_act^2)` for every injury type; `hb = g1 <= 0 and t_arr - 2 < t_l and tz <= t_out` (g1 = first argument of g). No `coll` in hb. Test: every collision has hb = true on 1e6 random cases (this must follow, it is not coded).
2. K3: `hb = hb_event or (...)`; u <= 0: `g = max(min(s0, D'), -x5)`, `hb = hb_event`. v_lead = 0 is allowed.
3. K4: `y = 0.5 + v_lat*t_c + v_lat^2/(2 a_lat)`; hb = true.
4. K2: hb stays true; a block with lo[2] < 4 is an error (C wrapper only; in the reference it is enough to document it).
5. A block whose x5 is constant 0 (lo[5] = hi[5] = 0) for K2..K5 is an error (C wrapper only).
6. `injury_sup` must follow the new v_imp in K1 (upper speed: sqrt of the two squared upper limits).

Only T1 (C kernel), in addition:
7. **Critical:** `run_mc` reuses random blocks across seeds, because the state is h(seed) XOR h(block) with the same h: seed a, block b equals seed b, block a, and block s of seed s is the same for every s. Use `state = h(seed); state = h(state ^ block ^ salt)` or better (hash the pair), the same for `sample`. Test: 256 seeds x 256 blocks give 65,536 distinct first states; `run_mc` results for blocks of different seeds differ; `sample` and `run_mc` share no stream.
8. `line_integral`: optional argument `offset` (array of n values in [0,1), default None = 0): shifts the grid of row i by offset[i] grid steps (trapezoid over the shifted grid, end cells handled so that the total weight is still 1 to 1e-6). This makes the rule unbiased over rows. Test: mean over many random offsets equals the value on a 100 times finer grid.
9. `kernels.py` docstring: results agree between CPUs only up to rounding.
Details and numbers: `<work>/sotif-work/review/T1-review.md` (T2 author: do not read it, it describes the C code).
Update your report. Commit with the two attribution lines. Final message as before.
