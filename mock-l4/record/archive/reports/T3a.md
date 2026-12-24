Historical record. Later corrections: see journal and ledger.

# T3a: world API and numbers

Status: DONE_WITH_CONCERNS · branch `task/T3a` · worktree `<work>/wt/T3a` · scenario file v3 (R-09) and SPEC 2.6 merged

## Built
- `rx1/world.py`: `load_ls`, `merge`, `build(ls_def, release, params, policy=None)`, `line_table`, `final_x` (values before multipliers -> final variables, same rule as the kernel), `findings`, `speed_policy`, `rate`, `cluster`.
- `rx1/twin.py`: `prior`, `params(release, ls, estimates=None)`, `residuals(ls, X, F, g)` (the function that `drive` uses for `extremes`; the process can call it on the rows).
- `rx1/audit/nature_params.py`: `load_world`, `nature_params`, `nature_rates`, `cluster`, `review_texts`.
- `rx1/nature.py`: `drive`, `proving_ground`. 800,000 h (6.5 million encounters) take 4 s when the machine is idle.
- `rx1/params/`: `twin_prior.yaml`, `releases.yaml`, `findings.yaml`. Tests: `tests/test_world.py`, `tests/test_nature.py`.

## Tests
- `python3 -m pytest tests/test_world.py tests/test_nature.py --heavy`: 190 passed (12 s).
- `python3 -m pytest` (whole branch): 482 passed, 23 skipped (tests marked heavy; I did not run those of other tasks).

## Numbers (twin prior, no nature, no hidden factors), in units of A
From the script below with 1.2e7 weighted runs per block. Standard errors are at most 5 % of a value (LS-01, LS-04), else below 2 %.

| LS | P(HB) | P(coll) | serious R1.0 | fatal R1.0 | serious R1.1 | fatal R1.1 | 0.2 x limit of condition (2) | harm at a limit (R1.0) |
|---|---|---|---|---|---|---|---|---|
| LS-01 | 1.9e-5 (R1.1 6.5e-7) | 1.2e-5 | 0.346 | 0.316 | 0.011 | 0.010 | 0.200 | 7.1 % (age 3.6, y_open 2.9) |
| LS-02 | 6.1e-3 (R1.1 1.2e-3) | 2.0e-4 | 3.835 | 3.125 | 0.113 | 0.084 | 0.160 | 1.8 % |
| LS-07 | event | 6.0e-4 | 0.013 | 0.009 | same | same | 0.120 | 3.1 % (age) |
| LS-03 | 3.3e-3 | 5.5e-6 | 0.049 | 0.082 | same | same | 0.160 | 4.0 % (age) |
| LS-06 | event | 8.2e-5 | 0.008 | 0.009 | same | same | 0.320 | 1.0 % |
| LS-04 | 4.6e-6 | 4.1e-7 | 0.028 | 0.038 | same | same | 0.069 | 1.3 % |
| LS-05 | event | 4.2e-4 | 0.009 | 0.009 | same | same | 0.137 | 0.3 % |
| LS-08 | event | 2.5e-5 | 0.005 | 0.007 | same | same | 0.103 | 0.2 % |
| LS-09 | 1.4e-5 | 6.8e-6 | 0.051 | 0.054 | same | same | 0.137 | 2.9 % |
| LS-10 | event | 2.1e-4 | 0.005 | 0.006 | same | same | 0.034 | 1.1 % |

| AC | R1.0 | R1.1 | HB-event LS |
|---|---|---|---|
| pedestrian serious | **4.19** (91 % LS-02) | 0.137 | 0.013 |
| pedestrian fatal | **3.45** | 0.103 | 0.009 |
| two-wheeler serious / fatal | 0.057 / 0.092 | same | 0.008 / 0.009 |
| occupant serious / fatal | 0.098 / 0.114 | same | 0.019 / 0.022 |

R1.2 in the twin equals R1.1 (no credit for the novelty cap, findings empty).

Cross-check without importance sampling (serious, in A):

