"""Scorecard: metrics M1 to M14 (SPEC 2) from evidence files only.

    python3 -m rx1.audit.scorecard                       evidence/audit/{trace,scorecard}.json and SCORECARD.md, a few seconds
    python3 -m rx1.audit.scorecard --coverage            first evidence/audit/coverage.json, part "bounds" (M4, a minute)
    python3 -m rx1.audit.scorecard --composite DIR       first evidence/audit/coverage.json, part "composite", from the raw unit replicates of rx1.audit.oc
    python3 -m rx1.audit.scorecard --links               first evidence/audit/links.json: does every identifier in /knowledge answer? (M10, needs a network)
    python3 -m rx1.audit.scorecard --full-runs DIR DIR   first evidence/audit/full_runs.json: the official run beside complete programmes with other seeds (R-03 no. 4)

A metric is `met` only if its evidence file exists, was made with the process code of this tree and says so. No file, an incomplete file or a file
from other code gives `not measured`. A metric without a threshold (M5b) can only be `reported`; it is never counted as met. The thresholds are read from
the table in SPEC 2; the numbers compared with them stand in LIMITS.

evidence/audit/manual.json holds what a person or another machine has to measure (M11, M12):
    {"M11": [{"command": "make verify", "seconds": x, "cores": 2, "commit": "..", "result": "pass"}, {"command": "make verify-full", ...}],
     "M12": {"questions": 12, "rounds": [{"correct": [a, b, c], "file": "evidence/audit/<grades>", "remark": ".."}]}}
`result` is `pass` if the command ended without an error (it compares the hashes itself), else `fail`. `file` is relative to mock-l4/. SPEC 2 asks for both
commands. The status is computed from the numbers here, never taken from that file; a value that is still null gives `not measured`.

Whether RX-1 is closed (SPEC 1) follows from the metrics by CLOSURE. SPEC 1 names no metrics for S1 to S4; this assignment was made on 2026-12-24, after
the results, along the words of SPEC 1 (ruling R-17).
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import pathlib
import re
import subprocess
import sys
from datetime import date

import numpy as np
import yaml

from rx1 import trace, world as definitions
from rx1.audit import nature_params, oc, truth
from rx1.audit.world.check_m3 import noisier
from rx1.contracts import SCALE, TIERS, Kernel
from rx1.process import credibility, strategy
from rx1.stats import bounds as B, unknown as U

ROOT = definitions.WORKPRODUCTS.parent
EVIDENCE, AUDIT = ROOT / "evidence", ROOT / "evidence" / "audit"
KNOWLEDGE = ROOT.parent / "knowledge"
MET, MISSED, REPORTED, OPEN = "met", "missed", "reported", "not measured"          # reported: SPEC 2 gives no threshold, so nothing can be met
CLOSURE = {"S1": ("M1", "M2"), "S2": ("M3", "M4", "M5a", "M6", "M13"), "S3": ("M7",), "S4": ("M8", "M14")}     # M13: "how S2 degrades outside" (SPEC 1)
BESIDE = {"S4": ("M5b",)}                                            # shown with a closure, carries nothing: no threshold
LIMITS = {"open defects": 10, "sealed defects": 4, "false alarms": 0.05, "make verify": 20 * 60, "make verify-full": 3 * 3600, "cores": 2, "median correct": 11, "readers": 3, "questions": 12,
          "routes per step": 3, "executed per step": 2, "cells covered": 0.9}              # SPEC 2: M7, M11, M12, M9, M13
PARETO_START = 0.05                                                  # cl09_strategy, tail families: "beyond the 5 % quantile"
ARGUMENT_STEPS = ("release_argument",)                               # M9: no computation, one executed route is enough
KNOWN = {"Hazards": "hazards", "Triggering conditions": "triggering_conditions", "Acceptance criterion": "acceptance_criterion", "Validation target": "validation_target",
         "Small probability": "small_probability", "Known risk, structure": "known_risk_structure", "Measures (Cl. 8)": "clause8_measures", "Dependence": "dependence", "Budget split": "budget_split",
         "Unknowns": "unknowns", "Simulator credibility": "simulator_credibility", "Coverage": "coverage", "Update carry-over": "update_carry_over", "Monitoring": "monitoring",
         "Release argument": "release_argument"}                     # row of SPEC 7 -> id in knowledge/routes.yaml

SENTENCES = {
    "M1": "Can every hazardous behaviour be followed without a gap to evidence and to a claim?",
    "M2": "Has every activity that the standard asks for in Clauses 5 to 13 a real result, or is it declared as open?",
    "M3": "Do two independent ways to compute the true risk agree?",
    "M4": "Does an upper bound lie above the truth as often as it promises?",
    "M5a": "How often is a release accepted although its true risk, hidden conditions included, breaks a criterion?",
    "M5b": "The same when the hidden condition is of a kind that the process does not claim to find.",
    "M6": "How often is a release accepted that is clearly safe?",
    "M7": "Do automatic checks find mistakes that were planted in argument, data and simulator, without crying wolf?",
    "M8": "Is a hidden condition overlooked as often as the process predicts?",
    "M9": "Was every step compared with other ways to do it, on the same truth, with a case in which each one fails?",
    "M10": "Can every source be found, and does every number in the work products say where it comes from?",
    "M11": "Can a stranger repeat the results from a fresh copy?",
    "M12": "Do readers who have only the documents understand them?",
    "M13": "Does the largest of three tail models, one of which is the true one, cover the true probability?",
    "M14": "Does a fleet notice a hidden condition before it does much harm?",
}


def _load(path: pathlib.Path):
    """Content of a JSON file, or None if it does not exist."""
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _write(path: pathlib.Path, content: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(strategy.rounded(content), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def spec_thresholds() -> dict[str, str]:
    """{metric: cell 'Pass if' of the table in SPEC 2}."""
    text = (ROOT / "SPEC.md").read_text(encoding="utf-8").replace(r"\|", "¦")
    return {m[0]: re.sub(r"(\*{1,2})(.*?)\1", r"\2", m[1]).replace("¦", "|") for m in re.findall(r"^\| (M\d+[ab]?) \| .*? \| (.*?) \|$", text, re.M)}


def _row(metric: str, status: str, value: str | None, evidence, reason: str = "", short: str = "") -> dict:
    """short: what a miss means, for the first lines of the scorecard."""
    files = [f for f in ([evidence] if isinstance(evidence, str) else evidence) if (ROOT / f).exists()]       # a missing file is named in the reason, not linked
    return {"id": metric, "sentence": SENTENCES[metric], "threshold": spec_thresholds()[metric], "value": value, "status": status, "evidence": files, "reason": reason} | ({"in_short": short} if short else {})


def _missing(metric: str, *files: str) -> dict:
    return _row(metric, OPEN, None, files, f"no evidence yet: {', '.join(f for f in files if not (ROOT / f).exists()) or files[0] + ' is not complete'}")


def _changed_since(content: dict) -> list[str]:
    """Files of the process code and work products that differ from those with which the evidence was made; without hashes, all of them."""
    made, now = content.get("process_hashes", {}), strategy.input_hashes()
    return sorted(k for k in made.keys() | now.keys() if made.get(k) != now.get(k))


def _other_code(files: list[str]) -> str:
    return f"the evidence was made with another version of {', '.join(files[:3])}{f' and {len(files) - 3} more files' if len(files) > 3 else ''} than this tree has"


# ---- evidence that this module makes ---------------------------------------------------------------------------------------------------------

def trace_evidence() -> dict:
    """M1 and M2 as rx1.trace computes them, with the problems of the work products."""
    wp = trace.load_all()
    releases = sorted(d.name for d in EVIDENCE.glob("R*") if d.is_dir())
    return {"step": "trace", "releases": releases, "problems": trace.validate(wp), **trace.coverage(wp, EVIDENCE), "closer_look": closer_look(wp, releases) if releases else None}


CARRIED_OUT = re.compile(r"\b(is|are) carried out\b")                  # an objective that asks for something to happen, not to be written down
TEST_KINDS = {"misuse": "misuse", "minimal-risk condition": "mrc"}     # words in an objective -> kind of test in cl10_tests


def closer_look(wp: dict, releases: list[str]) -> dict:
    """What rx1.trace does not see. It is frozen with the plan and calls a result real if its file exists; here the content counts (R-17).

    rehearsed     objectives that ask for something to be carried out and whose only evidence is a rehearsal by calculation: every test in it is
                  labelled `synthetic` in the evidence file, so its numbers are drawn from invented distributions and not observed
    partly_shown  objectives that rest on evidence and name a kind of test of which not one was executed: {objective: tests}
    The rest are the items that M1 does not count as open: undecided doubts, tests that were not executed, nodes exempt from the search for orphans."""
    result = {(r, s): (_load(EVIDENCE / r / f"{s}.json") or {"result": {}})["result"] for r in releases for s in trace.EVIDENCE_STEPS}
    last, checklist, argument, tests = releases[-1], wp["clause_checklist"], wp["cl12_argument"], wp["cl10_tests"]["tests"]
    objectives = {k: v for k, v in checklist["objectives"].items() if v["kind"] == "objective"}
    seen = {t: r["result"] for s in trace.EVIDENCE_STEPS for t, r in result[last, s].get("tests", {}).items()}
    rehearsal = {s for s in trace.EVIDENCE_STEPS if (t := result[last, s].get("tests")) and all(x.get("label") == "synthetic" for x in t.values())}
    not_executed = sorted(t for t, r in seen.items() if r == "not executed in the mock")
    partly = {}
    for k, v in objectives.items():
        for words, kind in TEST_KINDS.items():
            named = [t for t, d in tests.items() if d["kind"] == kind]
            if v.get("ev") and words in v["text"] and named and set(named) <= set(not_executed):
                partly[k] = named
    undecided = {k: v["claims"] for k, v in argument["defeaters"].items() if v["status"] == "not decided in the mock"}
    exempt = [n["status"] for n in trace.graph(wp)["nodes"].values() if n["status"] in ("interface", trace.STIPULATED, "outside the claim", "no hazard")]
    return {"release": last, "rehearsed": {k: v["text"] for k, v in objectives.items() if CARRIED_OUT.search(v["text"]) and v.get("ev") and {e.removeprefix("EV-") for e in v["ev"]} <= rehearsal},
            "partly_shown": partly, "doubts_not_decided": sorted(undecided), "of_them_under_the_verdict": sorted(k for k, c in undecided.items() if any(x.startswith(trace.VERDICT_CLAIMS) for x in c)),
            "tests_defined": len(tests), "tests_not_executed": not_executed, "exempt_from_orphans": {s: exempt.count(s) for s in dict.fromkeys(exempt)},
            "files_that_say_not_performed": {r: n for r in releases if (n := sum(result[r, s].get("status") == "not performed" for s in trace.EVIDENCE_STEPS))}}


def _simulations(name: str):
    """The simulations of tests/<name>.py: the problems with known truth of the statistics task."""
    spec = importlib.util.spec_from_file_location(name, ROOT / "tests" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def confidences() -> dict[str, float]:
    """The confidences at which the process uses its bounds: the lowest and the highest per bound over all attempts and harm groups."""
    groups = [g for a in (1, 2) for g in strategy._errors("R1.1", a, definitions.load_ls(), [], {g: [0] for g in strategy.GROUPS})["groups"].values()]
    used = [1 - g["per_bound"] for g in groups]
    return {"0.95": 0.95, "lowest used": min(used), "highest used": max(used)}


def coverage_evidence(reps: int = 20_000) -> dict:
    """M4, single bounds: share of `reps` data sets in which the bound is at least the truth."""
    b, u, rows = _simulations("test_stats_bounds"), _simulations("test_stats_unknown"), []
    problems = {f"Poisson, mean {mu:g}": ("poisson_upper", lambda c, mu=mu: b.sim_poisson(c, reps, mu)) for mu in (0.05, 1.0, 3.0, 40.0)}
    problems |= {f"Clopper-Pearson, n = {n}, p = {p:g}": ("clopper_pearson_upper", lambda c, n=n, p=p: b.sim_cp(c, reps, n, p)) for n, p in ((50, 0.01), (1000, 0.003), (100000, 1e-4))}
    problems |= {"scaled thinning, uneven harm, n = 2000": ("thinned_upper", lambda c: b.sim_thinned(c, reps, 2000))}
    problems |= {f"bounded weights, {m}, n = 1000": ("weighted_upper", lambda c, m=m: b.sim_weighted(c, reps, 1000, m)) for m in ("bernstein", "hoeffding")}
    problems |= {f"Good-Turing, {s} types, Zipf {a:g}, n = {n}": ("missing_mass_upper", lambda c, s=s, a=a, n=n: u.sim_missing(c, reps, s, a, n)) for s, a, n in ((200, 1.0, 50), (1000, 1.5, 200), (1000, 1.0, 20000), (50, 0.0, 30))}
    problems |= {f"clustered rate, {case}, {n} drives": ("clustered_rate_upper", lambda c, case=case, n=n: b.sim_clustered(c, reps, case, n)[:2]) for case in ("gamma_poisson", "rare_geometric") for n in (100000, 2000)}
    for label, conf in confidences().items():
        for name, (bound, simulate) in problems.items():
            value, true = simulate(conf)
            share, least = float(np.mean(value >= true)), conf - 3 * np.sqrt(conf * (1 - conf) / reps)
            positive = np.broadcast_to(true, value.shape) > 0
            rows.append({"problem": name, "bound": bound, "confidence": conf, "used_as": label, "repetitions": reps, "coverage": share, "least_allowed": least, "ok": bool(share >= least),
                         "median_bound_over_truth": float(np.median(value[positive] / np.broadcast_to(true, value.shape)[positive])) if positive.any() else None})
    return {"rows": rows, "valid": all(r["ok"] for r in rows)}


def composite_evidence(folder: pathlib.Path) -> dict:
    """M4, composite: q^U = Clopper-Pearson bound on the thinned count x parameter factor of the deciding family, against nature's q (N1 to N3 in it, unlisted
    conditions off, because q^U is a statement on the listed ones). Raw data: the unit replicates of rx1.audit.oc on RX-1 (R1.1), whose twin was estimated by the code of
    the process on an own drive each. The count is drawn from its exact distribution (R-03 no. 4)."""
    clean = nature_params.load_world(None)
    for d in clean["ls"].values():
        d["hidden"] = {}
    plan, rng, true, cells = strategy.plan("R1.1", 2, seed=0, mode="replicate"), np.random.default_rng(4_004), truth.truth("R1.1", False), {}
    records = {}
    for line in (folder / "units.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["key"].startswith("clean "):
            for ls, s in r["value"]["scenarios"].items():
                records.setdefault(ls, []).append(s)
    for ls, found in sorted(records.items()):
        s = plan["scenarios"][ls]
        conf = 1 - plan["errors"]["groups"][s["group"]]["per_bound"]
        q, f = (np.array([r[k] for r in found]) for k in ("q", "factor"))                      # [replicate, family, tier]
        for t, tier in enumerate(TIERS):
            i, deciding = np.arange(len(q)), (q * f)[:, :, t].argmax(axis=1)
            scale = s["injury_sup"][tier]
            k = rng.binomial(s["runs"], np.minimum(q[i, deciding, t] / scale, 1.0))
            upper = B.thinned_upper(k, s["runs"], scale, conf) * f[i, deciding, t]
            truth_ = true[ls][f"q_{tier}"]
            cells[f"{ls} {tier}"] = {"replicates": len(q), "covered": float(np.mean(upper >= truth_)), "median_bound_over_truth": float(np.median(upper / truth_)), "smallest_bound_over_truth": float(np.min(upper / truth_)),
                                     "confidence_of_the_simulation_part": conf}
    return {"release": "R1.1", "system": "RX-1 with N1 to N3, unlisted conditions off", "cells": cells, "process_hashes": strategy.input_hashes()}


def links_evidence(timeout: int = 25) -> dict:
    """M10: one request per identifier. 'answers' = the address leads to a page (a refusal of robots, status 401, 403, 405, 418, 429 or 999, means that the address exists).
    A proxy that does not let the request out says nothing about the address: 'blocked'."""
    out = {}
    for s in yaml.safe_load((KNOWLEDGE / "sources.yaml").read_text(encoding="utf-8")):
        i = str(s["identifier"])
        url = f"https://doi.org/{i}" if i.startswith("10.") else f"https://arxiv.org/abs/{i[6:]}" if i.startswith("arXiv:") else i
        r = subprocess.run(["curl", "-sS", "-L", "-o", "/dev/null", "-m", str(timeout), "-A", "Mozilla/5.0 (link check)", "-w", "%{http_code}", url], capture_output=True, text=True)
        code = int(r.stdout[-3:] or 0) if r.stdout[-3:].isdigit() else 0
        out[s["id"]] = {"identifier": i, "status": code, "answers": 200 <= code < 400 or code in (401, 403, 405, 418, 429, 999), "blocked": "CONNECT tunnel" in r.stderr, "error": r.stderr.strip()[:160]}
    named = lambda ok: sorted(k for k, v in out.items() if ok(v))
    return {"step": "links", "date": date.today().isoformat(), "identifiers": len(out), "without_an_answer": named(lambda v: not v["answers"] and not v["blocked"]), "blocked": named(lambda v: v["blocked"]), "sources": out}


# ---- the metrics -------------------------------------------------------------------------------------------------------------------------------

def full_runs_evidence(folders: list[pathlib.Path]) -> dict:
    """R-03 no. 4: complete programmes with real simulation runs, the official one first. A folder counts only if its programme is finished, ran in mode `full`
    and with the process code and work products of this tree."""
    runs = {}
    for folder in (EVIDENCE, *folders):
        loop = _load(folder / "loop.json")
        if loop is None:
            raise SystemExit(f"{folder}: the programme is not finished (no loop.json)")
        if loop["mode"] != "full" or str(loop["seed"]) in runs:
            raise SystemExit(f"{folder}: mode {loop['mode']}, seed {loop['seed']}; a new seed in mode full is asked for")
        releases = {}
        for d in loop["decisions"]:
            plan, seen, verdict = (_load(folder / d["release"] / f"{step}.json") for step in ("plan", "surprise", "verdict"))
            if plan["input_hashes"] != strategy.input_hashes():
                raise SystemExit(f"{folder}/{d['release']}: made with another version of the process code")
            bounds = {k: c["total_upper"] / c["limit"] for k, c in verdict["result"].get("criteria", {}).items()}
            releases[d["release"]] = {"outcome": d["outcome"], "driven": bool(bounds), "upper_total_in_A": bounds, "largest_in_A": max(bounds.values(), default=None),
                                      "unlisted_encounters": seen["result"].get("unlisted_encounters"), "found": {f["key"]: f["count"] for f in seen["result"].get("findings", [])},
                                      "conditions": verdict["result"].get("conditions", []), "failed_checks": verdict["result"].get("failed_checks", [])}
        runs[str(loop["seed"])] = releases
    outcomes = {r: [x[r]["outcome"] for x in runs.values() if r in x] for r in definitions.RELEASES}
    return {"step": "full_runs", "note": "Fictional RX-1. Complete programmes with real simulation runs (R-03 no. 4). upper_total_in_A: upper bound of the total risk over the criterion, "
            "0.9 is allowed. driven: false if the release was stopped at the gate before the drive.", "process_hashes": strategy.input_hashes(), "outcomes": outcomes,
            "same_outcome": {r: len(set(x)) == 1 for r, x in outcomes.items() if x}, "runs": runs}


def m1(t: dict) -> dict:
    m, files = t["M1"], ["evidence/audit/trace.json"]
    value = f"{m['links_resolved']} of {m['links_total']} links resolve, {m['orphans']} orphans, {m['real_share']:.0%} real work products"
    if not t["releases"]:
        return _row("M1", OPEN, value, files, f"no evidence of a release in this tree; the definitions alone are {'closed' if m['definitions'] else 'not closed'}")
    c = t["closer_look"]
    why = [f"evidence {s}: {'; '.join(p)}" for s, p in m["evidence_problems"].items()]
    why += [f"{k.replace('_', ' ')}: {m[k]}" for k in ("open_without_owner", "open_not_a_condition", "open_supporting_verdict", "open_defeaters") if m[k]]
    exempt = sum(c["exempt_from_orphans"].values())
    narrow = (f"Read narrowly: an open item is an entry in the list of open items ({m['open_items']}, with an owner and a condition of the release) or a doubt with the status “open”. Not counted as open: "
              f"{len(c['doubts_not_decided'])} doubts “not decided in the mock” ({', '.join(c['doubts_not_decided'])}), of which {', '.join(c['of_them_under_the_verdict']) or 'none'} stand under claims that carry the verdict, and "
              f"{len(c['tests_not_executed'])} of {c['tests_defined']} tests that were not executed. {c['release']} names both as conditions of its recommendation. Exempt from the search for orphans: {exempt} items ("
              + ", ".join(f"{n} {k}" for k, n in c["exempt_from_orphans"].items()) + ")")
    narrow += "".join(f". {n} of {len(trace.EVIDENCE_STEPS)} evidence files of {r} say only “not performed”, because the gate stopped it" for r, n in c["files_that_say_not_performed"].items())
    return _row("M1", MET if m["pass"] else MISSED, value, files, "; ".join(why + [narrow]), "" if m["pass"] else "the trace is not closed")


def m2(t: dict) -> dict:
    """rx1.trace counts files; here an objective that was only rehearsed by calculation is not real, and it has to be declared as open (SPEC 2: "the rest open items")."""
    m, c = t["M2"], t["closer_look"]
    if not t["releases"]:
        return _row("M2", OPEN, None, "evidence/audit/trace.json", "no evidence of a release in this tree")
    undeclared = sorted(set(m["without_anything"]) | (set(c["rehearsed"]) - set(m["open"])))
    n, real = m["objectives"], m["real"] - len(set(c["rehearsed"]) - set(m["open"]))
    ok, partly = real / n >= 0.9 and not undeclared, {k: v for k, v in c["partly_shown"].items() if k not in undeclared}
    why = [f"Open and declared: {', '.join(m['open']) or 'none'}"]
    why += [f"Not real and not declared as open: {k} (“{c['rehearsed'].get(k, 'nothing at all')}”). Its only evidence is a rehearsal by calculation: the times are drawn from invented distributions, and there was no operation" for k in undeclared]
    why += ["Only partly shown, but counted: " + ", ".join(f"{k} ({v[0]} to {v[-1]} not executed)" for k, v in partly.items()) + f". Without them {real - len(partly)} of {n} ({(real - len(partly)) / n:.0%}) would be real"] if partly else []
    why += ["The work products belong to the official run, so the missing declaration is not added afterwards"] if undeclared else []
    if m["pass"] != ok:
        why.append(f"The command `python3 -m rx1.trace` prints “M2: {'pass' if m['pass'] else 'FAIL'}” with {m['real']} of {n}: it only asks whether a file with results exists, and it is frozen with the plan. This row looks at the content, and this row counts")
    return _row("M2", MET if ok else MISSED, f"{real} of {n} objectives ({real / n:.0%}) have a real result; {len(undeclared)} of the others not declared as open", "evidence/audit/trace.json", ". ".join(why),
                "" if ok else f"{', '.join(undeclared)} was only rehearsed by calculation and is not declared as open")


def m3() -> dict:
    """The rule of rx1/audit/world/check_m3.py, fixed before its first run: collisions and serious harm decide, all four quantities are shown."""
    file = "rx1/audit/world/m3.json"
    data = _load(ROOT / file)
    if data is None:
        return _missing("M3", file)
    if data["inputs"] != truth.input_hashes():
        return _row("M3", OPEN, None, file, "the comparison was made with another world or kernel")
    # one fingerprint per block (R-16): a block that has changed since, for example by a listed condition, has not been checked
    stale = [name for name, key in data["use"].items() if key.split(":")[1] != _fingerprint(name)]
    if stale:
        return _row("M3", OPEN, f"{len(data['use']) - len(stale)} of {len(data['use'])} comparisons belong to the present blocks", file,
                    f"changed since the brute-force check: {', '.join(stale)}; repeat `python3 -m rx1.audit.world.check_m3`")
    cells = {name: data["cells"][key] for name, key in data["use"].items()}
    main = {n: c for n, c in cells.items() if "noisier" not in n}
    wanted = {f"{ls} {r}" for ls in definitions.load_ls() for r in definitions.RELEASES}
    capped = {n: c for n, c in main.items() if not c["enough"]}
    judged = [cells.get(f"{n} noisier world") if n in capped else c for n, c in main.items()]
    kernels = {Kernel(definitions.load_ls()[n[:5]]["kernel"]).name for n, c in cells.items() if c["engine"] == "NumPy" and c["pass"]}
    ok = set(main) == wanted and all(c and c["pass"] for c in judged) and len(kernels) == len(Kernel)
    decisive = [c[k] for c in judged if c for k in ("coll", "serious")]
    different = len({data["use"][n] for n in main})
    value = (f"{sum(bool(c and c['pass']) for c in judged)} of {len(wanted)} cells ({different} of them different) agree in collisions and serious harm (largest deviation {max(abs(v['ratio'] - 1) for v in decisive):.1%}, "
             f"largest |z| {max(abs(v['z']) for v in decisive):.1f}); {len(kernels)} of {len(Kernel)} kernels also with the NumPy kernel")
    notes = ["Judged are collisions and serious harm; the rule was committed before the deciding cell LS-04 existed. For the very first cells the times of the commits cannot show the order"]
    for ls, name in {n[:5]: n for n in capped}.items():
        c, x = capped[name], cells[f"{name} noisier world"]
        notes.append(f"{ls} had only {c['collisions']:,} collisions at the cap of {c['runs']:.1g} runs, so SPEC judges it in a noisier world. That substitute is the weaker test: the line integration itself has an error of "
                     f"{x['coll']['truth_rse']:.0%} (collisions) and {x['serious']['truth_rse']:.0%} (serious) there. The capped cell says more: ratio {c['coll']['ratio']:.3f}, z = {c['coll']['z']:.1f}")
    for ls in sorted({n[:5] for n, c in main.items() if not c["hb"]["ok"]}):
        here, there = next(c["hb"] for n, c in main.items() if n.startswith(ls)), next((c["hb"] for n, c in cells.items() if n.startswith(ls) and "noisier" in n), None)
        notes.append(f"P(HB) of {ls} is outside the limits: brute force / line integration {here['ratio']:.3f}, z = {here['z']:.1f}" + (f"; {there['ratio']:.3f} in the noisier world" if there else "")
                     + ". It looks like a small real error, and nobody has explained it. Read for every quantity, the metric would be missed here")
    return _row("M3", MET if ok else MISSED, value, file, ". ".join(notes))


def _fingerprint(name: str) -> str:
    """Digest of the present truth for a comparison '<LS> <release>[ noisier world[, NumPy kernel]]' of check_m3."""
    p = truth.block(name.split()[1], name.split()[0])
    return truth.digest(noisier(p) if "noisier" in name else p)[:16]


def m4() -> dict:
    file = "evidence/audit/coverage.json"
    data = _load(ROOT / file) or {}
    if "bounds" not in data or "composite" not in data:
        have = data.get("bounds")
        text = f"{sum(r['ok'] for r in have['rows'])} of {len(have['rows'])} simulations of single bounds reach their coverage" if have else None
        return _row("M4", OPEN, text, file, "the coverage of the composite bound q^U against nature's q is missing (needs the raw replicates of rx1.audit.oc)" if have else "no evidence yet")
    rows, cells = data["bounds"]["rows"], data["composite"]["cells"]
    used = [r for r in rows if r["used_as"] != "0.95"]
    lowest = min(cells, key=lambda k: cells[k]["covered"])
    medians = {k: float(np.median([r["median_bound_over_truth"] for r in used if r["bound"] == k and r["median_bound_over_truth"]])) for k in dict.fromkeys(r["bound"] for r in used)}
    least, n = cells[lowest]["covered"], [c["replicates"] for c in cells.values()]
    whole = f"in every one of {min(n)} to {max(n)} replicates in all {len(cells)} cells" if least == 1 else f"in {least:.1%} of the replicates ({lowest}) or more"
    value = f"{sum(r['ok'] for r in rows)} of {len(rows)} simulations reach their coverage, {min(r['repetitions'] for r in rows):,} repetitions each; composite q^U covers nature's q {whole}"
    bad = [f"{r['problem']} at {r['confidence']:.4f}: {r['coverage']:.4f}" for r in rows if not r["ok"]]
    stale = _changed_since(data["composite"])
    reason = (f"below nominal: {bad}. " if bad else "") + "Median bound / truth at the confidences used: " + ", ".join(f"{k} {v:.2g}" for k, v in medians.items()) \
        + f". The composite has no threshold; its median is {min(c['median_bound_over_truth'] for c in cells.values()):.2g} to {max(c['median_bound_over_truth'] for c in cells.values()):.2g} times the truth"
    return _row("M4", OPEN if stale else MET if data["bounds"]["valid"] else MISSED, value, file, f"composite: {_other_code(stale)}" if stale else reason)


BEFORE = "Evidence from before the review of the verdict study (R-17); its fields will change. "


def _audit(metric: str, file: str, key: str) -> tuple[dict | None, dict]:
    """(content of an audit file that belongs to this code and has the metric, row if there is none)."""
    data = _load(ROOT / file)
    if data is None or key not in data:
        return None, _missing(metric, file)
    if changed := _changed_since(data):
        return None, _row(metric, OPEN, None, file, _other_code(changed))
    return data, {}


def _reviewed(content: dict) -> bool:
    return "constructed_by_the_reviewer" in content


def m5a() -> dict:
    file, other = "evidence/audit/oc.json", m5b()
    d, none = _audit("M5a", file, "M5a")
    if d is None:
        return none
    m = d["M5a"]
    beside = f"Beside it M5b, which has no threshold: {other['value'] or other['reason']}"      # SPEC 2: M5b is quoted wherever M5a is
    if "independent_sets" not in m:                                  # the file from before the review
        text = f"no unsafe release accepted; simulation error of the accelerated model at most {m['value']:.2%}, which is no limit for the process ({m['where']})"
        return _row("M5a", MET if m["met"] else MISSED, text, [file, *other["evidence"]], BEFORE + beside, "" if m["met"] else text)
    groups, full = {g: x for g, x in m["independent_sets"].items() if g.startswith("known risk")}, m["complete_programmes_with_an_unsafe_system"]
    known = [v for x in groups.values() for v in x.values()]
    most, sets = max(v["count"] for v in known), min(v["sets"] for v in known)
    text = f"{'up to ' if most else ''}{most} of {sets} independent sets of drives per criterion accepted; at most {100 * m['value']:.1f} % at 95 %"
    why = [f"The same sets serve every criterion and every ratio of true risk to criterion ({', '.join(next(iter(groups.values())))}), so the limit holds for each of them, not for all together",
           f"The smallest of the modelled total bounds is {m['smallest_upper_total_in_A']:.2f} A, {m['allowed_total_in_A']:.1f} A is allowed: the distance is the stronger argument",
           f"Complete programmes with an unsafe system: {full['count']} of {full['programmes']} accepted" + (f", upper limit {full['upper_95']:.0%}" if full["upper_95"] is not None else ""),
           "The thousands of accelerated programmes are drawn from these same drives; they describe the model and add no evidence about the process",
           f"Assumed: {m['assumes']}", beside]
    return _row("M5a", MET if m["met"] else MISSED, text, [file, *other["evidence"]], ". ".join(why), "" if m["met"] else text)


def m5b() -> dict:
    file = "evidence/audit/blindzone.json"
    d, none = _audit("M5b", file, "M5b")
    if d is None:
        return none
    shares = d["M5b"]["one_condition_of_any_size_carries_the_excess"]
    if not shares:
        return _row("M5b", OPEN, None, file, "no unsafe system with a condition outside the claim was run yet")

    def told(lines: dict) -> str:
        low, high = (f"{100 * f(v['upper_95'] for v in lines.values()):.0f}" for f in (min, max))
        return ", ".join(f"{v['released']} of {v['conditions']} at {r} A" for r, v in lines.items()) + f"; at most {low if low == high else f'{low} to {high}'} % at 95 %"

    text = f"accepted although unsafe, only conditions truly outside the claim: {told({r: v['outside_the_claimed_size'] for r, v in shares.items()})}"
    return _row("M5b", REPORTED, text, file, f"SPEC 2 gives no threshold, so this number is reported and cannot be met. Together with the conditions that fell inside the claimed size: {told(shares)}. "
                "The ratios share conditions and seeds, so they do not add up. The limits are wide, and only conditions that act on the detection distance were tried: no proof for anything else")


def m6() -> dict:
    file = "evidence/audit/oc.json"
    d, none = _audit("M6", file, "M6")
    if d is None:
        return none
    m, beside = d["M6"], d["M6"].get("beside", {})
    low = {k: v for k, v in m["lower_limits"].items() if "rows" not in k}
    why = ["Lower limits of the share accepted: " + ", ".join(f"{k} {v:.2f}" for k, v in low.items())]
    why += [f"random worlds {m['lowest_lower_limit_random_worlds']:.2f}" if m.get("lowest_lower_limit_random_worlds") is not None else "random worlds: none evaluated"]
    if (three := beside.get("all three groups at 0.3")) and "over_replicate_sets_5" in three["accept"]:
        why.append(f"all three groups at 0.3 together {three['accept']['over_replicate_sets_5']:.2f}")
    full, short = beside.get("R1.2 of RX-1 as it is, full programmes"), f"{m['where']}: lower limit {m['value']:.2f} of the share accepted"
    if full:
        risk = max(m["rx1"]["R1.2 of RX-1 as it is"]["true_risk_in_A"].values())
        short = f"R1.2 is safe (true risk {risk:.2f} A) and was accepted in {full['accept']['count']} of {full['programmes']} programmes"
    return _row("M6", MET if m["met"] else MISSED, f"lowest 95 % lower limit of the share accepted {m['value']:.2f} ({m['where']})", file, ("" if _reviewed(d) else BEFORE) + "; ".join(why) + (f". {short}" if full else ""), "" if m["met"] else short)


def m7() -> dict:
    files = ["evidence/audit/defects.json", "evidence/audit/official_checks.json"]
    data = _load(ROOT / files[0])
    if data is None:
        return _missing("M7", files[0])
    o, s, f = data["open"], data["sealed"], data["false_alarms"]
    share = "not counted yet" if f["share"] is None else f"{f['with_a_failed_check']} of {f['programmes']} clean programmes ({f['share']:.1%}, upper limit {f['upper_95']:.1%})"
    value = f"{o['detected']} of {o['of']} open and {s['detected']} of {s['of']} sealed defects found; false alarms: {share}"
    notes, spare = [f"Missed: {', '.join(o['missed'] + s['missed']) or 'none'}"], o["detected"] - LIMITS["open defects"]
    notes += [f"Found only by the critical checks of the verdict: {', '.join(o['only_by_the_verdict'] + s['only_by_the_verdict'])}"] if o["only_by_the_verdict"] + s["only_by_the_verdict"] else []
    notes += ["Exactly at the threshold"] if spare == 0 else []
    simulated = [k.split()[0] for k, v in data["variants_not_counted"].items() if k.endswith(" replicate") and not v["detected"] and data["defects"][k.split()[0]]["detected"]]
    notes += [f"{', '.join(simulated)} needs the real simulation of its scenario, as the official run has it; in a replicate nothing finds it, and {o['detected'] - len(simulated)} of {o['of']} would be left. "
              f"The {f['programmes']} clean programmes are replicates, so its check had nothing to compare there and its false alarms were not measured"] if simulated else []
    notes += ["The author of the checks knew the open list D1 to D12; only the sealed defects say something about mistakes that nobody had in mind"]
    first = [v["detected"] for v in data["sealed_defects"].values()][:6]
    notes += [f"SPEC planned 6 sealed defects with a target of {LIMITS['sealed defects']}; {s['of']} were written and the target stayed. The first six alone: {sum(first)} of {len(first)}"]
    c = data.get("clean_controls")
    notes += [f"“Clean” means a world that equals the first assumptions of the team. Of the {c['programmes']} clean controls of the table, in worlds built for the defects, {c['with_a_failed_check']} have a failing check: "
              + "; ".join(f"`{k}` in {v['programmes']}" + (" (all with the real simulation of one scenario inside a replicate, a mixture that this check does not know)" if v["programmes"] == v["with_the_real_simulation_of_one_scenario"]
                                                       else f" (“{v['example']}”)") for k, v in c["by_check"].items()) + ". They count for no defect"] if c else []
    changed = _changed_since(data) + ([] if data["checks"]["sha256"] == hashlib.sha256((ROOT / "rx1" / "process" / "checks.py").read_bytes()).hexdigest() else ["rx1/process/checks.py"])
    if changed:
        return _row("M7", OPEN, value, files, ". ".join([_other_code(changed), *notes]))
    if not (o["complete"] and s["complete"] and f["programmes"] >= f["planned"]):
        return _row("M7", OPEN, value, files, ". ".join([f"not complete: {f['programmes']} of {f['planned']} clean programmes" if f["programmes"] < f["planned"] else "not all defects were run", *notes]))
    ok = o["detected"] >= LIMITS["open defects"] and s["detected"] >= LIMITS["sealed defects"] and f["share"] <= LIMITS["false alarms"]
    return _row("M7", MET if ok else MISSED, value, files, ". ".join(notes), "" if ok else value)


def m8() -> dict:
    file = "evidence/audit/blindzone.json"
    d, none = _audit("M8", file, "M8")
    if d is None:
        return none
    m = d["M8"]
    text = f"prediction holds in {m['value']} of {len(m['bins'])} bins, {m['worlds']} worlds"
    fit = m["bins_in_which_drives_without_a_find_fit"]
    why = [f"Largest undetected contribution: {m['largest_undetected_part_in_A']:.3g} A",
           f"Counting the drives without a find instead of the releases, the prediction of the blind zone fits in {fit} of {len(m['bins'])} bins"]
    if not m["met"] and fit == len(m["bins"]):
        why.append(f"The metric counts releases and stays missed. {m['reason']}")
    return _row("M8", MET if m["met"] else MISSED, text, file, ". ".join(why), "" if m["met"] else text)


def m9() -> dict:
    """>= 3 documented routes with sources for every row of SPEC 7; >= 2 executed where something is computed; a failure case for each executed one."""
    files = ["../knowledge/routes.yaml", "evidence/audit/routes.json"]
    done = _load(ROOT / files[1])
    if done is None:
        return _missing("M9", files[1])
    steps = {s["id"]: s["routes"] for s in yaml.safe_load((KNOWLEDGE / "routes.yaml").read_text(encoding="utf-8"))}
    table = re.search(r"^## 7\. .*?\n\| Step.*?\n\|[-|]+\n(.*?)\n\n", (ROOT / "SPEC.md").read_text(encoding="utf-8"), re.M | re.S).group(1)
    wanted = {KNOWN[line.split("|")[1].strip()]: line.split("|")[1].strip() for line in table.splitlines()}
    why, executed = [], [r for r in done["routes"] if r["status"] == "executed"]
    for step, name in wanted.items():
        documented = [r for r in steps.get(step, []) if r["sources"]]
        ran = sum(r["step"] == step for r in executed)
        if len(documented) < LIMITS["routes per step"]:
            why.append(f"'{name}' has {len(documented)} documented routes with sources in knowledge/routes.yaml")
        elif step not in ARGUMENT_STEPS and ran < LIMITS["executed per step"]:
            why.append(f"'{name}': {ran} executed route, {LIMITS['executed per step']} are asked for")
    without = [r["id"] for r in executed if not r.get("failure_case")]
    why += [f"no failure case: {without}"] if without else []
    good = len(wanted) - len({w.split("'")[1] for w in why if w.startswith("'")})
    return _row("M9", MISSED if why else MET, f"{good} of {len(wanted)} steps of SPEC 7; {len(executed)} routes executed, {len(executed) - len(without)} with a failure case", files, "; ".join(why), "; ".join(why))


def m10(t: dict) -> dict:
    files = ["../knowledge/sources.yaml", "evidence/audit/links.json", "evidence/audit/trace.json"]
    links = _load(ROOT / files[1])
    sources = yaml.safe_load((KNOWLEDGE / "sources.yaml").read_text(encoding="utf-8"))
    status = {k: sum(s.get("status") == k for s in sources) for k in dict.fromkeys(s.get("status") for s in sources)}
    unlabelled = [p for p in t["problems"] if "has no label" in p]
    value = f"{len(sources)} sources with a reading status ({', '.join(f'{v} {str(k).replace(chr(95), chr(32))}' for k, v in status.items())}); {len(unlabelled)} numbers without a label in the work products"
    if links is None or set(links["sources"]) != {s["id"] for s in sources} or links["blocked"]:
        return _row("M10", OPEN, value, files, "whether the identifiers resolve has not been checked for this list" + (f"; {len(links['blocked'])} requests did not leave the machine" if links else " (`--links`, needs a network that lets the requests out)"))
    dead = links["without_an_answer"]
    why = ([f"no answer from {dead}"] if dead else []) + ([f"without a reading status: {status[None]}"] if None in status else []) + unlabelled[:3]
    pages, observed = sum(str(v.get("how", "")).startswith("page fetched") for v in links["sources"].values()), sum(v["status"] is not None for v in links["sources"].values())
    seen, all_ = links["identifiers"] - len(dead), links["identifiers"]
    how = (f"{seen} of {all_} identifiers answered a request" if observed == all_ else
           f"{seen} of {all_} identifiers were seen with the matching title, {pages} in a fetched page and {seen - pages} in a search result; no HTTP status was observed")
    note = "“Seen” is weaker than “resolves”: the address was found with its title, many pages as stored copies, but no request of the check program reached a source" if observed < all_ else ""
    return _row("M10", MISSED if why else MET, f"{how} ({links['date']}); {value}", files, "; ".join(why + [note] * bool(note)), "; ".join(why))


def m11() -> dict:
    file, runs = "evidence/audit/manual.json", (_load(AUDIT / "manual.json") or {}).get("M11", [])
    runs = {r["command"]: r for r in runs if None not in r.values()}
    need = ("make verify", "make verify-full")                       # SPEC 2
    text = "; ".join(f"`{k}` {r['result']} in {r['seconds'] / 60:.0f} min on {r['cores']} cores (commit {r['commit'][:7]})" for k, r in runs.items()) or None
    broken = [k for k in need if k in runs and (runs[k]["result"] != "pass" or runs[k]["seconds"] > LIMITS[k])]
    wait = [f"`{k}` " + ("was not measured" if k not in runs else f"ran on more than {LIMITS['cores']} cores") for k in need if k not in runs or runs[k]["cores"] > LIMITS["cores"]]
    if not runs:
        return _row("M11", OPEN, None, file, "to be measured from a fresh clone at the end (evidence/audit/manual.json)")
    return _row("M11", MISSED if broken else OPEN if wait else MET, text, file, "; ".join([f"`{k}` failed or took longer than {LIMITS[k] / 60:.0f} min" for k in broken] + wait))


def m12() -> dict:
    """Rounds of the reading test, each counted by its key as it was written before the answers (R-19). The last round decides; every round is shown."""
    file, v = "evidence/audit/manual.json", (_load(AUDIT / "manual.json") or {}).get("M12")
    rounds = (v or {}).get("rounds") or []
    if not rounds or any(None in (*r.values(), *(r["correct"] or [None])) for r in rounds):
        return _row("M12", OPEN, None, file, "to be measured with fresh readers at the end (evidence/audit/manual.json)")
    state = [MET if np.median(r["correct"]) >= LIMITS["median correct"] else MISSED for r in rounds]
    text = "; ".join(f"round {i}: {', '.join(map(str, r['correct']))} of {v['questions']} correct, median {np.median(r['correct']):g}, {st}" for i, (r, st) in enumerate(zip(rounds, state), 1))
    if any(not (ROOT / r["file"]).is_file() or len(r["correct"]) < LIMITS["readers"] for r in rounds) or v["questions"] != LIMITS["questions"]:
        return _row("M12", OPEN, text, file, f"{LIMITS['readers']} readers, {LIMITS['questions']} questions and the file with questions and answers are asked for")
    return _row("M12", state[-1], text, [file, *(r["file"] for r in rounds)],
                "; ".join(f"round {i}: {r['remark']}" for i, r in enumerate(rounds, 1)) + ". Who wrote the questions, and that the readers had only the documents, the scorecard cannot check")


def can_be_fitted(line: dict | None) -> bool:
    """Is this tail of nature one of the tails that the process can fit? Its three families with their ranges, the start of the Pareto tail frozen in the plan. The
    twin block built from nature's own numbers is then identical to nature's block (tests), dependence and speed effect included."""
    line = line or {"family": "normal"}
    if line["family"] == "gpd":
        return line["tail"] == PARETO_START and credibility.XI[0] <= line["xi"] <= credibility.XI[1]
    return line["family"] == "normal" or (line["family"] == "t" and credibility.ETA[0] <= 1 / line["nu"] <= credibility.ETA[1])


def m13() -> dict:
    """The envelope alone, as SPEC 4 names it: a factor of its own beside the parameter uncertainty (R-17 no. 1). Both together stand beside it."""
    file = "evidence/audit/oc.json"
    d, none = _audit("M13", file, "M13")
    if d is None:
        return none
    m = d["M13"]
    cells = [c for v in m["cells"].values() for c in v.values()]
    alone, both = m["covered_without_parameter_factor"], m["covered"]
    good = sum(c["covered_without_parameter_factor"] >= LIMITS["cells covered"] for c in cells)
    text = f"largest of the three tail models alone: covers the true q of the listed conditions in {alone:.1%} of the replicates (mean over {len(cells)} cells)"
    worlds, lines = getattr(oc, "BEYOND", {}) | getattr(oc, "REVIEWER_TAILS", {}), nature_params.load_world(None)["ls"]
    right = [can_be_fitted(d["set"].get("line")) for d in lines.values()]

    def told(k: str, v: dict) -> str:
        stopped = v["drives_rejected_by_a_check"]["no tail family fits in a scenario"]
        return f"{k} {v['covered']:.0%}" + (f" (the fit check stops {stopped:.0%} of the drives)" if stopped else "")

    away = {inside: [told(k, v) for k, v in m["outside_the_family"].items() if can_be_fitted(worlds.get(k, {}).get("line")) == inside] for inside in (True, False)}
    why = [f"{good} of the {len(cells)} cells of scenario, tier and release reach {LIMITS['cells covered']:.0%}",
           *([f"{m['distinct_cells']['cells']} of the cells are distinct, covered in {m['distinct_cells']['covered_without_parameter_factor']:.1%}"] if "distinct_cells" in m else []),
           "Unlisted conditions are not in this q; they are the matter of the unlisted term",
           f"With the parameter factor of each model, which is what enters the verdict, {both:.1%}: the parameter factor carries the coverage, not the choice of models",
           f"In {sum(right)} of {len(right)} scenarios of RX-1 one of the three models is the true one, so this measures fitted parameters, not a wrong model",
           f"Harder worlds that the three models can still represent, bound with parameter factor: {', '.join(away[True]) or 'none run'}",
           f"Worlds in which none of the three is right: {', '.join(away[False]) or 'none run'}. The protection there is the fit check, not the envelope. Few drives in each world: an indication, no rate"]
    return _row("M13", MET if alone >= LIMITS["cells covered"] else MISSED, text, file, ("" if _reviewed(d) else BEFORE) + ". ".join(why), f"the largest of three tail models alone covers the truth in {alone:.1%} of the replicates, {LIMITS['cells covered']:.0%} are asked for")


def m14() -> dict:
    file = "evidence/audit/field.json"
    d, none = _audit("M14", file, "M14")
    if d is None:
        return none
    m = d["M14"]
    parts = [f"{k.replace('_', ' ')}: {v['sum']:.2g} serious harms, median {v['median_hours']:,.0f} h to the alarm ({'met' if v['met'] else 'missed'})" for k, v in m["conditions"].items()]
    parts += [f"conditions {k} the claim: {v['can_escape_and_break_A']} of {v['conditions']} can break a criterion and escape the drive, at least {v['smallest_harm_before_the_alarm']:.2g} harms before the alarm, "
              f"{'some meet' if v['any_meets_the_limit'] else 'none meets'} the limit" for k, v in m.get("escaped_conditions", {}).items() if v["can_escape_and_break_A"]]
    name, rare = max(m["conditions"].items(), key=lambda x: x[1]["median_years"])
    why = ["; ".join(parts), f"A condition as rare as the {name.replace('_', ' ')} raises an alarm only after {rare['median_years']:.0f} fleet years, and until then {rare['sum']:.2g} serious harms are expected: practically none"]
    if not any(v["can_escape_and_break_A"] for v in m["escaped_conditions"].values()):
        why.append(f"None of the {sum(v['conditions'] for v in m['escaped_conditions'].values())} random conditions can break a criterion and escape the drive. One that did would cost at least "
                   f"{min(m['least_harm_of_any_condition_that_breaks_A_and_escapes_with_5_percent'].values()):.2f} serious harms before its alarm and could not meet the limit")
    plans = d["false_alarms"]["SPI-11_over_many_plans"].values()
    early = [100 * v["alarm_within_one_year"] for v in plans]
    why.append(f"Beside the metric: SPI-11 (friction) raises a false alarm within a year in {min(early):.0f} to {max(early):.0f} % of the field plans instead of {100 * max(v['error_rate_of_the_plan'] for v in plans):.3g} %, "
               "because its limit is estimated and taken as exact")
    text = f"at most {m['value']:.2g} expected serious harms before the alarm"
    return _row("M14", MET if m["met"] else MISSED, text, file, ". ".join(why), "" if m["met"] else text)


# ---- output --------------------------------------------------------------------------------------------------------------------------------------

def closure(metrics: list[dict]) -> dict:
    """S1 to S4 of SPEC 1 from the metrics that carry them, and the first sentences of the scorecard."""
    rows = {m["id"]: m for m in metrics}
    spec = dict(re.findall(r"^\| (S\d) \| \*\*(.*?)\*\* \|", (ROOT / "SPEC.md").read_text(encoding="utf-8"), re.M))
    parts = []
    for k, ids in CLOSURE.items():
        bad, wait = [i for i in ids if rows[i]["status"] == MISSED], [i for i in ids if rows[i]["status"] == OPEN]
        why = [f"{i}: {rows[i].get('in_short') or rows[i]['value']}" for i in bad] + ([f"{', '.join(wait)} not measured"] if wait else [])
        parts.append({"id": k, "name": spec[k], "metrics": {i: rows[i]["status"] for i in (*ids, *BESIDE.get(k, ()))}, "state": "fails" if bad else "open" if wait else "holds", "why": "; ".join(why)})
    states = [p["state"] for p in parts]
    closed = all(x == "holds" for x in states)
    first = "RX-1 is closed in the sense of SPEC 1." if closed else "RX-1 is not closed." if "fails" in states else "Whether RX-1 is closed is open."
    reason = " ".join(f"{p['id']} ({p['name'].lower()}) {'is open' if p['state'] == 'open' else p['state']}: {p['why']}." for p in parts if p["state"] != "holds")
    return {"closed": closed, "sentence": first, "reason": f"SPEC 1 calls SOTIF closed only if S1 to S4 all hold. {reason}".strip(), "parts": parts,
            "note": "SPEC 1 names no metrics for S1 to S4. This assignment was made after the results, along its words (R-17). M5b has no threshold: it is shown with S4 and carries nothing. M9 to M12 say how the work was done; they carry none of the four."}


# How the reading of a metric changed after a result (the thresholds never did): from the history of the repository and the two reviews of 2026-12-24.
READINGS = ("The metrics and their thresholds were fixed before the first result; how they are read was not, in three cases. M6: R1.2 itself was moved into the decision after its first three programmes, which made it harder. "
            "M9: a reading made after the routes had run counted one route twice; it is withdrawn. M2 and M13: read more strictly after the reviews of 2026-12-24.")
SCOPE = ("Nature and simulator share the same equations; only parameters and hidden conditions differ. So true verdicts show that the statistics are consistent, not that the approach finds what a real team did not think of. "
         "Of the unknown scenarios of Clause 11, RX-1 tests one kind only: unlisted conditions in known scenario types. New scenario types are excluded by stipulation (AS-05).")


def summary() -> str:
    """The result in three sentences, from the evidence: M5a never without M5b, and what the process accepts."""
    d, blind = _load(AUDIT / "oc.json"), _load(AUDIT / "blindzone.json")
    if d is None or blind is None or _changed_since(d) or _changed_since(blind):
        return ""
    outside = [v["outside_the_claimed_size"] for v in blind["M5b"]["one_condition_of_any_size_carries_the_excess"].values()]
    low, high = (f([v["conditions"] for v in outside]) for f in (min, max))
    yes = [x["0.3"]["accept"]["share"] for x in d["operating_characteristic"]["by_criterion"].values() if x["0.3"]["inside_the_domain_of_M6"]]
    worlds = [g["share"] for g in d["M6"]["random_worlds"]["groups"].values()]
    span = lambda v: f"{100 * min(v):.0f} to {100 * max(v):.0f} %"
    return (f"The process accepted no unsafe release, but not the safe R1.2 either. Unsafe systems: {m5a()['value']}; with a condition outside the claim {max(v['released'] for v in outside)} of {low} to {high}, "
            f"at most {span([v['upper_95'] for v in outside])}. Safe systems: RX-1 without its two frequent hidden conditions and one group of road users at 0.3 of the limit is accepted in {span(yes)} of the programmes, "
            f"other invented worlds in {span(worlds)} (mean per group of road users; M6 asks for 80 %).")


def scorecard() -> dict:
    t = trace_evidence()
    _write(AUDIT / "trace.json", t)
    metrics = [m1(t), m2(t), m3(), m4(), m5a(), m5b(), m6(), m7(), m8(), m9(), m10(t), m11(), m12(), m13(), m14()]
    return {"step": "scorecard", "note": "Audit of the fictional RX-1. Rates are 100 times larger than realistic.", "counts": {s: sum(m["status"] == s for m in metrics) for s in (MET, MISSED, REPORTED, OPEN)},
            "closure": closure(metrics), "summary": summary(), "scope": SCOPE, "readings": READINGS, "remarks": {r: x for r in definitions.RELEASES if (x := assumption_remark(r))}, "metrics": metrics}


def _cell(text) -> str:
    return "" if text is None else str(text).replace("|", "\\|").replace("\n", " ")


def _links(row: dict) -> str:
    return ", ".join(f"[{f.split('/')[-1]}]({f})" for f in row["evidence"])


def _carried_by(part: dict) -> str:
    told = lambda ids: ", ".join(f"{i} {part['metrics'][i]}" for i in ids)
    return told(CLOSURE[part["id"]]) + (f"; beside it {told(BESIDE[part['id']])}" if part["id"] in BESIDE else "")


def markdown(card: dict) -> str:
    n, c = card["counts"], card["closure"]
    out = ["# Scorecard of the mock SOTIF programme RX-1", "",
           f"**{c['sentence']}** {c['reason']}", "", card["summary"], "",
           "| | Closure (SPEC 1) | Carried by | State |", "|---|---|---|---|",
           *[f"| {p['id']} | {p['name']} | {_carried_by(p)} | **{p['state']}** |" for p in c["parts"]], "", c["note"], "",
           f"RX-1 is a fictional robotaxi in a fictional city, and its rates are {SCALE:g} times larger than realistic: the confirmatory drive of {strategy.HOURS:,} h stands for {strategy.HOURS * SCALE:,.0f} h at real scale (8 · 10⁷), which no "
           "pre-release programme can drive. “Met” refers to one metric only, in worlds like this one. Nothing here means that SOTIF is solved, and nothing is evidence about a real vehicle. Work products, code and reviews were made by AI agents; "
           "no human assessor has looked at them.", "", card["scope"], "",
           f"**{n[MET]} met, {n[MISSED]} missed, {n[REPORTED]} reported, {n[OPEN]} not measured.** {card['readings']} Thresholds: [SPEC.md](SPEC.md), section 2. This file is written by `python3 -m rx1.audit.scorecard` from the evidence files; "
           "a metric without evidence is “not measured”, one without a threshold is “reported”.", "", "| ID | Question | Result | Value | Threshold | Evidence |", "|---|---|---|---|---|---|"]
    out += [f"| {m['id']} | {_cell(m['sentence'])} | **{m['status']}** | {_cell(m['value'])} | {_cell(m['threshold'])} | {_links(m)} |" for m in card["metrics"]]
    out += ["", "## Reasons and remarks", ""] + [f"- **{m['id']}** ({m['status']}): {_cell(m['reason'])}" for m in card["metrics"] if m["reason"]]
    return "\n".join(out + _official_table() + _defect_table()) + "\n"


def _found(v: dict) -> str:
    names = list(v["by_checks"].items())
    text = ", ".join(f"`{k}` ({n})" for k, n in names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else "")
    short = lambda k: k if len(k) <= 48 else k[:45].rsplit(" ", 1)[0] + " …"
    critical = f"verdict: {', '.join(f'“{short(k)}” ({n})' for k, n in list(v['by_the_verdict'].items())[:2])}" if v["by_the_verdict"] else ""
    return "; ".join(x for x in (text, critical) if x) or "**nothing**"


def _remarks_on(d: dict) -> list[str]:
    """D8: the check that was made for it is silent, because the evidence keeps the plan that was frozen."""
    v = d["defects"]["D8"]
    if "plan_hash_unchanged" in v["by_checks"] or not v["detected"]:
        return []
    return [f"D8 is found by a recount against the frozen level (`{next(iter(v['by_checks']))}`) and by the verdict, not by `plan_hash_unchanged`, the check made for it: the evidence still holds the old plan. "
            "The process has a guard that stops the programme at once; for this test it was set to report only, so that the checks could be asked.", ""]


def _defect_table() -> list[str]:
    d = _load(AUDIT / "defects.json")
    if d is None:
        return []
    head = ["| ID | Clause | Planted mistake | Found in | Found by (number of seeds) | Verdict by the numbers alone, if nobody notices: clean -> with the defect (number of seeds) |", "|---|---|---|---|---|---|"]
    rows = lambda part: [f"| {k} | {v['clause']} | {_cell(v['title'])} | {v['detected_in']} of {v['seeds_run']}{'' if v['detected'] or not v['seeds_run'] else ' (**missed**)'} | {_found(v)} | {_cell(v['effect'])} |" for k, v in part.items()]
    return ["", "## M7: planted defects", "", f"A defect counts as found if in at least {d['detected_if_at_least']} of {len(d['seeds'])} seeds a named check fails that passes in the clean programme of the same world. D1 to D12 are the open list of SPEC 8. "
            "S01 to S10 were written by an agent that had not seen the checks. The author of the checks had read the open list, so D1 to D12 show that checks written for these mistakes work; only S01 to S10 "
            "say something about mistakes that nobody had in mind.", "", *head, *rows(d["defects"]), *rows(d["sealed_defects"]), "", *_remarks_on(d), "What a check would have to look at, written after the run (no check was changed):", "",
            *[f"- **{k}**: {v['a_check_that_would_find_it']}" for part in ("defects", "sealed_defects") for k, v in d[part].items() if "a_check_that_would_find_it" in v], "", "Other readings of the same defects, not counted:", "", *head, *rows(d["variants_not_counted"])]


def assumption_remark(release: str) -> str:
    """Ruling R-15: does the verdict of a release rest on the cap AS-02 although the indicator for it (SPI-13) fired in the drive before? From the evidence files."""
    before = definitions.RELEASES[definitions.RELEASES.index(release) - 1] if release != definitions.RELEASES[0] else None
    alarms = [a for a in (_load(EVIDENCE / before / "operation.json") or {"result": {}})["result"].get("alarms_on_the_drive", []) if a["spi"] == "SPI-13"] if before else []
    v = (_load(EVIDENCE / release / "verdict.json") or {"result": {}})["result"]
    if not alarms or v.get("outcome") in (None, "reject"):
        return ""
    least = _load(EVIDENCE / before / "operation.json")["result"]["field_plan"]["indicators"]["SPI-13"]["limit"]["share of the expected detection distance"]
    blind = {k: ((t["total_upper"] - t["U"] + t["U_blind_detection"]) / t["limit"], t["total_upper"] / t["limit"], 1 - t["share_of_A"]["reserve HB-6"]) for k, t in v["criteria"].items()}
    worst = max(blind, key=lambda k: blind[k][0])
    names = {"ped": "pedestrians", "two": "two-wheeler riders", "occ": "occupants"}
    seen = " and ".join("{value:.1%} ({what})".format(**x) for x in alarms)
    listed = [f["key"].replace("_", " ") for f in _load(EVIDENCE / release / "plan.json")["result"]["plan"]["conditions"]["findings"]]
    who = f"{worst.split('-')[2]} harm to {names[worst.split('-')[1]]}"
    both = {k: t["total_upper_if_recognition_fails_with_detection"] / t["limit"] for k, t in v["criteria"].items()}
    group = worst.split("-")[1]
    return (f"Two doubts stand beside the verdict of {release}; neither caused it. (1) AS-02 broke once, the cap on harm per encounter with an unlisted condition: in the drive of {before} unlisted conditions left "
            f"{seen} of the usual detection distance, and the cap is argued down to {least:.0%} only (the audit shows that in the worst case it fails already at that edge). With the value for blind detection the bound for {who} is "
            f"{blind[worst][0]:.2f} A instead of {blind[worst][1]:.2f} A, limit {blind[worst][2]:.1f} A (ruling R-15). Listed since then: {', '.join(listed) or 'nothing'}. "
            f"(2) DF-05: the bound takes the recognition of wet road and occluders as independent of the detection distance, and no test shows it. If both fail together, it is "
            f"{both[f'AC-{group}-fatal']:.1f} A for fatal and {both[f'AC-{group}-serious']:.1f} A for serious harm to {names[group]}")


def _full_runs_line() -> str:
    """R-03 no. 4 in one sentence."""
    asked = "Ruling R-03 no. 4 asks for three complete programmes with real simulation runs, because the studies of M5, M6 and M8 draw the counts instead of simulating them."
    d = _load(AUDIT / "full_runs.json")
    if d is None or _changed_since(d):
        return f"{asked} So far there is one, the official run."
    told = []
    for r, outcomes in d["outcomes"].items():
        lines = [x[r] for x in d["runs"].values() if r in x]
        driven = [x for x in lines if x["driven"]]
        text = f"{r} {', '.join(outcomes)}"
        if driven:
            text += f" (largest upper bound {', '.join(format(x['largest_in_A'], '.2f') for x in driven)} A; encounters with an unlisted condition {', '.join(str(x['unlisted_encounters']) for x in driven)})"
        told.append(text)
    same = "The outcomes are the same in every programme" if all(d["same_outcome"].values()) else f"The outcomes differ for {', '.join(r for r, x in d['same_outcome'].items() if not x)}"
    return f"{asked} There are {len(d['runs'])}, with seeds {', '.join(d['runs'])}: {'; '.join(told)}. {same}. That few programmes are an indication, no rate ([full_runs.json](evidence/audit/full_runs.json))."


def _official_table() -> list[str]:
    d, found = _load(AUDIT / "official_checks.json"), {r: _load(EVIDENCE / r / "verdict.json") for r in definitions.RELEASES}
    out = ["", "## The official run", "", "One run with seed 1, frozen before it started. The checks are those of M7; one that fails here is a finding about the release or the process, and no check was changed because of it.", ""]
    for release, v in found.items():
        if v is None:
            continue
        c = d["releases"].get(release) if d else None
        line = f"- **{release}: {v['result']['outcome']}.** "
        if c:
            line += f"{c['passed']} of {c['checks']} checks pass" + (f", {c['not_applicable']} do not apply because the release was stopped at the gate before the drive" if c["not_applicable"] else "") + "."
            line += "".join(f" `{k}` fails: {_cell(m)}." for k, m in c["failed"].items())
            line += "" if c["evidence_sha256"]["verdict"] == hashlib.sha256((EVIDENCE / release / "verdict.json").read_bytes()).hexdigest() else " The checks were made on another file of this verdict."
        if v["result"]["outcome"] == "conditional":
            named = v["result"]["conditions"]
            line += f" The outcome is `conditional` because of {'one open named condition' if len(named) == 1 else f'{len(named)} open named conditions'}: {_cell('; '.join(named))}." + ("" if v["result"]["failed_checks"] else " No check failed.")
        out.append(line + (f" {assumption_remark(release)}." if assumption_remark(release) else ""))
    if len(out) == 5:
        return []
    out += ["", _full_runs_line()]
    if d and (changed := _changed_since(d)):
        out += ["", f"The checks ran with the process code of the run. This tree has another version of {', '.join(changed)}, so the hash of every official plan fails here."]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--coverage", action="store_true")
    ap.add_argument("--composite", type=pathlib.Path, metavar="DIR")
    ap.add_argument("--links", action="store_true")
    ap.add_argument("--full-runs", type=pathlib.Path, nargs="+", metavar="DIR")
    a = ap.parse_args(argv)
    path = AUDIT / "coverage.json"
    base = lambda: _load(path) or {"step": "coverage", "note": "Fictional RX-1. Coverage of bounds against known truth (M4)."}
    if a.coverage:
        _write(path, base() | {"bounds": coverage_evidence()})
    if a.composite:
        _write(path, base() | {"composite": composite_evidence(a.composite)})
    if a.links:
        _write(AUDIT / "links.json", links_evidence())
    if a.full_runs:
        _write(AUDIT / "full_runs.json", full_runs_evidence(a.full_runs))
    card = scorecard()
    _write(AUDIT / "scorecard.json", card)
    (ROOT / "SCORECARD.md").write_text(markdown(card), encoding="utf-8")
    for m in card["metrics"]:
        print(f"{m['id']:<4} {m['status']:<13} {m['value'] or m['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
