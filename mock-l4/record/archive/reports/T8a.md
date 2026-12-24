Historical record. Later corrections: see journal and ledger.

# T8a alternative routes: report

Branch `task/T8a`. `mock-l4` and `task/T7` (d9222df) are merged into it. Files: `mock-l4/rx1/audit/routes.py`, `mock-l4/tests/test_routes.py`, `mock-l4/evidence/audit/routes.json`, `knowledge/routes.yaml` (new step `clause8_measures`, row `defensive_is_betting`).
This report contains no value of the truth, because it lies outside the audit folders. All numbers against the truth are in `routes.json` (fields `why`, `failure_case`, `numbers`).

## Built
- `ROUTES` (49 functions) and `run_all(quick) -> list[dict]`. Keys are `<step>.<route>`: the bare ids of `routes.yaml` are not unique (`sprt` occurs in two steps).
- `python3 -m rx1.audit.routes` writes the evidence file (full mode, 7 min on a free machine); `--quick` only prints; `--only KEY ..` recomputes single routes in the existing file.
- Each row: problem, numbers, right / wrong / no verdict, bound with coverage and repetitions, effort (runs at 10 s, road hours, hours at real scale), defects it sees, cannot see, and is silently harmed by, failure case, when to use it.
- `betting_upper`: valid upper bound for a bounded mean (Waudby-Smith and Ramdas, one-sided, mixture over eight fixed bets), with tests of coverage.
- The file also holds a run of the process itself (R1.0, R1.1, replicate mode, seed 801, attempt 1 and 2) for comparison. Not an official run. It used the final process code (d9222df).

## Executed
49 routes: the 45 that `routes.yaml` already assigned to `rx1.audit.routes`, the three Clause 8 measures of SPEC 7, and the betting bound asked for in the brief. No italic route was left out. Routes with `executed_in: null` stay documented only; they are listed in the evidence file.

## How to read "right"
- Verdict routes: right if no unsafe release is accepted with more than 5 % probability. For the plain criteria: right for all three releases.
- Estimators: mean estimate between 0.8 and 1.25 of the known value on every benchmark problem (the limits T5 uses for "biased"). I first had a limit of my own of 0.75, chosen after a look at results; it let stratified sampling pass although it misses the hidden island (0.77). With the limits of T5 it is wrong. A route can therefore be "right" and have an invalid bound (defensive IS with the normal interval, subset simulation). Read both fields.
- Budget rules: no scenario may carry more than 3 times the average harm per episode, and the safe release is not flagged. That is my definition.

## What was judged, not computed
- `sees`, `cannot_see` and `harmed_silently` are judged from the inputs of a route. Only those marked "(shown)" are demonstrated by a number.
- HAZOP and STPA were not carried out again. The analyses documented in `cl06_hazards` were scored.
- The link between real weaknesses of the twin and defeaters was made by reading the texts.

## Assumptions that carry results
- **Human drivers are invented** (average and careful, constants at the top of the module), not calibrated with crash data. The results on positive risk balance, on "proportional to human" and on the reference driver show how the method behaves, not how good people are.
- MEM: 1e-5 per person and year from memory of the EN 50126 tradition; source not read; labelled ASSUMPTION. Population and fleet are assumed.
- Reference driver: UN R157 was not read (also stated in `sources.yaml`), so its numbers are not used.

## Corrections made on the way
- Wald's textbook limits gave a release error above 5 % at the limit in 40,000 repetitions. The route now uses limits that guarantee 5 % and reports the textbook value beside it.
- My first theory for the crossover added two terms that do not add; it is now checked against the simulation.
- The text on independent speed and time gap first stated the wrong direction; a check of the kernel showed the opposite, and the text now says so.

## Tests
`python3 -m pytest tests/test_routes.py`: 18 passed in 57 s with three other jobs on the machine (34 s of processor time). Knowledge base: 24 passed, 1 skipped. The process tests were not repeated after the merge.

## Computing
About 45 minutes in total, more than the 30 of the brief: the full run was repeated once after my own corrections and once after the merge, and eleven rows once more after the change of the limit for estimators.

