Historical record. Later corrections: see journal and ledger.

# Independent review of SPEC.md and PLAN.md (RX-1)

Reviewer: SOTIF assessor, statistics background · 2026-12-22 · reviewed commit `b6a57ce` plus the uncommitted `rx1/contracts.py`

## Verdict: NOT READY

The architecture (known truth, two kernels, planted defects, frozen plan) is sound. Five blockers must be fixed in SPEC.md first, because they change equations, numbers and tests that every later task inherits.

| May start now | Must wait for the SPEC change |
|---|---|
| T4 (with F9, F10), T9, repository part of T11 | T1, T2 (F3, F6), T3 (F1, F2, F7), T6 (F4, F8), T5, T7, T8 |

**What my numbers rest on.** Exposures and system parameters are my own plausible choices (SPEC gives none). Scripts: `k.py`, `t1.py` to `t10.py`, `sp.c` in this folder. Results that need only the sum of encounter rates or the product T·A are robust. Results on tail inflation depend on my LS-01 parameters; read them as orders of magnitude.

| Exposure assumed, per hour | LS-01 | 02 | 03 | 04 | 05 | 06 | 12 | 13 |
|---|---|---|---|---|---|---|---|---|
| encounters | 1.5 | 0.3 | 1.0 | 0.3 | 2 | 3 | 4 | 0.3 |

---

# Blockers

## F1 · The numbers cannot work: the verdict fails for any system, however safe (SPEC §4, §6; M6, M11)

Script `t3.py`, `t7.py`, `t8.py`; speed measured in `sp.c`.

**a) Simulation.** 56 bounds in one Bonferroni family give α = 8.9e-4 per bound, ln(1/α) = 7.0.

| AC | Allowed harm probability per encounter (0.8·A/Σλ) | Runs per LS, zero harms | Runs per LS, 80 % power at 0.3·A |
|---|---|---|---|
| Pedestrian serious | 5.7e-9 | 1.2e9 | 4.0e9 |
| Pedestrian fatal | 5.7e-10 | 1.2e10 | 4.0e10 |
| Two-wheeler fatal | 2.0e-9 | 3.5e9 | 1.2e10 |
| Occupant serious | 8.9e-10 | 7.9e9 | 2.6e10 |
| Occupant fatal | 8.9e-11 | 7.9e10 | 2.6e11 |

Encounter LS only, one release: 3e11 runs (14 h) with zero harms, 1e12 runs (47 h) with power. The budget of 20 min × 2 cores × 3e6/s is 7.2e9 runs. At the 7e6/s per core I measured, it is still short by a factor of about 18 to 60.
Importance sampling does not rescue the *valid* bound: with a defensive share a = 0.1 the range term of empirical Bernstein is about 180/N, against 7/N for zero-failure Clopper–Pearson.

**b) Per-hour LS.** Zero hazardous behaviours in 20,000 h give λ^U = 3.5e-4/h (1.5e-4/h at plain 95 %). Multiplied by P(serious | HB) from my K2/K4/K5 runs:

| LS | P(serious per HB event) | λ^U·q relative to the **whole** A |
|---|---|---|
| LS-07 | 5.7e-5 | 1.6 × (recomputed with 13 bounds per AC) |
| LS-08 | 7.3e-5 | 1.0 × |
| LS-09 | 5.5e-5 | 0.8 × |
| LS-10 | 4.8e-4 | 13 × |

**c) Unknown term.** It is not defined. The natural form is λ_unclassified^U × P(harm | event). It fits a 10 % reserve only if P(serious | event) ≤ 6e-6 and P(fatal | event) ≤ 6e-7. With a mild 1e-3 it is about 140 times too large. In general **T·A ≥ 10·h̄·ln(1/α)** is needed (h̄ = harm probability per unclassified event). With h̄ = 0.01 that is 0.56; the SPEC has T·A = 4e-4.
The Good–Turing bound cannot replace it: with zero singletons in 1e5 encounters it is still 1.5e-2.

