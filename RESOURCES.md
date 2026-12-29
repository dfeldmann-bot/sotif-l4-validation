# SOTIF Risk Quantification & Validation Resources

## Knowledge

- Standard: ISO 21448:2022 *Road vehicles — Safety of the intended functionality*. https://www.iso.org/standard/77490.html
  The standard itself. A licensed copy is needed.
- Standard: ISO/TS 5083:2025 *Safety for automated driving systems — Design, verification and validation*. Preview: https://webstore.ansi.org/preview-pages/ISO/preview_ISO+TS+5083-2025.pdf
  The ADS-level complement to 21448 (positive risk balance, L3+). Use for: how L4 acceptance criteria are framed beyond SOTIF.
- [Putze, Westhofen, Koopmann, Böde, Neurohr (DLR), "On Quantification for SOTIF Validation of Automated Driving Systems", arXiv:2304.10170 (2023)](https://arxiv.org/abs/2304.10170)
  Rigorous critique of the usual decomposition: notation, missing aggregation, system-dependence of field-data factors; Bonferroni bound over (trigger, behaviour, event) triples. Use for: lessons 1 and 3.
- [Betschinske et al., "Towards more efficient quantitative safety validation of residual risk for assisted and automated driving", arXiv:2506.10363 (2025)](https://arxiv.org/abs/2506.10363)
  Survey of every route for reducing the validation effort (decomposition, SPRT, Bayesian, importance sampling, EVA, SBT), with the base model written out as a hypothesis test. Use for: lessons 1–3, 6.
- [Kalra & Paddock, *Driving to Safety*, RAND RR-1478-RC (2016)](https://www.rand.org/pubs/research_reports/RR1478.html)
  The canonical "275 million failure-free miles" calculation. Use for: the feasibility argument against pure mileage testing.
- [Wachenfeld & Winner, "The Release of Autonomous Vehicles", in Maurer et al. (eds.), *Autonomous Driving* (Springer, open access, 2016)](https://doi.org/10.1007/978-3-662-48847-8)
  The "approval trap" argument and the distance needed relative to human benchmarks. Use for: background for lessons 1–2.
- [Warg et al., "The Quantitative Risk Norm — A Proposed Tailoring of HARA for ADS", DSN-W 2020](https://www.es.mdu.se/publications/5963-The_Quantitative_Risk_Norm___A_Proposed_Tailoring_of_HARA_for_ADS)
  Acceptance criteria as frequency budgets per incident type. Use for: lesson 3 (allocation).
- [de Gelder et al. (TNO / TU Delft), scenario-based quantitative risk estimation with importance sampling](https://publications.tno.nl/publication/34640947/oPUmb7/gelder-2022-safety.pdf)
  Data-driven scenario parameter distributions and risk estimates. Use for: lessons 4–6.
- Reich, *SINADRA: Situation-Aware Dynamic Risk Assessment for Safe and Permissive Autonomous Systems*, Dr.-Ing. thesis, RPTU Kaiserslautern-Landau / Fraunhofer IESE (2026).
  SEM → CBCT → BN chain; §2.5 survey of risk-based runtime approaches (QRN, µODDs, DRM); §5.2.5 intent-weighted risk aggregation. Use for: lesson 7.
- [Schaller et al., "Addressing SOTIF with a runtime monitor ensemble for AI-based perception systems", *Discover Artificial Intelligence* 6:1172 (2026)](https://doi.org/10.1007/s44163-026-02186-z)
  Maps a monitor ensemble onto the SOTIF work; monitors as proxy evidence when 10⁻⁹/h targets are untestable. Use for: lessons 1 (motivation) and 7.

### Added 2026-10-27 (post-2022 methods; verification)
- Ramdas, Grünwald, Vovk, Shafer (2023). *Game-theoretic statistics and safe anytime-valid inference*. Statistical Science 38(4). arXiv:2210.01948. Use for: continuous field monitoring with valid error control at any stopping time.
- Feng et al. (2023). *Dense reinforcement learning for safety validation of autonomous vehicles*. Nature 615:620–627. Use for: accelerated testing of rare events.
- Delecki, Katz, Kochenderfer (2024). State-dependent importance sampling proposals. arXiv:2412.02154. Use for: adaptive IS in sequential scenarios.
- Moss et al. (2023/24). *Bayesian safety validation for failure probability estimation of black-box systems*. arXiv:2305.02449.
- Kusano et al. (2024; 2025). Rider-only crash rates vs aligned human benchmarks. arXiv:2312.12675; arXiv:2505.01515. Use for: lagging SPIs and acceptance criteria.
- Berend & Kontorovich. *On the concentration of the missing mass*. arXiv:1210.3248. Use for: upper bound on the probability of unseen scenario types.
- Glasmacher et al., completeness argumentation for scenario catalogues; de Gelder et al. (2024), scenario coverage metrics; ASAM OpenLABEL 1.0; ISO 34504:2024 scenario tags. Use for: doc 07.

### Added 2026-12-29 (Bayesian network case study, docs/15)
- Werling, Faller, Betz, Straub (2025), arXiv:2503.20544, Sec. 3 and 6. Bayesian network for one hazard scenario, evidence for each node, simulation. Use for: docs/15, lessons 4 to 7. Ex. 6.13 prints 1/1002 as about 1.0e-4; correct is 1.0e-3.
- de Gelder et al. (2021). [Risk Quantification for Automated Driving Systems in Real-World Driving Scenarios](https://doi.org/10.1109/ACCESS.2021.3136585), with [recorded scenarios](https://github.com/ErwindeGelder/ScenarioRiskQuantification) (MIT License). Use for: real cut-ins, mostly above 60 km/h.
- Cao, Jaber, Yuan, Abdelmoniem (2026). [Mining Cross-Modal Perception Gaps in Autonomous Driving](https://arxiv.org/abs/2610.16906). arXiv:2610.16906. Use for: how often camera and lidar miss the same object. Research software, single images.
- Lubbe, Wu, Jeppsson (2022). [Safe speeds](https://doi.org/10.55329/vfma7555). Use for: injury curve for pedestrians.
- [Unfallverhütungsbericht Straßenverkehr 2022/2023](https://dserver.bundestag.de/btd/20/149/2014950.pdf). Use for: share of MAIS 3+ in the seriously injured, 21 to 24 %.
- Blossey, Faller (2024). [Explainable Statistical Evaluation of an Automated Driving System Functionality](https://safe-intelligence.fraunhofer.de/en/articles/safetronic-2024-explainable-statistical-evaluation-of-an-ads-functionality), web article. Use for: human reference per hour on German motorways.

### Added 2026-10-30 (risk budget split, validation targets, rare-event methods)
Full-text analyses with section numbers and key figures: `docs/12-literature-review.md`. Feasibility at L4 scale: `docs/11-feasibility-at-scale.html`.
Budget split and validation targets:
- Werling, Faller, Betz, Straub (2025). [Safety integrity framework for automated driving](https://arxiv.org/abs/2503.20544). arXiv:2503.20544. Provisional budget per hazard scenario as fraction of the risk acceptance criterion per injury level (Sec. 2, 3.3). Use for: budget split, best single read.
- Betschinske et al. (2025). [Towards more efficient quantitative safety validation of residual risk](https://arxiv.org/abs/2506.10363). arXiv:2506.10363. Reviews approaches for reducing field testing; none fully replaces it. Use for: limits of the "IS saves driving" argument.
- Putze (2023). [Towards a Quantitative SOTIF Validation](https://elib.dlr.de/197126/1/2023-09-07-Towards_a_Quantitative_SOTIF_Validation.pdf). Hi-Drive summer school slides; visual companion to Putze et al. 2023.
- Wang, Zhao, Yu, Zhang (2025). [Decomposition and Quantification of SOTIF Requirements for Perception](https://arxiv.org/abs/2501.10097). arXiv:2501.10097. Decomposition down to perception budgets with Shapley allocation. Use the method, not the numbers (an automated review flagged unmet targets).

Acceptance criteria and release decisions:
- Kröger (2025). [How safe should automated vehicles be?](https://www.sciencedirect.com/science/article/abs/pii/S3050475925001095). *Next Research* 2:100238. Proposes ~3·10⁻⁹ fatalities/h and ~4·10⁻⁸ fatalities or serious injuries/h. Use for: justifying A_H per severity.
- Paterson et al. (2025). [Determining Absence of Unreasonable Risk](https://arxiv.org/abs/2505.09880). arXiv:2505.09880. Twelve release acceptance criteria and governance; no numbers.

Severity and rare-event estimation:
- Wang (2022). [MAIS(05/08) Injury Probability Curves as Functions of Delta V](https://crashstats.nhtsa.dot.gov/Api/Public/Publication/813219). NHTSA DOT HS 813 219, Table 1-1 p. 2. Logistic coefficients per MAIS level for all, frontal and rear-end crashes. Use for: P_S|C.
- Gyllenhammar, Åsljung, Khorsand Vakilzadeh, Rodrigues de Campos (2025). [Efficient Injury Risk Assessment for ADS Using Subset Simulation](https://maggyl.github.io/publications/sus-severity). SAFECOMP 2025. Several injury levels at once, >1000× fewer samples than Monte Carlo. Use for: alternative to IS for P_S|C.
- de Gelder, Buermann, Op den Camp (2025). [Normalizing Flows vs. KDE for ADS risk](https://arxiv.org/abs/2507.22429). arXiv:2507.22429. Use for: estimating f for IS weights.
- Qian et al. (2026). [Test case sampling optimization for safety validation of ADS](https://www.nature.com/articles/s41467-026-69675-8). *Nature Communications* 17:3114. 118 test cases from ~300,000 SHRP2 segments preserving the long tail.
- de Gelder, Op den Camp (2024). [How (not) to parameterize scenarios](https://arxiv.org/abs/2409.01117). IEEE IAVVC 2024. Parameterization changes simulation outcomes.
- Op den Camp, de Gelder (2025). [Operationalization of Scenario-Based Safety Assessment](https://arxiv.org/abs/2507.22433). arXiv:2507.22433. NATM with a scenario database.

Perception evidence per triggering condition:
- Patel, Jung (2026). [Uncertainty Evaluation ... Applicability of Performance Targets Across Triggering Conditions in ML-Based LiDAR Object Detection](https://arxiv.org/abs/2610.35092). arXiv:2610.35092. A performance target met under one condition is evidence under another only after a test there; the independent unit is the recorded sequence, not the frame; minimum units per condition from the zero-failure bound (Sec. 3.5, Eq. 5). Use for: evidence per trigger context (doc 08, doc 10 Eq. 7).

## Wisdom (Communities)

- [Safety-Critical Systems Club (SCSC), Safety of Autonomous Systems Working Group](https://scsc.uk)
  UK practitioner community with active autonomy WGs and seminars. Use for: critiques of safety arguments.
- [The systemsafety mailing list (Bielefeld)](https://lists.techfak.uni-bielefeld.de/mailman/listinfo/systemsafety)
  Long-running, blunt expert list (Ladkin, Koopman, Thomas and others). Use for: stress-testing statistical claims.
- DIN NA 052 mirror committee for ISO TC22/SC32/WG8 (SOTIF / ISO/TS 5083 work)
  Use for: hearing how the next edition of 21448 is likely to treat quantification.
- Conferences: SAFECOMP + WAISE workshop; IEEE IV.

## Gaps
- Copula-based scenario modelling in the AV context: a good tutorial-grade source is still needed (search before lesson 5). Interim: Joe (2014), *Dependence Modeling with Copulas*; doc 03.
