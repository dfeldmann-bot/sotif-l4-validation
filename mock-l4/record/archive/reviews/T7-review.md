Historical record. Later corrections: see journal and ledger.

# T7 review: process code before the official run

Reviewed: `<work>/wt/T7/mock-l4/rx1/process/*.py` with SPEC 2.6, LEDGER R-01 to R-11, cl09, cl10, cl12 (cl07 and cl08 where these point to them). Toy worlds only; seed 1 never used; `rx1/audit/` not opened. Scripts and raw numbers: `/tmp/t7rev/` (temporary).

**State reviewed:** the files as committed at b5ac72b (`strategy.py` 14,604 bytes, `credibility.py` 57,450 bytes). At 04:29 on 2026-12-23, after my last run of the process code, both files were changed in the working tree, and ruling R-12 already answers a draft of this report. **Those changes are not reviewed.** Every number below belongs to the old state; line numbers too.

**Verdict: not ready. 2 Critical, 7 Major, 9 Minor.** The statistics hold: no bound on q that I tested was too small. The errors sit in the rules between the numbers and the outcome. The most important fixes (C1, C2, M1, M2, M3) are a few lines each, but C1, M2, M5 and M6 need a ruling first, because each one can change the official outcome.

## Critical

### C1. A condition found in the field is left out of VT-18, so R1.2 can be accepted against cl09
- `unknown.py:45` skips every factor that cl06 calls `reserved`. Findings live exactly there. `verdict.py:65` therefore never sees them.
- cl09 VT-18: every listed factor is present in at least 100 encounters of the drive **or** commanded on the proving ground. R-03: a finding is a listed factor from the next release on. `credibility.cases` (856) never commands one.
- Evidence (toy world, hidden condition with 6e-5 per encounter in LS-01, seed 810001): R1.1 `reject` with 39 finds; R1.2 **`accept`** with no condition. The listed condition was met 40 times in LS-01 and 0 times in LS-02. EV-exposure does not name it. Its size in LS-02 is the number from the drive before, without uncertainty.
- By the words of cl09 the outcome is `conditional`. The official R1.2 takes this path whenever R1.1 finds something rare.
- Change: count the entries of `plan["conditions"]["findings"]` too (extremes and sample, as `_finding` does) and pass them to `targets`. Then decide **before the run**: (a) stage the found condition on the proving ground, or (b) a ruling that exempts it with a reason. Without (a) or (b), R1.2 cannot be accepted after a rare find.

### C2. Routes that do not represent the operation do not touch the outcome
- cl12, defeater DF-02, status `decided by evidence`: if the named result goes the wrong way, the outcome is not `accept`. `unknown.py:52` writes the shares of night and wet road beside the trip plan. Nothing reads them (`routes` occurs once in the process code).
- Evidence (toy world, seed 890002): drive with 12 % night and 10 % wet road, trip plan 30 % and 20 %. Outcome **`accept`**, no condition, no line in the recommendation. The risk is computed for the wrong mix, on the unsafe side.
- The official world draws the shares correctly as far as I can see from the interface, so the official verdict is not expected to be hit. The rule is still missing, and planted defect D4 aims at it. If T7c covers it, the result must also reach `verdict.decide`.
- Change: test each share against the trip plan with a frozen limit (cl09 gives none, so it needs one). Outside: a named condition or a failed check. District and hour are not in the log; say so in EV-exposure.

## Major

### M1. NaN and missing tests lead to `accept`
- `verdict.py:36-38` asks "value > limit". With NaN that is False, so nothing is violated. I set one value to NaN in the author's own `inputs()`: q^U of LS-02, rate of LS-04, U of pedestrian-fatal. Outcome three times **`accept`**. `strategy.rounded` then writes NaN as text, so `allow_nan=False` does not stop it either.
- `run.py:159` collects tests whose result is `failed`. A test of `plan["tests"]["executed"]` without a result passes silently.
- I found no way to reach either state in 8 complete and 34 partial toy programmes; in the run that I checked, every executed test had a result. Hence Major.
- Change: `not (value <= limit)`; require finite, positive bounds and rates; fail the evidence check if an executed test has no result.

### M2. TEST-101 passes although its pass rule is not met
- cl10: every combination of factors that occurs in the drive has its own estimate of D; none is only extrapolated. `known.py:257-278` compares only combinations with 30 or more rows and returns `passed`.
- Evidence (mild toy world, outcome `accept`): combinations below 30 rows: LS-04 11 of 27, LS-09 6 of 18, LS-01 1 of 32, LS-03 1 of 24, all counted in the sample only.
- TEST-101 is an executed test, so by the words of cl12 this is a failed critical check and `reject`. No drive can meet the rule literally. That is a case for a ruling like R-11, not for a silent reading in the code.