**d) Parameter corner.** 240 proving-ground runs over 13 LS are about 18 per LS. Inflation of q_serious at the pessimistic corner (z = 2.67, three parameters, q about 1.8e-7): n = 18: ×1,000 · n = 240: ×14 · n = 1,000: ×4 · n = 5,000: ×1.9. M6 tolerates a total factor of about 2.7. At q = 4e-9 (today's scale, z = 3.1) n = 240 gives ×59.

**e) Contradicting requirements.** R1.2 may have a total of 0.7·A, yet T7 must release it. Allowed inflation is 0.9/0.7 = 1.29, which is not reachable. No release is required to be ≤ 0.3·A, so M6 has no subject.

**f)** The "plausibility anchors" are violated by the values they support: serious sums to 5.0e-8 (anchor 4e-8), fatal to 4.5e-9 (anchor 3e-9).

**Fix: replace the numbers.**

SPEC §4, *Acceptance criteria*, values:
> Values in events per hour (`synthetic`): serious 1.6e-6 / 1.6e-6 / 0.8e-6, fatal 1.2e-7 / 1.1e-7 / 0.7e-7. **RX-1 scale = 100 × the real order of magnitude** (sums 4e-6 and 3e-7 against the anchors 4e-8 and 3e-9). The factor exists only so that exact bounds can be computed here. It says nothing about acceptable risk. Rates and exposures scale together: a result with T hours at this scale corresponds to 100·T hours at real scale.

SPEC §6:
> Pilot 5,000 h. Confirmatory drive 800,000 h (corresponds to 8e7 h at real scale, which no pre-release programme can drive; this is a result, and it is reported on the first page). Detection-distance parameters are estimated from ≥ 20,000 logged independent encounters per LS of the same drive, by the frozen analysis plan; the 240 proving-ground runs are used only for friction, latency and the twin offset.

SPEC §5, truth requirements:
> R1.0 violates pedestrian-serious by ≥ 3× mainly through LS-02. R1.1 without hidden factors ≤ 0.3·A for every criterion. R1.2 including hidden factors ≤ 0.3·A for every criterion.

Exact bound with fewer runs (PLAN contracts, `k_serious`, `k_fatal`):
> Thin with probability p/b, where b = supremum of the injury probability on the clipped parameter box of the LS; the bound is b × Clopper–Pearson(k, N). It stays exact. b is 0.38 for pedestrian-fatal and 0.0027 for occupant-fatal at 50 km/h (0.0075 with the closing speed of F3), so the occupant tiers need about 16 to 370 times fewer runs.

With eleven LS (F18) and 100 scaled counts per bound this is about 7e9 runs per release, about 10 to 20 min (`t10.py`). So change M11:
> M11: `make verify` (≤ 20 min) recomputes everything from stored counts and re-runs a 10 % sample with matching hashes; `make verify-full` (≤ 3 h) recomputes every run.

**Not verified by me:** I checked each bound separately, not a full programme with these numbers. Do a dry run of M6 with the new values before the metrics are frozen.

If the owner prefers real magnitudes: keep A, drop M6, and let every release end in "conditional acceptance, criterion not demonstrable before deployment". That is honest too, but then S2 can never show an accepted safe system.

## F2 · The script requires a false release, and M5 hides it (SPEC §1 S2, §2 M5, §5; PLAN T7 test)

- Truth requirement: R1.1 violates pedestrian-serious with the hidden factors. T7 test: "R1.1 released on the known part". So the showcase programme **releases an unsafe system by design**, while S2 says that it rejects unsafe ones.
- M5 excludes exactly this case ("with every relevant factor in the model"). So yes, **M5 as worded is a trick**, although an open one. M8 does not cover it: its pass condition is "computed", which cannot fail.
- A hard-coded release punishes good work. An agent who improves the surprise test until it finds H1 in the confirmatory drive breaks the T7 test.
- It is also inconsistent. If the unknown term is valid (true rate ≤ λ^U, harm ≤ h̄, surprise power ≥ π̄), hidden triggers can add more than 0.1·A only in ≤ 5 % of programmes. R1.1 can be released *and* unsafe only if h > h̄ or the surprise test is blind. SPEC must say which.

