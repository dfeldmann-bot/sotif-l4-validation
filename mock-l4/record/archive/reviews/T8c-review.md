Historical record. Later corrections: see journal and ledger.

# Review of the scorecard (T8c): is each "met" deserved?

Reviewer: independent AI agent, wrote none of this. State reviewed: branch `mock-l4`, commit 525a202, 2026-12-24. Paths are relative to `./` unless absolute.

**1 critical, 9 major, 10 minor.** The published files follow from the evidence: `defects.json` is reproduced exactly from the raw rows, and all 15 rows of the scorecard are reproduced by the code. The problems lie in what the numbers are said to mean.

| Metric | Card | My mark | Why |
|---|---|---|---|
| M1 | met | met, with a narrow reading that must be stated | MA-4 |
| M2 | met | **missed** until CL-13.1b is an open item; then at most 23 of 25 | MA-3 |
| M3 | met | met | rule fixed before the deciding cell existed |
| M4 | met | met | clean |
| M5a | met | met; the quoted limit is not a limit from real programmes | MA-9 |
| M7 | met | met, exactly at the threshold | MA-6, MA-7 |
| M9 | met | **missed**, 14 of 15 steps | MA-2 |
| M10 | met | met, but the word "answer" is wrong | MA-8 |
| M13 | met | **missed as the card words it**; the total bound does cover | C-1, MA-5 |

## Critical

**C-1. M13: "although none of them is right" is false.** `mock-l4/SCORECARD.md:22`, `mock-l4/rx1/audit/scorecard.py:64`.
- In all 10 scenarios one of the three tail models is exactly the true one. Nature has a Student-t tail with 8 degrees of freedom in LS-01, 02, 03, 04, 09, 10 and a normal tail in LS-05 to LS-08 (`rx1/audit/world/nature.yaml`, `line`). The process fits normal, t and gpd, with 1/nu free from 0.001 to 0.45 (`rx1/process/credibility.py:30`).
- Test: I built the twin block from nature's numbers without unlisted conditions (R1.1). It is identical to nature's block in every field, for 10 of 10 scenarios. So nature lies inside the model space of the twin, dependence and speed effect included.
- The process finds it: in R1.2 the fitted 1/nu is 0.124 to 0.131 in those six scenarios; the truth is 0.125.
- So M13 measures the fitting of parameters, not an error of the model form. `mock-l4/record/journal.yaml:407` ("another tail, another dependence ... a new metric covers the model form") claims the same thing wrongly.
- Smallest correction: "Does the upper bound (worst of three tail models x parameter factor) cover the true probability? In RX-1 one of the three models is the true one." Correct the journal entry too.

## Major

**MA-1. The head text defines "met" as "closed for RX-1".** `SCORECARD.md:3`, `scorecard.py:428`.
- SPEC 1 calls SOTIF closed only if S1 to S4 all hold. S2 needs safe releases to be accepted. M6 is missed: R1.2 has a true risk of 0.27 A and is accepted in 0 of 5,000 accelerated and 0 of 60 full programmes. S4 needs M8, M14 and M5b, which are not measured.
- The head never says that RX-1 is **not** closed, does not name the missed metric and does not say what follows. The reader finds "9 met" and "met means closed".
- SPEC 1 does not say which metrics belong to S1 to S4. The card has to.
- Correction: "RX-1 is not closed. S2 fails: the process rejects unsafe releases but never accepted the safe R1.2 (M6). S4 is open (M5b, M8, M14 not measured). 'Met' refers to one metric only." Add a row S1 to S4 with their metrics.

**MA-2. M9 is met only by counting one route twice.** `scorecard.py:343-344`.
- SPEC 2 asks for at least 2 executed routes per computational step. "Coverage" has one executed route (`coverage.t_wise` in `evidence/audit/routes.json`); the other two are documented only. The code counts its 2-wise and 3-wise arrays as two.
- SPEC 7 lists "2-wise and 3-wise ODD coverage" as one route. The reading entered with commit 8a3139f (2026-12-23 12:18), after the routes had been run (af12d22, 07:26). It stands in the code and in T8c.md, not on the card.
- Correction: mark M9 missed (14 of 15), or execute a second coverage route.