## For the overseer
1. **The process rejects both releases in the comparison run with the failed check "At least one tail family fits"** (R1.1: the only failed check). The outcome is right for both, but the check rejects by itself. I did not look for the cause; it should be known before the official run.
2. `evidence/audit/` is read as a release folder by `trace.evidence_problems` (you change `trace.py`).
3. Condition (2) with the factor 3 does not bind for scenarios with more than 37.5 % of the exposure of their group (LS-01 and LS-06): three budgets then exceed the 0.9 A of condition (1).
4. Quick mode reads line integrals of unchanged blocks from the evidence file. Without that file it computes them and takes longer.
5. `sources.yaml` has no entry for the betting bound itself (Waudby-Smith and Ramdas, "Estimating means of bounded random variables by betting"). The new row cites `ramdas2022`, `hesterberg1995` and `owen_mc`. The citation in the docstring is from memory; the proof is written out there and checked by coverage tests.
6. The evidence file has to be produced again if the frozen world, the kernel or the process code (surprise test, plan) changes. A test compares the hashes of the world only.

# T8d the step "structure of the known risk" (2026-12-23)
Branch `task/T8d`. New step `known_risk_structure` in `routes.yaml` with `sum_over_ls`, `modular` and `tc_sum`, all computed. Two edges, page entries, map page built again. No truth values here; see `evidence/audit/routes.json`.

- **Judged against the known risk only.** Hidden conditions have their own step. "Right" therefore means: R1.0 rejected, R1.1 and R1.2 accepted. The page text of `sum_over_ls` says that the sum used alone would release R1.1, which is not acceptable. The other steps judge against the total risk; the module text names this difference.
- **Only the structure is tested:** the simulator is taken as right for known conditions, one criterion (pedestrians, serious).
- **Modular:** five limits (detection, view, latency, braking, speed) that together stop RX-1 before the crossing. Checked in the kernel: no contact in any sample with all five kept. The limits are the best of 36 combinations for the route. An encounter outside any limit counts as an impact at full speed; anything milder needs scenario statistics and is no longer modular. The false start (LS-07) has no such condition and is added as it is.
- **Of the failure candidates in the brief,** the numbers show a pedestrian seen too late although detection suffices, conflicts created by braking, and correlated misses. Not shown: contact with a standing RX-1 (another harm group) and a hidden condition that acts on braking (nature has none).
- **Fixed:** `--only` replaced existing rows but did not add new ones. The 49 old rows are unchanged (compared).
- **How the full run was made:** the lock was held by the official run. The collision samples were computed one after the other by the unchanged function, stored in `/tmp`, and read by the CLI. About 7 minutes of processor time in total for the full mode, repeats included.
- **Tests:** `test_routes.py` 20 passed (42 s of processor time; 85 s elapsed at a load of 6). Knowledge tests pass. `test_site.py`: one failure, `test_map_holds_every_route_source_status_and_contradiction`, because line 117 expects exactly 49 executed routes and there are 52. The file is not mine to edit; the number has to become 52, or go.

# T8e corrections after the independent review (2026-12-23)
Branch `task/T8e` (base 7219049). All 41 findings are corrected, none is contested. No truth values here; the numbers are in `evidence/audit/routes.json`.

## What a mark is now
`mark(row)` computes `{state, word, more}` from the stored fields `score` and `bound`; there is one rule per kind of route in `RULES`, and the page prints these rules. No route hands a constant to its score or bound (tested on the source code). Tests check that every mark follows from the stored numbers and that a changed number changes it. The lists `VALID` and `NOT_VALID` are gone.

