# RX-1: a complete mock SOTIF programme with known truth

Design specification, version 2.7 · 2026-12-23 · plan: [PLAN.md](PLAN.md) · changes since version 1: [LEDGER.md](LEDGER.md), rulings R-01 to R-18

> **Added on 2026-12-24, after the results:** RX-1 is not closed. S1, S2 and S4 fail, S3 holds; see [SCORECARD.md](SCORECARD.md). The text below is the plan as it stood before the official run. Two of its sentences did not hold: that the result "proves the method in this world", and that M13 measures how it degrades outside (R-17).

RX-1 is a **fictional** SAE Level 4 robotaxi in the fictional city of Musterstadt. All system values are invented. Nothing here describes a real product or company.

## 1. What "SOTIF solved" means here

For a real vehicle nobody can observe the true risk, so nobody can prove that SOTIF is complete. ISO 21448 asks for the absence of *unreasonable* risk, not for completeness, and no source we found supports a claim of "solved". What can be closed, and tested, is the **method**. SOTIF is called **closed for RX-1** when all four hold:

| | Closure | Meaning |
|---|---|---|
| S1 | **Complete argument** | Every activity of Clauses 5–13 has a work product; every hazardous behaviour traces to evidence. |
| S2 | **True verdicts** | In a world whose true risk is known, and hidden from the process, safe releases are accepted and unsafe ones rejected at the stated confidence. |
| S3 | **Defects are caught** | Errors planted in argument, data and simulator are detected. |
| S4 | **Limits are numbers** | For what cannot be shown (hidden triggering conditions, tail model, simulator form) the blind spot is computed, reserved for, and watched in operation. |

S2 holds only for worlds of the same family as RX-1; M13 measures how it degrades outside. This proves the method in this world. It is **no evidence about any real vehicle**.

## 2. Success metrics (fixed before any result exists)

| ID | Metric | Pass if |
|---|---|---|
| M1 | Trace closure HB→HE→AC→LS→TC→target→evidence→claim | 100 % of links resolve, 0 orphans; ≥ 90 % real work products; every open item has an owner role and is a release condition; no open item supports the verdict |
| M2 | Paraphrased objectives of Cl. 5–13 with a work product | ≥ 90 % real, the rest open items as in M1 |
| M3 | Truth: line integration vs. brute force (until ≥ 1,600 collisions, cap 2·10⁹ runs; capped cells repeated in a noisier world) | ratio within ±10 % and \|z\| ≤ 4 for every LS and release; ≥ 1 LS per kernel also reproduced with the NumPy kernel |
| M4 | Bound validity at the confidence **actually used**, ≥ 20,000 replicates per ground-truth problem; Poisson, Clopper–Pearson, scaled thinning, bounded-weight and Good–Turing bounds must claim validity | coverage ≥ nominal − 3 binomial standard errors; median (bound / truth) reported; coverage of the **composite** q^U against nature's q (N1–N3 active) reported per LS |
| M5a | **False release, total risk**: share of replicate programmes that release a system whose true total risk, **hidden factors included**, exceeds any criterion; true ratios 1.0, 1.2, 2, 5; hidden triggers inside the declared envelope. "Release" = outcome `accept` | 95 % upper limit ≤ 5 % at every ratio, 5,000 replicates (response surface of ln q per LS and tail family, checked against ≥ 200 full programmes). This is the deciding metric |
| M5b | The same outside the envelope | no threshold; reported wherever M5a is quoted |
| M6 | Power: share of `accept` when true risk ≤ 0.3 × every A **and** ≤ 0.3 × the limit of condition (2) for every LS, and unlisted conditions occur at ≤ 1e-7 per hour in total | 95 % lower limit ≥ 80 %; power at higher rates shown as a curve |
| M7 | Planted defects found by the standard checks: 12 open (§8) and 6 sealed (written by an agent that has not seen the checks) | open ≥ 10, sealed reported separately with target ≥ 4; false alarms ≤ 5 % over 200 clean seeds |
| M8 | Blind zone predicted correctly: release share in ≥ 200 random hidden-trigger worlds vs. prediction with the *measured* power π | inside the 99 % binomial interval in each of five bins; largest undetected contribution stated in units of A |
| M9 | Alternatives per process step (§7) | ≥ 3 documented with sources; computational steps ≥ 2 executed on the same truth; each executed route has a shown failure case |
| M10 | Sources | 100 % with resolvable identifier and reading status; every unsourced number labelled |
| M11 | Reproducibility from a fresh clone | `make verify` ≤ 20 min on 2 cores: recompute everything from stored counts, re-run a 10 % sample with matching hashes; `make verify-full` ≤ 3 h recomputes all |
| M12 | Readability: three fresh readers with only the docs, 12 questions written by someone else | median ≥ 11 correct |
| M13 | Model form: the verdict carries an envelope over ≥ 3 tail families that the data cannot reject | envelope covers the true q in ≥ 90 % of LS × release cells |
| M14 | Field detection of hidden triggers H1–H3 by a fleet of 100 vehicles × 4,000 h per year | median hours to alarm; expected serious harms before the alarm ≤ 0.1; reported separately for triggers inside the envelope (should pass) and triggers that break A and escaped the drive (cannot pass); both go into the README |

