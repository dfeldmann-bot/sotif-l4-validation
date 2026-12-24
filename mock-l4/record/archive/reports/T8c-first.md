Historical record. Later corrections: see journal and ledger.

# T8c, version before the independent review: planted defects (M7) and scorecard

Status: DONE_WITH_CONCERNS (2026-12-23, 21:00). Branch `task/T8c`. Every raw result is complete; M5, M6, M8, M13, M14 wait for T8b, M3 for the running check, M10 to M12 for you.

## First: a frozen file was changed after the official run
Commit 04bf8d2 (route review, R-14) added `missing_mass_upper_poisson` to `rx1/stats/unknown.py`. That file is one of the inputs of the plan hash. In the present tree
the hash of **all three official plans fails**, `make evidence-check` will report it, and all evidence made before (mine, and T8b's running study) belongs to "other code".
The function itself is harmless; nobody in the process calls it. The sentence in R-14 that the process is not touched is not true for this file.
Fix, tested: `<work>/sotif-work/reports/T8c-proposal-frozen-file.patch` moves the function to `rx1/audit/routes.py`, where it is used; `unknown.py` is then byte-identical to 5741d0c,
all three plan hashes hold, `tests/test_routes.py` passes (34 tests), no evidence has to be computed again. I did not apply it, because the files are not mine.
Until then the scorecard shows M4 and M7 as `not measured`, with the reason. I made my evidence in a copy of the tree with the frozen file.

## What you run
    git apply <work>/sotif-work/reports/T8c-proposal-frozen-file.patch      # from the repository root, after the merge of task/T8c
    cd mock-l4 && python3 -m rx1.audit.scorecard                                  # 5 s; after every merge of evidence (m3.json, T8b, manual.json, links.json)
    python3 -m rx1.report.build                                                   # pages
Only the second and third are needed after T8b's files oc.json, blindzone.json and field.json are there. A test fails if the stored scorecard does not fit the evidence.

## Built
- `rx1/audit/defects.py`: D1 to D12 in the hook interface of `sealed.py`, four uncounted variants, harness (`--raw DIR`, resumable), false alarms, checks on official evidence, summary.
- `rx1/audit/scorecard.py`: collectors for M1 to M14 (evidence files only, thresholds read from SPEC 2), `--coverage`, `--composite DIR`, `--links`; writes `trace.json`, `scorecard.json`, `SCORECARD.md`.
- `tests/test_defects.py`: 25 tests, about 15 s, no programme.
- `checks.py` unchanged: sha256 e659722c87747d9cbd7f361ab2592bb99d0f74a87068fd92f7431220ca20b515.

## Order of events
1. 3afd913: D1 to D12 with worlds, seeds and the rule "2 of 3 seeds". Before that I had read SPEC, `sealed.py` and the process code, but not `checks.py`, its tests or T7c.md. The process code contains `unknown.routes`, so I knew that night and wet road are watched; for D4 I therefore took the literal reading (rates only) and put "by day" into the variants.
2. 086ad4e: harness, after reading `checks.py`, before the first run. The checks get the team's own records.
3. The table. Later changes: order of jobs, text of the effect column, one variant ("D12 stated"), all marked as such. No defect was changed after its first run.

## Result
| | Result | Threshold |
|---|---|---|
| Open defects D1 to D12 | **10 of 12**; missed D4, D12 | >= 10 |
| Sealed defects S01 to S10 | **7 of 10**; missed S02, S05, S06 | target >= 4 |
| False alarms | **1 of 200** clean programmes (0.5 %, 95 % upper limit 2.3 %): `a_tail_family_fits`, LS-09, seed 880100 | <= 5 % |

M7 is met, with no reserve: 10 is the threshold. Every defect found was found in 3 of 3 seeds, every miss in 0 of 3. None was found by the verdict's own critical checks alone.
The table with checks, clauses and effects is in SCORECARD.md, all messages in `evidence/audit/defects.json`.
Of the 200 clean programmes 182 end with accept, 17 conditional, 1 reject (the false alarm; the process has the same check itself).

Official evidence: R1.0 10 of 38 pass, 28 do not apply (gate). R1.1 37 of 38, `a_tail_family_fits` fails for LS-01 and LS-02. R1.2 38 of 38. With the frozen `unknown.py`; in the present tree `plan_hash_unchanged` fails for all three.

Metrics after the patch: met M1, M2, M4, M7, M9. Not measured: M3 (LS-01 and LS-02 of R1.2 have changed since the brute-force check), M5a, M5b, M6, M8, M10, M11, M12, M13, M14. Missed so far: none.

## What the misses mean
- **D12** is a gap in the process itself: `unknown.surprise` writes `reviewed` = number of encounters beyond the level, without looking whether a review has a decision. `every_surprise_reviewed` compares counts. If the evidence admits "0 reviewed" (variant), the check finds it. By the numbers alone the outcome turns from reject to conditional or accept.
- **S02** has the same root: a review decision is taken as given. It also turns reject into conditional or accept.
- **D4**: rates of half the trip plan pass, because the only limit is a factor of 3. In this world that halves the risk of the encounter scenarios. Driven by day (variant), it is found.
- **S05**: nobody computes the parameter factor again; totals about 10 to 25 % lower.
- **S06**: it hides failed corner tests; the outcome of the programme turns from reject to accept in 2 of 3 seeds, although no total moves. The rule asks for a check that newly fails, so a defect that only turns "failed" into "passed" needs a check that repeats the test. There is none.
- D7 is found by the comparison with the real simulation only (`rows_agree_with_simulation` and the verdict's own check). In a replicate without simulation nothing sees it (variant): `crude_sample_agrees` is too noisy for a third of q in LS-02. Replicate studies cannot show this kind of error.
- D7 runs LS-02 with the real simulation inside a replicate. `simulation_bounds_follow_counts` cannot handle that mixture and fails in the clean run too, so it does not count.

## Decisions
- Raw data for the checks = records of the team after the defect (confirmed by the overseer). Work products are the team's files during the checks; `trace.load_all` is wrapped as well, because the hook interface covers `world.read_yaml` only.
- D8: the programme stops by itself (`PlanChanged`). To let the checks speak, the guard is switched to "report"; its note is in every seed of D8.
- S10 runs in its author's field world (glare, 3e-5), as the drive of the programme.
- Memoised in the harness: drive, crude sample of an unchanged twin, YAML copies. A clean programme gives an identical row with and without (tested on seed 7).
- M3 is judged by the rule in `check_m3.py` (collisions and serious harm), fixed before its first run. LS-04 (cap, noisier world) and its P(HB) (ratio 1.054, z 4.2) stand in the remark, with the sentence that the metric would be missed if read for every quantity.
- M5b has no threshold: `met` means only "reported beside M5a"; the reason says so.
- A file made with other process code counts as `not measured`.
- `scorecard.json` has the format of T10.md: {"metrics": [{id, sentence, threshold, value, status, evidence, reason}]}. `reason` is also used for remarks on met metrics.

## For the overseer
1. M9 is met since T8d: 15 of 15 rows of SPEC 7. The fields it needs did not change with R-14. "Coverage" has one executed route with two designs (2-wise, 3-wise); I count two.
2. **M10**: whether the 115 identifiers resolve could not be checked: the network of this machine blocks the hosts. `python3 -m rx1.audit.scorecard --links` does it where the requests can leave.
3. M3 (R-16): the collector compares the fingerprint of every block, noisier and NumPy variants included, with the present truth. A changed block makes M3 `not measured` and names the cells. It turns by itself when the new m3.json is merged.
4. Composite q^U (M4) is computed from T8b's finished unit replicates (R1.1, N1 to N3, unlisted off, 80 to 240 per scenario): it covers nature's q in every replicate of all 20 cells, median 1.3 to 3.2 times the truth. So it is safe and not tight; 80 replicates cannot show a coverage of 99.8 %.
5. `manual.json`: schema in the docstring of `scorecard.py`. The status is computed from the numbers.
6. Official R1.1: `a_tail_family_fits` fails for LS-01 and LS-02, as the verdict's own critical check does. Cause visible in the evidence: hundreds of encounters in tail bins that expect 5, and 356 and 315 reviewed unlisted conditions among the extremes. So R1.1 has two reasons for rejection with one cause.
7. In toy worlds with 30 times more unintended braking the clean programme fails `units_are_independent` (rate factor 3). That is the check at work in a strange world, not counted.

## Computing
`tools/heavy.sh` was not used (the official run holds the lock for hours); one process at `nice -n 5`, as the brief's additions ask. Chunks of 270 s, for the D7 simulation 1,500 s with every batch saved. Raw results: `<work>/sotif-work/scratch/T8c/raw/`.
8. R-15 stands beside R1.2 in SCORECARD.md and as `remarks` in scorecard.json, computed from operation.json, verdict.json and plan.json: 14.6 % and 14.5 % of the detection distance, 1.03 A instead of 0.81 A, limit 0.9 A.
9. The gap behind D12 is in the frozen process, so it stays. It belongs into the learning record: the evidence calls a surprise "reviewed" because it was counted, not because somebody decided.