| Finding | Status | What was done |
|---|---|---|
| C1 sprt, number of an older R1.2 | done | The example is a fixed rate between the two rates; its share is computed. All numbers in all texts are formatted from values. |
| C2 novelty cap credited with the listing | done | Only the cap is added, no find is listed. My result agrees with the reviewer's old values. |
| C3 stratified, wrong by chance | done | Unbiased by construction, no mark from a sample mean. Mean and standard error are printed per problem, with the warning that the error does not know a region nobody met. |
| C4 "only method" | done | "The simplest method whose bound needs no knowledge of the failure region." |
| C5 subset, miss read as lost region | done | Share of bounds below the truth; lost runs are named for the hidden island only. |
| C6 naive, verdict | done | Says that no verdict on the known risk changes, and that unlisted conditions decide R1.1. |
| C7 bound for methods without one | done | `bound = None` for Chao1, capture-recapture and corner; not counted. |
| C8 HAZOP guide words | done | `breaks_when` in `routes.yaml`. |
| C9 LS-02 claimed, not run | done, and more | All seven sampling methods now run on the same six problems, LS-02 included (see below). |
| M1 typed verdicts | done | See above. |
| M2 correct use against misuse | done | Correct use is scored; the misuse is the failure case and is called misuse. One published rule per kind. |
| M3 C.2 chain, other input | done | Values of the same release; values carried over from R1.0 are the failure case, for the chain and for the sum alike. |
| M4 tc_union against another yardstick | done | Same function as `tc_sum`, judged on the known risk, with a cell "none of them". |
| M5 Bayesian prior | done | Two rows, `bayes` (flat) and new `bayes_twin`; weight of the prior in hours; coverage if the prior is right. |
| M6 conservative Bayes | done | Says for how many releases the belief is false; share accepted where it is true. |
| M7 criteria | done | `stricter` / `about equal` / `laxer` with the factor; the page says that the limit is invented. |
| M8 MEM, scale | done | Rates divided by `SCALE`; 1e-5 labelled ASSUMPTION; effect of the exposed group; the source's opposite result is mentioned. |
| M9 reference driver | done | Driver who keeps the speed of the system (as in UN R157) and one who chooses his own; random cases and cases spread over the ranges. |
| M10 only trap problems | done | Plain problem, four branches and `multi_is` added; number of design points in the names. |
| M11 Good-Turing | done, checked | Own derivation in the docstring of `missing_mass_upper_poisson`: Chernoff for the sum over seen types, Markov for the missing mass, delta/2 each. It gives the reviewer's formula. Coverage at least nominal for 5 distributions, 5 sizes and 3 levels (4,000 repetitions each). Both bounds are shown. |
| M12 capture-recapture | done | Counts hazard topics only. |
| M13 corner | done | Scored on simulator parameters; the ridge is the failure case for scenario variables; `degelder2025` moved to the dependence step, where it belongs. |
| M14 impact analysis | done | Trace of the work products and trace of changed parameters side by side. |
| M15 STPA | done | "Our STPA stopped at the table of unsafe control actions." |
| M16 falsification | done | Named "uniform random"; a search that prefers likely failures runs beside it. |
| M17 budget split | done | Yardstick named; "departs up to x times". |
| M18 hidden conditions placed for the surprise test | done | Said in the new field `favours`. |
| M19 measures from different starts | done | All from R1.0, known and hidden risk apart; from R1.1 in the text. |
| M20 price of a cut | done | "If every scenario gets its own bound and a share of the 5 %". |
| m1 to m12 | done | m1 causes and "for this pair"; m2 "in this model"; m3 standard error printed; m4 correlation printed; m5 the text says that the surprise test stopped R1.1; m6 the two rates; m7 review power instead of the ratio of one drive; m8 size of the increase, and what the sources treat; m9 no right or wrong; m10 threshold named, two plain problems added; m11 "our t interval over five runs"; m12 "by one author". |

## Found on the way
- **Several design points do not rescue importance sampling on LS-02.** The review recommends `multi_is` as the usual remedy (M10). It repairs all five textbook problems, but on LS-02 its normal-theory interval misses the truth far too often, although the estimate is right on average (200 uses of 50,000 runs). With the bounded-weight bound the same samples hold, and that bound is loose. I first wrote "LS-02 was not run with it" and corrected this after the test. This does not contradict M10: the reviewer did not try LS-02.
- **M17, one detail:** the human rate for errors that only machines make does not change how many scenarios are flagged for R1.2 between 0.1 and 1 times the rate of RX-1. The card says so.

