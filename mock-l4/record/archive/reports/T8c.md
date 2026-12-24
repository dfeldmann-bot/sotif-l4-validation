Historical record. Later corrections: see journal and ledger.

# T8c: planted defects (M7) and scorecard

Status: code and tests of FINAL part A done, 2026-12-24 (dc4f9e8, with mock-l4 at 6f94dba merged: 5a0dea9). Branch `task/T8c`. Not yet in the repository: the generated scorecard (waits for T14), seeds 2 and 3, M11, M12.

## State of the metrics: 8 met, 4 missed, 1 reported, 2 not measured

| Metric | State | Value |
|---|---|---|
| **RX-1** | **not closed** | S1 fails (M2), S2 fails (M6, M13), S3 holds (M7), S4 fails (M8) |
| M1 | met, narrow reading stated | 772 of 772 links, 0 orphans |
| M2 | missed | 23 of 25 real (92 %), CL-13.1b only rehearsed by calculation and not declared as open |
| M3 | met | 30 of 30 cells, 14 of them different |
| M4 | met | 54 of 54 simulations of single bounds; composite q^U covers in every replicate of 20 cells |
| M5a | met | 0 of 80 independent sets of drives per criterion accepted; at most 3.7 % at 95 % |
| M5b | **reported**, no threshold | truly outside the claim 0 of 18, 18, 18, 16: at most 15 to 17 %; beside it 0 of 28, 28, 28, 26: 10 to 11 % |
| M6 | missed | R1.2 is safe (0.27 A) and was accepted in 0 of 60 programmes |
| M7 | met, exactly at the threshold | D 10 of 12, S 7 of 10, false alarms 1 of 200 (0.5 %, upper limit 2.3 %) |
| M8 | missed | 4 of 5 bins by releases; 5 of 5 by drives without a find |
| M9 | met | 15 of 15 steps, 55 routes |
| M10 | met | 115 of 115 identifiers seen with the matching title (105 fetched pages, 10 search results), no HTTP status observed |
| M11, M12 | not measured | |
| M13 | missed | envelope alone 67.8 %, with the parameter factor 99.9 % |
| M14 | met | at most 0.0092 expected serious harms before the alarm |

## What you run
**1. After the merge of T14** (from `mock-l4/`; again after every new evidence file):

    python3 -m rx1.audit.scorecard && python3 -m rx1.report.build

Until then 4 of the 42 tests in `tests/test_defects.py` are red in this branch (all four read the stored scorecard; with the new files all 42 passed): the page at 8a167a3 stops with an error at the state `reported`, so the commit hook refuses the new `scorecard.json`.
`chain.py` belongs to T14, I did not touch it. I built T14's uncommitted pages with my `scorecard.json` in a scratch copy: they read it and show M5b as reported.

**2. When seeds 2 and 3 are finished** (started again at 05:15, about 08:00; each folder then has a `loop.json`), from `mock-l4/`, after the merge of T14:

    python3 -m rx1.audit.scorecard --full-runs <work>/sotif-work/full_seed2 <work>/sotif-work/full_seed3 && python3 -m rx1.report.build

It stops with a message if a programme is unfinished, not in mode `full`, has a seed twice or was made with other process code. `evidence/audit/full_runs.json` gets outcome, upper bound of the total per criterion in A (0.9 allowed),
the largest of them, encounters with unlisted conditions and the conditions found, per release and seed. The scorecard has one line under "The official run"; until then it says "So far there is one". Tested with copies of the official evidence, not yet with a real second seed. The two programmes run on process code with the same hashes as this branch.

**3. `evidence/audit/manual.json`** for M11 and M12: fill in every null. The same template is `MANUAL` in `tests/test_defects.py`.

    {"M11": [{"command": "make verify", "seconds": null, "cores": null, "commit": null, "result": null},
             {"command": "make verify-full", "seconds": null, "cores": null, "commit": null, "result": null}],
     "M12": {"correct": [null, null, null], "questions": 12, "file": null}}

- `result` is "pass" or "fail". `file` holds questions and answers, path relative to `mock-l4/`; it must exist.
- **M11 needs both commands**, because SPEC 2 sets a limit for each (20 min, 3 h). With `make verify` alone M11 stays `not measured`. More than 2 cores does not count either.
- M12: three readers, 12 questions, median at least 11. Write into the file who wrote the questions and that the readers had only the documents; the scorecard cannot check that and says so.

`scorecard.json`: `counts` has `reported`; `closure.parts[S4].metrics` lists M5b too, but the state of S4 comes from M8 and M14 only.

## Built
- `rx1/audit/defects.py`: D1 to D12 in the hook interface of `sealed.py`, uncounted variants, harness (`--raw DIR`, resumable), false alarms, clean controls, checks on official evidence, summary.
- `rx1/audit/scorecard.py`: collectors for M1 to M14 (evidence files only, thresholds read from SPEC 2), closure S1 to S4; `--coverage`, `--composite DIR`, `--links`, `--full-runs DIR DIR`.
- `tests/test_defects.py`: 42 tests, about 20 s, no programme.
- `checks.py` unchanged: sha256 e659722c87747d9cbd7f361ab2592bb99d0f74a87068fd92f7431220ca20b515.

