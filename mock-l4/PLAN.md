# RX-1 mock SOTIF programme: implementation plan (version 2, after independent review)

> For agentic workers: one fresh implementer per task, one fresh reviewer per task, a final whole-branch review. Progress lives in [LEDGER.md](LEDGER.md); only the overseer edits it.

**Goal:** build the mock L4 SOTIF programme of [SPEC.md](SPEC.md), run every alternative route against known truth, connect it to the literature, and score it honestly.

**Architecture:** a small Python package `rx1` with a C kernel (speed) and an independent NumPy kernel (check). Work products are YAML; code reads them, writes JSON evidence with hashes; the report and the map are generated from that evidence. A separate `audit` layer knows the truth and scores the process.

**Stack:** Python ≥ 3.11 (in the end 3.12), numpy, scipy, pyyaml, pytest; gcc; no other runtime dependency. Pages are self-contained HTML.

**Spec:** `mock-l4/SPEC.md` (binding; the plan is only its argument).

## Global constraints

- SPEC §3 (binding rules 1–10) applies to every task, verbatim.
- 2 CPU cores, 7 GB. Any run longer than 60 s goes through `tools/heavy.sh` (a lock, one heavy job at a time). `make verify` ≤ 20 min, `make verify-full` ≤ 3 h.
- Deterministic: every random function takes `seed: int`; same seed, same numbers.
- Public repository: no employer, client or personal names; no ISO text; no numbers without a label.
- Units in names or docstrings; SI inside the code, per hour for rates.
- An implementer never edits files outside its ownership list, never edits `tests/contract/`, never spawns agents. If a spec or test is wrong or impossible: stop, report `BLOCKED` with the reason. That is a good outcome.
- Commit messages end with the two attribution lines given in the brief.

## File ownership

| Owner | Paths under `mock-l4/` (others noted) |
|---|---|
| overseer | `SPEC.md PLAN.md LEDGER.md`, `rx1/contracts.py`, all `__init__.py`, `tests/conftest.py`, `tests/contract/`, `tools/`, `pyproject.toml`, `Makefile`, `/.github/` |
| T1 | `rx1/kernels.c`, `rx1/kernels.py`, `tests/test_kernels.py` |
| T2 | `rx1/kernels_ref.py`, `tests/test_kernels_ref.py` |
| T3a | `rx1/world.py`, `rx1/nature.py`, `rx1/twin.py`, `rx1/audit/nature_params.py`, `rx1/params/` (releases, twin priors, findings), `tests/test_world.py`, `tests/test_nature.py` |
| T3b | `rx1/audit/world/` (nature), `rx1/audit/truth.py`, `tests/test_truth.py` |
| T4 | `rx1/stats/{bounds,sequential,bayes,unknown,credibility}.py`, `tests/test_stats_*.py` |
| T5 | `rx1/stats/rare.py`, `tests/test_rare.py` |
| T6 | `workproducts/`, `rx1/trace.py`, `tests/test_trace.py` |
| T7a / T7b / T7c | `rx1/process/{strategy,credibility}.py` / `rx1/process/{known,unknown,verdict,operation,run}.py`, `evidence/` / `rx1/process/checks.py`; tests `tests/test_process_{a,b,c}.py` |
| T8a / T8b / T8c | `rx1/audit/routes.py` / `rx1/audit/{oc,blindzone,field}.py` / `rx1/audit/{defects,sealed,scorecard}.py`, `SCORECARD.md` |
| T9 | `/knowledge/` |
| T10 | `rx1/report/`, `site/` |
| T11 | `/README.md`, `/MISSION.md`, `/NOTES.md`, `/RESOURCES.md`, `/index.html`, `/docs/`, `/reference/`, `/tools/` (after T0 has imported files) |

## Shared interfaces

Data types: `rx1/contracts.py` (read it; do not edit). Functions that several tasks rely on:

