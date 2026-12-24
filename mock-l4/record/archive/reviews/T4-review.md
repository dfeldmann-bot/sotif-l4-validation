Historical record. Later corrections: see journal and ledger.

# T4 review: statistics module `rx1/stats`

Verdict: **not ready to merge**. Two published bounds are smaller than their stated level allows (F1, F2), and one proof contains a false step (F3). The rate, probability, thinning, missing-mass, CBI and e-process formulas are right.

Findings: **3 Critical, 6 Major, 5 Minor.** "Critical" follows the brief: a bound can be too small, *or* a proof is wrong. F3 is critical only in the second sense; its returned numbers are right.

Independence: I derived each bound from its signature and from the code with docstrings removed, then read the docstrings. PLAN.md says that defects are planted in review material. A directory listing that I ran before I had read the brief also showed the name of a file `T4-planted-errors.md`. I did not open it, or any other file outside the brief's list.
Scripts were run on a scratch copy; the material is unchanged. Theorem texts were checked through WebFetch, which returns a summary of the page, not the page itself.

## Findings

| # | Severity | Place | What is wrong | Correct expression | Evidence |
|---|---|---|---|---|---|
| F1 | **Critical** | `bounds.py:123` (docstring), `bounds.py:137` (code) | `weighted_upper(method="bernstein")` uses ln(1/δ). Maurer & Pontil Theorem 4 has ln(2/δ): one δ/2 for Bennett, one δ/2 for replacing the variance by the sample variance. | `log = np.log(2.0 / delta)` in both terms; same in the docstring. Hoeffding keeps ln(1/δ). | ln(1/δ) = ln(2/(2δ)), so the cited theorem proves only 1 − 2δ: 0.90 instead of 0.95, 0.996 instead of 0.998. The margin is too small by 10–19 % at 0.95 and 5–10 % at 0.998. **I found no actual undercoverage:** exact search over two-point laws, n = 2…100,000, gave ≥ 0.994 at nominal 0.95 (large-sample limit 0.993), because the theorem is loose. The claim is unproven, not shown false. |
| F2 | **Critical** | `credibility.py:27`, `:34` | `corner_region` returns a two-sided box but spends (1−conf)/d on **each** side, so 2(1−conf) in total. | `norm.ppf(1 - (1 - conf) / (2 * d))` | Simulated joint coverage (200,000 draws, independent parameters): 0.900 / 0.903 / 0.903 / 0.905 for d = 1 / 2 / 5 / 10 at nominal 0.95; 0.996 at nominal 0.998. With 2d: 0.950–0.951 and 0.998. The present quantile is enough only if q is monotone in every parameter and one known corner is used; the docstring claims the whole box. |
| F3 | **Critical** (proof only) | `bayes.py:55`, `:60`, dead term in `:74` | `update_carry_over`, cell ~I ~J: the docstring puts the smallest integrand at x = p, value −c e^{−(n_old+n)p}. On x > eps, y > x it is at x = eps+, y = p+. | Cell value −c e^{−n_old·eps − n·p}. In line 60 the factor of (1−θ−min(φ,1−θ)) is e^{−n_old·eps}. That mass is 0 whenever m > 0, so the term can be deleted. | Grid minimum, p = 1, eps = 0.01, n = 5, c = 0.95: n_old = 10 gives −5.8e-3, the docstring value is −2.9e-7. **Returned values are not affected:** the exchange argument still holds with the right cell, and 113 finite random sets agree with my LP to 2.3e-5 (units 1/p). |
| F4 | Major | `credibility.py:16`, `:21` | `normal_margin` ignores the error of `mu`. "Slightly less often than conf" is true for z ≥ 3 only. | `mu + sd * nct.ppf(conf, m-1, z*sqrt(m)) / sqrt(m)` (simulated: 0.950 at 0.95, 0.998 at 0.998) | P(margin ≥ μ + zσ) for m = 240, conf 0.95: z = 0.5 / 1 / 2 / 3 → 0.72 / 0.84 / 0.92 / 0.93. At conf 0.998, z = 1: 0.963, a miss rate 19 times nominal. The quoted 0.93 at m = 180, z = 3 is right (0.934). |
| F5 | Major | `credibility.py:52` | `bootstrap_inflation` accepts fewer bootstrap samples than the level needs and then silently returns the maximum. | Raise unless (B+1)(1−conf) ≥ 1; use rank ceil((B+1)·conf). | Unbiased normal ln q, conf 0.9997: B = 200 misses 0.49 % and B = 1,000 misses 0.16 %, against 0.03 % nominal. Conf 0.998, B = 200: 0.44 % against 0.2 %. The docstring warns of "small samples" but not of B. |
| F6 | Major | `credibility.py:39`, `:44`, `:55` | The percentile factor adds the estimator bias a second time instead of removing it, so q^U is too small in the case it is meant for (a tail probability from estimated mean and spread). The docstring says "approximate", without a size. | One option: basic bootstrap, factor = exp(ln q_hat − quantile_{1−conf}(ln q*)). It was conservative in all four cases here; that is not a general proof. In any case report coverage at the level used (M4, composite q^U). | q = P(N > thr) at z = 4, parameters from m data. Miss rate / nominal at conf 0.998: 5.6 (m = 50), 1.8 (m = 240); at 0.95: 1.6 and 1.25. Median-centred: 4.1 and 1.6 at 0.998. Basic: ≤ 0.5 in all four. |
| F7 | Major | `credibility.py:58–68` | `control_variate` and `ppi_mean` return a far too small upper bound for rare yes/no outcomes, without a warning. If `real` and `sim_paired` hold no event, `control_variate` returns the upper bound **0.0**. The docstring lists the case under "Fails"; the code does not stop it. | For yes/no data: E F ≤ E G + P(F=1, G=0), a Clopper–Pearson bound on each at δ/2. Or raise when there are too few disagreeing pairs. | True p = 0.01, 240 pairs, perfect simulator: upper bound is exactly 0 in 8.8 % of runs, coverage 0.861. Simulator that misses 0.5 % of cases, k = 20,000: coverage 0.657 (CV) and 0.696 (PPI) at nominal 0.95. |
| F8 | Major (gap against SPEC §4) | `bounds.py:33`, `unknown.py:58` | SPEC: "Rates are bounded with drives as the independent unit". The module has only homogeneous-Poisson rate bounds, and nature clusters exposure per drive (N3). I have not seen the T4 brief, so I cannot say whether this function was in scope. | Bound the rate of drives with ≥ 1 event, times a bound on events per drive; or bound the mean of per-drive counts. | Coverage of `poisson_upper` at 0.95 with geometric clusters: mean size 1.5 → 0.87; mean size 3 → 0.64–0.69. `poisson_upper` lists clustering under "Fails", so a caller is warned but has no alternative. |
| F9 | Major (tests) | `test_stats_credibility.py:22`; `test_stats_bounds.py:97–101` | Both tests hide the errors above. The corner test asserts the wrong quantile (0.05/2 for d = 2) and never simulates coverage in spite of its name. The Bernstein formula test uses n = 4: the wanted value is 38.9 with ln(2/δ) and 32.9 with ln(1/δ), and both are capped at 10. | Corner: expect `1 - 0.05/4` and simulate joint coverage for d = 1, 2, 10. Bernstein: compare on the uncapped `big` sample. | Correcting F2 makes the corner test fail; correcting F1 changes no test result. |
| F10 | Minor | `credibility.py:67` | `control_variate`: β is estimated, but df = n−1 and its error is not in the standard error. | Regression form: residual variance with n−2, plus (Ḡ_n−Ḡ_k)²/SS_G, t with n−2 (simulated 0.952–0.953). | One-sided coverage at 0.95: n = 5 → 0.90, n = 10 → 0.93, n = 24 → 0.948, n = 240 → 0.950. |
| F11 | Minor | `credibility.py:67` | `ppi_mean`: df = n−1 is wrong when k is small. | Welch–Satterthwaite df (simulated 0.946–0.949). | n = 50, k = 3 → 0.88; n = 240, k = 5 → 0.91; k = 20 → 0.94. No effect for k much larger than n. |
| F12 | Minor | several | Invalid input gives a plausible small number instead of an error. | Raise `ValueError`. | `weighted_upper([0,-.5], -1, .95)` = −1.0; `thinned_upper(0,100,-.1,.95)` < 0; `is_zero_failure_upper(-5,1,.95)` < 0; `normal_margin(z=-3)` moves the margin the unsafe way; `sprt_poisson` with alpha + beta ≥ 1 accepts; `control_variate` broadcasts a paired array of length 1; the credibility functions do not check `conf`. |
| F13 | Minor (tests) | `tests/test_stats_*.py` | Several wrong formulas survive all tests, also with `--heavy` (list below). | See list. | Mutation run, 38 changed versions (4 of them are the corrections of F1–F4). |
| F14 | Minor (M4) | `test_stats_bounds.py:13–17` | `check` returns median(bound/truth), but nothing records it. Coverage is tested at 0.95 and 0.998 only; with 1 % per attempt split over, for example, 30 bounds (my assumption) the level is 0.9997. | Write the ratio to the evidence; add the frozen level, by exact summation for count bounds. | At 0.998 the 2,000-run test accepts coverage down to 0.995, which is 2.5 times the nominal error; the 20,000-run test accepts 0.9971. |

