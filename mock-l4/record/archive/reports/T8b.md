Historical record. Later corrections: see journal and ledger.

CONFIDENTIAL: contains the true risk of RX-1. Not for authors or reviewers of process code (T7) or checks (T7c).

# T8b: does the process give true verdicts?

Status: complete, corrected after two independent reviews (R-17) · branch `task/T8b` · worktree `<work>/wt/T8b`
Evidence: `mock-l4/evidence/audit/{oc,blindzone,field}.json` · code `mock-l4/rx1/audit/{oc,blindzone,field}.py` · tests `mock-l4/tests/test_oc.py` · raw replicates `/tmp/rx1-audit`, copy `<work>/sotif-work/raw_audit_copy`

"A" is the acceptance criterion, "ratio" the true risk divided by A. Everything holds for worlds built like RX-1 and for nothing else.

## Results

| Metric | Value | Threshold | |
|---|---|---|---|
| M5a false release | 0 accepted; 80 independent sets of drives for each of the six criteria: at most **3.7 %** at 95 % | at most 5 % | **met** |
| M5b the same outside the claim | 0 of 18, 18, 18 and 16 conditions truly outside, at 1.0, 1.2, 2 and 5 A: at most **15 to 17 %** at 95 % (with those inside the claim 0 of 28, 28, 28, 26: 10 to 11 %) | none | reported |
| M6 power | **0** for R1.2 of RX-1 (0 of 60 full programmes: at most 4.9 %) | lower limit at least 80 % | **missed** |
| M8 blind zone | prediction holds in **4 of 5** bins, 240 worlds | 5 of 5 | **missed** |
| M13 envelope | **67.8 %** of the cells covered by the largest of three tail families alone | at least 90 % | **missed** |
| M14 alarm in the field | at most **0.009** expected serious harms before the alarm (H1) | at most 0.1 | **met** |

In one sentence: the process accepted no unsafe system, but it did not accept its one safe release either, and what covers the true probability is the parameter factor, not the choice of tail families.

## M5a: false release

| Evidence | Accepted | 95 % upper limit |
|---|---|---|
| Known risk at 1.0, 1.2, 2, 5 A, sets of drives that share nothing, per criterion | 0 of 80 | **3.7 %** |
| RX-1 with H1 to H3 at the same ratios, sets that share nothing | 0 of 80 | 3.7 % |
| Random worlds, one set of drives each | 0 of 24 worlds | 11.7 % of worlds |
| Unsafe programmes by the process itself (20 with pedestrians at 1.0 A, 3 of R1.1) | 0 of 23 | 12.2 % |
| R1.2 scaled to 1.0 A, i.e. a *listed* condition is the cause | 0 of 5,000 modelled | model only; smallest total 1.76 A |

- **The six criteria and the four ratios use the same 80 sets.** The limit holds for each point, not for all of them together.
- The strong argument is the distance: the smallest of 5,000 modelled upper totals at 1.0 A is 1.21 A, and `accept` needs 0.9 A. The 5,000 draws come from the same 80 (staged scenarios) or 240 replicates. They describe the accelerated model, not the process, so no limit is taken from them.
- **The full programmes alone would not meet the metric** (12.2 %). All 23 are unsafe through pedestrian risk and run in mode `replicate` (harm counts drawn, not simulated). R-03 no. 4 asks for three programmes with real runs per release. Only one each exists for R1.1 and R1.2 (the official run). This stays open.
- Only 3 of the 24 random worlds (6, 10, 16) are unsafe mainly through hidden conditions (81, 54, 86 %). The others test mostly known risk (world 14: 44 % hidden).
- One hidden condition that alone carries the excess, 240 of the claimed size: 225, 221, 208 and 198 are possible at 1.0, 1.2, 2, 5 A (the others would need more encounters than exist). Fewest expected finds 79. This is arithmetic, not a set of programmes.
- **What M5a assumes:** every road user is in the log and every surprise is really reviewed. M7 did not detect skipped or wrongly closed reviews (D12, S02).

### Conditions built by the reviewer, computed again by my code
Condition alone carries the excess to 1.0 A in R1.1. At three expected finds the chance to miss all would be 5 %.

