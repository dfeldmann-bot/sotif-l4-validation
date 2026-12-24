# Learning record: every question, decision, error and surprise of the RX-1 build
RX-1 is a fictional robotaxi, its numbers are invented and its rates are 100 times larger than realistic. This folder shows how the package came about, wrong turns included. Authors, reviewers and assessors were AI agents with separate roles; no human has assessed the work. The overseer planned, merged and wrote the rulings. The safety engineer asked the questions and corrected the method.

**The result first: RX-1 is not closed. The process accepted no unsafe release, but not the safe R1.2 either.** No unsafe release: 0 of 80 independent sets of drives per criterion, so at most 3.7 % at 95 %; for hidden conditions outside the claimed size 0 of 16 to 18, at most 15 to 17 % (J-220, J-257). R1.2: accepted in 0 of 60 programmes, where at least 80 % is required (J-234). RX-1 without its two frequent hidden conditions, at 0.3 of the limit, is accepted in 86 to 96 %, 24 other invented worlds in 63 to 79 % on average. [SPEC.md](../SPEC.md) asks for four conditions, the [scorecard](../SCORECARD.md) judges them:

| Condition | State | Why |
|---|---|---|
| S1 Complete argument | not met | one activity of stage 9 was only rehearsed by calculation (J-246) |
| S2 True verdicts | not met | the safe release is refused (J-221); three tail models alone do not cover the truth (J-226) |
| S3 Mistakes are caught | met | exactly at the threshold; three of the five missed ones turn a stop into a release (J-205) |
| S4 Limits are numbers | not met | the blind spot is predicted, but too few releases follow (J-256) |

R1.2 is `conditional` because of one open named condition, thin combinations (TEST-101, J-221); no check failed. Two doubts stand beside its bound of 0.81 of the limit and did not cause the outcome: 1.03 if the cap on unknown harm is wrong (AS-02), 3.5 if recognition and detection fail together (DF-05, J-268). RX-1 tests one kind of unknown scenario only, unlisted conditions in known scenario types, and world and simulator share the same equations (J-269). What might help: J-223, J-224, J-233. Independent reviews by AI agents changed two marks, several numbers and the headline (J-238, J-267). Entries whose first version was wrong say so: "first written as ..., corrected after review".

- [journal.yaml](journal.yaml): 284 entries in the order of time. `question`, `answer`, `why`, what it would have cost (`cost_if_missed`), what to take care of (`in_a_real_project`). `found_by: nobody until later` means that no planned check saw it.
- [archive/](archive/): the briefs, reports and reviews as they were written; some passages are shortened, and `<work>/` stands for the folder of the build machine. `T8c-first.md` is the report on planted mistakes before its review; T8b exists only in the version after it. [commits.tsv](commits.tsv) names every commit that an entry cites; they belong to the working history of the build, not to this repository.
- [REPRODUCE.md](../REPRODUCE.md): how to repeat the calculation exactly, and what a real project needs before each stage. Entries that say what a real project needs name it as a source.

**Reading.** Filter by `stage` (1 design, 2 hazards, 3 triggers, 4 measures, 5 strategy, 6 known scenarios, 7 unknown scenarios, 8 release, 9 field, `model` for the simulator, `method` for statistics, `workflow` for how the work was run) and `kind`; follow `links` to see a mistake come back. A source is a path from the repository root or a commit; after `#` stand the ids to look for in that file. Times are commit times or the last change of a report, so a finding can be a little older. `R-07` is a ruling in the [ledger](../LEDGER.md), `COR-1` a correction in [corrections.yaml](../../knowledge/corrections.yaml).

**Terms.** Criterion or A: tolerable rate of harm per hour for one group of road users. Known risk: from conditions on the list. Unlisted condition: a triggering condition that nobody had listed; the truth contains three. Find: an unlisted condition met in the drive. Twin: the simulator of the team. Truth: the computed real risk of the invented world, which the process never sees. R1.0, R1.1, R1.2: the three releases. LS-01, LS-02: pedestrian at a crossing in clear view, and hidden. Drive: 800,000 h on the road of the mock. Programme: one complete pass from the plan to the verdict. Verdict: accept, conditional (no limit is shown to be broken, but a bound or a named condition is open) or reject. Power: the share of safe systems that are accepted. Thin combination: listed conditions that occur together in fewer than 30 stored encounters. Parameter factor: the margin for simulator numbers that are estimated from a limited drive.

