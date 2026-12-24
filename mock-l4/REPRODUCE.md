# Repeat it: what you need, and what can be repeated exactly

Three different things can be repeated. Only the first gives the same numbers.

| What | Same result? | Where |
|---|---|---|
| A. The calculation for RX-1, the invented robotaxi of this folder | yes: byte by byte on the same kind of processor with the same package versions; with other compiler settings three of 18,462 values differ in the sixth digit | section A |
| B. The build of this package with AI agents | the method yes, the words no | section B |
| C. The same work on a real system | the steps yes; the numbers, data and effort are yours | section C |

**Words used here.** *Twin*: the simulator of the RX-1 team. *Drive*: 800,000 test hours with one frozen release. *Bound*: a limit that the true value exceeds only with a small, stated probability. *Listed condition*: a triggering condition on the list that is frozen before the drive. *Surprise*: an encounter that deviates from the twin by more than a level fixed before the drive. *A*: the acceptance criterion; "0.7 A" is 70 % of it. *HB*: hazardous behaviour. *ODD*: the operating conditions for which the system is specified. Numbers with DF, AS, TEST, SPI, IF, MA or CR are entries in [workproducts/](workproducts/) or in the [reviews](record/archive/).

## A. The calculation

### Requirements
| Item | Needed | Used here |
|---|---|---|
| Computer | x86-64, Linux, 2 cores, 4 GB of memory (0.8 GB per process measured), 1 GB of disk | Intel Xeon at 2.3 GHz, 2 cores, 8 GB |
| System programs | git, make, gcc with the C library headers, `flock` (package util-linux) | gcc 13.3.0 |
| Python | 3.12 or later, with `venv`; the fixed numpy version does not install on 3.11 | 3.13.18 |
| Packages | [requirements-lock.txt](requirements-lock.txt) | numpy 2.5.3, scipy 1.18.1, PyYAML 6.0.3, pytest 9.1.1 |
| Network | for `git clone` and `pip install` only | |
| Licences, data | none | none |

### Steps
```bash
git clone https://github.com/dfeldmann-bot/sotif-l4-validation && cd sotif-l4-validation
python3 -m venv .venv && . .venv/bin/activate
pip install -r mock-l4/requirements-lock.txt
cd mock-l4
make verify        # 12 minutes on 2 cores
make verify-full   # the whole programme again; 56 minutes on 2 cores with nothing else running
```
`make verify` runs the fast tests, repeats one of ten simulation batches and all bounds and verdicts from the stored counts ("evidence repeated: everything agrees"), and builds the pages. It does not repeat the drive, the estimation of the parameters or the corner tests. `make verify-full` does, and compares value by value with [tools/compare_evidence.py](tools/compare_evidence.py): "all evidence files identical" on the same kind of processor, "same result" if numbers differ by at most 1e-5 of their value.

### Why it comes out the same
- One seed per programme. Each release and attempt gets its own seeds from it, one per use (drive, proving ground, simulation and so on). The simulation adds scenario, tail model and batch. Order and time play no role.
- The random simulation gives the same counts with 1, 2 and 7 threads (tested).
- Results are stored with six significant digits. The compiler may not merge multiplication and addition (`-ffp-contract=off`). The C library may still choose another `exp` or `log` on another processor and change the last bit.
- Every evidence file holds the hashes of its inputs and of the frozen plan. A changed work product, formula or comment gives another hash.
- The invented world has its own hashes (`rx1/audit/world/FROZEN.json`), checked by a test.

### Has it been tested?
| Test (23 December 2026) | Result |
|---|---|
| Official run started twice, same machine | R1.0 and R1.1 byte by byte equal |
| Short programme from a fresh clone in a new environment, with one and with two threads for linear algebra | byte by byte equal |
| Whole programme with `-O2 -march=x86-64` instead of `-O3 -march=native`, and numpy without AVX2 and AVX-512 (2 h 30 min beside other jobs) | 18,462 values compared: three differ, all in the sixth digit (a fit parameter, a standard error, a comparison value). Every count, bound and outcome is equal. The hashes differ, because the changed build file is one of the inputs |
| Fast tests on a computer of GitHub with another type of processor (AVX10) and a newer gcc (24 December 2026, runs with every change) | all pass; before that two corrections were needed, a false compiler warning and one test that was too strict |
| Whole programme on another processor type; ARM, macOS, Windows | not tested |