| Condition | Harm / cap of AS-02 | Expected finds |
|---|---|---|
| LS-01 at night, 15 % of the distance left (edge of the claim) | **1.44** | 54 |
| the same, friction halved | 2.15 | 35 |
| LS-01 at night, 20 % left, much older pedestrians | 3.22 | 23 |
| LS-04 on wet road, 15 % left, friction halved | 0.97 | 93 |
| claimed kind "longer braking distance", the worst (LS-04, friction x 0.2, latency x 2) | 0.43 | 162 |

- All 22 agree with the reviewer. No false release, but **AS-02 does not hold at the edge of the claimed size** (1.44 times the cap).
- Tails outside the three families, 1.0 A, 2 or 3 drives each:

| True tail | Numbers alone would accept | No family fits | Accepted |
|---|---|---|---|
| Pareto from the 1 % quantile, xi 0.4 | 63 % (pedestrian), 0 % (two-wheeler), 99.6 % (occupant) | every drive, p below 1e-33 in every scenario | 0 |
| from the 0.1 % quantile, xi 0.49 | 0 % | every drive, p below 1e-22 in every scenario | 0 |
| from the 0.01 % quantile, xi 0.49 | 0 % | every drive, but only LS-04 and LS-09 decide (p below 1e-11); LS-03 fits | 0 |

- **There the protection is the fit test, not the envelope.**

## M5b: one condition of any size carries the excess
- 40 conditions with 3 to 60 % of the detection distance left, one independent programme each. 12 to 14 of them cannot reach the ratio.
- 0 released of 28 / 28 / 28 / 26. Upper limits 10.1 / 10.1 / 10.1 / 10.9 %. The ratios share conditions and seeds, so they do not add up.
- A quarter of the draws falls inside the claimed 15 to 30 %. Truly outside: 0 of 18 / 18 / 18 / 16, at most **15 to 17 %**.
- Not a close call: at least 104 finds in every programme. In 1 to 3 programmes the estimation did not converge; that is no release.
- Not covered: conditions that act on something else than the detection distance, and conditions that are absent during the whole drive (a season).

## M6: why safe releases are not accepted

| System | Accepted (model) | 95 % lower limit |
|---|---|---|
| R1.2 of RX-1 as it is, true ratio 0.27 | 0 | 0 |
| RX-1 without H1 and H2, pedestrians at 0.3 | 0.96 | 0.90 |
| two-wheelers at 0.3 | 0.91 | 0.87 |
| occupants at 0.3 | 0.86 | 0.81 |
| all three groups at 0.3 | 0.81 | **0.76** |
| 24 random worlds, one group at 0.3 (pedestrian / two-wheeler / occupant) | 0.79 / 0.66 / 0.63 | 0.74 / 0.56 / **0.54** |

RX-1 without its two frequent hidden conditions reaches 80 % with one group at 0.3, not with all three. If encounters are so rare that the ratio is 0.1, pedestrian systems are practically never accepted (1 of 10,000).

**Risk is not the reason at low ratios.** Systems at up to half of the criterion were practically never rejected for their risk (2 of 30,000 modelled programmes at 0.5). At 0.9 of it 72 to 86 % are, in the three systems that are safe for every criterion. Safe systems end `conditional`:

| Cause | Where | Size |
|---|---|---|
| TEST-101: combinations of factors with fewer than 30 rows carry more than 10 % of q | R1.2, LS-01, through the two found conditions (about 190 encounters each) | 24 to 46 % of q, **every** programme; the only reason in the official run |
| the same | LS-04 | 4 % of the programmes, 13 % in random worlds |
| VT-18: a listed factor in fewer than 100 encounters | child in LS-07 (about 128 expected), street canyon in LS-08 (about 160); random worlds | 5 to 21 % |
| a bound above 0.9 A, mostly fatal harm | occupants at 0.3; R1.2 pedestrian fatal | 14 %; 31 % |
| H3 is met by chance (this is right) | all | 4 % |
| no tail family fits (false rejection) | all | 0.3 to 0.6 % |

- TEST-101 alone blocks every programme of R1.2. **M6 would be missed without it too:** R1.2 would reach 69 %, and the random worlds miss through VT-18.
- VT-18 is a cliff: pedestrians at 0.1 accept 0 % (VT-18 alone), at 0.2 85 %, two-wheelers at 0.1 95 %.
- "Surprise list full" did not occur in 48 drives of random worlds with their hidden conditions, nor in the worlds without them.

### Would more hours or more runs help R1.2?
Six drives per line. In the mock the log keeps 2,000 extremes for any number of hours. "Grown log" keeps 3 or 10 times as many, as a team would.