**Fix.** Replace M5 and M8:
> **M5a False release, total risk.** Share of replicate programmes that release a system whose **true total risk, hidden factors included,** exceeds any criterion. Worlds: true ratio 1.0, 1.2, 2 and 5 × A, and hidden triggers drawn inside the declared envelope (h ≤ h̄, surprise power ≥ π̄). Pass: 95 % Clopper–Pearson upper limit ≤ 5 % at **every** ratio, 5,000 replicates (≤ 224 false releases).
> **M5b False release outside the envelope.** Same share for hidden triggers with h > h̄ or power < π̄. No threshold. Reported beside M5a in every place where M5a is quoted, and in the first paragraph of the README.
> **M8 Blind zone is predicted correctly.** In ≥ 200 random hidden-trigger worlds (f log-uniform 1e-6 to 1e-2 per h, h log-uniform 1e-4 to 1) the observed release share lies inside the 99 % binomial interval of the predicted one, exp(−f·π·T), in each of five bins. The largest undetected risk contribution (95 %) is stated in units of A.

Closed form for the map: a trigger is missed if f·π ≤ 3/T and breaks the criterion if f·h ≥ A, so the blind zone is h ≥ π·T·A/3. With today's numbers: every trigger with P(serious) above 1.3e-4 per encounter.

T7 tests:
> R1.0 is rejected in ≥ 95 % of 200 seeds. The decisions for R1.1 and R1.2 are recorded, not asserted. If the unknown term or a credibility item is unmet, the outcome is "conditional acceptance" with named conditions (Cl. 12.4).

## F3 · K1 is physically wrong for LS-05 and LS-06 (SPEC §5)

Script `t2.py`.
1. **The ego vehicle has no length.** A collision counts only if the ego front arrives while the actor is in the zone. The usual left-turn crash (ego enters first and is hit) is missing. With a 4.8 m vehicle, LS-05-like collisions rise from 0.90 % to 5.2 % (×5.8). For the pedestrian case the factor is 1.8 (walking into the side).
2. **Severity ignores the other vehicle's speed.** `v_imp = vz` is the ego speed. Ego 20 km/h against 50 km/h: P(serious) 0.0051 instead of 0.0227 (×4.5).

Together the occupant risk of these LS is low by a factor of more than 20, on the unsafe side.

**Fix** (tested in `t9.py`: 0 sign errors in 3e6 cases):
```
L_e: new constant per LS: 0 for LS-01..04 (front impacts only, ASSUMPTION, stated in §9), 4.8 m for LS-05, LS-06
tz = t_e                      if t_b >= t_e
   = t_b + (v0 - vz)/a        otherwise; for a stop use vz = 0 (time of standstill, not +inf)
t_l = tz if L_e = 0 else tz + (W + L_e)/max(vz, 1)
coll = vz > 0 and tz <= t_out and t_l >= t_arr
g = max( s0 - v0 t_b - v0^2/(2a) , v0*max(t_arr - t_l, tz - t_out) )      (second term always)
v_imp = vz for ped and cyc ; sqrt(vz^2 + v_act^2) for occ_front_front
hb = coll or ( vz > 10/3.6 and t_arr - 2 < tz <= t_out )
```

## F4 · The hazardous-behaviour list breaks binding rule 1 (SPEC §3.1, §4)

HB-1 "does not yield" and HB-5 "insufficient deceleration" are the same vehicle behaviour: braking is missing, late or too weak. They differ only in the partner (crossing actor or object ahead), and that is the **situation**. "Yield" also presupposes someone with priority. HB-6 is defined by its cause (E/E), not by behaviour. This is the owner's own correction.

**Fix:**
> HB-1 missing, late or insufficient deceleration · HB-2 unintended or excessive deceleration · HB-3 unintended or excessive acceleration · HB-4 unintended or excessive lateral motion · HB-5 no, late or unsuitable minimal-risk condition (including standstill at an unsuitable place). Each HB has a measurable threshold (Cl. 6.1 b, p. 25). E/E causes of HB-1 to HB-5 are an interface to ISO 26262 with a reserve of 10 %, not a separate HB.