## Errors that the tests would NOT catch

Each was put into a scratch copy and the tests passed, both fast and `--heavy`.

| Wrong version | Unsafe? | Missing test |
|---|---|---|
| Bernstein with 0.5·ln(1/δ), without the variance term, or with ddof = 0 | yes | uncapped formula check; the coverage case is far from tight |
| `clopper_pearson_lower` with n−k instead of n−k+1 for k < n | yes: π̄ too large, U_s too small | only k = 0 and k = n are tested; `surprise_power_lower` is compared with the same function |
| `poisson_lower` with 2k+2 instead of 2k for k > 1 | yes, for a lower bound | value for k ≥ 2; no coverage test of any lower bound |
| SPRT with alpha and beta swapped in the alarm limit, the accept limit or the zero-failure time; alarm limit × 0.8 | yes | all SPRT tests use alpha = beta = 0.05; error rates are never simulated |
| `control_variate` with a normal instead of a t quantile | slightly | small-n coverage |
| `update_carry_over` with any value in the ~I ~J term (10⁹ tried) | no, the term is always 0 | delete the term |

By reading, not by mutation: there is no coverage test for `corner_region`, `bootstrap_inflation`, `unlisted_risk_upper`, or the joint use of `product_sum_upper` with `bonferroni_conf`.