**MA-3. M2 counts an activity that did not take place.** `workproducts/clause_checklist.yaml:33`, `rx1/trace.py:475-481`.
- CL-13.1b: "The process is carried out during operation and keeps the SOTIF achieved". Its evidence is `evidence/R1.2/operation.json`: a plan with limits, no alarms, and TEST-902. TEST-902 draws the duty officer's decision from a lognormal with median 20 min against a limit of 60 min (`rx1/process/operation.py:141`), so it can hardly fail. There was no operation, and M14 is not measured.
- Without it 23 of 25 (92 %) are real. But SPEC wants the rest to be open items, and CL-13.1b is none, so the condition fails as the files stand.
- "Real" in the code means that one named file exists. Two more objectives are only partly shown: CL-10.1b (misuse; TEST-601 to 604 not executed, three misuse conditions run in the twin only) and CL-10.1e (fallback and minimal-risk condition; TEST-701, 702 not executed). The verdict's own readiness list says "no" for them (RC-03, RC-05). With all three open it is 22 of 25, 88 %, below the threshold.
- Correction: enter CL-13.1b as an open item and say on the card that 27 of 59 tests were not executed.

**MA-4. M1 reports "1 open item"; the programme lists more.** `rx1/trace.py:460, 467`, `evidence/audit/trace.json` M1.open_items.
- Three doubts have the status "not decided in the mock": DF-09, DF-12, DF-20. DF-12 and DF-20 attach to C-1.5.2 and C-1.5.3, the claims that carry the verdict. SPEC: "no open item supports the verdict". The code looks for the status "open" only, so these three are never seen. The recommendation of R1.2 names all three as conditions.
- `trace.py:439` accepts `{"status": "not performed"}` as valid evidence: seven of the eight files of R1.0 are of this kind.
- Correction: add to the remark "3 doubts not decided (DF-09, DF-12, DF-20), two of them under verdict claims, and 27 of 59 tests not executed; both are conditions of the release, not counted as open items".

**MA-5. The worlds in which none of the three models is right are not on the card.** `evidence/audit/oc.json` M13.outside_the_family.
- Coverage 0.87 with a gpd tail of xi 0.3 and 0.20 with a tail that starts at the 1 % quantile (bound down to 0.26 of the truth). Both are below 90 %. In the first world the fit check stopped only 1 of 3 drives. (3 drives each: an indication, not a rate.) SPEC 1 says that M13 measures how the method degrades outside.
- The metric speaks of "3 tail families that the data cannot reject". At the frozen level 0.001 all three survive in 4 of 10 scenarios of R1.2 (LS-05 to 08), one in LS-09, and none in LS-01 and LS-02 of R1.1.
- 67.8 % without the parameter factor is on the card, but not that the metric would be missed that way. The reading itself was fixed before the first run (817994b, 08:19); that is clean.
- Correction: put the two outside results and the reading into the remark.

**MA-6. The author of the checks knew the open list.** `LEDGER.md:68` ("38 checks written without knowledge of the defects").
- True for S01 to S10, false for D1 to D12. The brief (`../briefs/T7c.md`) orders him to read SPEC 8 and lists checks that match D1 to D12 almost one by one. `rx1/process/checks.py:44` sets a threshold with "the planted defect of SPEC 8 is 0.14" as the reason.
- So 10 of 12 shows that checks written for these defects work. Only the sealed result, 7 of 10, says something about unknown mistakes.
- Correction: one sentence under the M7 table; correct the ledger.

**MA-7. The tenth detection depends on a special mode in which false alarms were not measured.** `rx1/audit/defects.py:331, 422-433`.
- 10 is exactly the threshold. D7 is counted in a programme with the real simulation of LS-02. As a normal replicate it is missed in 3 of 3 seeds (on the card under "not counted"); then M7 would be 9 of 12.
- The choice is defensible (the official run has the simulation) and was fixed before the checks were opened (3afd913). But all 200 clean programmes are replicates, where the deciding check `rows_agree_with_simulation` has nothing to compare. Its false-alarm rate rests on 3 clean mixed programmes and 2 official releases.
- Correction: say "exactly at the threshold; D7 needs the full simulation, and its check was not exercised by the 200 clean programmes".

