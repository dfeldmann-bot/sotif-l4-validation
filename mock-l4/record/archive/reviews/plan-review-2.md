Historical record. Later corrections: see journal and ledger.

# Scoped re-review of SPEC.md and PLAN.md version 2

Same reviewer · 2026-12-22 · commit `89e3d4b` · scripts `v2k.py`, `v2t.py`, `v2f.py`, `v2e.py` in this folder

## Verdict: READY WITH CHANGES (no blocker, 8 majors)

- **Start now:** T1, T2, T4, T9. The kernel equations are correct. Correct the T1 continuity test first (N7).
- **Before T3a, T6, T7, T8:** N1 to N6 and N8. All are text or signature changes.

Exposures, HB rates and LS-01 parameters are again my assumptions. I checked the parts, not a full programme.

---

## 1. Status of the earlier findings

| | Status | Remaining gap |
|---|---|---|
| F1 numbers | **fixed** | works only if the twin is fitted to drive data (N3) and unlisted conditions are very rare in the M6 worlds (N2) |
| F2 scripted release, M5, M8 | **fixed** | outcome rule missing (N1); M8 does not say that the prediction uses the measured π |
| F3 K1 length and speed | **fixed** | – |
| F4 HB-1 / HB-5 | **closed by owner decision** | The HB-1 threshold names "a road user with priority", which rule 1 forbids if read literally. Add to rule 1: *"A partner named in the threshold of HB-1 is part of its definition (owner's convention)."* |
| F5 same equations | **fixed** | – |
| F6 kernels | **fixed** | trivial: K3 for u ≤ 0 leaves out −x5 (section 2) |
| F7 truth | **fixed** | M3 numbers are wrong, and that was my error (N6) |
| F8 clauses | **fixed** | "ODD left without MRM" (second half of HB-7) has no HE. Give it one or list it (N4) |
| F9 verdict | **partly** | N1, N3, N5; π̄ needs its own share of α; λ^U must be clustered by drive, because N3 of the SPEC breaks the plain Poisson bound (`per_drive` is already in the log) |
| F10 metrics | **partly** | N2, N6 |
| F11 leaks | **mostly fixed** | `load_ls('nature', …)` sits in `rx1/world.py`, which process code imports. An import test cannot see a string argument. Move it to `rx1/audit/`, or test the call sites |
| F12 plan | **partly** | N8 |
| F13 routes | **mostly fixed** | no row for Clause 8 measures (fixed cap · novelty cap · ODD restriction · dynamic risk assessment, SINADRA style); ISO C.6.2/C.6.3.2 modular argument (p. 153–154) missing under "small probability / known risk" |

## 2. Kernels of version 2 (`v2t.py`)

| Kernel | Sign against the physical event | NaN | Largest step of g along variable 9, grid h → h/10 |
|---|---|---|---|
| K1, L_e = 0 | 0 errors in 1e6 | 0 | 2.53 → 0.79 |
| K1, L_e = 4.8 | 0 in 1e6 | 0 | 6.64 → 0.90 |
| K2 | closed-form minimum = dense grid in 1,500 cases (difference 0.0000) | – | 0.027 → 0.0027 |
| K3 | 0 in 1e6 | 0 | 0.050 → 0.0050 |
| K4 | by construction | – | 0.0012 → 0.00012; no atom any more |
| K5, with stop case | 0 in 1e6 | 0 | 0.76 → 0.24 |

All margins are continuous. K1 and K5 have a square-root cusp at the point of just stopping, so the step shrinks by √10, not by 10 (see N7).
K3 near u = 0 with x5 = 1: 24.94, 25.00, 25.00, 25.00: continuous. With x5 = −30 g jumps from 30 to 25; the sign is not affected. Optional: use `g = max(min(s0, D'), -x5)` for u ≤ 0 too.
Every K1 collision is now also an HB. The presence variable works in K2 to K5.

## 3. Feasibility with version 2 numbers (`v2f.py`, `v2e.py`)

**Unknown term U_s / A_s (limit 0.10)**, attempts 2 and 3 (α = 2 %; 11, 8 and 17 bounds per AC including U and π̄), T = 800,000 h:

