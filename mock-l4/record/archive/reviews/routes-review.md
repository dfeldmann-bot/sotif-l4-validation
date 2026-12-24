Historical record. Later corrections: see journal and ledger.

# Review of the 52 executed routes: wrong or unfair statements on the public map

Repo `<work>/repo`, branch `mock-l4`, commit 7219049. Read only; nothing in the repo was changed.
Read: `mock-l4/rx1/audit/routes.py` in full, `mock-l4/rx1/stats/{rare,unknown,bayes,bounds}.py`, `mock-l4/evidence/audit/routes.json`, `knowledge/{routes,sources,contradictions,corrections}.yaml`, `mock-l4/rx1/report/routemap.py`, the visible text of `mock-l4/site/sotif-map.html`, SPEC sections 1 to 9, `docs/12-literature-review.md`.
All 25 routes marked wrong, all 11 marked "bound fails", and all 27 others were checked.

**Severity**: critical = a public statement is false; major = misleading or unfair; minor = the rest.
**Paths**: `routes.py` = `mock-l4/rx1/audit/routes.py`. `JSON x` = the entry with that id in `mock-l4/evidence/audit/routes.json`. Every text quoted from the JSON is shown on the map page.
**Own computations**: scripts a.py to l.py in `<work>/sotif-work/review/scratch/`.
**Caution**: M18 quotes a comment from `rx1/audit/world/nature.yaml`, which is marked confidential for authors of process code. Do not pass this file to them.

Counts: 9 critical, 20 major, 12 minor.

---

## Critical

### C1. validation_target.sprt: a number from an older R1.2
- Where: `routes.py:623` ("R1.2 (0.59 A, safe)" is typed into the text); JSON `validation_target.sprt.failure_case`, line 1003.
- Wrong: R1.2 is now at 0.27 A (JSON `clause8_measures.novelty_cap.numbers.risk_in_A.R1.2` = 0.2734; the zero-failure card on the same page says 0.27 A). The shown failure is "Between the two rates there is no statement: R1.2 (0.59 A, safe) ...". The two rates are 0.3 A and A. 0.27 A is not between them, so the example no longer shows the failure.
- Evidence: commit 59b4aa6 had 0.59 A and a share of 38 %. The share was recomputed (89 %), the text was not.
- Correction: use a fixed rate between the two, for example 0.6 A, and compute its share; or print the value with `_risk('R1.2') / _limit()` and choose another example.

### C2. clause8_measures.novelty_cap: credits the cap with the effect of the listing
- Where: `routes.py:2111-2121`; JSON `why`, `insight` (line 2591), `problem`.
- Wrong: the card says "R1.2 without any listed find: only the cap triggered by the novelty monitor differs from R1.1", "The hidden part falls from 1.00 to -0.00 A" and "it removes 100 % of the hidden risk".
- Evidence: `mock-l4/rx1/params/findings.yaml` lists `bulky_object` and `glare_on_wet_road` for R1.2, and `releases.yaml` gives them their own cap (`finding_measure`). "Hidden" now means only the third condition. Before the finds were listed the same card gave 1.00 to 0.36 A, total 0.59 A, 64 % (commit 59b4aa6). The negative risk is a visible sign of the mix-up.
- Correction: compute the row with an empty findings list (0.36 A, 0.59 A, 64 %), or rename it to "R1.2 with listed finds and novelty cap" and delete the insight.

