Historical record. Later corrections: see journal and ledger.

# T8b: Does the process give true verdicts? (metrics M5, M6, M8, M13, M14)

Read `COMMON.md`, SPEC §2 (metrics M1–M14, thresholds: they are fixed), §3 rule 7 and 10, §4, §5, LEDGER, `rx1/process/run.py` and what it calls, `rx1/audit/truth.py`, `rx1/audit/nature_params.py`.
Worktree `<work>/wt/T8b`, branch `task/T8b`; you own `rx1/audit/{oc,blindzone,field}.py`, `tests/test_oc.py`, `evidence/audit/{oc,blindzone,field}.json`. Report `<work>/sotif-work/reports/T8b.md`.

- **oc.py** (M5, M6): operating characteristic of the risk outcome. Replicate programmes (`mode="replicate"`), true risk of one criterion scaled to r x A by `truth.scale_to`, for r in {0.1, 0.2, 0.3, 0.5, 0.9, 1.0, 1.1, 1.5, 3}; >= 200 programmes at the points that decide M5 and M6, fewer elsewhere; also on >= 20 random worlds (`truth.worlds`). Report share of accept / conditional / reject with Clopper-Pearson limits. If a programme takes too long for that, build the accelerated version (response surface of ln q with common random numbers per scenario and family, everything else exact) and validate it against >= 200 full replicate programmes; report the largest difference. Time budget 2.5 h on 2 cores in total, resumable, through tools/heavy.sh.
- **blindzone.py** (M8): >= 200 worlds with random hidden conditions (rate over four decades): share released although a hidden condition breaks A, against the prediction exp(-rate*pi*T) with the measured power; harm per encounter with a hidden condition against the cap h_bar: how often is the cap wrong, what does that do to the verdict?
- **field.py** (M14, Clause 13): the released RX-1 in operation: when do the indicators see (a) the undetected H3, (b) a step in the rate of HB-1, (c) a new hidden condition; expected harm until then; false alarms per year at the null.
- M13 as defined in the SPEC.
Never change a threshold, never tune the process. If a metric is missed, say so and find the reason (one diagnosis run each). Tests fast with small numbers.
Final message: status, commits, each metric: value, threshold, met or missed; reasons for misses; concerns; <= 250 words. No subagents.

Update 2026-12-23: SPEC 2.6, rulings R-01 to R-13. The official run (seed 1, mode full) is computing in another worktree and holds the heavy lock for one to two hours: work without the lock at `nice -n 5`, single-threaded, until it is done (`<work>/sotif-work/official_run.log`); do not run anything of more than 5 minutes before that.
Facts from the reviews: a replicate takes about 22 to 26 s after the first one on a free machine, so 200 full replicates per point are not affordable at every r. Build the accelerated version first and validate it. The reviewer asks that replicate studies first compare the row method with `run_mc` in their own world (LS-04 was up to 8 % low): do that for the frozen world and correct for it or state the effect. The audit needs `gate="report"` for R1.0. Rejections because the surprise list is full, or because no tail family fits, are to be reported separately from rejections because of risk: they are "right for the wrong reason" or false rejections, depending on the truth.
You may read the truth. Do not talk to the authors of process code or checks, do not read `sealed.py` or `checks.py`.