| AC | π̄ = 0.95: k = 0 / 1 / 2 | π̄ = 0.8: k = 0 / 1 / 2 |
|---|---|---|
| Pedestrian serious | 0.052 / 0.070 / 0.086 | 0.062 / 0.084 / **0.103** |
| Pedestrian fatal | 0.069 / 0.094 / **0.115** | 0.082 / **0.112** / **0.137** |
| Two-wheeler serious | 0.049 / 0.068 / 0.083 | 0.059 / 0.080 / 0.099 |
| Two-wheeler fatal | 0.072 / 0.098 / **0.121** | 0.085 / **0.117** / **0.144** |
| Occupant serious | 0.055 / 0.074 / 0.091 | 0.066 / 0.088 / **0.108** |
| Occupant fatal | 0.063 / 0.085 / **0.104** | 0.075 / **0.101** / **0.123** |

- **k = 0 passes everywhere** for π̄ ≥ 0.8. In attempt 1 (1 %) it still passes, with at most 0.095.
- **k = 1 fails all three fatal criteria** at π̄ = 0.8. It passes only at π̄ = 0.95, which is unreachable, because the review alone is capped at 0.95.
- **k = 2 fails** the fatal criteria always.
- At π̄ = 0.5 every fatal criterion fails even with k = 0. Limit for k = 0: π̄ ≥ about 0.68 (two-wheeler fatal), 0.76 in attempt 1.

So the rule is in effect *zero reviewed unlisted conditions*. That is defensible, but SPEC should say it. To tolerate one finding at π̄ = 0.8, T must be ≥ 9.4e5 h.

**Twin runs with scaled thinning** (true risk 0.3·A, 100 scaled counts per bound, both tiers from one run set):

| LS | N | LS | N |
|---|---|---|---|
| LS-01 | 2.5e9 | LS-04 | 2.2e8 |
| LS-02 | 5.5e8 | LS-06 | 1.1e8 |
| LS-03 | 6.7e7 | LS-09 | 5.2e7 |
| LS-05, 07, 08, 10 | < 1e7 | **Sum per release** | **3.5e9** |

At the required 2e6/s per core: 14 min per release, 44 min for three. That fits `verify-full`; the 10 % sample fits `verify`. Count inflation is 1.33 (1.18 with 300 counts, 43 min per release).

**Total inflation.** M6 needs a factor of about 2.7 or less in total. The table shows the median and range of the tail-family envelope (normal, Student-t, generalised Pareto; best fits; 12 repeats each):

| Independent encounters | Nature normal | Nature t, 15 d.o.f. |
|---|---|---|
| 1,500 | 1.6 [0.5, 5.5] | 0.3 [0.0, 22] |
| 20,000 | 1.4 [1.0, 2.2] | 1.3 [0.9, 4.0] |
| 1,000,000 | 1.2 [1.0, 1.5] | 1.1 [0.8, 1.4] |

With about 1e6 encounters: 0.3 × 1.33 × 1.2 (parameters) × 1.2 (tail) + 0.08 ≈ 0.65: **M6 is reachable**. With pilot data only it is not (N3). The envelope of best fits can lie below the truth (0.8), so the bootstrap must run inside each tail family.

---

## 4. Majors in version 2

**N1 · No rule says when the outcome is `accept`, `conditional` or `reject`, and one open item makes `accept` impossible.** M1 allows up to 10 % open items and makes each one a release condition, so a programme with a single open item can never reach `accept`. HB-6 has no HE and no evidence here, so it is either such an item or an orphan. M5a and M6 also do not say which outcomes count as "release". Add to §4:
> `reject`: a point estimate violates (1) or (2), or a critical check fails. `accept`: (1) and (2) hold with their bounds and no check fails. `conditional`: otherwise. "Release" in M5a, M5b, M6 and M8 means `accept`. Items outside the scope of this mock (HB-6: ISO 26262, reserve 10 %) are interfaces, not open items.

**N2 · M6 counts systems that the rule must reject.** Two reasons.
(a) *Condition (2).* With e = 1.5 / 0.3 / 2 per hour, LS-02 may hold only 0.19·A. A system with 0.3·A, mostly in LS-02, has M6 power 0. That was my factor 3.
(b) *Unlisted conditions.* A harmless one (f = 1e-5/h, h = 1e-3, which is 0.6 % of A) gives about 6 reviewed findings and blocks the release every time. P(k = 0) ≥ 0.8 needs a total rate ≤ 3.5e-7/h.
> M6: true risk ≤ 0.3 × every A **and** ≤ 0.3 × the limit of condition (2) for every LS, and total rate of unlisted conditions ≤ 1e-7 per hour. Report the power for higher rates as a curve, without a threshold.

Truth requirement for R1.2: the same three limits.