| Block | Runs | Plain Monte Carlo | Script |
|---|---|---|---|
| LS-01 R1.0 | 5e7 | 0.400 +- 0.021 | 0.346 +- 0.005 |
| LS-01 R1.0, stratified over night, wet, low contrast | 4.8e7 | 0.357 +- 0.003 | 0.346 +- 0.005 |
| LS-02 R1.0 | 3e7 | 3.90 +- 0.06 | 3.83 +- 0.02 |
| LS-02 R1.1 | 1.5e8 | 0.122 +- 0.004 | 0.113 +- 0.002 |
| LS-04 R1.0 | 3e8 | 0.028 +- 0.003 | 0.028 +- 0.001 |
| LS-07 | 2e7 | 0.0128 +- 0.0002 | 0.0129 |
| LS-09 | 5e7 | 0.050 +- 0.003 | 0.051 |

Three of the seven rows lie above the script by about two standard errors (LS-01 2.5 and 1.7, LS-02 R1.1 1.8) and none as far below, so the script may read low by a few per cent and its errors are probably a little too small. No conclusion here depends on that; the truth calculation of T3b should replace these numbers. LS-03, 05, 06, 08 and 10 were checked the same way before the last merge; since then only the lower limit of a in LS-03 and LS-10 has changed. All agreed except LS-03 (0.045 +- 0.002 against 0.050 +- 0.001). On 300,000 widened cases per checked block the C kernel and the reference kernel differ by at most 2e-12.

**Requirements of section 3:**
- Met: pedestrian-serious 3.5 to 5 A with at least 80 % from LS-02; R1.1 every AC and every LS; HB-event LS at most 3 % of any A.
- **Not reachable: "all other AC at most 0.25 A" for pedestrian-fatal.** For the pedestrian curves P(fatal) / P(serious) is at least 0.026 (5 km/h, 18 years). With 3.5 A serious, fatal is at least 1.2 A for any parameters; with plausible speeds it is 3.4 A. I read the rule as "all criteria of the other harm groups"; there it holds (at most 0.12 A).
- **Missed: P(HB-1) between 1e-5 and 1e-2 for LS-04** (4.6e-6). RX-1 clears the zone at walking speed when it brakes late (R-04), so about one HB in eleven is a collision. More HB-1 at 0.2 x limit was possible only with a speeding factor of 1.3 (51 km/h), which is hardly "clearly above the limit"; I preferred the plausible factor. LS-01 falls below 1e-5 only in R1.1.
- Harm at limits: above 5 % only LS-01 (7 %): age 18 or 95 (range of the harm curves) and y_open = 10 m (definition of "clear view"). Both are limits by definition, not artefacts.
- Combinations: LS-01 harm needs night + wet + low contrast together (one triple). LS-09 needs a wet road with two or three of night, mist, unlit queue, bend. LS-02 is spread over all factors.
- **Caps act in both directions:** 65 % of the harm of LS-02 in R1.1 (0.07 A) comes from encounters without a collision in R1.0 (same random numbers); the cap removes 3.8 A.

## Sensitivity (for T3b; larger of serious and fatal in A; my guesses for size, not nature's values)
R1.0/R1.1 for LS-01 and LS-02, one value for the others. Changes: ln D shifted, wet deceleration in LS-01 and LS-02, Student-t tail of ln D.

| change | LS-01 | LS-02 | LS-03 | LS-04 | LS-09 |
|---|---|---|---|---|---|
| twin | 0.33 / 0.011 | 3.87 / 0.119 | 0.089 | 0.033 | 0.054 |
| D x 0.94 | 0.71 / 0.023 | 3.87 / 0.119 | 0.089 | 0.033 | 0.076 |
| wet a x 0.9 | 0.78 / 0.024 | 4.90 / 0.147 | 0.089 | 0.033 | 0.054 |
| t, nu 6 | 0.49 / 0.066 | 3.88 / 0.119 | 0.086 | 0.045 | 0.072 |
| t, nu 4 | 1.09 / **0.487** | 4.00 / 0.113 | 0.094 | **0.230** | **0.306** |
| beta 0.2 / -0.2 | 0.22 / 0.006, 0.47 / 0.015 | same | 0.089 | 0.033 | 0.048, 0.061 |
| D x 0.94, a x 0.9, t nu 6 | 1.64 / 0.122 | 4.92 / 0.147 | 0.088 | 0.047 | 0.100 |
| same with nu 4 | 2.26 / **0.609** | 5.08 / 0.139 | 0.098 | **0.270** | **0.361** |

