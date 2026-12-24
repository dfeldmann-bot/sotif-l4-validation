# What this course teaches: quantitative risk calculation and validation under SOTIF (ISO 21448)

The course follows the chain from an acceptance criterion to validation targets to evidence, including scenario databases and runtime risk models as sources of evidence.

## After working through it, a reader can
- Derive a validation target from an acceptance criterion and state every assumption it rests on (Poisson, representativeness, aggregation, confidence semantics).
- Decompose a global acceptance criterion across hazardous behaviours, triggering conditions and scenarios, with the aggregation bound written down.
- Compute total residual risk and per-scenario contributions from a scenario database (exposure × conditional harm), including dependent parameters (copulas) and rare-event estimation (importance sampling).
- Explain how runtime risk models (SINADRA CBCTs / Bayesian networks, monitor ensembles) feed the residual-risk argument, and where they cannot.
- Defend or attack each of the above in front of an assessor or peer reviewer.

## Assumed knowledge
ISO 26262 and ISO 21448 at clause level, HARA and the general concepts. The mathematics is written compactly; the effort goes into applied statistics and SOTIF-specific quantification.

## Anchor documents
Reich, *SINADRA* (PhD thesis, RPTU 2026); Schaller et al., *Addressing SOTIF with a runtime monitor ensemble…* (Discover AI 2026).

## Out of scope
- ISO 26262 random hardware metrics (PMHF, SPFM/LFM).
- Cybersecurity (ISO/SAE 21434).
- Perception-model training techniques beyond what is needed for risk evidence.
