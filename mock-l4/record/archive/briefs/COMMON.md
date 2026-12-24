Historical record. Later corrections: see journal and ledger.

# Rules for every implementer
- Read `mock-l4/SPEC.md` (binding), `mock-l4/PLAN.md` (workflow, interfaces) and `mock-l4/rx1/contracts.py` first.
- Work only in your worktree. Edit only the files your task owns (PLAN "File ownership"). Never edit contracts, SPEC, PLAN, LEDGER, conftest, other tasks' files. No other agents.
- Write tests first where possible. Do not weaken a test to make it pass. If the spec, a contract or a test is wrong, unclear in a way that matters, or impossible: STOP and report BLOCKED with the evidence. That is a good result.
- Any command longer than 60 s: prefix with `mock-l4/tools/heavy.sh`. Two cores only. Tests that need > 30 s get `@pytest.mark.heavy`.
- Every random function takes `seed`. SI units. Short docstrings: what, units, source or derivation. No clever abstractions, no dead code, no TODOs.
- Public repository: no names of employers, clients or private persons; no text copied from ISO standards.
- Python is run as `python3 -m pytest tests/<file>` from `mock-l4/`.
- Commit in your branch in small steps. Every commit message ends with:

      Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>
      Claude-Session: [shortened]

- Write your report to the path in the brief (what was built, test output, decisions, anything suspicious in the spec, open points). Final message: status DONE / DONE_WITH_CONCERNS / BLOCKED, commits, one line of test results, concerns. At most 200 words.