HE-5.1 and HE-5.2 become HE-1.5 and HE-1.6. HB-5 closes the gap in F8.

## F5 · Nature and twin share the same equations ("inverse crime") (SPEC §1 S2, §5; PLAN risk table)

Nature differs from the twin only by parameter values. Same kernels, same distribution families, same copula, same independent line variable. S2 then tests parameter estimation, not model credibility. S4 promises numbers for "tail models" and "simulator form", but no metric covers them.
The size matters. Replacing the normal tail of ln D by a Student-t with the same variance multiplies q_serious (`t6.py`):

| q_serious (normal tail) | t, 30 d.o.f. | t, 15 d.o.f. | t, 8 d.o.f. |
|---|---|---|---|
| 5.9e-8 | ×6 | ×25 | ×140 |
| 3.8e-9 | ×16 | ×116 | ×1,000 |

With n = 240, a Jarque–Bera test rejects the t with 15 d.o.f. in only 33 % of samples. Also, "relax the *world*, never the metric" lets the overseer tune the truth until the process passes.

**Fix.** Add to SPEC §5:
> (N3) In nature, ln D follows a Student-t with 15 degrees of freedom, D depends on v0 (rank correlation −0.2), and exposure factors are clustered per drive. The process is told only that model-form error may exist. The size of N3 is chosen by the overseer, hashed, and not given to T7.

Add metric and rule:
> **M13 Model form.** The verdict carries an envelope over ≥ 3 tail families that the data cannot reject. Pass: the envelope covers the true q in ≥ 90 % of LS × release cells.
> **Freeze.** The calibrated world is hashed before the first run of `rx1.process`. Every later change is a ruling, and its reason may not be a process result. M5, M6 and M8 run on ≥ 20 worlds drawn after the freeze, not only on the calibrated one.

---

# Majors

## F6 · Other kernel defects, with counterexamples (`t1.py`, `t2.py`, `t7.py`, `t9.py`)

Good news: g ≤ 0 ⇔ coll holds in K1 (0 errors in 4e6) and K5 (0 in 2e6). K2 is unimodal and monotone in t_r (0 multiple minima in 400).

| Defect | Counterexample | Fix |
|---|---|---|
| K1 margin jumps where the ego just stops | v0 10, s0 40, t_arr 1, v_act 1.5, W 2, t_sys 0.5, a 5: at D = 15.0 m g goes from 26.5 to 0.0. Of cases with 0 < g < 0.5, 46 % have no actor in the zone. Peaks-over-threshold is then biased (median estimate/truth 1.31 against 1.07 with a continuous margin) | F3 formula |
| K5 margin jumps and mixes m with s | s0 3, a_s 1.5, t_clear 0.8, a 6: jump 0 to 1.43 at t_ov = 1.79 s | `t_z = t_ov + v1/a` for a stop; `g = max(s0-d1-v1²/(2a), v1·(t_z - t_clear))` |
| K4 margin has an atom | 85 % of the mass sits at g = 1 (P(present) = 0.15), so the 10 % quantile is 1.0 and subset simulation stalls at level 1 | `g = max(m - y, -x5)`, x5 in m |
| K4 ignores v0 | a speed cap changes nothing in LS-10, LS-11 | LS-10: `v_imp = v0 + v_other`, LS-11: `\|v0 − v_other\|`; variable 4 becomes v_other |
| K3 divides by u and jumps at u = 0 | v_lead 8.000000 gives g = 60; 7.999999 gives 25 | `rem = min(s0, D') - u·t_sys` (identical for u > 0, difference < 3e-14); for u ≤ 0: `g = min(s0, D')` |
| K1 undefined | a = 0: NaN. v0 = 0 with D = s0: NaN | require lo > 0 for v0, a, v_act; a schema test |
| hb = coll in K3 | near misses are never HB, so the HB rate cannot be observed before a crash | `hb = g < 1 m` or required deceleration > 5 m/s² (thresholds are my proposal, ASSUMPTION) |
| K1 collisions with vz ≤ 10 km/h are not HB | 3.3 % of collisions have no HB, so the chain HB → harm loses them | `hb = coll or …` |

