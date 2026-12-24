Historical record. Later corrections: see journal and ledger.

# Review brief: simulator kernel (task T1)

Material: `<work>/wt/T1/mock-l4/rx1/kernels.c`, `kernels.py`, `tests/test_kernels.py` (read only; do not edit or commit there). Binding: `<work>/repo/mock-l4/SPEC.md` (sections 4 and 5: world, variables, factors, kernels K1-K5, injury model) and `rx1/contracts.py`, `PLAN.md` shared interfaces. The report of the author is `<work>/sotif-work/reports/T1.md`.

A second implementation in NumPy already agrees with this one on 24 parameter blocks. Both were written from the same SPEC formulas, so an error in the SPEC formulas would be in both. Your main job is to look for exactly that.

1. For each kernel K1-K5, read only the SPEC's description of the physical situation and write your own small time-stepped simulator in C (dt <= 1 ms, plain kinematics: positions, speeds, reaction time, brake build-up if the SPEC has one, footprint overlap). Compare with `eval_u` on at least 20,000 random encounters per kernel drawn from wide parameter blocks: collision yes/no, impact speed, and which party is hit where that matters. Put your code in `<work>/sotif-work/review/t1/`. Explain every disagreement beyond time-step error: either the closed form is wrong, the SPEC text and formula differ, or it is a modelling choice the SPEC states.
2. Check physical sense: monotone where it must be (later detection never helps, etc.), units, limits (speed 0, friction low, no yield, factor on/off), injury curves: probability in [0,1], fatal <= serious inside the ODD speed range, age effect.
3. Check the hazardous-behaviour flag `hb`: it must describe a behaviour of the vehicle relative to the reference, not an outcome (collision) and not a situation.
4. Read the C code for undefined behaviour, thread-seed independence, streams overlapping between `run_mc`, `sample`, `line_integral`; reproducibility for a given seed regardless of thread count; thinning correctness.
5. Say whether the trapezoid error in `line_integral` (author's concern 3) matters for the truth computation, and which grid you would require.

Limits: 2 CPU cores shared with others; no run longer than 3 minutes; use `<work>/repo/mock-l4/tools/heavy.sh <cmd>` for runs above 20 s.

Report to `<work>/sotif-work/review/T1-review.md`: findings table (Critical / Major / Minor; is it SPEC or code; file:line; evidence with numbers), then what you checked and found right. No praise. Do not start subagents. Return only: verdict, counts by severity, one line per Critical/Major.