## Checked and found right

| Function | Evidence |
|---|---|
| `poisson_factor`, `poisson_upper`, `poisson_lower` | Exact coverage over about 3,000 means including the jump points: minimum 0.95000 / 0.99800 / 0.99970 at the three levels, both sides. |
| `clopper_pearson_upper`, `clopper_pearson_lower` | Exact coverage for n = 7 and 60, both sides, same three levels: never below nominal. Defining equation holds to 3e-8 up to n = 10⁹. |
| `thinned_upper` | p_i in {0, b} only: coverage ≥ 0.963 at 0.95 and ≥ 0.9986 at 0.998. With b too small it drops to 0.48, as the docstring says. |
| `bonferroni_conf`, `product_sum_upper` | Union bound and monotonicity re-derived; 6 scenarios with 12 bounds at total error 0.05: no miss in 40,000 runs. |
| `weighted_upper(method="hoeffding")` | Constant re-derived; simulated ≥ 0.992 at 0.95 for the variance-maximal case. |
| `is_zero_failure_upper` | 1 − α^{1/n} ≤ ln(1/α)/n; exact minimum coverage 0.951 for wmax = 1, 5, 50 at n = 200. |
| `sprt_poisson`, `sprt_zero_failure_time` | Continuous looking, (α, β) = (.05,.05), (.05,.2), (.01,.1): false alarm .036/.036/.006, miss .052/.202/.098, all within Wald's limits. |
| `e_value_simple` | Drift re-derived; largest false alarm .040 at α = .05 and .008 at α = .01, horizon 400/lam0, lam1 = 1.1, 2, 20 × lam0. |
| `e_value_mixture`, `_log_gammaincc` | Truncation is needed and present; agrees with 60-digit arithmetic to 5e-11 in ln E on 300 random sets; false alarm ≤ .039 at α = .05. |
| `alarm_count`, `repeated_fixed_test_false_alarm` | "fixed" is the smallest valid count in 1,200 cases (T × α); code of the second re-derived by reading. |
| `gamma_posterior_upper` | Conjugacy; a = 1, b = 0 gives the Garwood value. |
| `cbi_zero_failure_requirement` | LP over priors, 80 random sets: largest difference 2e-8 (units 1/p). Gives 69e6 and 476e6 miles, as Zhao et al. The Bernoulli remark (p + eps)/2 is right. |
| `update_carry_over` (returned value) | LP over joint priors, 140 random sets: 113 finite sets agree to 2.3e-5; in all 27 sets with `inf` the LP stays negative at n = 10⁵/p. Same three-point prior as arXiv:2008.09510, Theorem 2 (19e6 and 170e6 miles). |
| `good_turing`, `missing_mass_upper` | Upper-tail constant 1 matches Berend & Kontorovich Theorem 1; McDiarmid with difference 2/n gives √2; two shares of δ/2; bias has the safe sign. No miss in 40,000 runs in each of 12 cases. |
| `chao1`, `lincoln_petersen` | Match the bias-corrected Chao1 and Chapman formulas. |
| `unlisted_risk_upper` | Thinned Poisson re-derived; coverage ≥ 0.999 with a separate power bound. Homogeneous Poisson only, see F8. |
| `blind_zone_release_probability` | exp(−f·π·T) is the void probability of the thinned process. |
| `surprise_power_lower` | Same as the verified lower Clopper–Pearson bound. |

## Limits of this review

- F1: the search for undercoverage covered two-point laws exactly (at n = 100,000 only event probabilities up to about 0.03) and one skewed mixture by simulation, not all laws on [0, 1].
- F6: one test problem (normal tail, z = 4, 8,000 runs). The ratios at 0.998 carry a relative error of roughly 10–20 %.
- The LP grids contain the points 0, eps, eps+, p and p+; the CBI grids also have random points, the carry-over grids a few fixed ones.
- Use of these functions in `rx1/process` was not reviewed.