**Non-monotone in D.** In 20 % of the rows that can fail, the failing set of D is an inner interval: braking late turns a clean pass into a hit. Example: v0 12, s0 30, t_arr 2.7: collision only for 13.1 < D < 16.8 m. So bisection and "D low = worst corner" are invalid. The parameter corner is valid only if q is monotone in each parameter; test that, or take the maximum over the region.

**Speed cap.** The cap acts on v0 while s0, t_arr and t_vis stay fixed. In my broad sample a 30 km/h cap removes 5.2 % and **creates 2.3 %** collisions: s0 44, t_arr 3.74, D 6 passes at 50 km/h and hits at 27 km/h when capped. The direction is real, but occlusion must follow geometry. Replace variable 5 by a corner geometry, or state in §9 that t_vis is independent of speed and that the benefit of R1.1 in LS-02 is therefore only illustrative. Contracts say that the cap applies to K1/K3/K4 only; SPEC says "the LS". Applied to K5 it would cap s0, the distance. Align SPEC with contracts.

**Injury floor.** "Zero below 5 km/h" does not remove the logistic floor. A rear-end impact at 5.1 km/h gives P(serious) = 1.6e-3 and P(fatal) = 1.6e-4. In K2, 54 % of serious harm comes from v_imp < 20 km/h. Fix: `P' = (P(v) − P(0))/(1 − P(0))` for the occupant curves, labelled ASSUMPTION. The cyclist curve in LS-08 describes a car front hitting a cyclist, not a rider hitting a car's rear: label it.

## F7 · Truth calculation: right idea, four gaps (SPEC §5, PLAN T3)

1. **C is not enumerated.** T3 sums over factor states only. Required: Σ_F P(F) Σ_C P(C|F). With p_cap = 0.9 in my LS-02, q = 2.0e-3; treating the cap as always applied gives 1.1e-3 (44 % low). Text: *"enumerate F and, for each present factor with 0 < p_cap < 1, C; merge states with the same effective cap min(cap, cap_f)"*. There are up to 3^8 joint states.
2. **The line integral helps only for failures driven by variable 9.** In LS-01 with s0 ≥ 8 m, **one of 8,192 rows** (actor steps out inside the stopping distance) carried 82 % of the harm; relative SE 82 to 99 %, so ≥ 1e7 rows are needed for 2 %. Even without that region 1.3e5 to 4.6e5 rows per factor state are needed (measured 1.6e5 rows/s per core). Fix: stratify or tilt s0, allocate rows by P(F)·σ, and take the SE from ≥ 16 scrambled Sobol replicates, never from one run.
3. **M3 is weak for rare cells.** With few Monte Carlo collisions \|z\| ≤ 4 passes almost anything. Replace: *"Monte Carlo runs until ≥ 400 collisions (cap 2e9 runs); cells that hit the cap are compared in a world with noise × 1.5; ratio within ±10 % and \|z\| ≤ 4"*.
4. **Common-mode error.** `line_integral` and `run_mc` share one C kernel. The truth must also be reproduced through `kernels_ref.py` for ≥ 1 LS per kernel.

Hidden factors enter correctly through P(F). But C is drawn independently of D, while a novelty monitor and the detector fail together. Say so in §9, or give nature a p_cap that depends on D.

## F8 · Clause gaps (ISO 21448:2022, printed pages)

