Historical record. Later corrections: see journal and ledger.

# Review T1: simulator kernel

Reviewed: `kernels.c` (sha256 d0bfd62c…), `kernels.py`, `tests/test_kernels.py` at 9bfd2e7, against SPEC 2.2 (sha256 f04d93a3…). SPEC changed from 2.1 to 2.2 during the review; ruling R-04 settled one point that I had found independently (see m1).
Review code: `<work>/sotif-work/review/t1/`. "Plausible block" = parameter block invented by me; its numbers show the size of an effect, not RX-1 results.

**Verdict: not ready to merge. One code fix (C1), and four SPEC rulings (M1–M4) before the world is frozen.** The code does what the SPEC formulas say. The collision and speed formulas of K1–K5 agree with independent time stepping. The SPEC errors are in the hazardous-behaviour flag, not in the motion.

## Findings

| ID | Severity | Where | Finding | Evidence | Fix |
|---|---|---|---|---|---|
| C1 | **Critical** | code, `kernels.c:290-297` | **`run_mc` reuses random blocks across seeds.** The state is h(seed) XOR h(block) with the same h, so it is symmetric: seed a, block b = seed b, block a. Block s of seed s is the same for *every* seed. | Seed 5 block 3 and seed 3 block 5 give identical n_hb, n_coll, k and sums. Block s of seed s is identical for s = 1, 2, 3, 7. Seeds 0–255 × blocks 0–255: 32,641 distinct states of 65,536. Pooling seeds 0–7 with 8 blocks each: 29 distinct of 64, variance × 2.75; a 99 % Clopper–Pearson bound then covers 92.3 % (independent: 99.3 %). | `state = h(seed); state = h(state ^ block ^ salt)`: 65,536 of 65,536 distinct. Add a test that blocks differ between seeds; `test_kernels.py:442-452` cannot see this. |
| M1 | **Major** | SPEC:127 (and :64), `kernels.c:95` | **K1 `hb` contains the outcome** (`coll or …`). The behaviour part looks only at the entry time. It misses a vehicle that enters more than 2 s ahead and is still in the path when the partner arrives. | Collisions flagged only because of contact: 51 % in a plausible left turn (49 % of serious harm), 14 % in a plausible pedestrian block (3 % of serious harm). | `hb = g1 <= 0 and t_arr - 2 < t_l and tz <= t_out`, with g1 = first argument of g. This needs no `coll` term; 0 collisions fell outside it in 2 × 400,000 encounters. hb share 0.198 → 0.204 (pedestrian), 0.021 → 0.036 (left turn). It drops the 10 km/h limit, so SPEC:64 needs the same change. |
| M2 | **Major** | SPEC:138 vs :67, `kernels.c:166` | **K4 sets `hb = true` for every event, but HB-4 means more than 0.5 m off the path.** If λ_8 is counted with the threshold and q comes from all events, risk is understated. | Author's test block: 38 % of events have y ≤ 0.5 m. Serious harm per event 1.08e-2, per real HB-4 event 1.69e-2: factor 1.57, not conservative. | `hb = y > 0.5`, and define which events λ_8 counts. K2 has the same gap for a_e ≤ 4 m/s² (`kernels.c:136`): require lo[2] ≥ 4. |
| M3 | **Major** | SPEC:84 with :136, `kernels.c:155` | **In LS-10 `hb` describes the other driver.** Variables 0, 6 and 9 belong to the approaching human, so the HB-5 rule flags *his* late braking, not HB-7 of RX-1. LS-10 is in HB-event mode, where K2, K4 and K5 return true. | From the definitions. Affects `n_hb`, `q_hb` and every route that uses P(harm \| HB); not q_serious or q_fatal. | hb = true for LS-10 (mode flag in the block, or set by the caller). |
| M4 | **Major** | SPEC:121-125, `kernels.c:82-92` | **K1 is not monotone: later detection can prevent a collision.** RX-1 always brakes when it detects, even if it would have passed first, and can brake into the partner's time window. The SPEC does not say so. | Larger D flips the collision result the wrong way in 5 % of flips (plausible pedestrian block) and 18 % (wide block); shorter t_sys in 18 % and 22 %. 20 % of collisions and 13 % of serious harm in the plausible block would not occur with a blind vehicle. The *mean* risk still moves the right way. Time stepping shows the same, so it is the model, not an algebra error. | State it in SPEC §9. Do not use region corners, a "worst-case D" or a one-sided mean shift as bounds in K1. Alternative: a rule "do not brake if the zone is cleared in time". |
| m1 | Minor | LEDGER R-04 | The effect of the clearing rule depends strongly on the block; "18 % more collisions" is not an upper value. | Braking to standstill instead: collisions × 1.31 (wide), × 3.3 (plausible left turn: 0.0195 → 0.0649), serious harm × 3.2. In the added cases RX-1 stands in the zone. | Quote a range in §9. |
| m2 | Minor | SPEC:122 (`t_out`), `kernels.c:84` | The partner is a point; its length is missing in `t_out`. | Cyclist 1.8 m long: collisions × 1.6 (0.0040 → 0.0065). Oncoming car 4.8 m: × 1.13. | LS-01…03: define W as RX-1 width + partner length. LS-04 needs its own term, because W is also used in t_l. |
| m3 | Minor, open | SPEC:126, `kernels.c:94` | The Lubbe curves use *closing speed* (relative speed of both partners); K1 uses the car's speed. No `ASSUMPTION` label. | If closing speed is the vector sum: plausible cyclist block serious × 1.8, fatal × 2.2; pedestrian × 1.05. I could not open the full paper, so the exact definition is unconfirmed. | Check the definition; then change or label. |
| m4 | Minor | SPEC:136, `kernels.c:155` | K3 `hb` contains `x5 > 0`, a situation. Rule 1 allows a named partner only for HB-1. | Author's block: same vehicle motion, flag lost only because no partner is there: 14,215 of 400,000 (16 % of hb). | Extend the convention in rule 1 to HB-5, or drop x5. |
| m5 | Minor | SPEC:116, all kernels with x5 | x5 = 0 means "absent" in the text but gives a collision (g = −0.0); K3 then returns coll = true, hb = false. | Reproduced. Matters only for a constant x5 = 0. | Reject lo[5] = hi[5] = 0 in the wrapper. |
| m6 | Minor | SPEC:111, :114, :135 | SPEC text is behind the code: K3 with u ≤ 0 uses max(…, −x5); v_lead may be 0; D is clipped before *and* after `beta`. | Double clip changes 0.03 % of rows in a plausible block. | Update the SPEC. |
| m7 | Minor | SPEC:126, :149 | In LS-04 most contacts are the partner's front into the side of RX-1, but both occupants get frontal curves. No label. | 712 of 781 collisions (91 %) in the plausible left turn. | Label as `ASSUMPTION`. |
| m8 | Minor | code, `kernels.py:21` | "Results do not depend on the CPU" is too strong: glibc picks FMA variants at run time and exp, log, sincos, pow, erfc then differ in single bits. | Shown with FMA switched off. The `run_mc` sums were still identical in my test. | Hash rounded values for M11. |

