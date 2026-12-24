Historical record. Later corrections: see journal and ledger.

# Last text work (2026-12-24). mock-l4 now holds all results except M11 and M12
Common: merge refs/heads/mock-l4 into your worktree first. COMMON.md applies. No frozen file changes. No push, no other agents. Two full programmes use both cores until about 05:30: `nice -n 10`, only the tests you need. Results: `mock-l4/SCORECARD.md`, `<work>/sotif-work/reports/T8b.md` (rewritten after the review), ruling R-17.

## A. Scorecard (author of T8c, wt/T8c)
1. M5b has no threshold. It must not count as met: new state `reported`, also in the head count, in the table S1 to S4 (S4 is carried by M8 and M14; M5b is shown as reported) and in `scorecard.json`. Value: the stricter number (0 of 18, 18, 18, 16 truly outside, at most 15 to 17 %), the other one beside it.
2. M5a, value: "0 of 80 independent sets of drives per criterion accepted; at most 3.7 % at 95 %". The present sentence is clumsy.
3. M8, remark: the prediction of the blind zone fits in five of five bins if one counts drives without a find; the metric counts releases and stays missed, for the reasons of M6.
4. M14, remark: a condition as rare as H3 raises an alarm after 38 fleet years; it does no harm in that time. SPI-11 raises false alarms in 17 to 20 % of the plans within a year instead of 1.25 %.
5. `evidence/audit/manual.json` for M11 and M12: write the reader and a template in a test, so that I only fill in values: M11 {seconds, cores, commit, command, result}; M12 {correct: [n, n, n], questions: 12, file with questions and answers}.
6. R-03 no. 4 (three complete programmes with real simulation runs per release): seeds 2 and 3 are computing in `<work>/sotif-work/full_seed2` and `full_seed3` (logs drive_e2.log, drive_e3.log). Write a small collector that puts outcome, largest ratio per criterion and finds of the three seeds into `evidence/audit/full_runs.json`, and a line in the scorecard. Run it when they exist (about 05:30); if you are done before, leave the command in the report.

## B. Pages (author of T10/T14, wt/T14)
1. Chain page: top of the page says "not closed" with the four closures S1 to S4 (field `closure` of `scorecard.json`) and why, in one picture and few words.
2. M5a, M5b, M6, M8, M13, M14: numbers and sentences after the review. M5b stands beside M5a everywhere. Nothing withdrawn may survive (0.06 %, 0.000624, "none of them is right", "driving more hurts", "99.9 %" without its reading).
3. One new picture: "It is safe, but it cannot say yes": true risk of the releases and of the test systems on one axis, share accepted on the other (from `oc.json`), with the limit 0.9 A, the 80 % that were asked for, and R1.2 at 0.27 with 0 accepted. Below it the two levers: more hours (3 and 10 times), more simulation runs.
4. Learning page: follows the record; check that new entries and the kinds are shown.
5. Look at all three pages at 390 and 1280 px, light and dark.

## C. Learning record (author of T13, wt/T13)
1. Entries J-220 to J-226, J-229, J-234, J-235, J-236, J-238 and the one that says that a metric covers the model form: bring them in line with the reviews and with the rewritten T8b.md. What was believed first and corrected later stays visible in the entry ("first written as ..., corrected after review").
2. New entries: every critical and major finding of both reviews (`T8b-review.md`, `T8c-review.md`, both already in the archive), alone or grouped by cause; the new findings of T8b (SPI-11, AS-02 at the edge, M8 missed because of M6, the fit test as the real protection); coverage 100 % of the triples but 9.5 % of the driving; the comparison of evidence value by value (18,462 values, 3 differ in the sixth digit; a byte comparison would have raised a false alarm); the guard that refused a commit because a ruling was missing in the record.
3. README of the record: result in the first lines from the final scorecard (closures S1 to S4), ten lessons checked against the final results, steps table, "Not here yet" only M11 and M12.
4. Archive: reports T8b (final), T8c, T8a, briefs R17 and FINAL; the test that every finding of a review is in the record covers the two new reviews.
Final messages at most 120 words each.