With nu >= 6 the sums of R1.1 stay below 0.3 A (about 0.28 pedestrian, 0.17 occupant). With nu = 4 they do not. A first draft with a spread of ln D of 0.2 to 0.25 failed already at nu 6, so the spread is now 0.12 to 0.14 and the factors carry the variation. The twin's own tail envelope (largest of three families) gains from the same choice.

## Decisions
1. `build` takes the policy from `releases.yaml` unless it is passed in. With a passed policy it is a pure function; routes such as "fixed cap" can use that.
2. **New optional key `p_cap` in a factor** (estimates and nature): replaces the design recognition rate, because R-09 wants a lower bound for it. Design values: map 0.99, stopped vehicle 0.97, wet road 0.97.
3. Findings: the key links nature and list, the index comes from `findings.yaml`; if nature holds another hidden condition at that index, that one moves. A finding that a world does not contain never occurs there (needed for replicate worlds), so a **typo in a key is not reported**. Without `p_cap` in the estimates the twin takes no credit for the finding's cap.
4. `finding_measure.cap` = 5.0 m/s for LS-01 to LS-04, LS-08, LS-09. `cl08_measures` has no design range for it.
5. Proving ground: a commanded factor counts as recognised if the release has a cap for it; otherwise the pairs would differ by an unlogged event. Twin side: `world.final_x(p, case, F, F & (p.p_cap > 0))`. Only LS-01 to LS-04, LS-07 and LS-09 can be staged; the others raise an error. `t_sys_real` is NaN for LS-07.
6. The same seed gives the same random numbers for every release. Drives that must be independent need different seeds.
7. LS-05 and LS-06 share the counts, but speed, deceleration and duration of the same HB-2 event are drawn separately in the two logs.
8. `reviewed` has an entry for every row of `extremes` and is a lookup. The process must use only the rows beyond its frozen level (docstring).

## Problems found elsewhere
- `cl06_scenarios`: t_arr has lo = 0 in LS-01 to LS-04, but `kernels.py` wants lo > 0. `world.build` uses 1 ms there. Either file may be changed; the code works with both.
- TC-10 (oncoming vehicle from 19.4 m/s): under the prior only about one in a thousand speeding vehicles is that fast, a handful in the whole drive. Its corner tests are fine; the drive will hardly show the region.