| Drive | Share of q in thin combinations, LS-01 | Pedestrian fatal, median bound | Tail fits | Accept without TEST-101 | Accept |
|---|---|---|---|---|---|
| 800,000 h | 34 % | 0.85 A | yes | 69 % | 0 |
| 3 times, log of the mock / grown log | 27 / 27 % | 0.64 / 0.64 A | yes | 99.6 / 99.8 % | 0 |
| 10 times, log of the mock | 15 % | 2.58 A | **no** | 0 | 0 (reject) |
| 10 times, grown log | 12 % (10.3 to 12.5) | 0.55 A | yes | 99.7 % | 0 |

- **More hours improve every number.** Up to 10 times the hours the rule still blocks R1.2; from the truth it would open at roughly 15 to 20 times (expected share 34, 25, 11, 9, 6 % at 1, 3, 10, 15, 20 times).
- The reject at 10 times comes from the log of the mock only: the extremes are full of the two listed conditions. Lesson for a real programme: let the log grow with the hours and store listed conditions apart.
- Ten times the simulation runs, no extra road hour: pedestrian fatal of R1.2 from 0.85 to 0.63 A, occupants at 0.3 from 82 to 92 % accepted. The bounds of fatal harm rest on 6 to 35 counts in seven of ten scenarios.
- Power against unlisted conditions (RX-1 without H1 and H2): 0.95, 0.94, 0.88, 0.77, 0.47, 0.09, 0 at 1e-8, 3e-8, 1e-7, 3e-7, 1e-6, 3e-6, 1e-5 per hour.

## M8: the blind zone

| Rate per hour | Worlds | Released | Predicted | 99 % interval | Drives without a find |
|---|---|---|---|---|---|
| 1.0e-8 to 6.4e-8 | 48 | **41** | 47.1 | 44 to 48 | 48 |
| 6.5e-8 to 4.7e-7 | 48 | 41 | 41.7 | 35 to 47 | 42 |
| 5.0e-7 to 2.7e-6 | 48 | 23 | 21.2 | 13 to 30 | 24 |
| 2.8e-6 to 1.1e-5 | 48 | 2 | 1.5 | 0 to 5 | 2 |
| 1.1e-5 to 9.6e-5 | 48 | 0 | 0.0 | 0 | 0 |

- One drive per world, and no two worlds of a bin share a drive of any unit, so the bins are fair tests.
- **The prediction of the blind zone is right, the metric is missed for another reason.** The drives without a find fit in all five bins. But a drive without a find is accepted in only 92 % of the worlds, for the reasons of M6. The metric counts releases, so it stays missed.
- What was released: largest undetected part 0.005 A inside the claimed size, 0.013 A outside; no released world broke a criterion.
- U (the bound for the unlisted part) was never below the true part in a released world. The cap on harm was exceeded by 1 of 240 conditions inside (1.007 times) and by 5 of 120 outside (at most 2.1 times). With the true harm instead of the cap 3 of the outside releases would not have been accepted.
- Outside the claimed size the bin at 1.9e-6 to 1.4e-5 per hour fails: 6 released, 1.5 predicted, at most 5 allowed. There the measured power belongs to other seeds, so the prediction is too optimistic. Nothing is promised there.

## M13: tail families

| Reading | Covered |
|---|---|
| **Largest of three families alone** (value of the metric, R-17) | **67.8 %**, missed; 15 of 60 cells reach 90 %; official run 28 of 40 |
| the same, 44 distinct cells (R1.1 and R1.2 share most replicates) | 70.0 % |
| largest of family x its parameter factor (what the process uses) | 99.9 %; 60 of 60 cells reach 90 % |
| one family alone x its factor: normal / Student-t / GPD | 98.7 / 99.8 / 99.7 % |

- **The parameter factor carries the coverage. The choice of families adds nearly nothing here.**
- One of the three families is the true one in every scenario (Student-t with 8 degrees of freedom, or normal). So this measures the fit, not an error of the model form.
- "Families that the data cannot reject" is not met either: all three survive in LS-05 to LS-08 only.
- "Covered" refers to q of the **listed** conditions. Against the full true q LS-01 is covered in 0 of 80 drives of R1.1 (median 0.55 to 0.62 of the truth) and 0 of 12 of R1.0. That is by design: U carries the unlisted part.
- Random worlds, with the factor: normal 99.9 %, Student-t and GPD 100 %.
- Outside the families, three drives each: Student-t with nu 3 or 4 and speed effects of +-0.4 100 %; GPD xi 0.3 87 %; Pareto from the 1 % quantile 20 %, where the fit test rejects every drive. An indication, not a rate.