| Missing in SPEC §6 and T6 | Clause, page | Fix |
|---|---|---|
| Reasonably foreseeable misuse, direct and indirect (passengers, other road users, remote operator) | 7.1 a) p. 31; 7.3.4 p. 36–37; 8.3.5 p. 41; 10.1 b) p. 46 | misuse table and ≥ 2 TC from it |
| MRC and DDT fallback evaluated; behaviour outside the ODD and at ODD exit; no activation outside the ODD | 9.2 p. 43; 10.1 NOTE p. 46; 12.3 b) p. 53–54 | HB-5 (F4) and one HE "standstill in a live lane"; ODD-exit test cases |
| **Second acceptance condition**: no known scenario with unreasonable risk for specific road users; risk per individual vehicle | 6.5 NOTE 4 p. 31; 7.4 p. 37; 10.7 p. 49 | per-LS limit (F9) |
| S = 0 / C = 0 screening and measurable HB thresholds | 6.1 b) p. 25; 6.4 p. 29 | column in the HE table |
| Side effects of measures: a new speed cap or novelty trigger must go back through Cl. 6 and 7 | 8.3.1 p. 39; 9.3 NOTE 6 p. 44 | R1.1 and R1.2 have changed HB-2 rates in the parameters, and LS-07/08 are re-run |
| Outcome "conditional acceptance" | 12.4 p. 54 | third verdict value |
| Review of work products for completeness, correctness, consistency | 12.1 a) p. 52 | review record per work product |
| Field process defined **before** release; roles; immediate mitigation; context evolution | 13.1 p. 55; 13.3 c) p. 56; 13.4 p. 57 | in T6, with an evidence check |
| Rationale for the split between simulation, track and road | 11.3 p. 52; C.1 p. 125 | one paragraph in the Cl. 9 strategy |

## F9 · Verdict formula: valid in form, incomplete in content (SPEC §3.2, §4)

- A product of upper bounds with a union bound **is valid**. It becomes a statement about nature only if the parameter region of the twin takes its own share of α; write that down.
- **Too strict across criteria.** Release needs all six AC to pass (intersection–union), so 5 % per AC is enough. One family of 56 bounds wastes power.
- **P(E|HB) is missing.** λ is an HB rate, but K2 has no "follower present" and K5 no "pedestrian present". Only K4 has a presence variable.
- **Shared rates.** LS-07/08 share λ_HB2 and LS-10/11 share λ_HB4. Bound each once.
- **LS budgets are never used.** Rule 2 allocates budgets per LS, but the verdict tests only the sum. For per-hour LS, "equal protection per encounter" with λ = HB rate gives *more* budget to a release that misbehaves more often.
- **Reserve is ambiguous.** Is the 10 % for unknowns a cap on the unknown term or a second deduction?
- **Repeated attempts.** R1.0, R1.1, R1.2 are three chances at 5 %: up to 14 %.

**Replacement:**
> For each AC s: Σ_k λ_k^U · P(E|HB)_k^U · q_k,s^U + U_s ≤ 0.9·A_s **and** U_s ≤ 0.1·A_s, with U_s = λ_sur^U · h̄_s / π̄. (P(E|HB) = 1 in per-encounter mode.) λ_sur^U is the Poisson bound on encounters that fail the surprise test and have no assigned TC; h̄_s is the declared cap on harm per such encounter (pedestrian and two-wheeler 1e-2 / 1e-3, occupant 5e-3 / 5e-4, `ASSUMPTION`); π̄ is a lower bound on the power of the surprise test, measured with seeded anomalies.
> α = 5 % per AC and programme, spent as 1 % / 2 % / 2 % over at most three release attempts, divided over all bounds of that AC including one share per LS for the parameter region. No further correction across AC.
> LS budget b_k,s = 0.8·A_s·e_k/Σe_j, where e_k is the rate of the **operational situation** (measured, independent of the system), never the HB rate. Condition 2 (Cl. 7.4, 10.7): λ_k^U·P(E|HB)_k^U·q_k,s^U ≤ 3·b_k,s for every LS.

Replace "pessimistic corner" as the main route by a parametric bootstrap of ln q (at n = 240: ×5.9 instead of ×14; at n = 5,000: ×1.6 instead of ×1.9). Keep the corner as an executed alternative.

**The surprise test has no level.** 20,000 h are about 2.5e5 encounters. At 1 % per encounter that is 2,500 false surprises. With F1 it is 1e7 encounters, and U_s fits its reserve only with zero unexplained surprises. So fix, before the drive: per-encounter level about 1e-8 (0.1 false surprises expected), or a looser level with a triage rule whose error is counted in π̄. A strict level lowers the power, so M8 must use the measured π, not 1.

## F10 · Metrics that can pass without merit (SPEC §2)