A missed metric is reported as missed. Thresholds are not changed after results are seen.

## 3. Binding rules

1. A hazardous behaviour (HB) is vehicle-level and contains **no situation**. Hazardous event (HE) = HB × operational situation. A behaviour contains no outcome either: contact is never part of its definition. (Convention: the partner named in HB-1 and the object named in HB-5 are part of the definition.)
2. The risk budget is allocated per logical scenario (LS) by a safety rule (equal protection per encounter), **never by test cost or effort**.
3. A triggering condition (TC) is a region of the LS parameter space. It holds no budget.
4. Acceptance criteria (AC) are per harm class; one AC is shared by several HEs, one HE can feed several ACs.
5. Budgets, plans, estimators and pass criteria are frozen (hashed) before confirmatory data exist.
6. The process never reads the truth. Nature's parameters live in `rx1/audit/world/`; process code reaches nature only through `nature.drive()` and `nature.proving_ground()`, whose outputs carry no hidden flags. Enforced by an import test and a taint test.
7. The calibrated world is hashed before the first run of the process. A later change needs a ruling, and a process result is never an allowed reason. M5, M6 and M8 also run on ≥ 20 worlds drawn after the freeze.
8. Every number is `sourced` (with id), `derived`, `ASSUMPTION` or `synthetic`. ISO text is paraphrased with clause numbers. No employer or client information.
9. A probability is reported with estimate, bound, method, assumptions, and the detection floor for unexplored regions.
10. No verdict is scripted. Tests may assert that R1.0 is rejected in ≥ 95 % of seeds; the decisions on R1.1 and R1.2 are recorded, whatever they are.

## 4. RX-1 in brief

- **Function:** driverless passenger transport. **ODD:** Musterstadt, roads ≤ 50 km/h, day/dusk/night, dry/wet; not snow, ice, dense fog, rain > 7 mm/h, flooded or unmapped roads. Technical supervision by remote operators, who release manoeuvres and do not steer.
- **Architecture:** camera, lidar, radar → perception → prediction → planning → control; ODD monitor; novelty monitor; minimal-risk manoeuvre (MRM).

**The scale.** RX-1 uses rates **100 × larger than realistic**. Reason: exact bounds on real-size risks need more simulation and road hours than any pre-release programme has. Rates scale together, so a result with T hours here corresponds to 100·T hours at real scale. Every page that shows an RX-1 number states this. It says nothing about acceptable risk.

