Historical record. Later corrections: see journal and ledger.

# Independent review of T8b (metrics M5a, M6, M13)

CONFIDENTIAL like the report itself: contains the true risk of RX-1.
Reviewed: branch mock-l4 at 525a202 (oc.json, SCORECARD.md and site/index.html are unchanged at f4d2559), report T8b.md, raw replicates of 23 to 24 December. Paths are relative to `mock-l4/`; `T8b.md` is `../reports/T8b.md`; `J-nnn` are entries of `record/journal.yaml`.
My scripts: `scratch/rev_T8b/*.py` (working on a copy of the code and of the replicates; about 11 CPU minutes; the repository was not changed).

## Verdict

**The core is true.** I found no way inside the claim in which this process accepts an unsafe system, and I tried. R1.2 was never accepted (0 of 60 programmes by the process itself, and the official run).
**The wording is not fair in two places.** "At most 0.06 % at 95 %" is the precision of a computer model, not a limit that the evidence supports for the process. "Never said yes to the safe release" is right for R1.2 only: the same process accepted 55 of 60 (pedestrian risk at 0.30 of the limit), 52 of 80 (at 0.42) and 17 of 24 programmes (random worlds at up to 0.3) of other safe systems.

Findings: **2 critical, 8 major, 8 minor.** None changes met or missed for M5a and M6. M13 is met or missed depending on the reading of SPEC.

Supported headline, one sentence:
> In worlds built like RX-1 the process accepted no unsafe system (none in 80 independent sets of drives per criterion, so at most 3.7 % at 95 %, and never close: the lowest total bound was 1.21 times the criterion where 0.9 is allowed), but it did not accept its one safe release, R1.2, either (0 of 60 programmes, at most 4.9 %), although it accepted most other systems of similar risk.

---

## Critical

### C1. The question printed for M13 is false: one of the three tail models IS right
- Where: `rx1/audit/scorecard.py:64`, `SCORECARD.md:22`, `site/index.html` (scorecard, M13): "Does the worst of three tail models cover the true probability **although none of them is right**?", answer "met".
- Evidence: `rx1/audit/world/nature.yaml:25, 62, 64, 74, 76` sets `line: {family: t, nu: 8}`; LS-05 to LS-08 have no `line`, so they are normal. The process fits normal, Student-t and GPD, and also fits the speed effect `beta`. The random worlds draw from the same three families, the GPD with the same 5 % threshold as the process (`truth.py`, `worlds`; `strategy.py`, `gpd_quantile`).
- So the result says that a set of three models that contains the true one covers the truth. The only cells in which no model is right are T8b's worlds "beyond", and there coverage is 100, 100, 87 and 20 % (three drives each).
- Correction: "Does the largest of three tail models, one of which is the true one, cover the true probability?" and add: "Outside these families: 20 to 100 % (3 drives per world)".

### C2. A point of the published operating characteristic is wrong: accept 0 % where the process accepts about 84 %
- Where: `evidence/audit/oc.json › operating_characteristic › by_criterion › AC-ped-serious › 0.2 › accept` = 0 of 5,000, `upper_95` 0.0006, `inside_the_domain_of_M6: true`. Cause: `rx1/audit/oc.py:956`, `node = low if min(f.values()) < 1 else pool`.
- What is wrong: as soon as one group is scaled below 1, **all** units use the replicates made at 0.44 times the exposure. Here pedestrians are scaled by 0.876 and LS-04 (left turn) not at all, but LS-04 gets replicates with 0.44 times its encounters. All 24 of them break TEST-101 (thin share 0.12 to 0.19); at the real exposure 4 % do.
- Evidence: with the right replicates the accelerated share is **0.84**. Three programmes by the process itself at this point (seeds 9400000 to 9400002): **accept, accept, accept**.
- Also affected: the TEST-101 part and the 4 % "failed test" rejections at AC-ped-serious 0.1, AC-ped-fatal 0.1 (the 0 % itself is right there, VT-18 alone blocks) and AC-occ-serious 0.1 (0 % stored; 1 of my 3 replicates at that exposure breaks the rule, so the value is well above 0). M5a and the 0.3 points use the other node and are not affected.
- I call it critical because a stored result in the evidence is false. No page quotes this number today.
- Correction: choose the node per unit (factor below about 0.7: low; else clean), recompute these points; or delete the points below 0.3.

---

## Major

### M1. "0.06 %" is pseudo-replication
- Where: `T8b.md:12`; `SCORECARD.md:13`; `site/index.html` (section 12 and scorecard, "0.000624"); `J-220`; `oc.json › M5a › value`; `oc.py:974`.
- 5,000 draws are made from 80 (staged units) or 240 replicates. More draws make the simulation of the model precise. They add no information about the process and none about errors of the model. For M6 the study knows this and uses the 5 % quantile over resampled replicates (`oc.py:683-701`); for M5a it does not.
- The best proof is C2: the same file states "0 of 5,000, at most 0.06 %" for a system that the process accepted 3 of 3 times.
- What the independent evidence supports (no false release anywhere):

