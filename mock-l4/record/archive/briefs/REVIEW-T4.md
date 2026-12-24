Historical record. Later corrections: see journal and ledger.

# Review brief: statistics module (task T4)

Read-only review. Material: `<work>/sotif-work/review/T4-material/mock-l4/rx1/stats/*.py` and its tests `tests/test_stats_*.py`. This is a copy; do not look at any git worktree or at other files in `<work>/sotif-work`. Binding requirements: `<work>/repo/mock-l4/SPEC.md` (sections on verdict, unknown term, credibility) and `<work>/repo/mock-l4/PLAN.md` (T4 row and shared interfaces). The module's formulas carry a safety verdict, so an error that makes a bound too small is the worst case.

Do this, function by function:
1. Re-derive every bound yourself from the stated assumptions BEFORE you read the docstring's derivation. Compare constants, number of sides, union-bound shares, signs, which quantile, which extreme point.
2. For cited theorems (Maurer & Pontil 2009 Thm 4, Berend & Kontorovich 2013, McDiarmid, Zhao et al. CBI, Ville), check the constant against the original statement as you know it or can derive it; WebFetch on arxiv.org works if needed.
3. For worst-case claims over priors (`cbi_zero_failure_requirement`, `update_carry_over`), set up a small numerical linear programme over a grid of priors and compare over at least 50 random parameter sets.
4. For coverage claims, simulate at least one adversarial case per bound (not the case in the tests). Python/numpy, one process, under 3 minutes each.
5. State which claims the tests would NOT catch if the code were wrong (weak tests).

Report to `<work>/sotif-work/review/T4-review.md`: a table of findings with severity (Critical = bound can be too small or a proof is wrong; Major; Minor), file:line, what is wrong, the correct expression, and your evidence (derivation or numbers). Then the list of functions you checked and found right, with one line of evidence each. No praise. Do not edit the material. Do not start subagents. Return only: verdict, number of findings by severity, one line per Critical/Major.