## Tuning script (scratch, not in the repository)
```python
"""Scratch tool, run from mock-l4/: PYTHONPATH=. python3 tune.py. Defensive mixture importance sampling over U, F, C."""
import math
import sys
import numpy as np
from rx1 import kernels, twin, world
from rx1.contracts import NFAC, NVAR, TIERS

A = {("pedestrian", "serious"): 1.6e-6, ("pedestrian", "fatal"): 1.2e-7, ("two_wheeler", "serious"): 1.6e-6,
     ("two_wheeler", "fatal"): 1.1e-7, ("occupant", "serious"): 0.8e-6, ("occupant", "fatal"): 0.7e-7}


def draw(p, n, rng, mu, s, alpha, bias):
    """U from alpha N(mu, 1) + (1 - alpha) N(0, s^2); factors with probability at least `bias`; weights correct both."""
    act = p.vtype != 0
    Z = rng.standard_normal((n, NVAR))
    U = np.where(rng.random((n, 1)) < alpha, Z + mu, np.where(act, Z * s, Z))
    q0, qa = (-0.5 * ((U - m)[:, act] ** 2).sum(1) for m in (0.0, mu))
    w = np.exp(q0) / (alpha * np.exp(qa) + (1 - alpha) * np.exp(q0 / s**2 - act.sum() * math.log(s)))
    F = np.zeros((n, NFAC), bool)
    for f in range(NFAC):
        q = np.where(F[:, p.parent[f]], p.p_on[f], p.p_off[f]) if p.parent[f] >= 0 else np.full(n, p.p_on[f])
        b = np.where((q > 0) & (q < 1), np.clip(q, np.clip(bias[f], 0.05, 0.6), 0.95), q)
        F[:, f] = rng.random(n) < b
        w *= np.where(F[:, f], q / np.where(b > 0, b, 1), (1 - q) / np.where(b < 1, 1 - b, 1))
    return U, F, w, rng.random((n, NFAC))


def estimate(blocks, n=4_000_000, seed=1, s=1.3, alpha=0.6, chunk=250_000):
    """Per block (same draws): P(HB), P(coll), q serious, q fatal, their errors, share of harm that is new against blocks[0],
    at a limit per variable, per factor."""
    lead, rng = blocks[-1], np.random.default_rng([seed, 0])
    U, F, w, R = draw(blocks[0], 1_000_000, rng, np.zeros(NVAR), 1.4, 0.0, np.full(NFAC, 0.15))
    h = w * kernels.eval_u(lead, U, F, F & (R < lead.p_cap))["p_serious"]
    mu, bias = (h[:, None] * U).sum(0) / h.sum(), (h[:, None] * F).sum(0) / h.sum()
    T = 0.0
    for k in range(n // chunk):
        U, F, w0, R = draw(blocks[0], chunk, np.random.default_rng([seed, k + 1]), mu, s, alpha, bias)
        first, rows = None, []
        for p in blocks:
            pc = np.minimum(p.p_cap, 0.8)
            C, w = F & (R < pc), w0.copy()
            for f in np.flatnonzero(p.p_cap):
                w *= np.where(F[:, f], np.where(C[:, f], p.p_cap[f] / pc[f], (1 - p.p_cap[f]) / (1 - pc[f])), 1.0)
            o = kernels.eval_u(p, U, F, C)
            first = o["coll"] if first is None else first
            x, h, hf = o["x"], w * o["p_serious"], w * o["p_fatal"]
            at = ((x <= p.lo) | (x >= p.hi)) & (p.vtype != 0)
            rows.append(np.r_[(w * o["hb"]).sum(), (w * o["coll"]).sum(), h.sum(), hf.sum(), (h * h).sum(), (hf * hf).sum(),
                              h[~first].sum(), h[at.any(1)].sum(), h @ at, h @ F])
        T = T + np.array(rows)
    N = n // chunk * chunk
    return [dict(hb=v[0] / N, coll=v[1] / N, q=v[2:4] / N, se=np.sqrt(v[4:6]) / N, new=v[6] / v[2], limit=v[7] / v[2],
                 limits=v[8:18] / v[2], factors=v[18:23] / v[2]) for v in T]


if __name__ == "__main__":
    total = {}
    for ls, d in sorted(world.load_ls().items()):
        lam, g = twin.prior(ls)["lam"], d["harm_group"]
        unit = np.array([lam / A[g, t] for t in TIERS])
        for rel, r in zip(("R1.0", "R1.1"), estimate([twin.params(x, ls) for x in ("R1.0", "R1.1")], int(float(sys.argv[1])))):
            total.setdefault((rel, g), []).append(unit * r["q"])
            print(ls, rel, f"HB {r['hb']:.1e} coll {r['coll']:.1e}", "in A:", np.round(unit * r["q"], 4), "+-", np.round(unit * r["se"], 4),
                  f"new {r['new']:.2f} at a limit {r['limit']:.3f}", np.round(r["limits"], 3), "factors", np.round(r["factors"], 2))
    for k, v in total.items():
        print(*k, np.round(np.sum(v, axis=0), 4))
```