| Evidence | n | 95 % upper limit |
|---|---|---|
| Known risk at 1.0 A, sets of drives that share nothing, no smoothing, for each of the six criteria | 0 of 80 | **3.7 %** |
| RX-1 with H1 to H3, real crossing drives (619 to 709 finds each, 657 expected) | 0 of 24 | 11.7 % |
| Random worlds | 0 of 24 worlds | 11.7 % of worlds |
| Unsafe programmes by the process itself | 0 of 23 | 12.2 % |
| Interim: real drives with one condition of any size that breaks a criterion (`blind.jsonl`, job still running) | 0 of 49 (13 conditions) | about 21 % per ratio |

- The strong argument is the distance, not the count. At a true ratio of 1.0 the logarithm of the upper total lies 6.6 (two-wheeler, fatal) to 13 (pedestrian, serious) standard deviations above the limit of 0.9 A, and the point estimate rejects on its own in at least 99.9 %.
- "Met" stands: 3.7 % is below 5 %.
- Correction: "0 accepted. 80 independent sets per criterion: at most 3.7 % at 95 %. The smallest of 5,000 modelled totals is 1.21 A, 0.9 A is allowed." Drop 0.06 %, or call it "simulation error of the accelerated model".

### M2. The 244 full programmes say almost nothing about M5a
- Where: `T8b.md:22`; `SCORECARD.md:13` ("checked against ≥ 200 full programmes").
- Only 20 of the 244 (plus the 3 of R1.1) are unsafe systems, all through pedestrian risk. None is unsafe for occupants or two-wheelers. Alone they give at most 12.2 %, which would not meet the 5 %. The other 224 check the model in safe systems, so they speak for M6.
- All 247 run in mode `replicate` (harm counts drawn, not simulated; `oc.py`, `full`). R-03 no. 4 asks for at least three programmes with real runs per release; the report shows one each for R1.1 and R1.2 (the official run).
- Correction: add one sentence with 20 + 3, and "mode replicate"; list the condition of R-03 as open.

### M3. "Driving more does not help this rule, it can hurt" is an artefact of the mock's log
- Where: `T8b.md:46`; `J-223` ("Would a longer drive have brought the yes? No."); `oc.json › M6 › diagnosis_of_R1.2`.
- Hurt: the log keeps 2,000 extremes whatever the hours are (`nature.py:18`, `credibility.py:29`), and the surprise level stays at that of 800,000 h (`strategy.py:235`). I repeated three of the six drives of 8,000,000 h, same seeds, with 20,000 extremes. Nothing else was changed:

| LS-01 and LS-02, 10 times the hours | log of 2,000 (study) | log of 20,000 (mine) |
|---|---|---|
| best p-value of the tail fit | 1e-17 or less in LS-02 of every drive: rejected | 0.17 to 0.95: fits, 3 of 3 |
| list reaches the level | no, 6 of 6 | yes, 3 of 3 |
| share of short-distance seeds found | 0.32 to 0.50 | 1.00 before review (looked at in one drive) |
| parameter factor LS-01 | 7 to 10 | 1.35 |

- Help: every number improves with hours. Share of q in thin combinations 34, 27, 15 %. Expected from the truth: 11 % at 10 times, 9 % at 15 times, 6 % at 20 times. At 3 times the hours nothing hurts: the median bound for fatal pedestrian harm falls from 0.85 to 0.64 A, and without TEST-101 99.6 % would pass instead of 69 %.
- Correction: "Up to 10 times the hours the rule still blocks R1.2; it would open at roughly 15 to 20 times. In this mock 10 times the hours even leads to reject, only because the log keeps 2,000 rows however long the drive is." The lesson "store listed conditions apart" is right and confirmed.

