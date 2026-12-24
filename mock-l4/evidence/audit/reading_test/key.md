# Key

## 1
Answer: No. Closed needs all four of complete argument, true verdicts, defects caught, limits as numbers; only "defects caught" holds. No unsafe release was accepted, but the safe R1.2 was not accepted either (0 of 60 programmes).
Must contain: "no"; only S3 (planted defects) holds; errors are on the side of refusing a safe release, no wrong yes.
Where: mock-l4/README.md "What closed means here"; SCORECARD.md top table; site/index.html "RX-1 is not closed".

## 2
Answer: Conditional means no limit is shown to be broken (no estimate above a limit, no critical check failed), but a bound or a named condition is open. R1.2 is in truth safe (0.27 of the criterion); the recommendation can never be better than conditional because tests with people and hardware and a human assessor are missing.
Must contain: meaning (not a reject, not a yes; something open); truly safe / below the limit; never better than conditional, with the missing human assessor (or missing tests).
Where: record/README.md "Terms"; site/index.html Clause 12; mock-l4/README.md result table and "Who did what".

## 3
Answer: The rule on rare (thin) combinations of conditions: combinations met in fewer than 30 encounters carry about 33-34 % of the harm probability of LS-01, where at most 10 % is allowed. The bounds themselves hold (0.81 of the limit, 0.9 allowed).
Must contain: rare/thin combinations rule (too few stored encounters for a length-of-drive reason); not that a risk bound exceeded the limit.
Where: site/index.html "Two levers" chart and text; REPRODUCE.md C, clause 7 row; record/journal.yaml J-223.

## 4
Answer: A limit per harm class and road-user group, split over the scenarios in proportion to exposure (equal protection), with reserves for unlisted conditions and electronic faults; frozen hashed plan and a gate before the drive; bound of known risk per scenario (random simulation, tail models, parameter and rate uncertainty) plus bound of unlisted risk; reject if an estimate is above a limit or a critical check fails, accept if all bounds stay below their limits (sum at most 0.9 A), else conditional.
Must contain: split of the criterion into budgets; upper bounds, known plus unlisted summed against the limit; the three outcomes; (plan frozen before the drive is a plus).
Where: site/index.html Clauses 6.5/9, 10, 11, 12.

## 5
Answer: Listed conditions: corner tests, random simulation with an exact count bound and factors for parameter and tail-form error. Unlisted: every drive encounter compared with the simulator, surprises reviewed blind, bound on the rate divided by detection power (from planted anomalies) times a capped harm per encounter. Needed because the lists were incomplete: none of the 3 hidden conditions was listed, and in R1.1 they cause 81 % of serious pedestrian harm.
Must contain: simulation-based bound for known; drive comparison/surprise review for unknown with detection power and harm cap (at least one of the two); reason: lists miss conditions that dominate the risk.
Where: site/index.html Clauses 7, 10, 11.

## 6
Answer: No. More runs tighten the bounds but add no road hours, so the blocking rule does not move; more hours help only slowly, the rule opening at about 15 to 20 times the drive (with a log that grows), not at 10 times. Importance sampling with one design point misses other failure regions, so the estimate is too low and its interval looks certain while the bound does not hold.
Must contain: runs cannot open the rule; hours can, but only at many times (more than 10x) the drive; IS misses a second region and reports a too low value with a false confidence.
Where: site/index.html "Two levers"; record/journal.yaml J-223, J-224; site/sotif-map.html "Small failure probability".

## 7
Answer: It accepts the unacceptable R1.1 in 69 % of programmes (and R1.2 in 99.8 %) because the unchecked twin is optimistic (R1.1's true rate is about 9 times the twin's), and the prior weighs like several times the whole drive in event-free hours. The bound formula is only valid if the belief is true.
Must contain: unsafe (accepts R1.1); reason: wrong optimistic simulator prior that outweighs the drive data.
Where: site/sotif-map.html "Validation target", card "Bayesian, prior from the unchecked twin".

## 8
Answer: HAZOP and STPA reached all 9 hazardous events with harm but named none of the 3 hidden triggering conditions. The drive of R1.1, compared with the simulator and reviewed, found 2 of the 3.
Must contain: behaviours/events found, causes (hidden conditions) not; the drive with surprise review found two.
Where: site/sotif-map.html "Hazard identification" and "Reviewed surprise rate"; site/index.html Clause 7.

## 9
Answer: Rates are 100 times larger than realistic, so 800,000 h stand for 80 million hours, which nobody drives before release. A real argument needs staged release with few vehicles, limits on speed, area and conditions, field monitoring that can stop the fleet, or named assumptions.
Must contain: the scaling (factor 100 / 80 million h); at least two of: staged release, restrictions, monitoring, named assumptions.
Where: mock-l4/README.md "Scale"; REPRODUCE.md "two numbers that decide".

## 10
Answer: Only AI agents (authors, reviewers, assessor, same kind of model, possible shared blind spots); no human assessor. The world is invented and simple: encounters are formulas with one partner and no reacting road users, perception is a distance distribution, the log holds every road user, no safety driver, limits and exposures invented, some harm types not counted.
Must contain: AI-only review, no human, shared blind spot (the last optional); two correct simplifications.
Where: mock-l4/README.md "Who did what"; site/index.html "What this does not show".

## 11
Answer: The calculation repeats byte by byte on the same kind of processor with the same package versions (other compiler settings changed three values in the sixth digit; counts, bounds, outcomes equal). The build by AI agents repeats only as a method, not in code or wording; on a real system only the steps carry over, numbers, data and effort are your own.
Must contain: calculation identical under the same conditions; agent build not identical; real system gets steps, not numbers.
Where: REPRODUCE.md opening table and sections A, B.

## 12
Answer: Acceptable risk per severity and road-user group with a signer; error rate for a wrong release and its sharing over bounds and attempts; what stops a release and who may stop it; budget split rule independent of test cost; what happens with an encounter that fits no scenario; who accepts limits of the claim; and the plan (budgets, conditions, estimators, exclusions, stop rule) frozen and hashed.
Must contain: at least four of these, including the risk limit and the frozen plan or error rate.
Where: REPRODUCE.md C "Decide before the first test" and "In which order".
