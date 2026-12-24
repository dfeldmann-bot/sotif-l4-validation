Historical record. Later corrections: see journal and ledger.

# T3b: Nature and truth (you are the only one who knows the true risk)

Read `COMMON.md`, SPEC (all), PLAN, LEDGER rulings, `rx1/contracts.py`, `rx1/world.py`, `rx1/nature.py`, `rx1/audit/nature_params.py`, `rx1/params/*.yaml`, `workproducts/cl06_scenarios.yaml`, `cl07_triggers.yaml`, `cl08_measures.yaml`, `cl09_strategy.yaml`, and the reports T1.md, T2.md, T3a.md and `<work>/sotif-work/review/T1-review.md` (section "Trapezoid error": rows are the real problem, stratify).
Worktree `<work>/wt/T3b`, branch `task/T3b`. Report: `<work>/sotif-work/reports/T3b.md` (it contains the truth: mark it CONFIDENTIAL on the first line; the authors of process code will not get it).

You own: `rx1/audit/world/`, `rx1/audit/truth.py`, `tests/test_truth.py`. During calibration you may also change NUMBERS (not structure) in `rx1/params/twin_prior.yaml` and `releases.yaml` (R-03).

**Known from T3a (section Sensitivity of its report):** the spread of ln D is 0.12 to 0.14; with a Student-t tail nu >= 6 the sums of R1.1 stay below 0.3 A, with nu = 4 they do not. The surprise claim covers encounter scenarios only (R-09): put H1 to H3 into LS-01, 02, 03, 04 or 09. The novelty cap acts in nature, not in the twin (R-07). The importance-sampling script in that report is a usable start for truth.py if you keep it unbiased with bounded weights.
Commit after each step (truth.py, calibration, freeze, M3), so that nothing is lost if you are cut off. The M3 run is long: start it after the freeze, resumable, and do not wait for it idly longer than needed.

## 1. truth.py
`truth(release, hidden=True, world=None, rows=None, seed=0) -> dict[ls, dict]` with q_hb, q_coll, q_serious, q_fatal per encounter or HB event, their standard errors (from >= 16 independent scrambles) and lam; `risk(release, hidden=True, world=None) -> dict[AC, float]` in 1/h; `split(release, ls)`: q by factor combination, and the share of each hidden factor (with minus without).
Method: enumerate the combinations of F and C (exact weights; combine negligible ones into one sampled stratum with a bounded weight), scrambled Sobol for the other normals, integration along variable 9 with `line_integral` (random offsets), further stratification or importance sampling on the variables that drive the rare harm (y_open or t_arr in K1, D_sight in K3, presence scores). Unbiased by construction; document why. Target: relative standard error <= 2 % per LS and release for q_serious and <= 4 % for q_fatal, whole table (10 LS x 3 releases x hidden on/off) <= 30 min on 2 cores. Save results with input hashes to `rx1/audit/world/truth.json`; `truth()` reads the cache only if the hashes match.

## 2. Check (metric M3), script `rx1/audit/world/check_m3.py`, result `m3.json`
Brute force with `run_mc` until >= 1,600 collisions, at most 2e9 runs per cell; ratio within +-10 % and |z| <= 4 for every LS and release. Capped cells are repeated in a noisier world (you define it; same code path, larger spreads). At least one LS per kernel also with the NumPy reference kernel. Budget about 2.5 h; run it through `tools/heavy.sh`, resumable per cell.

## 3. Calibration of the world (`rx1/audit/world/nature.yaml`)
Nature = twin prior + N1 (friction on wet road markings lower: LS-01, LS-02) + N2 (D 6 % shorter) + N3 (Student-t tail of ln D with the same variance; `beta` != 0; exposure clustered per drive) + H1, H2, H3 (hidden conditions of SPEC §5; choose LS, frequency, multipliers, p_novelty, p_found). Truth requirements (SPEC §5 "Truth requirements"; conditions of M6 for R1.2, incl. the per-LS limit). For R1.2 assume that H1 and H2 have been found (entries in a COPY of findings.yaml passed for calibration; the real file stays empty), H3 not.
- H1 and H2 must be recognisable in the field data: the standardised residual of x9 must be beyond -4 in most encounters with them, while their expected number in 800,000 h is >= 5 each. H1 and H2 together must push R1.1 above 1.0 x pedestrian-serious. H3 <= 1e-7 per hour, harmless for A.
- Plausibility comes first: no value outside the ranges and reasons in the work products. If a requirement cannot be met, say so with numbers and propose the smallest change of the world. Metrics are never changed.
- Dry run of reachability (your own throw-away script, not in the repository): for R1.2, with 800,000 h, 3e9 simulation runs, zero unlisted conditions and a lower power bound of 0.85, would conditions (1) and (2) hold with their upper bounds in >= 80 % of programmes? Use the bounds of `rx1/stats` (if already merged) with 1 % per AC split over 11 / 8 / 17 bounds. Report the margin per AC. Also report how many of the 2,000 extreme residuals per LS lie beyond -4 because of the Student-t tail alone (these are the reviews the process has to pay for).
- Then freeze: write `rx1/audit/world/FROZEN.json` with sha256 of nature.yaml, twin_prior.yaml, releases.yaml, cl06_scenarios.yaml, kernels.c and a date. A test checks the hashes.
- `worlds(seed, n) -> list[dict]` in `truth.py`: random worlds of the same family for M5, M6 and M8 (>= 20 used later): all nature numbers varied within stated ranges, tails from {normal, t, gpd}, hidden conditions with random LS, frequency, strength; total true risk can be scaled to a requested ratio r for a chosen AC (`scale_to(world, ac, r)`, by changing encounter rates or one documented spread, say which and why). Ranges documented.

## 4. Tests
Fast: a toy world where q is known in closed form or by dense quadrature; hidden=True >= hidden=False for the calibrated world; scrambles are independent; cache is refused when a hash differs; freeze hashes. Heavy: one full cell of M3.

Rules: no value of the truth in commit messages, in docstrings, in test names or in any file outside `rx1/audit/`. Final message: status, commits, tests, whether every truth requirement is met (yes/no per requirement, NO numbers), concerns. At most 200 words.
