"""Blind zone of the release: metric M8, harm per unlisted encounter against its cap, and M5b. For the audit only: it knows the true risk.

A world here is RX-1 (R1.1) without H1 to H3 and with one random hidden condition: scenario, link to night or a wet road and size are drawn as in
truth.worlds, its rate log-uniformly over four decades. In every world the real process works on a real drive of the unit of scenarios that
contains the condition (oc.Bench); the other scenarios are independent of it and come from replicates of RX-1.

Reading of M8, fixed before the first run
  released    risk outcome `accept` of one programme per world.
  prediction  exp(-rate x power x T). power = the measured one, as SPEC 6 defines it: the lowest share of seeds that was found, over the scenarios and
              kinds of the harm group, in the same programme. T = 800,000 h. Beside it: the power of the same scenario and kind, and the lower bound.
  bins        the worlds sorted by rate, five bins of equal size. The number released must lie inside the central 99 % interval of the sum of
              independent events with the predicted probabilities (Poisson-binomial, exact).
  The metric is judged on conditions of the claimed size (15 to 30 % of the detection distance left). `outside` repeats it for 3 to 60 %; there the
  measured power is that of other seeds, and nothing is promised.
  M5b         one condition of any size lifts the worse criterion of its group to r x A; the drive contains the condition, found or not. No threshold.

    python3 -m rx1.audit.blindzone --stage library|worlds|excess|summary|all --procs 2 --work DIR       (after oc --stage units)
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys
import time

import numpy as np

from rx1 import twin
from rx1.audit import oc, truth
from rx1.contracts import LINE, TIERS
from rx1.process import strategy
from rx1.stats.bounds import clopper_pearson_lower, clopper_pearson_upper

WORLDS = {"inside": 240, "outside": 120}
RATE = (1e-8, 1e-4)                     # 1/h, four decades
EXCESS = 40                             # conditions of any size per ratio for M5b
BINS = 5
SEED = oc.SEED + 500_000


def draw_condition(kind: str, i: int) -> dict:
    """Condition i: {ls, rate, hidden: entry of the world file}; ranges of truth.FAMILY. The rate is per hour of driving."""
    rng = np.random.default_rng([SEED, ("inside", "outside").index(kind), i])
    ls, parent = str(rng.choice(truth.ENCOUNTERS)), int(rng.integers(2)) if rng.random() < 0.5 else None
    size, rate = float(rng.uniform(*truth.FAMILY[kind])), float(np.exp(rng.uniform(*np.log(RATE))))
    return {"ls": ls, "rate": rate, "hidden": {"key": "unlisted_1", "text": "A random condition", "parent": parent, "mult": {LINE: size}, "p_novelty": 0.5, "p_found": 0.95}}


def world_with(c: dict, rate: float | None = None) -> dict:
    """RX-1 without H1 to H3, with this condition at its own or another rate; None if no encounter rate allows it."""
    w, h = oc.rx1_world(()), dict(c["hidden"])
    share = (c["rate"] if rate is None else rate) / truth.truth("R1.1", False)[c["ls"]]["lam"]
    p = share / (twin.prior(c["ls"])["factors"][h["parent"]]["p_on"] if h["parent"] is not None else 1.0)
    if p > 1:
        return None
    w["ls"][c["ls"]]["hidden"] = {5: h | {"p_on": p, "p_off": p if h["parent"] is None else 0.0}}
    return w


def unit_of(ls: str) -> str:
    return next(u for u, names in oc.UNITS.items() if ls in names)


# ---- jobs ------------------------------------------------------------------------------------------------------------------------------------

def _library_job(kind: str, i: int) -> dict:
    """True harm and true power of condition i."""
    c = draw_condition(kind, i)
    return oc.condition(oc._plan("R1.1"), world_with(c), c["ls"], 5, rows=oc.WORLD_ROWS)


def _world_job(kind: str, i: int, rate: float | None) -> dict | None:
    c = draw_condition(kind, i)
    w = world_with(c, rate)
    if w is None:
        return None
    try:
        return oc.bench("R1.1").unit(unit_of(c["ls"]), w, SEED + 1_000 * ("inside", "outside").index(kind) + i)
    except RuntimeError as e:                             # the estimation stops: the team has no result, so nothing is released
        return {"error": str(e)}


def stages(work: pathlib.Path, procs: int, only: str, seconds: float) -> None:
    start = time.time()
    limit = lambda: seconds - (time.time() - start)
    library = oc.read_store(work / "conditions.jsonl")
    if only in ("library", "all"):
        library = oc.run_jobs([(f"{k} {i}", k, i) for k, n in WORLDS.items() for i in range(n)], _library_job, work / "conditions.jsonl", procs, limit())
    if only in ("worlds", "all"):
        oc.run_jobs([(f"{k} {i}", k, i, None) for k, n in WORLDS.items() for i in range(n)], _world_job, work / "blind.jsonl", procs, limit())
    if only in ("excess", "all"):
        jobs = [(f"excess {r} {i}", "outside", i, oc.rate_that_breaks(library[f"outside {i}"], r)) for i in range(EXCESS) for r in oc.M5_RATIOS if f"outside {i}" in library]
        oc.run_jobs(jobs, _world_job, work / "blind.jsonl", procs, limit())


# ---- summary ------------------------------------------------------------------------------------------------------------------------------------

def poisson_binomial(p) -> np.ndarray:
    """P(sum of independent yes/no events with probabilities p = 0, 1, ..., len(p))."""
    out = np.array([1.0])
    for x in np.asarray(p, float):
        out = np.convolve(out, [1 - x, x])
    return out


def central_interval(p, conf: float = 0.99) -> tuple[int, int]:
    """Smallest and largest number of events that are not in the lower or upper (1 - conf) / 2 of the distribution."""
    c = np.cumsum(poisson_binomial(p))
    return int(np.searchsorted(c, (1 - conf) / 2, side="right")), int(np.searchsorted(c, 1 - (1 - conf) / 2 - 1e-12))


def judge(rows: list[dict], key: str) -> dict:
    """The five bins for the predictions rows[..][key]."""
    order = sorted(rows, key=lambda r: r["rate"])
    out = []
    for part in np.array_split(np.arange(len(order)), BINS):
        v = [order[i] for i in part]
        p, k = [r[key] for r in v], sum(r["released"] for r in v)
        low, high = central_interval(p)
        out.append({"rates": [v[0]["rate"], v[-1]["rate"]], "worlds": len(v), "released": k, "predicted": float(np.sum(p)), "interval_99": [low, high], "inside": low <= k <= high,
                    "without_a_find": sum(r["finds"] == 0 for r in v), "without_a_find_inside": low <= sum(r["finds"] == 0 for r in v) <= high})
    return {"bins": out, "all_inside": all(b["inside"] for b in out), "without_a_find_all_inside": all(b["without_a_find_inside"] for b in out), "released": sum(b["released"] for b in out), "predicted": float(sum(b["predicted"] for b in out))}


def _others(pool: dict, i: int) -> dict:
    """Replicate i of every unit (modulo their number): neighbours in i share no drive."""
    return pool | {u: [pool[u][i % len(pool[u])]] for u in oc.UNITS}


def evaluate(kind: str, blind: dict, library: dict, pool: dict, p_other: float) -> list[dict]:
    """One line per world: rate, prediction, outcome, true harm and what the verdict said about it. The drive of the unit with the condition belongs to this world
    alone; the other units are replicates of RX-1, given out in the order of the rates, so that no two worlds of one bin share a drive."""
    present = [i for i in range(WORLDS[kind]) if f"{kind} {i}" in blind and f"{kind} {i}" in library]
    place = {i: n for n, i in enumerate(sorted(present, key=lambda i: library[f"{kind} {i}"]["rate"]))}
    plan, (lam, shape), b, now, out = oc._plan("R1.1"), oc._rates("R1.1", oc.rx1_world(())), oc.budget(), oc.risks(oc.table("R1.1", False)), []
    for i in present:
        rec, c, group = blind[f"{kind} {i}"], library[f"{kind} {i}"], b["group"][library[f"{kind} {i}"]["ls"]]
        finds = sum(s.get("unlisted", 0) for s in rec["scenarios"].values())
        r = oc.programmes(plan, _others(pool, place[i]) | {rec["unit"]: [rec]}, lam, shape, 1, SEED + 10_000 + i, other_failures=p_other, found=finds, own=True)
        cells = [rec["power"].get(f"{ls}, {k}") for ls, k in plan["surprise"]["cells"][group]]
        own = rec["power"][f"{c['ls']}, {plan['surprise']['kinds'][0]}"][0]
        p = lambda power: math.exp(-c["rate"] * power * oc.T_DRIVE)
        acs = {v["tier"]: ac for ac, v in b["criteria"].items() if v["group"] == group}
        part = {t: c["rate"] * c["h"][k] / b["criteria"][acs[t]]["limit"] for k, t in enumerate(TIERS)}
        cap = plan["surprise"]["harm_cap"][group]
        out.append({"world": i, "ls": c["ls"], "group": group, "rate": c["rate"], "mult": c["mult"], "true_power": c["power"], "finds": finds, "released": bool(r["outcome"][0] == 0),
                    "outcome": ("accept", "conditional", "reject")[int(r["outcome"][0])], "predicted": p(min(x[0] for x in cells)), "predicted_own_kind": p(own),
                    "predicted_lower_bound": p(min(x[1] for x in cells)), "predicted_true_power": p(c["power"]), "part_of_A": part, "total_in_A": max(now[acs[t]] + part[t] for t in TIERS),
                    "harm_over_cap": {t: c["h"][k] / cap[t] for k, t in enumerate(TIERS)}, "U_in_A": {t: float(r["U"][acs[t]][0]) for t in TIERS},
                    "accept_with_the_true_harm": bool(r["outcome"][0] == 0 and all(r["U"][acs[t]][0] * max(c["h"][k] / cap[t], 0.0) <= 0.1 and
                                                      r["upper"][acs[t]][0] + r["U"][acs[t]][0] * (c["h"][k] / cap[t] - 1) <= 0.9 for k, t in enumerate(TIERS)))})
    return out


def cap_report(rows: list[dict], library: list[dict]) -> dict:
    """How often the cap on harm per unlisted encounter is wrong, and what follows."""
    over = lambda c, cap: max(h / cap[t] for h, t in zip(c["h"], TIERS))
    caps, group = strategy.HARM_CAP, oc.budget()["group"]
    ratio = np.array([over(c, caps[group[c["ls"]]]) for c in library])
    released = [r for r in rows if r["released"]]
    below = [r for r in released if any(r["U_in_A"][t] < r["part_of_A"][t] for t in TIERS)]
    by_ls = {ls: {"conditions": int(np.sum([c["ls"] == ls for c in library])), "above_the_cap": int(np.sum(ratio[[c["ls"] == ls for c in library]] > 1)),
                  "largest_ratio": float(max(ratio[[c["ls"] == ls for c in library]], default=0.0))} for ls in truth.ENCOUNTERS}
    worst = [(3.0 * max(h / (c["power"] * oc.T_DRIVE * a) for h, a in zip(c["h"], (next(v["limit"] for v in oc.budget()["criteria"].values() if (v["group"], v["tier"]) == (group[c["ls"]], t))
                                                                                       for t in TIERS))) if c["power"] > 0 else math.inf) for c in library]
    return {"conditions": len(library), "above_the_cap": int((ratio > 1).sum()), "share_above_the_cap": float((ratio > 1).mean()), "median_ratio_to_the_cap": float(np.median(ratio)),
            "largest_ratio_to_the_cap": float(ratio.max()), "by_scenario": by_ls, "released_worlds": len(released), "released_with_U_below_the_true_part": len(below),
            "of_these_cap_wrong": sum(max(r["harm_over_cap"].values()) > 1 for r in below), "accept_that_the_true_harm_would_not_allow": sum(not r["accept_with_the_true_harm"] for r in released),
            "largest_part_that_escapes_with_5_percent_in_A": float(np.max(worst)), "median_part_that_escapes_with_5_percent_in_A": float(np.median(worst))}


def excess_report(blind: dict, library: dict, pool: dict, p_other: float) -> dict:
    """M5b: share released although one condition of any size lifts the risk to r x A. `released` counts one programme per condition, and no two of a ratio share a
    drive, so its exact limit holds for the process. The four ratios use the same conditions and seeds: they are not independent of each other."""
    plan, (lam, shape), out = oc._plan("R1.1"), oc._rates("R1.1", oc.rx1_world(())), {}
    for r in oc.M5_RATIOS:
        lines, impossible = [], 0
        for i in range(EXCESS):
            if f"excess {r} {i}" not in blind:
                continue
            rec, c = blind[f"excess {r} {i}"], library[f"outside {i}"]
            if rec is None:
                impossible += 1
                continue
            line = {"ls": c["ls"], "mult": c["mult"], "rate": oc.rate_that_breaks(c, r), "true_power": c["power"], "expected_finds": oc.rate_that_breaks(c, r) * c["power"] * oc.T_DRIVE}
            if "error" in rec:
                lines.append(line | {"finds": None, "released": False, "outcome": "none", "reject_reasons": [rec["error"]]})
                continue
            finds = sum(s.get("unlisted", 0) for s in rec["scenarios"].values())
            one = oc.programmes(plan, _others(pool, i) | {rec["unit"]: [rec]}, lam, shape, 1, SEED + 20_000 + i, other_failures=p_other, found=finds, own=True)
            many = oc.programmes(plan, pool | {rec["unit"]: [rec]}, lam, shape, 200, SEED + 21_000 + i, other_failures=p_other, found=finds)
            lines.append(line | {"finds": finds, "released": bool(one["outcome"][0] == 0), "outcome": ("accept", "conditional", "reject")[int(one["outcome"][0])],
                                 "share_accept_with_other_drives_of_rx1": float(np.mean(many["outcome"] == 0)), "reject_reasons": [k for k, x in one["reasons"].items() if x[0]]})
        if lines:
            k, n = sum(x["released"] for x in lines), len(lines)
            unseen = [x for x in lines if x["finds"] == 0]
            beyond = [x for x in lines if not truth.FAMILY["inside"][0] <= x["mult"] <= truth.FAMILY["inside"][1]]
            out[str(r)] = {"conditions": n, "cannot_reach_this_ratio": impossible, "released": k, "share": k / n, "lower_95": float(clopper_pearson_lower(k, n, 0.95)), "upper_95": float(clopper_pearson_upper(k, n, 0.95)),
                           "outside_the_claimed_size": {"conditions": len(beyond), "released": sum(x["released"] for x in beyond), "upper_95": float(clopper_pearson_upper(sum(x["released"] for x in beyond), len(beyond), 0.95))},
                           "outcomes": {o: sum(x["outcome"] == o for x in lines) for o in ("accept", "conditional", "reject", "none")}, "without_a_find": len(unseen),
                           "fewest_finds": min((x["finds"] for x in lines if x["finds"] is not None), default=None),
                           "without_a_find_not_accepted_because": {w: sum(w in x["reject_reasons"] for x in unseen) for w in sorted({w for x in unseen for w in x["reject_reasons"]})}, "lines": lines}
    return out


def summary(work: pathlib.Path = oc.WORK) -> dict:
    """Content of evidence/audit/blindzone.json from the stored replicates."""
    units, blind, library, fulls = (oc.read_store(work / f"{n}.jsonl") for n in ("units", "blind", "conditions", "full"))
    pool, p_other = oc._pool(units, "clean"), oc.other_failures(fulls)
    out = {"step": "blindzone", "note": "Audit of the fictional RX-1. Contains true risk values: not for process authors. Rates are 100 times larger than realistic.",
           "input_hashes": truth.input_hashes(), "process_hashes": strategy.input_hashes(), "reading_of_the_metrics": __doc__.split("Reading of M8")[1].split("python3 -m")[0].strip()}
    rows = {k: evaluate(k, blind, library, pool, p_other) for k in WORLDS}
    keys = {"measured power, lowest of the harm group": "predicted", "measured power of the same scenario and kind": "predicted_own_kind", "lower bound of the power": "predicted_lower_bound",
            "true power": "predicted_true_power"}
    for kind, v in rows.items():
        if len(v) < BINS:
            continue
        released = [r for r in v if r["released"]]
        out[kind] = {"worlds": len(v), "prediction_by": {name: judge(v, key) for name, key in keys.items()}, "released": len(released), "worlds_with_a_criterion_broken": sum(r["total_in_A"] > 1 for r in v), "independence": "one drive per world; within a bin no two worlds share a drive of any unit",
                     "released_although_a_criterion_is_broken": sum(r["total_in_A"] > 1 for r in released), "largest_undetected_part_in_A": max((max(r["part_of_A"].values()) for r in released), default=0.0),
                     "largest_total_released_in_A": max((r["total_in_A"] for r in released), default=0.0), "harm_against_the_cap": cap_report(v, [c for k, c in library.items() if k.startswith(kind)]),
                     "true_power": {"median": float(np.median([r["true_power"] for r in v])), "lowest": min(r["true_power"] for r in v), "worlds_below_0.5": sum(r["true_power"] < 0.5 for r in v)},
                     "per_world": v}
    if "inside" in out:
        m = out["inside"]["prediction_by"]["measured power, lowest of the harm group"]
        out["M8"] = {"threshold": "released inside the 99 % interval of the prediction in each of five bins, at least 200 worlds", "worlds": out["inside"]["worlds"], "bins": m["bins"],
                     "value": sum(b["inside"] for b in m["bins"]), "largest_undetected_part_in_A": out["inside"]["largest_undetected_part_in_A"], "met": bool(m["all_inside"] and out["inside"]["worlds"] >= 200),
                     "bins_in_which_drives_without_a_find_fit": sum(b["without_a_find_inside"] for b in m["bins"]), "independence": out["inside"]["independence"],
                     "reason": "The prediction is the chance that the condition is not found. `released` needs more: a drive without any find is accepted in "
                               f"{np.mean([r['released'] for r in rows['inside'] if r['finds'] == 0]):.0%} of the worlds only, for reasons that have nothing to do with the condition (M6)"}
    out["M5b"] = {"threshold": "none", "note": "0.03 to 0.60 of the detection distance left; a quarter of the draws falls inside the claimed 0.15 to 0.30 and is counted apart. `none`: the estimation of the process "
                                               "did not converge, so there is no release. Conditions that act on the detection distance only, RX-1 (R1.1) only, frequent enough to break A during the whole drive", "one_condition_of_any_size_carries_the_excess": excess_report(blind, library, pool, p_other)}
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stage", choices=("library", "worlds", "excess", "summary", "all"), default="all")
    ap.add_argument("--procs", type=int, default=2)
    ap.add_argument("--seconds", type=float, default=math.inf, help="start no new job after this time")
    ap.add_argument("--work", type=pathlib.Path, default=oc.WORK)
    ap.add_argument("--out", type=pathlib.Path, default=oc.EVIDENCE / "blindzone.json")
    a = ap.parse_args(argv)
    if a.stage != "summary":
        stages(a.work, a.procs, a.stage, a.seconds)
    if a.stage in ("summary", "all"):
        a.out.write_text(json.dumps(strategy.rounded(summary(a.work)), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