## Answers to the brief

**1. Time stepping.** `sim.c`, dt = 0.5 ms, written from the variable descriptions. 40,000 encounters per kernel from wide blocks.

| Kernel | P(coll) closed / stepped | Disagreements | Largest abs(g) among them | Impact speed, max difference |
|---|---|---|---|---|
| K1, L_e = 0 | 0.0373 / 0.0374 | 4 | 7 mm | 0.04 m/s |
| K1, L_e = 4.8, clearing rule R-04 | 0.0903 / 0.0903 | 3 | 7 mm | 0.41 m/s (4 cases > 0.05) |
| K2 | 0.4330 / 0.4330 | 2 | 4 mm | 0.09 m/s |
| K3 | 0.1089 / 0.1089 | 0 | – | 0.06 m/s |
| K4 | 0.5321 / 0.5322 | 3 | 0.2 mm | 0 |
| K5 | 0.4407 / 0.4407 | 2 | 0.8 mm | 0.07 m/s |

The disagreements sit on the decision boundary. For L_e = 0 and K2–K5, 20,000 further encounters at dt = 1 ms and 0.25 ms showed them and the speed differences shrinking with dt. The 0.41 m/s cases fit the 1 m/s floor of the clearing rule (the closed form reports vz below the floor); I did not trace them one by one.