### What a stranger runs into
| You see | Reason | Do |
|---|---|---|
| `No matching distribution found for numpy==2.5.3` | Python 3.11 or older | use Python 3.12 or later |
| `may be used uninitialized` from gcc | a false warning on some processors | nothing; build with `make kernel`, not with `python3 -m rx1.kernels --build` |
| `No such file or directory: 'gcc'` or `flock: not found` | compiler or util-linux missing; macOS has no `flock` | install them, or use a Linux container |
| `plan hash differs` in all releases | a file has changed, or git has converted the line ends (Windows) | clone with `git -c core.autocrlf=false clone ...` |
| a command waits without a message | another long job holds `/tmp/rx1-heavy.lock` | wait, or set `RX1_LOCK` to another file |
| `already holds evidence` after `make programme` | the official files are never overwritten | use `python3 -m rx1.process.run --out <new folder>` |

### What breaks the identity
Another seed or number of runs. Any change in the files that the plan lists (`input_hashes` in `evidence/<release>/plan.json`). Another version of numpy or scipy: the version is part of the plan, so all hashes change even if every number stays the same. An ARM processor was not tested. In these cases compare the outcome, the counts and the bounds, not the bytes.

### The audit
The studies in `evidence/audit/` have their own commands. The long ones are resumable: they skip jobs that are in their raw files. The default folder for these files is under `/tmp`; choose another one (`--work`, `--raw`) if the machine may restart.

| Study | Command | Computing time, one core |
|---|---|---|
| Other methods against the truth | `python3 -m rx1.audit.routes` | 15 minutes |
| Are the verdicts true (M5a, M6, M13) | `python3 -m rx1.audit.oc --work <folder>` | 6 hours |
| Hidden conditions (M5b, M8) | `python3 -m rx1.audit.blindzone --work <folder>` | under 2 hours |
| Fleet in the field (M14) | `python3 -m rx1.audit.field --work <folder>` | about 40 minutes |
| Planted defects (M7) | `python3 -m rx1.audit.defects --raw <folder>`, then with `--false-alarms` | 2 hours, then 3 hours |
| Check of the truth by brute force (M3) | `python3 -m rx1.audit.world.check_m3` | hours for all cells |
| Scorecard | `python3 -m rx1.audit.scorecard` | seconds |

The raw rows of these studies are stored in [evidence/audit/raw/](evidence/audit/raw/README.md). The results can be computed from them again in minutes; in a fresh copy they came out identical.

## B. The build with AI agents

An agent answers differently every time, so a second build gives other code, other wording and other mistakes. What can be repeated is the way of working. It is what caught the mistakes.

### Requirements
- An agent system that can start separate agents, each with its own context, its own copy of the repository and a chosen model. Here: Claude Code. [PLAN.md](PLAN.md) assigns a large model to design, statistics and reviews, a medium one to clear coding tasks, a small one to reading tests.
- A usage budget. The tokens were not recorded. Plan for interruptions: small commits, a ledger, scripts that resume.
- Time: 25 hours from the first draft of the specification to the merged evidence of the official run, on two cores. The audit came after that, the course and its literature before.
- A person who decides what the machine must not decide: what risk is acceptable, what may be public, when it is good enough.

### Order
1. Say what "done" means, as conditions that can fail ([SPEC.md](SPEC.md), sections 1 and 2). Fix metrics and thresholds.
2. Have the plan attacked by someone who did not write it. Then plan tasks with one owner per file.
3. Have the formulas written twice by different authors who do not see each other's code.
4. Write the safety work (Clauses 5 to 13), have it assessed, correct it until the assessor accepts it. It defines the scenarios, so it comes before the world.
5. Build the world, compute the truth, check it by brute force, freeze it. From now on it is secret for the authors of the process.
6. Write the process code. It may not read the truth; a test enforces that.
7. In parallel and without contact: one agent writes the automatic checks, another writes the defects. Freeze the checks, then open the defects.
8. Run the official programme once. Nothing in process, plan, world or metrics changes afterwards. Run all tests again on the result: the run itself changes a file (`findings.yaml`).
9. Audit: verdicts against the truth, defects, other methods. Have the comparison of methods read by someone who defends the losers.
10. Scorecard with the misses, then pages, then a test with fresh readers.