### M3. The file with the decision rules is not in the plan hash
- `strategy.py:35-37`: `run.py` is missing. It holds the gate rule, the list of critical facts, the filter for failed tests, `SISTERS`, `way_on` and the planning size of findings. Also missing: `trace.py` (encounter rule, critical check 3) and `nature.py` (number of extremes, review look-up). The report says that the process code is among the 28 files; `run.py` is not.
- `mode`, `gate_rule` and the use of another `world` are not in the plan. Only `mode` is in the evidence (EV-random).
- Change: add the three files; put mode, gate rule and "official world yes/no" into the plan; record numpy and scipy versions.

### M4. The row method can miss harm without saying so, and no check compares it with the simulation
- Details in the table below. In my main toy world LS-04 is **13 % too low** (z = -5.5 with a claimed error of 1.7 %; brute force 8.8e8 runs, 3,784 collisions). In world A it is **26 % too low** (z = -4.9, claimed 4.6 %). In strong world B: LS-04 -79 %, LS-01 -32 %, LS-05 -35 %.
- Where: about half of the harm is missing at v0 > 7.2 m/s, at s0 < 13 m, and where the oncoming vehicle arrives 3 to 7 s after RX-1 would reach the zone (RX-1 creeps through it). Rows are kept only where the planning blocks saw harm (`credibility.py:669-673`), so the error bar cannot see the rest.
- `unknown.py:95` stores `z_against_line_integral`. Nothing uses it.
- Effect in the official run: q^U is **safe**, because its count comes from `run_mc`. The point estimates (they decide `reject`), the choice of the deciding family, the parameter factor, TEST-901 and all contributions come from the rows.
- Effect in replicate mode (M5, M6, M8): the count itself comes from the rows. The seed is fixed (`credibility.py:654`), so the error is the same in every replicate and does not average out.
- Change: freeze a rule now, for example |z| <= 4 and ratio within 10 % for every scenario in full mode, else a failed check. Before M5, compare rows and `run_mc` in each world that is used. Widen the proposal for LS-04.

### M5. A release can be rejected for a technical reason
- The level is set for 400 expected false surprises (`strategy.py:26`) with the prior; the log stores 2,000 rows per residual. If a model-form error pushes more than 2,000 encounters beyond the level, "every surprise reviewed" fails (`unknown.py:176`) and the outcome is `reject`, whatever the risk.
- Counts beyond the level, R1.1, 800,000 h (largest cell):

| World | Largest count | Reject? |
|---|---|---|
| D -6 %, nu 5, beta 0.1, wet friction x0.90 | LS-03 x9: 1,433 | no |
| D -6 %, nu 5, beta 0.2, wet x0.85 | LS-03 x9: 2,011 · LS-01 g: 2,006 | **yes** |
| D -6 %, nu 3.5, beta 0.15, wet x0.85 | LS-01, LS-03, LS-04 | **yes** |
| my main toy world | LS-03 x9: 2,006 | **yes** |

- The rejection follows cl12 and is safe, but it says nothing about the risk, costs an attempt, and lowers M6. Decide now, without looking at nature: a level with room for the frozen equivalence limits (5 % deceleration, 0.05 s) and for a speed effect, or accept and state it. A lower level costs power, so TEST-207 must be looked at together with it.

### M6. New conditions get no corner test, and nobody is told
- Findings: cl08 template, line "verification", asks for a corner test of the new region. There is none, and no condition says so.
- Interactions: cl07 `interaction_rule` says that a contrast above zero with its bound becomes a triggering condition with a corner test. In the planning twin of R1.1 this holds for **6 of 7** pairs (all but IQ-01). `known.py:251` stores `own_condition: true` and stops. Only IQ-03 has an existing condition (TC-01).
- Change: run `corner_test` for them, or name them as conditions of the recommendation.

### M7. Constants are reported as results of checks
- `encounters_without_scenario = 0` (`unknown.py:55`), `seeds_in_estimation = 0` (`unknown.py:216`) and `applied` (`credibility.py:907`) are written, not measured. They feed the critical checks "no encounter without a scenario" and "no seed in any estimation", and TEST-302. These parts can never fail.
- The code itself is clean here: seeds go to a copy, after the estimation. But the evidence claims a count that nobody made (cl12, DF-11).
- Change: compare a hash of the logs before estimation and after the seeds; compare the wet multiplier before and after correction; write "stipulated, not observable in the mock" for the encounters.

