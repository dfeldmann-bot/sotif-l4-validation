"""The programme: frozen plan, gate, drive, credibility, known scenarios, random simulation, surprise test, verdict, operation.

    programme(release, seed, attempt, mode, world, hours)   one release -> ProgrammeResult
    loop(seed, mode, world)                                 releases one after the other, by the rules of the work products
    python3 -m rx1.process.run --seed 1                     official run: evidence/<release>/<step>.json and findings.yaml
    python3 -m rx1.process.run --verify                     repeat a tenth of the simulation, all bounds and the outcome from the files

Mode "full" runs the frozen number of simulations; "replicate" draws the thinned counts from their exact distribution (R-03 no. 4) and leaves
out what does not enter the verdict. `world` is passed on to nature unread.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import sys
from dataclasses import dataclass

import yaml

from rx1 import kernels, trace, twin, world as definitions
from rx1.contracts import EVIDENCE_STEPS, TIERS, ACResult, ProgrammeResult, Verdict
from rx1.nature import drive
from rx1.process import credibility, known, operation, strategy, unknown, verdict
from rx1.stats.bounds import thinned_upper

EVIDENCE = definitions.WORKPRODUCTS.parent / "evidence"
SISTERS = ({"LS-01", "LS-02"},)      # same road user, same sensors: a condition found in one is listed in both
LABELS = {"plan": "derived (cl09_strategy)", "exposure": "synthetic (drive in the mock world)", "credibility": "synthetic (drive and proving ground in the mock world)",
          "known": "derived (twin)", "random": "derived (twin)", "surprise": "synthetic (drive in the mock world); harm cap and review power are ASSUMPTION",
          "verdict": "derived", "operation": "derived; fleet and process times synthetic"}
WORK_PRODUCTS = {"plan": ["WP-08"], "exposure": ["WP-08", "WP-10"], "credibility": ["WP-08"], "known": ["WP-06", "WP-09"], "random": ["WP-10"],
                 "surprise": ["WP-10", "WP-11"], "verdict": ["WP-12"], "operation": ["WP-13"]}
ASSUMPTIONS = {
    "plan": ["the twin prior stands for the result of the 5,000 h pilot", "planning tail Student-t with 5 degrees of freedom", f"room for {strategy.CAPACITY} false surprises per scenario and residual, {strategy.STORAGE} are stored"],
    "exposure": ["drives are independent of each other and represent the later operation (DF-02)", "the log contains every encounter (DF-17)"],
    "credibility": ["variables 0 to 8 follow the families of the prior with a Gaussian copula", "recognition is independent of the detection distance (DF-05)",
                    "uncertainty of the ends of uniform ranges and between marginals and correlations is neglected", "delta method for ln q",
                    "numbers in not_learned stay at the plan value and carry no uncertainty", "the offset of the margin has no term in q"],
    "known": ["a point of a corner test is judged on its median run", "the twin has no gap rule, no ODD monitor, no speed adapted to sight (cl10, what_the_twin_shows)"],
    "random": ["only front impacts count for pedestrians and cyclists (AS-01)", "the twin is right in form; three tail families are the only alternative that is looked at"],
    "surprise": ["harm per unlisted encounter stays below the cap (AS-02)", "a review sees an unlisted condition with probability 0.95 (AS-06)", "seeds are like real unlisted conditions"],
    "verdict": ["errors of the bounds add up to at most the error rate of the attempt (union bound)"],
    "operation": ["the field has the rates of the drive"]}


@dataclass(frozen=True)
class Run:
    """One release with everything the loop needs."""
    result: ProgrammeResult
    plan: dict
    evidence: dict               # {step: content of the evidence file}
    findings: tuple              # conditions found in this drive, with planning numbers per scenario


def _file(content: dict) -> str:
    return json.dumps(content, indent=1, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"


class _Book:
    """Evidence of one release: rounds, links each step to the hashes of the steps before, checks the plan after each step."""

    def __init__(self, plan: dict):
        self.plan, self.hash, self.files, self.sha = plan, strategy.freeze(plan), {}, {}

    def add(self, step: str, result: dict, counts: dict | None = None, checks: dict | None = None) -> None:
        strategy.require_frozen(self.plan, self.hash)
        before = strategy.input_hashes() if step == "plan" else dict(self.sha)
        self.files[step] = strategy.rounded({
            "release": self.plan["release"], "step": step, "seed": self.plan["seed"], "attempt": self.plan["attempt"], "plan_hash": self.hash, "input_hashes": before,
            "counts": counts or {}, "result": result, "labels": {"result": LABELS[step]}, "work_products": WORK_PRODUCTS[step], "checks": checks or {},
            "assumptions": ASSUMPTIONS[step]})
        self.sha[step] = hashlib.sha256(_file(self.files[step]).encode()).hexdigest()

    def complete(self) -> tuple[bool, str]:
        """All steps before the verdict are there, belong to this release and carry the hash of the plan."""
        wrong = [s for s in EVIDENCE_STEPS[:EVIDENCE_STEPS.index("verdict")]
                 if s not in self.files or (self.files[s]["release"], self.files[s]["plan_hash"]) != (self.plan["release"], self.hash)]
        return not wrong, f"missing or foreign: {wrong}" if wrong else "all steps present, one plan hash"


# ---- steps ------------------------------------------------------------------------------------------------------------------------------

def gate(plan: dict) -> dict:
    """Before the drive: no scenario fails with the point estimate of the planning twin, and no requirement fails in a corner test (cl07, cl09)."""
    q, over, broken = {}, [], []
    for ls, s in plan["scenarios"].items():
        e = credibility.planning_estimates(plan, ls)
        integral = credibility.integrate(credibility.rows(plan, ls), e, "normal")
        q[ls] = {t: s["lam_plan"] * integral.q[f"p_{t}"] for t in TIERS}
        over += [f"{ls} {t}: {q[ls][t] / s['b'][t]:.1f} b, limit 3 b" for t in TIERS if q[ls][t] > s["limit"][t]]
    for tc, d in definitions.read_yaml(definitions.WORKPRODUCTS / "cl07_triggers.yaml")["triggering_conditions"].items():
        r = known.corner_test(tc, d, credibility.planning_estimates(plan, d["ls"]), plan["scenarios"][d["ls"]], plan["seeds"]["corners"], plan["release"])
        if known.judge(tc, r)[0] == "failed":
            broken.append(f"TEST-4{tc[3:]}")
    return {"passed": not over and not broken, "scenarios_over_the_limit": over, "failed_tests": broken, "risk_per_hour": q, "label": "derived (planning twin, point estimates)"}


def _stopped(plan: dict, book: _Book, g: dict) -> Run:
    """The gate is closed: no drive, no confirmatory data, outcome reject."""
    note = {"status": "not performed", "reason": "gate before the drive: " + "; ".join(g["scenarios_over_the_limit"] + g["failed_tests"])}
    for step in EVIDENCE_STEPS[1:]:
        failing = sorted({v.split()[0] for v in g["scenarios_over_the_limit"]})
        book.add(step, note if step != "verdict" else {**note, "outcome": Verdict.REJECT.value, "reasons": g["scenarios_over_the_limit"] + g["failed_tests"], "way_back": "known risk",
                                                       "failing_scenarios": failing, "recommendation": {"outcome": Verdict.REJECT.value, "conditions": []}})
    inf = float("inf")
    ac = tuple(ACResult(c["group"], c["tier"], c["limit"], inf, inf, {k: inf for k, s in plan["scenarios"].items() if s["group"] == c["group"]},
                        {k: s["limit"][c["tier"]] for k, s in plan["scenarios"].items() if s["group"] == c["group"]}, False) for c in plan["criteria"].values())
    result = ProgrammeResult(plan["release"], plan["seed"], plan["attempt"], Verdict.REJECT, ac, Verdict.REJECT, (), ("gate before the drive",), dict(book.sha))
    return Run(result, plan, book.files, ())


def _fit_table(est, paired: dict, bounds: dict) -> dict:
    """Content of EV-credibility."""
    out = {"paired_runs": paired, "scenarios": {}}
    for ls, e in est.items():
        out["scenarios"][ls] = {
            "twin": {f: e.twin_numbers(f) for f in e.tails}, "best_family": e.best,
            "families": {f: {"p_value": t.p_value, "aic": t.aic, "shape": t.get("shape"), "bins_expected_observed": t.bins,
                             "standard_errors": {" ".join(map(str, n)): float(v) for n, v in zip(t.names, t.cov.diagonal() ** 0.5)}} for f, t in e.tails.items()},
            "recognition_and_rare_frequencies": {k: {str(f): list(v) for f, v in d.items()} for k, d in e.exact.items()}, "not_learned": list(e.not_learned),
            "parameter_factor": {t: {"factor": b.factor[b.deciding], "parts": b.parts, "variance_of_ln_q": b.variance, "tail_factor": b.envelope, "family": b.deciding}
                                 for t, b in bounds[ls].items()}}
    return out


def _run(release: str, seed: int, attempt: int, mode: str, world, hours: float, findings: list, gate_rule: str) -> Run:
    plan = strategy.plan(release, attempt, findings, seed, hours, mode, gate_rule, official_world=world is None)
    book, g = _Book(plan), gate(plan)
    book.add("plan", {"plan": plan, "gate": g}, checks={"gate before the drive": g["passed"]})
    if not g["passed"] and gate_rule == "enforce":
        return _stopped(plan, book, g)
    full, level = mode == "full", plan["tail"]["gof_level"]

    logs = drive(release, plan["hours"], plan["seeds"]["drive"], world)
    log_before = unknown.log_hash(logs)
    rates = unknown.exposure(logs, plan)
    rule = trace.mece(trace.load_all())
    in_order = bool(not any(rule) and rates["one_rate_for"]["counts_equal"] and all(s["sum_of_drives_equals_count"] for s in rates["scenarios"].values()))
    book.add("exposure", rates, {ls: log.n for ls, log in logs.items()}, {"encounter rule without gap and overlap": in_order, "routes represent the trip plan": not rates["routes"]["outside"]})

    est = {ls: credibility.estimate(log, ls, release, plan) for ls, log in logs.items()}
    est, offset, paired = credibility.paired_runs(est, plan, world)
    pools = {ls: credibility.rows(plan, ls) for ls in est}
    integrals = {ls: {f: credibility.integrate(pools[ls], e, f) for f in e.tails} for ls, e in est.items()}
    bounds = {ls: credibility.q_bounds(e, pools[ls], integrals[ls], plan, offset.get(ls)) for ls, e in est.items()}
    no_fit = [ls for ls, e in est.items() if all(t.p_value < level for t in e.tails.values())]
    book.add("credibility", _fit_table(est, paired, bounds), {ls: e.n for ls, e in est.items()}, {"equivalence": paired["passed"], "at least one tail family fits": not no_fit})

    tests = known.run(logs, est, pools, integrals, rates, paired, plan, full)
    book.add("known", tests)
    simulated = unknown.random_simulation(est, pools, integrals, bounds, plan, mode)
    book.add("random", {"mode": mode, "scenarios": simulated, "MOD-03": "no credit: it acts on unlisted conditions only, so q of the known scenarios is the same with and without it"}, {ls: plan["scenarios"][ls]["runs"] for ls in est})
    found = unknown.surprise(logs, plan)
    found["log_hash"] = {"before_the_estimation": log_before, "after_the_seeds": unknown.log_hash(logs)}
    unchanged = found["log_hash"]["before_the_estimation"] == found["log_hash"]["after_the_seeds"]
    needed = max(t["power_needed_without_finds"] for t in found["terms"].values())
    power = "passed" if all(t["power_lower"] >= t["power_needed_without_finds"] for t in found["terms"].values()) else "failed"
    tests["tests"]["TEST-207"] = {"result": power, "observed": {k: v["lower"] for k, v in found["power"].items()}, "criterion": f"VT-17, at most {needed:.2f}"}
    tests["tests"]["TEST-902"] = operation.rehearsal(plan)
    book.add("surprise", {**found, "tests": {"TEST-207": tests["tests"]["TEST-207"]}}, {"unlisted": found["unlisted_encounters"]})

    reviewed = found["every_surprise_reviewed"]
    facts = {"plan": (strategy.freeze(plan) == book.hash, book.hash), "evidence": book.complete(),
             "encounter_rule": (in_order, f"rule: {len(rule[0])} gaps, {len(rule[1])} overlaps; encounters without a scenario: {rates['encounters_without_scenario']}"),
             "equivalence": (bool(paired["passed"]), "120 test runs, every group and road state"),
             "tails": (not no_fit, f"no family fits in {no_fit}" if no_fit else "every scenario has a family that fits"),
             "surprises": (bool(reviewed and unchanged), ("" if unchanged else "the seeds changed the log; ")
                           + ("the stored encounters reach the frozen level in every scenario" if reviewed else "more surprises than stored encounters"))}
    decision = verdict.decide(plan, rates, simulated, found, facts, tests)
    decision["failing_scenarios"] = sorted({v.split()[3] for t in decision["criteria"].values() for v in t["violated_by_bounds"] + t["violated_by_point_estimates"] if v.startswith("condition (2)")}
                                           | {max(t["per_ls_upper"], key=t["per_ls_upper"].get) for t in decision["criteria"].values() if any("total" in v for v in t["violated_by_bounds"])})
    book.add("verdict", decision, checks={k: v["passed"] for k, v in decision["critical_checks"].items()})
    field = operation.field_plan(plan, rates, simulated, found, logs)
    book.add("operation", {"field_plan": field, "alarms_on_the_drive": operation.monitor(logs, field), "tests": {"TEST-902": tests["tests"]["TEST-902"]}})
    result = ProgrammeResult(release, seed, attempt, Verdict(decision["outcome"]), verdict.ac_results(decision), Verdict(decision["recommendation"]["outcome"]),
                             tuple(decision["conditions"]), tuple(decision["failed_checks"]), dict(book.sha))
    return Run(result, plan, book.files, _next_list(found["findings"], logs, est, plan))


def _next_list(found: list, logs: dict, est: dict, plan: dict) -> tuple:
    """Entries for the next list of conditions (template of cl08_measures): key, scenarios, free factor index, planning size per scenario."""
    out, keys = [], {}
    for f in found:
        keys.setdefault(f["key"], []).append(f)
    old = plan["conditions"]["findings"]
    for key, hits in keys.items():
        ls = {f["ls"] for f in hits}
        for pair in SISTERS:
            ls |= pair if ls & pair else set()
        used = {f["index"] for f in [*old, *out] if set(f["ls"]) & ls}
        free = [i for i, v in definitions.load_ls()[min(ls)]["factors"].items() if v["name"] == definitions.RESERVED and i not in used]
        if not free:
            raise RuntimeError(f"no free factor index for '{key}'")
        size = {f["ls"]: unknown.size_of(f, logs[f["ls"]], est[f["ls"]]) for f in hits}
        largest = size[max(hits, key=lambda f: f["count"])["ls"]]
        out.append({"key": key, "ls": sorted(ls), "index": free[0], "description": hits[0]["description"], "found_in": plan["release"], "first_hour": hits[0]["first_hour"],
                    "planning": {k: size.get(k, largest) for k in sorted(ls)}})
    return tuple(strategy.rounded(out))


# ---- interface -----------------------------------------------------------------------------------------------------------------------------

def listed_in_file(release: str) -> list[dict]:
    """Entries of findings.yaml that hold for `release` (without planning numbers)."""
    seen = {}
    for ls in definitions.load_ls():
        for f in definitions.findings(release, ls):
            seen[f["key"]] = dict(f)
    return list(seen.values())


def run_release(release: str, seed: int, attempt: int = 1, mode: str = "full", world=None, hours: float = strategy.HOURS, findings=None, gate: str = "enforce", out=None) -> Run:
    """One release with all evidence. findings: listed conditions with planning numbers; None = findings.yaml."""
    definitions.require(mode in ("full", "replicate") and gate in ("enforce", "report"), "unknown mode or gate rule")
    findings = listed_in_file(release) if findings is None else list(findings)
    with strategy.listing(release, findings):
        run = _run(release, seed, attempt, mode, world, hours, findings, gate)
    if out is not None:
        folder = pathlib.Path(out) / release
        folder.mkdir(parents=True, exist_ok=True)
        for step, content in run.evidence.items():
            (folder / f"{step}.json").write_text(_file(content), encoding="utf-8")
    return run


def programme(release: str, seed: int, attempt: int = 1, mode: str = "full", world=None, hours: float = strategy.HOURS, findings=None, gate: str = "enforce", out=None) -> ProgrammeResult:
    """One release from the frozen plan to the verdict."""
    return run_release(release, seed, attempt, mode, world, hours, findings, gate, out).result


def way_on(run: Run, listed: list) -> tuple[str | None, list, str]:
    """(next release or None, its list of findings, reason) after one release: the rules of cl07, cl08 and cl12."""
    release, v = run.result.release, run.evidence["verdict"]["result"]
    if run.result.verdict == Verdict.ACCEPT:
        return None, listed, "risk outcome accept: no further release"
    if run.result.attempt == max(strategy.ALPHA_PER_ATTEMPT) or release == definitions.RELEASES[-1]:
        return None, listed, "no attempt left: the programme ends"
    following = definitions.RELEASES[definitions.RELEASES.index(release) + 1]
    measures = definitions.read_yaml(definitions.WORKPRODUCTS / "cl08_measures.yaml")["measures"]
    fitting = [k for k, m in measures.items() if m["release"] == following and {a["ls"] for a in m["acts_on"] if a["policy"] == "cap_f"} & set(v["failing_scenarios"])]
    new = [f for f in run.findings if f["key"] not in {x["key"] for x in listed}]
    if new:
        return following, [*listed, *new], f"Clause 7: {len(new)} unlisted conditions join the list, with the measure of the template; Clause 8: {fitting or 'nothing else'}"
    if fitting:
        return following, listed, f"Clause 8: {', '.join(fitting)} act on {', '.join(v['failing_scenarios'])}"
    return None, listed, "no finding and no measure in cl08_measures that acts on the failing scenarios: the programme ends without acceptance"


def loop_runs(seed: int, mode: str = "full", world=None, hours: float = strategy.HOURS, out=None) -> list[Run]:
    runs, listed, release, decisions = [], [], definitions.RELEASES[0], []
    while release:
        run = run_release(release, seed, len(runs) + 1, mode, world, hours, listed, "enforce", out)
        runs.append(run)
        release, listed, why = way_on(run, listed)
        decisions.append({"release": run.result.release, "attempt": run.result.attempt, "outcome": run.result.verdict.value, "next": release, "why": why, "list_of_findings": listed})
    if out is not None:
        (pathlib.Path(out) / "loop.json").write_text(_file(strategy.rounded({"seed": seed, "mode": mode, "decisions": decisions})), encoding="utf-8")
    return runs


def loop(seed: int, mode: str = "full", world=None, hours: float = strategy.HOURS, out=None) -> list[ProgrammeResult]:
    """R1.0, then what follows from each result. At most three attempts."""
    return [r.result for r in loop_runs(seed, mode, world, hours, out)]


def write_findings(runs: list[Run], path: pathlib.Path = definitions.PARAMS / "findings.yaml") -> None:
    """Put the listed conditions of each release into findings.yaml; the comment at the top stays."""
    head = "".join(line for line in path.read_text(encoding="utf-8").splitlines(True) if line.startswith("#"))
    book, seen = {}, set()
    for r in runs:
        new = [{"key": f["key"], "ls": f["ls"], "index": f["index"]} for f in r.plan["conditions"]["findings"] if f["key"] not in seen]
        seen |= {f["key"] for f in new}
        if new or r.result.release == definitions.RELEASES[-1]:
            book[r.result.release] = new
    path.write_text(head + yaml.safe_dump(book or {definitions.RELEASES[-1]: []}, sort_keys=True, default_flow_style=None), encoding="utf-8")


# ---- verification from the files --------------------------------------------------------------------------------------------------------------

def _arithmetic(plan: dict, r: dict) -> list[str]:
    """Bounds, unknown term, both conditions and the outcome once more, from counts and factors of the evidence files."""
    out, near = [], lambda a, b: abs(a - b) <= 1e-4 * abs(b)
    for ls, v in r["random"]["scenarios"].items():
        for t, q in v["tiers"].items():
            again = float(thinned_upper(q["count"], q["runs"], q["scale"], v["confidence"])) * q["parameter_factor"]
            out += [] if near(again, q["q_upper"]) else [f"q bound of {ls} {t}: {again:.6g} from the count, stored {q['q_upper']:.6g}"]
        for f, b in v.get("batches", {}).items():
            for t, k in (("serious", 3), ("fatal", 4)):
                if f == v["tiers"][t]["deciding_family"] and sum(x[k] for x in b) != v["tiers"][t]["count"]:
                    out.append(f"count of {ls} {t}: batches and total differ")
    for name, t in r["surprise"]["terms"].items():
        lowest = min(c["lower"] for c in r["surprise"]["power"].values() if c["group"] == name.split(",")[0])
        again = t["rate_upper"] * t["harm_cap"] / lowest
        out += [] if near(again, t["U"]) else [f"U of {name}: {again:.6g} from rate and power, stored {t['U']:.6g}"]
    stored, table = r["verdict"], verdict.terms(plan, r["exposure"], r["random"]["scenarios"], r["surprise"])
    for ac, t in table.items():
        if not near(t["total_upper"], stored["criteria"][ac]["total_upper"]):
            out.append(f"verdict {ac}: {t['total_upper']:.6g} from the steps, stored {stored['criteria'][ac]['total_upper']:.6g}")
    known_now = {"tests": {**r["known"]["tests"], **r["surprise"]["tests"], **r["operation"]["tests"]}}
    failed = [k for k, c in stored["critical_checks"].items() if not c["passed"]]
    if verdict.bad_numbers(plan, r["exposure"], r["random"]["scenarios"], r["surprise"]) or verdict.rows_that_disagree(r["random"]["scenarios"]) or not verdict.test_facts(plan, known_now["tests"])[0]:
        failed = failed or ["a check fails that the verdict file calls passed"]
    again = verdict.outcome([v for t in table.values() for v in t["violated_by_point_estimates"]], failed, verdict.named_conditions(plan, r["exposure"], table, known_now))
    return out + ([] if again.value == stored["outcome"] else [f"outcome: {again.value} from the steps, stored {stored['outcome']}"])


def verify(folder: pathlib.Path = EVIDENCE, batch: int = 0) -> list[str]:
    """Problems found when hashes, one of ten simulation batches, all bounds, both conditions and the outcome are repeated from the
    evidence files; empty = everything agrees. Not repeated: the drive, the estimation, the corner tests and the power."""
    problems = []
    for d in sorted(p for p in pathlib.Path(folder).glob("*") if p.is_dir()):
        e = {s: json.loads((d / f"{s}.json").read_text(encoding="utf-8")) for s in EVIDENCE_STEPS}
        plan, sha = e["plan"]["result"]["plan"], {s: hashlib.sha256((d / f"{s}.json").read_bytes()).hexdigest() for s in EVIDENCE_STEPS}
        if strategy.freeze(plan) != e["plan"]["plan_hash"]:
            problems.append(f"{d.name}: plan hash differs (plan or an input file has changed)")
        for i, s in enumerate(EVIDENCE_STEPS):
            if e[s]["plan_hash"] != e["plan"]["plan_hash"] or (i and any(e[s]["input_hashes"].get(b) != sha[b] for b in EVIDENCE_STEPS[:i])):
                problems.append(f"{d.name}/{s}: hash of an earlier step differs")
        if e["verdict"]["result"].get("status") == "not performed":
            continue
        problems += [f"{d.name}: {p}" for p in _arithmetic(plan, {k: v["result"] for k, v in e.items()})]
        with strategy.listing(d.name, plan["conditions"]["findings"]):
            for ls, r in e["random"]["result"]["scenarios"].items():
                for family, stored in r.get("batches", {}).items():         # a replicate has no batches
                    p = twin.params(d.name, ls, credibility.from_json(e["credibility"]["result"]["scenarios"][ls]["twin"][family]))
                    x = kernels.run_mc(p, stored[batch][0], unknown.batch_seed(plan, ls, plan["tail"]["families"].index(family), batch))
                    if [x.n, x.n_hb, x.n_coll, x.k_serious, x.k_fatal] != stored[batch]:
                        problems.append(f"{d.name}/random {ls} {family}: batch {batch} gives {[x.n_hb, x.n_coll, x.k_serious, x.k_fatal]}, stored {stored[batch][1:]}")
    return problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=strategy.OFFICIAL_SEED)
    ap.add_argument("--all", action="store_true", help="all releases (this is the default)")
    ap.add_argument("--mode", choices=("full", "replicate"), default="full")
    ap.add_argument("--world", help="YAML file of another world, for development; writes no findings.yaml")
    ap.add_argument("--out", default=str(EVIDENCE))
    ap.add_argument("--verify", action="store_true")
    a = ap.parse_args(argv)
    if a.verify:
        problems = verify(pathlib.Path(a.out))
        print("\n".join(problems) or "evidence repeated: everything agrees")
        return 1 if problems else 0
    official = pathlib.Path(a.out).resolve() == EVIDENCE.resolve()
    if official and (a.world or a.mode != "full" or a.seed != strategy.OFFICIAL_SEED):
        ap.error("evidence/ is for the official run only (its seed, full mode, the frozen world): give another --out")
    if any(pathlib.Path(a.out).glob("*/*.json")):
        ap.error(f"{a.out} already holds evidence; a second run would overwrite it without a trace. Move it away first")
    world = yaml.safe_load(pathlib.Path(a.world).read_text(encoding="utf-8")) if a.world else None
    runs = loop_runs(a.seed, a.mode, world, out=a.out)
    if official:
        write_findings(runs)
    for r in runs:
        print(r.result.release, r.result.verdict.value, "recommendation", r.result.recommendation.value)
        for t in r.result.ac:
            print(f"  {t.group} {t.tier}: {t.total_upper / t.limit:.3f} A, unlisted {t.unknown_term / t.limit:.3f} A, {'passed' if t.passed else 'not shown'}")
        print("\n".join(f"  {c}" for c in (*r.evidence["verdict"]["result"]["reasons"], *r.result.conditions)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