### M4. M13 depends on the reading, and SPEC is not neutral
- Where: `T8b.md:54` ("SPEC does not say which of the two is meant"); `SCORECARD.md:22`; `J-226`.
- `SPEC.md:98` names two separate factors: "× parameter-uncertainty factor … and × **tail-family envelope factor**". M13 asks for "an **envelope** over ≥ 3 tail families". The plain reading is the envelope alone: 67.8 %, **missed**. In its favour T8b can say that `strategy.py` freezes the bound as "largest q times its own parameter factor" and that the reading was fixed and written down before the first run.
- The reading used cannot fail for lack of an envelope. In the replicates of RX-1 (R1.1, no unlisted conditions) one family with its own factor is enough: Student-t alone 99.8 %, GPD alone 99.7 %, even normal alone 98.7 % (97.6 % in the scenarios whose true tail is Student-t).
- A second condition of M13 is not met and not mentioned: "tail families **that the data cannot reject**". In LS-03, LS-04 and LS-09 normal is rejected in every replicate, in LS-10 in 97 %, and in LS-01 and LS-02 of R1.2 always. Three families survive in LS-05 to LS-08 only.
- How to report the 68 %: as a second result with the same rank, not in brackets. "Largest of three families × parameter factor: 99.9 %, met. Largest of three families alone: 67.8 %, missed (15 of 60 cells reach 90 %; official run 28 of 40). The parameter factor carries the coverage; the choice of families adds nearly nothing in these worlds."

### M5. "True q covered in 99.9 % of 60 cells" omits "without the unlisted conditions" and counts cells twice
- Where: `SCORECARD.md:22`; `site/index.html` (section 9 and scorecard). T8b.md:54 says "of the listed conditions"; the public pages do not.
- Against the full true q the envelope covers LS-01 in **0 of 24** replicates of R1.1 (median 0.55 to 0.62 of the truth) and 0 of 12 of R1.0; LS-02 of R1.0 in 67 to 83 %. That is by design (U_s carries the unlisted part), but the reader must be told.
- 16 of the 20 cells of R1.2 are the same replicates as those of R1.1, so 44 cells are distinct, and serious and fatal are near copies (22 distinct scenario × release).
- Correction: "true q of the listed conditions, 44 distinct cells". The value stays 99.9 %.

### M6. "Safe systems are never rejected for their risk" is false as written
- Where: `T8b.md:36`; `J-221` ("A safe system is never rejected for its risk").
- `oc.json › operating_characteristic`, ratio 0.9, that is a true risk below every limit: rejected for `risk` in 72 % (pedestrian, serious), 75 % (occupant, fatal) and 86 % (two-wheeler, fatal). T8b.md:19 says so itself. True is: never at 0.5 or below in the modelled points.
- Correction: "Systems at up to half of the criterion were never rejected for their risk; at 0.9 of it 72 to 86 % are."

### M7. "M6 is missed for exactly this reason" (TEST-101) is false
- Where: `LEDGER.md:51`.
- Without TEST-101 R1.2 would reach 69 %, still below 80 % (`diagnosis_of_R1.2 › 800,000 h › accept_if_thin_combinations_did_not_count`; J-221 says it). The random worlds miss as well (0.54), mostly through VT-18.
- Correction: "TEST-101 alone blocks every programme of R1.2. M6 would be missed without it too, through the bounds of fatal harm and, in other worlds, VT-18."

### M8. "RX-1 without H1 and H2 meets the metric" holds at exactly one group at 0.3 only
- Where: `J-222` ("RX-1 without its two frequent hidden conditions meets the metric"); the table row `T8b.md:13` gives the three limits and leaves out the points that fail.
- M6 is defined for risk **≤** 0.3. Inside that domain: pedestrian-serious at 0.1: accept 0 (this one is real, VT-18). All three groups at 0.3: lower limit **0.756** (`oc.json › M6 › beside`, not in the report; one criterion is at 0.31).
- Correction: "at one group scaled to 0.3 the lower limits are 0.90, 0.87 and 0.81; with all three groups at 0.3 it is 0.76, and with encounters 2.3 times rarer nothing is accepted".

---

## Minor

1. **Impossible systems counted.** `oc.py:862-879` (`_excess`): 15, 19, 32 and 42 of the 240 conditions (ratio 1, 1.2, 2, 5) would have to occur in more than 100 % of the encounters. They count in the 4,800 programmes. `blindzone.world_with` leaves such cases out. No effect: every condition has at least 79 expected finds. The group is arithmetic (exp(-79)) and should be called that.
2. **"At least 79 expected finds"** (`T8b.md:18`, J-220) is the smallest of 240 random draws, not the minimum of the claim. At the lower edge (15 % left, night, LS-01) it is 53, see question 2.
3. **AS-02 already fails inside the claimed size.** At 15 % left, night, LS-01, the true mean harm is 1.44 times the cap. The site's "a cap on harm that is argued only down to 15 %" is right about the argument, but the cap does not hold there. No effect on M5a.
4. **"Hidden conditions included"** is thin for the random worlds: only in 3 of 24 (6, 10, 16) do hidden conditions carry more than half of the scaled criterion; in 20 it is known pedestrian risk with next to no hidden part.
5. **Caveat too narrow.** `T8b.md:32` calls only the random worlds "not independent evidence" after the two terms were added. The same holds for all 244 programmes, because all had been seen.
6. **M5b beside M5a.** SPEC:29 asks for it wherever M5a is quoted. Section 12 of `site/index.html` (`rx1/report/chain.py:617`) quotes M5a without M5b.
7. `T8b.md:49`: "ratio 0.1 … because VT-18 **and TEST-101**": for pedestrians VT-18 only, TEST-101 is the artefact of C2. Two-wheelers at 0.1 are accepted in 95 %. J-225 ("two rules") has the same fault.
8. `T8b.md:36`: "surprise list full never occurred in the worlds of the family" was looked at only in random worlds whose hidden conditions had been removed (`oc.py`, `stages`, `random_world(k, False)`).