## Minor
1. `known.py:142` also exempts TC-18 and TC-19 from judgement. R-11 and cl12 name TEST-417 only. No effect today: their smallest margin is 18 m. Remove them or extend the ruling.
2. `_avoidable` (`known.py:160`) tries one speed only. K1 is not monotone, so a contact at 20 km/h is excused although another speed avoids it (cl10: "no choice of speed and braking"). No contact was excused in my runs.
3. TEST-401 to TEST-422 show almost nothing: R1.0 passes all of them except TEST-417 (not decided), although the ledger puts it at 4.2 A. In the median run the person has gone before RX-1 arrives. This is the rule of cl10, not a code error, but C-1.3 should not lean on it.
4. Numbers that are "not learned" enter q without uncertainty and without a condition. Harm per encounter changes with the size of a found condition with a power of 3 to 8 (x9 multiplier 0.25 to 0.15: LS-01 5 times, LS-03 10 times, LS-04 54 times). `_finding` from extremes alone also bounds only the encounters that are among the extremes.
5. The margin offset is reported and tested but gets no term in q. cl09 lists g among the three corrected quantities. T7.md item 4 says it; the ledger should.
6. TEST-901 accepts a worse condition if its id occurs anywhere in cl08 (`known.py:330`); cl10 says "in feedback". No condition got worse in my run.
7. `verify` (`run.py:276`) does not recompute q^U from counts and factor, U from rate and power, or the outcome. "All arithmetic" is too strong.
8. `--world` and `--mode replicate` write to `evidence/` by default, and a second run overwrites the first without a trace. Refuse both.
9. Only 4 of 12 readiness questions are computed (`verdict.py:79`); cl12 counts all of them for the recommendation.

## Checked and found right
- **Error shares.** AC-ped-serious, attempt 2, counted by hand: 3 rates + 3 q + 3 parameter regions + unlisted rate + power = 11. Two-wheelers 8, occupants 17. With all parts of the regions, both sides of the exact bounds and all power cells, the shares add up to 0.02 for each group, also for R1.2 with two findings.
- **Combination.** Family envelope is the maximum of q x factor over all three families; the parts multiply, each with its own share; no family is dropped; the sum over scenarios uses upper bounds only.
- **n in "2,000 most dangerous of n".** Exact rows + rest = n: LS-01 199,702, LS-09 797,373, LS-10 1,209. Doubles between sample and extremes are removed (991 found, 1,001 expected; 269 and 251).
- **Recognition rates.** Two-sided, all corners, no direction assumed; stricter than cl09.
- **Unknown term.** Hits of all encounter scenarios count for every criterion; the lowest cell decides the power; no seeds or no hit gives U = infinity.
- **Attempts** 1, 2, 2 %; the gate uses an attempt although nothing was driven.
- **After the data:** families, levels, runs, seeds and kinds are in the plan. Data-dependent choices (30 rows, 5 standard errors) are fixed in hashed code.
- **Leaks:** none found. The review is read only for rows beyond the level. Contact flags of the log are not used. Listing a finding in LS-02, where nature did not have it, raised no exception.
- **Full mode** ran from plan to operation with few simulations in a toy world, without a crash; |z| <= 1.8. `verify` did not finish within my time limit, so I did not confirm it.
- **Several findings at once** (three conditions, five scenarios, 2 to 22 encounters each): both releases ran through.

## Row method against `run_mc` (serious harm, R1.1)
Ratio = rows / brute force. A: medians shifted by 3 to 10 %, spreads +5 to +20 %, multipliers of D x0.93, nu 5, beta 0.1. B: about twice as far, nu 4. Main: D x0.93 (events: 1.05), spread +8 %, night x0.95, wet friction x0.94, nu 5, beta 0.12. Rows always drawn from the frozen planning twin.

| LS | Main: ratio, z | A: ratio, z | B: ratio, z |
|---|---|---|---|
| 01 | 1.01, +0.3 | 0.99, -0.3 | **0.68, -4.3** |
| 02 | 1.05, +1.1 | 1.07, +1.3 | 0.79, -1.2 |
| 03 | 1.01, +0.3 | 1.12, +1.4 | 1.59, +0.7 |
| 04 | **0.87, -5.5** | **0.74, -4.9** | **0.21, -16.9** |
| 05 | 0.99, -1.0 | 0.95, -2.1 | **0.65, -3.6** |
| 06 | 0.98, -0.7 | 0.99, -0.4 | |
| 07 | 0.99, -0.4 | 0.98, -1.5 | |
| 08 | 1.02, +0.6 | 0.97, -1.1 | |
| 09 | 0.97, -1.4 | 0.99, -0.4 | |
| 10 | see below | 0.99, -0.8 | 0.89, -2.5 |

