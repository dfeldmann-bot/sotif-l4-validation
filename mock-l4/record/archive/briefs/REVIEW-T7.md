Historical record. Later corrections: see journal and ledger.

# Review brief: the process code, before its one official run

After the official run nothing may be tuned. So errors must be found now. Material: `<work>/wt/T7/mock-l4/rx1/process/*.py`, tests `test_process_a.py`, `test_process_b.py`, report `<work>/sotif-work/reports/T7.md`. Binding: `mock-l4/SPEC.md` (2.6), rulings in `mock-l4/LEDGER.md`, `workproducts/cl09_strategy.yaml`, `cl10_tests.yaml`, `cl12_argument.yaml`. Forbidden for you as well: `rx1/audit/`, `<work>/sotif-work/reports/T3b.md`, `<work>/sotif-work/briefs/T3b.md`, heldout/, T4-planted-errors.md. Do not run the official seed 1 and do not call the process without a `world=` argument of your own (toy world: see the tests).

Questions, in this order:
1. **Can the upper bound of a criterion be too small?** Follow every term from the log to the verdict: rates, tail families with extremes, parameter region (which error share, one or two sides), delta method, recognition rates, random simulation, combination of factors (max or product, union bound), unknown term, power. Count the bounds and their error shares yourself for one AC and compare with the code. Check n used in "2,000 most dangerous of n".
2. **Can the outcome be more lenient than the work products say?** Compare the outcome rule, critical checks, gate, findings and attempts with cl09 / cl12 word by word. Look for a place where missing data, an exception, NaN, an empty list or a skipped test leads to accept.
3. **Is something decided after seeing data** (levels, families, seeds, row allocation, exclusion)? Is everything that matters inside the plan hash?
4. **Information leaks**: does the process use anything it could not know (hidden keys before they are found, unreviewed look-up rows beyond the level, `reviewed` of rows below the level, exceptions that reveal hidden factors)?
5. **Numerics**: compare q from the row method with `run_mc` in your own toy worlds that differ from the author's (other spreads, Student-t nu = 5, shifted medians, a factor multiplier changed) for at least LS-01, 02, 04, 05, 10: ratio and z. Rare harm that no row hits also hides from the error bar; look for that.
6. A small coverage study of your own: 30 replicate programmes (mode replicate) in one toy world whose q you compute by brute force: how often is q^U below the true q, per LS? Report the numbers. If a replicate takes too long, use fewer.
Two cores are shared; a long job of the truth owner holds the heavy lock, so run short jobs with `nice -n 5` without the lock, each below 5 minutes.

Report `<work>/sotif-work/review/T7-review.md`: findings (Critical = a verdict can be wrong in the unsafe direction, or a leak; Major; Minor) with file:line, evidence, proposed change; then what you checked and found right. No praise, no edits, no subagents. Return only: verdict, counts, one line per Critical / Major.