---

## Answers to the six questions

**1. Accelerated programmes.** Legitimate as a method: SPEC asks for it, the units have separate random streams, and the heavy test shows bit-identical unit results. Independence between units is clean. The limit of 0.06 % is not honest (M1). On their own: 80 independent sets 3.7 %, 23 unsafe full programmes 12.2 %.

**2. True risk and the weakest place.** The scaled risk is right for all M5a groups. The wrong truth of LS-03 in some random worlds does not matter: only world 10 is scaled by a two-wheeler criterion. The study did not test the hidden case at its weakest point. I did, by `oc.condition` (condition alone carries the excess to 1.0 A; at three expected finds the chance to miss all would be 5 %):

| Constructed condition in R1.1 | Harm / cap | Expected finds |
|---|---|---|
| LS-01 at night, 15 % of the distance left (edge of the claim) | 1.44 | 53 |
| the same and friction halved | 2.2 | 34 |
| 20 % left and much older pedestrians | 3.2 | 23.5 |
| LS-04 on wet road, 15 % left and friction halved | 0.97 | 93 |
| second kind of the claim, longer braking distance (friction × 0.2 to 0.3, latency × 2 to 4), LS-01, 02, 03, 04, 09; true power 0.59 to 0.95 | up to 0.43 | 160 or more |

- Several small conditions together: finds add up as the risk does, so the total has the same floor. Clean.
- Harm exactly at the cap: 74 to 115 finds. Clean.
- Mixtures of known and hidden risk: chance of accept × chance of no find is below 1e-4 for every split I tried. Clean.
- Clustering: a missed condition needs its encounters packed so that practically all fall into one or two of the 100,000 drives (Gamma shape about 1e-5 per drive; the family has 5 or more, bursts 0.3). Clean inside the claim; a condition that is absent during the whole drive, for example a season, is outside it.
- A listed condition as the cause (R1.2 scaled to 1.0 A, not in the study): 0 of 5,000 modelled, smallest total 1.78 A. Clean.
- Outside the claim, for the record: a Pareto tail from the 1 % quantile (xi 0.4). The numbers alone would accept a system at 1.0 A in 63 % (pedestrian) to 99.5 % (occupant) of the programmes; only the goodness-of-fit test stops it, with p below 1e-30. A break at 0.1 % is caught as well (p below 1e-14 in every scenario, two drives); a break at 0.01 % raises the true q by at most 13 %. So the protection there is the fit test, not the envelope.
- What M5a does assume: every road user is in the log and every surprise is really reviewed. The project's own M7 did not detect skipped or wrongly closed reviews (D12, S02), and there reject became accept in 2 of 3 seeds. This belongs beside the headline.

**3. The two added terms.** No sign of tuning. The slopes come from unit replicates at three exposures, not from the full programmes; the VT-18 count is an exact rule of the process; neither has a free constant. M5a: still 0 without the slopes, smallest total 1.25 instead of 1.21 A. M6 without both terms: lower limits of the random worlds 0.79 / 0.75 / 0.72 instead of 0.74 / 0.54 / 0.54. So the terms made the result worse, and M6 is missed either way. The one open deviation (two-wheeler, fatal, model 8 % too high at 1.0 A) goes in the unsafe direction for M5a and is far too small to matter.

**4. Causes of the miss.** TEST-101: proven; in the official run all of the thin 33 % of q lies in combinations with a found condition. VT-18: proven; child in LS-07 has about 128 expected encounters, street canyon in LS-08 about 160, where 100 are needed. Bounds of fatal harm: proven; seven of ten scenarios have 6 to 35 counts, and ten times the runs repair it. "Driving more can hurt": not shown (M3).

**5. M13.** Not consistent with the plain wording of SPEC:98; see M4 for how to report the 68 %.

**6. Sentences.** Too much is claimed in: M13 question (C1), "0.000624" (M1), "true q covered" (M5), LEDGER:51 (M7), J-220 to J-223 and J-225 (M1, M6, M8, M3, minor 7). Clean: "No unsafe release was accepted" at the top of the site (it speaks of the two official rejections), the M6 row of the scorecard, "safe, but not accepted", and the statement that worlds like this one are meant.