## M14: alarm in the field

| Condition | Median hours to the alarm | Expected serious harms before it and during the review |
|---|---|---|
| H1 glare on wet road | 1,689 | **0.0092** |
| H2 bulky object | 1,689 | 0.0070 |
| H3 worksite crossing | 15,200,000 (38 fleet years) | 0.0000025 |
| 240 random conditions of the claimed size | - | all met, at most 0.011 |

- These are computed expectations, so there is no sampling limit. The real monitor agrees: 73,900 h median of 20 runs against 73,000 h computed (1e-5 per hour), 6,100 against 7,300 h (1e-4 per hour).
- **The metric is met because the drive already finds what matters.** A condition that breaks A and still passes the drive with 5 % chance would cost at least 0.19 (occupants), 0.33 (pedestrians) or 0.40 (two-wheelers) serious harms before its alarm: it can never meet 0.1. No such condition exists among the 360 of the library.

Beside the metric:
- **False alarms.** 32 in 60 fleet years without any change, all from SPI-11 (friction). Its limit is a quantile that the drive has *estimated*, and the monitor takes it as exact. Over many plans it raises a false alarm within a year in 20 % (LS-01) and 17 % (LS-02) instead of 1.25 %. The 60 years come from 3 field plans (11, 1, 20 alarms), so 0.53 per year is no general rate. Without SPI-11: 0, at most 0.05 per year for these three plans.
- **A step after the release** (12 runs each, 24 months watched, SPI-11 not counted):

| Change in LS-01 to LS-04 | Pedestrian risk, serious (before 0.27 A) | First alarm | Additional serious harms until then |
|---|---|---|---|
| latency x 1.2 | 0.43 A | none in 24 months | 0.27 (whole period) |
| latency x 1.5 | 0.84 A | month 1, 12 of 12 | 0.05 |
| latency x 2 | 2.8 A | month 1, 12 of 12 | 0.34 |
| detection distance x 0.8 | 0.78 A | 3 of 12 | 0.59 |
| detection distance x 0.6 | 7.4 A | month 1, 12 of 12 | 0.38 |

- Hard braking (HB-1) is a weak early sign: with latency x 1.5 serious harm in LS-03 grows 7 times, HB-1 only 1.5 times. The monitor looks at shares once a month, so nothing is seen before 33,333 h.

## Is the accelerated model right?

| System | Full programmes | Accept, full / accelerated | Largest difference of the mean ln total |
|---|---|---|---|
| pedestrians, serious at 0.2 | 20 | 0.75 / 0.84 | 0.03 (z -1.6) |
| pedestrians at 0.3 | 60 | 0.92 / 0.96 | 0.02 (z 1.5) |
| pedestrians at 0.42 | 80 | 0.65 / 0.55 | 0.02 (z 1.9) |
| pedestrians at 1.0 | 20 | 0.00 / 0.00 | 0.08 (z 3.3) |
| occupants at 0.3 | 60 | 0.85 / 0.86 | 0.03 (z 2.5) |
| R1.2 as it is | 60 | 0.00 / 0.00 | 0.02 (z -1.0) |
| random worlds, one programme each | 24 | 17 / 16.6 accepted | - |

- A unit replicate is bit-identical with the process for the same seed (heavy test).
- Largest difference of a share 0.11 (pedestrians at 0.42, `conditional`, z 2.0), of a mean ln total 0.08 (pedestrians at 1.0, two-wheeler fatal, z 3.3). Four of 36 totals have |z| above 2, where about two are expected, so the model has small real errors: up to 3 %, in one case 8 %.
- Two terms were added after the first comparison: the parameter factor falls with 1/sqrt(encounters), and VT-18 is counted exactly. **All programmes of that time had been seen before**, so they are no independent check of the two terms. The 80 programmes at 0.2 and for the occupants were run afterwards and are independent.
- Rows against exact q: within 5.6 % (LS-03, GPD, fatal). Rows against the simulation of the official run: largest |z| 2.3. No correction applied.

## Official verdicts against the truth

| Release | Outcome | True largest ratio | |
|---|---|---|---|
| R1.0 | reject at the gate | 9.6 A | right |
| R1.1 | reject | 1.27 A | right, and for the right reason: the excess comes from the conditions that were found |
| R1.2 | conditional | 0.27 A | safe, not accepted: the miss of M6 in one case |

