Historical record. Later corrections: see journal and ledger.

# T7c: automatic checks of the standard process

Status: DONE_WITH_CONCERNS. Branch task/T7c. **checks.py is frozen** (last commit 6b789d6).

## Built
- `rx1/process/checks.py`: `CHECKS` (38), `run_checks(evidence, workproducts, context)`, `context_from_nature(plan, world)`,
  CLI `python3 -m rx1.process.checks <folder> [--world f.yaml]`.
- `tests/test_process_c.py`: every check has at least one corrupted input of its own; clean and gate-stopped release pass.
- Hook for run.py (not edited): context = {"logs": logs, "proving_ground": ProvingGround, "other_releases": {release: evidence}};
  names with passed = False go into failed_checks. run.py does not keep the ProvingGround object: use context_from_nature(plan, world).
  Call after the operation step (checks read all 8 files).

## Adapted to the fix round (R-12, R-13; mock-l4 up to 6ee16e3, process code of 7e31794)
- New: rare_factors_are_named (counted in the stored rows), rare_combinations_are_stored, thin_combinations_are_carried,
  rows_agree_with_simulation (incl. claimed error at most 20 %), every_number_is_finite.
- Changed: routes (measured shares, 10 % + 3 SE), no_encounter_without_scenario (stipulated, not a constant zero), point estimates and counts
  against the simulation, correction and verdict checks to the new evidence keys.
- False alarm found and fixed: twin_outcomes_match_log ignored the sampling noise of the twin. With few twin runs (heavy test, fixture values
  left in place) it fired on LS-09 in 3 of 3 programmes; at the full 500,000 runs the same weakness was smaller but real. It now tests
  both counts together. The heavy test now runs at full size; a fast test covers the case.

## Results
- fast + heavy (--heavy): 52 passed. Fast part alone about 65 s wall on the loaded 2-core machine (the < 40 s target is missed there).
- 13 clean replicate programmes on the final code, 38/38 in every one, **no false alarm**: prior world R1.1 seeds 101, 102, 103, R1.2 104, 105,
  R1.0 205 (stopped at the gate); toy worlds R1.1 9200, 9201, 201, 202, 204, R1.2 9202, 203.
  (R1.1 seed 103 is conditional by the programme itself: TEST-101, 12 % of q in LS-04. No check fails.)
- Before the last change to the outcome check (which only widens it): 2 worlds with a hidden glare condition. R1.1 (seeds 9101, 9102): only
  a_tail_family_fits failed, as the programme's own critical check did. R1.2 with the finding: 38/38.
- Full mode, one programme (R1.1 seed 101) with the run numbers cut to 2,000,000 minimum and a budget count of 1: 38/38. Also before the
  last change. Full mode at the planned run numbers was not finished (stopped to free the heavy lock).

## Decisions
- A release stopped at the gate: checks that read later steps return passed, "not applicable". Missing raw data or broken files: fail.
- Thresholds (ASSUMPTION, fixed on toy worlds only): shares of night and wet road 10 % + 3 SE; rate factor 3 against lam_plan; median of x9
  0.03 in ln and 5 SE; P(HB)/P(collision) factor 1.5.
- Crude sample (D7): own line integral of variable 9 over 50,000 crude rows of the other variables, one-sided.

## Weakly covered
- Encounters without a scenario cannot be measured in the mock (stipulation; repeated are rule, scenarios with data, shared HB-2 count).
- Crude sample cannot speak where failures are rare in the other variables: LS-03 and LS-04 see essentially no harm, LS-09 is noisy.
- Files have no time stamps: order is shown by the hash chain only. A consistently rewritten chain with an unchanged plan passes files_in_order.
- The log has no districts and no hour. proving_ground checks use the private helper credibility._twin_runs.

## Not verified
- Nothing was run on the RX-1 world. Thresholds could fire there; that is a finding to examine, not a reason to tune after the fact.
- False-alarm rate over 200 clean seeds (M7) not measured (13 programmes here). Stated rates are model-based.
- Cost per release: about 1 to 2 minutes for programme plus checks on the loaded machine.

## Seen while merging
- The merge diff showed the overseer's ledger note of 07:35 (the overseer knows part of an outcome on the real world; it names no check).
  Nothing was changed because of it. rx1/audit was not opened.

