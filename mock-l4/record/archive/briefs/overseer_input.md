Historical record. Later corrections: see journal and ledger.

# Input of the overseer for the learning record
Not in any other file. Everything here may be published in this wording or shorter. The person who asked is "the safety engineer". Never name a person, employer or client.

## A. Questions of the safety engineer while the course was built (Oct to Dec 2026), and where the answer is
Check every answer against the file before you use it. If a file says something else, the file wins; tell me.
1. From a HARA with hazardous behaviours and hazardous events, thousands of logical scenarios: how is the risk of all scenarios derived? -> sum over logical scenarios of rate x probability of harm; docs 01, 06, 07; RX-1: SPEC 4.
2. Many scenarios are run, some critical, some not. How does one number come out of them? -> weights by how often a case occurs in use; a share of failed tests without weights is no probability; docs 01, 04; mean of weights in docs/12.
3. What do field data tell, and what is leading and lagging? -> docs 02 (SPIs); RX-1: clause 13.
4. How is the validation target split among the risks, and what decides the split? -> docs 08. Correction by the engineer: the split must never depend on test cost. Equal protection per encounter.
5. Does each hazardous event have a validation target, or does each contribute to one? -> one acceptance criterion can be shared by several hazardous events; one event can come from different behaviours; docs 08.
6. Do harms of different severity need different criteria? -> yes, one limit per severity class, and the injury-risk curve links them; docs 08, 09 part on pi.
7. How do I get from the HARA to the probability of harm and the injury-risk curve? -> docs 09 (derivation), docs 10 (sliders).
8. With importance sampling, need I drive less? -> No. It saves simulation runs only, not the kilometres that validate exposure, simulator and unknown conditions. And only with a bound that is valid; mean-shift with one design point can report a bound below the truth (docs/12, evidence of T5).
9. How are dozens of behaviours and hundreds of events scaled to an L4 system? -> docs 11.
10. How do coverage and granularity of ODD elements enter? -> docs 07; RX-1: pairwise coverage 100 % found none of the hidden conditions.
11. Are the formulas right? -> a check against the standard and newer papers found errors; docs/12, knowledge/corrections.yaml.
12. A hazardous behaviour carries no situation (correction by the engineer): "does not yield", "unintended braking", not "does not yield at night". RX-1 first broke this rule in another form: one behaviour contained the collision itself (ruling R-06).

## B. Decisions and surprises of the overseer that are only partly in the ledger
1. "Solve SOTIF" cannot mean "no risk left". It was replaced by four checkable conditions for one invented system. Why: otherwise nobody can say when the work is done, or that it failed.
2. Metrics and thresholds were fixed before the first result, and stay, also when they look badly chosen later.
3. Authors never see the truth, defect authors never see the checks, check authors never see the defects. Cost: more hand-overs. Gain: M7 means something.
4. A test suite written by the author found 1 of 3 errors that were planted in the statistics code. An independent reader found 3 of 3. So: every piece of statistics gets a second reader and tests against known truth, not only unit tests.
5. The first plan of the safety work failed the independent assessment: 11 critical findings, 11 of 15 work products sent back.
6. Random numbers: blocks were shared between seeds, so eight pooled runs held the information of fewer than four. Nothing looked wrong. Found by the independence test.
7. The first truth calculation claimed 15 % error and was wrong by a factor of 3.5: a rare harm that is never hit is missing in the error bar too.
8. A commit went in although four tests failed. Since then a script commits only if everything is green.
9. The overseer changed two encounter rates (ruling R-05) and broke derived numbers in tests: one source per number, everything else computed.
10. The overseer learned part of an outcome before the official run (note on independence in the ledger). It was written down, nothing was changed, and the people who decide were not told.
11. The official run was cut off by a shutdown and started again with the same code and seed. The two finished releases came out identical byte by byte. That was only possible because no result depends on time, machine load or order.
12. Agents that wait for long computations use up the usage limit. Better: write a resumable script, run it once, and call the agent when the data exist.
13. The comparison of 52 methods had been published in the branch before anybody independent had read it. The review found 9 critical and 20 major points, among them "wrong" for an unbiased estimator that had bad luck, and "bound fails" for methods that promise no bound. Lesson: a comparison needs a reader who defends the losers.
14. The scorecard showed that a whole step (how known risk is added up) had no alternative methods although the plan listed it. A metric that counts completeness found it, no reader did.
15. R1.2 is safe in truth (0.27 of the limit) and still only "conditional", because one check of the risk model asks for data in rare combinations of conditions that 800,000 h do not deliver (TEST-101: 33 % of the failure probability of LS-01 lies in combinations with fewer than 30 rows, limit 10 %). The check was not changed afterwards.