```python
# rx1/kernels.py (C) and rx1/kernels_ref.py (NumPy, independent)
eval_x(p: LSParams, X[n,NVAR]) -> dict      # variables already final; keys g, hb, coll, v_imp, p_serious, p_fatal
eval_u(p, U[n,NVAR], F[n,NFAC], C[n,NFAC]) -> dict   # copula, line table, types, multipliers, clip, caps, beta, then eval_x; adds 'x'
sample(p, n, seed) -> (U, F, C)             # kernels.py only; F and C as bool arrays
# rx1/kernels.py only
run_mc(p, n, seed, threads=2) -> MCResult   # block-seeded: the result does not depend on `threads`
line_integral(p, U, F, C, grid=801, umax=9.0) -> dict  # per row: integral over u of variable 9 of hb, coll, p_serious, p_fatal
injury_sup(p) -> (b_serious, b_fatal)       # upper limit of the injury probabilities on the clipped box
# rx1/world.py
build(ls_def: dict, release: str, params: dict) -> LSParams     # pure function: definition (work products) + numbers -> block
# rx1/nature.py
drive(release, hours, seed, world=None) -> dict[str, EncounterLog];  proving_ground(release, cases, seed, world=None) -> ProvingGround
# rx1/twin.py
params(release, ls, estimates: dict) -> LSParams
# rx1/audit/truth.py (also loads nature: nature_params(release, ls, world=None) -> LSParams)
truth(release, hidden=True, world=None) -> dict[ls, dict(q_hb, q_coll, q_serious, q_fatal, se_*, lam)]; risk(release, ...) -> dict[AC, float]
# rx1/process/run.py
run_programme(release, seed, attempt=1, defects=(), world=None, out=None) -> ProgrammeResult   # world is passed on unread
```

## Workflow

1. Contracts first. Each writer works in its own worktree and branch (`<work>/<task>`, `task/<id>`), created by the overseer from `mock-l4`. At most 3 code writers at once, one heavy job at a time.
2. Each brief is self-contained: goal, files, interface, tests, numbers, exit rule (`BLOCKED` is a valid result).
3. The overseer merges serially: ownership check → full tests → held-out checks (seeds and cases kept outside the repository) → independent review → merge → ledger line.
4. Reviewers get brief and diff in a fresh context, rerun commands, and report defects by severity. At least two known defects are planted in review material; the catch rate is recorded.
5. At most 3 fix rounds per task, then the overseer decides and records a ruling.
6. Separation of knowledge: whoever does T3b knows the truth and does not work on or review T7, and does not write T8c. The sealed defects are written by an agent that has not seen `checks.py`.
7. The plan may change through dated rulings. Metrics M1–M14 and thresholds do not change after the first result.
8. To resume: LEDGER.md, then `git log`, then the first unfinished task.

| Tier | Used for |
|---|---|
| opus | contracts, T3a, T3b, T5, T6, T7a–c, T8b, statistical and final reviews |
| sonnet | T1, T2, T4 (opus review re-derives each bound), T8a, T8c, T9 (opus review of contradictions), T10, T11 |
| haiku | M12 readers, link and identifier checks |

## Tasks and order

`T0 → {T1, T2, T4, T9} → T6 → T3a → T3b → T5 → T7a → {T7b, T7c} → {T8a, T8b, T8c} → {T10, T11} → T12`

