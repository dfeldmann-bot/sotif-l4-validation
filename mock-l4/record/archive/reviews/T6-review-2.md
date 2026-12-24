Historical record. Later corrections: see journal and ledger.

# T6: second look at the work products of RX-1

2026-12-22 · independent safety assessor (AI agent, not a human) · files as in commit `89b8d3d`, SPEC 2.5, rulings R-01 to R-08

**Result:** Critical: 10 of 11 closed, 1 open in part. Major: 29 of 32 closed, 3 open in part. New: 1 Critical, 5 Major, 5 Minor. Not accepted: 4 of 15 work products. **OPEN-01 stays open for the risk outcome.**

Numbers marked (T) come from the team's draft twin (branch T3a) and will change. I opened no nature file.

## 1. First findings

| Finding | State | Checked in the files |
|---|---|---|
| CR-01 to CR-03, CR-07 to CR-11 | closed | All corrected in cl05 to cl13; encounter rule: 1,500 combinations, one row each |
| CR-04 | closed by ruling (R-07) | The cap holds down to about 15 % of the detection distance in LS-01, not at 10 % (T); see N-07 |
| CR-05 | **open in part** | Seeds and claim are frozen and worded; the power is not valid per scenario: N-01 |
| CR-06 | closed by ruling (R-07) | No credit for MOD-03; the part on MOD-01 and MOD-02 continues in N-03 |
| MA-01 | **open in part** | cl05 line 107: state of the next stop place "known at every moment"; FI-13 and EL-11 say the opposite |
| MA-09 | **open in part** | Deceleration down to 1.0 m/s² only in LS-09. LS-01 to LS-04, LS-07 and LS-10 still end at 2.0, although late ODD exits now stay in every scenario |
| MA-15 | **open in part** | The group rule is blind for children: N-04 |
| MA-03, MA-08, MA-19, MA-25, MA-26, MA-32 | closed by ruling or SPEC | R-07, R-04, SPEC 4, 5 and 9; DF-16, DF-17, DF-20 |
| All other Major | closed | `trace.py` now finds open defeaters, empty evidence, wrong regions and wrong shares (tested) |

## 2. New errors

| ID | File | What is wrong | Change |
|---|---|---|---|
| **N-01 Critical** | cl09 seeds, power, VT-17; C-1.6 | One pooled power. Seeds are spread like the encounters: of 1,000 per kind 493 go to LS-09, 37 to LS-03, about 1 to LS-05 and LS-06 together, none or one to LS-07, LS-08, LS-10. If the test found nothing in LS-02 and LS-03 and 95 % elsewhere, the share would be 0.82 and pass the required 0.81. The deciding criterion, two-wheeler fatal, rests on a power hardly measured for cyclists. | Equal numbers per scenario and kind; lowest bound within each harm group, error share split. 200 per cell are enough (share needed: 0.87). For HB-event scenarios a fitting kind, or name them in C-1 (d). |
| N-02 Major | cl09 sequence, seeds; cl12 critical_checks | Seeds are in the log when the parameters are estimated. Own test with the share of LS-01: all three tail families are rejected (without seeds none), so the step fails and no verdict is possible. Errs on the safe side. **My proposal in CR-05 offered this order;** the frozen twin makes it unnecessary. | Seeds only for test and review; remove them before anything is estimated. |
| N-03 Major | cl10 TEST-203; cl09; DF-05, DF-14 | The bound on the recognition rate was dropped: now "the measured share" replaces p_cap, and TEST-203 is not executed in the mock. LS-02 in R1.1: 0.10 A with design targets, 0.23 A at the pass limits of TEST-203 (T). C-1 does not name the independence of D (DF-05) nor DF-14, against the header of the file. | Lower bound, inside the error budget, estimated from the drive; or name it as assumption of the verdict. Add both to C-1. |
| N-04 Major | cl06_scenarios age; cl07 named_groups | Children get the harm of an 18-year-old, the lowest value of the curve. LS-01, R1.0: 2.1 times the average, below the limit of 3; with the value for 45 years 5.7 times (T). | For the factor `child` at least the value of the average adult. |
| N-05 Major | cl09 equivalence, error_spending; C-1.5 | The bad end of a 90 % interval goes into q: 5 % error per quantity, not counted in the 1 % of attempt 1. "All hold together" is wrong again. Effect on q probably small. | 90 % interval for pass or fail only; for q the bound at the share of the parameter region. |
| N-06 Major | cl12 outcomes, readiness, DF-09, DF-12, DF-20; cl09 gate | R-08 is missing: one outcome only. Three defeaters are "decided by evidence" that the mock does not produce. Read literally, neither drive nor risk outcome is possible. | Two outcomes as in SPEC 4; list what counts for each. Mark the three as not decided in the mock. |

Minor: **N-07** "partly working" (C-1.6, SPI-13) needs a number, at least 15 %. **N-08** the regions of TC-07 and TC-22 as defined hold 68 % and 75 % of the failures, not 97 % and 98 %. **N-09** the factor of 5 in C-1.4 is in no pass criterion. **N-10** HB-7 counts from the first second, but rate and vehicles per standstill of LS-10 are unchanged. **N-11** a real drive cannot observe recognition distance and reaction of the driver in LS-10; DF-17 should say so.

## 3. Result per work product

WP-06, WP-09, WP-10 and WP-11 are judged as definitions only.

| Result | Work products |
|---|---|
| accepted | WP-02, WP-04, WP-14, WP-15 |
| accepted with changes | WP-01 (MA-01) · WP-03 (MA-09, N-04, N-10) · WP-05 (N-08) · WP-06 (N-04) · WP-07 (N-03) · WP-09 (N-03, N-09) · WP-13 (N-07) |
| **not accepted** | WP-08 (N-01, N-02, N-03, N-05, N-06) · WP-10 (N-01, N-02) · WP-11 (N-01, N-05) · WP-12 (N-01 through C-1.6, N-03, N-05, N-06) |

## 4. OPEN-01, risk outcome only

**It stays open.** Its condition, that the second look accepts every work product, is not met. Until then no risk outcome `accept` may be given.

It can be closed for the risk outcome when N-01 to N-06, MA-01 and MA-09 are corrected before the plan is frozen, and an assessor who did not write the corrections has checked these eight points in the files. No third full review is needed. Results need their own check once they exist.

The release recommendation stays `conditional`: no human assessor has reviewed the material. Author and assessor are the same kind of AI model, and N-02 shows that my proposals can bring in errors too.