| HB | Behaviour (vehicle level) | Measurable threshold |
|---|---|---|
| HB-1 | Does not yield | is in the path of a road user with priority at any time between 2 s before that road user arrives and the moment he has left it |
| HB-2 | Unintended braking | deceleration > 4 m/s² without an object that requires it |
| HB-3 | Unintended acceleration | leaves standstill, or accelerates > 1 m/s², although the specified behaviour is not to (by a wrong plan or against the plan) |
| HB-4 | Unintended steering | leaves the planned path by more than 0.5 m (the event starts when 0.5 m is reached) |
| HB-5 | Insufficient deceleration | gap to an object ahead < 1 m, or > 5 m/s² required |
| HB-6 | Loss of braking, steering or propulsion | commanded function unavailable; E/E causes go to ISO 26262, 10 % of each A reserved |
| HB-7 | No, late or unsuitable minimal-risk condition | standstill in a live lane that traffic does not cause, or ODD left without MRM (60 s is a service target of supervision, not a threshold) |

| HE | HB × operational situation | Harm group | LS (kernel) | Mode |
|---|---|---|---|---|
| HE-1.1 | HB-1 × pedestrian about to cross at a zebra crossing | pedestrian | LS-01 clear view, LS-02 emerging from occlusion (K1) | encounter |
| HE-1.2 | HB-1 × cyclist going straight, RX-1 turning right | two-wheeler | LS-03 (K1) | encounter |
| HE-1.3 | HB-1 × oncoming vehicle at an unprotected left turn | occupant | LS-04 (K1) | encounter |
| HE-2.1 | HB-2 × car following | occupant | LS-05 (K2) | HB event |
| HE-2.2 | HB-2 × two-wheeler following | two-wheeler | LS-06 (K2) | HB event |
| HE-3.1 | HB-3 × standing at a crossing in use | pedestrian | LS-07 (K5) | HB event |
| HE-4.1 | HB-4 × oncoming traffic, no median | occupant | LS-08 (K4) | HB event |
| HE-5.1 | HB-5 × stationary queue end | occupant | LS-09 (K3) | encounter |
| HE-7.1 | HB-7 × standstill in a live lane, traffic from behind | occupant | LS-10 (K3, the approaching driver is the mover) | HB event |

LS-05/06 share the rate of HB-2; each HB rate is bounded once. LS-10: variable 0, D and t_sys describe the *human* driver who approaches the standing RX-1, so no speed cap, no `beta` and no N2 apply there; λ_10 = rate of HB-7 × mean number of approaching vehicles per standstill.

In Musterstadt only the encounter types of this table occur; that is stipulated for the fictional world. Other hazardous events found by HAZOP and STPA are physically possible; they are recorded as `absent in this world (stipulated)`, and the claim names them as not covered. An encounter has one partner; several partners in conflict are several encounters, a group walking together is one partner with a longer corridor. HB-6 (ISO 26262) is an interface with a 10 % reserve, not an open item. "ODD left without MRM" is covered by ODD-exit tests in Clause 10.

- **Acceptance criteria** (events per hour for one vehicle, before any split; `synthetic`, RX-1 scale): serious = MAIS3+ or fatal: pedestrian 1.6e-6, two-wheeler 1.6e-6, occupant 0.8e-6; fatal: 1.2e-7, 1.1e-7, 0.7e-7. Divided by 100 the sums are 4e-8 and 3e-9 per hour, the order proposed by Kröger (2025); the indicative aggregate in a footnote of Regulation (EU) 2022/1426, Annex II 7.1.1 is 1e-7 fatalities per hour.
- **Reserves:** at most 10 % of each A for unknown scenarios, 10 % for HB-6.