### C3. small_probability.stratified_is: "wrong" is a chance result of 200 repetitions
- Where: `routes.py:789` (`right = all(0.8 <= mean_ratio <= 1.25)`); JSON `small_probability.stratified_is.right` = false, `why` (line 1881): "hidden_island 0.77 (0.77)".
- Wrong: the estimator is unbiased (`rare.py`, `stratified_mc`: draws from q restricted to the outside stratum, weight z h f/q). By the page's own rule ("right if its mean lies between 0.8 and 1.25") the method is right. The 0.77 is the share of the main region alone (3.40e-6 of 4.40e-6), because none of the 200 repetitions met the island.
- Evidence: expected island hits per use 0.0105, so 200 uses meet it 2.1 times on average and never with probability 12 %. Repeating with 645 seeds: the first block of 200 gives 0.773 as published, the next two give 0.879 and 0.878, both "right". With an island ten times more likely the mean is 1.09 ± 0.20. The same luck decides the "right" of both defensive routes.
- Correction: judge unbiased estimators by construction, or use enough repetitions and print the standard error of the mean. Mark the route right. Its real weakness, a bound 29 to 226 times the truth, is already on the card.

### C4. small_probability.crude_mc: "The only method here whose bound needs no knowledge of the failure region"
- Where: `routes.py:807`; JSON `insight`, line 1411.
- Wrong: three other cards of the same step have bounds that need no such knowledge.
- Evidence: `defensive_is_bounded` ("a missed region is inside the bound, because no weight exceeds 1/a"), `defensive_is_betting` ("an unknown second region of equal size is covered in 100 % of the runs"), `stratified_is` (coverage 1.0 on all problems).
- Correction: "The simplest method whose bound needs no knowledge of the failure region."

### C5. small_probability.subset: misses of the bound are described as lost regions
- Where: `routes.py:854`; JSON `failure_case`, line 1989: "The score leads to the main region: two_sided missed in 10 %, hidden_island missed in 24 %, bimodal missed in 7 % of the runs."
- Wrong: `miss` is the share of repetitions with the upper bound below the truth, not the share that lost a region.
- Evidence: in 60 uses (300 runs) on `two_sided` the second region was lost in none, and the estimate is 1.00 of the truth. `bimodal` has only one failure region. Only `hidden_island` loses a region (67 % of single runs).
- Correction: "The bound lies below the truth in 10 %, 24 % and 7 % of the uses. On the hidden island this happens because runs lose the island."

### C6. simulator_credibility.naive: "6 % too much, with friction and tail, change the verdict"
- Where: `routes.py:1617`; JSON `harmed_silently.D5`, line 3685; shown under "Planted errors that mislead it without a sign".
- Wrong: the simulator bias changes no verdict.
- Evidence: JSON `naive.numbers`: twin 4.25 A and 0.138 A. Truth for known conditions is 1.545 and 1.651 times that, so 6.57 A and 0.228 A. Limit 0.9 A: R1.0 is rejected and R1.1 accepted in both cases. R1.1 is wrong only because of the unlisted conditions, which no corrected simulator contains either.
- Correction: "(shown) 6 % too much, with friction and tail, hides a factor of 1.5 to 1.7; here it does not change the verdict." Say in `why` that R1.1 fails because of the unlisted conditions.

### C7. unknowns.chao1, unknowns.capture_recapture, simulator_credibility.corner: "bound fails" for methods that promise no bound
- Where: `routes.py:1564` and `:1596` (`_bound(1 - share_below_the_truth)`), `:1665`; page text from `routemap.py:95`: "It promises 95 % and holds in 3.78 %" and "It promises 95 % and holds in 5.01 %"; headline from `routemap.py:185`: "11 of 32 confidence bounds did not hold what they promise."
- Wrong: Chao1 is a lower estimate of the number of types and Lincoln-Petersen is a point estimate. Neither promises 95 % coverage from above. The corner has no confidence statement at all (`nominal: null`) and is still counted.
- Evidence: the knowledge base says so itself ("It is used as an upper bound. It is a lower estimate", `knowledge/routes.yaml:100`), as do the docstrings in `stats/unknown.py`. The module rule is "None if the route claims no bound". For independent teams the unbiased Chapman estimate also lies below the truth in 54 % of the cases, as any point estimate does. Chao1 gives 2.04 with 3 true types, which is what a lower estimate should do.
- Correction: `bound=None` for the three routes, mark Chao1 and capture-recapture "no verdict", headline "8 of 29".

