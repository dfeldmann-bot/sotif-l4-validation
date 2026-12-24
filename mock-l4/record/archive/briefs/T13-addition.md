Historical record. Later corrections: see journal and ledger.

# T13: message of the overseer during the task (2026-12-23, 19:06)
New sources since you started, please include them:
- REPRODUCE.md (guide to exact repetition and requirements for a real project; written by someone else, still being checked). Do not copy it. Link to `mock-l4/REPRODUCE.md` where an entry says what a real project needs.
- The fresh-copy test found that four tests fail after the official run, because the run fills `rx1/params/findings.yaml` and the tests expected an empty list. The commit guard had not been used for that merge.
- The build stopped several times at usage limits; waiting agents were a large part of it.
