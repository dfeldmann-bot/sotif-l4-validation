# RX-1: SOTIF for one fictional Level 4 system, checked against the truth

RX-1 is an invented robotaxi in an invented town. Its world is a set of closed formulas, so its true risk can be computed. A safety process works through ISO 21448 in nine stages, from design to field, without seeing that truth, and decides about three releases. Then an audit compares every decision with the truth.

**Scale.** Rates are 100 times larger than realistic. 800,000 h in the example are 80 million hours at a realistic scale. Nobody drives that before a release: at a real scale the same argument has to rest on staged release, monitoring and conditions, or on assumptions that are named as such.

## What "closed" means here

Four things, all of them checkable ([SPEC.md](SPEC.md), section 1):

1. The argument is complete: every hazard is linked to a criterion, scenarios, tests, evidence and a claim.
2. The verdicts are true: unsafe releases are rejected, safe ones are accepted, with known error rates.
3. Mistakes are caught: planted defects are found by the standard checks.
4. The limits are numbers, not sentences.

**The result: not closed.** Points 1, 2 and 4 fail, point 3 holds.

- **No unsafe release was accepted:** 0 of 80 independent sets of test drives per criterion, so at most 3.7 % at 95 % confidence. For hidden conditions outside the claimed size it is 0 of 16 to 18, at most 15 to 17 %. Both assume that every road user is in the log and every surprise is reviewed.
- **The safe release R1.2 was not accepted either:** 0 of 60 programmes. RX-1 without its two frequent hidden conditions, at 0.3 of the limit for one group of road users, is accepted in 86 to 96 %; 24 other invented worlds in 63 to 79 % on average.
- One activity of stage 9 was only rehearsed by calculation (point 1). The predicted blind zone fits in 4 of 5 ranges (point 4).
- In the field a frequent hidden condition raises an alarm after 0.0092 expected serious harms. One as rare as the rarest here would take 38 fleet years, with almost no harm in that time.

Details: [SCORECARD.md](SCORECARD.md). Thresholds were not changed after the results.

| Release | Decision of the process | True risk, largest criterion = 1 |
|---|---|---|
| R1.0 | reject before the drive | 9.6 |
| R1.1 | reject after the drive | 1.27 |
| R1.2 | conditional | 0.27 |

### Why the safe R1.2 is only `conditional`

1. All six bounds on risk are below 0.9 of their limits; the largest is 0.81. No check failed.
2. One named condition is open (TEST-101), and it alone decides the outcome. It asks for at least 30 recorded encounters in every combination of conditions that matters. In LS-01 thinner combinations carry 33 % of the failure probability, and 10 % are allowed. They contain the two conditions that the drive of R1.1 found.
3. An open condition leads to `conditional`, never to `accept`. It would close at roughly 15 to 20 times the hours. The plan allowed a test of these combinations on the proving ground; nobody used it. Without this rule R1.2 would be accepted in 69 % of the drives, still below the 80 % that were asked for.
4. The recommendation for release is a second result with its own list (27 tests that the mock does not run, decisions of a safety manager, a human assessor). Here it can never be better than `conditional`.

**Two doubts about the number 0.81. They did not cause the outcome:**

| Assumption | If it is wrong | Bound for fatal harm to pedestrians, limit 0.9 |
|---|---|---|
| AS-02: harm from a hidden condition has a cap. It broke once in the drive of R1.1 | value for blind detection | 1.03 |
| DF-05: recognition of wet road or hidden places does not fail together with detection | both fail together | 3.5 |

### What a true verdict here does not show

The real world and the simulator of RX-1 share the same equations. Only parameters and hidden conditions differ. So true verdicts show that the statistics are consistent. They do not show that the approach finds what a real team did not think of. Of the unknown scenarios of stage 7, RX-1 tests one kind only: unlisted conditions in known scenario types. New scenario types are excluded by stipulation.

## Find your way

| You want to | Go to |
|---|---|
| see it on one page (GitHub shows only the source: download the repository and open the file in a browser) | [site/index.html](site/index.html) |
| compare methods | [site/sotif-map.html](site/sotif-map.html), data in [routes.json](evidence/audit/routes.json) |
| learn from the build | [site/journal.html](site/journal.html): every question, decision, error and surprise; text in [record/](record/README.md) |
| repeat it, or do it for a real system | [REPRODUCE.md](REPRODUCE.md) |
| read the safety work | [workproducts/](workproducts/): one or two YAML files per stage, from the ODD to field monitoring |
| know the rules that were fixed before the first result | [SPEC.md](SPEC.md) |
| know what was changed on the way, and why | [LEDGER.md](LEDGER.md): rulings with dates |
| follow a number | `evidence/<release>/<step>.json`: seed, input hashes, counts, result, assumptions |
| use the method on your own system | replace `workproducts/`, the logs and the kernels; keep `rx1/process/` and `rx1/stats/` |

## How the parts are separated

| Part | Knows the truth | Content |
|---|---|---|
| `workproducts/` | no | what the team writes |
| `rx1/process/` | no | what the team computes: plan, credibility of the simulation, known and unknown scenarios, verdict, operation, checks |
| `rx1/stats/` | no | bounds with stated validity; every wrong version tried fails a test |
| `rx1/kernels.c`, `rx1/kernels_ref.py` | no | five encounter models, written twice by different authors |
| `rx1/nature.py` | door | the only way from the process to the world: a drive and a proving ground |
| `rx1/audit/` | yes | the frozen world, the truth, operating characteristics, alternative routes, planted defects |

## Run it

Needs Linux, Python 3.12 or later, gcc and the packages in [requirements-lock.txt](requirements-lock.txt). Two cores are enough. Details: [REPRODUCE.md](REPRODUCE.md).

```bash
make test          # fast tests
make verify        # recompute all bounds and verdicts from the stored counts, repeat a tenth of the simulation
make verify-full   # the whole programme once more, about 1 hour; every value must agree
python3 -m rx1.trace   # is every link of the argument closed?
```

## Who did what

Work products, code, reviews and audits were done by AI agents with separate roles; no author or reviewer of the process knew the truth, and the authors of the sealed defects and of the checks did not see each other's work. The overseer, who dispatched the work and made the rulings, did know the truth; what it learned before the official run is written down in the ledger. The independent assessor is an AI agent too. Author and assessor are the same kind of model, so shared blind spots are possible. A human assessor has not looked at it, and the release recommendation is therefore never better than `conditional`.