- **T0 Groundwork (overseer).** Contracts, build files, CI, held-out cases; import docs 13–14 and the workbook.
- **T1 C kernel.** SPEC §5. Tests: ≥ 5 hand-computed cases per kernel (1e-9); `coll` against the physical event on 1e6 random cases per kernel; continuity: largest step of g along the line variable shrinks by ≥ 2.5 for a ten times finer grid; `p_fatal ≤ p_serious`; no NaN or infinity at the clip limits; caps not applied in K2 and K5; same seed, same result for 1 and 2 threads; ≥ 2·10⁶ runs/s per core; sanitizer-clean.
- **T2 NumPy reference.** A different agent that must not read `kernels.c`. Tests: K1, K2, K3, K5 against direct numerical integration of the motion (dt = 1e-4 s, 1,000 random cases each); the same edge cases as T1.
- **T4 Statistics.** Functions listed in its brief; every bound with its derivation in the docstring and a coverage test at the confidence used (M4). Reference values: factors 3.00 / 4.74 / 6.30 for 0 / 1 / 2 events at 95 %; conservative Bayesian 69e6 and 476e6 miles (θ = 0.9 / 0.1, c = 0.95, p = 1.09e-8, ε = p/100); Good–Turing term (1+√2)·√(ln(2/δ)/n).
- **T9 Knowledge base.** `routes.yaml`, `contradictions.yaml`, `edges.tsv`, `sources.yaml`, small search `kb.py`, `check_sources.py`; from the five research reports. Tests: ids resolve, ≥ 3 routes per step, reading status for every source.
- **T3a World API.** YAML → LSParams; release policies; `drive` and `proving_ground` exactly as in the contracts; the work-product YAML of T6 is the only source for LS, factor and TC definitions. Tests: log format, no hidden flags, clustering per drive, taint test hook.
- **T6 Work products.** YAML for Clauses 5–13 as in SPEC §6, clause checklist (M2), misuse, MRC, supervision, requirements in EARS form, interfaces, AFGBV checks; `trace.py` with M1. Tests: schema, trace closure, deliberate orphan is found.
- **T3b Nature and truth.** Nature parameters incl. N1–N3 and H1–H3; truth by enumeration of F and C, stratified Sobol × line integral with ≥ 16 scrambles; calibration to the truth requirements; a dry run that M6 is reachable; then hash and freeze the world. Tests: M3.
- **T5 Rare events.** The executed routes of SPEC §7 on one interface; problems: linear state Φ(−4) in d = 2/10/100; two-sided x₁ > 4 or x₁ < −4.5 (3.507e-5); four-branch (2.22e-3); hidden island of 1e-6; LS-02 of R1.0 in the twin.
- **T7a Strategy and credibility** (Cl. 9, Annex C.1): pilot, distributions, copula, budgets, frozen plan, parameter uncertainty, tail envelope. **T7b Execution** (Cl. 10–13): known scenarios, random simulation, surprise test, verdict, operation, `run.py`. **T7c Checks**: named automatic checks, written from SPEC and work products.
- **T8a Routes** scored against truth. **T8b** M5a, M5b, M6, M8, M13, M14. **T8c** planted and sealed defects (M7), scorecard M1–M14.
- **T10 Pages:** `site/index.html` (the programme in one page, claims against truth) and `site/sotif-map.html` (clauses × routes × sources × contradictions × RX-1 artefacts).
- **T11 Repository:** correct docs 07, 11, 14 and the workbook where the research found errors, each with a dated note; doc 08 gets the cost-independence revision; new README and index.
- **T12 Close (overseer):** fresh clone (M11), three haiku readers (M12), final opus review of the branch, scorecard, clean-up, pull request.

## Assumptions made without asking

1. The work stays in the repository of the course, as a new folder plus `knowledge/`.
2. All system numbers are synthetic, as asked for a mock.
3. ISO 21448:2022 is the baseline; edition 2 is a working draft and is tracked as a delta.

## Main risks

| Risk | Early sign | Response |
|---|---|---|
| Truth requirements or M6 not reachable | T3b dry run fails after 3 rounds | change the *world* before the freeze, never a metric |
| Process tuned to the truth | process code reads nature | import and taint tests, held-out seeds, separation of knowledge |
| Agents make tests pass instead of solving the task | test edits, special cases | ownership check, held-out tests, second implementation |
| Too much text, too little insight | pages longer than the evidence | one-page story, details behind links |
| Tokens or session end | – | ledger, small commits, scheduled resume |