**MA-8. M10: "115 of 115 identifiers answer" did not happen.** `SCORECARD.md:19`, `evidence/audit/links.json` (`status: null` for all 115).
- No request reached a source from the check program. The file says so itself: 'answers' means that a search result or a fetched page showed the address with the title. 105 entries are fetched pages, 10 search results. Four that could not be confirmed were given other addresses (3c67f79).
- Correction: "115 of 115 identifiers were seen with the matching title in a page fetch or a search; no HTTP status was observed".

**MA-9. M5a: 0.000624 is not an upper limit from real programmes.** `SCORECARD.md:13`, `oc.json` M5a, replicates, validation.
- The programmes are drawn from a smoothed bootstrap over 80 to 240 real unit replicates. SPEC allows that, but the card does not say it. 0 of 80 alone gives an upper limit of 3.7 %. Only 20 full programmes have a criterion broken by known risk, plus 3 of R1.1 as it is: 0 of 23, upper limit 12 %.
- Two terms of the fast version were added after a comparison with the full programmes that now count as its check (said in `oc.py`, not on the card).
- The conclusion is safe: at 1.0 A the smallest upper total is 1.21 A, `accept` needs 0.9 A. Counting only `accept` hides nothing either: for known risk of 1.0 A or more, `conditional` occurs in at most 0.04 % of the programmes.
- Correction: add "accelerated programmes; 23 full programmes with an unsafe release, none accepted".

## Minor

1. **M3, "30 of 30 cells"**: 14 different comparisons. Eight scenarios are the same in all releases and are counted three times. Say "30 cells, 14 of them different".
2. **M3, LS-04**: the substitute in the noisier world is the weaker test. There the line integration has an error of 19 % (collisions) and 13 % (serious), so |z| <= 4 excludes almost nothing (`rx1/audit/world/m3.json`, truth_rse). The capped cell itself is better evidence: 865 collisions, ratio 1.037, z 1.05. P(HB) is 5 % high in both worlds (1.054 and 1.049), which looks like a small real error; nobody has explained it.
3. **M3, history**: the first cells hold 400 s of computing and were committed 380 s after the rule. For them git cannot show that the rule came first.
4. **M7, "clean"** means a world in which nature equals the first assumptions of the team (`defects.py:381`, `sealed.py:306`). Of the 30 clean control programmes of the defect table 9 have a failing check: 6 by the rate rule in worlds with 30 times more braking, 3 by the mixed mode of D7. The card mentions neither.
5. **M7, sealed**: SPEC plans 6 with a target of 4. Ten were written, the target stayed 4. Scaled, it would be 7 of 10, which is reached exactly. The first six alone give 3 of 6.
6. **D8** is found by the recount against the frozen level, not by `plan_hash_unchanged`, the check made for it. The guard that would have stopped the programme was switched to "report". Say so.
7. **M5a**: the deciding group has 4,800 programmes (240 x 20); SPEC asks for 5,000.
8. **M1, "0 orphans"**: 21 items are exempt (hazardous events stipulated as absent (18), HE-2.3 outside the claim, HB-6 as interface, 1 HAZOP line without a hazard). State the number.
9. **Sources**: the titles of `nist_acts` and `eu_ai_act` are descriptions, not the titles of the pages (see question 5).
10. **"Metrics and thresholds were fixed before the first result"** is true (the rows of SPEC 2 are unchanged since a784ed2). The readings were not all fixed then: M9 came after the routes (MA-2), M6 was changed after the first replicates, there to make it harder. Say it in one line.

## The seven questions

**1. Does the code compute what SPEC 2 demands?** Thresholds: yes, for all nine. Easier readings: M9 (MA-2), M2 (MA-3), M1 (MA-4), M13 (MA-5), M7 sealed (minor 5). Of these the card shows only the 67.8 % of M13. M3: reading stated. **M4: clean** (54 rows, 20,000 repetitions, at 95 % and at the lowest and highest confidence used; composite per scenario).