| Metric | Problem | Replacement |
|---|---|---|
| M1, M2 | everything may be an "open item": 100 % for free | ≥ 90 % real work products; each open item has an owner and is a release condition; no open item may support a claim used in the verdict |
| M4 | coverage is tested at 95 %, but bounds are used near 99.6 to 99.9 %. At α = 8.9e-4, 2,000 replicates expect 1.8 misses and tolerate 3 × the nominal miss rate. `valid=False` is a free exit | test at the α used, ≥ 20,000 replicates; Poisson, Clopper–Pearson, scaled thinning, bounded-weight, Good–Turing must claim `valid=True`; report median upper/truth |
| M5, M6 shortcut | resampling binomials at a fixed q ignores parameter error, the dominant part. 50 full replicates with zero false releases only show ≤ 5.8 % | each replicate draws θ̂ and recomputes q(θ̂) from a response surface of ln q, checked against 200 full replicates on the smallest LS set |
| M5 | "≤ 5 %" as a point value passes a true 5.5 % rate in 27 % of cases | confidence rule in F2. M6: lower 95 % limit ≥ 80 % |
| M7 | the defect list is public, and the same tier writes checks and defects | 12 open and **6 sealed** defects written by an agent that has not seen `checks.py`, reported separately; false alarms ≤ 5 % over 200 clean seeds |
| M7, D6 | D6 "wet-marking friction missing from the twin" **is** N1, the normal state of the clean programme; "must pass on the clean programme" is then impossible | D6: "proving-ground result on wet markings ignored" |
| M9 | counts routes | add: each executed route states a case in which it fails |
| M12 | one haiku reader; a reader who is right 80 % of the time passes in 27 % of cases | questions written by someone other than the author; three readers, median ≥ 11 |

**Missing metric:**
> **M14 Field detection.** For H1 to H3 and a fleet of 100 vehicles × 4,000 h per year: median hours to alarm, and expected serious harms before the alarm ≤ 0.1. A miss is reported in the README.

## F11 · Truth can leak past the import test (SPEC §3.6, PLAN T3)

T3 stores nature and twin blocks in `rx1/params/`. Process code can `open()` that YAML without importing anything. `LSParams.hidden` and `factor_names` also travel with the block, and the content of `EncounterLog` is not specified.
**Fix:** nature YAML lives in `rx1/audit/world/`; `EncounterLog` has a fixed column list without hidden flags; taint test: *"change every nature parameter while `drive()` and `proving_ground()` return recorded data; all process output hashes stay identical"*.

## F12 · Plan: missing contracts, dependencies, owners (PLAN)

1. **Contracts cover only the kernels.** Before the fan-out add: `EncounterLog` (aggregated counts plus ≤ 1e5 sampled rows; 800,000 h is about 1e7 encounters, 1 GB if logged fully), `ProgrammeResult`, evidence JSON, work-product YAML with ID patterns, `Verdict` {accept, conditional, reject}.
2. **Dependencies.** T5 needs T4 (bounds) and, for P5, LS-02 parameters from T3 in the same wave. T3 needs LS, factor and TC definitions from T6 in the same wave. T4's module `unknown.py` needs the definition of U_s.
   Order: T0 → {T1, T2, T4} → {T6, T9} → T3 → T5 → T7 → T8.
3. **Two sources for TC regions:** T6 (work products) and T3 (params). Rule: the work-product YAML is the only source; `world.py` reads it.
4. **No owner:** `audit/scorecard.py`, `SCORECARD.md`, `evidence/`, the package `__init__.py` files, `tests/conftest.py`. T11 owns `/tools/` while T0 imports files there.
5. **Too big for one agent.** Split T3 into T3a (world, nature and twin API) and T3b (truth, calibration). Split T7 into T7a (Cl. 5–9 and credibility), T7b (Cl. 10–13), T7c (`checks.py`). Split T8 into T8a (routes), T8b (M5, M6, M8), T8c (defects, scorecard).
6. **Separation of knowledge.** T3b knows the truth; it must not implement or review T7 or write T8c.
7. **Tier.** T4 is the statistical base and contains own derivations: opus, or sonnet with an opus review that re-derives each bound. I checked the Good–Turing constant (1+√2), the two conservative-Bayesian mileages and P2 = 3.507e-5: correct. T9 on sonnet is fine for transcription, but `contradictions.yaml` needs an opus review.
8. **Missing tests:** sign of g ⇔ coll on 1e6 random cases per kernel; largest step of g on a fine line grid; numerical motion check also for K3 and K5; ΣP(F,C) = 1; p_fatal ≤ p_serious; cap never applied in K5; NaN scan at the clip limits.