## Checks
| name | clause | reason and false-alarm rate (none stated = deterministic) |
|---|---|---|
| work_products_complete | 5-13 | A dead link, a missing label or an item without a neighbour means that part of the argument carries nothing |
| criteria_and_events_linked | 6.5 | A hazardous event without a serious and a fatal criterion is never counted against anything |
| encounter_rule_closed | 6, 9 | A gap leaves an encounter without budget; an overlap counts it twice |
| triggering_conditions_tested | 7, 10 | A triggering condition without a test result is known and not treated |
| plan_hash_unchanged | 9 | A plan changed after data were seen makes every bound worthless |
| plan_follows_rules | 9 | A plan that was edited and hashed again still differs from what the frozen rules give |
| files_in_order | 9, 12 | Files carry no clock; the order plan before data before verdict is shown only by the chain of hashes |
| budgets_and_reserves | 9 | Budgets set by test effort, or reserves that were spent, hide concentrated risk |
| error_shares_add_up | 9, 12 | Bounds that together use more error rate than the attempt has do not hold at the stated confidence |
| gate_and_missing_steps_consistent | 9, 12 | A release that stopped must be rejected and have no results; one that did not stop must have all of them |
| evidence_of_this_release | 9, 12 | Evidence of another release, seed or attempt, or a result carried over, says nothing about this release |
| counts_follow_from_logs | 9, 11.4 | Numbers that do not follow from the logs were typed, taken from elsewhere or mixed with seeded cases |
| units_are_independent | 9 | Frames or repeated rows counted as encounters shrink every bound; independent encounters do not come in equal blocks. False alarm below 2^-30 |
| rate_bounds_carry_the_clusters | 9 | Clustering in drives makes a rate less certain than its total count suggests; the bound has to carry it |
| routes_represent_the_trip_plan | 9 | Routes that do not represent the trips give rates for another operation. Shares of night and wet road off by more than 10% plus 3 standard errors fail; false alarm below 1e-3 for the smallest logs, far less for large ones. The mock log has no districts and no hour |
| rare_factors_are_named | 9, 12 | A factor or found condition met in fewer than 100 encounters has numbers that were not learned from data; it must stand in EV-exposure and in the verdict (VT-18, R-12) |
| rare_combinations_are_stored | 9, 10 | A rare combination of factors without rows of its own is judged on nothing: the log has to keep its first 100 encounters (R-13); deterministic |
| thin_combinations_are_carried | 10 | Detection can be wrong for one combination of factors only. TEST-101 has to judge every combination with 30 rows and to name the others with their share of q; above 10 % the verdict carries the condition |
| no_encounter_without_scenario | 9, 11 | Events without a scenario are risk that nobody counts. The mock logs only encounters of the rule, so their absence is a stipulation and no measurement; repeated here are the rule, the scenarios with data and the one count of HB-2 |
| twin_detection_matches_log | 9, C.1 | A twin that detects better than RX-1 did on the road underrates every risk. Median of x9 off by more than 0.03 in ln and 5 standard errors fails; false alarm below 1e-5 |
| twin_outcomes_match_log | 9, C.1 | The twin has to produce hazardous behaviours and collisions about as often as the road. Fails beyond a factor of 1.5 fails, tested on both counts (binomial share of the log in their sum, p below 1e-5), so that few events in either cannot fire it; false alarm below 2e-4 |
| proving_ground_correction_applied | 9, C.1 | A proving-ground result that is not fed back leaves the twin with a braking it does not have. After the correction the runs that made it agree with the twin; deterministic |
| twin_equivalent_on_test_runs | 9, C.1 | Without equivalence on runs that did not tune it, the twin is not shown to fit, dry or wet, for any group |
| a_tail_family_fits | 9, C.1 | A tail that no family fits is extrapolated from nothing |
| parameters_away_from_limits | 9 | A parameter that ends at a limit of its range was stopped there, not estimated. For a tail shape only the heavy end counts: the light end of t and gpd is no risk, the other families cover it |
| severity_function_is_the_contract | 10 | Swapped or altered injury curves move harm between the tiers. Points of every block against the independent implementation of the contract; deterministic |
| fatal_not_above_serious | 10 | A fatal injury is also a serious one, so no scenario has more fatal than serious risk |
| crude_sample_agrees | 10, 11 | Weighted rows can miss a second region of failures, so an independent crude sample of the same block (variable 9 integrated exactly) must not find more harm than was used, by 5 standard errors plus 10 % (the limit of R-12); false alarm below 1e-4. One-sided: where failures are rare in the other variables the sample sees almost none and cannot speak (in the toy programmes LS-03, LS-04) |
| rows_agree_with_simulation | 10 | Line integration and random simulation are two ways to the same number; where they disagree on serious harm by more than 4 standard errors and 10 %, or the rows claim an error above 20 %, one is wrong or says nothing (R-12). A replicate has no simulation and nothing to compare |
| simulation_bounds_follow_counts | 10 | The bound must be the one that the counts give: all families, their factors, bounded weights and no credit without it. The count is held against the simulated mean (full mode) or the line integral (replicate), of which it is a draw; false alarm below 4e-4 |
| every_executed_test_has_a_quantity | 10 | 'Passed' without a number cannot be judged, and a test that was not executed is never passed |
| every_surprise_reviewed | 11.4 | A surprise that nobody reviewed may be the unlisted condition. Beyond the frozen level, counted again from the log; deterministic |
| seed_power_is_measured | 11.4 | A power claimed from too few, missing or uncounted seeds makes the unknown term too small. Seeds found against the review probability has a false alarm below 2e-4 |
| unknown_term_follows | 11.4 | The unknown term has to follow from the finds, the hours, the worst power and the cap of the plan |
| every_number_is_finite | 12 | A bound that is missing, zero or no number passes every comparison (R-12); deterministic |
| verdict_follows_from_inputs | 12 | A verdict that does not follow from its inputs was written, not computed |
| failures_reach_the_verdict | 10, 12 | A failed test or a failed check of a step that the verdict does not mention is lost |
| field_process_ready | 13 | A field process that was not rehearsed, or that misses the finds of the drive, will not stop the fleet |