**2. M7, open defects.** **Not softened, and the detections are real.** The definitions are byte-identical to 3afd913, the commit before the checks were opened; only the uncounted variant "D12 stated" came later. Every defect has the same result in 3 of 3 seeds.

| | Why the check fires (raw rows, seed 88001) | Side effect of the harness? |
|---|---|---|
| D1 | HE-7.1 has no serious and no fatal criterion | no |
| D2 | 4 combinations with two rows; log and twin disagree in LS-01 | no |
| D3 | 1 combination without a row | no |
| D5 | log / twin = 0.87 in the median; margin off by 6 m on the track | no |
| D6 | wet deceleration off by -0.183, computed from the raw track runs, not from the flag in the file | no |
| D7 | rows 1.66e-7, simulation 2.40e-7 | no, but see MA-7; the second failing check fires in the clean run too and is rightly not counted |
| D8 | 19 finds beyond the frozen level, 0 reported | no, see minor 6 |
| D9 | exposure equal to that of R1.1; the log carries the name R1.1 | no; the first reason holds without the label |
| D10 | rate 10 times the plan; copies; every count a multiple of 10 | no. Exact copies are crude, but the rate rule alone would fire |
| D11 | harm differs from the second implementation; fatal above serious | no |

I repeated D10 (seed 88001): same checks, same messages. D4 took the harder reading and was missed. **Other readings are kept out of the count: clean.** **Checks frozen before the defects were opened: clean** (sha256 e659722c... in 6b789d6 at 08:37, in 3afd913 and today; merged 09:11; D1 to D12 written 09:22). Times are those that the agents' commits carry.

**3. False alarms.** **Clean in number and seeds**: 200 rows, seeds 880100 to 880299, used nowhere else in the repository, 200 different results. The alarm: `a_tail_family_fits`, LS-09, seed 880100, all three models rejected by chance; the verdict has the same check. That fits the 0.4 % that T8b finds. Limits: minor 4 and MA-7. My own runs in the nature of RX-1 without unlisted conditions: 0 of 7 programmes with a failing check (upper limit 35 %, an indication only).

**4. M3.** **"Met" is right.** The rule that collisions and serious harm decide was committed at 02:52:42 (8d43693). The first results (357f48c, 02:59:02) do not contain LS-04, so the rule came before the deciding cell. The file is unchanged since. SPEC does not name the quantity, and the card states the reading. The card is even stricter than needed: SPEC replaces a capped cell by the noisier world, and there P(HB) passes.

**5. Sources.** Sample of 12, drawn with seed 20261224: bengal2026, iso21448, werling2025, stvg1f, koopman_widen2024, nist_acts, kroger2025, eu_ai_act, aghazadeh2026, glasmacher2024, ratiu2024, shalev2017. **First author and year right in 12 of 12, title right in 10.** `nist_acts`: the page is headed "Combinatorial Methods for Trust and Assurance". `eu_ai_act`: the page is "Annex I Explained: AI in Regulated Products Under the EU AI Act". Small: "Aghazadeh-Chakherlou" is written without a hyphen on arXiv. Also looked at `natm`, one of the four replaced addresses: the page shows the right document. Most pages were read as stored copies.

**6. Three objectives at random** (same seed). CL-6.1b (risk with scenarios, measurable thresholds): **real**, thresholds for HB-1 to HB-5, ratings with reasons, sources. CL-9.1d (how evidence is produced): **real**, strategy, sequence, hashed plan. CL-13.1b (process carried out in operation): **only a file** (MA-3).

**7. Head text.** No (MA-1).

## Computing
About 7 CPU minutes in total at `nice -n 10`. One batch took 191 CPU seconds, 11 more than the limit of 3 minutes. Files: `scratch/rev_T8c/` (`run1.py`, `D10.jsonl`, `nature.jsonl`). Nothing in the repository was changed.
