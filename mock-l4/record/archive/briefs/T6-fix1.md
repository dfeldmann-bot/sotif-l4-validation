Historical record. Later corrections: see journal and ledger.

# T6, fix round 1 after the independent assessment

Report of the assessor: `<work>/sotif-work/review/T6-review.md`. SPEC is now 2.4 (rulings R-04 to R-07 in `mock-l4/LEDGER.md`). Merge `mock-l4` into `task/T6` first. The overseer already committed the rates of R-05 in your branch.

**Order matters: another task waits for `cl06_scenarios.yaml`. Do part A first, commit it, then part B.**

## A. Scenario file (and what must agree with it)
1. New keys per LS where needed: `L_p: 4.5` for LS-04 (partner length; W of LS-01..03 contains the partner). LS-10: `mode: hb_event` stays.
2. LS-08 variable 1 (lateral margin): the event starts 0.5 m off the path, so lo >= 0.6; variable 9 is the time from that moment.
3. Ranges (MA-09): oncoming speed to at least 25 m/s in LS-04 and LS-08; pedestrian speed to 6.5 m/s; deceleration in LS-09 down to 1.0 m/s² (friction 0.1); age: lower limit = lowest age that the injury curves support in your judgement (state it as ASSUMPTION; children get the value of that limit, not less harm than an adult); corridor W of LS-01 up to 15 m for groups.
4. View limit between LS-01 and LS-02 (MA-10): 10 m instead of 4 m, with the reason; hidden approach y_open of LS-02 accordingly up to 10 m.
5. HB-3 and HB-7 as in SPEC 2.4: LS-07 also covers a wrong plan (TC-14, TC-15, and wrong releases), rule row 36 follows CR-01. LS-10: every standstill in a live lane that traffic does not cause; adapt the rate text, keep `lam_plan` = hb_rate x vehicles.
6. One encounter per partner (MA-08); e_k defined for a reference vehicle (MA-06); R-05 recorded with its reason (MA-07); version 2.
7. Rule rows and attributes for the stipulated absent events (CR-02).
Update tests and derived numbers. Commit with message "Scenario file v2 (R-05 to R-07)".

## B. Everything else
- Critical findings CR-01 to CR-11: as proposed by the assessor, within the rulings of R-07. CR-03: restrict C-1, C-1.5, C-1.5.3 and the text of AC-two-* to front impacts; owner of the accepted limit = safety manager. CR-04: cap stays, new defeater, C-1.6 reworded, sensitivity for blind detection is a required part of EV-surprise. CR-05: freeze kinds, sizes, number: 2,000 seeds; kinds = shorter detection distance and longer braking distance; size = detection distance at most 30 % of normal, or the change of friction or latency with the same effect on the margin; list frozen with the plan; residuals against the twin frozen before the drive. CR-06: no credit for MOD-03. CR-07: 120 + 120 runs, equivalence limits per quantity (deceleration, latency, margin) with their derivation. CR-08: all families stay. CR-09, CR-10, CR-11 as proposed (CR-11: limit in C-1 and C-1.8, HE recorded).
- Major findings: do what the assessor proposes unless you have a good reason. MA-15: named groups (children, people over 70, riders) are reported by factor; a group above 3 times the scenario average needs a written decision by the safety manager before `accept`. MA-14: move the word list to `rx1/audit/hidden_words.py`; `trace.py` accepts it as an optional argument and never imports the audit package; the route `field` is allowed. MA-31: M1 needs valid evidence of the right release (interface: `evidence/<release>/<step>.json` with keys `release`, `step`, `input_hashes`, `result`). MA-05: field `leads_to` for every HAZOP row and UCA, checked.
- Minor findings: fix them unless wrong.
- For every finding you do not follow: one row in the report with the reason. Do not make the files longer than needed: prefer replacing text to adding text.
- `review_records`: add for each WP the result of the first assessment (date, `independent AI agent, not a human assessor`, result, findings) and what changed; `OPEN-01` stays open until the second look.
- Data and tests for later tasks must stay stable: do not rename keys that `rx1/` or the tests of others read (`variables`, `factors`, `e_k`, `lam_plan`, `L_e`, `mode`, `kernel`, `injury`, `speed_policy`, `surprise_test`).

Report: update `<work>/sotif-work/reports/T6.md`: table finding -> done / not followed (reason). Final message: status, commits, tests, exceptions, <= 200 words.