With only the deviations that SPEC names (D -6 %, nu 5, beta 0.1; everything else as in the prior) LS-04 gives 0.96, z = -1.4 (6.6e8 runs, 1,479 collisions). So the loss comes from shifts of the other variables. SPEC describes nature as the prior plus N1 to N3 plus hidden conditions; then the loss should stay small in the official world. Worlds drawn later for M5, M6 and M8 may shift more.

## Coverage: 34 replicate programmes, main toy world
R1.1, attempt 2, 800,000 h, mode replicate; truth by brute force. Equivalence passed 34 of 34. Steps that do not enter q^U or the rates were left out.

| LS | q^U below truth (serious, fatal) | smallest, median q^U / q (serious) | median point estimate / q | spread of ln q / claimed (t family) |
|---|---|---|---|---|
| 01 | 0, 0 | 1.89, 2.11 | 1.00 | 0.85 |
| 02 | 0, 0 | 1.42, 1.51 | 1.04 | 1.01 |
| 03 | 0, 0 | 1.40, 1.73 | 1.02 | 0.91 |
| 04 | 0, 0 | 1.75, 2.15 | **0.87** (34 of 34 low) | 0.93 |
| 05 | 0, 0 | 1.16, 1.25 | 0.97 | 0.91 |
| 06 | 0, 0 | 1.38, 1.76 | 0.99 | 0.79 |
| 07 | 0, 0 | 1.11, 1.74 | 1.00 | 1.12 |
| 08 | 0, 0 | 1.76, 2.73 | 1.03 | 1.09 |
| 09 | 0, 0 | 1.52, 1.96 | 0.97 | 1.02 |
| 10 | 0, 0 | 1.17, 2.45 | 1.01 | 1.28 |

- 0 of 680 bounds on q too small. Smallest ratio of all: 1.04 (LS-07 fatal). The rate bound was below the true rate in 1 of 340 cases (LS-04); about 0.6 are expected.
- 34 replicates cannot confirm an error rate of 0.1 to 0.3 %. They exclude gross errors only. Most of the room comes from the tail envelope: the GPD family decides, while Student-t is true.
- So I tested the parameter factor alone, in the true family, without envelope and without simulation bound: LS-10 (379 drives), LS-08 (135), LS-07 (86). Misses: 0. Spread / claimed: 1.03 +- 0.04, 0.93 +- 0.06, 0.99 +- 0.08. Share below -1.645 standard errors: 5.3, 5.2, 5.8 % (nominal 5). The 1.28 for LS-10 above was chance. The delta method holds here.
- Not tested: a world whose tail belongs to none of the three families.

# Second look (2026-12-23, commit d9222df)

Checked: the diff b5ac72b..d9222df of `rx1/process/`, `nature.py`, `contracts.py`; rulings R-12 and R-13; T7.md, fix round. My own toy worlds, development seeds, mode replicate. `rx1/audit/` not opened, seed 1 not used.

**Verdict: not ready, because of one open Major (M5). Its fix is one number. No Critical is open, and I found no new Critical or Major.** M5 errs on the safe side: it can waste the one run, it cannot cause a wrong accept.

## The nine points

| Point | State | Evidence |
|---|---|---|
| C1 found condition and VT-18 | closed | same world as before: R1.2 now `conditional`; "met in 40 encounters of LS-01", "0 encounters of LS-02". 99 encounters: `conditional` |
| C2 routes | closed | 12 % night against 30 % planned: `conditional`, one condition per scenario |
| M1 NaN, missing tests | closed | NaN put into q^U of LS-02, rate bound of LS-04 and U of pedestrian-fatal in complete programmes: `reject` three times, with the value named. TEST-405 removed: `reject`. A missing scenario raises an exception |
| M2 TEST-101 | closed by R-12 and R-13 | text of cl10 still open, see minor 2 |
| M3 plan hash | closed | 31 files with `run.py`, `trace.py`, `nature.py`; mode, gate, world flag and versions are in the plan |
| M4 rows against simulation | closed for the official run | table below. A disagreement leads to `reject` |
| **M5 rejection for lack of storage** | **open** | see below |
| M6 new conditions | closed | IQ-04 to IQ-07 and findings in LS-01 to LS-04 and LS-09 get a corner test; IQ-03 is covered by TC-01; IQ-07 "not decided" becomes a condition of the recommendation |
| M7 constants | closed | log hash before and after, wet deceleration measured on the blocks, "stipulated" for encounters without a scenario. Read in the code, not run with a fault |