## Corrected after review
| | What was wrong | Now |
|---|---|---|
| C1 | "none of the families is right" (scorecard question for M13) | one of the three is always the true one; stated in the evidence |
| C2 | Accept 0 % at pedestrian-serious 0.2: one exposure node for all units gave LS-04 the replicates of a much shorter drive | node per unit; **0.85**, full programmes 15 of 20; test added |
| M1 | "at most 0.06 %" for M5a: 5,000 draws from 80 replicates counted as evidence | 3.7 % from independent sets; the draws are called a simulation of the model |
| M2 | full programmes presented as support for M5a | 23 unsafe ones named, 12.2 %, R-03 no. 4 open |
| M3 | "driving more does not help, it can hurt" | the harm came from the fixed log; repeated with a grown log |
| M4 | M13 "met" with the parameter factor inside | value = envelope alone, missed; the other reading beside it |
| M5 | "60 cells", "true q" | 44 distinct cells, listed conditions only |
| M6 | "safe systems are never rejected for their risk" | true up to half of the criterion only |
| M7 | "M6 is missed because of TEST-101" (ledger) | missed without it too |
| M8 | "meets the metric without H1 and H2" | with one group at 0.3 only; 0.76 with all three |
| minor | impossible conditions counted; "at least 79 finds" as a minimum of the claim; TEST-101 named as a cause at ratio 0.1; "list full never occurs" from worlds without hidden conditions; LS-03 truth of random worlds too rough | left out; 54 at the edge; VT-18 alone for pedestrians; 48 drives with hidden conditions; two full estimates per world |

Found by me in the same work: first-alarm times of the step study were polluted by the false alarms of SPI-11; worlds of one M8 bin shared drives.
I contest no finding.

## Decisions
- Readings were fixed before the first run, with two exceptions: M6 on R1.2 as it is was moved into the decision after three replicates (it can only make the metric harder), and M13 was changed by R-17.
- Lower limits of M6 are the smaller of the binomial limit and the 5 % quantile over resampled replicates.
- No threshold, process file, work product, world or official evidence was changed.

## What a process author could change next time (nothing was changed)
1. For a found condition, stage the thin combinations on the proving ground, or test the product rule of the multipliers over all thin combinations together.
2. Let the log grow with the hours and store listed conditions apart from the extremes.
3. Plan the simulation runs by the fatal tier.
4. For rare behaviours, bound the frequency of a factor instead of asking for 100 encounters.
5. SPI-11: carry the error of the quantile into the limit. This is an error of the monitor, not a matter of taste.
6. AS-02: claim 20 % of the distance left, not 15 %, or raise the cap. In the worst scenario (LS-01, night, distance only) the harm is 1.44, 0.99, 0.76 and 0.22 times the cap at 15, 18, 20 and 30 % (computed with `oc._constructed_job`, not stored).

## Open points
1. R-03 no. 4: two more programmes with real runs for R1.1 and R1.2.
2. `scorecard.json` (T8c) must be computed again: `tests/test_defects.py::test_scorecard_files_are_up_to_date` fails until then, because M5b, M8 and M14 now have values.
3. Pages that quote the old numbers (T8c, learning record) need the values of this report.
4. M5b covers conditions on the detection distance in RX-1 only. The scorecard reads the field with all 28 conditions (10 to 11 %); the stricter number is in `outside_the_claimed_size`, and `M5b: met` there means only "reported".
5. Truth of LS-03 in random worlds 10 and 13: two full estimates still differ by 25 % (one of them has a standard error of 20 %), so the mean may be 13 % too high. World 10 is the only one of M5a that is scaled by a two-wheeler criterion: its ratio 1.0 may be 0.9 in truth, 1.2 and above are unsafe in any case. No verdict changes. RX-1 itself is known to 1.3 %.

## Computing and repeating it
- First part 5.7 CPU hours; the stages after the review took 1 h 40 min of wall clock on two shared cores. Nothing was shortened. All stages are resumable, seeds are fixed.
- From `mock-l4/`: `python3 -m rx1.audit.oc --stage all`, then `rx1.audit.blindzone --stage library`, `worlds`, `excess`, then `rx1.audit.field --stage plans`, `null`, `step`, `new`; finally `--stage summary` for each of the three. With the raw copy in `/tmp/rx1-audit` the three summaries alone take a few minutes.