## F13 · Missing alternative routes (SPEC §7 compared with R1 to R4)

M9 demands ≥ 3 routes for *each process step*, but §7 has no row for hazard identification, triggering conditions, dependence model, release argument or field monitoring. Add:

| Step | Add | Source |
|---|---|---|
| Validation target | **the standard's own chain** R_HB = A_H/(P_E|HB·P_C|E·P_S|C); TC-wise union bound | ISO C.2.1 p. 126–127; R1 (Putze) |
| Known risk | modular argument with sufficient conditions per component | ISO C.6.2, C.6.3.2 p. 153–154 |
| Acceptance criterion | GAMAB and ALARP (both named in 6.5 p. 30); QRN, which is what §4 actually uses | R1 (Warg, Kläs) |
| Hazards | HAZOP · STPA · HARA reuse | R2 §1a |
| Triggering conditions | inductive · deductive · falsification search · 2×2 causal contrast | R2 §1b, §2 |
| Dependence | independent · Gaussian copula · tail-dependent copula | course doc 03 |
| Coverage | 2-wise and 3-wise ODD coverage as adequacy, not probability | R3 §2 |
| Measures | fixed cap · novelty cap · dynamic risk assessment (SINADRA style) | R3 §4.4, R2 §5 |
| Monitoring | fixed Poisson · SPRT · e-process | R3 §4.2 |
| Release argument | GSN/CAE with defeaters · UL 4600 / AVSC claims review | R1 (c) |
| Regulation | AFGBV: time-to-collision ≥ 3 s, ≥ 3 parameter sets per hazardous scenario, as executable checks | R4 §2 |

---

# Minors

- **F14** §4: "share-free vehicle-level rate" is not defined. Text: "rate for one vehicle, before any split over LS".
- **F15** S1 to S4: add the sentence *"S2 holds only for worlds of the same family as RX-1; M13 measures how fast it degrades outside."* Rename "solved" to "**closed for RX-1**": R1 found no literature support for "solved".
- **F16** Factor probabilities (night, wet) are clustered per drive, so hours, not encounters, are the independent unit. Resample drives.
- **F17** CI installs unpinned packages and calls `knowledge/check_sources.py`, which does not exist until T9 merges. Pin versions and guard the step.
- **F18 Over-built, cut:** merge LS-03 into LS-01 (turning as a factor) and LS-06 into LS-05 (same kernel, direction as a factor): eleven LS, no HE loses its evidence; the SQLite search `kb.py` with its 12-question test (the pages have a search box); extreme value theory only as a shown failure case; the 21434 and 8800 interfaces as one table row each.
- **F19** PLAN rule 7 says that metrics do not change. Apply the changes above **now**, before any result exists, and record them as one dated ruling.

---

# Short answers to the nine questions

1. Definition: honest in wording, partly circular in practice (F2, F5). Gameable: M1, M2, M4, M7, M8, M9. Missing: model form (M13), field detection (M14).
2. Kernels: sign correct; margins discontinuous in K1, K4, K5; LS-05/06 physically wrong (F3, F6).
3. Feasibility: no, short by about 18 to 140 in runs and about 1,400 in T·A. Replacement numbers in F1.
4. Verdict: product and union bound valid; P(E|HB), α for the parameter region, attempts and the unknown term missing (F9).
5. Truth: correct once C is enumerated and s0 is stratified (F7).
6. M5: yes, a trick as worded; M8 cannot fail. New text in F2.
7. Clauses: misuse, MRC/ODD exit, the second acceptance condition, side effects of measures, conditional acceptance (F8).
8. Plan: contracts, order, splits (F12); cuts (F18).
9. Routes: F13.
