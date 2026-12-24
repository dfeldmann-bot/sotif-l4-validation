# Change log

- 2026-10-26: LaTeX report with pinpoint citations; docs 05–07 (unintended-braking report, ACC and robotaxi outlook, L4 scenario database, ODD-tag granularity, completeness, OpenLABEL vs ISO 34504).
- 2026-10-27: Docs updated to the verified state. ISO citations checked against ISO 21448:2022(E); equation audit found one error in the allocation rule (see `report/VERIFICATION.md`). Added `docs/08-risk-budget-split.md`.
- 2026-11-02: The budget split must not depend on test cost or effort (revision note in doc 08).
- 2026-12-22: Corrections COR-1 to COR-5 (`knowledge/corrections.yaml`, `report/VERIFICATION.md`).
- 2026-12-23: RX-1, a fictional Level 4 robotaxi with a known true risk, worked through ISO 21448 Clauses 5 to 13 (`mock-l4/`). Official run: R1.0 and R1.1 rejected, R1.2 conditional. 55 of 67 alternative routes compared with the truth.
- 2026-12-24: RX-1 scored: not closed, three of four conditions fail, 9 metrics met and 5 missed (`mock-l4/SCORECARD.md`). Learning record with 282 entries, guide to repeat the work; a fresh copy gives all 18,462 values identically.
- 2026-12-24: Doc 11 recomputed for an illustrative scale; dated notes on effort splits, importance-sampling bounds and the novelty-cap credit in the documents; statements of the standard paraphrased in the LaTeX report, PDF rebuilt; course pages link docs 08 to 14 and RX-1.
- 2026-12-24: All texts compared with ISO 21448 and the main papers; sentences close to an original rewritten; `THIRD-PARTY.md` added.
