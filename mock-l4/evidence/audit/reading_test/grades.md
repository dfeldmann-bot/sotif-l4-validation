# Grades

| Question | Reader 1 | Reader 2 | Reader 3 |
|---|---|---|---|
| 1 | right | right | right |
| 2 | right | right | right |
| 3 | **wrong** | right | **wrong** |
| 4 | right | right | right |
| 5 | right | right | **wrong** |
| 6 | right | right | right |
| 7 | right | right | right |
| 8 | right | right | right |
| 9 | right | right | right |
| 10 | right | right | right |
| 11 (key case) | right | right | right |
| 12 | right | right | right |
| **Sum of 12** | **11** | **12** | **10** |

**Median: 11.**

## Wrong marks

- **Reader 1, question 3.** Gives AS-02 as a second thing that kept R1.2 from a yes, with a bound of 1.03 A against 0.9 A allowed. REPRODUCE.md C says the thin combinations alone made the outcome conditional. The 1.03 A is a sensitivity value for blind detection; the verdict used 0.81 A. The answer quotes "alone" for the first cause and then adds a second.
- **Reader 3, question 3.** Same error, and stronger: AS-02 is named first among "two findings" that held R1.2 back, followed by "that alone made the outcome conditional" for the second.
- **Reader 3, question 5.** Does not say that the known risk is bounded from simulation, which the key requires. It also says that each region of the parameter space gets its own bounds. SPEC.md section 4 bounds rate and harm per logical scenario; a triggering condition is a region inside one and gets no bound of its own.

## Key case

**Question 11.** The key also requires "a real system gets steps, not numbers". The question asks what comes out identical when the work is repeated; question 12 asks about the real system. Graded without that item. REPRODUCE.md does list the real system as the third kind of repetition, so the key can be defended. With the item required, all three would be wrong on question 11: sums 10, 11, 9, median 10.

## Marked right, with a flaw

- Question 2, reader 1: "conditional is below its true risk" is garbled. The required content is there.
- Question 7, reader 2: says the documents report the prior's belief as false for all three releases. The card shows this for R1.1 only.
- Question 10, reader 1: "events outside the town's exclusions" garbles "events that the town excludes".
- Question 11, reader 2: says another processor type changes the bytes. The documents say it was not tested.

## Weaknesses of the documents

- **Question 3 (clear weakness).** Two of three readers took AS-02 for a cause of "conditional". The R1.2 verdict paragraph in SCORECARD.md and the note in README_mock-l4.md name AS-02 and its 1.03 next to the verdict, and do not name the thin-combination rule there. README_root.md mentions "one of its rules" without naming it in the passage on the result. The actual cause has to be found in REPRODUCE.md or the pages. Fix: state at each verdict summary that the thin-combination rule alone made R1.2 conditional, and that AS-02 is a caveat that did not decide it.
- **Question 5 (weak signal).** One reader only. No change indicated on this evidence.
- **Questions 1, 2, 4, 6 to 10, 12:** no weakness shown by the marks. Question 11 shows none under the question as asked.

By the key as written: 10, 11, 9
