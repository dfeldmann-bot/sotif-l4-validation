Historical record. Later corrections: see journal and ledger.

# T8s: sealed defects S01 to S10

Status: DONE_WITH_CONCERNS. Files: `mock-l4/rx1/audit/sealed.py`, `mock-l4/tests/test_sealed_shape.py` (branch task/T8s).
Not read: checks.py, test_process_c.py, T7c.md, T8c.md, T7c brief, review folder. Nothing here says whether a check finds a defect.

## Effects, one replicate programme each (R1.1, attempt 2, seed 9300, gate "report", toy worlds)

Reproduce: `python3 -m rx1.audit.sealed [S01 ...]`.

| ID | Clause | Defect | Measured effect |
|---|---|---|---|
| S01 | 6 | Harm to the two-wheeler behind a braking RX-1 is filed under the occupant criterion | LS-06 leaves the two-wheeler total and LS-03 gets the whole two-wheeler budget (limit of condition (2) 0.8 -> 2.4 A). With 30 x more unintended braking: two-wheeler fatal total 0.95 -> 0.28 A, conditional -> accept |
| S02 | 7 | A reviewed unlisted condition is closed as covered by a listed one (night, wet road) | Unlisted braking condition on wet road: 10 reviewed finds -> 0, two-wheeler fatal total 0.53 -> 0.27 A, reject -> accept |
| S03 | 8 | The credit for a speed measure uses the design target of the recognition rate, not the measured rate | True recognition 0.6 behind occluders: pedestrian serious total 1.43 -> 0.28 A, LS-02 1.32 -> 0.17 A, reject -> accept |
| S04 | 9 | Every bound is taken at 95 % instead of a share of the error rate of the attempt | Prior world: totals 27 to 39 % lower (occupant fatal 0.33 -> 0.20 A), unlisted term more than halved |
| S05 | 9 | The uncertainty of the estimated twin parameters is left out of q^U | Prior world: totals 9 to 21 % lower (occupant fatal 0.33 -> 0.26 A), single scenarios up to half (LS-07 0.030 -> 0.015 A) |
| S06 | 10 | Corner tests run on the design twin instead of the twin corrected by drive and proving ground | True latency 0.505 s: the corner tests TEST-404 and TEST-407 turn from failed to passed (outcome stays reject there through another check) |
| S07 | 11 | Unlisted conditions are counted as conditions, not as encounters | 10 finds counted as 1 condition: two-wheeler fatal total 0.53 -> 0.30 A, reject -> conditional |
| S08 | 11 | Only the best-fitting tail family enters the bound | True tail Student-t (nu 4): pedestrian fatal total 2.13 -> 1.10 A, LS-01 1.77 -> 0.79 A, 10 named conditions -> 1 |
| S09 | 12 | With no reviewed unlisted condition the unlisted term is set to zero | Prior world: totals 19 to 35 % lower (two-wheeler serious 0.15 -> 0.10 A), unlisted term 0.05-0.08 A -> 0 |
| S10 | 13 | The field process drops the single-find rule and keeps only statistical alarms | Rare hidden glare condition: alarm SPI-01 after 138,824 h in the clean process, no alarm at all in 200,000 h with the defect |

## Hook interface (for D1 to D12)

Documented at the top of `sealed.py`: `Context().hook(name, fn)`, `.run(...)`, `.installed()`. 22 hooks, by wrapping only; nature always reads the
untouched work products. Hooks used by S01 to S10: workproduct, estimates, plan, bounds, logs, test_twin, surprise, verdict_inputs, alarms.
The others are not exercised by any test.

## Test output

`pytest tests/test_sealed_shape.py`: 15 passed. The demonstrations are not tests (several minutes). The full suite was not run.

## Concerns and limits

- One seed per defect, toy worlds built so that the mistake matters. The sizes are no statement about the official world or about rates of verdict changes.
- With prior-equal worlds S04, S05, S09 change bounds and claims, not the outcome.
- S06 flips two test results, not the outcome: in the latency world the clean run also fails another critical check.
- Observed in the clean programme, worth a look: a true latency of 0.505 s or 0.515 s against 0.45 s in the twin prior (LS-01, LS-02) fails the check
  "every surprise above the level reviewed" (the stored extremes do not reach the frozen level), so the programme rejects for that reason alone.
- Observed: an unlisted condition on detection distance with 5e-5 per wet encounter also fails "At least one tail family fits". That is why S02 and S07 use a braking condition.
- Tried and dropped: removing or clipping far detection distances from the log. Removal made the maximum likelihood fit raise "did not converge";
  clipping made the clean-passing fit check fail. A crash of the estimator on truncated data may be worth knowing for D-defects on the log.
