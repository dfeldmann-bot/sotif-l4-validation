"""RX-1 in operation (Clause 13): when do the indicators see what the release has missed? Metric M14. For the audit only: it knows the true risk.

System: R1.2 with H1 and H2 listed, H3 undetected; 100 vehicles x 4,000 h per year; the field plan and the monitor of rx1.process.operation; one log per month.
Reading of M14, fixed before the first run
  alarm         the first reviewed find of the condition (SPI-01: every single one is examined).
  hours         fleet hours. Finds are a Poisson process with rate x power, so the median is ln 2 / (rate x power); checked with the real monitor.
  harm          expected serious harms before the alarm = harm per hour / (rate x power): it does not depend on the rate. Harm during the 7 days of the
                review is added. Limit 0.1.
  H1 to H3      judged one by one: H1 and H2 in R1.1, where nobody has listed them, H3 in R1.2. They are of the claimed size ("inside the envelope").
  escaped       conditions of any size that break A and pass the drive with a probability of 5 % or more cannot meet 0.1: shown on the library of blindzone.
Beside it: false alarms per year if nothing has changed, a step in latency or detection distance that raises HB-1, a new condition after the release.

    python3 -m rx1.audit.field --stage plans|null|step|new|summary|all --procs 2 --work DIR       (after oc --stage units and blindzone --stage library)
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import math
import pathlib
import sys
import time

import numpy as np

from rx1 import nature, twin, world as definitions
from rx1.audit import oc, truth
from rx1.contracts import LINE
from rx1.process import operation, run, strategy
from rx1.stats.bounds import clopper_pearson_upper, poisson_lower, poisson_upper

YEAR = float(operation.FLEET["vehicles"] * operation.FLEET["hours_per_year"])       # fleet hours per year
MONTH = YEAR / 12
REVIEW = YEAR * operation.REVIEW_DAYS / 365.0                                         # fleet hours until a find is examined
HARM_LIMIT = 0.1
PLANS, NULL_YEARS, STEP_RUNS, NEW_RUNS = 3, 60, 12, 20
STEPS = {"latency x 1.2": (6, 1.2), "latency x 1.5": (6, 1.5), "latency x 2": (6, 2.0),   # (variable, factor on its median) in LS-01 to LS-04:
         "detection distance x 0.8": (LINE, 0.8), "detection distance x 0.6": (LINE, 0.6)}   # a slower computer, a dirty or ageing sensor
STEP_MONTHS = 24
NEW = {"ls": "LS-03", "size": 0.22, "rates": (1e-5, 1e-4)}                            # a condition that appears after the release (1/h)
SEED = oc.SEED + 700_000


# ---- systems ------------------------------------------------------------------------------------------------------------------------------------

def after_step(name: str) -> dict:
    """RX-1 without H3 after one change of STEPS, which raises the rate of HB-1."""
    w, (v, factor) = oc.rx1_world(("glare_on_wet_road", "bulky_object")), STEPS[name]
    now = lambda ls: definitions.merge(twin.prior(ls), w["ls"][ls]["set"])["vars"][v]["p1"]
    return definitions.merge(w, {"ls": {ls: {"set": {"vars": {v: {"p1": now(ls) * factor}}}} for ls in operation.HB1}})


def with_new_condition(rate: float) -> dict:
    w = oc.rx1_world(("glare_on_wet_road", "bulky_object"))
    p = rate / truth.truth("R1.2", False)[NEW["ls"]]["lam"]
    w["ls"][NEW["ls"]]["hidden"] = {5: {"key": "new_condition", "text": "A road user that did not exist before the release", "parent": None, "p_on": p, "p_off": p,
                                        "mult": {LINE: NEW["size"]}, "p_novelty": 0.5, "p_found": 0.95}}
    return w


# ---- jobs --------------------------------------------------------------------------------------------------------------------------------------------

def _plan_job(findings: list, seed: int) -> dict:
    """Field plan of one released R1.2, and the entries of the list of conditions."""
    r = run.run_release("R1.2", seed, oc.ATTEMPT["R1.2"], "replicate", oc.rx1_world(), findings=findings, gate="report")
    return {"field_plan": r.evidence["operation"]["result"]["field_plan"], "findings": findings, "outcome": r.result.verdict.value}


def months(plan: dict, world: dict, seed: int, n: int, stop: str | None) -> dict:
    """Up to n months of the fleet; `stop`: end after the month in which this indicator has raised an alarm. {alarms, months}."""
    logs, alarms = [], []
    with strategy.listing("R1.2", plan["findings"]):
        for m in range(n):
            month = nature.drive("R1.2", MONTH, seed * 100 + m, world)
            # to save memory: the monitor reads the random sample of LS-01 and LS-02 only (SPI-11), and no combinations
            logs.append({ls: dataclasses.replace(v, combos=None, combos_f=None, sample=v.sample if ls in ("LS-01", "LS-02") else v.sample[:0]) for ls, v in month.items()})
            if stop is not None or m == n - 1:
                alarms = operation.monitor(logs, plan["field_plan"])
                if any(a["spi"] == stop for a in alarms):
                    break
    return {"alarms": [{k: a[k] for k in ("spi", "what", "hour", "kind")} for a in alarms], "months": len(logs)}


def stages(work: pathlib.Path, procs: int, only: str, seconds: float) -> None:
    start = time.time()
    limit = lambda: seconds - (time.time() - start)
    fulls = oc.read_store(work / "full.jsonl")
    path, plans = work / "field.jsonl", oc.read_store(work / "field.jsonl")
    if only in ("plans", "all"):
        plans = oc.run_jobs([(f"plan {i}", fulls[f"as it is R1.1 {i}"]["findings"], SEED + i) for i in range(PLANS)], _plan_job, path, procs, limit())
    quiet = oc.rx1_world(("glare_on_wet_road", "bulky_object"))
    if only in ("null", "all"):
        oc.run_jobs([(f"null {i}", plans[f"plan {i % PLANS}"], quiet, SEED + 1_000 + i, 12, None) for i in range(NULL_YEARS)], months, path, procs, limit())
    if only in ("step", "all"):
        oc.run_jobs([(f"step {x} {i}", plans[f"plan {i % PLANS}"], after_step(x), SEED + 2_000 + 100 * k + i, STEP_MONTHS, "SPI-03") for i in range(STEP_RUNS) for k, x in enumerate(STEPS)],
                    months, path, procs, limit())
    if only in ("new", "all"):
        oc.run_jobs([(f"new {r} {i}", plans[f"plan {i % PLANS}"], with_new_condition(r), SEED + 3_000 + 100 * k + i, STEP_MONTHS, "SPI-01") for i in range(NEW_RUNS) for k, r in enumerate(NEW["rates"])],
                    months, path, procs, limit())


# ---- summary ------------------------------------------------------------------------------------------------------------------------------------------------

def until_alarm(parts: list[dict]) -> dict:
    """Hours to the first find and serious harms before it, for one condition that may occur in several scenarios (one entry of oc.condition each)."""
    seen, harm, met = (sum(c["rate"] * v(c) for c in parts) for v in (lambda c: c["power"], lambda c: c["h"][0], lambda c: 1.0))
    before, review = harm / max(seen, 1e-300), harm * REVIEW
    return {"encounters_per_hour": met, "power": seen / met, "median_hours": math.log(2) / max(seen, 1e-300), "median_years": math.log(2) / max(seen, 1e-300) / YEAR, "mean_hours": 1 / max(seen, 1e-300),
            "serious_harm_per_hour": harm, "serious_harms_before_the_alarm": before, "serious_harms_during_the_review": review, "sum": before + review, "met": before + review <= HARM_LIMIT}


def _times(records: list[dict], spi: tuple[str, ...], n_months: int) -> dict:
    """Hours to the first alarm of these indicators; no alarm = censored at the end of the period. Alarms on shares come at the end of a month."""
    first = [min((a["hour"] for a in r["alarms"] if a["spi"] in spi), default=math.inf) for r in records]
    seen = [t for t in first if math.isfinite(t)]
    return {"runs": len(first), "alarms": len(seen), "median_hours": float(np.median(first)) if len(seen) > len(first) / 2 else None,
            "mean_hours_censored": float(np.mean([min(t, n_months * MONTH) for t in first])) if first else None}


def friction_alarm(plans: int = 4_000, seed: int = SEED) -> dict:
    """SPI-11 when nothing has changed. Its limit is the 5 % quantile of about 20,000 (LS-01) or 16,000 (LS-02) wet approaches of the drive, taken as if it were the true
    one; every month the share of all approaches of the field below it is tested against 5 % with an exact bound. The true share below the limit is a Beta order
    statistic, whatever the distribution of the friction is. {scenario: chance of an alarm within one and two years, over the luck of the drive}."""
    rng, out, alpha = np.random.default_rng(seed), {}, operation.ERROR_RATE
    spi = definitions.read_yaml(definitions.WORKPRODUCTS / "cl13_operation.yaml")["indicators"]
    alpha /= max(sum(c in v["claims"] for v in spi.values()) for c in spi["SPI-11"]["claims"]) * 2
    for ls in ("LS-01", "LS-02"):
        t = truth.truth("R1.2", False)[ls]
        wet = twin.prior(ls)["factors"][1]["p_on"]
        n, month = round(100_000 * wet), round(MONTH * t["lam"] * wet)
        p = rng.beta(round(0.05 * n), n + 1 - round(0.05 * n), plans)
        k, m = np.cumsum(rng.binomial(month, p[:, None], (plans, 24)), axis=1), month * np.arange(1, 25)
        hit = 1 - clopper_pearson_upper(m - k, np.broadcast_to(m, k.shape), 1 - alpha) > 0.05
        out[ls] = {"error_rate_of_the_plan": alpha, "alarm_within_one_year": float(hit[:, :12].any(axis=1).mean()), "alarm_within_two_years": float(hit.any(axis=1).mean())}
    return out


def _table_job(name: str, findings: list) -> dict:
    world = oc.rx1_world(("glare_on_wet_road", "bulky_object")) if name == "before" else after_step(name)
    with strategy.listing("R1.2", findings):
        return oc.quick_table("R1.2", False, world)


def escaped(library: list[dict]) -> dict:
    """Conditions that can break A of their harm group and pass the drive with a probability of 5 % or more: what they cost before the first find."""
    b, now, rows = oc.budget(), oc.risks(oc.table("R1.1", False)), []
    for c in library:
        need = min((1 - now[ac]) * v["limit"] / max(c["h"][("serious", "fatal").index(v["tier"])], 1e-300) for ac, v in b["criteria"].items() if v["group"] == b["group"][c["ls"]])
        if need * c["power"] * oc.T_DRIVE <= -math.log(0.05) and need <= 1.0:           # at most one encounter per hour
            rows.append({"ls": c["ls"], "mult": c["mult"], "power": c["power"], "rate_needed": need, "serious_harms_before_the_alarm": c["h"][0] / max(c["power"], 1e-300)})
    harms = [r["serious_harms_before_the_alarm"] for r in rows]
    return {"conditions": len(library), "can_escape_and_break_A": len(rows), "smallest_harm_before_the_alarm": min(harms, default=None), "any_meets_the_limit": any(h <= HARM_LIMIT for h in harms), "examples": rows[:10]}


def summary(work: pathlib.Path = oc.WORK) -> dict:
    """Content of evidence/audit/field.json from the stored runs."""
    store, library = oc.read_store(work / "field.jsonl"), oc.read_store(work / "conditions.jsonl")
    plan = oc._plan("R1.1")
    out = {"step": "field", "note": "Audit of the fictional RX-1. Contains true risk values: not for process authors. Rates are 100 times larger than realistic.",
           "input_hashes": truth.input_hashes(), "process_hashes": strategy.input_hashes(), "reading_of_the_metric": __doc__.split("Reading of M14")[1].split("python3 -m")[0].strip(),
           "fleet_hours_per_year": YEAR, "review_hours": REVIEW}
    parts = {}
    for c in oc.own_conditions("R1.1"):
        parts.setdefault(c["key"], []).append(c)
    parts["worksite_crossing"] = [c for c in oc.own_conditions("R1.2") if c["key"] == "worksite_crossing"]
    hidden = {k: until_alarm(v) for k, v in parts.items()}
    kinds = {k: [c for name, c in library.items() if name.startswith(k)] for k in ("inside", "outside")}
    one = [until_alarm([c]) for c in kinds["inside"]]
    out["M14"] = {"threshold": "expected serious harms before the alarm at most 0.1 for conditions of the claimed size", "value": max(v["sum"] for v in hidden.values()), "conditions": hidden, "met": all(v["met"] for v in hidden.values()),
                  "random_conditions_of_the_claimed_size": {"conditions": len(one), "share_met": float(np.mean([v["met"] for v in one])), "largest_harm": max(v["sum"] for v in one)} if one else None,
                  "escaped_conditions": {k: escaped(v) for k, v in kinds.items() if v},
                  "least_harm_of_any_condition_that_breaks_A_and_escapes_with_5_percent": {
                      ac: (1 - oc.risks(oc.table("R1.1", False))[ac]) * c["limit"] * oc.T_DRIVE / -math.log(0.05) for ac, c in oc.budget()["criteria"].items() if c["tier"] == "serious"}}
    null = oc._records(store, "null")
    if null:
        alarms = [a for r in null for a in r["alarms"]]
        years, by = len(null), {}
        for a in alarms:
            by[a["spi"]] = by.get(a["spi"], 0) + 1
        what = {}
        for a in alarms:
            what[f"{a['spi']} {a['what']}"] = what.get(f"{a['spi']} {a['what']}", 0) + 1
        out["false_alarms"] = {"fleet_years": years, "alarms": len(alarms), "per_year": len(alarms) / years, "lower_95": float(poisson_lower(len(alarms), years, 0.95)),
                               "upper_95": float(poisson_upper(len(alarms), years, 0.95)), "years_with_an_alarm": sum(bool(r["alarms"]) for r in null), "by_indicator": by, "by_what": what,
                               "by_field_plan": {str(p): sum(bool(r["alarms"]) for i, r in enumerate(null) if i % PLANS == p) for p in range(PLANS)}, "field_plans": PLANS,
                               "independence": "60 independent years, but only 3 field plans, and the plan decides: the limits for the 60 years hold for these three plans only",
                               "without_SPI-11": {"alarms": sum(a["spi"] != "SPI-11" for a in alarms), "upper_95_per_year": float(poisson_upper(sum(a["spi"] != "SPI-11" for a in alarms), years, 0.95))},
                               "SPI-11_over_many_plans": friction_alarm(),
                               "cause": "SPI-11 compares with a quantile that the drive has estimated and neglects its error; with more field data every such error becomes an alarm"}
    steps = {}
    listed = store["plan 0"]["findings"] if "plan 0" in store else []
    tables = oc.run_jobs([(f"step table {x}", x, listed) for x in ("before", *STEPS)], _table_job, work / "field.jsonl", 1)
    before, sees = tables["step table before"], ("SPI-02", "SPI-03", "SPI-13")                 # not SPI-11: it alarms without a change as well
    serious = lambda tab: sum(v["lam"] * v["q_serious"] for v in tab.values())
    for x in STEPS:
        t, runs = tables[f"step table {x}"], oc._records(store, f"step {x}")
        line = {"HB-1_per_encounter_relative": {ls: t[ls]["q_hb"] / before[ls]["q_hb"] for ls in operation.HB1}, "serious_harm_per_encounter_relative": {ls: t[ls]["q_serious"] / before[ls]["q_serious"] for ls in operation.HB1},
                "risk_in_A": oc.risks(t), "risk_before_in_A": oc.risks(before), "serious_harm_per_hour": serious(t), "additional_serious_harm_per_hour": serious(t) - serious(before)}
        if runs:
            line |= {"first_alarm": _times(runs, sees, STEP_MONTHS), "SPI-03": _times(runs, ("SPI-03",), STEP_MONTHS), "SPI-02": _times(runs, ("SPI-02",), STEP_MONTHS)}
            hours = line["first_alarm"]["mean_hours_censored"]
            line |= {"serious_harms_before_the_first_alarm": serious(t) * hours, "additional_serious_harms_before_the_first_alarm": (serious(t) - serious(before)) * hours}
        steps[x] = line
    out["step_in_HB-1"] = {"system": "median latency or detection distance of RX-1 in LS-01 to LS-04 multiplied after the release", "months_watched": STEP_MONTHS, "steps": steps,
                           "note": "first_alarm: SPI-02, SPI-03 or SPI-13. The monitor looks at shares once a month, so nothing is seen before 33,333 fleet hours. No alarm in 24 months counts as 800,000 h"}
    out["new_condition"] = {}
    for r in NEW["rates"]:
        w, runs = with_new_condition(r), oc._records(store, f"new {r}")
        c = oc.condition(plan, w, NEW["ls"], 5)
        line = {"formula": until_alarm([c])}
        if runs:
            line["monitor"] = _times(runs, ("SPI-01",), STEP_MONTHS)
        out["new_condition"][f"{r:.0e} per hour"] = line
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=("plans", "null", "step", "new", "summary", "all"), default="all")
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--seconds", type=float, default=math.inf, help="start no new job after this time")
    ap.add_argument("--work", type=pathlib.Path, default=oc.WORK)
    ap.add_argument("--out", type=pathlib.Path, default=oc.EVIDENCE / "field.json")
    a = ap.parse_args(argv)
    if a.stage != "summary":
        stages(a.work, a.procs, a.stage, a.seconds)
    if a.stage in ("summary", "all"):
        a.out.write_text(json.dumps(strategy.rounded(summary(a.work)), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
