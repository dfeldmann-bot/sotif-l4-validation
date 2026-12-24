Historical record. Later corrections: see journal and ledger.

# T3a: World API (work products + numbers -> parameter blocks; the synthetic road and proving ground)

Read `COMMON.md` (same folder) first, then SPEC §3–§6, PLAN "Shared interfaces", `rx1/contracts.py`, `rx1/kernels.py`, `workproducts/cl06_scenarios.yaml` (the ONLY source of LS, variables, ranges, factor names), `workproducts/cl08_measures.yaml`.
Worktree: `<work>/wt/T3a`, branch `task/T3a`. Report: `<work>/sotif-work/reports/T3a.md`.

You own: `rx1/world.py`, `rx1/nature.py`, `rx1/twin.py`, `rx1/audit/nature_params.py`, `rx1/params/*.yaml`, `tests/test_world.py`, `tests/test_nature.py`.

## 1. Number format (one format for twin prior, estimates and nature)
```yaml
# numbers for one LS
vars:    {0: {type: normal|lognormal|uniform|const, p1: .., p2: ..}, ...}    # contracts.VType semantics
factors: {0: {p_on: .., p_off: .., mult: {9: 0.7}}, ...}                    # index as in cl06_scenarios; parent comes from there unless given here
corr:    [[i, j, rho], ...]       # Gaussian copula on u, never with index 9; the correlation matrix must be positive definite (error otherwise)
line:    {family: normal} | {family: t, nu: 6} | {family: gpd, xi: .., tail: 0.05, side: low|high}    # -> line_table; every family has mean 0 and variance 1 in z, except gpd (normal body, GPD beyond the quantile)
beta:    0.0
lam:     1.5 | {R1.0: 1.5, R1.1: 1.6}     # encounters or HB events per hour
cluster: 4.0                       # shape of the per-drive Gamma multiplier (mean 1); .inf = pure Poisson
```
`rx1/params/twin_prior.yaml`: `{ls: {LS-01: <numbers>, ...}}`, the team's assumptions before any data; line normal, beta 0, cluster .inf. `lam` equals `lam_plan` of the work product.
`rx1/params/releases.yaml`: per release (R1.0, R1.1, R1.2) and LS: `cap` (m/s or null), `cap_f {factor index: m/s}`, `p_cap {factor index: probability}`, plus `novelty_cap` (R1.2 only, m/s) and `finding_measure: {cap: m/s}` (R1.2: the cap applied to conditions found in the field). Values inside the design ranges of `cl08_measures.yaml`.
`rx1/params/findings.yaml`: `{R1.2: []}` for now; an entry is `{key: str, ls: [..], index: 5}`: a condition found in the field that is a listed factor from that release on. (Filled later by the process author.)

World file (dict or YAML path; the real one, `rx1/audit/world/nature.yaml`, is written by someone else later):
```yaml
id: str
ls:
  LS-01:
    set: <numbers, deep-merged onto the twin prior>
    hidden: {5: {key: some_key, text: "what a reviewer would write", parent: 1, p_on: .., p_off: .., mult: {..}, p_novelty: 0.6, p_found: 0.9}}
```
`p_novelty`: probability that the novelty monitor recognises the hidden condition (used with `novelty_cap` in releases that have it). `p_found`: recognition probability once the condition is listed in `findings.yaml` (used with `finding_measure`).

## 2. Functions
- `rx1/world.py`: `load_ls() -> dict` (from the work product), `merge(base, over) -> dict` (deep, does not mutate), `build(ls_def, release, params) -> LSParams` (pure; releases.yaml gives the speed policy; `cap=None` -> hi[0]; validates everything: ranges, probabilities, lo>0 rule of SPEC §5, unknown keys are errors), `line_table(spec) -> array|None`.
- `rx1/twin.py`: `prior(ls) -> dict`, `params(release, ls, estimates=None) -> LSParams` = build(merge(prior, estimates)). With findings for the release, the extra factor is included if `estimates` supplies its numbers; otherwise error.
- `rx1/audit/nature_params.py`: `load_world(world=None) -> dict` (None = the real file, clear error if missing), `nature_params(release, ls, world=None) -> LSParams` with `hidden` = indices of hidden factors that are NOT listed in the findings of that release, `nature_rates(release, world=None) -> {ls: lam}`, `cluster(ls, world=None)`.
- `rx1/nature.py`: `drive(release, hours, seed, world=None) -> dict[str, EncounterLog]`, `proving_ground(release, cases, seed, world=None) -> ProvingGround`. This is the ONLY door for process code. It returns no hidden flags. `__all__ = ["drive", "proving_ground"]`.

