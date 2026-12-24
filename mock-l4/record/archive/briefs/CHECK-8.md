Historical record. Later corrections: see journal and ledger.

# Check of eight corrections (closes or keeps OPEN-01 for the risk outcome)

You wrote neither the work products nor the corrections. Read only: `<work>/sotif-work/review/T6-review-2.md` (findings N-01 to N-06, MA-01, MA-09), rulings R-07 to R-09 in `<work>/repo/mock-l4/LEDGER.md`, and the places in `<work>/repo/mock-l4/workproducts/*.yaml` that the findings name.
For each of the eight points: corrected yes / no, checked in the file (file, key), plus one sentence of evidence. Recompute with a small script: the required share of seeds per harm group (200 seeds per scenario and kind; level per attempt and split as written in cl09), and that N-01 cannot pass if one scenario has no power. Also: does any other place still state the old rule (grep for pooled power, seeds before estimation, 1,000 per kind, one outcome)?
Then enter the result in `cl12_argument.yaml` at the prepared place of OPEN-01, in this worktree only: `<work>/wt/C8` (branch `task/C8`), with your role as "independent AI agent, not a human assessor", date 2026-12-22. Set the state to closed for the risk outcome ONLY if all eight are corrected; otherwise leave it open and list what is missing. Run `python3 -m pytest -q tests/test_trace.py` in `mock-l4`, commit with the two attribution lines from `<work>/sotif-work/briefs/COMMON.md`.
Return: eight lines yes / no, anything else you found, state of OPEN-01. No subagents, be brief.