### C8. hazards.hazop: "Timing or interaction effects have no guideword"
- Where: `knowledge/routes.yaml:8`, `breaks_when`; shown on the HAZOP card.
- Wrong: HAZOP has guide words for time and order.
- Evidence: IEC 61882:2016 has "Table 2 – Example of guide words relating to clock time and order or sequence" with EARLY, LATE, BEFORE, AFTER ([preview](https://standards.iteh.ai/catalog/standards/iec/a77032db-bbf0-4270-9eb3-4ee5863317ee/iec-61882-2016)). The project's own HAZOP uses "late" four times, "early" and "longer" (`cl06_hazards.yaml:61, 68, 69, 72, 76`). The source is marked "not read".
- Correction: "Effects that arise between several controllers or after a measure are easily missed."

### C9. small_probability.stratified_is, subset, evt: "in full mode also LS-02 of R1.0 in the twin"
- Where: `routes.py:790`; JSON `problem` of `stratified_is`, `subset`, `evt`.
- Wrong: these three were never run on LS-02.
- Evidence: `routes.py:777` runs LS-02 only for `crude_mc`, `mean_shift_is` and `defensive_is`; the `numbers` of the three routes have no LS-02 entry.
- Correction: build the problem text from the keys of `rows`.

---

## Major

### M1. 21 of 49 verdicts are typed constants
- Where: literal `False` at `routes.py:326, 518, 647, 671, 752, 1531, 1558, 1589, 1656, 1689, 1867, 1896` (12 of 25 "wrong"); literal `True` at `:559, 578, 620, 974, 1478, 1839, 1971, 1987, 2006` (9 of 24 "right"). `mock-l4/tests/test_routes.py:12-19`: list `NOT_VALID`, "the others must be shown to lose it".
- Misleading: the page says the routes "were run on RX-1" and "24 gave the right answer, 25 a wrong one". For 21 of them the mark cannot change whatever the run gives, and a test fails if ten named bounds should hold. SPEC section 3 rule 10 says "No verdict is scripted".
- Correction: compute the mark from the numbers, or say in "How the score works" which marks are the author's judgement.

### M2. Some methods are scored on correct use, others on misuse, and the published rule does not cover it
- Where: score text `routemap.py:191`; routes named below.
- Unfair: scored on a misuse, marked wrong: `bootstrap` (family chosen wrong; 94.6 % coverage with the right one), `t_wise` ("no contact in the pair suite" as a release rule, which its own card calls "not a probability"), `not_worse` (judged only on the case that the belief phi = 0.99 gives 1 %). Scored on correct use, with the misuse shown separately, marked right: `k_failure` (24 % with peeking), `fixed_poisson` (22 % with weekly looks), `zero_failure` (16 % with double counting), `e_process` (45 % with bursts).
- Further evidence: the published rule is "right if it accepts an unsafe release in at most 5 % of the cases". `modular`, `good_turing` and `c2_chain` never accept one and are marked wrong. `zero_failure` rejects the safe R1.2 in 56 % and is marked right. For inductive list, measures, dependence, credibility and impact analysis the page states no rule. The t-wise card also omits that with 1,000 runs per test the triple suite does show contacts for R1.0 in 6 of 33 tests (JSON `coverage.t_wise.numbers`).
- Correction: score every method in its correct use and show the misuse as the failure case; publish one rule per kind of route, including what happens to safe releases.

### M3. validation_target.c2_chain: handicapped input, and two variants mixed into one mark
- Where: `routes.py:690-700` and the `_row` that follows.
- Unfair: the chain gets P(harm | HB) of R1.0 for all releases, the "sum over scenarios" it is compared with gets each release's own values. "Wrong" comes from the pooled variant (it rejects safe R1.2), "bound fails, 13.5 %" from another variant (LS-02 value). The pooled variant has coverage 1.0.
- Evidence (l.py): with the pooled value of the same release the chain is 1.00 of the truth for all three releases, accepts R1.2, and its bound covers R1.1 in 95.3 %. With R1.0's values the sum over scenarios also rejects R1.2 (4.63 times the truth, 1.22 A).
- Correction: give both the same input. State the real finding: a chain value is not transferable between scenarios or releases. Take mark and coverage from one variant.

### M4. validation_target.tc_union: judged by a standard that RX-1's own default fails completely
- Where: `routes.py:752, 760`; compare `known_risk_structure.tc_sum` and `sum_over_ls`.
- Unfair: the same method with the same source (putze2023) is "wrong, bound fails 2.75 %" in one step and "right, bound holds" in the other. The first is compared with the risk including hidden conditions, the second with the known risk. The simulated counts contain only known harm, so no bound could cover the rest.
- Evidence: JSON: with a cell for the rest the coverage of the known risk is 1.0. Judged like tc_union, the default `sum_over_ls` covers in 0 % (its bound is 0.22 of the risk with hidden conditions, h.py).
- Correction: report the coverage of the known risk (1.0) as the bound and move the hidden part to the failure text, as the other two cards do.

### M5. validation_target.bayes: the failure is the weight of the chosen prior
- Where: `routes.py:634-637, 647`.
- Misleading: a Gamma prior with a = 1 and mean 0.138 A has b = 4.5 million h, 5.7 times the whole drive. The card does not say so. The flat prior run in the same route covers in 96 to 100 % and accepts no unsafe release, but the mark uses the other prior. "It promises 95 %" is also not what a credible bound says: it promises 95 % under its prior, and the next card (CBI) is scored in exactly that sense.
- Correction: mark the two priors separately, or name the route "Bayesian with a prior from the unchecked twin" and add "the prior weighs as much as 4.5 million h without an event".

### M6. validation_target.cbi: no release for which the belief holds was tested
- Where: `routes.py:674`: "The belief itself is false for R1.0 and R1.1."
- Misleading: with epsilon = 0.1 A it is false for R1.2 too (0.27 A). The author's epsilon fits none of the three. The mark conditions on the belief being false, although the method states a confidence over the belief and keeps it (0.951).
- Evidence: at a true rate of 0.1 A the rule accepts in 92 % (h.py), with 0.28 of the zero-failure hours. The card does not show this.
- Correction: "The belief is false for all three releases"; add the 92 %; mark "right under its assumption, unsafe if the belief is false".

### M7. acceptance_criterion.prb and absolute: a norm is called wrong because it differs from another invented norm
- Where: `routes.py:429` and `:467-492`; headline "whose true risk is known ... a wrong one".
- Unfair: the true risk is known, the acceptable risk is not. It is the author's `synthetic` limit, and SPEC section 4 says the scale "says nothing about acceptable risk". PRB is "wrong" for accepting R1.0, which has 0.056 of the risk of the author's average driver over all groups. The variant scored is k = 1 over all groups, while the card's own formula demands k > 1 and the text recommends "each group alone". "Absolute value" is "wrong", although the reference is itself a set of absolute values per group of the same order (SPEC section 4, Kröger).
- Correction: mark the four criteria "no verdict" or "stricter / laxer than the limit of RX-1", and say that the limit is invented.

### M8. acceptance_criterion.mem: real-world limit against rates that are 100 times too large
- Where: `routes.py:458-464`.
- Misleading: the 1e-5 per person and year is not scaled, the rates are; the neighbouring route `absolute` divides by SCALE. "Would fail from 1,087 vehicles on" becomes about 108,700 at real scale, and the use of the limit 0.09 % instead of 9 %. The risk is averaged over all 500,000 residents, not over exposed persons. The value 1e-5 has no source on the page; the code comment says "ASSUMPTION; the source was not read".
- Attribution: the cited Kläs et al. ([paper](https://ceur-ws.org/Vol-2916/paper_9.pdf)) say that MEM leads to "very challenging safety requirements" and stricter targets than PRB, and give no number. The card shows the opposite and does not mention it, while contradiction C01 on the same page does.
- Correction: divide the rates by SCALE, label 1e-5 as an assumption, and add "with the risk spread over all residents; per exposed person it is stricter".

### M9. acceptance_criterion.reference_driver: the shown failure depends on two choices
- Where: `routes.py:506-528`.
- Unfair 1: "excuses the errors that he shares with the system, above all speed near hidden places" holds only for a driver who inherits the speed of RX-1. That is the UN R157 construction and should be named. With the careful driver of the PRB card (0.75 s, slower at crossings) the excused share in R1.0 falls from 19 % to 0.0 % (f.py). The 1.1 s driver is "average" in one route and "careful" in this one.
- Unfair 2: the rule is tried on random encounters from use ("passes with probability 0.25"). The route's own `needs` names parameter ranges. Searched over the parameter box, 1,000 runs pass with probability below 0.001, for R1.0 and equally for the safe R1.2 (i.py). The real weakness is the opposite of the one shown: the rule rejects every release.
- Correction: "a reference driver who keeps the speed of the system, as in UN R157, excuses ..."; add the result of a search.

### M10. small_probability, all importance sampling routes and subset: only problems with a trap were used
- Where: `routes.py:774`; `stats/rare.py:549-551`.
- Unfair: `rare.problems()` has ten problems. The audit takes the three built to hide a region or mechanism and LS-02, and leaves out the linear ones (2, 10 and 100 dimensions, rotated) and the four branches. It also drops `multi_is`, the usual remedy with several design points, which is in the same file. The card does not say so.
- Evidence (a.py, 40 repetitions): on linear problems mean-shift sampling gives 1.00 with 0 to 2.5 % misses. `multi_is` gives 1.00 with 2.5 % misses on all three trap problems. In fairness: with one design point the method also fails on the four branches (0.68, 95 % misses), so the warning itself is right.
- Correction: add one plain problem and `multi_is` to the table, and write "three problems built to hide a second region or mechanism". Rename the route to "with one design point".

### M11. unknowns.good_turing: the weakness belongs to the inequality, not to the method
- Where: `routes.py:1532-1541`: "it alone makes 44 times A", "The margin falls with the root of the encounters: a reserve of 0.1 A would need 3e+11 encounters".
- Misleading: this is true for the McDiarmid-type bound that the author chose, not for missing-mass bounds in general.
- Evidence (d.py, h.py): for Poisson sampling with n encounters expected, G = sum of 0.5^(N-1) over the types seen and L = ln(2/delta): P(M <= [G + L + sqrt(2GL + L²) + 2L]/n) >= 1 - delta (Chernoff on the independent indicators, twice). In this world it covers in 100 % of 4,000 repetitions and gives 2.7e-5 instead of 3.9e-3, that is 0.30 A instead of 44 A. The reserve of 0.1 A is reached at about 4e6 encounters, not 3e11.
- Correction: "With this distribution-free bound ..."; drop "3e+11", or give the tighter bound beside it. The point that seen conditions no longer count as missing is right and is the better failure case.

### M12. unknowns.capture_recapture: compares two different populations
- Where: `routes.py:1577, 1590`: "that is 1.5 missed. The audit knows at least 4 that both missed (one behaviour outside the list, three hidden conditions)".
- Unfair: the 14 items are hazard topics. The three hidden conditions are triggering conditions, which neither analysis was asked to list; the HAZOP card says "The behaviour is found, its cause is not". Of the counted kind, one was missed. An estimate of 1.5 is good.
- Correction: "1.5 missed; the audit knows one topic that both missed." Keep the simulated shared checklist as the failure case.

### M13. simulator_credibility.corner: counter-example on the wrong variables, wrong source
- Where: `routes.py:1622-1662`; `knowledge/routes.yaml:108`.
- Unfair: the route is "the worst value of each uncertain parameter" of the simulator. The counter-example varies start distance and arrival time, which are scenario variables that random simulation covers. For the parameters that really are uncertain (detection, braking, latency) the 10 % corner lies above the truth (1.59) and the 5 % corner at 0.94. The mark is typed `False`. The card also does not say that its second example uses a detector fixed at 12 m (`:1641`); with the real detector the factor is 1.9 instead of 2.1 (e.py).
- Attribution: source `degelder2025` ([arXiv:2507.22429](https://arxiv.org/abs/2507.22429)) compares density estimators for scenario parameters. I found nothing in it on parameter corners or simulator credibility (checked with a summarising fetch tool).
- Correction: score the simulator corner only ("holds with 10 %, not with 5 %"), move the ridge example to scenario testing, remove `degelder2025`.

### M14. update_carry_over.impact_analysis: weaker than the project's own impact analysis
- Where: `routes.py:1888` (trace = scenarios whose speed policy number changed).
- Straw man: impact analysis follows effects, not only changed numbers. The project's own does: `cl08_measures.yaml:32, 55` traces "More HB-2 events when the cap starts late" to LS-05 and LS-06, and `:105` says both "are computed again". These are the two scenarios the route calls "missed". The missed effect is 0.0010 A.
- Correction: name the route "trace by changed parameters only" and add that the impact analysis of the work products finds both.

### M15. hazards.stpa: "Misses ... execution errors" because step 4 was not done
- Where: `routes.py:311`; `cl06_hazards.yaml`, topic "Rolling back, or more drive than commanded".
- Straw man: STPA has a step for loss scenarios, which includes actions that are commanded correctly and not carried out ([Thomas, STPA introduction](https://psas.scripts.mit.edu/home/wp-content/uploads/2020/07/JThomas-STPA-Introduction.pdf), "Control actions not executed or not followed properly"). The route's own idea text names loss scenarios. The work product stops at the table of unsafe control actions.
- Correction: "Our STPA stopped at the unsafe control actions; without the step on loss scenarios it misses execution errors."

### M16. triggering_conditions.falsification: uniform random search stands for the cited methods
- Where: `routes.py:338-368`.
- Straw man: the cited survey and papers (corso2020, moss2023) are about guided search, some of it for likely failures. "98 % of the failures contain a value more than 4 standard deviations from anything in use" follows from uniform sampling of a box whose limits the author set, not from falsification.
- Correction: put "uniform random" into the name and the insight, and add "a search that rewards likely failures avoids this".

### M17. budget_split: equal protection is judged by its own principle
- Where: `routes.py:1409` (`top <= 3.0`, top = allowed harm per episode over the group average).
- Unfair: harm in proportion to episodes is the definition of equal protection, so it scores 1.0 by construction (a test asserts it). "Proportional to human" fails because it pursues another aim. The factor 3 is the author's. The problem text gives the rule but not that it is the first route's own principle.
- Correction: add "The yardstick is equal protection itself; the other two are measured by how far they depart from it", and mark them "departs" instead of "wrong".

### M18. unknowns.surprise_rate: the hidden conditions were sized so that this test sees them
- Where: JSON `why`, `use_when`; SPEC line 157: "H1 and H2 occur often enough to be met in the confirmatory drive"; `nature.yaml:13-19`: they lie "inside the claim of the surprise test (15 to 30 %)" and are "frequent".
- Unfair in favour of RX-1's own route: "the only route here that finds a condition nobody listed" is shown on conditions chosen to be found. The card does not say so. The third, rare condition was not found.
- Correction: add "Two of the three conditions were placed inside the range that this test claims to see; M5b and M8 report what happens outside."

### M19. clause8_measures: three measures are scored from different starting points
- Where: `routes.py:2093, 2111, 2132`; ODD restriction is judged on `out["R1.0"]`.
- Unfair: the novelty cap is applied to R1.1 (1.23 A) and is "right". The ODD restriction is judged on R1.0 (9.61 to 2.91 A) and is "wrong", although on R1.1 it gives 0.54 A, acceptable by the same limit. The fixed cap is "wrong" after dividing the known risk by 29. The page gives no rule for measures.
- Correction: no right/wrong for measures; show the factor on known and hidden risk from the same release.

### M20. known_risk_structure.sum_over_ls: "Each cut costs" is the price of Bonferroni
- Where: `routes.py:1045-1050, 1082`: "a hundred 28 times (20 times the pooled one)".
- Misleading: the example has m scenarios of equal weight. The pooled count is then a valid bound for the sum whatever m is (1.36, same JSON row), and exact or gamma methods exist for unequal weights. The cost comes from bounding every scenario alone and splitting 5 %.
- Correction: "Each cut costs if every scenario gets its own bound and a share of the 5 %."

---

## Minor

| No. | Route | Where | What is wrong | Evidence | Smallest correction |
|---|---|---|---|---|---|
| m1 | triggering_conditions.causal_2x2 | `routes.py:401`, insight | "Off by a factor of 4.2, because the twin sees too far" names one cause of several. "The sign survives a wrong twin" generalises from one pair in one world. | Twin 3.1e-4; twin with nature's shorter distance 6.0e-4; nature 1.3e-3 (g.py): distance explains a factor of 2.0. | "because of distance, tail and friction"; "survived here" |
| m2 | known_risk_structure.modular | `:1206` | "Ten frames in a row are missed with probability 0.061 in nature" is an assumption of the kernel (one detection distance per encounter), not a result. | `frames`, `:1172` | "in this model, where the distance is drawn once per encounter" |
| m3 | dependence.independent | `:1338` | "Its direction cannot be guessed": the card itself explains both directions. 0.95 in LS-01 is only 2 standard errors from 1. | JSON: relative standard error 0.022 | "must be worked out per scenario"; print the error |
| m4 | simulator_credibility.control_variate | `:1735` | "As narrow as with 92 times as many real runs" rests on a correlation of 0.998 between invented nature and twin. Not on the card. | JSON `numbers.correlation` 0.9976 | add the correlation and "here" |
| m5 | release_argument.claims_defeaters | `:2047, 2053` | "Right" is `unlisted_encounters > 0`, the result of the surprise test, not of the argument. | code | "no verdict", or say who stopped R1.1 |
| m6 | monitoring.fixed_poisson | `:1978` | "Nobody will believe after two years" has no number behind it. | JSON: 13 % after one year, 22 % after five | give the two numbers |
| m7 | unknowns.surprise_rate | `:1465` | The found/expected ratio of one drive (1.036) is used as a detection probability; above 1 is impossible. No effect on the verdict. | JSON `share_found` | use the review power, about 0.96 |
| m8 | update_carry_over.not_worse | `:1861`; `routes.yaml:125` | "False for 4 of 6 criteria" uses a threshold of 0.1 %; the increases are 0.5 to 1.1 %. The abstract of zhao2020update speaks of a move to a less stressful environment, and C10 says the other source does not cover software changes. | JSON `fixed_cap.numbers`; [abstract](https://arxiv.org/abs/2008.09510) | add "by about 1 %" and "sources treat a change of use, not of software" |
| m9 | triggering_conditions.inductive | `:326` | "Wrong" for a list that gives no number or decision; HAZOP and STPA get "no verdict" for the same reason. | JSON | "no verdict" |
| m10 | small_probability.evt | `rare.py`, `evt_gpd` | The threshold (top 2 % of the runs) is the author's and not on the card; `bimodal` was built against near-miss methods. On the plain linear problem it also fails (0.67, 30 % misses), on four branches it works (1.01, 0 %). | a.py | state the threshold; add these two results, which are fairer and support the verdict |
| m11 | small_probability.subset | `subset_simulation` | The failing bound is the author's t interval over 5 runs, not part of the cited method. 7 % misses in 200 repetitions do not differ from 5 % (p = 0.13). | j.py | "with a t interval over five runs" |
| m12 | hazards.hazop | `:299` | "Misses 4 of 14 topics" describes one analysis by one author; a HAZOP is a team study. The effort line says so, the finding does not. | JSON `effort.note` | "Our HAZOP, by one author, misses ..." |