### Verdict
For each AC s, both must hold:
```
(1)  sum_k  lam_k^U * q_k,s^U  +  U_s  <=  0.9 * A_s     and     U_s <= 0.1 * A_s
(2)  lam_k^U * q_k,s^U  <=  3 * b_k,s   for every LS k          (no road-user group carries concentrated risk)
```
- λ_k = encounters per hour, or HB events per hour; q_k,s = probability of harm s per encounter or HB event (exposure of a partner is inside q through the presence variable).
- q^U = scaled Clopper–Pearson bound at the estimated parameters × parameter-uncertainty factor (bootstrap or delta method for ln q) and × tail-family envelope factor: all three families are fitted and kept, the largest q counts. A goodness-of-fit test is only a check; if it rejects every family, the step fails.
- No credit for the novelty-triggered cap in q^U: detector and novelty monitor can fail together. Its benefit is reported separately.
- U_s = λ_unl^U · h̄_s / π̄: λ_unl^U is the Poisson bound on *reviewed* surprises with an unlisted condition; h̄_s the declared cap on harm per such encounter (pedestrian and two-wheeler 1e-2 serious, 1e-3 fatal; occupant 5e-3, 5e-4; `ASSUMPTION`: it holds for conditions that leave detection partly working. A condition that blinds detection exceeds it, by a factor of 2 to 13 for pedestrians between 30 and 50 km/h; every verdict therefore also reports U_s for blind detection); π̄ a lower bound on the power of surprise test plus review, measured with seeded anomalies whose kinds, size distribution and number are frozen with the plan. The claim covers only conditions of at least that size.
- Budget b_k,s = 0.8·A_s·e_k/Σe_j with e_k the rate of the **operational situation** in separate episodes per hour for a reference vehicle that drives with the traffic (independent of the system), defined for each LS in the work products and frozen with the budgets.
- Error rate: 5 % per AC and programme, spent as 1 % / 2 % / 2 % over at most three release attempts, divided over all bounds of that AC (rates, q bounds, parameter regions, unlisted rate, π̄). Rates are bounded with drives as the independent unit (clustered exposure). No correction across ACs, because all six must pass.
- Outcomes: `reject` if a point estimate violates (1) or (2) or a critical check fails; `accept` if (1) and (2) hold with their bounds and no check fails; `conditional` (named conditions, Cl. 12.4) otherwise. This is the **risk outcome**, which the metrics compare with the truth. The **release recommendation** adds what the mock cannot do (tests with hardware, a track or people; a human assessor); it is therefore never better than `conditional` here (R-08).
- Consequence, stated openly: with 800,000 h the fatal criteria tolerate **no** reviewed unlisted condition. One find means: back to Clause 7. "Unlisted" always refers to the list of conditions frozen before the drive. After a find λ_unl comes only from hours driven after the new freeze; every release has its own drive.

## 5. The mock world

One parameter block per LS (`rx1.contracts.LSParams`), same structure for nature, twin and every release.

- **Factors** f = 0…7 (binary): `p_on`, `p_off`, `parent`: a small Bayesian network. Each factor multiplies variables: `mult[f][i]`.
- **Variables** i = 0…9 from standard normals after `chol` (Gaussian copula): const, normal, lognormal, uniform; then multipliers; then clipping to `[lo, hi]`. Variable 9 is the **line variable**: independent u, passed through a monotone table `line_z(u)` (identity = normal tail; other tables give Student-t or other tails), then value = p1·exp(p2·z).
- In K1 and K3, D is multiplied by (v0/10)^`beta` after v0 is capped.
- **Speed policy** (K1, K3, K4 only; acts on variable 0): `cap` always, `cap_f[f]` when factor f is present **and recognised** (independent event C_f with probability `p_cap[f]`).
- lo > 0 for every speed, deceleration, distance and duration.

### Kernels
Common: `coll = (g <= 0)`. x5 is a presence score where stated (partner present if x5 > 0; a constant 0 is rejected). D is clipped before and after `beta`.

**K1 crossing.** 0 v0 · 1 s0 distance to the conflict zone at encounter start · 2 t_arr actor enters the corridor · 3 v_act · 4 W corridor width (LS-01…03: width of RX-1 plus length of the partner) · 5 y_open lateral distance over which the actor is visible (large = clear view) · 6 t_sys · 7 a · 8 age · 9 D. Constants: `L_e` = 0 (LS-01…03: front impacts only, `ASSUMPTION`) or 4.8 m (LS-04); `L_p` = 0 (LS-01…03) or 4.5 m (LS-04). RX-1 always brakes when it detects the partner, also if driving on would clear the zone in time (known insufficiency FI-18).
```
t_vis = max(0, t_arr - y_open/v_act)
t_b = max(t_vis, max(0, (s0-D)/v0)) + t_sys ;  t_e = s0/v0 ;  t_out = t_arr + (W + L_p)/v_act
if t_b >= t_e:  vz = v0, tz = t_e
else:           r = v0^2 - 2a(s0 - v0 t_b);  vz = sqrt(max(r,0));  tz = t_b + (v0 - vz)/a
t_l = tz if L_e == 0 else tz + (W + L_e)/max(vz, 1)
g1 = s0 - v0 t_b - v0^2/(2a)                      # <= 0: RX-1 enters the zone
g  = max( g1 ,  v0*max(t_arr - t_l, tz - t_out) )
v_imp = sqrt(vz^2 + v_act^2)                      # closing speed at right angles
hb = g1 <= 0 and t_arr - 2 < t_l and tz <= t_out     # with L_e = 0 only the front of RX-1 counts
```
With L_e > 0 (left turn) RX-1 brakes only until its front reaches the zone; once inside it clears the zone at vz, at least 1 m/s, and does not stop there (driving rule, R-04).