### Rules that did the work
| Rule | What it caught |
|---|---|
| Statistics are tested against cases with a known answer, not only with unit tests | 36 of 36 wrong versions fail a fast test |
| An independent reader for every piece of statistics | 3 of 3 planted errors; the author's tests found 1 of 3 |
| An independent review before each freeze | critical findings: 11 in the work products (R-07), 2 in the process code (R-12), 9 in the comparison of methods (R-14) |
| Commit only if all tests pass, by script | one commit with four failed tests before the script; four more failed tests after the official run, where the script was not used |
| Every change of the plan is a dated ruling with a reason and the cost if it is wrong | [LEDGER.md](LEDGER.md) |
| At most three agents write code at the same time, each in its own worktree; only the overseer merges | effect not measured |
| Long computations are resumable scripts; no agent waits for them | a shutdown during the official run cost time, no result |

The task descriptions, reports and reviews are in [record/archive/](record/archive/), the questions, answers and mistakes in [record/journal.yaml](record/journal.yaml).

## C. The same work on a real system

### In which order would I start on Monday
What blocks most comes first. Steps 1 to 3 run in parallel.

| | Step | First deliverable |
|---|---|---|
| 1 | Name the person who accepts risk and the person who can stop a release | one signed page: limit per harm class and road-user group, unit, stop rule. A draft limit is enough to start |
| 2 | Check whether the proof is reachable with this limit | one page: hours, fleet years, simulator runs (method below), and what follows for speed, area, weather and stages |
| 3 | Check what the vehicles record. Hours without harmless encounters are lost for the rates | comparison of a random sample of raw data, labelled by people without the system's output, with the log: missed road users, missing labels |
| 4 | Write behaviours with thresholds and the rule that gives every encounter one scenario | the rule run over an existing log: rate per scenario, encounters without a row |
| 5 | Write the specification of the release as it is, known gaps included | ODD table with limit, monitor, reaction; limits of each element, confirmed by its supplier |
| 6 | Repeat one case on the track and in the simulator | same simulator run twice with equal output; spread of the first paired differences, and from it the number of pairs |
| 7 | Appoint the assessor and two surprise reviewers from outside development | the assessor's findings on steps 1 to 5 |
| 8 | Freeze the plan, then pass the gate before the drive | hash, date, open tests. Only hours after this point count |

### Decide before the first test
1. Which risk is acceptable, per severity and per group of road users, and who signs it. In RX-1 the limits are invented.
2. The error rate for a wrong release, and how it is shared between all bounds and all attempts.
3. Which result stops the release, and who has the power to stop it.
4. The rule for the budget split. It must not depend on the cost of a test.
5. What happens with an encounter that fits no scenario.
6. Who accepts, in writing, each limit of the claim and each group of people above three times the average.

