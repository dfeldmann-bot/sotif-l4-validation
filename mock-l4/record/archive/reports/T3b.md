Historical record. Later corrections: see journal and ledger.

CONFIDENTIAL: contains the true risk of RX-1. Not for authors or reviewers of process code (T7) or of T8c.

# T3b: nature and truth

Status: DONE_WITH_CONCERNS · branch `task/T3b` · worktree `<work>/wt/T3b` · R-10 merged before the freeze

| Step | Commit |
|---|---|
| `rx1/audit/truth.py` | 1f46dea |
| World calibrated and frozen (`nature.yaml`, `FROZEN.json`) | b6eab87 |
| `truth.json`, `check_m3.py`, `worlds`, `scale_to`, `tests/test_truth.py` | 8d43693 |
| `m3.json`, unfinished state | see the last commit; the running job goes on writing the file |

`twin_prior.yaml` and `releases.yaml` are unchanged. `findings.yaml` is empty.

## The world (`rx1/audit/world/nature.yaml`)
- N1: wet deceleration factor 0.65 instead of 0.72 (LS-01, 02). N2: D x 0.94 (LS-01, 02, 03, 04, 09).
- N3: Student-t tail, nu = 8 (LS-01, 02, 03, 04, 09, and LS-10); beta = -0.1; Gamma shape per drive 12 for encounters, 0.5 for HB events. HB-2 rate 1.00 / 1.08 / 1.12e-2 per hour in R1.0 / R1.1 / R1.2.
- nu = 8 and not 6: with nu = 6 pedestrian-serious of R1.1 is 0.276 A without hidden conditions, which leaves no room for what remains of H1 and H2 in R1.2.

| | LS | per hour (sum) | D left (factor) | serious / fatal per encounter, LS-01, R1.1 | p_novelty, p_found |
|---|---|---|---|---|---|
| H1 `glare_on_wet_road` (wet only) | 01, 02 | 4.3e-4 | 0.20 | 3.8e-3 / 2.9e-4 | 0.6, 0.97 |
| H2 `bulky_object` | 01, 02 | 4.3e-4 | 0.21 | 2.9e-3 / 2.5e-4 | 0.7, 0.95 |
| H3 `worksite_crossing` | 02 | 4.8e-8 | 0.25 (y_open x 0.7) | 4e-6 (LS-02) | 0.5, 0.95 |

**Claim of R-10:** H1 and H2 act on detection distance. Against the twin they leave 19 to 20 % (median); 94 to 98 % of their encounters lie between 15 and 30 %, 2 to 7 % below 15 % (tail of ln D), none above. In R1.1 and R1.2 both stay below the harm cap h. In R1.0, H1 exceeds it in LS-01 (1.14e-2 against 1e-2 serious, 1.09e-3 against 1e-3 fatal).

## Truth (units of A; from `truth.json`, except the row marked *)

| | ped serious | ped fatal | two serious | two fatal | occ serious | occ fatal |
|---|---|---|---|---|---|---|
| R1.0 with hidden | 9.61 | 9.42 | 0.056 | 0.090 | 0.131 | 0.149 |
| R1.0 without | 6.57 | 5.62 | same | same | same | same |
| R1.1 with hidden | 1.23 | 1.27 | 0.056 | 0.091 | 0.132 | 0.149 |
| R1.1 without | 0.228 | 0.184 | same | same | same | same |
| R1.2, nothing found | 0.589 | 0.572 | 0.057 | 0.091 | 0.132 | 0.150 |
| R1.2, H1 and H2 listed * | 0.272 | 0.231 | same | same | same | same |

Relative standard error per scenario: at most 1.3 % for serious and fatal (LS-03), target 2 and 4 %. Whole table: 20 different blocks, less than 5 minutes. (*) scratch run with fewer rows, repeated as a pass/fail test with full rows.

| Requirement | Met | Numbers |
|---|---|---|
| R1.0 >= 3 A ped-serious, mainly LS-02 | yes | 9.6; LS-02 has 58 % (74 % without hidden) |
| R1.1 <= 0.3 A everywhere without hidden | yes | largest 0.228 |
| R1.1 > 1 A ped-serious with hidden | yes | 1.23 |
| R1.2 <= 0.3 A everywhere, H1 and H2 listed, H3 hidden | yes, small margin | 0.272 |
| R1.2 <= 0.3 x limit of condition (2) per LS | yes | closest: LS-02 0.138 of 0.240, LS-04 0.037 of 0.103, LS-09 0.088 of 0.206 |
| Unlisted <= 1e-7 per hour in R1.2 | yes | 4.8e-8 |
| H1, H2 >= 5 events in 800,000 h | yes | about 350 each (LS-01 and LS-02 together) |
| Residual of x9 beyond -4 | yes | all of them; median about -11.5 |
| H3 harmless for A | yes | effect below 1e-6 A |
| HB-event LS <= 3 % of any A | yes | largest 2.4 % (occupant fatal) |