**K2 rear-end after unintended braking.** 0 v · 1 h time gap · 2 a_e · 3 T_b · 5 x5 follower present · 6 a_f · 8 age · 9 t_r. Ego brakes at a_e for min(T_b, v/a_e), then keeps its speed; follower keeps v until t_r, then brakes at a_f to standstill. gap(t) = h·v + x_ego(t) − x_follower(t), computed without contact. `g = max(min_{t≥0} gap(t), −x5)`; v_imp = v_follower − v_ego at the first time gap = 0; hb = true.
**K3 obstacle ahead.** (`hb_event` = true for LS-10: the event is the standstill of RX-1, so hb = true in every row; v_lead may be 0.) 0 v0 · 1 s0 · 2 v_lead · 3 D_sight · 5 x5 mover present · 6 t_sys · 7 a · 8 age · 9 D.
```
u = v0 - v_lead ;  D' = min(D, D_sight) ;  rem = min(s0, D') - u*t_sys
u <= 0: g = max(min(s0, D'), -x5), v_imp = 0, hb = hb_event
u > 0 : g = max(rem - u^2/(2a), -x5) ; v_imp = u if rem <= 0 else sqrt(max(0, u^2 - 2a*rem)) ; hb = hb_event or (x5 > 0 and (g < 1 or u^2 > 10*max(rem, 1e-9)))
```
**K4 lateral departure.** 0 v0 · 1 m lateral margin · 2 v_lat · 3 a_lat · 4 v_other · 5 x5 oncoming present · 8 age · 9 t_c time from the moment RX-1 is 0.5 m off its path. `y = 0.5 + v_lat*t_c + v_lat^2/(2 a_lat)`; `g = max(m - y, -x5)`; v_imp = v0 + v_other; hb = true.
**K5 false start.** 0 s0 · 1 a_s · 2 t_clear · 5 x5 pedestrian present · 7 a · 8 age · 9 t_ov override time.
```
d1 = a_s t_ov^2/2 ; v1 = a_s t_ov
if d1 >= s0: vz = sqrt(2 a_s s0), tz = sqrt(2 s0/a_s)
else: r = v1^2 - 2a(s0 - d1);  vz = sqrt(max(r,0));  tz = t_ov + (v1 - vz)/a
g = max( s0 - d1 - v1^2/(2a), v1*(tz - t_clear), -x5 ) ;  v_imp = vz ;  hb = true
```
Harm is zero unless coll. K2 needs lo[2] ≥ 4 m/s² (threshold of HB-2).

### Injury model
P(v) = 1/(1+exp(−(a + b·v + c·age))). **Pedestrian, two-wheeler** (v in km/h; zero below 5 km/h, `ASSUMPTION`), Lubbe, Wu & Jeppsson 2022, Tables 2–3: ped serious (−6.190, 0.078, 0.038), fatal (−10.204, 0.099, 0.053); cyc serious (−7.467, 0.079, 0.047), fatal (−10.674, 0.100, 0.053). The curves are functions of closing speed, taken here as the vector sum of both speeds in K1 (`ASSUMPTION`: the definition in the paper was not checked), and describe car-front impacts; use for LS-06 is an `ASSUMPTION`. **Occupant**: Δv = v_imp/2 (`ASSUMPTION`), in mph, capped at 40; NHTSA DOT HS 813 219: rear serious (−8.0329, .1793), rear fatal (−12.1982, .2255), front serious (−6.9774, .1620), front fatal (−9.0422, .1571), no age term; floor removed by P' = (P(Δv) − P(0))/(1 − P(0)) (`ASSUMPTION`). Frontal curves are also used where one car hits the side of the other (most contacts in LS-04, `ASSUMPTION`). Two occupants: OCC_REAR_FRONT 1 − (1−P'_rear)(1−P'_front); OCC_FRONT_FRONT 1 − (1−P'_front)².