## New and changed fields in `routes.json`
- Per route, new: `kind`, `score`, `mark {state: yes|no|none, word, more}`, `favours` (what helps the route in this comparison). `right` is gone. `bound.by_problem` is new; `bound.valid` stays.
- Unchanged for the scorecard (M9): `id`, `step`, `status`, `failure_case`, `numbers` (also `numbers.arrays` of `coverage.t_wise`), `documented_only`.
- Top level: `rules` and `official_run` (outcomes from `evidence/<release>/verdict.json`) are new, `main_path_of_the_process` is gone. `summary` per step: `executed, release_rules, release_unsafe, release_no_use, bound_valid, bound_not_valid`.
- 54 executed routes instead of 52.

## Places in files that I may not edit
- `mock-l4/SPEC.md` section 7: the line "Score: right verdict, valid bound, ..." (R-14 replaces it by one rule per kind). The table lacks `Bayesian, prior from the twin` and `importance sampling, several design points`; "mean-shift IS" is now "one design point"; the row "Known risk, structure" is not in italics although all three are executed.
- `docs/02-field-data-and-spis.md` line 27: the bound with (1+√2)·√(ln(2/δ)/N) is right for independent draws. For a drive of fixed length (Poisson number of encounters) the tighter bound of M11 can be named beside it. Line 62 uses the point estimate as if it kept the reserve; it needs an upper bound.

## How it was computed
- One full run over all 54 routes at the end. The long parts (collision samples, line integrals, rare-event benchmark) were computed before in pieces below 280 s, by the same functions, stored in `/tmp` and read by that run. A sample made in pieces was compared with one made by the real function: identical.
- After that run one row (`small_probability.multi_is`) was computed again, because a phrase in its text changed.
- Judged, not computed, as before: `sees`, `cannot_see`, `harmed_silently` without "(shown)", and `favours`.

## Tests
- `tests/test_routes.py` and `tests/test_site.py`: all pass on the final evidence and pages. Quick mode takes 107 s at a load of 5.
- `knowledge/tests`: 24 passed, 1 skipped; `check_sources.py` clean.
- The rest of the suite was run file by file. Eight tests fail, none because of T8e. All need an R1.2 without listed finds, and the official R1.2 has two:
  - 4 in `test_nature.py` and `test_process_a.py`: already repaired on `mock-l4`; with those versions of the two files they pass on my branch.
  - **4 still fail on `mock-l4` (782a995), checked on an untouched copy:** `test_world.py::test_every_ls_and_release_round_trip[LS-01-R1.2]`, `[LS-02-R1.2]`, `test_world.py::test_twin_takes_no_credit_for_the_novelty_cap`, `test_truth.py::test_random_worlds_are_valid_reproducible_and_different`. The first three ask the prior twin for R1.2; the last finds no free factor index for a random hidden condition beside the listed finds. If M8 or the operating characteristic uses random worlds with R1.2, it meets the same limit.
- A trial merge of `task/T8e` into `mock-l4` has no conflict.

# R-17 part C: a second route for "Coverage" (2026-12-24)
Branch `task/T8e`, `mock-l4` (f4d2559) merged first. New executed route `coverage.data_coverage` (documented before, source `degelder_cov2024`, of which only the abstract page was read again). No other row of `routes.json` changed.

- **Question:** how much of the driving, and of the known and the hidden harm of R1.0, lies in cells that a set holds? The cells are the combinations of the attributes of the t-wise route, so both routes use the same tests. Sets: the cells recorded in the first 500, 5,000, 50,000 and 800,000 h, the cells of the 3-wise suite, and as many of the most frequent cells.
- **Failure cases shown:** a hidden condition has no label, so its encounters are filed under a cell that counts as covered. The misuse is to choose tests by frequency: they hold most of the driving and little of the known harm.
- **Mark:** finder, no right or wrong.
- **Checks:** the rates of the cells agree with the truth table and with the product of the trip plan; the known harm agrees with the truth within the error of quick mode.
- **Not covered:** clear view and occluded crossings only (LS-01, LS-02), perfect labels, and the recording comes from the same use as the later driving (said on the card).
- `parameter_space` stays documented only.
- **To do for the scorecard (T8c):** `SCORECARD.md` and the chain page still say 54 executed routes; it is 55 now. Every step except the release argument has at least two.
- Tests: routes, site, frozen, journal, record: all pass. Knowledge: 24 passed, 1 skipped.