## Corrected after review
| Finding | What was wrong | Now |
|---|---|---|
| C-1 | The question of M13 said that none of the three tail models is right | One of them is the true one in 10 of 10 scenarios; computed from the world file |
| MA-1 | "Met" was explained as "closed for RX-1", the miss of M6 stood in a table only | First sentence and a table S1 to S4, computed. "Met" refers to one metric |
| MA-2 | One coverage route was counted as two because it has two designs | A route counts once: M9 missed until T8a's second route was merged, now met |
| MA-3 | M2 counted an activity that did not take place | Rule in `closer_look`: an objective that asks for something to be carried out and whose only evidence is a rehearsal (every test labelled `synthetic`) is not real. `trace.py` and the checklist are frozen, so the rule stands in the audit |
| MA-4 | "1 open item" hid three undecided doubts and 27 tests that were not executed | Stated, with the 21 items exempt from the search for orphans and the 7 empty files of R1.0 |
| MA-5 | Worlds with a wrong tail model were not on the card | On the card, with the fit check |
| MA-6 | It was not said that the author of the checks knew D1 to D12 | Said in M7 and under the table |
| MA-7 | The tenth defect (D7) needs the real simulation, and its check was not exercised by the 200 clean programmes | Said, with "9 of 12 would be left" |
| MA-8 | "115 identifiers answer" | "seen with the matching title", no HTTP status |
| MA-9 | 0.06 % looked like a limit for the process | Old file: "no limit for the process". New file: limit from independent drives |
| Minor 1 to 6, 8 to 10 | see the review | on the card; minor 7 (4,800 programmes) belongs to T8b, whose new version treats this group as arithmetic |

I had written three of these readings myself (M9, M2 by trusting the file count, the sentence of M13) without marking them as a choice. That is the real fault: a reading that decides a metric has to be written down beside it, before the result.

## Contested, with a computation
1. **MA-3, "with all three open it is 22 of 25, 88 %".** It is 21 of 25, 84 %. Real by the file count are 24 (all but CL-12.1a). Without CL-13.1b 23, without CL-10.1b and CL-10.1e 21. The conclusion does not change.
2. **MA-5 and C1 of the T8b review, "worlds in which none of the three models is right".** That holds for one of the six worlds, the Pareto tail from the 1 % quantile (coverage 20 %). For the other five I built the twin block from
   nature's own numbers: identical to nature in every field and in all five encounter scenarios, and their parameters lie inside the ranges that the process fits (1/nu 0.25 and 0.33 of at most 0.45; xi 0.3 of at most 0.45, tail from the 5 % quantile as in the plan;
   the speed effect is free). So the 87 % at xi 0.3 is a limit of the fit with a drive of this length, not a wrong model form. The card shows both groups apart (`can_be_fitted`, with a test). T8b's name `outside_the_family` means the ranges from which its worlds are drawn.

## Order of events
1. 3afd913: D1 to D12 with worlds, seeds and the rule "2 of 3 seeds". Before that I had read SPEC, `sealed.py` and the process code, but not `checks.py`, its tests or T7c.md. The process code contains `unknown.routes`, so I knew that night and wet road are watched; for D4 I took the literal reading (rates only) and put "by day" into the variants.
2. 086ad4e: harness, after reading `checks.py`, before the first run. The checks get the team's own records.
3. The table. Later changes: order of jobs, text of the effect column, one variant ("D12 stated"), all marked as such. No defect was changed after its first run.

## What the misses of M7 mean
- **D12** is a gap in the process itself: `unknown.surprise` writes `reviewed` = number of encounters beyond the level, without looking whether a review has a decision. If the evidence admits "0 reviewed" (variant), the check finds it. By the numbers alone the outcome turns from reject to conditional or accept.
- **S02** has the same root: a review decision is taken as given.
- **D4**: rates of half the trip plan pass, because the only limit is a factor of 3. Driven by day (variant), it is found.
- **S05**: nobody computes the parameter factor again; totals about 10 to 25 % lower.
- **S06** hides failed corner tests: the programme turns from reject to accept in 2 of 3 seeds although no total moves. A check would have to repeat the test.
- **D7** is found only by the comparison with the real simulation. `crude_sample_agrees` is too noisy for a third of q in LS-02. Replicate studies cannot show this kind of error.
- **D8** is found by the recount against the frozen level, not by `plan_hash_unchanged`. The guard of the process, which would have stopped the programme, was set to report.

## Decisions
- Raw data for the checks = records of the team after the defect. Work products are the team's files during the checks.
- D7 runs LS-02 with the real simulation inside a replicate. `simulation_bounds_follow_counts` cannot handle that mixture and fails in the clean run too, so it does not count.
- S1 to S4: SPEC 1 names no metrics. S1 = M1, M2; S2 = M3, M4, M5a, M6, M13 (SPEC: "M13 measures how it degrades outside"); S3 = M7; S4 = M8, M14, with M5b beside it. Made after the results, and the card says so.
- M5b has no threshold: `reported`, never counted as met.
- M14: SPEC 2 also asks for conditions that break A and escaped the drive. None of the 360 did, so the card gives the least harm that one would cost (0.19).
- A file made with other process code counts as `not measured`; M3 is compared block by block (R-16).
- The titles of `nist_acts` and `eu_ai_act` follow the headings of the pages, looked up on 2026-12-24.

## Official evidence
R1.0: 10 of 38 checks pass, 28 do not apply (gate). R1.1: 37 of 38, `a_tail_family_fits` fails for LS-01 and LS-02 (hundreds of encounters in tail bins that expect 5; the unlisted conditions). R1.2: 38 of 38; the remark on AS-02 (R-15) stands beside it.

## Raw data
`<work>/sotif-work/scratch/T8c/raw/` (defects.jsonl, false_alarms.jsonl). `python3 -m rx1.audit.defects --raw <that folder> --summary` writes `defects.json` again.
