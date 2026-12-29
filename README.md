# SOTIF from criterion to release

What does it take to close ISO 21448 (SOTIF) for one Level 4 system, and how would you know that the answer is right? This repository contains a worked example, a knowledge base of the alternatives, and a course.

| Start here | |
|---|---|
| [`mock-l4/`](mock-l4/README.md) | **RX-1, a fictional robotaxi whose true risk is known.** The whole SOTIF work is done on it in nine stages, from design to field. Field operation was only rehearsed by calculation, and 27 of 59 tests need hardware or people and were not run. The process never sees the truth; afterwards every verdict is compared with it |
| [`mock-l4/SCORECARD.md`](mock-l4/SCORECARD.md) | Is SOTIF closed for RX-1? 14 metrics (15 rows) with thresholds that were fixed before the first result: met, missed, and why |
| [`mock-l4/site/index.html`](mock-l4/site/index.html) | The example on one page, with pictures |
| [`mock-l4/site/sotif-map.html`](mock-l4/site/sotif-map.html) | Every route to a SOTIF argument: what it assumes, when it breaks, how it did against the truth of this one world |
| [`mock-l4/site/journal.html`](mock-l4/site/journal.html) | What the build taught: questions, answers, errors and surprises, each with what to take care of in a real project. Text: [`mock-l4/record/`](mock-l4/record/README.md) |
| [`mock-l4/REPRODUCE.md`](mock-l4/REPRODUCE.md) | How to repeat it exactly, and what the same work on a real system needs before each stage |
| [`knowledge/`](knowledge/README.md) | 115 sources with their reading status, routes per process step, 23 contradictions between sources, corrections to our own documents |

The three pages under `site/` are HTML files, and GitHub shows only their source. Download the repository (Code → Download ZIP) and open them in a browser.

**The result in short.** By its own definition RX-1 is *not* closed: three of four conditions fail. The process accepted no unsafe release: 0 of 80 independent sets of test drives per criterion, so at most 3.7 % at 95 % confidence, and 0 of 16 to 18 for hidden conditions outside the claimed size, at most 15 to 17 %. But it did not accept the safe release R1.2 either (0 of 60 programmes). One of its rules asks for data in rare combinations of conditions that a drive of this length does not deliver. What that means, which metrics are missed and what to do differently in a real project stands in [`mock-l4/README.md`](mock-l4/README.md), the scorecard and the learning record.

This repository starts with the finished state. Commit marks in the ledger, the scorecard and the learning record belong to the working history of the build.

**Read this first.** RX-1, Musterstadt and all their numbers are invented. Rates are 100 times larger than realistic, so that a rare harm can be counted: the 800,000 h of driving in the example are 80 million hours at a realistic scale, which nobody drives before a release. Reviews were done by AI agents. No human assessor has looked at the example. "Closed for RX-1" means that a stated argument holds in a world where it can be checked. It does not mean that SOTIF is solved for a real vehicle.

### Course and reference documents