### Clause by clause
| Clause | Before you start this clause you need | RX-1 got it from | How you notice that it is missing |
|---|---|---|---|
| 5 | function, driving policy and known gaps, per release | invention ([cl05](workproducts/cl05_specification.yaml)) | nobody can say which release closes which gap. The first version of RX-1 had seven gaps that its own specification had already closed (MA-01) |
| 5 | limits of every sensor and learned part from its supplier; agreed interfaces to functional safety, security and AI safety | one invented limit per element; the AI argument is missing (IF-03) | an element without a limit, or a limit without a supplier |
| 5 | an independent reference for each ODD limit, such as a road weather station | nothing; the ODD-exit tests are not executed | only the ODD monitor says that the ODD monitor is in time |
| 6 | behaviours with a threshold and without situation; a rule that gives each encounter exactly one scenario | ten scenarios; everything else is absent by stipulation (AS-05) | run the rule over a log: the first encounter without a row breaks the argument |
| 6 | signed limits, and the authority's view on them | invention, in the order of `kroger2025` | no signature, or a limit that changes after the first result |
| 6 | the rate of each situation for a reference vehicle that drives with the traffic | invention | the rate comes from your own vehicle. A hesitating vehicle then gets a larger budget (MA-06) |
| 6 | an injury curve for each partner and impact direction | curves for car fronts (`lubbe2022`) and occupants (`wang2022`); none for a cyclist who hits the side (DF-06) | ask for the curve for a side impact, a child, a lorry. Two published curves give 0.6 % and 5 % pedestrian deaths at 50 km/h (contradiction C23) |
| 7 | logs with labels for each listed condition, also when the system missed it | the log marks presence and recognition | you cannot count encounters at night, on a wet road, with dark clothing. In R1.2 combinations with fewer than 30 encounters carry 33 % of the harm probability of LS-01 (limit 10 %). This alone made the outcome `conditional` |
| 7 | two analyses by different people; misuse by passengers, others and operators | HAZOP and STPA by one author, one random search, eight misuse cases | the second method finds nothing new. In RX-1 each found points that the other missed |
| 7 | detection performance per condition, in independent sequences: at least 3/ε to show an error share below ε at 95 % ([docs/12](../docs/12-literature-review.md)). Calculation: ε = 0.001 needs 3,000 sequences per condition | the drive | the evidence is counted in frames |
| 8 | the recognition rate of the condition that starts a measure, where detection is worst | counted in the drive, assumed independent of detection (DF-05) | TEST-203 has no result. If recognition fails together with detection, R1.2 has 2.7 A instead of 0.67 A for serious harm to pedestrians |
| 8 | the right to restrict speed, area and weather, and somebody who bears the lost trips | parameters | a measure has to wait for a software release |
| 8 | side effects of each measure on all scenarios | all scenarios computed again | the field "side effects" is empty |
| 9 | a frozen plan: budgets, conditions, estimators, exclusions, stop rule | `evidence/*/plan.json` | ask for the hash of the plan and the date of the first counted hour |
| 9 | the trip plan of the later operation | 30 % night, 20 % wet road; districts and hours are not in the log | nobody can state the planned shares |
| 9 | recordings of each scenario for distributions and their dependence | the drive; the pilot of 5,000 h was not driven, an invented prior stands for it | ask what could not be learned. RX-1 lists eight dependences for LS-02 |
| 9 | the same cases on the track and in the simulator, split by lot | 240 pairs on an invented proving ground: 120 correct the twin, 120 test it | the runs that corrected the simulator also test it (CR-07) |
| 10 | track with rain, fog, low friction and dummies; test bench with injected faults; test passengers and operators | nothing: 27 of 59 tests are not executed | tests without a result are missing in the report instead of listed |
| 10 | tests that can fail, with enough cases | defined in [cl10](workproducts/cl10_tests.yaml) | ask which result would be a failure. Calculation at 95 %: 10 cases without failure show a share below 26 %, 300 cases below 1 % |
| 10 | the tested function inside the simulator | the twin has no gap rule, no waiting, no ODD monitor | a requirement "passes" in a simulator that does not contain it (TEST-417 stays undecided) |
| 11 | every encounter counted, also the harmless ones; raw data for the strangest and for rare combinations | counted by construction, 6.5 million per drive. Kept: a random sample, the 2,000 most extreme per scenario and measure, the first 100 of every combination | compare with 100 h of raw data, drawn at random and labelled without the system's output (DF-17) |
| 11 | a simulator that predicts each single encounter | formulas | you cannot say how unusual one encounter was |
| 11 | reviewers from outside development, and their time | assumption: a review finds 95 %. 878 and 931 surprises in the two drives | mix known anomalies into the data. RX-1: 200 per kind and scenario, lowest bound of the share found 0.76 |
| 11 | a new drive after every change of software or list, and a rule for interventions of safety drivers | a new drive per release; nobody intervenes (DF-15) | old hours are in the count, or interventions have no replay |
| 12 | a human assessor who wrote none of it and can reject | an AI agent: 11 of 15 work products not accepted at the first look; no human (OPEN-02) | the assessor owns a work product (MA-29) |
| 12 | a decision maker for limits and named groups | nobody; these stay named conditions | "accepted limit" without name and date |
| 13 | somebody on duty who can ground the fleet alone, and a channel to every vehicle | a computed rehearsal (TEST-902) | give an invented alarm on a Sunday and stop the time until the last vehicle confirms. Target of RX-1: 60 s after the decision |
| 13 | a data source for each indicator, independent of the function that it judges | 8 of 15 indicators computed; the log lacks the data for 7 | an indicator shows zero because nobody measures it |
| 13 | reviewers who grow with the fleet; contact and deadlines of the authorities | assumption: review within 7 days | fewer than 95 % of the surprises are reviewed in time (SPI-12) |

### Assumptions that carry the verdict of R1.2
Each one is a job in a real project.