### Nature, twin, releases
- **Nature** differs from the twin's initial assumptions by: N1 lower friction on wet road markings (LS-01, 02); N2 detection distance 6 % shorter; N3 model form: Student-t tail of ln D (same variance), D depends on speed (`beta` ≠ 0), exposure clustered per drive; and three **hidden triggering conditions**: H1 low sun or lamp glare on wet road, H2 pedestrian with a bulky or unusual object, H3 temporary worksite crossing. The size of N3 and H1–H3 is chosen by the truth owner, hashed, and not given to the process authors. The process is told only that model-form errors and unlisted conditions may exist.
- **Twin** = the team's simulator: same kernels, parameters estimated from logs and proving ground.
- **Releases:** R1.0 first candidate; R1.1 after Clause 8 measures (occlusion-aware speed, wet-crossing cap; both raise the HB-2 rate slightly); R1.2 after field findings (measures against the unlisted conditions actually found, plus novelty-triggered cap).
- **Truth requirements** (checked by the audit only): R1.0 ≥ 3 × pedestrian-serious, mainly LS-02; R1.1 ≤ 0.3 × every A without hidden factors and > 1 × pedestrian-serious with them; R1.2 meets the three M6 limits including hidden factors. H1 and H2 occur often enough to be met in the confirmatory drive (≥ 5 expected events each); H3 is so rare (≤ 1e-7 per hour) that it stays undetected, and so small that it does not break A. LS that count HB events hold ≤ 3 % of any A.

## 6. Process (what "the team" does)

| Clause | Activity in the mock |
|---|---|
| 5 | Function, ODD, architecture, known limitations, MRM and technical supervision concept |
| 6 | HAZOP **and** STPA compared; S/C screening; HE; AC; foreseeable misuse |
| 7 | TC by inductive list, deductive trace and search; causal effect and 2×2 interaction; acceptability of the response (condition 2) |
| 8 | Measures, their side effects fed back through Cl. 6–7; ODD and speed restrictions; hand-over to supervision |
| 9 | Strategy: rationale for simulation / track / road; pilot 5,000 h; exposure; distributions and copula; budgets; surprise-test level; frozen plan (estimators, tail families, exclusion rules, seeds). **The pilot is for planning only; the numerical values of the twin used in the verdict are estimated once, with the frozen estimators, from the confirmatory drive.** Annex C.1 credibility with 240 paired proving-ground runs (friction, latency, twin offset): half of them correct the twin, the other half test equivalence within frozen limits |
| 10 | Every TC × LS at region corners; sensing, planning, actuation, integrated; ODD exit; misuse cases; AFGBV Annex 1 checks (time to collision, ≥ 3 parameter sets per hazardous scenario) |
| 11 | Random simulation with the frozen twin; confirmatory drive 800,000 h (= 8·10⁷ h at real scale, which no pre-release programme can drive: reported on the first page); surprise test with review; discovery log |
| 12 | Verdict per AC; defeater log; assurance case; review record of the work products |
| 13 | Field process defined before release: indicators, e-processes, surprise review, roles, immediate mitigation; Cl. 8 loop |

**Surprise test:** residual of the line variable, and of the margin g, against the twin **as frozen before the drive** for the same encounter (a frequent unlisted condition cannot hide by widening the spread that it is compared with); residuals below a frozen level are reviewed; a review sees an unlisted condition with probability 0.95 if there is one. Reviews without an unlisted condition cost effort, not budget. The test covers the encounter scenarios (LS-01 to LS-04, LS-09); its power is the lowest over scenarios and kinds of seeds in a harm group. An unlisted condition that causes more hazardous behaviours is already in the measured rate; one that only makes the harm after the behaviour worse is not covered (R-09).