| Path | What it is |
|---|---|
| `index.html` | Course overview and syllabus (8 lessons planned) |
| `lessons/` | Interactive lessons (open in a browser). Lesson 1: acceptance criterion → validation target |
| `reference/` | Printable reference sheets (validation-target formulas, χ² factor table, assumption checklist) |
| `assets/` | Shared stylesheet, quiz engine, validation-target calculator |
| `tools/build_workbook.py` → `tools/sotif_validation_targets.xlsx` | Every lesson 1 calculation as live Excel formulas |
| `tools/make_equations_html.py` | Renders all validation-target equations (MathJax) with worked numbers; takes your inputs as CLI flags |
| `tools/ub_sim.py` + `tools/build_ub_example.py` → `tools/unintended_braking_risk_example.xlsx` | Worked example: one validation target (MAIS2+ rear-end injury from unintended braking) over 100 logical scenarios and 1,000 importance-sampled concrete scenarios (Gaussian-copula parameters): exposure × HB rate × P(collision\|HB) × P(injury), with point, Bonferroni and Bayesian bounds, per-cell evidence targets, and a live copula sheet |
| `docs/*.html` | **Rendered docs with formulas and plots** (open in a browser): 01–04 background, `05-unintended-braking-report.html` (visual report of the 1,000-scenario workbook), `06-scaling-to-acc-and-robotaxi.html` (outlook). `07-scenario-database-and-completeness.html`: L4 V&V strategy, scenario database and data pipeline, automatic scenario identification, ODD-tag granularity, completeness arguments, OpenLABEL vs ISO 34504. Rebuild with `python3 tools/build_docs_html.py` |
| `docs/08-risk-budget-split.md` (+ `08-budget-tree.png`) | How to split an acceptance criterion over scenarios: equal protection per encounter, reserves, QRN budget condition. The split never depends on what a test costs (revision of 2 Nov 2026) |
| `docs/09-risk-budget-map.html` | Visual explainer: severity-class acceptance criteria shared by hazardous events, split into one validation target per hazardous behaviour (HB → HE → AC map, binding class, solved example) |
| `docs/10-validation-path.html` | Paper-style note: the equations from acceptance criteria to budget split, test hours and simulation runs, and why the decomposition (not importance sampling) reduces driving |
| `docs/11-feasibility-at-scale.html` | Feasibility of all proposed methods at L4 scale: five scaling laws, worked numbers for a large hazard analysis, verdict table (figure from `tools/gen_scaling_figs.py`) |
| `docs/13-validation-atlas.html` | One page from vehicle strategy to sensor tests and equations |
| `docs/14-robotaxi-crosswalk-example.html` + `tools/sotif_validation_workbook.py` | One mock hazardous event worked through from HARA to encounters, runs and hours; the script recomputes every number |
| [`docs/15-bayesian-network-case-study.ipynb`](docs/15-bayesian-network-case-study.ipynb) (+ `.html` with folded code) | **Case study: residual risk with a Bayesian network.** Evidence for each node, simulation, four examples, 240 scenarios, monitoring, a strict check with the rules of RX-1 and a test against its known truth. Published data where it exists: injury curves, crash statistics, 297 recorded cut-ins, joint misses of camera and lidar. Each number carries a source mark. `tools/bn_case_study.py` repeats and checks it |
| `docs/16-risk-simulation-explained.html` | Interactive page: one encounter step by step, then thousands, importance sampling, uncertainty (open in a browser) |
| `docs/12-literature-review.md` | Full-text analyses of 2023–2026 literature on acceptance criteria, validation targets, rare-event and injury-risk estimation |
| `docs/01-scenario-based-risk.md` | From scenario evaluations to residual risk: estimator, importance weights, relation to validation targets, parameterisation, sources of each conditional probability |
| `docs/02-field-data-and-spis.md` | What to collect in field testing, statistics to compute, leading/lagging SPIs with an example SPI register |
| `docs/03-gaussian-copula.md` | Gaussian copula for scenario parameters: sampling, density for IS weights, fitting, limits |
| `docs/04-how-the-concrete-scenarios-were-generated.md` | Exact method behind the 1,000 made-up concrete scenarios: distributions f and q, copula sampling, kinematic model, importance weights, checks |
| `report/sotif_residual_risk_report.pdf` (+ `.tex`, `figures/`, `_latex.zip`) | 31-page LaTeX report: the full residual-risk argument with pinpoint citations (section, page). Figures and numbers from `tools/gen_report_figs.py` |
| `report/VERIFICATION.md` | Audit log: corrections made, equation audit against post-2022 literature, and references whose location is still unverified |
| `tools/check_equations.py` | 15 numeric checks of the core equations (χ² factor, Poisson/Jeffreys bounds, allocation rule, copula identities, IS estimator, missing-mass bound); reads the workbook totals |
| `MISSION.md`, `RESOURCES.md`, `NOTES.md` | What the course teaches, curated sources, change log |

## Running the tools

```bash
cd tools
python3 make_equations_html.py --A_H 1e-8 --C 0.99 --k 1 -o my_targets.html   # stdlib only
python3 build_workbook.py                                                     # needs openpyxl
python3 build_ub_example.py                                                   # needs numpy, openpyxl
python3 build_docs_html.py                                                    # docs/*.html, needs numpy, matplotlib
python3 check_equations.py                                                    # numeric equation checks
python3 bn_case_study.py check                                                # runs docs/15 again and compares all numbers; needs jupyter (nbconvert, ipykernel)
python3 bn_case_study.py rx1                                                  # docs/15 against the kernels of RX-1; needs nbformat, scipy, matplotlib, pyyaml
python3 gen_report_figs.py && (cd ../report && xelatex sotif_residual_risk_report.tex)
```

The workbooks are written by openpyxl without cached values. Excel recalculates them when opened; for LibreOffice, use *Data → Calculate → Recalculate Hard*.

## Important

**All numbers in the examples are synthetic and illustrative**, except the published data in docs/15, which are marked there. The examples demonstrate the calculation chain and describe no real system. Equation corrections (ESS vs relative SE, confidence transfer) are logged in `report/VERIFICATION.md`. Splitting a risk budget by test cost was withdrawn as a recommendation on 2 November 2026. Errors found in December 2026 are listed in `knowledge/corrections.yaml` and corrected in the documents; the PDF report was rebuilt on 24 December 2026. ISO 21448 is named as a whole, without places. ISO/TS 5083 and UL 4600 references are taken from the secondary sources named with them.

Rights of others (standards, papers, fonts): [`THIRD-PARTY.md`](THIRD-PARTY.md).

## Key sources

- ISO 21448:2022, *Road vehicles — Safety of the intended functionality*
- Putze et al. (2023), *On Quantification for SOTIF Validation of Automated Driving Systems*, arXiv:2304.10170
- Betschinske et al. (2025), *Towards more efficient quantitative safety validation of residual risk…*, arXiv:2506.10363
- Kalra & Paddock (2016), *Driving to Safety*, RAND RR-1478
- Schaller et al. (2026), *Discover Artificial Intelligence* 6:1172
- Post-2022 methods: Ramdas et al. (2023) anytime-valid inference, arXiv:2210.01948; Feng et al. (2023) *Nature* 615:620; Delecki et al. (2024) arXiv:2412.02154; Moss et al. arXiv:2305.02449; Kusano et al. (2025) arXiv:2505.01515
- de Gelder (2022), *Safety assessment of automated vehicles using real-world driving scenarios*, PhD thesis, TU Delft
