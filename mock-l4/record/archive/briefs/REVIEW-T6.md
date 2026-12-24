Historical record. Later corrections: see journal and ledger.

# Review brief: independent assessment of the work products (task T6)

Role: independent safety assessor for the fictional L4 system RX-1. You have not written any of the material. Material (read only): `<work>/wt/T6/mock-l4/workproducts/*.yaml` and `rx1/trace.py`. Binding: `<work>/repo/mock-l4/SPEC.md`. Standard: ISO 21448:2022, PDF [shortened] (printed page = PDF page - 8). Read Clauses 5 to 13 and Annex C.1 with pdftotext before you judge clause claims; quote no ISO text in your report, only clause numbers and your own words.

For each WP-01 to WP-15 (list in `cl12_argument.yaml`, review_records) judge completeness, correctness, consistency (12.1 a). In particular:
1. Hazards: does any hazardous behaviour contain a situation? Is a hazardous event missing that is possible in Musterstadt as described in cl05? Are STPA and HAZOP results used, not only listed?
2. Scenarios: is the encounter rule free of gaps and overlaps (enumerate it with a script)? Do the definitions of episode (e_k) really not depend on how RX-1 behaves? Are ranges physically sensible for the kernels in SPEC 5 (clip limits that hide risk are the worst case)?
3. Triggers: is each region inside its scenario and does it describe a condition and not an outcome? Is a well-known triggering condition for these scenarios missing that is neither listed nor named as a limit? (Do not list the SPEC's hidden conditions H1-H3 as missing: the team must not know them. If a work product already gives them away, that IS a finding.)
4. Measures: are side effects complete and do they lead somewhere?
5. Strategy: is anything in the plan statistically wrong or circular (rates, number of bounds, error spending, power requirement; recompute the derived numbers)? Is something decided after seeing data?
6. Tests: does each test have an observable pass criterion? Which requirement has no real test?
7. Argument: does any claim say more than its evidence can show? Is a defeater marked "accepted limit" that should block a release?
8. Operation: would the field process catch what the argument relies on, in time?
9. Public repository: any employer, client or private name; any sentence that looks copied from ISO 21448 (compare suspicious sentences with the PDF text by script: longest common word sequence of 8 or more words)?

Report to `<work>/sotif-work/review/T6-review.md`: findings table (Critical = the argument would accept something unsafe or is wrong; Major; Minor) with file, id, what is wrong, proposed change; then one line per WP: result `accepted`, `accepted with changes` (which findings) or `not accepted`. No praise. Do not edit the material. No subagents. Return only: counts by severity, one line per Critical/Major, and the WPs that are not accepted.
