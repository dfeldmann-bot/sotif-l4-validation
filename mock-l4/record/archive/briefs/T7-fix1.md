Historical record. Later corrections: see journal and ledger.

# T7, fix round before the official run (ruling R-12)

Review: `<work>/sotif-work/review/T7-review.md`. Merge `mock-l4` into `task/T7` first. The overseer has seen the truth of the world, so he decides only where the work products already give the answer; where a value has to be chosen (item 6) you choose it, from the plan alone, and give the reason.

1. **C1:** findings count as listed factors in VT-18: at least 100 encounters of the drive per scenario in which the finding is listed, or commanded on the proving ground. Below that: named condition (`conditional`). No exemption. If you want to stage found conditions on the proving ground, you may (120 + 120 runs stay fixed), but it is not required.
2. **C2:** shares of night and wet road per scenario against the trip plan: relative deviation above 10 % beyond sampling error = named condition of the risk outcome (frozen in the plan). District and hour: "not in the log" in EV-exposure.
3. **M1:** `not (value <= limit)`; bounds and rates must be finite and positive, otherwise a failed critical check; an executed test without a result is a failed critical check. Tests for NaN, inf, missing.
4. **M2 (ruling like R-11):** TEST-101 is judged on combinations with at least 30 rows. The others are listed by name with the share of q (serious) that they carry; more than 10 % together in one scenario = named condition.
5. **M3:** `run.py`, `trace.py`, `nature.py` (as a file hash, not its content) into the plan hash; mode, gate rule, official world yes / no and versions of numpy and scipy into the plan.
6. **M5:** choose the surprise level with room for what the plan itself allows: the frozen equivalence limits (deceleration, latency) and a speed effect of the size that you would accept in the twin, so that a permitted deviation does not reject a release for lack of storage. Check TEST-207 (power) with it. If power and storage cannot both be met, say so; do not raise the 2,000.
7. **M4:** in full mode the point estimates that decide are those of the simulation, not of the rows. New critical fact (part of "Evidence complete ..."): rows against simulation, |z| <= 4 or ratio within 10 % per scenario and tier (serious). Widen the proposal of LS-04 (and of others where cheap) as the review describes, and show the ratio against `run_mc` for LS-01, 02, 04, 05 in two deviating toy worlds like A and B of the review.
8. **M6:** contrasts above zero and every finding: `corner_test` where the function allows it, else a named condition of the recommendation.
9. **M7:** measured facts instead of constants: hash of the logs before estimation and after the seeds; wet multiplier before and after correction; "stipulated, not observable in the mock" for encounters without a scenario.
10. Minor 1, 2, 5 (say it in the evidence), 6, 7, 8, 9: fix. Minor 3 and 4: one sentence each in the evidence.
You may not use the official seed or world. Run `test_bounds_cover_the_toy_truth` and the full test files at the end (the heavy lock is free now). Commit in steps. Final message: what changed, tests, ratios of item 7, level choice of item 6 with its reason, anything not done; <= 200 words.