**2. Physical sense.** K2, K3, K4, K5: 0 wrong-way collision flips in 300,000 paired encounters for every variable with a clear direction. Three effects look odd but are physics: a longer gap in K2 and a longer distance in K5 give fewer but harder hits; at a fixed *time* gap, higher speed in K2 gives fewer collisions. K1: see M4. Lower speed caps reduce K1 risk throughout (cap 14 → 6 m/s: 6.3e-3 → 9.0e-5 serious per encounter). Limits checked: v0 → 0, a = 0.1 m/s², equal speeds, no follower braking, partner absent.
Injury: all values in [0, 1]; fatal ≤ serious up to 50 km/h and age 100, and for occupants up to 100 km/h closing speed. The curves cross only at about 128 km/h (age 85). Older is worse for pedestrians and cyclists; no age term for occupants. The 5 km/h floor is a step from 0 to 1.4 % (pedestrian, age 40) or 7.1 % (age 85) serious; it is labelled.
Coefficients: occupant values match [DOT HS 813 219](https://crashstats.nhtsa.dot.gov/Api/Public/Publication/813219), Table 1-1. Pedestrian and cyclist values match the project's research note and reproduce the published 10 % points ([abstract](https://doaj.org/article/4a301cd181334d83ab6becfaff54f158): 29 and 44 km/h) at ages 46 and 38; the [full paper](https://doi.org/10.55329/vfma7555) could not be fetched.

**3. `hb`.** Not acceptable as it stands: M1 (outcome), M2 (threshold ignored), M3 (wrong subject), m4 (situation).

**4. C code.** ASan + UBSan and TSan clean on 80 edge blocks (infinite limits, zero and negative multipliers, extreme line table, 1 to 70 threads). Same seed gives identical results for 1, 2 and 5 threads. `sample` shares no stream with `run_mc` for seeds and blocks 0–255; `line_integral` uses no random numbers. Thinning is correct: one z of 3.55 among 30 first tests did not repeat in 40 new runs of 1.5e6 for that kernel (mean z −0.09, sd 0.93). Full chain (copula, factors, recognition, caps, beta) against my own NumPy draw plus time stepping: z = −0.72 (collisions), −1.59 (serious). No undefined behaviour found by reading.

**5. Trapezoid error.** It does not matter for the truth. The error of one row is at most about half a grid step times the density at the jump, relative about h·|u|/2 (6 % at u = −5, grid 801). It has random sign and averages out over rows.
- Mean over 4,096 rows, grid 801 against 20,001: at most about 0.11 % in any kernel (collision, serious, fatal).
- Exception: all other variables constant, so the jump sits at one place. Then the error stays: up to 5.7 % at 801, 1.3 % at 3,201.
- **Required:** grid 801, plus one repeat of the final truth at 1,601 with a change below 0.5 % per LS and release. Use 3,201 where fewer than two other variables vary. A random grid offset per row (from the unused U[:,9]) would make the rule unbiased at no cost.
- **The rows are the real problem.** Scatter of one scramble with 4,096 rows: K1 serious 21 %, fatal 35 %; K3 about 200 % in my block, because sight distance and occlusion, not D, drive those failures. Spend the budget on rows, not on grid points, and stratify y_open (K1) and D_sight (K3). For K3, 1 % standard error would need about 1.7e8 plain rows.

## Not checked
Speed target, the NumPy kernel, real RX-1 parameter blocks (they do not exist yet). `review/T4-planted-errors.md` lay in the review folder; I did not open it.