### drive
- Drives of 8 h (last one shorter). Count per drive and LS: Poisson(lam * hours * G), G ~ Gamma(shape=cluster, mean 1), independent per LS. LS-05 and LS-06 get the SAME count array (one HB-2 event appears in both logs; the presence score x5 decides whether that partner is there). LS-10: HB-7 events, each with Poisson(vehicles_per_standstill) approaching vehicles, so that the mean is `lam`.
- Encounters: `kernels.sample` + `kernels.eval_u` in blocks. 800,000 h must take < 40 s on this machine (about 5.5 million encounters).
- `sample`: simple random sample of at most 1e5 encounters. `sample_f`: listed factors only; hidden columns are False.
- Residuals against the twin prior (a fixed reference, known to the process): r9 = (ln x9 - [ln p1 + sum of ln mult[f][9] over listed factors present + beta ln(v0/10) where it applies]) / p2 ; dangerous side as in `cl09_strategy.yaml` surprise_test (x9_small / x9_large) if that file exists, else as in the contracts comment. g residual = g(x) - g(x with the system variables replaced by their twin medians given the listed factors); system variables: K1 6,7,9; K2 2,9; K3 6,7,9; K4 3,9; K5 7,9. `extremes`: 2,000 most dangerous r9, then the 2,000 smallest g residuals that are not already in. The process can recompute both residuals from the rows.
- `reviewed`: one entry per row of `extremes`: `unlisted` is True with probability 0.95 if at least one hidden (= not listed) factor is present, else False; `description` = its `text` plus key, else "nothing unlisted". It is a lookup: "what the review would say if this case were reviewed". Document that the process may only use rows beyond its frozen level.
- `n_hb`, `n_coll` count all encounters.

### proving_ground
`cases`: `{"ls": str[n], "case": [n,NVAR], "factors": bool [n,NFAC]}`; `case` = variables before factor multipliers, as the test engineer commands them. Nature: x = case * nature.mult(factors) * (nature median / twin prior median for variables 6, 7 and 9), a and t_sys with run-to-run noise (lognormal, 3 % each); then clip, cap, beta as in the kernel; `g_real` from `eval_x`. Hidden factors never occur there (that is a property of proving grounds; say so in the docstring).

## 3. Numbers (this needs judgement)
Choose plausible medians, spreads, factor probabilities and multipliers for all ten LS and the speed policies. Label every value `synthetic` or `ASSUMPTION` (one label per block is enough), with a short reason where a real order of magnitude is known. Then tune until, IN THE TWIN PRIOR (no nature, no hidden factors), with q from `run_mc` or `line_integral` and the A and budgets of SPEC §4:
- R1.0: pedestrian-serious total ≈ 3.5–5 × A, at least 80 % of it from LS-02; all other AC ≤ 0.25 × A.
- R1.1: every AC total ≤ 0.2 × A, and every LS ≤ 0.2 × 3·b_k,s; LS in HB-event mode together ≤ 3 % of any A.
- LS-02 must react to the caps in both directions (also new conflicts through later arrival), i.e. do not tune y_open or t_arr so that the cap only helps.
- Harm must come from combinations, not from one variable at its clip limit: report for each LS the share of harm with any variable at `lo` or `hi`; it should be < 5 % except where the clip is physical (say which).
- P(HB) per encounter should be plausible (HB-1 between 1e-5 and 1e-2 per encounter).
Put the tuning script in the report, not in the repository; the table of results (per release, LS and AC, in units of A) goes into the report. A later task may still change these numbers before the world is frozen.

## 4. Tests (examples, add what is needed)
Round trip of every LS definition through `build` for all releases; unknown key, wrong range, non-positive-definite correlation -> error; line tables: mean 0, variance 1 (t), monotone, quantile check; policy: cap below v0 lowers v0; `merge` does not mutate; `drive`: same seed same result, counts within 4 sigma, over-dispersion matches `cluster`, LS-05 and LS-06 counts equal; with a toy world with a hidden factor: no output field reveals it except `reviewed` (compare sample_f and dtype/field list), and reviewed.unlisted appears at about 0.95 of true cases (get the truth in the test by calling the kernel directly); findings: a found key becomes a listed factor and is no longer hidden; `proving_ground`: twin = nature gives paired differences with mean 0 within error; a friction offset in the toy world is recovered from a_real; no import of `rx1.audit` from `rx1/twin.py` or `rx1/world.py`.