| Assumption | Replace it by | If you cannot |
|---|---|---|
| The log holds every encounter (DF-17) | labelled random raw data | add the bound of the missed share to the rate. Calculation: no miss in n encounters shows a share below 3/n (95 %) |
| The drive represents the later operation (DF-02) | routes drawn by lot from the trip plan, in all seasons | allow only the districts, hours and weather that were driven |
| Recognition is independent of detection (DF-05) | TEST-203 in the worst 5 % of the detection distances | use the result for full dependence. R1.2 is then above the limit |
| Harm per encounter with an unlisted condition stays below a cap (AS-02, DF-18) | harm if detection is blind | use that value. For pedestrians the part for unlisted conditions alone then is 0.20 A (serious) and 0.30 A (fatal), where 0.10 A is reserved. The whole bound for fatal harm rises from 0.81 A to 1.03 A, and 0.9 A is allowed |
| A review finds 95 % (AS-06) | seeded anomalies that the real reviewers do not know about | use the lowest bound that you measured |
| Only front impacts count (AS-01, DF-06) | motion and injury curves for side contacts | exclude them in the claim itself. A quick estimate gives three to six side contacts for each front contact |
| The twin has the right form (DF-01) | encounters near the limit, kept with raw data | keep several tail models and take the worst. Beyond the data it stays an extrapolation |
| One proving ground stands for the city (DF-12) | friction on 50 crossings drawn by lot (TEST-302) | lower the wet-road speed everywhere |
| Passengers, operators and safety drivers change nothing (DF-15, DF-16) | drives with passengers and the planned number of vehicles per operator; replay of every intervention | count every intervention as a hazardous behaviour |
| Electronic faults use at most 10 % of A (IF-01) | the result of functional safety | the sum has an open term, and there is no verdict |

### The two numbers that decide whether it is possible
- **Kilometres.** Rates in RX-1 are 100 times larger than realistic, so its 800,000 h stand for 80 million hours. Calculation: 100 vehicles with 4,000 h a year drive 400,000 h a year and need 200 years for this, for one release. A real argument therefore needs limits on speed, area and conditions, a staged release with few vehicles, and field monitoring that can stop the fleet. It cannot wait for the proof.
- **Simulation.** R1.1 and R1.2 used 3.0 billion runs each; R1.0 failed before its drive. Calculation: at 10 seconds per run this is about 950 years on one core, or 35 days on 10,000 cores, per release. RX-1 could do it because its formulas take less than a microsecond. Do not count on a shortcut: with the usual provable bounds no method beat plain random simulation here, up to a million runs ([LEDGER.md](LEDGER.md), T5). A newer bound does, from about 30 expected failures on, but it was tried only where the one failure region is known ([map of routes](site/sotif-map.html), betting bound). It saves simulation, never road hours. A fast model may help, if it is validated itself.

### Sizes from the literature
| Need | Size | Source |
|---|---|---|
| Road test alone, human fatality rate, 95 % | 275 million miles without a death; 12.5 years with 100 vehicles | `kalra2016` |
| More confidence | from 67 to 99 % multiplies the distance by 4.6; no method replaces the field test fully | `betschinske2025` |
| Recordings for one scenario type | 12,443 cut-ins for a model with 15 parameters | `gyllenhammar2025` |
| Choice of the distribution model | 2,916 cut-ins, 4 parameters: two models differ by a factor of about 40 in the collision probability | `degelder2025` |

The ids are in [knowledge/sources.yaml](../knowledge/sources.yaml). The repository has no source for person-months, labelling cost or storage. Get your own quotes.

### People and roles
| Role | Must be able to | Must not |
|---|---|---|
| Safety lead (SOTIF) | Clauses 5 to 13, argument | assess the own work |
| Validation lead, statistician | plan, bounds, rare events, tails, clustered data | change the plan after the first counted hour |
| Simulation engineer | model, comparison with the track | review surprises or estimate the power of the review |
| Test and data engineers | track, drive, exposure, labels, one trip counted once | exclude data without a rule in the plan |
| Safety monitor of the drive | see every contact at once and stop the drive | belong to the analysis team |
| Surprise reviewers, at least two | read raw data | know the simulated result, belong to development |
| Independent assessor, a human | reject work products | have written any of them |
| Safety manager | decide on the release and accept the remaining risk in writing | overrule a failed check |
| Duty officer, operators, contact to the authorities | restrict, ground, report | wait for approval before grounding |

### Tools
A requirements and trace tool that finds open links by itself; versioned storage with hashes for data, simulator, plan and software; a simulator with fixed seeds; a review tool for surprises; automatic checks such as [rx1/process/checks.py](rx1/process/checks.py).

### What you can take over directly
`rx1/stats/` (bounds, with tests), the structure of `workproducts/`, `rx1/trace.py`, the checks, and the planted defects in `rx1/audit/` as a test of your own process.

### What this mock cannot give you
Any number for a real vehicle. Proof that a limit is acceptable. A validated perception model. The behaviour of real road users. The judgement of a human assessor.
