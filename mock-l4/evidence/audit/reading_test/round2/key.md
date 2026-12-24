# Key, round 2

Paths are relative to mock-l4/.

## 1
Answer: The drive met conditions that nobody had listed (bound on them 10.8 A, allowed 0.1 A; total 11.1 A), and the critical tail-fit check failed. The high two-wheeler and occupant bounds do not show that these groups are at unacceptable risk: their true risk was far below the limit, the unlisted conditions were met by pedestrians only, but their one rate counts for every group.
Must contain: (a) the unlisted conditions found in the drive, or the failed tail check, as reason for rejection; (b) that those groups were in truth not above the limit (or that the bounds are inflated by pedestrian finds counted for all groups).
Where: site/index.html, "What the team claimed, and what is true" (R1.1), Clause 11, Clause 12 table.

## 2
Answer: No. R1.2 as it is was accepted in 0 of 60 programmes, but other safe systems are often accepted: RX-1 without its two frequent hidden conditions, at 0.3 of the limit, in 86 to 96 %, and 24 other invented worlds in 63 to 79 % on average, which for the other worlds is below the 80 % asked for.
Must contain: no; R1.2 practically never (0) accepted; other safe systems are accepted in a large share (rough figures or "most of the time"); the other worlds fall short of the 80 % asked for.
Where: README.md "What closed means here"; SCORECARD.md M6; site/index.html "No unsafe system got a yes".

## 3
Answer: It assumes that every road user (encounter) is in the log and that every surprise is really reviewed. For conditions outside the claimed size the evidence is much weaker: none accepted in 16 to 18 cases, so only an upper limit of about 15 to 17 % (against 3.7 %), with no threshold.
Must contain: both assumptions; that the statement outside the claim is clearly weaker (wide upper limit / few cases), although no wrong yes was observed.
Where: README.md "The result: not closed"; SCORECARD.md M5a, M5b.

## 4
Answer: The gate: if the estimate (from simulation) of any scenario is above its limit, the drive does not start. The plan (with budgets) is frozen and hashed before. R1.0 failed there, in the hidden-pedestrian scenario LS-02, and was rejected with 0 h driven.
Must contain: an estimate per scenario above its limit stops the drive; the plan is frozen beforehand; R1.0 was rejected there without driving, because of the hidden / occluded pedestrian (LS-02).
Where: site/index.html Clause 9 "The plan is frozen, and R1.0 fails before its first kilometre".

## 5
Answer: The same cases are run on the proving ground and in the simulator; one half of the pairs corrects the simulator, the other half tests it. For the tail, three tail models are fitted to the drive, all are kept and the worst counts; if none fits, a critical check fails and the release is rejected.
Must contain: paired runs, with separate parts for correcting and testing; several tail models fitted to the drive data with the worst one counting. (The fit check is not required.)
Where: site/index.html Clause 9, Annex C.1.

## 6
Answer: Every single find is examined within 7 days and leads to a restriction at once. The statistical alarm is too slow: at twice the allowed rate a fleet would drive for more than a year before it fires.
Must contain: each single find is acted on (review and/or restriction) without waiting for statistics; reason: the statistical test takes too long.
Where: site/index.html Clause 13; workproducts/cl13_operation.yaml SPI-01.

## 7
Answer: Its bound holds and it accepts no unsafe release, but it accepts nothing at all, not even the safe R1.2: the bound is thousands of times (26,845) the known risk, because nearly all encounters in which some component is outside its limit end without contact, yet each is counted as harm (impact).
Must contain: of no use / accepts nothing (bound far too large); reason: a component leaving its limit is counted as harm although it almost never leads to one.
Where: site/sotif-map.html "Structure of the known risk", card "Modular argument".

## 8
Answer: It shows that the listed attribute combinations were exercised (and can find some failures when each test is run many times). It does not show completeness or safety: attributes that are missing are not in the denominator (none of the 3 hidden conditions was an attribute), and it is not a measure of risk; with one run per test, R1.0 showed no contact although it broke the criterion by a factor of about 10.
Must contain: nothing about missing attributes / hidden conditions; it is not a measure of risk or basis for release.
Where: site/sotif-map.html "Coverage", card "2-wise and 3-wise ODD coverage".

## 9
Answer: AS-02: the harm from a hidden condition has a cap, which is wrong if the condition blinds detection. DF-05: recognition (of wet road or hidden places) fails together with detection. In either case the bound exceeds the allowed 0.9 A (pedestrian, fatal: 1.03 A and 3.5 A instead of 0.81 A).
Must contain: both doubts in substance; that either one would put the bound above what is allowed.
Where: README.md "Two doubts about the number 0.81"; site/index.html top.

## 10
Answer: Only unlisted conditions in known scenario types; new scenario types are excluded by stipulation (AS-05). The drive comparison can miss a condition that leaves no visible deviation from the simulator, is too rare to be met in the drive, or is weaker than the claimed (detectable) size.
Must contain: unlisted conditions in known scenario types; new scenario types excluded; at least one of: no visible residual, too rare to be met, below the claimed/detectable size.
Where: README.md "What a true verdict here does not show"; site/sotif-map.html card "Reviewed surprise rate"; SCORECARD.md M5b.

## 11
Answer: Draw a random sample of raw data, have people label it without seeing the system's output, and compare with the log (missed road users, missing labels). If this cannot be done, add the bound of the missed share to the rate (no miss in n encounters shows a share below 3/n).
Must contain: comparison of the log with a random sample of raw data labelled independently of the system; otherwise the possible missed share is added to (allowed for in) the rates.
Where: REPRODUCE.md C, "In which order" step 3 and "Assumptions that carry the verdict of R1.2" (DF-17).

## 12
Answer: No. make verify runs the fast tests, repeats one of ten simulation batches and recomputes all bounds and verdicts from the stored counts; it does not repeat the drive, the parameter estimation or the corner tests. That is make verify-full.
Must contain: no; only part of the simulation and bounds/verdicts from stored counts were repeated; at least one of drive, parameter estimation, corner tests (or the full simulation) was not; or that the full run is make verify-full.
Where: REPRODUCE.md A "Steps"; README.md "Run it".
