Historical record. Later corrections: see journal and ledger.

# T8e: corrections of the route comparison
An independent reviewer read all 52 routes: `<work>/sotif-work/review/routes-review.md` (9 critical, 20 major, 12 minor). I read it completely and accept it. Correct everything before the map is published. If you can show with a computation that a finding is wrong, do not apply it and write the evidence into your report.
New worktree `<work>/wt/T8e`, branch `task/T8e`, up to date (official R1.2, truth rebuilt, routes recomputed).

## Rulings (they go into the ledger as R-14)
1. **Marks are computed, never typed** (M1). Every route has a rule in code that turns numbers into a mark. No literal True or False. Remove the lists in `test_routes.py` that force a result; test instead that the mark follows from the stored numbers, and that a changed number changes the mark.
2. **One published rule per kind of route** (M2), shown on the page:
   - *Release rule* (validation target, structure, acceptance test): two results are shown separately: accepts an unsafe release in how many % (must be <= 5 %), accepts the safe release in how many %. Mark: `safe` / `unsafe`, plus `accepts R1.2: x %`. A rule that never accepts anything is marked "safe, but of no use here".
   - *Bound*: `holds` / `does not hold` at its nominal level, only if the method promises a bound (C7). Unbiased estimators are judged by construction or with enough repetitions; print the standard error (C3).
   - *Criterion* (MEM, risk balance, absolute value, reference driver): no right or wrong. Mark: `stricter` or `laxer than RX-1's invented limit`, with the factor (M7).
   - *Finder* (HAZOP, STPA, lists, falsification, coverage, unknowns without a bound): what it found and what not. No right or wrong (m9).
   - *Measure*: factor on known and on hidden risk from the same starting release (M19). No right or wrong.
   - *Split*: distance to equal protection, `departs`, with the sentence that the yardstick is the first route's own principle (M17).
   - *Argument, monitoring, update*: what was caught, what was not; false alarms.
   Every method is scored in its correct use. A misuse is shown as the failure case and named as a misuse.
3. **Same input for compared methods** (M3, M4). Known and hidden risk are two columns, everywhere the same way.
4. **Priors and beliefs** (M5, M6): the two priors of the Bayesian route are two rows; print the weight of the prior in hours; the conservative Bayesian route also shows a case in which its belief is true.
5. **Rare events** (M10): add at least the plain linear problem and the four branches, and the variant with several design points; say in the name how many design points are used.
6. **Good-Turing** (M11): check the tighter bound of the reviewer yourself (derivation and coverage). If it holds, show both.
7. **Scale** (M8): anything compared with a limit from the real world is divided by SCALE.
8. **What favours RX-1's own method is said too** (M18, C2, m7).
9. Wording: "here" and "with these choices", never "the method fails" from one world. What depends on a parameter of the author names the parameter.
10. All numbers in texts are formatted from computed values (C1). No typed result.
All other findings: the reviewer's smallest correction.

You may edit: `mock-l4/rx1/audit/routes.py`, `mock-l4/rx1/stats/{rare,unknown}.py` (additions only), `mock-l4/tests/test_routes.py`, `mock-l4/tests/test_site.py`, `mock-l4/rx1/report/routemap.py` (score text, headline, marks), `mock-l4/rx1/report/chain.py` only where it quotes a route, `/knowledge/routes.yaml`, `/knowledge/sources.yaml` (attributions), `mock-l4/evidence/audit/routes.json`, `mock-l4/site/*.html` through `make site`. If `docs/` or `mock-l4/SPEC.md` say something that a finding corrects, list the place in your report; do not edit.
The scorecard (branch task/T8c, `rx1/audit/scorecard.py`) reads `routes.json` for M9 (documented, executed, one failure case per executed route). Keep these fields or tell me the new names.
CPU: two long jobs share the 2 cores. `nice -n 5`, chunks below 280 s, `--only` while you work; one full run at the end. No other agents. No push.

Report: append to `<work>/sotif-work/reports/T8a.md` (table: finding -> done / contested with evidence). Final message at most 180 words: status, commits, tests, contested findings, the new headline numbers.