## M5 is still open: the problem moved to LS-01 and LS-09
The new rule allows for less grip, latency and a speed effect. It has no room for a detection distance that is shorter as a whole, and it doubled the expected count to 800. In LS-01 and LS-09 the speed effect hardly acts, so there the level became looser than before. Largest number of encounters beyond the level of x9; 2,000 means that the list is full and the release is rejected:

| Toy world (R1.1, 800,000 h) | Before the fix | Now (800) | Same rule, 400 | Same rule, 200 |
|---|---|---|---|---|
| D -6 %, nu 4, beta 0.1, wet x0.90 | 1,603, passes | **2,000, reject** (LS-09) | 1,299 | 698 |
| D -6 %, nu 3.5, beta 0.15, wet x0.85 | 2,004, reject | **2,000, reject** (LS-09) | 1,858 | 1,034 |
| my main toy world (D -7 %, nu 5, beta 0.12) | 2,006, reject | 2,000 **reject** with one seed, 1,991 passes with another | 1,111 | 495 |

Lowest lower bound of the power over these three worlds, attempt 2:

| Group | needed | 800 | 400 | 200 | 100 |
|---|---|---|---|---|---|
| pedestrian | 0.66 | 0.79 | 0.78 | 0.78 | 0.76 |
| two-wheeler | 0.68 | 0.77 | 0.75 | 0.74 | 0.73 |
| occupant | 0.60 | 0.83 | 0.83 | 0.83 | **0.35** |

- Change: `CAPACITY` (`strategy.py:28`) to 400 or 200, rule unchanged. Both keep the power above the need in all three worlds. 100 is too low.
- This choice uses the plan and toy worlds only. I have not seen the truth. The author should make the choice, not the overseer (R-12).

## Did the changes open something new?
- **Leak:** no. `combos` holds listed factors only; with a hidden condition in the world no other column has an entry. Rows that contain it are not marked. Only TEST-101 and the log hash read `combos`; no estimate uses them.
- **Decision after seeing data:** no. The level comes from the planning twin and the work products; route limit, thin combinations, and rows against simulation are in the plan.
- **Point estimates from the simulation:** the run of the best family gives the point, the run of the deciding family gives the bound. If both are the same family, one run gives both; the bound stays valid. A simulation without any harm would reject as "not positive". At the frozen run counts this is not to be expected (172 collisions or more in LS-05 to LS-10 with the twin prior).
- **New named conditions:** they can only make an outcome worse. A clean mild world still gives `accept`.

## New rows against my stored brute-force results (serious)
Same worlds as in the first review.

| LS | Main: ratio, z | A: ratio, z | B: ratio, z (claimed error) |
|---|---|---|---|
| 01 | 1.00, 0.0 | 1.03, +0.9 | 0.95, -1.2 (5 %) |
| 02 | 1.03, +0.7 | 1.02, +0.3 | 0.92, -0.8 (11 %) |
| 03 | 0.98, -0.4 | 1.11, +1.1 | 0.94, -0.6 (12 %) |
| 04 | 0.92, -3.3 | 0.93, -1.0 | 5.89, +0.9 (**90 %**) |
| 05 | 0.99, -0.4 | 1.00, 0.0 | 1.21, +0.6 (30 %) |
| 06 | 0.95, -1.7 | 1.02, +0.5 | |
| 07 | 0.98, -1.1 | 0.98, -1.3 | |
| 08 | 1.03, +1.1 | 0.99, -0.4 | |
| 09 | 1.01, +0.4 | 1.01, +0.4 | |
| 10 | 1.00, -0.1 | 0.99, -0.7 | 1.00, +0.1 (2 %) |

LS-04 was 0.87 and 0.74 before. About 8 % are still missing in the main world.

## Minor (same commit, because the files are hashed)
1. `run.py:36` still writes "review capacity 400" into the evidence, while the plan says 800.
2. cl10, TEST-101 still says "none is only extrapolated"; VT-18 for found conditions and the limit for DF-02 stand only in the ledger. R-11 was written into the work products, R-12 and R-13 were not.
3. The rows count as agreeing if |z| <= 4 **or** the ratio is within 10 %. With a claimed error of 90 % they "agree" at a ratio of 5.9, and the parameter factor still comes from them. Add: claimed error at most 20 %. In my main world it is 1 to 4 %.
4. VT-18 counts a found condition from the sample if the sample shows it outside the extremes. In LS-01, 13 sampled rows become 104 encounters. `combos` gives the exact number up to 100; use it.
5. SPI-02 allows twice the frozen expectation, 3,200 per 800,000 h at 800. A lower capacity repairs this too.

Not checked: a full-size run, and `--verify` on the new code (the author reports a pass with a tenth of the simulations). NaN and missing-test programmes used smaller row pools (30,000 candidates).