**N3 · SPEC does not say which data fit the twin.** §6 fits distributions in the pilot (5,000 h) and then freezes the twin. LS-02 and LS-03 get about 1,500 encounters there. The parameter factor alone is then about ×2.8, and the tail envelope reaches ×5 to ×20. M6 fails.
> Frozen before the drive: estimators, families, exclusion rules, seeds. The numerical values are then estimated once from the confirmatory drive (all encounters, with `sample` and `extremes`). The pilot is used for planning only.

Also: HB-event LS see few events (1e-3/h gives 800). Keep their true share ≤ 3 % of A, or define HB thresholds that give ≥ 1e-2 per hour.

**N4 · Scope hole after the cut to ten LS.** Version 1 had HE-1.4 (restricted-view junction), HE-4.2 (cyclist alongside), HE-5.2 (slow cyclist ahead) and pedestrians while turning. They are gone, but the ODD is unchanged. Defect D3 ("encounter type unassigned") would then fire on the clean programme.
> §4: "In Musterstadt only the encounter types of this table occur; this is a property of the fictional world. Other HE found by HAZOP and STPA are recorded with the status `absent in this world`."

**N5 · LS-10 and the budget weights.**
(a) In LS-10 variable 0 is the speed of the *other* driver. The speed policy acts on variable 0 in K3, so an RX-1 speed cap would slow the human. The same applies to `beta` and N2. Text: *"LS-10: no cap, no beta, no N2; D and t_sys describe the human driver."*
(b) One standstill > 60 s meets several approaching vehicles (about 5 at 300 per hour), but K3 has one mover. Use λ_10 = HB-7 rate × mean number of approaching vehicles.
(c) e_k is undefined for continuous situations. If oncoming cars are counted as passed (60 per hour), LS-08 takes 84 % of the occupant budget, and LS-04 is limited to 0.07·A by condition (2). Define e_k for each LS in the work product, for example "oncoming traffic" as separate episodes, and freeze it with the budgets.

**N6 · Metrics M3, M4, M5a.**
- **M3:** 400 collisions mean a 5 % standard error, so ±10 % is only 2 sigma. Over 30 cells at least one failure is expected by chance with 75 % probability. This was my number. Replace: "≥ 1,600 collisions" (4 sigma).
- **M4** tests the exact bounds, but not the weakest link, the **composite** q^U (count bound × bootstrap × tail envelope). Add: "coverage of the composite q^U against nature's q, with N1 to N3 active, reported per LS". M13 tolerates 10 % misses while the verdict uses the same factor at about 99.8 %. So M5a is the deciding metric; say so.
- **M5a:** 20,000 programmes with a bootstrap in each cannot be computed directly. Name the shortcut: response surface of ln q(θ) per LS and tail family, checked against ≥ 200 full programmes.

**N7 · Surprise test and contracts look at the wrong end.** `EncounterLog.extremes` holds the *smallest* ln x9 residuals. For D (K1, K3) that is the dangerous side. In K2, K4 and K5 variable 9 is a reaction, correction or override time, and the dangerous side is the **largest**. Also, a worksite (H3) that opens the view late acts on y_open (variable 5), not on D. Then its π is close to 0 and it lies outside the envelope.
> `extremes`: the 2,000 encounters with the most dangerous standardised residual: smallest ln x9 for K1 and K3, largest for K2, K4 and K5; plus the 2,000 smallest residuals of g against the twin.

T1 test: "shrinks in proportion to the grid" fails for a **correct** K1 and K5. Replace: *"shrinks by at least a factor of 2.5 when the grid is ten times finer"*.

**N8 · Interfaces and order.**
- `run_programme(release, seed, attempt, defects, out)` has no `world` argument, but M5a, M6 and M8 need ≥ 20 worlds. Add `world=None`, passed on unread to `drive()` and `proving_ground()`.
- T3a takes LS, factor and TC definitions only from T6's YAML, yet both run in the same wave. Put that YAML (LS, factors, TC regions, e_k) into T0, or run T6 first.
- The schema of the evidence JSON is still missing in the contracts. T7c (checks) and T7b (writes evidence, calls checks) run in parallel and both depend on it.

## 5. Minors

- M14: the expected harm before the first reviewed surprise is h/π, whatever the frequency. Inside the envelope it is ≤ 0.013, so M14 passes by construction. A trigger that breaks A and escaped the drive has h/π ≥ 0.43 and always fails. Report the two groups separately.
- `coll == (g <= 0)` in T1 is true by definition now. Test against the physical event (moving, overlap in time, partner present) instead.
- §9 should name the main crash type that "front impacts only" excludes: the cyclist hit by the side of a right-turning vehicle (LS-03).