## Ten lessons that would change how you run a real project
1. **Before you freeze the plan, compute how often it accepts a safe system.** Do it for the release that treats a find, not only for a perfect one. The first plan rejected every system, the last one never accepted the safe R1.2, and the warning stood in a report before the run: J-234, J-237, J-221, J-019, J-034, J-040.
2. **Write each pass rule as proof of the good state, then feed it missing data.** The mathematics held; a missing number, an empty file, a typed zero, a wrong route and a review without a decision all led to a pass: J-138, J-143, J-104, J-137, J-142, J-206.
3. **Never let the same samples give the value and its error bar.** Harm that no sample hits is missing in both, and more draws from the same drives add no evidence. This mistake came back seven times, last as a limit that was 60 times too good: J-024, J-120, J-123, J-131, J-140, J-204, J-229.
4. **Expect that unlisted conditions dominate as soon as your measures work.** They made 81 % of the risk of R1.1. Plan now how each find gets its evidence; more hours alone would open the rule only at 15 to 20 times the drive: J-151, J-082, J-136, J-162, J-167, J-223.
5. **Define a behaviour without situation, outcome or intention.** Outcome and intention crept in, and each time a part of the risk had no name: J-017, J-069, J-070, J-074.
6. **Write down how each metric is read, before the first result.** The thresholds were fixed here, the readings were not. Two metrics marked as met were missed, and one was met by counting a method twice: J-226, J-254, J-134, J-245, J-246, J-238.
7. **Ask for each number per group and per scenario.** A pooled value hid a blind scenario and children, who carry eight times the average in R1.2: J-169, J-095, J-110, J-153.
8. **Run your scenario suite on a version that you know to be unsafe.** Here that version passed every test but one undecided. A suite with full coverage found none of the hidden conditions and holds 9.5 % of the driving: J-135, J-004, J-093, J-098, J-100, J-253.
9. **Show the verdict without each assumption and each margin that carries it.** One assumption moves R1.2 from 0.81 to 3.5 times the criterion, another one broke during the drive and fails at the edge of its own claim: J-130, J-076, J-077, J-165, J-261.
10. **Let a second reader derive the result himself, plant errors for him, and check his corrections too.** He found what tests and a second implementation did not. The planted errors also show what your checks miss: 5 of 22 here, and three of these turn a stop into a release: J-066, J-067, J-068, J-111, J-195, J-205.

## The steps
| Step | In | Out | Findings | Found by |
|---|---|---|---|---|
| Course (Oct to Dec) | 12 questions of the safety engineer | documents 01 to 14, workbook | allocation rule, later COR-1 to COR-5 | author, independent reader, safety engineer |
| Plan | goal "solve SOTIF", 5 research reports | specification, 14 metrics, separated roles | 5 blockers, 16 major, 9 minor in two reviews | independent reader |
| T9 knowledge | research reports | 113 sources, 57 routes, 23 contradictions | 4 errors in our own documents | independent reader, author |
| T1, T2 simulator | formulas of the specification | two kernels from two authors | 1 critical, 4 major, 8 minor; left-turn rule | independent reader, author of T2 |
| T4 statistics | list of bounds | tested module | 3 planted errors (tests found 1), 6 major, 5 minor | independent reader |
| T6 work products | specification | 12 files for stages 1 to 9 | 11 critical, 32 major, 18 minor; then 1, 5, 5; then 3 leftovers | independent reader, a third checker |
| T11 clean-up | corrections, public documents | corrected documents | wrong reference values, a withdrawn rule | author, overseer |
| T3a, T3b world | scenario file, requirements | frozen world, truth, brute-force check | truth wrong by 3.5; one requirement impossible | author |
| T5 rare events | 9 methods, 10 problems | benchmark | no provable bound beats plain simulation | author |
| T7 process | work products, toy worlds | plan, verdict, field process | 2 critical, 7 major, 14 minor in two looks | independent reader, author |
| T7c, T8s checks | specification | 38 checks; 10 sealed defects | one false alarm of a check; their author knew the open list | author, independent reader |
| T8a, T8d routes | truth, 65 methods | 52 methods run, 55 after two corrections | one step without routes | metric, author |
| Official run | frozen code, seed 1 | R1.0 reject, R1.1 reject, R1.2 conditional | 2 unlisted conditions; one broken assumption | official run |
| T12 fresh copy, final review | merged repository, empty machine, another compiler setting, three readers | guide to exact repetition, reading test | 8 failed tests after the official run, a stated Python version that does not work, a comparison that would have raised false alarm; final review: 18 major (J-266) | test, author, overseer, independent reader |
| T10, T8e pages | evidence | two pages, corrected comparison | 9 critical, 20 major, 12 minor; one frozen file changed | independent reader, author |
| T8c planted mistakes, scorecard | frozen checks, 22 planted mistakes, 200 clean programmes | detection rate, scorecard | 5 mistakes missed, 1 false alarm; review: 1 critical, 9 major, 10 minor | metric, author, independent reader |
| T8b audit | truth, 24 random worlds, frozen process | false releases, power, cover of the tail models, blind spot, field alarm | 3 metrics missed; review: 2 critical, 8 major, 8 minor | metric, author, independent reader |
| Source check | 115 sources | corrected list | 34 wrong fields in 29 sources | independent reader |
| T13, T14 record | all of the above | this folder and its page | a broken assumption, a lost correction, an ignored warning | nobody until later |

**Closed at the end.** Three complete programmes with real simulation agree (J-241). The reading test was missed in both rounds (J-274, J-275, J-277, J-278). From a fresh copy `make verify` takes 12 minutes and `make verify-full` 56 minutes on 2 cores, and all 18,462 values came out identical (M11, J-279). On another type of processor the build first stopped at a false warning (J-280), and one test turned out to have passed by luck (J-281).

**Secrecy.** Some texts say CONFIDENTIAL about the true risk. That protected the authors of the process until the official run on 2026-12-23 and has ended.