## 7. Alternative routes (documented; *italic* = executed and scored against truth)

| Step | Routes |
|---|---|
| Hazards | *HAZOP* · *STPA* · HARA reuse · LLM-assisted |
| Triggering conditions | *inductive* · deductive · *falsification search* · *2×2 causal contrast* · data mining |
| Acceptance criterion | *positive risk balance* · *MEM* · *absolute value* · GAMAB · ALARP · quantitative risk norm (used in §4) · *reference-driver preventability* |
| Validation target | *zero-failure Poisson* · *k-failure* · *SPRT* · *Bayesian, flat prior* · *Bayesian, prior from the twin* · *conservative Bayesian* · *Annex C.2 chain R_HB* · *TC-wise union bound* |
| Small probability | *crude MC* · *IS with one design point* · *IS with several design points* · *defensive IS with CLT and with bounded weights* · *stratified IS + MC* · *subset simulation* · *extreme value (shown failure case)* |
| Known risk, structure | *sum over LS* (used in §4) · *modular argument with sufficient conditions per component (Annex C.6)* · *TC-wise sum* |
| Measures (Cl. 8) | *fixed speed cap* · *novelty-triggered cap* · *ODD restriction* · dynamic risk assessment (SINADRA style) |
| Dependence | *independent* · *Gaussian copula* · *tail-dependent copula* |
| Budget split | *equal protection* · *proportional to human* · *equal split* |
| Unknowns | *reviewed surprise rate* · *Good–Turing with a valid bound* · *Chao1* · *capture–recapture* |
| Simulator credibility | *naive* · *parameter corner* · *parametric bootstrap* · *control variate* |
| Coverage | *2-wise and 3-wise ODD coverage* · parameter-space coverage · data coverage |
| Update carry-over | *full reset* · *"not worse than" prior* · *impact analysis* |
| Monitoring | *fixed Poisson test* · *SPRT* · *e-process* |
| Release argument | *claims–evidence with defeaters* · UL 4600 / AVSC review · Dempster–Shafer (counter-example only) |

Score (changed by R-14): one published rule per kind of route (release rule, bound, criterion, finder, measure, split, argument), computed from the numbers; effort (runs × 10 s nominal, hours), which planted defects it misses, one shown failure case.

## 8. Planted defects (open list for M7)

D1 HE without a criterion · D2 LS overlap (double-counted exposure) · D3 LS gap (encounter type unassigned) · D4 exposure from an unrepresentative route · D5 twin detection distance optimistic by 15 % · D6 proving-ground result on wet markings ignored · D7 importance-sampling proposal misses a second failure region · D8 plan changed after data were seen · D9 evidence taken from the previous release · D10 frames counted as independent encounters · D11 fatal and serious curves swapped · D12 surprises reported but not reviewed.
A defect counts as detected only if a named automatic check of the standard process fails; the check must pass on the clean programme.

## 9. Known limits, stated up front

Closed-form encounters; no traffic interaction; no learning component; perception is a distribution, not a network; recognition events C are independent of D, while in reality novelty monitor and detector can fail together; visibility of an emerging actor does not depend on the ego position; a turning RX-1 never stops inside the conflict zone (R-04; if it did, collisions in left turns would rise by a factor between 1.2 and 3.3, depending on the block); in K1 a later detection can avoid a collision, because RX-1 then passes first, so corners of a parameter region and one-sided shifts are not bounds there; only front impacts count for pedestrians and cyclists, so the main right-turn crash type (cyclist hit by the side of the vehicle) is **not** covered; benchmarks, exposures and caps h̄ are synthetic, and the bound on unknown risk is only as good as h̄; harm to unbelted or standing passengers through braking alone is not computed; hazardous events that are stipulated as absent are not covered; the drive of the mock has no safety driver who intervenes and no road user who is never detected and therefore never logged; HAZOP, STPA and TC lists are illustrative.