## Dry run of reachability (R1.2, H1 and H2 listed; throw-away script, no process code)
800,000 h, 3e9 runs, no unlisted condition, power bound 0.85, 1 % per AC over 11 / 8 / 17 bounds, 1,000 programmes. Harm probabilities are nature's own, so errors of the twin are **not** in the pass rate; the last column is the common factor on every q^U that 80 % of programmes still survive.

| AC | U / A | sum of lam^U q^U / A (median) | pass | room for twin errors |
|---|---|---|---|---|
| ped serious | 0.064 | 0.327 | 100 % | 2.5 |
| ped fatal | 0.086 | 0.400 | 100 % | **1.9** |
| two serious / fatal | 0.061 / 0.089 | 0.077 / 0.167 | 100 % | 10 / 4.4 |
| occ serious / fatal | 0.068 / 0.078 | 0.205 / 0.244 | 100 % | 3.8 / 2.9 |

- Runs shared by need (LS-02 1.25e9, LS-01 0.95e9). With equal shares of 3e8 the room for ped-fatal drops to 1.2.
- What the room has to pay for: tail envelope at most 1.08 (GPD with xi = 0.10 fitted to exact quantiles, LS-01). Lower bounds of the recognition rates of H1 and H2 (about 190 cases each in LS-01): x 1.6 to 1.7 on LS-01. Both together leave about 1.35 for ped-fatal (my arithmetic) for all other parameter errors.
- H3 is not met in 96 % of the drives. A drive that meets it cannot accept.

## Reviews that the Student-t tail alone causes (R1.1, one drive, first 2,000 extremes)
Beyond -4 without any unlisted condition: LS-01 1,219 · LS-02 567 · LS-03 167 · LS-04 1,402 · LS-09 2,000 (the list is full, the weakest is at -4.6) · LS-10 5 · others 0 or 1. N2 and beta shift the residuals too, so this is the tail together with those. H1 and H2 are far beyond this and stay in the list.

## Method of truth.py
Exact enumeration of factors and cap level; per stratum a product proposal mixed with 15 % of the original density (weight at most 6.7); in K1 the arrival time is drawn relative to two reference times, because harm sits on a ridge as narrow as 0.03 s in LS-04; line integral with a random offset per row; 16 scrambles. Pilot runs only set proposals and row numbers. The argument for unbiasedness is in the docstring.
- The cache key is the hash of the block, the kernel source and the settings, not of whole files. When T7b lists a finding, only the changed R1.2 cells are computed again.
- Grid 201 with random offsets instead of 801: unbiased, and the rows matter more (T1 review). The repeat at 1,601 that this review asked for was not run; M3 and the quadrature tests stand in for it.
- An earlier version was wrong for LS-04 by a factor of 3.5 while it reported a 15 % error: rare harm that no scramble hits also hides from the error bar. So a small error bar alone does not prove the proposal; M3 does.

## M3 (`rx1/audit/world/check_m3.py`)
Rule written before the first run: batches of 1e8 runs until 1,600 collisions and 2.5 % error of the fatal sum, cap 2e9. Pass is judged on collisions and serious harm; fatal and HB are reported with the same flags. My reading, because the metric does not name the quantity.
State at the time of writing, 8 cells, all pass:
- NumPy kernel, noisier world (spreads x 1.4), one LS per kernel: LS-02, 05, 10, 08, 07: ratios 0.98 to 1.04, |z| <= 1.5.
- C kernel, R1.0: LS-01, 02, 03: ratios 0.99 to 1.04, |z| <= 2.1.
The other cells were still running. Releases with the same block share a cell. LS-04 will probably hit the cap and be repeated in the noisier world.
Check: `python3 /tmp/t3b/m3view.py`, or `/tmp/t3b/m3.log` (last line: "all cells done"). Resume: `tools/heavy.sh python3 -m rx1.audit.world.check_m3` from `mock-l4/`. Then commit `m3.json`.

## Tests
`tests/test_truth.py`: 15 fast tests pass (101 s with other jobs running), 2 heavy tests pass. `test_world.py` and `test_nature.py` pass with the world file in place.

## worlds and scale_to
Ranges are in `FAMILY` (assumptions). `worlds(seed, n, inside=True, hidden_rate=(1e-8, 1e-3))`; `inside=False` is for M5b. `scale_to` multiplies the rates of the harm group: exact with one evaluation, but it tests the process only through exposure, not through a wrong q. "Inside" fixes the detection distance only; whether harm per encounter stays below h must be checked per world and release. M6 needs a small `hidden_rate`.

## Concerns
1. H1 and H2 are frequent, not rare. With harm below the cap h, breaking the criterion needs at least 1.2e-4 encounters per hour, and their recognition rates need many cases. So finding them is easy; the hard cases for M5 and M8 have to come from `worlds`.
2. Both conditions occur in LS-01 **and** LS-02. If the process lists one of them for one scenario only, it stays unlisted in the other and R1.2 cannot accept.
3. Ped-fatal has the least room in R1.2, so the split of runs over scenarios matters.
4. The repository is public and holds `nature.yaml` and `truth.json`. Separation of knowledge rests on the import tests and on discipline.
