"""Alternative routes of a SOTIF argument, run on RX-1 and scored against the truth (SPEC 7, metric M9). Audit only.

ROUTES              {"<step>.<route>": function(quick) -> dict}; step and route as in /knowledge/routes.yaml (the id 'sprt' occurs in two steps)
run_all(quick)      one row per route: problem, numbers, score, mark, bound, effort, blind spots, failure case, when to use it
python3 -m rx1.audit.routes [--quick] [--only KEY ..]     writes evidence/audit/routes.json (quick: prints only)

How a row is marked (ruling R-14)
  score        the numbers that decide the mark, with the kind of route. mark = mark(row) follows from score and bound alone; no route sets it.
               RULES holds one sentence per kind; the page prints them. Each method is scored in its correct use; a misuse is the failure case.
  bound        only if the method promises one: coverage over `reps` repetitions with new random data. "exact" = computed, not simulated.
  effort       what one use of the route costs: simulated encounters (10 s nominal each) and road hours, not what this audit spent.
  sees         planted defects (SPEC 8) that the route would show. cannot_see = all others. harmed_silently = those of them that change its
               result without a sign. Judged from the inputs of the route; "(shown)" marks those that a number in the row demonstrates.
  favours      what in this comparison helps the route, above all the ways of RX-1 itself.
Known risk = without the conditions that nobody has listed in that release; total risk = with them. The limits of RX-1 are invented.
Rates are per hour and 100 times larger than realistic (SPEC 4). Human drivers, population and fleet are ASSUMPTION, see the constants.
"""
from __future__ import annotations

import argparse
import copy
import itertools
import json
import pathlib
import re
import time
from dataclasses import replace
from functools import lru_cache

import numpy as np
from scipy.optimize import brentq
from scipy.stats import chi2, norm, poisson, t as student

from rx1 import kernels, nature, trace, twin, world
from rx1.audit import nature_params
from rx1.audit import truth as T
from rx1.contracts import LINE, NFAC, NVAR, SCALE, TIERS, VType
from rx1.kernels_ref import injury_probability
from rx1.process import credibility, known, operation, strategy, unknown
from rx1.stats import bayes, bounds, rare, sequential
from rx1.stats import credibility as cred
from rx1.stats import unknown as unseen

OUT = pathlib.Path(__file__).resolve().parents[2] / "evidence" / "audit" / "routes.json"
CONF = 0.95
HOURS = strategy.HOURS                     # confirmatory drive, h
RELEASES = ("R1.0", "R1.1", "R1.2")
AC = "AC-ped-serious"                      # the criterion that decides; the other five leave room in every release
PED = ("LS-01", "LS-02", "LS-07")
RUN_SECONDS = 10.0                         # nominal duration of one simulated encounter
FLEET_HOURS = 100 * 4000.0                 # fleet of M14, h per year
POPULATION = 500_000                       # people in Musterstadt (ASSUMPTION)
HUMAN_T_SYS = (1.1, 0.25)                  # reaction of the average driver, s: median and spread, as in LS-10 (ASSUMPTION)
CAREFUL_T_SYS = (0.75, 0.2)                # reaction of the careful driver, who expects somebody to step out (ASSUMPTION)
CAREFUL_SPEED = {"LS-01": 0.85, "LS-02": 0.65}      # his speed relative to RX-1 R1.0, lower where the view is hidden (ASSUMPTION)
HUMAN_BRAKE = 6.5 / 7.0                    # deceleration of both relative to RX-1, as in LS-10 (ASSUMPTION)
HUMAN_EVENT_RATE = 0.1                     # hazardous behaviours HB-2, HB-3, HB-4, HB-7 relative to RX-1 (ASSUMPTION)
DEFECTS = {"D1": "HE without a criterion", "D2": "LS overlap", "D3": "LS gap", "D4": "unrepresentative exposure", "D5": "twin detection 15 % optimistic",
           "D6": "proving-ground result ignored", "D7": "proposal misses a failure region", "D8": "plan changed after data",
           "D9": "evidence of the previous release",
           "D10": "frames counted as encounters", "D11": "injury curves swapped", "D12": "surprises not reviewed"}

def _plain(v):
    """JSON-ready copy: numpy types as Python types, floats with 4 significant digits, tuple keys as text."""
    if isinstance(v, dict):
        return {", ".join(map(str, k)) if isinstance(k, tuple) else str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, np.ndarray)):
        return [_plain(x) for x in v]
    if isinstance(v, (bool, np.bool_)):
        return bool(v)
    if isinstance(v, (int, np.integer)):
        return int(v)
    if isinstance(v, (float, np.floating)):
        return float(f"{v:.4g}") if np.isfinite(v) else str(v)
    return v


ROUTES: dict = {}


def route(key: str):
    """Register a route under '<step>.<route>'."""
    def add(f):
        ROUTES[key] = f
        return f
    return add


def _row(problem, numbers, score, why, failure, use_when, *, bound=None, runs=0, hours=0.0, effort="", sees=None, silent=None, insight=None,
         favours=None) -> dict:
    """One scored route; see the module text for the meaning of the fields. The mark is computed from `score` and `bound`."""
    sees, silent = sees or {}, silent or {}
    row = {"status": "executed", "kind": score["kind"], "problem": problem, "numbers": numbers, "score": score, "bound": bound, "why": why,
           "effort": {"simulated_encounters": float(runs), "simulated_hours_nominal": float(runs) * RUN_SECONDS / 3600, "road_hours": float(hours),
                      "road_hours_at_real_scale": float(hours) * SCALE, "note": effort},
           "sees": sees, "cannot_see": [d for d in DEFECTS if d not in sees], "harmed_silently": silent,
           "failure_case": failure, "use_when": use_when, "insight": insight, "favours": favours}
    row = _plain(row)
    if row["bound"]:
        row["bound"]["valid"] = keeps(row["bound"])
    return row | {"mark": mark(row)}


# ---- marks -------------------------------------------------------------------------------------------------------------------------

UNSAFE, NO_USE = 0.05, 0.005
RULES = {
    "release": "A release rule is safe if it accepts a release above the limit in at most 5 % of the repetitions. Beside it stands how often it "
    "accepts R1.2, the safe one; a "
               "rule that hardly ever does is safe, but of no use here. A rule that adds up listed conditions is judged on the known risk, and "
               "what it does with the hidden "
               "risk of R1.1 is shown.",
    "bound": "A bound holds if it covers the truth as often as it promises, less three standard errors of the repetitions. Methods that promise "
    "no bound get no such mark.",
    "probability": "An estimate of a small probability is shown as the median over the truth on every test problem. Whether its bound holds is counted per problem.",
    "estimate": "An estimate is shown as result over truth. No right or wrong.",
    "criterion": "A criterion is no right or wrong. It is stricter or laxer than the limit of RX-1, and that limit is invented.",
    "finder": "A method that searches is shown with what it found and what not. No right or wrong.",
    "measure": "A measure is shown with what it leaves of the known and of the hidden risk, always from release R1.0. No right or wrong.",
    "split": "A rule for budgets is shown with its distance to equal protection. That yardstick is the principle of the first rule itself, so the others "
    "can only depart from it.",
    "watch": "Argument, monitoring and rules after a change are shown with what they caught, what not, and their false alarms. No right or wrong."}


def _bound(covered, reps: int, nominal: float = CONF, ratio=None, how: str = "simulated", by_problem=None) -> dict:
    """Coverage of an upper (or lower) bound that the method promises. by_problem {name: {coverage, reps}}: the worst one is in `coverage`."""
    return {"nominal": nominal, "coverage": float(covered), "reps": int(reps), "median_bound_over_truth": ratio, "how": how, "by_problem": by_problem}


def keeps(b: dict) -> bool:
    """Is the coverage at least nominal less three binomial standard errors (exact: at least nominal), on every problem?"""
    def ok(c: float, reps: int) -> bool:
        return c >= b["nominal"] - (3 * np.sqrt(b["nominal"] * (1 - b["nominal"]) / reps) if b["how"] == "simulated" else 1e-4)
    return all(ok(v["coverage"], v["reps"]) for v in (b["by_problem"] or {"": b}).values())


def _pct(v: float) -> str:
    return "0 %" if v == 0 else "less than 0.1 %" if v < 1e-3 else "more than 99.9 %" if 0.999 < v < 1 else f"{100 * v:.2g} %" if v < 0.995 else f"{100 * v:.3g} %"


def _span(values) -> str:
    """'0.94 to 1.6', or one number."""
    a, b = _ratio(min(values)), _ratio(max(values))
    return a if a == b else f"{a} to {b}"


def mark(row: dict) -> dict:
    """{state: yes, no or none; word; more} from the stored numbers of a row (score, bound), by the rule of its kind."""
    s, more = row["score"], []
    if s["kind"] == "release":
        over = max((s["accepts"][r] for r, fine in s["acceptable"][s["covers"]].items() if not fine), default=0.0)
        safe = s["accepts"]["R1.2"]
        state, word = ("no", "unsafe") if over > UNSAFE else ("none", "safe, but of no use here") if safe < NO_USE else ("yes", "safe")
        if state == "no" and s.get("belief") and not any(s["belief"][r] for r in s["accepts"] if s["accepts"][r] > UNSAFE and not s["acceptable"][s["covers"]][r]):
            word = "unsafe here, its belief is false"
        more = [f"accepts an unacceptable release in {_pct(over)}", f"accepts R1.2 in {_pct(safe)}"]
        if s["covers"] == "known":
            word = word.replace("safe", "safe for the known risk", 1)
            more.append(f"accepts R1.1, whose hidden risk is too high, in {_pct(s['accepts']['R1.1'])}")
        return {"state": state, "word": word, "more": more}
    if s["kind"] == "criterion":
        v = s["allowed_over_limit"].values()
        words = {"stricter" if x < 0.8 else "laxer" if x > 1.25 else "about equal" for x in v}
        word = {1: next(iter(words))}.get(len(words), " or ".join(w for w in ("stricter", "about equal", "laxer") if w in words))
        return {"state": "none", "word": word, "more": [f"{k}: {x:,.0f} times the limit of RX-1" if x >= 10 or x == 0 else f"{k}: {x:.2g} times the limit of RX-1"
                                                         for k, x in s["allowed_over_limit"].items()]}
    if s["kind"] == "split":
        d = s["largest_departure"]
        return {"state": "none", "word": "the yardstick itself" if abs(d - 1) < 1e-3 else f"departs up to {d:.2g} times", "more": []}
    if s["kind"] == "measure":
        return {"state": "none", "word": f"leaves {_pct(s['left']['known'])} of the known, {_pct(s['left']['hidden'])} of the hidden risk", "more": []}
    if s["kind"] in ("estimate", "probability"):
        return {"state": "none", "word": ("median estimate " if s["kind"] == "probability" else "") + f"{_span(s['over_truth'].values())} times the truth",
            "more": [f"{k}: {_ratio(x)}" for k, x in s["over_truth"].items()]}
    items = [f"{i['n']:g} of {i['of']:g} {i['what']}" if "of" in i else f"{_pct(i['share'])} {i['what']}" for i in s["items"]]      # finder, watch
    return {"state": "none", "word": items[0], "more": items[1:]}


def _finds(*items) -> dict:
    """Score of a search. Items: (what, n, of) or (what, share)."""
    return {"kind": "finder", "items": [dict(zip(("what", "n", "of") if len(i) == 3 else ("what", "share"), i)) for i in items]}


def _watch(*items) -> dict:
    return _finds(*items) | {"kind": "watch"}


def _release(accepts: dict, covers: str = "total", belief=None) -> dict:
    """Score of a release rule: {release: share of repetitions that accept it}. covers = the risk that the method looks at."""
    return {"kind": "release", "covers": covers, "accepts": accepts, "belief": belief,
            "acceptable": {"known": {r: _acceptable(r, False) for r in RELEASES}, "total": {r: _acceptable(r) for r in RELEASES}}}


# ---- shared numbers --------------------------------------------------------------------------------------------------------------

@lru_cache
def _table(release: str, hidden: bool = True) -> dict:
    """The truth per scenario (from the frozen truth table)."""
    return T.truth(release, hidden)


@lru_cache
def _limit(ac: str = AC) -> float:
    return T.criteria()[ac]["limit"]


def _risk(release: str, hidden: bool = True, ac: str = AC) -> float:
    """True risk of one criterion, 1/h."""
    return T.total(_table(release, hidden))[ac]


def _acceptable(release: str, hidden: bool = True) -> bool:
    """The truth behind a verdict: every criterion met with its reserve for HB-6; hidden conditions included, or the known risk alone."""
    return all(_risk(release, hidden, a) <= 0.9 * _limit(a) for a in T.criteria())


def _ratio(v: float) -> str:
    """A ratio in text; tiny values without a long exponent."""
    return "0" if v == 0 else "below 0.001" if v < 1e-3 else f"{v:,.0f}" if v >= 100 else f"{v:.3g}" if 0.1 <= v < 10 else f"{v:.2g}"


def _and(names) -> str:
    """'a, b and c'."""
    *first, last = names or ["none"]
    return f"{', '.join(first)} and {last}" if first else last


def _says(accept: dict) -> str:
    """'R1.0 in 0 %, R1.1 in 2.5 %' from {release: share}."""
    return ", ".join(f"{r} in {_pct(v)}" for r, v in accept.items())


def _harm(p, n: int, seed: int) -> dict:
    """q_serious, q_fatal, q_coll, q_hb of a block by n encounters, with the standard error of q_serious."""
    r = kernels.run_mc(p, n, seed)
    q = r.sum_serious / n
    return {"q_serious": q, "q_fatal": r.sum_fatal / n, "q_coll": r.n_coll / n, "q_hb": r.n_hb / n, "se_serious": float(np.sqrt(max(r.sum_serious2 / n - q * q,
        0) / n))}


def _forced(p, states: dict):
    """The block with factors set by intervention: {index: 0 or 1}."""
    on, off = p.p_on.copy(), p.p_off.copy()
    for f, v in states.items():
        on[f] = off[f] = float(v)
    return replace(p, p_on=on, p_off=off)


def _human_block(ls: str, careful: bool = False):
    """A human driver in the encounters of RX-1: slower reaction, a little less braking, same sight, no hidden conditions. The average driver
    keeps the speed of RX-1 R1.0, the careful one reacts faster and slows down at crossings."""
    p = T.block("R1.0", ls, False)
    p1, p2 = p.p1.copy(), p.p2.copy()
    p1[6], p2[6] = CAREFUL_T_SYS if careful else HUMAN_T_SYS
    p1[7] *= HUMAN_BRAKE
    if careful:
        p1[0] *= CAREFUL_SPEED.get(ls, 1.0)
        p2[0] *= CAREFUL_SPEED.get(ls, 1.0)
    return replace(p, p1=p1, p2=p2)


@lru_cache
def _human(quick: bool, careful: bool = False) -> dict:
    """{LS: serious and fatal harm per hour of the human benchmark}."""
    out, table = {}, _table("R1.0")
    for i, ls in enumerate(table):
        if world.load_ls()[ls]["mode"] == "encounter":
            q = _harm(_human_block(ls, careful), 500_000 if quick else 8_000_000, 100 + i)
            out[ls] = {t: table[ls]["lam"] * q[f"q_{t}"] for t in TIERS}
        else:
            out[ls] = {t: HUMAN_EVENT_RATE * table[ls]["lam"] * table[ls][f"q_{t}"] for t in TIERS}
    return out


def _members(ac: str) -> list[str]:
    group = T.criteria()[ac]["harm_group"]
    return [ls for ls, d in world.load_ls().items() if d["harm_group"] == group]


CELLS: dict[str, float] = {}               # serious harm per encounter of blocks that truth.json does not hold, by hash of the block


def _q_serious(p, quick: bool) -> float:
    """Serious harm per encounter by line integration (rx1.audit.truth.estimate). Quick mode takes the value of the last full run if the block is
    unchanged; the full mode always computes it."""
    key = T.digest(p)
    if key not in CELLS:
        stored = json.loads(OUT.read_text(encoding="utf-8")).get("cells", {}) if quick and OUT.exists() else {}
        CELLS[key] = stored[key] if key in stored else float(f"{T.estimate(p, rows=512 if quick else 4096)['q_serious']:.5g}")
    return CELLS[key]


@lru_cache
def _twin_table(release: str, quick: bool) -> dict:
    """Serious harm per encounter in the twin before any data, pedestrian scenarios; LS-07 is the same in twin and nature."""
    return {ls: (_q_serious(twin.params(release, ls), quick) if ls != "LS-07" else _table(release)[ls]["q_serious"]) for ls in PED}


def _twin_risk(release: str, quick: bool) -> float:
    """Serious harm of pedestrians per hour if the unchecked twin were right."""
    return sum(_table(release)[ls]["lam"] * q for ls, q in _twin_table(release, quick).items())


@lru_cache
def _hidden(release: str, quick: bool) -> dict:
    """{(key, LS): rate per hour, share of encounters, serious harm per encounter} of nature's hidden conditions."""
    out = {}
    for ls in ("LS-01", "LS-02"):
        p, lam = T.block(release, ls), _table(release)[ls]["lam"]
        for f in p.hidden:
            parent, share = int(p.parent[f]), float(p.p_on[f])
            states = {f: 1}
            if parent >= 0:
                share *= float(p.p_on[parent])
                states[parent] = 1
            others = _forced(p, {i: 0 for i in p.hidden if i != f} | states)
            out[p.factor_names[f], ls] = {"rate": lam * share, "share": share, **_harm(others, 300_000 if quick else 4_000_000, 7 + f)}
    return out


@lru_cache
def _harm_sample(release: str, ls: str, n: int) -> dict:
    """Collisions among n encounters of nature: final variables, factors and serious harm of each."""
    p, rows = T.block(release, ls), []
    for k in range(int(np.ceil(n / 1_000_000))):
        m = min(1_000_000, n - k * 1_000_000)
        U, F, C = kernels.sample(p, m, 4000 + k)
        o = kernels.eval_u(p, U, F, C)
        hit = np.flatnonzero(o["coll"])
        rows.append((o["x"][hit], F[hit].astype(bool), o["p_serious"][hit]))
    x, F, h = (np.concatenate(v) for v in zip(*rows))
    return {"x": x, "F": F, "h": h, "n": n, "hidden": F[:, list(p.hidden)].any(axis=1)}


def _sample_size(release: str, quick: bool) -> int:
    """Encounters per scenario; harm is rarer after the measures."""
    return 2_000_000 if quick else {"R1.0": 20_000_000, "R1.1": 60_000_000, "R1.2": 60_000_000}[release]


@lru_cache
def _regions(release: str, quick: bool) -> dict:
    """Shares of the true serious harm of LS-01 and LS-02: with a hidden condition, and by region of the listed triggering conditions.

    Harm with a hidden condition present counts as unlisted wherever it lies: no region names its cause."""
    tcs = world.read_yaml(world.WORKPRODUCTS / "cl07_triggers.yaml")["triggering_conditions"]
    risk = {h: {ls: _table(release, h)[ls]["lam"] * _table(release, h)[ls]["q_serious"] for ls in ("LS-01", "LS-02")} for h in (True, False)}
    total, inside = sum(risk[True].values()), {}
    for ls in risk[True]:
        s = _harm_sample(release, ls, _sample_size(release, quick))
        h = np.where(s["hidden"], 0.0, s["h"])
        inside[ls] = {"weight": h / h.sum() * risk[False][ls] / total, "tc": {tc: known.in_region(d["region"], s["x"], s["F"]) for tc,
            d in tcs.items() if d["ls"] == ls}}

    def share(names) -> float:
        """Share of all harm inside the union of the regions."""
        return float(sum(v["weight"][np.any([m for tc, m in v["tc"].items() if tc in names] or [np.zeros(len(v["weight"]), bool)],
            axis=0)].sum() for v in inside.values()))

    names = [tc for v in inside.values() for tc in v["tc"]]
    kinds = {k: [tc for tc in names if tcs[tc]["route"] == k] for k in ("inductive", "deductive", "search", "misuse")}
    return {"total": total, "hidden": 1 - sum(risk[False].values()) / total, "by_kind": {k: share(v) for k, v in kinds.items()}, "all_listed": share(names),
            "by_tc": {tc: share([tc]) for tc in names}, "conditions": kinds}


# ---- hazards (6.3) ---------------------------------------------------------------------------------------------------------------

KEY_WORDS = {"glare_on_wet_road": r"glare|low sun|dazzl", "bulky_object": r"bulky|unusual object", "worksite_crossing": r"work ?site|road ?works|construction site"}


def _named(text: str) -> int:
    """How many hidden conditions of nature a text names."""
    return sum(bool(re.search(KEY_WORDS[key], text, re.I)) for key in {k for k, _ in _hidden("R1.1", True)})

@lru_cache
def _hazard_reach(method: str) -> dict:
    """Which hazardous events and triggering conditions the documented analysis leads to, and how much true serious harm they carry."""
    wp, tcs = world.read_yaml(world.WORKPRODUCTS / "cl06_hazards.yaml"), world.read_yaml(world.WORKPRODUCTS / "cl07_triggers.yaml")["triggering_conditions"]
    he_of = {ls: d["he"] for ls, d in world.load_ls().items()}
    findings = wp["hazop"] if method == "hazop" else wp["stpa"]["unsafe_control_actions"]
    links = [x for f in findings.values() for x in f.get("leads_to", [])]
    conditions = {x for x in links if x.startswith("TC-")}
    events = {x for x in links if x.startswith("HE-")} | {he_of[tcs[x]["ls"]] for x in conditions}
    table = _table("R1.1")
    harm = {ls: v["lam"] * v["q_serious"] for ls, v in table.items()}
    topics = wp["comparison"]["findings"]
    only = "only HAZOP" if method == "hazop" else "only STPA"
    other = "only STPA" if method == "hazop" else "only HAZOP"
    active = {k for k, v in wp["hazardous_events"].items() if v["status"] == "active"}
    return {"rows_worked_through": len(findings), "active_events_reached": len(events & active), "active_events": len(active),
            "share_of_true_serious_harm_in_reached_events": sum(h for ls, h in harm.items() if he_of[ls] in events) / sum(harm.values()),
            "triggering_conditions_reached": sorted(conditions), "topics_only_here": [t["topic"] for t in topics if t["found_by"] == only],
            "topics_found": sum(t["found_by"] in ("both", only) for t in topics),
            "topics_missed": [t["topic"] for t in topics if t["found_by"] == other], "topics": len(topics),
            "hidden_conditions_named": _named(json.dumps(findings, default=str)), "hidden_conditions": len({k for k, _ in _hidden("R1.1", True)}),
            "share_of_true_pedestrian_harm_from_hidden_conditions": {r: 1 - _risk(r, False) / _risk(r) for r in ("R1.0", "R1.1")}}


def _hazard_row(method: str, missed: str, use: str) -> dict:
    n = _hazard_reach(method)
    hidden = n["share_of_true_pedestrian_harm_from_hidden_conditions"]["R1.1"]
    return _row("Analysis documented in cl06_hazards, read against the truth: which hazardous events that carry harm does it reach, and does it "
        "name a hidden condition?", n,
                _finds(("hazardous events with harm", n["active_events_reached"], n["active_events"]), ("topics of both analyses", n["topics_found"], n["topics"]),
                       ("hidden conditions named", n["hidden_conditions_named"], n["hidden_conditions"])),
                f"Reaches events with {100 * n['share_of_true_serious_harm_in_reached_events']:.0f} % of the true serious harm, and names "
                f"{n['hidden_conditions_named']} of "
                f"{n['hidden_conditions']} hidden conditions. Those cause {100 * hidden:.0f} % of the serious pedestrian harm of R1.1. It was not asked for them: "
                f"triggering conditions are the next step.",
                missed, use, effort=f"{n['rows_worked_through']} rows worked through by one author; analyst hours were not measured",
                sees={"D1": "a hazardous event without a criterion shows up as a row without a target"},
                silent={"D3": "an encounter type that nobody assigned looks the same as one that nobody thought of"},
                insight="Here every behaviour was found and no hidden cause. A complete hazard list says nothing about the list of triggering conditions.",
                favours="The scenarios of this world were built from the same analysis, so the events with harm are the ones that it names.")


@route("hazards.hazop")
def hazop(quick: bool) -> dict:
    """Guidewords on behaviours."""
    side = _risk("R1.1", False, "AC-two-serious") / _risk("R1.0", False, "AC-two-serious") - 1
    n = _hazard_reach("hazop")
    return _hazard_row("hazop", f"Our HAZOP, by one author instead of a team, misses {len(n['topics_missed'])} of {n['topics']} topics, among them the side "
        f"effects of the speed caps. "
                       f"With the caps the true serious risk of two-wheelers rises by {100 * side:.1f} %, because RX-1 brakes hard more often.",
                       "First, to get vehicle-level behaviours with thresholds; repeat it only when the function changes.")


@route("hazards.stpa")
def stpa(quick: bool) -> dict:
    """Unsafe control actions in the control structure."""
    by_tc = _regions("R1.0", quick)["by_tc"]
    n = _hazard_reach("stpa")
    lost = [tc for tc in _hazard_reach("hazop")["triggering_conditions_reached"] if tc not in n["triggering_conditions_reached"] and tc in by_tc]
    return _hazard_row("stpa", f"Our STPA stopped at the table of unsafe control actions. Without the step on loss scenarios it misses commands that are given "
        f"correctly and carried out wrongly, "
                       f"{len(n['topics_missed'])} of {n['topics']} topics in all. Conditions of the pedestrian scenarios that only our HAZOP reaches: "
                       + ("; ".join(f"{tc} with {100 * by_tc[tc]:.0f} % of the true pedestrian harm of R1.0 in its region" for tc in lost) or "none") + ".",
                       "Second, on the control structure with people and measures, with the step on loss scenarios; again after every Clause 8 measure, because a "
                       "measure is a new control action.")


# ---- triggering conditions (7) ---------------------------------------------------------------------------------------------------

@route("triggering_conditions.inductive")
def inductive(quick: bool) -> dict:
    """Limitation lists against the ODD."""
    numbers = {r: dict(_regions(r, quick)) for r in ("R1.0", "R1.1")}
    a, b = numbers["R1.0"], numbers["R1.1"]
    before, after = 100 * a["hidden"], 100 * b["hidden"]
    of_known = {r: v["by_kind"]["inductive"] / (1 - v["hidden"]) for r, v in numbers.items()}
    listed = {r: v["all_listed"] / (1 - v["hidden"]) for r, v in numbers.items()}
    text = (world.WORKPRODUCTS / "cl07_triggers.yaml").read_text(encoding="utf-8")
    kinds = len({k for k, _ in _hidden("R1.1", True)})
    numbers |= {"share_of_known_harm_in_inductive_regions": of_known, "share_of_known_harm_in_all_listed_regions": listed, "hidden_conditions_named": _named(text)}
    return _row("True serious harm at crossings (LS-01, LS-02) inside the regions of the conditions that this route found.", numbers,
                _finds(("of the known harm of R1.0 lies in its regions", of_known["R1.0"]), ("of the known harm of R1.1", of_known["R1.1"]),
                    ("hidden conditions named", _named(text), kinds)),
                f"The {len(a['conditions']['inductive'])} inductive conditions of the two scenarios hold {_pct(of_known['R1.0'])} of the known harm of R1.0 and "
                f"{_pct(of_known['R1.1'])} of that of R1.1; all listed "
                f"conditions together {_pct(listed['R1.0'])} and {_pct(listed['R1.1'])}.",
                f"After the measures the list describes the smaller part of the risk: conditions that nobody listed cause {after:.0f} % of the serious harm at "
                f"crossings in R1.1, against {before:.0f} % in R1.0.",
                "Always, as the start: it is cheap and gives the corner tests. Never as evidence that nothing is missing.",
                effort="one walk through the limitation list; no runs (the runs here only score it)", silent={"D3": "a missing encounter type has "
                    "no list to walk through"},
                insight=f"Measures against listed conditions raise the share of the unlisted ones, here from {before:.0f} % to {after:.0f} %.")


@route("triggering_conditions.falsification")
def falsification(quick: bool) -> dict:
    """Uniform random search over the parameter box of the twin, LS-02 of R1.0; and a search that moves towards likely failures."""
    p, rng, limit = twin.params("R1.0", "LS-02"), np.random.default_rng(11), 4.0
    size, campaigns = 1000, 40 if quick else 400
    n = size * campaigns
    X = p.lo + (p.hi - p.lo) * rng.random((n, NVAR))
    X[:, 8] = np.clip(X[:, 8], 18, 95)
    fails = kernels.eval_x(p, X)["coll"].astype(bool)
    found = float(fails.reshape(campaigns, size).any(axis=1).mean())
    # plausibility: how far each variable of a failure lies from its real distribution, best factor combination assumed
    mult = {i: np.array([np.prod([p.mult[f, i] for f in range(NFAC) if c >> f & 1 and p.p_on[f] + p.p_off[f] > 0]) for c in range(1 << 5)]) for i in range(NVAR)}
    z = np.zeros((fails.sum(), NVAR))
    for i in range(NVAR):
        if p.vtype[i] == VType.LOGNORMAL:
            z[:, i] = np.abs(np.log(np.maximum(X[fails, i], 1e-9))[:, None] - np.log(p.p1[i] * np.unique(mult[i]))).min(axis=1) / p.p2[i]
        elif p.vtype[i] == VType.NORMAL:
            z[:, i] = np.abs(X[fails, i][:, None] - p.p1[i] * np.unique(mult[i])).min(axis=1) / p.p2[i]
    odd = float((z.max(axis=1) > limit).mean())
    # guided: the pilot of the importance sampling walks from use towards the nearest failure
    guided = []
    for seed in range(5 if quick else 40):
        model = rare._Model(rare.ls02_twin())
        point = rare._design_point(model, np.random.default_rng(seed), 1000)
        guided.append((float(np.abs(point).max()), model.n))
    q, inside = _table("R1.0", False)["LS-02"]["q_coll"], _named(" ".join(p.factor_names))
    kinds = len({k for k, _ in _hidden("R1.1", True)})
    numbers = {"runs_per_campaign": size, "campaigns": campaigns, "failure_share_uniform": float(fails.mean()), "campaigns_with_a_failure": found,
               "campaigns_with_a_failure_if_sampled_from_use": 1 - (1 - q) ** size, "runs_to_first_failure": {"uniform": 1 / float(fails.mean()), "from use": 1 / q},
               "failures_with_a_value_beyond_4_sigma": odd, "true_collision_probability": q,
               "search_towards_likely_failures": {"largest_value_in_sigma": float(np.median([g for g, _ in guided])), "runs": float(np.median([m for _,
               m in guided]))}, "hidden_conditions_in_the_simulator": inside}
    g = numbers["search_towards_likely_failures"]
    return _row("Uniform random search over the parameter box of the twin (LS-02, R1.0), 1,000 runs per campaign; beside it a search that moves towards "
        "likely failures.", numbers,
                _finds(("of the uniform campaigns find a contact", found), ("hidden conditions, because the simulator does not contain them", inside, kinds)),
                f"Uniform search finds a contact in {_pct(found)} of the campaigns; sampling from real use would need {1 / q:,.0f} runs per contact. It says where "
                f"failures are, not how often.",
                f"{_pct(odd)} of the failures from uniform search contain a value more than {limit:g} standard deviations from anything in use, and the share of "
                f"failing cases ({_pct(float(fails.mean()))}) is "
                f"{fails.mean() / q:,.0f} times the true probability of a contact. That comes from the uniform box, whose limits we set. A search that moves "
                f"towards likely failures ends, after {g['runs']:,.0f} runs in the median, at a case "
                f"whose most unusual value is {g['largest_value_in_sigma']:.1f} standard deviations out.",
                "To find regions and side effects of a measure early, best with a search that prefers likely failures; every find goes to Clause 7 as a region, "
                "and its frequency is estimated separately.",
                runs=size, effort="one campaign", silent={"D5": "an optimistic detector moves the failing region; the search shows a region, "
                    "not that it is misplaced"},
                insight="A share of failing runs depends on how the cases were drawn. It is not a probability.")


@route("triggering_conditions.causal_2x2")
def causal_2x2(quick: bool) -> dict:
    """Night x low-contrast clothing in LS-01 (IQ-03): contrast by intervention, in the twin and in nature."""
    n = 400_000 if quick else 5_000_000

    def cells(p, a: int, b: int, seed: int) -> dict:
        return {(i, j): _harm(_forced(p, {a: i, b: j}), n, seed + 2 * i + j)["q_hb"] for i in (0, 1) for j in (0, 1)}

    def contrast(c) -> float:
        return c[1, 1] - c[1, 0] - c[0, 1] + c[0, 0]

    p, real_p = twin.params("R1.0", "LS-01"), T.block("R1.0", "LS-01", False)
    p1 = p.p1.copy()
    p1[LINE] = real_p.p1[LINE]
    sim, near, real = cells(p, 0, 3, 31), cells(replace(p, p1=p1), 0, 3, 31), cells(real_p, 0, 3, 41)
    block = T.block("R1.0", "LS-01")
    h = next(f for f in block.hidden if block.parent[f] >= 0)
    lone = _forced(block, {f: 0 for f in block.hidden if f != h})
    unseen_real = cells(replace(lone, parent=np.where(np.arange(NFAC) == h, -1, lone.parent)), 0, h, 51)
    m, reps, rng = 100_000, 20_000, np.random.default_rng(3)
    draws = {k: rng.binomial(m, v, reps) / m for k, v in real.items()}
    ic = contrast(draws)
    low = ic - norm.ppf(CONF) * np.sqrt(sum(v * (1 - v) for v in draws.values()) / m)
    in_twin = int(np.any(p.mult[h] != 1.0))
    numbers = {"twin": {f"p{i}{j}": v for (i, j), v in sim.items()} | {"contrast": contrast(sim)}, "twin_with_the_true_distance": {"contrast": contrast(near)},
               "nature": {f"p{i}{j}": v for (i, j), v in real.items()} | {"contrast": contrast(real)}, "night_x_hidden_condition": {"in_the_simulator": in_twin,
               "nature": contrast(unseen_real), "nature_p11": unseen_real[1, 1]}}
    return _row("P(does not yield) in LS-01 of R1.0 with night and low-contrast clothing switched on and off, the same in twin and nature.", numbers,
                _finds(("listed pair recognised, with the right sign", int(np.sign(contrast(sim)) == np.sign(contrast(real)) != 0), 1),
                    ("pair with a hidden condition", in_twin, 1)),
                f"The pair interacts: contrast {contrast(sim):.1e} in the twin, {contrast(real):.1e} in nature. The size is off by a factor of "
                f"{contrast(real) / contrast(sim):.1f}, because of distance, tail and friction; "
                f"the distance alone explains a factor of {contrast(near) / contrast(sim):.1f}.",
                f"The hidden condition is no switch of the simulator, so nobody can test it. In nature its contrast with night is {contrast(unseen_real):+.2f}, "
                f"and with both present RX-1 fails to yield in "
                f"{100 * unseen_real[1, 1]:.0f} % of the encounters.",
                "To decide whether two listed conditions need a common test; with common factors set by intervention, never from logs where one "
                "factor comes with the other.",
                bound=_bound(np.mean(low <= contrast(real)), reps), runs=4 * m, effort="four cells of 100,000 runs",
                silent={"D5": "(shown) the contrast changes in size, here not in sign"},
                insight="For this pair the sign of the interaction survived a wrong twin, its size did not.")


# ---- acceptance criterion (6.5) --------------------------------------------------------------------------------------------------

INVENTED = "RX-1's limits are invented (SPEC 4), so the comparison says which rule is stricter, not which is right."


@route("acceptance_criterion.prb")
def positive_risk_balance(quick: bool) -> dict:
    """RX-1 against a human driver in the same encounters, with a benchmark that comes from crash records."""
    risk, other = ({ac: sum(_human(quick, c)[ls][d["tier"]] for ls in _members(ac)) for ac, d in T.criteria().items()} for c in (False, True))
    serious = [a for a, d in T.criteria().items() if d["tier"] == "serious"]
    ratio = {r: {a: _risk(r, True, a) / risk[a] for a in serious} | {"all groups": sum(_risk(r, True,
        a) for a in serious) / sum(risk[a] for a in serious)} for r in RELEASES}
    factor = {"average driver": risk[AC] / _limit(), "careful driver": other[AC] / _limit()}      # k that gives the limit of SPEC 4 for pedestrians
    # benchmark from records: 20 expected crashes, of which a share is reported; the analyst corrects with a wrong share
    crashes, wrong_share, reps, rng = 20, 1.6, 20_000, np.random.default_rng(5)
    k = rng.poisson(crashes, reps)
    point, lower = k / crashes, chi2.ppf(1 - CONF, 2 * np.maximum(k, 1)) / 2 * (k > 0) / crashes      # relative to the true human rate
    accept = {name: {r: float(np.mean(_risk(r) <= bench * _limit() * 0.9)) for r in RELEASES} for name, bench in (
        ("true benchmark", np.ones(reps)), ("estimate from the record", point), ("lower bound from the record", lower), ("estimate with a wrong correction for "
            "under-reporting", wrong_share * point))}
    wrong = accept["estimate with a wrong correction for under-reporting"]["R1.1"]
    numbers = {"human_risk_per_hour": risk, "risk_relative_to_average_driver": ratio, "k_that_gives_the_limit_of_SPEC_4": factor, "crashes_in_the_record": crashes,
        "wrong_correction": wrong_share, "share_accepted": accept,
               "pedestrian_risk_of_the_careful_driver": other[AC], "average_over_careful_driver": risk[AC] / other[AC],
               "R1.0_over_careful_driver": _risk("R1.0") / other[AC],
               "human_model": "average: reaction 1.1 s, 7 % less braking, speed and sight of R1.0; careful: 0.75 s, 15 % slower at clear and 35 % slower at hidden "
               "crossings; both a tenth of the "
                              "hazardous behaviours without cause (ASSUMPTION, not calibrated with crash data)"}
    return _row(f"Serious harm of pedestrians: the rate of a human driver model in the same encounters, against the limit of RX-1. {INVENTED}", numbers,
                {"kind": "criterion", "allowed_over_limit": {"average driver, k = 1": factor["average driver"], "careful driver, k = 1": factor["careful driver"]}},
                f"'As good as the average driver' allows {factor['average driver']:.0f} times, 'as good as the careful driver' {factor['careful driver']:.1f} "
                f"times the limit of RX-1. These are also the factors k that would give the same limit.",
                f"The choice of the driver moves the limit by a factor of {risk[AC] / other[AC]:.0f}. And the record behind it is thin: with {crashes} crashes and "
                f"a correction for under-reporting that is {wrong_share} times too high, a limit "
                f"meant to equal that of RX-1 accepts R1.1 in {_pct(wrong)} of the studies, against {_pct(accept['true benchmark']['R1.1'])} with the true rate "
                f"and {_pct(accept['lower bound from the record']['R1.1'])} with its lower bound.",
                "With k above 1, for each group of road users alone, and with the lower bound of a benchmark that is matched in ODD and severity.",
                bound=_bound(np.mean(lower <= 1), reps, ratio=float(np.median(lower))), effort=f"crash records with about {crashes} matched "
                    f"serious crashes; no runs",
                silent={"D4": "exposure from another route mix changes both sides, and not by the same factor", "D11": "swapped curves act on both sides of the "
                    "ratio and nearly cancel"},
                insight=f"Which human? Two invented but plausible drivers differ by a factor of {risk[AC] / other[AC]:.0f} in pedestrian risk; the measures of "
                    f"Clause 8 change it by {_risk('R1.0') / _risk('R1.1'):.0f}.")


@route("acceptance_criterion.mem")
def mem(quick: bool) -> dict:
    """Minimum endogenous mortality: an added individual risk of 1e-5 per person and year (EN 50126 tradition, ASSUMPTION; the source was not read)."""
    allowed, per_vehicle, exposed = 1e-5, 4000.0, 0.01
    fatal = {r: sum(_risk(r, True, a) for a, d in T.criteria().items() if d["tier"] == "fatal") / SCALE for r in RELEASES}
    limit = sum(d["limit"] for d in T.criteria().values() if d["tier"] == "fatal") / SCALE
    person = {r: f * FLEET_HOURS / POPULATION for r, f in fatal.items()}
    vehicles = {r: allowed * POPULATION / (f * per_vehicle) for r, f in fatal.items()}
    rate = {n: allowed * POPULATION / (n * per_vehicle) for n in (100, 100_000)}
    return _row(f"Fatal risk at real scale (rates divided by {SCALE:g}), as added risk per resident of Musterstadt and year, against 1e-5 per person and year "
        f"(ASSUMPTION, no source read). {INVENTED}",
                {"allowed_per_person_and_year": allowed, "risk_per_person_and_year_with_100_vehicles": person, "fleet_size_at_which_the_limit_is_reached": vehicles,
                    "allowed_rate_per_vehicle_hour": rate,
                 "limit_of_RX_1_at_real_scale": limit, "population": POPULATION, "exposed_share_in_the_example": exposed},
                {"kind": "criterion", "allowed_over_limit": {f"fleet of {n:,} vehicles": v / limit for n, v in rate.items()}},
                f"With {FLEET_HOURS / per_vehicle:.0f} vehicles MEM allows {rate[100]:.1e} deaths per vehicle hour, {rate[100] / limit:,.0f} times the limit of "
                f"RX-1. R1.0 uses {_pct(person['R1.0'] / allowed)} of it.",
                f"The result depends on the fleet and on who counts as exposed, not on the vehicle: the same software R1.0 reaches the limit with "
                f"{vehicles['R1.0']:,.0f} vehicles. The risk is spread over all residents here; if "
                f"only {_pct(exposed)} of them met the vehicles, the limit would be {1 / exposed:.0f} times stricter. The cited source finds MEM stricter than a "
                f"risk balance; with a small fleet and all residents it is not.",
                "As a second look at the total burden on people once the fleet size is known, per exposed person; not as the release criterion of one vehicle.",
                effort="population, fleet size and exposed group must be assumed", silent={"D1": "a sum over all deaths has no gap for one hazardous event",
                    "D4": "exposure enters through fleet hours only"},
                insight="MEM limits people, not vehicles: its rate per vehicle hour falls as the fleet grows.")


@route("acceptance_criterion.absolute")
def absolute(quick: bool) -> dict:
    """A fixed rate per hour, with two published orders of magnitude, and what it takes to show it by driving."""
    fatal = {r: sum(_risk(r, True, a) for a, d in T.criteria().items() if d["tier"] == "fatal") / SCALE for r in RELEASES}
    limit = sum(d["limit"] for d in T.criteria().values() if d["tier"] == "fatal") / SCALE
    limits = {"3e-9 per hour (order of Kröger 2025)": 3e-9, "1e-7 per hour (footnote in Regulation (EU) 2022/1426)": 1e-7}
    accept = {k: [r for r, f in fatal.items() if f <= v] for k, v in limits.items()}
    hours = -np.log(1 - CONF) / _limit("AC-ped-fatal")
    quiet = {r: float(np.exp(-_risk(r, True, "AC-ped-fatal") * HOURS)) for r in RELEASES}
    (a, low), (b, high) = limits.items()
    return _row(f"Two published absolute values for deaths per hour against the sum of the fatal limits of RX-1, all at real scale. {INVENTED}",
                {"fatal_risk_per_hour_at_real_scale": fatal, "limit_of_RX_1_at_real_scale": limit, "releases_below_the_value": accept,
                    "hours_without_event_for_the_pedestrian_fatal_limit": hours,
                 "probability_of_no_pedestrian_death_in_the_drive": quiet}, {"kind": "criterion", "allowed_over_limit": {k: v / limit for k, v in limits.items()}},
                f"The limits of RX-1 were set in the order of the first value. The two values differ by a factor of {high / low:.0f}: below the first lie "
                f"{_and(accept[a])}, below the second {_and(accept[b])}.",
                f"One total hides who carries the risk: R1.1 stays below {low:g} per hour although its pedestrian limit is broken. And the value cannot be shown "
                f"by driving: {hours:.1e} h without a death are needed at RX-1 scale, and "
                f"a drive of {HOURS:,.0f} h sees no pedestrian death with R1.0 in {_pct(quiet['R1.0'])} of the cases.",
                "When a regulator or society has set the number; choose it before the risk is known, and split it by group of road users.",
                hours=hours, effort="zero-failure drive for one criterion", silent={"D1": "one total has no gap for one hazardous event",
                    "D11": "a fatal rate read from the serious curve is only a wrong number"},
                insight=f"Two published orders of magnitude, a factor of {high / low:.0f} apart, decide differently about the same release.",
                    favours="RX-1 uses this kind of criterion itself, split by group.")


def _searched_contacts(release: str, n: int, rng) -> tuple[np.ndarray, np.ndarray]:
    """(share of preventable contacts in LS-01, in LS-02) among n cases spread evenly over the parameter box, with the caps of the release for the factors drawn."""
    out = []
    for ls in ("LS-01", "LS-02"):
        p = T.block(release, ls)
        X, F = p.lo + (p.hi - p.lo) * rng.random((n, NVAR)), rng.random((n, NFAC)) < 0.5
        if ls == "LS-02":
            F[:, 4] = ~F[:, 3]                                    # hidden by a parked or by a stopped vehicle
        F[:, 5:] = False
        X[:, 0] = np.minimum(X[:, 0], np.where(F & (p.p_cap > 0), p.cap_f, np.inf).min(axis=1))
        hit = kernels.eval_x(p, X)["coll"].astype(bool)
        Y = X[hit]
        Y[:, 6], Y[:, 7], Y[:, LINE] = HUMAN_T_SYS[0], Y[:, 7] * HUMAN_BRAKE, p.hi[LINE]
        out.append(float((~kernels.eval_x(p, Y)["coll"].astype(bool)).sum() / n))
    return tuple(out)


@route("acceptance_criterion.reference_driver")
def reference_driver(quick: bool) -> dict:
    """Which collisions of RX-1 would a reference driver have avoided in the same encounter? Looked for in random use and by a search."""
    out, excused = {}, {}
    drivers = {"keeps the speed of RX-1": (HUMAN_T_SYS[0], {}), "careful, slows down at crossings": (CAREFUL_T_SYS[0], CAREFUL_SPEED)}
    for r in ("R1.0", "R1.1"):
        n = _sample_size(r, quick)
        for name, (reaction, slower) in drivers.items():
            preventable = kept = total = coll = 0.0
            for ls in ("LS-01", "LS-02"):
                s, p, lam = _harm_sample(r, ls, n), T.block(r, ls), _table(r)[ls]["lam"] / n
                X = s["x"].copy()
                X[:, 6], X[:, 7], X[:, 0] = reaction, X[:, 7] * HUMAN_BRAKE, X[:, 0] * slower.get(ls, 1.0)
                X[:, LINE] = p.hi[LINE]                           # he sees everything that is not hidden
                avoided = ~kernels.eval_x(p, X)["coll"].astype(bool)
                preventable, coll = preventable + lam * avoided.sum(), coll + lam * len(avoided)
                kept, total = kept + lam * s["h"][~avoided].sum(), total + lam * s["h"].sum()
            out[f"{r}, {name}"] = {"collisions_per_hour": coll, "preventable_per_hour": preventable, "excused_share_of_harm": kept / total,
                "excused_harm_in_A": kept / _limit()}
    lam = sum(_table("R1.1")[ls]["lam"] for ls in ("LS-01", "LS-02"))
    tests, rng = 1000, np.random.default_rng(6)
    use = {r: float(np.exp(-out[f"{r}, keeps the speed of RX-1"]["preventable_per_hour"] / lam * tests)) for r in ("R1.0", "R1.1")}
    searched = {r: _searched_contacts(r, 100_000 if quick else 400_000, rng) for r in RELEASES}
    passes = {r: float(np.prod([(1 - v) ** (tests // 2) for v in s])) for r, s in searched.items()}
    same, careful = (out[f"R1.0, {k}"] for k in drivers)
    return _row(f"Every contact of RX-1 with a pedestrian replayed with a reference driver, in random encounters from use and in cases spread evenly over the "
        f"parameter ranges. {INVENTED}",
                {"by_release_and_driver": out, "tests": tests, "share_of_searched_cases_with_a_preventable_contact": searched,
                    "probability_of_a_pass": {"random use": use, "search over the ranges": passes}},
                {"kind": "criterion", "allowed_over_limit": {"preventable contacts found by a search": 0.0, "excused by a driver who keeps the speed of RX-1 "
                    "(R1.0)": same["excused_harm_in_A"],
                                                              "excused by a careful driver (R1.0)": careful["excused_harm_in_A"]}},
                f"The rule 'no preventable contact' has no rate in it, so the result depends on how one looks. {tests:,} random encounters from use: R1.0 passes "
                f"in {_pct(use['R1.0'])}. {tests:,} cases spread over the ranges: R1.0 passes in "
                f"{_pct(passes['R1.0'])} and the safe R1.2 in {_pct(passes['R1.2'])}.",
                f"A reference driver who keeps the speed of the system, as in UN R157, excuses what both do wrong: {_pct(same['excused_share_of_harm'])} of the "
                f"harm of R1.0, {same['excused_harm_in_A']:.1f} times the limit of RX-1, because he drives as fast "
                f"past hidden places. A careful driver who slows down there excuses {_pct(careful['excused_share_of_harm'])}.",
                "To judge single recorded or staged cases and to explain them to an authority; with a driver who also chooses the speed. Not "
                "to accept a rate of harm.",
                runs=tests, effort=f"{tests:,} cases", silent={"D4": "no exposure in the rule", "D5": "more collisions disappear from the simulation before they "
                    "are judged", "D2": "no exposure in the rule"},
                insight="Two choices decide the result: whether the reference driver picks his own speed, and whether one searches or samples.")


# ---- validation target (9): all on serious harm of pedestrians, hidden conditions included -----------------------------------------

def _rates() -> dict:
    return {r: _risk(r) for r in RELEASES}


def _in_a(v: float) -> str:
    """A rate in units of the limit."""
    return f"{v / _limit():.2g} A"


def _fixed_plan(k: int) -> float:
    """Hours after which at most k events show rate <= A with confidence 0.95."""
    return float(chi2.ppf(CONF, 2 * k + 2) / (2 * _limit()))


def _accepts(k: int, hours: float) -> dict:
    """P(at most k events in `hours`) at the true rate of each release, and at the limit."""
    return {r: float(poisson.cdf(k, v * hours)) for r, v in _rates().items()} | {"rate = A": float(poisson.cdf(k, _limit() * hours))}


def _of_releases(shares: dict) -> dict:
    return {r: shares[r] for r in RELEASES}


COUNTING = {"D2": "double counted hours look like evidence", "D4": "hours on easy roads count as much as others",
            "D9": "events of another release fit any count", "D10": "a count of frames instead of events or hours changes the target without a sign"}


@route("validation_target.zero_failure")
def zero_failure(quick: bool) -> dict:
    """Drive without an event."""
    hours, accept = _fixed_plan(0), _accepts(0, _fixed_plan(0))
    double = float(np.exp(-_risk("R1.1") * hours / 2))
    return _row("Drive until ln(20)/A hours without a serious injury of a pedestrian, one criterion only.", {"hours": hours, "share_accepted": accept,
                "R1.1_if_hours_are_counted_twice": double}, _release(_of_releases(accept)),
                f"Accepts the safe R1.2 in only {_pct(accept['R1.2'])} of the programmes, because a single injury ends the programme and a safe system causes some "
                f"too. It accepts R1.0 in {_pct(accept['R1.0'])} and R1.1 in {_pct(accept['R1.1'])}. A system exactly at the limit passes in "
                f"{_pct(accept['rate = A'])}, as promised.",
                f"R1.2 is safe ({_in_a(_risk('R1.2'))}) and still fails in {_pct(1 - accept['R1.2'])} of the programmes. The misuse that nobody notices: if the "
                f"hours are counted twice, R1.1 passes in {_pct(double)}.",
                "For very rare events of a system that is at least ten times better than the limit, and for a first estimate of the effort.",
                bound=_bound(1 - accept["rate = A"], 1, how="exact"), hours=hours, effort=f"{hours / HOURS:.1f} times the whole confirmatory drive, for one of six "
                    f"criteria", silent=COUNTING | {"D2": "(shown) double counted hours look like evidence"},
                insight=f"Zero failures protects the public, not the project: a release at {_in_a(_risk('R1.2'))} passes in {_pct(accept['R1.2'])} of the cases.")


@route("validation_target.k_failure")
def k_failure(quick: bool) -> dict:
    """Allow k events, planned; and the misuse: extend the drive until the count fits."""
    k, most, reps, rng = 10, 40, 20_000 if quick else 200_000, np.random.default_rng(6)
    hours, accept = _fixed_plan(k), _accepts(k, _fixed_plan(k))
    times = np.cumsum(rng.exponential(1 / _limit(), (reps, most + 1)), axis=1)                          # event times at rate = A
    peeking = float(np.mean((times > np.array([_fixed_plan(j) for j in range(most + 1)])).any(axis=1)))
    return _row(f"Up to {k} serious injuries allowed, hours fixed in advance.", {"k": k, "hours": hours, "share_accepted": accept,
        "false_acceptance_if_extended_until_it_fits": peeking,
                "most_events_in_that_case": most}, _release(_of_releases(accept)),
                f"Accepts {_says(_of_releases(accept))} of the programmes, for {hours / _fixed_plan(0):.1f} times the hours of the zero-failure plan.",
                f"The misuse: if the team drives on after each event until the count fits the next k (up to {most}), a system exactly at the limit is accepted in "
                f"{_pct(peeking)} of the programmes instead of {_pct(accept['rate = A'])}.",
                "When a good but not excellent system must have a fair chance; k is written down before the first hour. Not for injuries on public roads, but for "
                "hazardous behaviours or simulated events.",
                bound=_bound(1 - accept["rate = A"], 1, how="exact"), hours=hours, effort=f"{k} injured people would be part of the plan",
                    silent=COUNTING | {"D8": "(shown) k chosen after the data"},
                insight=f"k is part of the plan: chosen after the data it turns an error of {_pct(accept['rate = A'])} into {_pct(peeking)}.")


def _sprt_paths(rate: float, reps: int, seed: int, low: float, high: float, gain: float, slope: float, max_events: int = 400) -> tuple[np.ndarray, np.ndarray]:
    """(accepted, hours) of Wald's test looked at continuously: LLR = gain k - slope T, accept at low, reject at high."""
    gaps = np.random.default_rng(seed).exponential(1 / rate, (reps, max_events))
    t = np.cumsum(gaps, axis=1)
    k = np.arange(1, max_events + 1)
    accept_at = (gain * (k - 1) - low) / slope                    # hours at which the LLR falls to `low` with k - 1 events
    accept = t > accept_at
    reject = ~accept & (gain * k - slope * t >= high)
    first = np.argmax(accept | reject, axis=1)
    rows = np.arange(reps)
    ok = accept[rows, first]
    return ok, np.where(ok, accept_at[first], t[rows, first])


@route("validation_target.sprt")
def sprt_target(quick: bool) -> dict:
    """Wald's test of 0.3 A against A."""
    a, reps, good, middle = _limit(), 4000 if quick else 40_000, 0.3, 0.6
    lam0, lam1, alarm = good * a, a, 0.2
    miss = (1 - CONF) * (1 - alarm)                               # Wald guarantees a miss of miss / (1 - alarm), not of miss
    low, high = np.log(miss / (1 - alarm)), np.log((1 - miss) / alarm)
    textbook = float(_sprt_paths(a, reps, 19, np.log((1 - CONF) / (1 - alarm)), np.log(CONF / alarm), np.log(lam1 / lam0), lam1 - lam0)[0].mean())
    out = {}
    for i, (name, rate) in enumerate({**_rates(), "rate = A": a, "good": lam0, "middle": middle * a}.items()):
        ok, h = _sprt_paths(rate, reps, 20 + i, low, high, np.log(lam1 / lam0), lam1 - lam0)
        out[name] = {"rate_in_A": rate / a, "share_accepted": float(ok.mean()), "mean_hours": float(h.mean())}
    k = next(k for k in range(100) if poisson.cdf(k, lam0 * _fixed_plan(k)) >= 1 - alarm)
    fixed, accept = _fixed_plan(k), {r: out[r]["share_accepted"] for r in RELEASES}
    assert sequential.sprt_poisson(0, 1.0001 * -low / (lam1 - lam0), lam0, lam1, alarm, miss) == "accept_h0"
    return _row(f"Likelihood ratio of {good:g} A against A, looked at all the time; release error 5 %, chance of {1 - alarm:.0%} at {good:g} A.",
                {"by_rate": out, "fixed_plan_with_the_same_errors": {"k": k, "hours": fixed}, "release_error_with_the_textbook_limits_for_5_percent": textbook},
                    _release(accept),
                f"Accepts {_says(accept)} of the programmes. A system at the limit passes in {_pct(out['rate = A']['share_accepted'])} although one looks all the "
                f"time; at {good:g} A the test needs "
                f"{out['good']['mean_hours'] / fixed:.2f} of the hours of the fixed plan with equal errors.",
                f"Between the two rates there is no statement: a system at {middle:g} A, below the limit, is released in {_pct(out['middle']['share_accepted'])} "
                f"of the programmes, after {out['middle']['mean_hours'] / fixed:.2f} times the fixed hours on "
                f"average. And Wald's limits are approximate: with the textbook value for 5 % the release error is {_pct(textbook)}; the limits "
                f"used here guarantee 5 %.",
                "When the events arrive one by one and looking early is unavoidable; both rates and errors are frozen first.",
                bound=_bound(1 - out["rate = A"]["share_accepted"], reps), hours=out["good"]["mean_hours"], effort=f"mean hours at {good:g} A; the length is not "
                    f"known in advance", silent=COUNTING,
                insight="Continuous looking costs no error if the test is built for it.")


def _bayes_row(name: str, shape: float, hours_of_prior: float, reps: int, seed: int) -> tuple[dict, dict]:
    """(share accepted per release after the hours of the zero-failure plan, numbers) for a Gamma prior on the rate."""
    rng, a, hours = np.random.default_rng(seed), _limit(), _fixed_plan(0)
    limit_of = {t: {r: bayes.gamma_posterior_upper(rng.poisson(v * t, reps), t, shape, hours_of_prior, CONF) for r, v in _rates().items()} for t in (HOURS, hours)}
    accept = {t: {r: float(np.mean(u <= a)) for r, u in v.items()} for t, v in limit_of.items()}
    return accept[hours], {"prior": name, "weight_of_the_prior_in_hours": hours_of_prior, "weight_in_drives": hours_of_prior / HOURS,
        "share_accepted_after_the_drive": accept[HOURS],
                           "share_accepted_after_the_hours_of_the_zero_failure_plan": accept[hours],
                           "coverage_of_the_true_rate": {r: float(np.mean(u >= _rates()[r])) for r, u in limit_of[hours].items()}}


@route("validation_target.bayes")
def bayesian(quick: bool) -> dict:
    """Flat prior on the rate."""
    reps, hours = 20_000, _fixed_plan(0)
    accept, numbers = _bayes_row("flat", 1.0, 1e-9, reps, 8)
    zero = _accepts(0, hours)
    cover = numbers["coverage_of_the_true_rate"]
    return _row("Serious injuries of pedestrians after the hours of the zero-failure plan, flat prior on the rate.", numbers, _release(accept),
                f"Accepts {_says(accept)} of the programmes, the same as the zero-failure plan within the error of {reps:,} repetitions "
                f"({_says(_of_releases(zero))}): with a flat prior the 95 % bound equals the classical one.",
                f"It buys nothing: after the {HOURS:,.0f} h of the drive no release is accepted ({_says(numbers['share_accepted_after_the_drive'])}). A gain comes "
                f"only from a prior with weight, see the next route.",
                "To show beside any informative prior what the data alone say.", bound=_bound(min(cover.values()), reps), hours=hours, silent=COUNTING,
                insight="Without a prior opinion Bayes and the classical bound say the same here.")


@route("validation_target.bayes_twin")
def bayesian_twin(quick: bool) -> dict:
    """Prior on the rate made from the result of the unchecked twin."""
    reps, a, belief, hours, rng = 20_000, _limit(), _twin_risk("R1.1", quick), _fixed_plan(0), np.random.default_rng(18)
    accept, numbers = _bayes_row("mean = result of the twin before any data", 1.0, 1 / belief, reps, 8)
    empty = float(bayes.gamma_posterior_upper(0, 0.0, 1.0, 1 / belief, CONF))
    drawn = rng.exponential(belief, reps)                         # worlds in which the prior is right
    own = float(np.mean(bayes.gamma_posterior_upper(rng.poisson(drawn * hours), hours, 1.0, 1 / belief, CONF) >= drawn))
    cover = numbers["coverage_of_the_true_rate"]
    numbers |= {"twin_result_in_A": belief / a, "bound_without_any_hour_in_A": empty / a, "coverage_if_the_prior_is_right": own}
    return _row("Serious injuries of pedestrians after the hours of the zero-failure plan. Prior: exponential, with the risk that the unchecked twin gives for "
        "R1.1 as its mean.", numbers,
                _release(accept, belief={r: bool(v <= empty) for r, v in _rates().items()}),
                f"The prior weighs as much as {1 / belief:,.0f} h without an event, {1 / belief / HOURS:.1f} times the whole drive. If it is right, the bound "
                f"holds in {_pct(own)}. Accepts {_says(accept)} of the programmes.",
                f"The prior is wrong for R1.1, whose rate is {_rates()['R1.1'] / belief:.0f} times the twin's: the bound then covers the truth in "
                f"{_pct(cover['R1.1'])}. It would even pass without a single hour: its 95 % limit before any data is "
                f"{empty / a:.2f} A.",
                "Only with a prior from data on the same quantity; print its weight in hours beside the hours driven, and the result with a flat prior.",
                bound=_bound(own, reps), hours=hours, silent=COUNTING | {"D5": "(shown) an optimistic twin enters as the prior", "D6": "as D5"},
                insight="A prior made from the simulator hands the decision to the simulator. Its weight in hours shows how much.")


@route("validation_target.cbi")
def conservative_bayes(quick: bool) -> dict:
    """Conservative Bayesian inference with one belief: P(rate <= A/10) = 0.9."""
    a, theta, part = _limit(), 0.9, 0.1
    eps, plain = part * a, _fixed_plan(0)
    hours = bayes.cbi_zero_failure_requirement(a, CONF, theta, eps)
    reps, rng = 200_000, np.random.default_rng(9)
    good = rng.random(reps) < theta                               # the worst prior that agrees with the belief: mass at eps and just above A
    kept = rng.random(reps) < np.exp(-np.where(good, eps, a) * hours)
    posterior = float(good[kept].mean())
    accept, true = {r: float(np.exp(-v * hours)) for r, v in _rates().items()}, float(np.exp(-eps * hours))
    needs = {t: bayes.cbi_zero_failure_requirement(a, CONF, t, eps) / plain for t in (0.5, 0.9, 0.94)}
    return _row(f"Failure-free hours needed if one believes with {theta:.0%} that the rate is below {part:g} A.", {"hours": hours,
        "hours_over_zero_failure_plan": needs, "share_accepted": accept,
                "share_accepted_if_the_belief_is_true": true, "rate_in_A": {r: v / a for r, v in _rates().items()}, "worst_case_posterior_reached": posterior},
                _release(accept, belief={r: bool(v <= eps) for r, v in _rates().items()}),
                f"Accepts R1.1, which is above the limit, in {_pct(accept['R1.1'])} of the programmes, because the belief replaces hours: the rule asks for only "
                f"{hours / plain:.2f} of the zero-failure hours, and here the belief is false. For the worst prior that fits the belief it keeps its promise "
                f"(confidence {_pct(posterior)}). For a system at {part:g} A, where the belief is true, it accepts in {_pct(true)} of the programmes.",
                f"Here the belief is false for {sum(v > eps for v in _rates().values())} of {len(RELEASES)} releases "
                f"({', '.join(f'{r} at {_in_a(v)}' for r, v in _rates().items())}), and nothing in the hours driven warns.",
                f"When engineering evidence supports the two numbers and an assessor signs them; show the requirement for theta = 0.5 beside it ({needs[0.5]:.2f} "
                f"of the zero-failure hours).",
                bound=_bound(posterior, int(kept.sum())), hours=hours, effort="plus the work to justify theta and epsilon",
                silent=COUNTING | {"D5": "a belief that rests on the twin", "D9": "a belief that rests on the release before"},
                insight=f"Belief buys hours: theta = 0.9 instead of 0.5 cuts them by {needs[0.5] / needs[0.9]:.1f}, whether the belief is true or not.")


@route("validation_target.c2_chain")
def c2_chain(quick: bool) -> dict:
    """R_HB = A / P(harm | HB) with one value over both crossing scenarios, against the sum over scenarios; both with values of the same release."""
    a, table, crossing = _limit(), {r: _table(r) for r in RELEASES}, ("LS-01", "LS-02")
    given = {r: {ls: t[ls]["q_serious"] / t[ls]["q_hb"] for ls in PED} for r, t in table.items()}
    rate = {r: {ls: t[ls]["lam"] * t[ls]["q_hb"] for ls in crossing} for r, t in table.items()}
    harm = {r: sum(t[ls]["lam"] * t[ls]["q_serious"] for ls in crossing) for r, t in table.items()}
    rest = {r: _table(r)["LS-07"]["lam"] * _table(r)["LS-07"]["q_serious"] for r in RELEASES}
    pooled = {r: harm[r] / sum(rate[r].values()) for r in RELEASES}
    reps, rng = 2000, np.random.default_rng(10)
    up = {r: bounds.poisson_upper(rng.poisson(sum(rate[r].values()) * HOURS, reps), HOURS, CONF) * pooled[r] for r in RELEASES}
    cover, accept = ({r: float(np.mean(v)) for r, v in d.items()} for d in ({r: up[r] >= harm[r] for r in up}, {r: up[r] + rest[r] <= 0.9 * a for r in up}))
    # the same values carried over from R1.0: to the chain, and to the sum over scenarios
    moved = {"chain": {r: sum(rate[r].values()) * pooled["R1.0"] / harm[r] for r in RELEASES},
        "sum over scenarios": {r: sum(rate[r][ls] * given["R1.0"][ls] for ls in crossing) / harm[r] for r in RELEASES}}
    one = {r: sum(rate[r].values()) * given[r]["LS-02"] / harm[r] for r in RELEASES}
    contact = {ls: table["R1.0"][ls]["q_coll"] / table["R1.0"][ls]["q_hb"] for ls in crossing}
    spread = max(given["R1.0"][ls] for ls in crossing) / min(given["R1.0"][ls] for ls in crossing)
    return _row("'Does not yield' (HB-1) at zebra crossings: the rate of the behaviour from the drive times one value of P(serious harm | HB-1). The value is "
        "taken from the same release and assumed to be known.",
                {"P_harm_given_HB": given, "P_harm_given_HB_over_both_scenarios": pooled, "HB_1_per_hour": {r: sum(v.values()) for r, v in rate.items()},
                    "R_HB_target_per_hour": {r: a / v for r, v in pooled.items()},
                 "share_accepted": accept, "coverage": cover, "risk_over_truth_with_values_of_R1.0": moved,
                 "risk_over_truth_with_the_value_of_LS-02_for_both": one}, _release(accept),
                f"With its own value for each release the chain is right: it accepts {_says(accept)} of the repetitions and its bound covers the truth in at least "
                f"{_pct(min(cover.values()))}.",
                f"The value does not travel. P(serious harm | HB-1) is {spread:.0f} times larger in clear view than behind an occluder. Behind an occluder RX-1 "
                f"mostly stops late inside the crossing, and {_pct(contact['LS-02'])} of the events are contacts, "
                f"against {_pct(contact['LS-01'])} in clear view. With the values of R1.0 the chain gives {moved['chain']['R1.2']:.1f} times the true risk of "
                f"R1.2; the sum over scenarios has the same problem ({moved['sum over scenarios']['R1.2']:.1f} times). "
                f"With the value of LS-02 for both scenarios the chain gives {one['R1.1']:.2f} times the true risk of R1.1.",
                "When one behaviour has one scenario, or when P(harm | HB) is estimated again for every release and mix of scenarios. The behaviour can "
                "then be counted on the road.",
                bound=_bound(min(cover.values()), reps), hours=3 / (a / pooled["R1.1"]),
                effort=f"about {3 * pooled['R1.1'] / a:,.0f} h without an event for the target, against {_fixed_plan(0):,.0f} h for direct harm; plus the "
                    f"evidence for P(harm | HB)",
                silent={"D2": "the behaviour is counted once per overlapping scenario", "D9": "(shown) P(harm | HB) of the release before",
                    "D11": "P(harm | HB) carries the injury curve",
                        "D5": "P(harm | HB) comes from the simulation"},
                insight=f"The chain moves the evidence from {_fixed_plan(0):.1e} h to {3 * pooled['R1.1'] / a:.1e} h, and the whole difficulty into P(harm | HB), "
                    f"which holds for one release and one mix of scenarios.",
                favours="P(serious harm | HB-1) is taken from the truth, without any uncertainty. In practice it is the hard part.")


@route("validation_target.tc_union")
def tc_union(quick: bool) -> dict:
    """One target per triggering condition and one for the encounters in none of them; the bounds are added."""
    full, cells = _tc_variants(quick)["conditions and 'none of them'"], _condition_cells("R1.1", quick)
    parts = [lam for lam, _ in (*cells["cells"].values(), *cells["none"].values()) if lam > 0]
    top = max(kernels.injury_sup(T.block("R1.1", ls))[0] for ls in PED)
    need = np.log(len(parts) / (1 - CONF)) * top * len(parts) * sum(parts) / (0.9 * _limit())      # zero harm in every cell, equal shares of 0.9 A and of 5 %
    single = -np.log(1 - CONF) * top * sum(_table("R1.1")[ls]["lam"] for ls in PED) / (0.9 * _limit())
    hidden = 1 - _risk("R1.1", False) / _risk("R1.1")
    return _row("Pedestrian scenarios: a target for every listed triggering condition and for the encounters in none of them, 5 % shared by all, bounds added up.",
                {"cells": len(parts), "share_accepted": full["share_accepted"], "coverage_of_the_known_risk": full["coverage"],
                    "median_bound_over_known_risk": full["median_bound_over_known_risk"],
                 "runs_without_harm_to_show_all_targets": need, "runs_without_harm_for_one_common_target": single}, _release(full["share_accepted"], "known"),
                f"Accepts R1.1 in {_pct(full['share_accepted']['R1.1'])} of the repetitions, because every cell holds known harm only: the known risk of R1.1 is "
                f"below the limit, and what nobody listed has no cell. It accepts R1.0 in {_pct(full['share_accepted']['R1.0'])} and R1.2 in "
                f"{_pct(full['share_accepted']['R1.2'])}. The bound covers the known risk in at least {_pct(min(full['coverage'].values()))}.",
                f"Targets per condition are dear: {len(parts)} cells need {need:.1e} runs without harm, {need / single:.0f} times as many as one common target. "
                f"And no cell holds a condition that nobody listed; those cause {_pct(hidden)} of the total risk of R1.1.",
                "To see which condition deserves a measure; as a bound only with a cell for everything outside the list and a separate term "
                "for unlisted conditions.",
                bound=_bound(min(full["coverage"].values()), full["reps"], ratio=full["median_bound_over_known_risk"]["R1.1"]), runs=need,
                    effort=f"{len(parts)} targets",
                sees={"D2": "overlapping cells show up as a sum above the total"}, silent={"D3": "harm outside every region counts only if somebody opened the "
                    "cell for it", "D5": "all cells use the same twin"},
                insight="A list of conditions is not a partition of the encounters. The cell 'none of them' makes the sum a bound on the "
                    "known risk, and only on that.")


# ---- small probabilities (10, 11) ------------------------------------------------------------------------------------------------

PLAIN, TRAPS = ("linear_d2", "four_branch"), ("two_sided", "hidden_island", "bimodal")
NAMES = {"linear_d2": "one plain region", "four_branch": "four regions", "two_sided": "a second side", "hidden_island": "a hidden island",
    "bimodal": "two mechanisms", "LS-02": "LS-02 of RX-1"}


@lru_cache
def _benchmark(quick: bool) -> dict:
    """{(problem, method): row of rare.benchmark}, every method on the same problems: two plain ones, three built to hide a region or a mechanism, and
    LS-02 of R1.0 in the twin."""
    methods = ("crude_mc", "mean_shift_is", "defensive_is", "multi_is", "stratified_mc", "subset_simulation", "evt_gpd")
    probs = [q for q in rare.problems() if q.name in PLAIN + TRAPS]
    rows = rare.benchmark(20_000 if quick else 200_000, 20 if quick else 200, 1, probs, methods)
    rows += rare.benchmark(10_000 if quick else 50_000, 4 if quick else 200, 1, [rare.ls02_twin()], methods)
    return {(r["problem"], r["method"]): r for r in rows}


def _rare_row(method: str, quick: bool, failure, use: str, estimate: str, insight=None, sees=None, silent=None, favours=None,
              because="") -> dict:
    """Score of one rare-event method over the benchmark problems it was run on. failure: function of {problem: row} -> text. estimate: what is known
    about its mean by construction. because: the reason why the bound holds or not."""
    rows = {q: r for (q, m), r in _benchmark(quick).items() if m == method}
    worst = max(rows, key=lambda q: rows[q]["miss"])
    keep = [NAMES[q] for q, r in rows.items() if r["miss"] <= 1 - CONF + 3 * np.sqrt(CONF * (1 - CONF) / r["reps"])]
    numbers = {q: {k: r[k] for k in ("median_ratio", "mean_ratio", "mean_se", "miss", "upper_ratio", "evals", "reps")} for q, r in rows.items()}
    plain, traps = [NAMES[q] for q in rows if q in PLAIN], [NAMES[q] for q in rows if q in TRAPS]
    return _row(f"Problems with known probability: {len(plain)} without a trap ({', '.join(plain)}), {len(traps)} built to hide a second region or "
        f"mechanism ({', '.join(traps)})"
                + ", and LS-02 of R1.0 in the twin.", numbers, {"kind": "probability",
                    "over_truth": {NAMES[q]: r["median_ratio"] for q, r in rows.items()}},
                f"The 95 % bound holds on {len(keep)} of {len(rows)} "
                f"problems" + (f" ({', '.join(keep)})" if 0 < len(keep) < len(rows) else "") + because + ". " + estimate + " Mean estimate over truth, with standard error: "
                + ", ".join(f"{NAMES[q]} {_ratio(r['mean_ratio'])} ± {_ratio(r['mean_se'])}" for q, r in rows.items()) + ".", failure(rows), use,
                bound=_bound(1 - rows[worst]["miss"], rows[worst]["reps"], ratio=rows[worst]["upper_ratio"], by_problem={NAMES[q]: {"coverage": 1 - r["miss"],
                    "reps": r["reps"]} for q, r in rows.items()}),
                runs=rows["linear_d2"]["evals"], effort="one use on one scenario", sees=sees,
                silent={"D5": "the method is exact for the model it samples, whatever the model is worth", "D11": "harm is taken from the model"} | (silent or {}),
                    insight=insight, favours=favours)


UNBIASED = ("By construction the estimate is right on average, but a single use can be far off. The standard error below does not know of a region "
    "that no repetition met, so a "
            "mean below 1 with a small error means just that.")


@route("small_probability.crude_mc")
def crude_mc(quick: bool) -> dict:
    """Plain sampling with an exact bound."""
    q = _table("R1.1", False)["LS-01"]["q_serious"]
    return _rare_row("crude_mc", quick, lambda r: f"It needs runs: in LS-01 of R1.1 the known harm probability is {q:.1e}, so the first harm is "
        f"expected after {1 / q:.1e} runs, "
                     f"{RUN_SECONDS / q / 3600:,.0f} nominal hours. On the hidden island a use of this size reports zero or a few hits: its bound is "
                     f"{_ratio(r['hidden_island']['upper_ratio'])} times the truth in the median.",
                     "Always as the reference, and for the verdict whenever a run costs microseconds, as here.", UNBIASED, "The simplest method whose bound needs "
                     "no knowledge of the failure region.",
                     favours="RX-1 uses it, and in RX-1 a run costs microseconds. With a simulator at real speed the comparison would weigh runs more.")


@route("small_probability.mean_shift_is")
def mean_shift_is(quick: bool) -> dict:
    """All samples around one design point."""
    return _rare_row("mean_shift_is", quick, lambda r: f"One design point sees one region. With a second side the estimate is "
        f"{_ratio(r['two_sided']['median_ratio'])} of the truth in the median, and the tight interval misses it in "
                     f"{_pct(r['two_sided']['miss'])} of the uses; with four regions {_ratio(r['four_branch']['median_ratio'])} and "
                     f"{_pct(r['four_branch']['miss'])}. With two mechanisms it follows the near misses and reports "
                     f"{_ratio(r['bimodal']['median_ratio'])} of the truth.", "When one failure region is known to dominate: on the plain problem it is right and "
                     "precise. To find out whether that is so takes another method.",
                     "With one region the estimate is right; mass that the design point does not reach is missing in practice.", "The interval describes the "
                     "scatter inside the region that was found.",
                     silent={"D7": "(shown) a missed region leaves no trace"})


@route("small_probability.multi_is")
def multi_is(quick: bool) -> dict:
    """Several design points from a clustered pilot, a tenth of the samples from use, normal-theory interval."""
    single = _benchmark(quick)["LS-02", "mean_shift_is"]
    bounded = {q: r for (q, m), r in _benchmark(quick).items() if m == "multi_is_bounded"}
    worst = max(v["miss"] for v in bounded.values())
    return _rare_row("multi_is_clt", quick, lambda r: f"The scenario of RX-1 is harder than the textbook problems: on LS-02 the median estimate is "
        f"{_ratio(r['LS-02']['median_ratio'])} of the truth and the interval misses in {_pct(r['LS-02']['miss'])} of the uses, against {_pct(single['miss'])} with "
        f"one design point; on the five others in at most {_pct(max(v['miss'] for q, v in r.items() if q != 'LS-02'))}. With the bounded-weight bound the same "
        f"samples {f'miss in at most {_pct(worst)} of the uses' if worst else 'never miss'}, and that bound is {_ratio(bounded['LS-02']['upper_ratio'])} times the truth on "
        f"LS-02. A region that the pilot does not meet is as lost as with one design point.",
                     "As the normal form of importance sampling when several regions are possible, with the bounded-weight or betting bound beside it.", UNBIASED,
                     "Several design points repair on the textbook problems what one design point misses. The estimate is then right on average, which does "
                     "not make the interval of a single use right.", silent={"D7": "a region that the pilot does "
                     "not meet leaves no trace"})


@route("small_probability.defensive_is_clt")
def defensive_is_clt(quick: bool) -> dict:
    """One design point, a tenth of the samples from use, normal-theory interval."""
    return _rare_row("defensive_is_clt", quick, lambda r: f"The tenth from real use can hit a second region, but rarely does: the interval misses in "
        f"{_pct(r['two_sided']['miss'])} (a second side) and {_pct(r['bimodal']['miss'])} (two mechanisms) "
                     "of the uses.", "For planning, with a bound that uses the largest weight beside it.", UNBIASED, "The share from use repairs the estimate on "
                     "average, not the interval.",
                     silent={"D7": "(shown) most runs never visit the second region"})


@route("small_probability.defensive_is_bounded")
def defensive_is_bounded(quick: bool) -> dict:
    """The same samples with a distribution-free bound from the largest weight."""
    crude = {q: r for (q, m), r in _benchmark(quick).items() if m == "crude_mc"}
    return _rare_row("defensive_is_bounded", quick, lambda r: f"Safe but blunt with a share of a tenth from use: the bound is "
        f"{_ratio(r['two_sided']['upper_ratio'])} times the truth with a second side, against "
                     f"{_ratio(crude['two_sided']['upper_ratio'])} for crude sampling with the same number of runs, and {_ratio(r['linear_d2']['upper_ratio'])} "
                     f"against {_ratio(crude['linear_d2']['upper_ratio'])} on the plain problem.",
                     "When a guarantee is needed and the budget is far beyond the crossover, see the betting bound; else crude sampling.", UNBIASED,
                     "A valid bound pays for regions nobody looked at; with a small share from use this costs more than importance sampling gains.",
                     sees={"D7": "a missed region is inside the bound, because no weight exceeds 1/a"},
                     because=", because no weight can exceed 1/a, so that a region which nobody met is inside the bound; this allowance also makes it wide")


@route("small_probability.stratified_is")
def stratified_is(quick: bool) -> dict:
    """Core by crude sampling, outside by importance sampling."""
    return _rare_row("stratified_mc", quick, lambda r: f"The outside stratum has one design point: with two mechanisms the median estimate is "
        f"{_ratio(r['bimodal']['median_ratio'])} of the truth, and the bound is "
                     f"{_ratio(min(v['upper_ratio'] for v in r.values()))} to {_ratio(max(v['upper_ratio'] for v in r.values()))} times the truth.",
                     "When strata with exactly known probability exist, such as night and wet road; the truth module of this mock works that way.", UNBIASED,
                     "It splits the error budget and pays both parts.",
                     sees={"D7": "as defensive importance sampling with bounded weights"})


@route("small_probability.subset")
def subset(quick: bool) -> dict:
    """Levels of the margin with Markov chains, five runs, t interval over them."""
    return _rare_row("subset_simulation", quick, lambda r: "The bound tested is our t interval over five runs, not part of the method. It lies below the truth in "
        "" + ", ".join(f"{_pct(v['miss'])} ({NAMES[q]})" for q, v in r.items())
                     + " of the uses. On the hidden island this happens because single runs lose the island: the score leads away from it, and "
                         "the run gives no warning.",
                     "To get the order of magnitude of a probability below 1e-6 when the margin g is smooth and knows every way to fail.",
                     "The estimate has a small bias of unknown sign.",
                     "It needs a margin that knows every way to fail.", silent={"D7": "a region that the score does not lead to is lost"})


@route("small_probability.evt")
def evt(quick: bool) -> dict:
    """Generalised Pareto tail fitted to the largest 2 % of the margins, extrapolated to contact."""
    return _rare_row("evt_gpd", quick, lambda r: f"Fitted to the worst 2 % of the runs (our choice). Near misses of one mechanism, collisions of another: the "
        f"estimate is {_ratio(r['bimodal']['median_ratio'])} times the truth in the median. Even on "
                     f"the plain problem it is {_ratio(r['linear_d2']['median_ratio'])} and the bound misses in {_pct(r['linear_d2']['miss'])}; where failures are "
                     f"more frequent (four regions) it is {_ratio(r['four_branch']['median_ratio'])}.",
                     "To watch a trend of near misses of one mechanism; not to state a collision probability far beyond the data.", "The estimate depends on the "
                     "threshold and on the tail family.",
                     "Near misses predict the collisions of their own mechanism only.", silent={"D7": "(shown) as with two mechanisms",
                     "D3": "a mechanism without near misses is invisible"}, because=". On the others it fails, because it extends the near misses with a fitted curve: the curve can be off, "
                     "and the near misses can belong to another mechanism than the failures")


# Betting bound for a bounded mean: fractions of the largest allowed bet and their weights, fixed before any data.
BETS = 0.5 ** np.arange(8)
BET_WEIGHTS = np.r_[0.5, np.full(7, 0.5 / 7)]
ROUND_UP = 1.005


def missing_mass_upper_poisson(counts, n, conf):
    """Upper bound on the missing mass U = sum of p_i over the types not seen, for Poisson sampling. Much tighter than
    rx1.stats.unknown.missing_mass_upper when few types are rare. Here and not there, because that file is part of the frozen plan hash.

    counts: how often each type was seen, last axis = types (zeros may be left out or kept); n = expected number of draws.

    Statement   P(U <= bound) >= conf for every distribution over types.
    Assumptions The number of draws is Poisson with mean n, so the counts N_i are independent Poisson(x_i), x_i = n p_i: a drive of fixed
                length. Types fixed before looking at the data. n is known, or replaced by a lower bound.
    Derivation  L = ln(2/delta), X = n U = sum x_i 1{N_i = 0}, G = sum over the seen types of 2^(1 - N_i), m = E G.
                (1) E exp(X/2) = prod(1 + e^-x_i (e^(x_i/2) - 1)) <= exp(sum(e^(-x_i/2) - e^-x_i)), and m = 2 sum(e^(-x_i/2) - e^-x_i).
                    Markov: P(X >= m + 2L) <= exp(-L) = delta/2.
                (2) G is a sum of independent values in [0, 1]. Chernoff's lower tail: P(G <= m - sqrt(2 m L)) <= delta/2.
                    Solved for m: m <= G + L + sqrt(L^2 + 2 G L).
                Together: U <= (G + 3L + sqrt(L^2 + 2 G L)) / n.
    Fails       As rx1.stats.unknown.missing_mass_upper; encounters that come in clusters inside a drive (then the drive is the draw)."""
    if not 0 < conf < 1:
        raise ValueError("conf must lie in (0, 1)")
    counts, level = np.asarray(counts, float), np.log(2 / (1 - conf))
    g = np.where(counts > 0, 2.0 ** (1 - counts), 0.0).sum(axis=-1)
    return np.minimum((g + 3 * level + np.sqrt(level**2 + 2 * g * level)) / n, 1.0)[()]


def betting_upper(values, n: int, wmax: float, conf: float) -> float:
    """Upper bound on the mean of n i.i.d. values in [0, wmax]; `values` holds the non-zero ones.

    Statement   P(mean <= bound) >= conf at finite n for every distribution on [0, wmax].
    Derivation  Waudby-Smith & Ramdas 2024 (J. R. Stat. Soc. B 86, 1-27), one-sided. With Z = V/wmax and the hypothesis E Z = m, the capital
                prod_i (1 + c (m - Z_i) / (1 - m)) is non-negative for 0 <= c <= 1 and has mean <= 1 if E Z >= m; so has the average over a fixed
                set of c. By Markov it exceeds 1/delta with probability <= delta. It grows with m; the bound is the m at which it reaches 1/delta.
                c = 1 gives the zero-failure bound: no non-zero value in n draws -> wmax ln(2/delta)/n here (weight 1/2 on c = 1).
    Rounding    Values are rounded up to a grid of 0.5 %, which can only lower the capital.
    Fails       wmax below the largest possible value; a proposal adapted on the same samples."""
    z = np.asarray(values, float) / wmax
    if len(z) and not (z.min() > 0 and z.max() <= 1 + 1e-12):
        raise ValueError("values must lie in (0, wmax]")
    index = np.minimum(np.ceil(np.log(z) / np.log(ROUND_UP) - 1e-9), 0).astype(int)
    count = np.bincount(-index) if len(z) else np.zeros(1)
    grid, zeros = ROUND_UP ** -np.arange(len(count), dtype=float), n - len(z)
    grid, count = grid[count > 0], count[count > 0]

    def log_capital(m: float) -> float:
        with np.errstate(divide="ignore"):
            each = zeros * np.log1p(BETS * m / (1 - m)) + np.log(np.maximum(1 + BETS[:, None] * (m - grid) / (1 - m), 0.0)) @ count
        return float(np.logaddexp.reduce(each + np.log(BET_WEIGHTS)))

    wanted = -np.log(1 - conf)
    low, high = max(float(count @ grid) / n if len(z) else 0.0, 0.1 / n), 1 - 1e-12      # at the sample mean the capital is at most 1
    if low >= high or log_capital(high) < wanted:
        return float(wmax)
    return float(wmax * np.exp(brentq(lambda x: log_capital(np.exp(x)) - wanted, np.log(low), np.log(high), xtol=1e-5)))


def _defensive_values(b: float, n: int, a: float, rng) -> np.ndarray:
    """Non-zero weights of n draws from a N(0, 1) + (1 - a) N(b, 1) for the failure u > b: exact, without drawing the zeros."""
    p = norm.sf(b)
    k0, k1 = rng.multinomial(n, [a * p, (1 - a) * 0.5, 1 - a * p - (1 - a) * 0.5])[:2]
    u = np.r_[norm.isf(p * rng.random(k0)), b + np.abs(rng.standard_normal(k1))]
    return 1.0 / (a + (1 - a) * np.exp(b * u - 0.5 * b * b))


def _excess(np_: np.ndarray, a: float, method: str, spread: float, p: float) -> np.ndarray:
    """Theory: bound / truth with L = ln(2/delta). `spread` is the relative variance of one weighted sample.

    Bernstein: 7L / (3 a n p) + sqrt(2 L spread / n). Betting: with Z = a V (mean a p, variance s2) the best fraction is
    c = sqrt(2L / (n s2)), at most 1; if it is 1 the bound lies L/n + s2/2 above the mean of Z, else sqrt(2 L s2 / n)."""
    level, n = np.log(2 / (1 - CONF)), np_ / p
    if method == "Bernstein":
        return 1 + 7 * level / (3 * a * np_) + np.sqrt(2 * level * spread / n)
    s2 = (a * p) ** 2 * spread
    return 1 + np.where(2 * level >= n * s2, level / n + s2 / 2, np.sqrt(2 * level * s2 / n)) / (a * p)


def _crossing(x, bound, crude) -> float | None:
    """Smallest n p of the list at which the bound is below the crude one; None if it never is."""
    better = np.array(bound) < np.array(crude)
    return float(x[int(np.argmax(better))]) if better.any() else None


@route("small_probability.defensive_is_betting")
def defensive_is_betting(quick: bool) -> dict:
    """Defensive importance sampling with a tighter valid bound, and the budget from which it beats crude sampling."""
    reps, rng, x = 20 if quick else 200, np.random.default_rng(14), np.array([1, 3, 10, 30, 100, 300, 1000][:5 if quick else 7])
    shares, table, coverage, p = (0.1, 0.5, 0.9), {}, [], 1e-3
    for prob, points in ((p, x), (1e-4, x[2:3 if quick else 4])):
        b = float(norm.isf(prob))
        for np_ in points:
            n = int(round(np_ / prob))
            row = {"n": n, "crude": float(np.median(bounds.clopper_pearson_upper(rng.binomial(n, prob, 4000), n, CONF)) / prob)}
            for a in shares:
                v = [_defensive_values(b, n, a, rng) for _ in range(reps)]
                bet = np.array([betting_upper(w, n, 1 / a, CONF) for w in v]) / prob
                coverage.append(float(np.mean(bet >= 1)))
                row |= {f"betting a={a}": float(np.median(bet)), f"betting a={a} coverage": coverage[-1],
                        f"Bernstein a={a}": float(np.median([bounds.weighted_upper(np.r_[w, np.zeros(n - len(w))], 1 / a, CONF) for w in v]) / prob)}
            table[f"p={prob:g}, n p={np_}"] = row
    fine, b = np.geomspace(1, 3e4, 4000), float(norm.isf(p))
    crude = bounds.poisson_factor(fine, CONF) / fine
    theory, simulated = {}, {}
    for a in shares:
        m = 200_000 if quick else 2_000_000
        w = _defensive_values(b, m, a, rng)
        spread = float((w ** 2).sum() / m / p ** 2 - 1)
        for name in ("betting", "Bernstein"):
            theory[f"{name} a={a}"] = _crossing(fine, _excess(fine, a, name, spread, p), crude)
            simulated[f"{name} a={a}"] = _crossing(x, *([table[f"p={p:g}, n p={v}"][k] for v in x] for k in (f"{name} a={a}", "crude")))
    # a second region that the proposal does not know: failure also for u < -b
    b_main = b
    n, a, both, hidden = 20_000, 0.9, 2 * p, []
    for _ in range(200):
        k = rng.binomial(n, a * p)
        hidden.append(betting_upper(np.r_[_defensive_values(b, n, a, rng), np.full(k, 1 / a) * 0.999], n, 1 / a, CONF) >= both)
    # one scenario of RX-1: the margin of 20 % on the known harm of LS-01, R1.1
    plan = strategy.plan("R1.1", 2)["scenarios"]["LS-01"]
    q, top = _table("R1.1", False)["LS-01"]["q_serious"], plan["injury_sup"]["serious"]
    rel, level = q / top, 1.2
    need = {"crude": float(fine[np.argmax(crude <= level)] / rel)} | {f"betting a={v}": float(np.log(2 / (1 - CONF)) / (v * (level - 1)) / rel) for v in shares}
    have = plan["runs"] * rel
    rx1 = {"q_over_largest_harm": rel, "planned_runs": plan["runs"], "n_p_of_the_plan": have, "crude_bound_over_q_with_the_plan": float(bounds.poisson_factor(have,
        CONF) / have), "runs_for_a_margin_of_20_percent": need}
    second, lowest = float(np.mean(hidden)), min(coverage)
    crossings = ", ".join(f"{k} from {v:.0f}" if v else f"{k} not up to {x[-1]:,}" for k, v in simulated.items())
    return _row("One plain failure region with p = 1e-3 and 1e-4, importance sampling centred on its edge with a share a from use; bounds against crude sampling "
        "with the same number of runs n.",
                {"bound_over_truth": table, "crossover_n_p_theory": theory, "crossover_n_p_simulated": simulated, "coverage_with_an_unknown_second_region": second,
                    "LS-01 of R1.1": rx1},
                {"kind": "probability", "over_truth": {f"share from use {a}": float(np.median([_defensive_values(b_main, 10_000, a,
                    rng).sum() / 10_000 / p for _ in range(200)])) for a in shares}},
                f"The bound holds in at least {_pct(lowest)} of the repetitions. In theory it beats crude sampling from n p of about {theory['betting a=0.1']:.0f} "
                f"(a = 0.1), {theory['betting a=0.5']:.0f} (a = 0.5) and "
                f"{theory['betting a=0.9']:.0f} (a = 0.9); the empirical Bernstein bound only from {theory['Bernstein a=0.1']:,.0f}, "
                f"{theory['Bernstein a=0.5']:.0f} and {theory['Bernstein a=0.9']:.0f}. Simulated on a coarse grid: {crossings}.",
                f"Below the crossover it is worse than crude sampling: with n p = 3 and a = 0.1 the bound is {table['p=0.001, n p=3']['betting a=0.1']:.0f} times "
                f"the truth, against {table['p=0.001, n p=3']['crude']:.1f}. "
                "No method removes the term ln(2/0.05)/(a n): it is the price for regions that nobody has seen.",
                f"When the true value lies close below the limit, so that the margin matters: for a margin of 20 % in LS-01 of R1.1 {need['betting a=0.9']:.1e} "
                f"runs instead of {need['crude']:.1e}. If the truth is a third of the "
                f"limit or less, crude sampling is as good. For RX-1 it changes little: the plan has n p = {have:.0f} there and a crude bound of "
                f"{rx1['crude_bound_over_q_with_the_plan']:.2f} times the estimate.",
                bound=_bound(min(lowest, second), reps, ratio=table["p=0.001, n p=100"]["betting a=0.9"], by_problem={"one plain region": {"coverage": lowest,
                    "reps": reps}, "a second region of equal size that the proposal does not know": {"coverage": second, "reps": len(hidden)}}),
                runs=need["betting a=0.9"], effort="LS-01 of R1.1, margin of 20 %; the design density needs a pilot",
                sees={"D7": f"(shown) an unknown second region of equal size is covered in {_pct(second)} of the runs"}, silent={"D5": "exact for the model only",
                    "D11": "harm is taken from the model"},
                insight=f"Choose a large share from use: a = 0.9 lets the crossover fall from n p = {theory['betting a=0.1']:.0f} to "
                    f"{theory['betting a=0.9']:.0f}, because the guarantee costs 1/a while a tenth of the runs is enough "
                        "for the known region.", favours="The proposal sits exactly on the edge of the failure region, as after a perfect pilot.")


# ---- structure of the known risk (10, 11) -----------------------------------------------------------------------------------------

STRUCTURE = "Known serious risk of pedestrians (LS-01, LS-02, LS-07); conditions that nobody listed have their own step. The simulator is taken as right. "
PERFECT_TWIN = "The simulator is taken as right for known conditions and the scenarios of this world are exactly the listed ones. Both help every route of this step."
TERMS = ("detection", "view", "latency", "braking", "speed")


def _known(release: str) -> dict:
    """{pedestrian scenario: serious harm per hour without hidden conditions}."""
    return {ls: _table(release, False)[ls]["lam"] * _table(release, False)[ls]["q_serious"] for ls in PED}


def _sum_of_bounds(cells: list, release: str, runs: int, reps: int, rng) -> np.ndarray:
    """[reps] sum of rate bound x harm bound over cells (rate per hour, harm per encounter), each with its own drive count and `runs` encounters.

    Every cell has two bounds, all at an equal share of 5 %. The simulator is taken as right for known conditions, so only the structure is judged.
    Counts are taken as Poisson; clustering inside a drive widens them by less than 3 % here."""
    conf, top = bounds.bonferroni_conf(1 - CONF, 2 * len(cells)), max(kernels.injury_sup(T.block(release, ls))[0] for ls in PED)
    return sum(bounds.poisson_upper(rng.poisson(lam * HOURS, reps), HOURS, conf) * bounds.thinned_upper(rng.binomial(runs, min(q / top, 1.0), reps), runs, top, conf)
               for lam, q in cells)


def _claim(up: dict) -> tuple[dict, dict, dict]:
    """(coverage of the known risk, share accepted at 0.9 A, median bound / known risk) per release from {release: bounds}."""
    known = {r: sum(_known(r).values()) for r in up}
    return ({r: float(np.mean(v >= known[r])) for r, v in up.items()}, {r: float(np.mean(v <= 0.9 * _limit())) for r, v in up.items()},
            {r: float(np.median(v) / known[r]) for r, v in up.items()})


def _runs_for_pedestrians() -> int:
    return sum(strategy.plan("R1.1", 2)["scenarios"][ls]["runs"] for ls in PED)


@route("known_risk_structure.sum_over_ls")
def sum_over_ls(quick: bool) -> dict:
    """One bound per logical scenario, added up."""
    reps, rng, runs = 2000, np.random.default_rng(30), _runs_for_pedestrians()
    up = {r: _sum_of_bounds([(_table(r, False)[ls]["lam"], _table(r, False)[ls]["q_serious"]) for ls in PED], r, runs // 3, reps, rng) for r in RELEASES}
    cover, accept, ratio = _claim(up)
    # price of many scenarios: the same encounters and the same harm, cut into m equal scenarios
    price, harms = {}, 30.0
    pooled = np.array(bounds.poisson_factor(rng.poisson(harms, reps), CONF)) / harms
    for m in (1, 3, 10, 30, 100):
        cut = np.array(bounds.poisson_factor(rng.poisson(harms / m, (reps, m)), bounds.bonferroni_conf(1 - CONF, m))).sum(axis=1) / harms
        price[m] = {"bound_over_truth": float(np.median(cut)), "coverage": float(np.mean(cut >= 1))}
    # gap and overlap: 'restricted view' defined by the parked cars in the map; what stands behind a stopped vehicle has no scenario, or two
    gap = {}
    for r in ("R1.0", "R1.1"):
        s = _harm_sample(r, "LS-02", _sample_size(r, quick))
        h = np.where(s["hidden"], 0.0, s["h"])
        lost = float(h[s["F"][:, 4]].sum() / h.sum())
        p, known = T.block(r, "LS-02", False), sum(_known(r).values())
        lam, van = _table(r, False)["LS-02"]["lam"], float(p.p_off[4] * (1 - p.p_on[3]))
        short = [(_table(r, False)[ls]["lam"], _table(r, False)[ls]["q_serious"]) for ls in ("LS-01", "LS-07")]
        short.append((lam * (1 - van), _known(r)["LS-02"] * (1 - lost) / (lam * (1 - van))))
        gap[r] = {"share_of_LS-02_harm_without_scenario": lost, "share_of_known_risk_lost": lost * _known(r)["LS-02"] / known,
            "sum_if_counted_twice_over_known": 1 + lost * _known(r)["LS-02"] / known,
                  "coverage_with_the_gap": float(np.mean(_sum_of_bounds(short, r, runs // 3, reps, rng) >= known))}
    many = price[100]["bound_over_truth"] / float(np.median(pooled))
    return _row(STRUCTURE + "One bound for rate and one for harm per scenario, 5 % shared by all of them.",
                {"known_risk_in_A": {r: sum(_known(r).values()) / _limit() for r in RELEASES}, "share_accepted": accept, "coverage": cover,
                    "median_bound_over_known_risk": ratio,
                 "price_of_cutting_into_m_scenarios": price, "pooled_count": {"bound_over_truth": float(np.median(pooled)), "coverage": float(np.mean(pooled >= 1))},
                 "encounters_behind_a_stopped_vehicle_without_scenario": gap}, _release(accept, "known"),
                f"Accepts R1.1 in {_pct(accept['R1.1'])} of the repetitions, because it adds up listed scenarios only: the known risk of R1.1 is below the limit, "
                f"and its hidden part is in no scenario. Used alone, the sum would release R1.1, which is not acceptable. It accepts R1.0 in {_pct(accept['R1.0'])} "
                f"and R1.2 in {_pct(accept['R1.2'])}. The bound is {ratio['R1.1']:.2f} times the known risk of R1.1.",
                f"The sum trusts the list of scenarios. If 'hidden view' is defined by parked cars only, encounters behind a stopped bus or van belong to no "
                f"scenario: {_pct(gap['R1.1']['share_of_known_risk_lost'])} of the known "
                f"risk of R1.1 is lost, the bound then holds in {_pct(gap['R1.1']['coverage_with_the_gap'])} of the repetitions, and no term of the sum shows it. "
                f"Counted in two scenarios they raise the sum by the same amount.",
                "As the default. Few scenarios without gap and overlap, checked by an encounter rule, and every scenario with enough expected "
                "events for its own bound.",
                bound=_bound(min(cover.values()), reps, ratio=ratio["R1.1"]), runs=runs, hours=HOURS, effort="runs of the three pedestrian scenarios; the "
                    "drive serves all scenarios",
                silent={"D2": "(shown) an encounter in two scenarios counts twice", "D3": "(shown) an encounter without a scenario is not counted",
                    "D4": "wrong rates enter every product",
                        "D5": "the simulator is taken as right", "D11": "every harm bound carries the curve"},
                insight=f"A cut costs if every scenario gets its own bound and a share of the 5 %: with {harms:.0f} harms in all, ten equal scenarios give "
                    f"{price[10]['bound_over_truth']:.1f} times the truth and a hundred "
                        f"{price[100]['bound_over_truth']:.0f} times. One count over all of them, drawn as in use, stays at {np.median(pooled):.2f}, {many:.0f} "
                        f"times less than with a hundred.",
                favours=PERFECT_TWIN + " This is the way of RX-1 itself.")


@lru_cache
def _use_sample(release: str, ls: str, n: int) -> tuple:
    """(final variables, listed factors, recognised) of n random encounters of nature without hidden conditions."""
    p = T.block(release, ls, False)
    U, F, C = kernels.sample(p, n, 5000)
    return kernels.eval_u(p, U, F, C)["x"], F.astype(bool), C.astype(bool)


def _view(x: np.ndarray) -> np.ndarray:
    """K1: distance of RX-1 to the crossing at the moment at which nothing hides the pedestrian any more, m."""
    return x[:, 1] - x[:, 0] * np.maximum(0.0, x[:, 2] - x[:, 5] / x[:, 3])


def _needed(v, t: float, a) -> np.ndarray:
    """Distance to stop from v (m/s) with latency t (s) and deceleration a (m/s²)."""
    return v * t + v * v / (2 * a)


def _outside(release: str, n: int, speed: float, t: float, grip: float) -> dict:
    """{LS: ({component: share of encounters outside its limit}, mean serious harm of an impact at the speed limit)}.

    Limits: speed (or the cap where it is recognised), latency t, deceleration grip x planning value (5.0 dry, 3.5 wet). Detection and view must
    reach the distance that the worst allowed rest of the system needs. If all five hold, RX-1 stops in front of the crossing."""
    out = {}
    for ls in ("LS-01", "LS-02"):
        p, (x, F, C) = T.block(release, ls, False), _use_sample(release, ls, n)
        cap = np.where(F & C, p.cap_f, np.inf).min(axis=1)
        a = grip * np.where(F[:, 1], 3.5, 5.0)
        v = np.minimum(speed, cap)
        need = _needed(v, t, a)
        harm = injury_probability(p.injury, np.hypot(v, x[:, 3]), x[:, 8])[0]
        parts = (x[:, LINE] < need, _view(x) < need, x[:, 6] > t, x[:, 7] < a, x[:, 0] > v + 1e-9)
        out[ls] = {k: float(v_.mean()) for k, v_ in zip(TERMS, parts)}, float(np.mean(harm))
    return out


def _modular_sum(release: str, outside: dict, terms=TERMS) -> float:
    """Claimed risk per hour: every encounter with a component outside its limit counts as an impact at the speed limit; LS-07 is added as it is."""
    return sum(_table(release, False)[ls]["lam"] * h * sum(share[k] for k in terms) for ls, (share, h) in outside.items()) + _known(release)["LS-07"]


@route("known_risk_structure.modular")
def modular(quick: bool) -> dict:
    """Sufficient conditions per component: if detection, view, latency, braking and speed each keep their limit, RX-1 stops in time."""
    n, reps, rng = 40_000 if quick else 1_000_000, 2000, np.random.default_rng(31)
    grid = list(itertools.product((10.0, 11.5, 13.9), (0.5, 0.6, 0.7, 0.8), (0.9, 1.0, 1.1)))
    best = {r: min((_modular_sum(r, o), g, o) for g in grid for o in [_outside(r, n, *g)])[1:] for r in RELEASES}
    up, tests, conf = {}, 100_000, bounds.bonferroni_conf(1 - CONF, 2 * (len(TERMS) + 1))
    for r, (_, outside) in best.items():
        up[r] = _known(r)["LS-07"] + sum(bounds.poisson_upper(rng.poisson(_table(r, False)[ls]["lam"] * HOURS, reps), HOURS, conf) * h
                                         * sum(bounds.clopper_pearson_upper(rng.binomial(tests, v, reps), tests, conf) for v in share.values()) for ls, (share,
                                             h) in outside.items())
    cover, accept, ratio = _claim(up)
    # perception alone: the detection distance suffices for planning values (cl05: 0.5 s, 5.0 / 3.5 m/s²) at 50 km/h, and there is a contact all the same
    alone, perfect = {}, {}
    for r in ("R1.0", "R1.1"):
        kept = hidden_view = driven_on = total = broken = 0.0
        for ls in ("LS-01", "LS-02"):
            s, p = _harm_sample(r, ls, _sample_size(r, quick)), T.block(r, ls, False)
            x, h, wet = s["x"][~s["hidden"]], s["h"][~s["hidden"]], s["F"][~s["hidden"], 1]
            w = h / h.sum() * _known(r)[ls]
            need = _needed(13.9, 0.5, np.where(wet, 3.5, 5.0))
            fine = x[:, LINE] >= need
            late = _view(x) < need
            blind = x.copy()
            blind[:, LINE], blind[:, 6] = p.lo[LINE], p.hi[6]     # no reaction before the crossing: RX-1 drives on
            total, kept, hidden_view = total + w.sum(), kept + w[fine].sum(), hidden_view + w[fine & late].sum()
            driven_on += w[~kernels.eval_x(p, blind)["coll"].astype(bool)].sum()
            speed, t, grip = best[r][0]
            limit = _needed(speed, t, grip * np.where(wet, 3.5, 5.0))
            broken += np.sum((x[:, LINE] >= limit) & (_view(x) >= limit) & (x[:, 6] <= t) & (x[:, 7] >= grip * np.where(wet, 3.5, 5.0)) & (x[:, 0] <= speed))
        alone[r] = {"share_of_harm_with_sufficient_detection": kept / total, "of_which_the_view_was_blocked": hidden_view / kept,
            "share_of_harm_that_only_braking_creates": driven_on / total,
                    "contacts_with_all_five_conditions_kept": int(broken)}
        q = 0.0
        for i, ls in enumerate(("LS-01", "LS-02")):
            p = T.block(r, ls, False)
            p1, p2, mult = p.p1.copy(), p.p2.copy(), p.mult.copy()
            p1[LINE], p2[LINE], mult[:, LINE] = p.hi[LINE], 1e-6, 1.0
            q += _table(r, False)[ls]["lam"] * _harm(replace(p, p1=p1, p2=p2, mult=mult, line_table=None, beta=0.0), 400_000 if quick else 10_000_000,
                95 + i)["q_serious"]
        perfect[r] = {"claim_of_detection_alone_in_A": _known(r)["LS-07"] / _limit(), "true_known_risk_in_A": (q + _known(r)["LS-07"]) / _limit()}
    # ten frames before the last moment, 10 per second at 50 km/h: independent misses against nature, where one encounter is missed in all of them
    D, need = _use_sample("R1.0", "LS-01", n)[0][:, LINE], float(_needed(13.9, 0.5, 3.5))
    frames = np.array([np.mean(D < need + 1.39 * j) for j in range(10)])
    (speed, t, grip), outside = best["R1.1"]
    lam = {ls: _table("R1.1", False)[ls]["lam"] for ls in outside}
    harm = sum(lam[ls] * outside[ls][1] for ls in lam) / sum(lam.values())
    allowed = 0.9 * _limit() / (sum(lam.values()) * harm)          # share of encounters with a component outside its limit that would still pass
    now = sum(lam[ls] * sum(outside[ls][0].values()) for ls in lam) / sum(lam.values())
    hours = -np.log(1 - CONF) / allowed / sum(lam.values())
    a, b = alone["R1.0"], alone["R1.1"]
    numbers = {"best_limits_speed_latency_grip": {r: v[0] for r, v in best.items()}, "share_outside_its_limit": {r: {ls: v for ls, (v, _) in o.items()} for r, (_,
        o) in best.items()},
               "claimed_over_known_risk": ratio, "share_accepted": accept, "coverage": cover, "detection_alone": alone, "perfect_detection": perfect,
               "frames": {"miss_rate_per_frame": frames, "all_ten_missed_if_independent": float(np.prod(frames)), "all_ten_missed_in_nature": float(frames[0])},
               "share_outside_allowed_per_encounter": allowed, "share_outside_now": now, "hours_to_show_it": hours,
               "hours_to_show_direct_harm": _fixed_plan(0) / 0.9}
    return _row(STRUCTURE + f"Every component gets a limit so that together they stop RX-1 before the crossing; an encounter with any component outside its limit "
        f"counts as an impact at full speed. The limits are "
                f"the best of {len(grid)} combinations for this route. A false start (LS-07) has no such condition and is added as it is.", numbers,
                _release(accept, "known"),
                f"It accepts nothing, because it counts leaving the limit of a component as harm, although nearly all such encounters end without contact. In "
                f"R1.1 some component is outside its limit in up to {_pct(now)} of the encounters, and every one of them counts as an impact at full speed. That makes "
                f"the bound {_ratio(ratio['R1.1'])} times the known risk of R1.1. The bound holds; it is only far too large.",
                f"Harmless encounters are counted as harm. For R1.1 to pass, only {allowed:.1e} of the encounters might leave a limit, and up to {_pct(now)} do, "
                f"nearly all of them without contact. For the same reason even the safe R1.2 is accepted in {_pct(accept['R1.2'])} of the repetitions. A variant of the argument, "
                f"not the one scored here, claims safety from detection alone, and it errs the other way: its claim is too small. In R1.0 {_pct(a['share_of_harm_with_sufficient_detection'])} of the known harm happens although the "
                f"detection distance is sufficient, {_pct(a['of_which_the_view_was_blocked'])} of "
                f"that because the pedestrian comes into view too late. With a perfect detector the claim is "
                f"{perfect['R1.0']['claim_of_detection_alone_in_A']:.2f} A and the true known risk still {perfect['R1.0']['true_known_risk_in_A']:.1f} A. "
                f"Braking itself creates conflicts: {_pct(b['share_of_harm_that_only_braking_creates'])} of the known harm of R1.1 lies in encounters in which "
                f"RX-1 would have passed first if it had driven on (never braking would of course "
                "cause far more contacts elsewhere).",
                "To give a supplier or a component team a target that needs no scenario statistics; as the safety claim only where the rest has large reserves and "
                "nothing is hidden, such as a clear road at low speed.",
                bound=_bound(min(cover.values()), reps, ratio=ratio["R1.1"]), hours=hours,
                effort=f"labelled encounters without a component outside its limit; {_fixed_plan(0) / 0.9 / hours:.1f} times fewer hours than direct harm needs, "
                    f"but only {allowed:.1e} of the encounters may be outside, and "
                       f"{now:.2f} are", sees={"D5": "the detection distance is measured on the road, not simulated"},
                silent={"D3": "a behaviour that is no matter of detection, such as braking without a reason, has no condition", "D6": "a braking limit from a dry "
                    "track holds on paper only",
                        "D10": "(shown) frames taken as independent"},
                insight=f"A target per frame says little about an encounter if misses stay together. In this model the detection distance is drawn once per "
                    f"encounter, so {len(frames)} frames in a row are missed with probability "
                        f"{frames[0]:.3f}; if frames were independent it would be {np.prod(frames):.0e}. Reality lies between the two.", favours=PERFECT_TWIN)


@lru_cache
def _condition_cells(release: str, quick: bool) -> dict:
    """Known serious harm per hour and encounters per hour in the region of every triggering condition of the pedestrian scenarios.

    A region may overlap others. Also the parts in no region, in exactly one, and in two or more."""
    tcs = world.read_yaml(world.WORKPRODUCTS / "cl07_triggers.yaml")["triggering_conditions"]
    out = {"cells": {}, "alone": {}, "none": {}, "one": 0.0, "several": 0.0}
    for ls in PED:
        s = _harm_sample(release, ls, _sample_size(release, quick) if ls != "LS-07" else 500_000 if quick else 2_000_000)
        keep, (x, F, _) = ~s["hidden"], _use_sample(release, ls, 100_000 if quick else 1_000_000)
        lam, weight = _table(release, False)[ls]["lam"], s["h"][keep] / s["h"][keep].sum() * _known(release)[ls]
        names = [tc for tc, d in tcs.items() if d["ls"] == ls]
        harm = np.array([known.in_region(tcs[tc]["region"], s["x"][keep], s["F"][keep]) for tc in names])
        use = np.array([known.in_region(tcs[tc]["region"], x, F) for tc in names])
        for tc, h, u in zip(names, harm, use):
            out["cells"][tc] = (lam * u.mean(), weight[h].sum())
            only = (u & (use.sum(0) == 1), h & (harm.sum(0) == 1))
            out["alone"][tc] = (lam * only[0].mean(), weight[only[1]].sum())
        out["none"][ls] = (lam * (use.sum(0) == 0).mean(), weight[harm.sum(0) == 0].sum())
        out["one"] += weight[harm.sum(0) == 1].sum()
        out["several"] += weight[harm.sum(0) > 1].sum()
    return out


@lru_cache
def _tc_variants(quick: bool) -> dict:
    """Sums of bounds over triggering conditions: with a cell 'none of them', without it, and with every condition tested alone."""
    reps, rng, runs = 2000, np.random.default_rng(32), _runs_for_pedestrians()
    cells, table = {r: _condition_cells(r, quick) for r in RELEASES}, {}
    for name, (kind, rest) in {"conditions and 'none of them'": ("cells", True), "conditions only": ("cells", False), "each condition tested alone": ("alone",
        True)}.items():
        parts = {r: [(lam, h / lam) for lam, h in (*c[kind].values(), *(c["none"].values() if rest else ())) if lam > 0] for r, c in cells.items()}
        cover, accept, ratio = _claim({r: _sum_of_bounds(v, r, runs // len(v), reps, rng) for r, v in parts.items()})
        table[name] = {"cells": len(parts["R1.1"]), "sum_over_known_risk": {r: sum(lam * q for lam, q in v) / sum(_known(r).values()) for r, v in parts.items()},
            "coverage": cover,
                       "share_accepted": accept, "median_bound_over_known_risk": ratio, "reps": reps}
    return table


@route("known_risk_structure.tc_sum")
def tc_sum(quick: bool) -> dict:
    """One bound per triggering condition and one for 'none of them', added up."""
    reps, rng, runs, table, cells = 2000, np.random.default_rng(33), _runs_for_pedestrians(), _tc_variants(quick), {r: _condition_cells(r, quick) for r in RELEASES}
    full, alone, only = (table[k] for k in ("conditions and 'none of them'", "each condition tested alone", "conditions only"))
    total = {r: sum(_known(r).values()) for r in RELEASES}
    shares = {r: {"in_no_region": sum(h for _, h in c["none"].values()) / total[r], "in_one": c["one"] / total[r], "in_two_or_more": c["several"] / total[r]} for r,
        c in cells.items()}
    ls_bound = float(np.median(_sum_of_bounds([(_table("R1.1", False)[ls]["lam"], _table("R1.1", False)[ls]["q_serious"]) for ls in PED], "R1.1", runs // 3, reps,
        rng)) / total["R1.1"])
    hidden = 1 - _risk("R1.1", False) / _risk("R1.1")
    return _row(STRUCTURE + f"One bound for rate and one for harm per triggering condition, plus the encounters in none of them: {full['cells']} cells, the same "
        f"number of runs in total as the sum over scenarios.",
                {"variants": table, "known_harm_by_number_of_conditions": shares, "median_bound_over_known_risk_of_the_sum_over_scenarios": ls_bound},
                    _release(full["share_accepted"], "known"),
                f"The bound is wider than that of the sum over scenarios with the same runs ({full['median_bound_over_known_risk']['R1.1']:.2f} against "
                f"{ls_bound:.2f} times the known risk of R1.1), because harm that lies in two conditions is counted twice and more cells share the runs and the 5 %. "
                f"It accepts {_says(full['share_accepted'])} of the repetitions: R1.1 passes, because no cell holds a condition that nobody listed.",
                f"Conditions occur together: {_pct(shares['R1.0']['in_two_or_more'])} of the known harm of R1.0 lies in two or more regions and is counted that "
                f"often (sum {full['sum_over_known_risk']['R1.0']:.2f} times the truth). The misuse is to "
                f"test each condition alone: that harm is then not counted at all, {_pct(alone['sum_over_known_risk']['R1.0'])} is left in R1.0 and "
                f"{_pct(alone['sum_over_known_risk']['R1.1'])} in R1.1, and the bound for R1.0 holds in "
                f"{_pct(alone['coverage']['R1.0'])} of the repetitions. Harm without any listed condition is {_pct(shares['R1.1']['in_no_region'])} of the known "
                f"risk of R1.1; without a cell for it the sum is still "
                f"{only['sum_over_known_risk']['R1.1']:.2f} times the truth, because overlap hides the gap. Conditions that nobody listed cause {_pct(hidden)} of "
                f"the total risk of R1.1 and are in no cell.",
                "To see where a measure pays; for a verdict only with exclusive cells and a cell for 'none of them', which is again a sum over scenarios.",
                bound=_bound(min(full["coverage"].values()), reps, ratio=full["median_bound_over_known_risk"]["R1.1"]), runs=runs, hours=HOURS,
                    effort=f"the runs of the sum over scenarios, spread over {full['cells']} cells",
                sees={"D2": "overlapping cells show up as a sum above the total"},
                silent={"D3": "an encounter type without a condition falls into 'none of them' only if somebody opened that cell",
                    "D5": "all cells use the same simulator",
                        "D4": "a condition that is rare on the driven routes gets a small rate"},
                insight="Conditions explain harm, scenarios contain it. Only a set of cells that covers every encounter exactly once can be added up.",
                    favours=PERFECT_TWIN)


# ---- dependence (9, Annex C.5): speed and time gap of the follower in LS-05 ------------------------------------------------------

def _contact(kind: str, rho: float, nu: float, n: int) -> float:
    """P(contact) in LS-05 if speed (0) and time gap (1) are joined with `rho` by an independent, Gaussian or t copula; marginals unchanged.
    The same random numbers for every kind."""
    p, hits, part = T.block("R1.1", "LS-05"), 0, 500_000
    for seed in range(60, 60 + n // part):
        U, F, C = kernels.sample(p, part, seed)
        if kind != "independent":
            U[:, 1] = rho * U[:, 0] + np.sqrt(1 - rho * rho) * U[:, 1]
        if kind == "t":
            root = np.sqrt(np.random.default_rng(seed).chisquare(nu, part) / nu)[:, None]
            U[:, :2] = np.clip(norm.ppf(student.cdf(U[:, :2] / root, nu)), -9, 9)
        hits += int(kernels.eval_u(replace(p, chol=np.eye(NVAR)), U, F, C)["coll"].sum())
    return hits / (n // part * part)


@lru_cache
def _dependence(quick: bool) -> dict:
    """P(contact) under each copula: with the correlation of nature, and in a harder case."""
    n, nu = 500_000 if quick else 6_000_000, 3.0
    rho = float(T.block("R1.1", "LS-05").chol[1, 0])
    out = {"truth": _table("R1.1")["LS-05"]["q_coll"], "rho_of_nature": rho, "runs": n, "nu": nu}
    for case, r in (("nature", rho), ("harder case, rho = -0.6", -0.6)):
        out[case] = {k: _contact(k, r, nu, n) for k in ("independent", "gaussian", "t")}
        out[case]["events_that_separate_t_from_Gaussian"] = _events_to_separate(r, nu)
    out["HB_2_events"] = {"pilot of 5,000 h": 5000 * _table("R1.1")["LS-05"]["lam"], "confirmatory drive": HOURS * _table("R1.1")["LS-05"]["lam"]}
    return out


def _events_to_separate(rho: float, nu: float, n: int = 200_000) -> float:
    """Events needed so that a likelihood-ratio test (5 % error, 90 % power) tells a t copula from a Gaussian copula with the same rho."""
    rng = np.random.default_rng(61)
    z = rng.standard_normal((n, 2)) @ np.array([[1.0, rho], [0.0, np.sqrt(1 - rho * rho)]])
    t = z / np.sqrt(rng.chisquare(nu, n) / nu)[:, None]
    g = np.clip(norm.ppf(student.cdf(t, nu)), -9, 9)
    det = 1 - rho * rho
    form = lambda a: (a[:, 0] ** 2 - 2 * rho * a[:, 0] * a[:, 1] + a[:, 1] ** 2) / det
    ln_t = np.log(nu / (2 * np.pi * nu * np.sqrt(det))) - (nu + 2) / 2 * np.log1p(form(t) / nu) - student.logpdf(t, nu).sum(1)
    ln_g = -np.log(2 * np.pi * np.sqrt(det)) - form(g) / 2 - norm.logpdf(g).sum(1)
    d = ln_t - ln_g
    return float(((norm.ppf(0.95) + norm.ppf(0.9)) * d.std() / d.mean()) ** 2)


SAME_WAY = "Nature joins its variables with a Gaussian copula too, as the twin of RX-1 does. That is a choice of this world."


@route("dependence.independent")
def independent(quick: bool) -> dict:
    """Every variable from its own distribution."""
    d, n = _dependence(quick), 1_000_000 if quick else 40_000_000
    flat = _harm(replace(T.block("R1.0", "LS-01", False), beta=0.0), n, 62)
    ratio = flat["q_coll"] / _table("R1.0", False)["LS-01"]["q_coll"]
    error = ratio / np.sqrt(max(flat["q_coll"] * n, 1.0))
    a, b = d["nature"], d["harder case, rho = -0.6"]
    here = a["independent"] / d["truth"]
    return _row("P(contact) in LS-05 with independent speed and time gap; and in LS-01 with a detection distance that does not depend on speed.",
                d | {"LS-01_collisions_without_dependence_over_truth": ratio, "LS-01_standard_error": float(error)}, {"kind": "estimate",
                    "over_truth": {"LS-05": here, "LS-01": ratio}},
                f"In LS-05 it gives {here:.2f} times the true contact probability, because without the correlation of {d['rho_of_nature']:.1f} slow and close "
                f"followers, the dangerous ones, become more frequent. In LS-01 it gives {ratio:.2f} ± {error:.2f}, because the detection distance then no longer "
                f"falls with speed.",
                f"With a correlation of -0.6 the independent model gives {b['independent'] / b['gaussian']:.2f} times the value of the Gaussian model. Fast and "
                f"close followers sound worst, but contact is more likely for slow "
                "and close ones, because the same time gap is a shorter distance.",
                "For variables that cannot influence each other, and as a sensitivity beside a fitted dependence.", runs=d["runs"], effort="one scenario",
                silent={"D4": "a route mix that joins speed and gap differently"},
                insight="Leaving out a dependence has a direction, and it must be worked out for every scenario: here it raises the contact probability in LS-05"
                        + (" and lowers it in LS-01." if ratio + 2 * error < 1 else "; in LS-01 the effect is within the error of the simulation."))


@route("dependence.gaussian_copula")
def gaussian_copula(quick: bool) -> dict:
    """Correlated normal scores, as in the twin."""
    d = _dependence(quick)
    a, b = d["nature"], d["harder case, rho = -0.6"]
    here = a["gaussian"] / d["truth"]
    family, rank = (abs(np.log(b["gaussian"] / b["t"])), abs(np.log(b["independent"] / b["gaussian"])))
    return _row("P(contact) in LS-05 with a Gaussian copula of the true correlation.", d, {"kind": "estimate", "over_truth": {"LS-05": here}},
                f"{here:.2f} of the truth, because nature joins these variables this way.",
                f"If extremes came together as in a t copula with {d['nu']:g} degrees of freedom, the Gaussian model would give {a['gaussian'] / a['t']:.2f} "
                f"(correlation of nature) or {b['gaussian'] / b['t']:.2f} "
                "(correlation -0.6) of the true value.", "As the default, with the correlation from ranks of the drive and a t copula as sensitivity.",
                runs=d["runs"], effort="one scenario",
                silent={"D4": "as independent"},
                    insight=f"In this scenario {'the correlation matters more than the copula family' if rank > family else 'the copula family matters more than the correlation'}.",
                favours=SAME_WAY)


@route("dependence.tail_copula")
def tail_copula(quick: bool) -> dict:
    """A t copula, extremes come together."""
    d = _dependence(quick)
    a, n = d["nature"], d["HB_2_events"]
    need, here = a["events_that_separate_t_from_Gaussian"], a["t"] / d["truth"]
    return _row(f"P(contact) in LS-05 with a t copula ({d['nu']:g} degrees of freedom) of the same correlation.", d, {"kind": "estimate",
        "over_truth": {"LS-05": here}},
                f"Gives {here:.2f} times the true contact probability; nature has no dependence in the tail here.",
                f"The data decide late: {need:.0f} events separate the two families, the pilot has {n['pilot of 5,000 h']:.0f} HB-2 events and the drive "
                f"{n['confirmatory drive']:,.0f}. Before the drive the tail parameter is an "
                "opinion.", "As a sensitivity whenever two variables are dangerous together at their extremes; as the model only with enough joint data.",
                runs=d["runs"], effort="one scenario",
                silent={"D4": "as independent"}, insight="How variables depend in the tail can be known only as well as rare events are counted.")


# ---- budget split (6.5, 9) -------------------------------------------------------------------------------------------------------

@lru_cache
def _budget(rule: str, quick: bool, event_rate: float = HUMAN_EVENT_RATE) -> dict:
    """Budgets of all scenarios under one rule, and the harm per episode that they allow relative to the average of the group (serious).

    event_rate: how often people show the hazardous behaviours of the event scenarios, relative to RX-1."""
    defs, table = world.load_ls(), {r: _table(r) for r in RELEASES}
    out = {}
    for ac, c in T.criteria().items():
        if c["tier"] != "serious":
            continue
        members = _members(ac)
        e = {ls: defs[ls]["e_k"]["value"] for ls in members}
        share = {"equal protection": e,
            "proportional to human": {ls: _human(quick)[ls]["serious"] * (1.0 if defs[ls]["mode"] == "encounter" else event_rate / HUMAN_EVENT_RATE) for ls in members}, "equal split": dict.fromkeys(members,
            1.0)}[rule]
        for ls in members:
            part = share[ls] / sum(share.values())
            b = 0.8 * c["limit"] * part
            out[ls] = {"ac": ac, "share_of_budget": part, "harm_per_episode_over_average": part / (e[ls] / sum(e.values())),
                       "risk_over_limit_3b": {r: table[r][ls]["lam"] * table[r][ls]["q_serious"] / (3 * b) for r in RELEASES},
                       "runs_without_harm": -np.log(1 - CONF) * defs[ls]["lam_plan"]["value"] * kernels.injury_sup(T.block("R1.1", ls))[0] / b}
    return out


def _flagged(d: dict) -> dict:
    """{release: scenarios whose true risk exceeds three budgets}."""
    return {r: [ls for ls, v in d.items() if v["risk_over_limit_3b"][r] > 1] for r in RELEASES}


def _budget_row(rule: str, failure, use: str, insight: str, silent: dict, favours=None, because=""):
    """A route function for one rule. failure: function of (scenarios, flagged, scenarios where 3b exceeds the criterion, quick) -> text."""
    def score(quick: bool) -> dict:
        d = _budget(rule, quick)
        worst = max(d, key=lambda ls: d[ls]["harm_per_episode_over_average"])
        top, flagged = d[worst]["harm_per_episode_over_average"], _flagged(d)
        big = [ls for ls, v in d.items() if v["share_of_budget"] * 2.4 > 0.9]
        numbers = {"scenarios": d, "largest_allowed_concentration": {"scenario": worst, "times_average": top}, "flagged_by_condition_2": flagged,
            "scenarios_where_3b_exceeds_the_usable_criterion": big}
        return _row("Budgets of all ten scenarios (serious harm). Measured is the harm per episode that a system may do if it uses every budget completely, "
            "relative to the average of its group. Under equal protection this "
                    "is 1 by definition.", numbers, {"kind": "split", "largest_departure": top},
                    f"A system that uses its budgets fully leaves {worst} with {top:.1f} times the average harm per episode of its group{because}. The rule 'no scenario "
                    f"above 3 budgets', applied to the true risk, flags "
                    + ", ".join(f"{r}: {' '.join(v) or 'nothing'}" for r, v in flagged.items()) + ".",
                    failure(d, flagged, big, quick), use, runs=sum(v["runs_without_harm"] for v in d.values()), effort="runs without a harm that would show every "
                        "budget", silent=silent, insight=insight, favours=favours)
    return score


LISTS = {"D2": "an episode counted in two scenarios gets two budgets", "D3": "a missing scenario has no budget"}
ROUTES["budget_split.equal_protection"] = _budget_row(
    "equal protection", lambda d, flagged, big, quick: f"Three budgets are no limit for a scenario with a large share: for {_and(big)} they exceed 0.9 of "
    f"the whole criterion, so only the sum protects there.",
    "As the default if the aim is that everybody in one group gets the same protection per episode.", "Equal protection is a statement about people; the other two "
    "rules are statements about drivers or about the list.",
    LISTS | {"D4": "wrong exposure of the situations shifts the budgets"}, "RX-1 uses this rule, and the yardstick of this step is the rule itself.")


def _human_split(d: dict, flagged: dict, big: list, quick: bool) -> str:
    """What the split by human harm does, and how much of it hangs on the invented rate of human errors."""
    equal, other = _budget("equal protection", quick)["LS-02"]["share_of_budget"], _flagged(_budget("proportional to human", quick, 1.0))["R1.2"]
    return (f"Where people drive badly the budget grows: LS-02 (hidden pedestrians) gets {_pct(d['LS-02']['share_of_budget'])} of the pedestrian budget instead of "
        f"{_pct(equal)}, and LS-04 may carry "
            f"{d['LS-04']['harm_per_episode_over_average']:.1f} times the average harm per episode. Errors that only machines make get little: with our invented "
            f"rate of {HUMAN_EVENT_RATE:g} for human braking, steering and starting errors relative to "
            f"RX-1 the safe R1.2 is flagged in {len(flagged['R1.2'])} scenarios; if people made them as often as RX-1, in {len(other)}.")


ROUTES["budget_split.proportional_human"] = _budget_row(
    "proportional to human", _human_split, "If the aim is that no scenario becomes more dangerous than with a human driver; as an upper limit "
    "beside equal protection.",
    "It keeps human weak points and leaves little room for errors that only machines make. How little depends on the human data.",
    LISTS | {"D4": "human and system exposure can differ"}, because=", because the human driver does the most harm per episode there, compared with the "
    "group, and the rule gives budget in proportion to it")
ROUTES["budget_split.equal_split"] = _budget_row(
    "equal split", lambda d, flagged, big, quick: f"A rare situation gets the same budget as a frequent one: LS-10 may carry "
    f"{d['LS-10']['harm_per_episode_over_average']:.1f} times the average harm per episode, LS-05 only "
    f"{d['LS-05']['harm_per_episode_over_average']:.1f} times. Cutting one scenario into two doubles its budget.",
    "For a first rough plan, before exposures are known.",
    "The list of scenarios, not the exposure of people, decides who is protected.", LISTS)


# ---- unknown conditions (11) -----------------------------------------------------------------------------------------------------

@lru_cache
def _drive(quick: bool) -> dict:
    """One confirmatory drive of R1.1 with the surprise test of the process (seed 801, not an official run)."""
    hours = 100_000.0 if quick else HOURS
    plan = strategy.plan("R1.1", 2, seed=801, hours=hours)
    s = unknown.surprise(nature.drive("R1.1", hours, 801), plan)
    expected = {}
    for (key, ls), v in _hidden("R1.1", quick).items():
        expected[key, ls] = v["rate"] * hours
    found = {(f["key"], f["ls"]): f["count"] for f in s["findings"]}
    return {"hours": hours, "surprise": s, "expected": expected, "found": found, "power": sum(found.values()) / sum(expected.values()),
            "reviews": sum(v["reviewed"] for v in s["scenarios"].values())}


def _hidden_risk(ac: str) -> float:
    return _risk("R1.1", True, ac) - _risk("R1.1", False, ac)


@route("unknowns.surprise_rate")
def surprise_rate(quick: bool) -> dict:
    """The process route: deviations from the twin, reviewed, bounded."""
    d, reps, rng = _drive(quick), 20_000, np.random.default_rng(15)
    s, hours, review = d["surprise"], HOURS, world.read_yaml(world.WORKPRODUCTS / "cl09_strategy.yaml")["surprise_test"]["review_power"]["value"]
    rate = sum(v["rate"] for v in _hidden("R1.1", quick).values())
    terms = {t: s["terms"][f"pedestrian, {t}"] for t in TIERS}
    counts, cover, accept, ratio = rng.poisson(rate * review * hours, reps), {}, {}, {}
    for t in TIERS:
        up = np.array(unseen.unlisted_risk_upper(counts, hours, terms[t]["harm_cap"], terms[t]["power_lower"], CONF))
        cover[t], ratio[t] = float(np.mean(up >= _hidden_risk(f"AC-ped-{t}"))), float(np.median(up) / _hidden_risk(f"AC-ped-{t}"))
        accept[t] = float(np.mean(up <= 0.1 * _limit(f"AC-ped-{t}")))
    low = min(v["power_lower"] for v in terms.values())
    blind = {t: -np.log(1 - CONF) / (low * hours) * terms[t]["harm_cap"] / _limit(f"AC-ped-{t}") for t in TIERS}
    unreviewed = {t: float(unseen.unlisted_risk_upper(0, hours, terms[t]["harm_cap"], 1.0, CONF)) / _limit(f"AC-ped-{t}") for t in TIERS}
    met, kinds = len({k for k, _ in d["found"]}), len({k for k, _ in d["expected"]})
    numbers = {"drive_hours": d["hours"], "expected_encounters": d["expected"], "found": d["found"], "found_over_expected_in_this_drive": d["power"],
        "review_power": review, "power_from_seeds": low,
               "reviews": d["reviews"], "true_hidden_risk_in_A": {t: _hidden_risk(f"AC-ped-{t}") / _limit(f"AC-ped-{t}") for t in TIERS}, "coverage": cover,
               "median_bound_over_truth": ratio,
               "share_within_the_reserve": accept, "largest_risk_missed_with_5_percent_in_A": blind, "bound_in_A_if_nobody_reviews": unreviewed}
    return _row(f"Drive of R1.1 with the hidden conditions of nature, surprise test and review of the process ({d['hours']:,.0f} h simulated, counts repeated "
        f"{reps:,} times for {hours:,.0f} h).", numbers,
                _finds(("hidden conditions met in the drive", met, kinds), ("encounters found, of those expected", sum(d["found"].values()),
                    round(sum(d["expected"].values())))),
                f"Finds {sum(d['found'].values()):,} encounters with a hidden condition where {sum(d['expected'].values()):,.0f} are expected, from {met} of "
                f"{kinds} conditions; the reserve is exceeded in "
                f"{_pct(1 - max(accept.values()))} of the repetitions, so R1.1 is not released. The bound lies {ratio['serious']:.1f} times "
                f"above the true hidden risk.",
                f"It cannot see what leaves no residual. The rarest condition ({min(d['expected'].values()):.2g} encounters expected) is not met. The misuse is to "
                f"report surprises without reviewing them: the count is then zero and the "
                f"term is {unreviewed['fatal']:.2f} A instead of a stop.",
                "In every confirmatory drive and in the field: the only route run here that can find a condition nobody listed.",
                bound=_bound(cover["serious"], reps, ratio=ratio["serious"]), hours=hours, effort=f"{d['reviews']:,} reviews in {d['hours']:,.0f} h by people who "
                    f"do not know the simulation",
                silent={"D12": "(shown) unread surprises count as none", "D4": "conditions of roads that were not driven", "D10": "several finds of one encounter "
                    "would raise the bound, not lower it"},
                insight=f"What such a drive can miss is limited: with probability above 5 % only conditions that carry less than {blind['serious']:.3f} A serious "
                    f"and {blind['fatal']:.3f} A fatal harm, as long as the cap on harm holds.",
                favours="This is the way of RX-1, and two of the three conditions were placed where the test claims to see: frequent enough for the drive, with 15 "
                    "to 30 % of the detection distance left. The metrics M5b and M8 "
                        "report what happens outside.")


@lru_cache
def _types() -> tuple[np.ndarray, np.ndarray]:
    """(probability, contains a hidden condition) of every combination of factors that a pedestrian encounter of R1.1 can have."""
    P, H = [], []
    lam = {ls: _table("R1.1")[ls]["lam"] for ls in ("LS-01", "LS-02")}
    for ls, v in lam.items():
        p = T.block("R1.1", ls)
        prob, F, _ = T.strata(p)
        code = F.astype(int) @ (1 << np.arange(NFAC))
        for c in np.unique(code):
            P.append(prob[code == c].sum() * v / sum(lam.values()))
            H.append(any(c >> i & 1 for i in p.hidden))
    return np.array(P) / sum(P), np.array(H)


@route("unknowns.good_turing")
def good_turing(quick: bool) -> dict:
    """Missing mass of encounter types with two bounds: for any sampling, and a tighter one for a Poisson number of encounters."""
    P, hidden = _types()
    reps, rng, lam, cap = 200 if quick else 2000, np.random.default_rng(16), _table("R1.1")["LS-01"]["lam"] + _table("R1.1")["LS-02"]["lam"], 1e-2
    n = lam * HOURS

    def in_a(mass: float) -> float:
        """Risk of that share of the encounters with the cap on serious harm per unlisted encounter, in units of A."""
        return mass * lam * cap / _limit()

    counts = rng.poisson(n * P, (reps, len(P)))
    mass, f1 = (P * (counts == 0)).sum(1), (counts == 1).sum(1)
    wide = np.asarray(unseen.missing_mass_upper(f1, n, CONF))
    tight = np.asarray(missing_mass_upper_poisson(counts, n, CONF))
    cover = {"any sampling": float(np.mean(wide >= mass)), "Poisson number of encounters": float(np.mean(tight >= mass))}
    size = next(m for m in np.geomspace(1e5, 1e9, 200) if in_a(np.median(missing_mass_upper_poisson(rng.poisson(m * P, (200, len(P))), m, CONF))) <= 0.1)
    # frames instead of encounters: 20 encounters, 100 frames each
    small, frames = 20, 100
    c = rng.multinomial(small, P, 4000)
    m = (P * (c == 0)).sum(1)
    honest = float(np.mean(np.asarray(unseen.missing_mass_upper((c == 1).sum(1), small, CONF)) >= m))
    wrong = float(np.mean(unseen.missing_mass_upper(0, small * frames, CONF) >= m))
    seen_unlisted, true = float((P * hidden).sum()), float(np.median(mass))
    numbers = {"types": len(P), "encounters": n, "missing_mass_truth_median": true, "good_turing_estimate_median": float(np.median(f1 / n)),
        "bound_median": {"any sampling": float(np.median(wide)), "Poisson number of encounters": float(np.median(tight))},
               "risk_term_in_A": {"any sampling": in_a(np.median(wide)), "Poisson number of encounters": in_a(np.median(tight))}, "coverage": cover,
               "encounters_for_a_reserve_of_0.1_A": float(size),
               "coverage_20_encounters": honest, "coverage_if_100_frames_each_are_counted": wrong, "mass_of_encounters_with_a_hidden_condition": seen_unlisted}
    return _row(f"Types = combinations of listed and hidden factors in LS-01 and LS-02 of R1.1, perfect labels, {HOURS:,.0f} h. How large is the share of "
        f"encounters of a type not yet seen?", numbers,
                {"kind": "estimate", "over_truth": {"bound for a Poisson number of encounters": float(np.median(tight)) / true,
                    "bound for any sampling": float(np.median(wide)) / true}},
                f"True share {true:.1e}. The bound that holds for any sampling gives {np.median(wide):.1e}, the one for a drive of fixed length "
                f"{np.median(tight):.1e}; both hold in at least {_pct(min(cover.values()))}. With the cap on harm the "
                f"first makes {in_a(np.median(wide)):.0f} A, the second {in_a(np.median(tight)):.2f} A; for the reserve of 0.1 A the second needs {size:.1e} "
                f"encounters, this drive has {n:.1e}.",
                f"It forgets what was seen but is not under control: encounters with a hidden condition have mass {seen_unlisted:.1e}, and after the first "
                f"sighting they no longer count as missing. The misuse is to count frames as draws: with {small} "
                f"encounters of {frames} frames the bound covers the missing mass in {_pct(wrong)} of the cases, with encounters in {_pct(honest)}.",
                "To decide when a catalogue of scene types can stop growing, with the bound that fits the sampling; for risk only together with a term for "
                "conditions that were seen and are not treated.",
                bound=_bound(min(cover.values()), reps, ratio=float(np.median(tight) / true), by_problem={k: {"coverage": v, "reps": reps} for k,
                    v in cover.items()}), hours=HOURS, effort="labels for every encounter",
                silent={"D10": "(shown) frames counted as draws", "D4": "a fixed distribution of use is assumed", "D12": "unlabelled types do not exist for it"},
                insight=f"The inequality matters as much as the method: knowing that the number of encounters is random makes the bound "
                    f"{np.median(wide) / np.median(tight):.0f} times smaller here.")


@route("unknowns.chao1")
def chao1(quick: bool) -> dict:
    """Number of unlisted conditions from those seen once and twice."""
    reps, rng, review = 20_000, np.random.default_rng(17), world.read_yaml(world.WORKPRODUCTS / "cl09_strategy.yaml")["surprise_test"]["review_power"]["value"]
    rates: dict = {}
    for (key, _), v in _hidden("R1.1", quick).items():
        rates[key] = rates.get(key, 0.0) + v["rate"]
    out, true = {}, len(rates)
    for hours in (1000.0, 5000.0, 50_000.0, HOURS):
        c = rng.poisson(np.array(list(rates.values())) * review * hours, (reps, true))
        est = np.array([unseen.chao1(int(a), int(b), int(d)) for a, b, d in zip((c > 0).sum(1), (c == 1).sum(1), (c == 2).sum(1))])
        out[f"{hours:,.0f} h"] = {"seen_mean": float((c > 0).sum(1).mean()), "seen_once_mean": float((c == 1).sum(1).mean()), "estimate_mean": float(est.mean()),
            "share_below_the_truth": float(np.mean(est < true))}
    last, pilot = out[f"{HOURS:,.0f} h"], out["5,000 h"]
    return _row(f"Hidden conditions as species, every encounter with one reviewed with power {review:g}. Chao1 is a lower estimate of their number and promises no "
        f"bound.", {"true_number": true, "by_hours": out},
                {"kind": "estimate", "over_truth": {"after 5,000 h": pilot["estimate_mean"] / true, f"after {HOURS:,.0f} h": last["estimate_mean"] / true}},
                f"True number {true}. Mean estimate {pilot['estimate_mean']:.2f} after 5,000 h and {last['estimate_mean']:.2f} after {HOURS:,.0f} h, below the "
                f"truth as a lower estimate should be.",
                f"The misuse is to read it as 'complete': after {HOURS:,.0f} h {last['seen_mean']:.2f} conditions are known on average and almost none was seen "
                f"exactly once ({last['seen_once_mean']:.3f}), so the formula adds nothing, while the rarest one is "
                "still out there.",
                "As a warning sign when the estimate lies clearly above the number found; never to declare a list complete.", hours=HOURS,
                effort="as the surprise test",
                silent={"D12": "unreviewed conditions are not counted", "D10": "repeated frames remove the singletons it lives on",
                    "D4": "conditions of other roads"},
                insight="'Every condition was seen often' is no sign of completeness: the missing one is rarer than the hours, not than the others.")


@route("unknowns.capture_recapture")
def capture_recapture(quick: bool) -> dict:
    """HAZOP and STPA as two catches; and two simulated teams with and without a shared checklist."""
    wp = world.read_yaml(world.WORKPRODUCTS / "cl06_hazards.yaml")["comparison"]
    by = [t["found_by"] for t in wp["findings"]]
    m = by.count("both")
    n1, n2 = m + by.count("only HAZOP"), m + by.count("only STPA")
    est, missed = float(unseen.lincoln_petersen(n1, n2, m)), len(wp["outside_the_list"])
    reps, rng, items, chance, gap = 20_000, np.random.default_rng(18), 40, 0.6, 0.25
    out = {}
    for name, blind in (("independent teams", 0.0), ("teams with the same checklist", gap)):
        hard = rng.random((reps, items)) < blind
        a, b = (rng.random((reps, items)) < np.where(hard, 0.05, chance) for _ in range(2))
        e = (a.sum(1) + 1) * (b.sum(1) + 1) / ((a & b).sum(1) + 1) - 1
        out[name] = {"true_number": items, "estimate_mean": float(e.mean()), "standard_error": float(e.std() / np.sqrt(reps)),
            "share_below_the_truth": float(np.mean(e < items)), "found_by_either": float((a | b).sum(1).mean())}
    free, shared = out["independent teams"], out["teams with the same checklist"]
    return _row(f"Hazard topics found by HAZOP and STPA in cl06_hazards; and {items} simulated items, each found with probability {chance:g} by each of two teams. "
        f"It is a point estimate and promises no bound.",
                {"hazop": n1, "stpa": n2, "both": m, "found_by_either": len(by), "estimated_total": est, "topics_known_to_be_missed_by_both": missed,
                    "simulation": out},
                {"kind": "estimate", "over_truth": {"topics of HAZOP and STPA, as far as known": est / (len(by) + missed),
                    "independent teams": free["estimate_mean"] / items, "teams with the same checklist": shared["estimate_mean"] / items}},
                f"The two analyses give {est:.1f} topics, that is {est - len(by):.1f} missed by both; the audit knows {missed} that both missed. For independent teams the mean "
                f"estimate is {free['estimate_mean']:.0f} of {items}.",
                f"If both teams use a checklist that lacks {_pct(gap)} of the items, the mean estimate is {shared['estimate_mean']:.0f} of {items}: what both "
                f"cannot see, the method does not count.",
                "To compare two teams that really work apart. Our two analyses had one author, so the estimate for them is on the low side.",
                effort="two complete analyses",
                silent={"D3": "a gap that both teams share", "D1": "it counts hazards, not criteria"}, insight="The method measures how different two teams are, "
                    "not how much both have missed.")


# ---- simulator credibility (Annex C.1) -------------------------------------------------------------------------------------------

@route("simulator_credibility.naive")
def naive(quick: bool) -> dict:
    """The twin before any data, taken as reality."""
    twin_risk = {r: _twin_risk(r, quick) for r in ("R1.0", "R1.1")}
    known_, total = ({r: _risk(r, h) for r in twin_risk} for h in (False, True))
    ls01 = _table("R1.1", False)["LS-01"]["q_serious"] / _twin_table("R1.1", quick)["LS-01"]
    limit = 0.9 * _limit()
    changed = [r for r in twin_risk if (twin_risk[r] <= limit) != (known_[r] <= limit)]
    own, true = twin.params("R1.1", "LS-01"), T.block("R1.1", "LS-01", False)
    far, grip = own.p1[LINE] / true.p1[LINE] - 1, own.mult[1, 7] / true.mult[1, 7] - 1
    return _row("Serious pedestrian risk of the twin with the numbers before any data, against the known and the total risk.",
        {"twin_risk_in_A": {r: v / _limit() for r, v in twin_risk.items()},
                "known_risk_in_A": {r: v / _limit() for r, v in known_.items()}, "total_risk_in_A": {r: v / _limit() for r, v in total.items()},
                "known_truth_over_twin_LS-01_R1.1": ls01,
                "releases_for_which_the_bias_changes_the_verdict_on_the_known_risk": changed},
                {"kind": "estimate", "over_truth": {**{f"{r}, known risk": twin_risk[r] / known_[r] for r in twin_risk},
                    "R1.1, with hidden conditions": twin_risk["R1.1"] / total["R1.1"]}},
                f"The twin gives {twin_risk['R1.0'] / known_['R1.0']:.2f} (R1.0) and {twin_risk['R1.1'] / known_['R1.1']:.2f} (R1.1) of the known risk. Its "
                f"verdict on the known risk is "
                + ("right for both" if not changed else f"wrong for {', '.join(changed)}") + f" here. R1.1 is unacceptable because of conditions that nobody "
                    f"listed; with them the twin has {twin_risk['R1.1'] / total['R1.1']:.2f} of the risk, and no "
                "correction of parameters would change that.",
                f"A detection distance that is {100 * far:.0f} % too long, {100 * grip:.0f} % too much grip on wet markings and a thinner tail are each harmless "
                f"in a plot. In LS-01 of R1.1 together they hide a factor of {ls01:.1f}.",
                "To compare two designs in one scenario; for a verdict only after a comparison with paired runs.", runs=strategy.plan("R1.1", 2)["random"]["runs"],
                effort="simulation only",
                silent={"D5": f"(shown) {100 * far:.0f} % too much, with friction and tail, hides a factor of {known_['R1.0'] / twin_risk['R1.0']:.1f} to "
                    f"{known_['R1.1'] / twin_risk['R1.1']:.1f}; here it changes "
                              + ("no verdict on the known risk" if not changed else "a verdict"), "D6": "(shown) the friction on wet markings",
                                  "D3": "a missing encounter type is missing in the twin too", "D11": "the twin carries the curves"},
                insight=f"The error is not the same everywhere: a factor of {known_['R1.1'] / twin_risk['R1.1']:.1f} over all pedestrian scenarios, {ls01:.1f} in "
                    f"LS-01, where the remaining risk sits in the tail.")


def _box(n: int) -> dict:
    """A wet, dark crossing (LS-01) with speed and detection two standard deviations off: box of start distance and arrival time."""
    p, case = T.block("R1.0", "LS-01", False), np.array([11.4, 0, 0, 1.35, 2.6, 18.0, 0.45, 4.55, 45.0, 17.5])
    s0, t = np.linspace(35.0, 80.0, n), np.linspace(0.5, 12.0, n)
    X = np.tile(case, (n * n, 1))
    X[:, 1], X[:, 2] = (v.ravel() for v in np.meshgrid(s0, t, indexing="ij"))
    c = kernels.eval_x(p, X)["coll"].astype(bool).reshape(n, n)
    return {"corners_with_contact": int(c[0, 0]) + int(c[0, -1]) + int(c[-1, 0]) + int(c[-1, -1]), "centre_with_contact": bool(c[n // 2, n // 2]),
        "share_of_the_box_with_contact": float(c.mean())}


@route("simulator_credibility.corner")
def corner(quick: bool) -> dict:
    """All uncertain parameters of the simulator at their bad end at the same time."""
    risk, sizes = {}, (0.05, 0.10)
    for size in sizes:
        total = _table("R1.1")["LS-07"]["lam"] * _table("R1.1")["LS-07"]["q_serious"]
        for ls in ("LS-01", "LS-02"):
            t = twin.params("R1.1", ls)
            p1 = t.p1.copy()
            p1[LINE], p1[7], p1[6] = p1[LINE] * (1 - size), p1[7] * (1 - size), p1[6] * (1 + size)
            total += _table("R1.1")[ls]["lam"] * _q_serious(replace(t, p1=p1), quick)
        risk[f"{100 * size:.0f} % corner"] = total / _risk("R1.1", False)
    # the same idea carried over to scenario variables: corners of a box, and the median arrival time with the detector of nature
    box, n, p = _box(201), 1_000_000 if quick else 8_000_000, T.block("R1.0", "LS-01", False)
    medians, q = (0.3, 0.6, 1.0, 1.8, 3.0, 5.0, 8.0, 12.0), {}
    for m in medians:
        p1 = p.p1.copy()
        p1[2] = m
        q[m] = _harm(replace(p, p1=p1), n, 70)["q_coll"]
    inner, outer = max(q.values()), max(q[medians[0]], q[medians[-1]])
    enough = [k for k, v in risk.items() if v >= 1]
    return _row("The twin of R1.1 with detection distance, braking and latency 5 or 10 % worse at once, against the known risk of R1.1. A corner makes "
        "no confidence statement.",
                {"corner_of_the_twin_over_known_risk_R1.1": risk, "scenario_box": box, "contact_by_median_arrival_time": q,
                    "interior_maximum_over_worst_end": inner / outer},
                {"kind": "estimate", "over_truth": risk},
                "The corner gives " + " and ".join(f"{v:.2f} ({k})" for k,
                v in risk.items()) + " of the known risk. " + (f"Above the truth: {' and '.join(enough)}." if enough else "Both lie below the truth.")
                + " Whether a corner is far enough depends on the range that somebody chose.",
                f"The idea does not carry over to the variables of a scenario. In a box of start distance (35 to 80 m) and arrival time (0.5 to 12 s) "
                f"{box['corners_with_contact']} of 4 corners "
                f"{'and the centre end' if box['centre_with_contact'] else 'end'} in contact, and {_pct(box['share_of_the_box_with_contact'])} of the inside does: "
                f"harm sits on the ridge where both arrive together. For the median arrival time the "
                f"inside is {inner / outer:.1f} times worse than the worse end.",
                "For uncertain parameters of a simulator with a known direction (friction, latency, detection distance), with ranges from data. For scenario "
                "variables sample the inside and the ridge.",
                runs=2 * 10_000, effort="one simulation per corner", silent={"D5": "covered only if the range is wider than the error", "D6": "as D5"},
                insight="A corner is on the safe side only if the risk is monotone in every parameter and the range contains the truth; 'who "
                    "arrives first' is not monotone.")


@route("simulator_credibility.bootstrap")
def bootstrap(quick: bool) -> dict:
    """Parametric bootstrap of a tail probability, with the right and with the wrong family."""
    n, z, reps, draws, nu = 100_000, -4.5, 300 if quick else 2000, 400, 8
    truth = {"normal": float(norm.cdf(z)), "Student-t, 8 degrees of freedom": float(student.cdf(z * np.sqrt(nu / (nu - 2)), nu))}
    out = {}
    for k, (name, q) in enumerate(truth.items()):
        rng = np.random.default_rng(80 + k)
        # sampling distribution of mean and spread for n residuals; the spread of a t sample has excess kurtosis 6 / (nu - 4)
        kurt = 0.0 if name == "normal" else 6.0 / (nu - 4)
        mean, sd = rng.standard_normal(reps) / np.sqrt(n), 1 + rng.standard_normal(reps) * np.sqrt((2 + kurt) / (4 * n))
        up = []
        for m, s_ in zip(mean, sd):
            star_m = m + s_ * rng.standard_normal(draws) / np.sqrt(n)
            star_s = s_ * np.sqrt(rng.chisquare(n - 1, draws) / (n - 1))
            hat = norm.logcdf((z - m) / s_)
            up.append(np.exp(hat) * cred.bootstrap_inflation(norm.logcdf((z - star_m) / star_s), CONF, hat))
        out[name] = {"true_q": q, "coverage": float(np.mean(np.array(up) >= q)), "median_bound_over_truth": float(np.median(up) / q)}
    right, wrong = out["normal"], out["Student-t, 8 degrees of freedom"]
    return _row(f"P(residual of ln D below {z:g} standard deviations) from {n:,} residuals of a normal tail, normal family refitted on {draws} resamples.", out,
                {"kind": "estimate", "over_truth": {"95 % bound, family right": right["median_bound_over_truth"]}},
                f"With the right family the 95 % bound covers the truth in {_pct(right['coverage'])} of {reps:,} repetitions and lies "
                f"{right['median_bound_over_truth']:.2f} times above it.",
                f"With the tail of nature (Student-t, {nu} degrees of freedom) and the same normal fit it covers in {_pct(wrong['coverage'])}: the bound is "
                f"{wrong['median_bound_over_truth']:.3f} of the truth, and more data make it more certain, not "
                "better.", "For the spread of parameters inside a family; always with a second and third family beside it, as in the frozen plan.",
                bound=_bound(right["coverage"], reps, ratio=right["median_bound_over_truth"]), effort=f"{n:,} logged residuals",
                silent={"D5": "resampling the twin's own output repeats its bias", "D6": "the ignored result is not in the sample",
                    "D10": "frames make the interval narrower"},
                insight="Resampling answers 'how uncertain are the numbers', never 'is the form right'.")


@route("simulator_credibility.control_variate")
def control_variate(quick: bool) -> dict:
    """120 paired runs correct 20,000 twin runs: mean margin, and a rare yes/no outcome."""
    size, reps = 40_000, 300 if quick else 2000
    release, ls = "R1.1", "LS-01"
    base = credibility.cases(strategy.plan(release, 2))
    pick = np.resize(np.flatnonzero(np.asarray(base["ls"]) == ls), size)
    cases = {k: np.asarray(v)[pick] for k, v in base.items() if k in ("ls", "case", "factors")}
    rng = np.random.default_rng(90)
    cases["case"] = cases["case"] * np.where(np.isfinite(cases["case"]), np.exp(0.05 * rng.standard_normal(cases["case"].shape)),
        1.0)     # 48 staged cases spread by 5 %
    real = nature.proving_ground(release, cases, 91).g_real
    p = twin.params(release, ls)
    F = cases["factors"].astype(bool)
    sim = kernels.eval_x(p, world.final_x(p, cases["case"], F, F & (p.p_cap > 0)))["g"]
    truth, width, cover, plain, means = float(real.mean()), [], [], [], []
    for _ in range(reps):
        a, b = rng.choice(size, 120, replace=False), rng.choice(size, 20_000, replace=True)
        mean, (lo, hi) = cred.control_variate(real[a], sim[a], sim[b], CONF)
        means.append(mean)
        cover.append(lo <= truth)
        width.append(hi - lo)
        plain.append(2 * student.ppf(CONF, 119) * real[a].std(ddof=1) / np.sqrt(120))
    q, refused = _table(release, False)[ls]["q_coll"], 0
    for h in np.random.default_rng(92).random((300, 120)) < q:
        try:
            cred.control_variate(h.astype(float), np.zeros(120), np.zeros(20_000), CONF)
        except ValueError:
            refused += 1
    numbers = {"mean_margin_truth_m": truth, "mean_margin_twin_m": float(sim.mean()), "coverage_of_the_lower_bound": float(np.mean(cover)),
        "interval_width_m": float(np.median(width)), "interval_width_real_runs_alone_m": float(np.median(plain)),
               "correlation": float(np.corrcoef(real, sim)[0, 1]), "contact_probability": q, "share_refused_for_contact_yes_no": refused / 300,
               "chance_of_no_contact_in_120_pairs": (1 - q) ** 120, "bound_from_120_pairs_without_contact": float(bounds.clopper_pearson_upper(0, 120, CONF))}
    gain, link = (np.median(plain) / np.median(width)) ** 2, numbers["correlation"]
    middle = float(np.median(means)) / truth
    return _row(f"Mean margin of staged runs of R1.1 in LS-01 (nature against twin), 120 pairs and 20,000 extra twin runs, {reps:,} repetitions; and the same for "
        f"'contact yes or no' in random encounters.", numbers,
                {"kind": "estimate", "over_truth": {"twin corrected by 120 pairs": middle, "twin alone": float(sim.mean()) / truth}},
                f"The corrected mean margin is {middle:.3f} of the truth in the median, the twin alone {sim.mean() / truth:.2f}. Its lower bound holds in "
                f"{_pct(float(np.mean(cover)))} of the repetitions. The interval is as narrow as with {gain:.0f} times as "
                f"many real runs alone.",
                f"For the rare outcome it says nothing: contact has probability {q:.1e}, 120 pairs show none with probability {(1 - q) ** 120:.4f}, the method "
                f"refuses such data ({_pct(refused / 300)} of 300 trials) and an exact bound from the pairs is "
                f"{bounds.clopper_pearson_upper(0, 120, CONF):.3f}.",
                "For continuous quantities (margin, deceleration, latency) with paired cases; the rare outcome then needs a model on top.",
                bound=_bound(np.mean(cover), reps), runs=20_000, effort="120 paired runs on the proving ground", sees={"D5": "(shown) the offset of the margin is "
                    "measured", "D6": "the result is used by construction"},
                silent={"D4": "pairs from staged cases say nothing about use"}, insight="It moves information from many cheap runs to few expensive ones, but only "
                    "about the middle of the distribution.",
                favours=f"The gain rests on a correlation of {link:.3f} between nature and twin. Both are invented and share their equations; with real vehicles "
                    f"it will be lower, and the gain smaller.")


# ---- coverage (10, 11) -----------------------------------------------------------------------------------------------------------

ATTRIBUTES = {"light": ("day", "night"), "road": ("dry", "wet"), "person": ("adult", "child"), "clothing": ("normal", "low contrast"), "group": ("one", "several"),
              "occlusion": ("none", "parked cars", "van"), "speed": (-1.645, 0.0, 1.645), "arrival": (-1.0, 0.0, 1.0)}


def covering_array(levels: list[int], t: int, seed: int) -> np.ndarray:
    """Rows of level indices that contain every combination of any t attributes: greedy, best of 40 random candidates per row."""
    rng, sets = np.random.default_rng(seed), list(itertools.combinations(range(len(levels)), t))
    open_ = {(s, v) for s in sets for v in itertools.product(*(range(levels[i]) for i in s))}
    rows = []
    while open_:
        first_set, first_value = min(open_)
        cand = np.column_stack([rng.integers(0, m, 40) for m in levels])
        cand[:, first_set] = first_value
        gain = [sum((s, tuple(c[list(s)])) in open_ for s in sets) for c in cand]
        row = cand[int(np.argmax(gain))]
        rows.append(row)
        open_ -= {(s, tuple(row[list(s)])) for s in sets}
    return np.array(rows)


def _tuples(rows: np.ndarray, levels: list[int], t: int) -> float:
    """Share of all combinations of any t attributes that occur in the rows."""
    sets = list(itertools.combinations(range(len(levels)), t))
    return len({(s, tuple(r[list(s)])) for r in rows for s in sets}) / sum(int(np.prod([levels[i] for i in s])) for s in sets)


def _run_array(rows: np.ndarray, release: str, repeats: int, hidden: int | None = None, seed: int = 0) -> np.ndarray:
    """Contacts per test of a covering array in nature without hidden conditions, or with the hidden factor `hidden` always on.

    repeats = 1: one run with all other variables at their medians; else random remaining variables."""
    names, out = list(ATTRIBUTES), []
    for k, r in enumerate(rows):
        a = dict(zip(names, r))
        ls = "LS-01" if a["occlusion"] == 0 else "LS-02"
        p = T.block(release, ls, hidden is not None)
        F = np.zeros((repeats, NFAC), bool)
        F[:, 0], F[:, 1], F[:, 2] = a["light"], a["road"], a["person"]
        if ls == "LS-01":
            F[:, 3], F[:, 4] = a["clothing"], a["group"]
        else:
            F[:, 3], F[:, 4] = a["occlusion"] == 1, a["occlusion"] == 2
        if hidden is not None:
            F[:, hidden] = True
        U = np.zeros((1, NVAR)) if repeats == 1 else np.random.default_rng([seed, k]).standard_normal((repeats, NVAR))
        U[:, 0], U[:, 2] = ATTRIBUTES["speed"][a["speed"]], ATTRIBUTES["arrival"][a["arrival"]]
        out.append(kernels.eval_u(p, U, F, F & (p.p_cap > 0))["coll"].sum())
    return np.array(out)


@route("coverage.t_wise")
def t_wise(quick: bool) -> dict:
    """Every pair and every triple of ODD attribute values at least once."""
    levels, out = [len(v) for v in ATTRIBUTES.values()], {}
    index = T.block("R1.0", "LS-01").hidden[0]
    for t in (2, 3):
        rows = covering_array(levels, t, seed=t)
        critical = any(r[0] == 1 and r[1] == 1 and r[3] == 1 and r[5] == 0 for r in rows)          # night, wet, low contrast in clear view: the largest known contribution in LS-01
        out[f"{t}-wise"] = {"tests": len(rows), "coverage": _tuples(rows, levels, t), "share_of_triples": _tuples(rows, levels, 3),
            "contains_night_wet_low_contrast": critical,
                            **{f"{r}, one run each: tests with contact": int((_run_array(rows, r, 1) > 0).sum()) for r in ("R1.0", "R1.1")},
                            **{f"{r}, 1,000 runs each: tests with contact": int((_run_array(rows, r, 1000, seed=t) > 0).sum()) for r in ("R1.0", "R1.1")},
                            "R1.0 if the hidden condition were an attribute: tests with contact": int((_run_array(rows, "R1.0", 1, hidden=index) > 0).sum())}
    rate = sum(v["rate"] for v in _hidden("R1.1", quick).values()) / sum(_table("R1.1")[ls]["lam"] for ls in ("LS-01", "LS-02"))
    a, b = out["2-wise"], out["3-wise"]
    met = 1 - (1 - rate) ** b["tests"]
    kinds, named = len({k for k, _ in _hidden("R1.1", True)}), _named(" ".join([*ATTRIBUTES, *(str(v) for w in ATTRIBUTES.values() for v in w)]))
    one, many = "R1.0, one run each: tests with contact", "R1.0, 1,000 runs each: tests with contact"
    known_ = "R1.0 if the hidden condition were an attribute: tests with contact"
    return _row("Eight ODD attributes of a zebra crossing (light, road, person, clothing, group, occlusion, speed, arrival), greedy covering arrays, runs in "
        "nature without hidden conditions.",
                {"arrays": out, "chance_that_the_3_wise_suite_on_a_real_road_meets_a_hidden_condition": met, "hidden_conditions_among_the_attributes": named},
                _finds(("triple tests show contacts with R1.0", b[many], b["tests"]), ("pair tests", a[many],
                    a["tests"]), ("hidden conditions among the attributes", named, kinds)),
                f"{a['tests']} tests cover {_pct(a['coverage'])} of the pairs and {b['tests']} tests {_pct(b['coverage'])} of the triples. With 1,000 runs per "
                f"test {b[many]} of the {b['tests']} triple tests end in a contact with R1.0 and "
                f"{b['R1.1, 1,000 runs each: tests with contact']} with R1.1; the pairs show {a[many]} and {a['R1.1, 1,000 runs each: tests with contact']}.",
                f"The suite finds too little if every test runs once, with all other values at their medians: {a[one]} contacts of R1.0 in the {a['tests']} pair tests "
                f"and {b[one]} in the {b['tests']} triple tests, although R1.0 breaks the criterion {_risk('R1.0') / _limit():.0f} times. The misuse is to read 'all "
                f"pairs passed' as a release. Coverage is complete all the same, because a missing attribute is not in the denominator: {named} of {kinds} hidden "
                f"conditions are attributes. A what-if, not a result of this suite: if somebody had known one hidden condition and had switched it on in every test, "
                f"{a[known_]} of the {a['tests']} pair tests and {b[known_]} of the {b['tests']} triple tests would have ended in a contact.", "To choose the smallest set of combinations for regression and track tests, with many runs per test; not as a measure "
                "of risk or completeness.",
                runs=1000 * (a["tests"] + b["tests"]), effort="1,000 runs per test",
                silent={"D3": "a missing attribute or encounter type is not in the denominator", "D5": "the suite passes more easily", "D4": "no frequencies in it"},
                insight=f"Complete coverage of the attributes says nothing about attributes that are missing: driven once on a real road the {b['tests']} tests "
                    f"would meet a hidden condition with probability {met:.3f}.")


def _cell(ls: str, F: np.ndarray, U: np.ndarray) -> np.ndarray:
    """Index of the cell of ATTRIBUTES for every encounter; speed and arrival by the nearest of their three levels. Clothing and group exist in clear view only."""
    clear, zero = ls == "LS-01", np.zeros(len(F), int)
    speed, arrival = (np.abs(U[:, [i]] - np.array(ATTRIBUTES[a])).argmin(axis=1) for i, a in ((0, "speed"), (2, "arrival")))
    return np.ravel_multi_index((F[:, 0], F[:, 1], F[:, 2], F[:, 3] if clear else zero, F[:, 4] if clear else zero, zero if clear else np.where(F[:, 3], 1, 2),
                                 speed, arrival), [len(v) for v in ATTRIBUTES.values()])


@lru_cache
def _cells(release: str, quick: bool) -> dict:
    """Per cell: encounters per hour, and serious harm per hour without and with a hidden condition, from random encounters of nature."""
    size, n = int(np.prod([len(v) for v in ATTRIBUTES.values()])), 2_000_000 if quick else 20_000_000
    out = {k: np.zeros(size) for k in ("rate", "known", "hidden")}
    for ls in ("LS-01", "LS-02"):
        p, w = T.block(release, ls), _table(release)[ls]["lam"] / n
        for k in range(n // 1_000_000):
            U, F, C = kernels.sample(p, 1_000_000, 4000 + k)
            cell, o, unlisted = _cell(ls, F, U), kernels.eval_u(p, U, F, C), F[:, list(p.hidden)].any(axis=1)
            harm = np.where(o["coll"].astype(bool), o["p_serious"], 0.0)
            out["rate"] += w * np.bincount(cell, minlength=size)
            for name, part in (("known", ~unlisted), ("hidden", unlisted)):
                out[name] += w * np.bincount(cell, harm * part, size)
    return out


@route("coverage.data_coverage")
def data_coverage(quick: bool) -> dict:
    """Does a set of cells hold the driving? Asked for the cells recorded in the first hours, and for the cells of the 3-wise suite."""
    c, pilot, levels = _cells("R1.0", quick), 5000.0, [len(v) for v in ATTRIBUTES.values()]
    occur, unlisted = int((c["rate"] > 0).sum()), sum(v["rate"] for v in _hidden("R1.0", quick).values())

    def inside(held: np.ndarray) -> dict:
        """held: probability that the set holds each cell."""
        return {"share_of_the_cells": held.sum() / occur, "share_of_the_driving": c["rate"] @ held / c["rate"].sum(),
                "share_of_the_known_harm": c["known"] @ held / c["known"].sum(), "share_of_the_hidden_harm": c["hidden"] @ held / c["hidden"].sum()}

    recorded = {f"{h:,.0f} h": inside(-np.expm1(-c["rate"] * h)) | {"encounters_with_a_hidden_condition": unlisted * h} for h in (500.0, pilot, 50_000.0, HOURS)}
    tests = covering_array(levels, 3, seed=3)
    tests[tests[:, 5] > 0, 3:5] = 0                               # no clothing and group behind an occluder
    suite = np.zeros(len(c["rate"]))
    suite[np.ravel_multi_index(tests.T, levels)] = 1
    often = np.zeros(len(suite))
    often[np.argsort(-c["rate"])[:int(suite.sum())]] = 1
    sets = {"3-wise suite": inside(suite), "as many cells, the most frequent ones": inside(often)}
    kinds, named = len({k for k, _ in _hidden("R1.0", quick)}), _named(" ".join([*ATTRIBUTES, *(str(v) for w in ATTRIBUTES.values() for v in w)]))
    first, triple, common = recorded[f"{pilot:,.0f} h"], sets["3-wise suite"], sets["as many cells, the most frequent ones"]
    return _row(f"The cells are the combinations of the attributes of the t-wise route, {occur} in these two scenarios. Question: how much of the driving, and of "
                f"the harm of R1.0, lies in cells that a set holds? Asked for the cells recorded at least once in the first {pilot:,.0f} h, and for the cells of the "
                f"3-wise suite.",
                {"recorded_cells": recorded, "sets_of_tests": sets, "cells": occur, "cells_of_the_suite": int(suite.sum()), "hidden_conditions_among_the_labels": named},
                _finds((f"of the driving lies in a cell recorded in the first {pilot:,.0f} h", first["share_of_the_driving"]),
                       ("of the known harm of R1.0 lies in such a cell", first["share_of_the_known_harm"]),
                       (f"of the driving lies in one of the {int(suite.sum())} cells of the 3-wise suite", triple["share_of_the_driving"]),
                       ("hidden conditions are a label of the cells", named, kinds)),
                f"The first {pilot:,.0f} h hold {_pct(first['share_of_the_cells'])} of the cells, {_pct(first['share_of_the_driving'])} of the driving and "
                f"{_pct(first['share_of_the_known_harm'])} of the known harm. The 3-wise suite covers every triple, but its cells hold only "
                f"{_pct(triple['share_of_the_driving'])} of the driving and {_pct(triple['share_of_the_known_harm'])} of the known harm.",
                f"A hidden condition has no label and does not lower the coverage: {_pct(first['share_of_the_hidden_harm'])} of the harm with a hidden condition lies in cells that count as "
                f"covered. The {pilot:,.0f} h even contain {first['encounters_with_a_hidden_condition']:.1f} encounters with such a condition on average, filed "
                f"under their cell without a remark. The misuse is to choose tests by frequency: the {int(suite.sum())} most frequent cells hold "
                f"{_pct(common['share_of_the_driving'])} of the driving and {_pct(common['share_of_the_known_harm'])} of the known harm.",
                "To see whether a scenario catalogue fits the roads that are driven, and which cells to record next; beside a review of what the labels do not say.",
                hours=pilot, effort="labels for every encounter",
                sees={"D3": "a recorded encounter that fits no cell lowers the coverage (not shown here)"},
                silent={"D4": "easy roads are covered easily", "D12": "a condition that nobody reports has no label"},
                insight=f"The same suite covers {_pct(_tuples(covering_array(levels, 3, seed=3), levels, 3))} of the triples and {_pct(triple['share_of_the_driving'])} of the "
                        f"driving. A coverage says nothing without its denominator, and no denominator holds what has no label.",
                favours="The labels are perfect, and the recording comes from the same use as the later driving.")


# ---- evidence after a change (8, 13) ---------------------------------------------------------------------------------------------

BELIEF = (0.9, 0.1)              # theta = P(rate <= eps), eps in units of A: as in the route conservative Bayesian


MODES = (3.0, 1.2)               # rate of a new failure mode in units of A, for the routes of this step


def _side_effects(old: str, new: str) -> dict:
    """Scenarios whose true risk changed between two releases, and what two ways of tracing the change point to."""
    scenarios = list(world.load_ls())
    risk = {r: {ls: _table(r)[ls]["lam"] * _table(r)[ls]["q_serious"] for ls in scenarios} for r in (old, new)}
    factor = {ls: risk[new][ls] / risk[old][ls] for ls in scenarios}
    moved = [ls for ls, v in factor.items() if abs(v - 1) > 0.02]
    traced = [ls for ls in scenarios if world.speed_policy(old, ls) != world.speed_policy(new, ls)]
    listed = [m for m in world.read_yaml(world.WORKPRODUCTS / "cl08_measures.yaml")["measures"].values() if m["release"] == new]
    own = sorted({ls for m in listed for ls in re.findall(r"LS-\d\d", json.dumps([m["acts_on"], m["side_effects"]]))})
    side = [ls for ls in moved if ls not in traced]
    return {"traced_by_changed_parameters": traced, "traced_by_the_work_products": own, "risk_changed_by_more_than_2_percent": moved, "side_effects": side,
        "missed": side, "factor": factor,
            "side_effects_in_the_work_products": [ls for ls in side if ls in own], "added_risk_in_A": sum(risk[new][ls] - risk[old][ls] for ls in side) / _limit()}


@route("update_carry_over.full_reset")
def full_reset(quick: bool) -> dict:
    """Every change starts the count at zero."""
    plan, years, d = strategy.plan("R1.1", 2), HOURS / FLEET_HOURS, _side_effects("R1.0", "R1.1")
    caught = {m: 1 - float(np.exp(-m * _limit() * _fixed_plan(0))) for m in MODES}
    again = [ls for ls in d["side_effects"] if ls in plan["scenarios"]]
    return _row("Three releases, each with its own drive and simulation. What does repeating everything catch?", {"road_hours_for_three_releases": 3 * HOURS,
        "runs_per_release": plan["random"]["runs"],
                "years_per_drive_with_100_vehicles": years, "share_of_new_failure_modes_caught_by_a_zero_failure_test": caught,
                "side_effects_measured_again": again},
                _watch((f"of the new failure modes at {MODES[0]:g} A caught", caught[MODES[0]]), (f"of those at {MODES[1]:g} A", caught[MODES[1]]),
                    ("side effects measured again", len(again), len(d["side_effects"]))),
                f"No evidence of another release enters, so the error rate stays what the plan says. A plain zero-failure test after the change catches a new "
                f"failure mode of {MODES[0]:g} A in {_pct(caught[MODES[0]])} and one of {MODES[1]:g} A in "
                f"{_pct(caught[MODES[1]])} of the cases.",
                f"The drive for one release takes {years:.0f} years with 100 vehicles. A programme that changes its software more often than that never finishes "
                f"its evidence, and safe improvements wait as long as dangerous ones.",
                "After a change that touches perception or planning in the scenarios that carry the risk, and always for the surprise test.",
                bound=_bound(1 - float(np.exp(-_limit() * _fixed_plan(0))), 1, how="exact"),
                runs=plan["random"]["runs"], hours=HOURS, effort="per change", sees={"D9": "evidence of the previous release is not allowed"},
                    silent={"D4": "as in every drive"},
                insight=f"The price is {HOURS:,.0f} h per change ({HOURS * SCALE:.0e} h at real scale); that is why the other two routes exist.",
                    favours="This is the way of RX-1. In a mock the hours cost nothing.")


@route("update_carry_over.not_worse")
def not_worse(quick: bool) -> dict:
    """Old failure-free hours count as far as the new release is believed to be no worse."""
    a, (theta, eps), phi = _limit(), BELIEF, 0.99
    old = bayes.cbi_zero_failure_requirement(a, CONF, theta, eps * a)
    need = {f: bayes.update_carry_over(f, old, a, CONF, theta, eps * a) for f in (0.90, 0.95, 0.99, 0.999)}
    n, saved = need[phi], {k: 1 - max(v, 0) / old for k, v in need.items()}
    m = phi + theta - 1                                           # worst prior: see the derivation in rx1.stats.bayes.update_carry_over
    good, bad = m * np.exp(-(old + n) * eps * a), (1 - theta) * np.exp(-(old + n) * a) + (1 - phi) * np.exp(-n * a)
    posterior, plain = float(good / (good + bad)), _fixed_plan(0)
    caught = {v: {"with carry-over": 1 - float(np.exp(-v * a * n)), "after a full reset (same belief)": 1 - float(np.exp(-v * a * old)),
        "after a zero-failure test": 1 - float(np.exp(-v * a * plain))} for v in MODES}
    change = {pair: {ac: _risk(pair[1], False, ac) / _risk(pair[0], False, ac) - 1 for ac in T.criteria()} for pair in (("R1.0", "R1.1"), ("R1.1", "R1.2"))}
    up = {k: [v for v in c.values() if v > 1e-3] for k, c in change.items()}[("R1.0", "R1.1")]
    top = caught[MODES[0]]
    return _row("Old release: failure-free for as long as conservative Bayesian inference asks. How many failure-free hours does the new one need, "
        "given P(new <= old) >= phi?",
                {"old_hours": old, "new_hours_by_phi": need, "saved_by_phi": saved, "worst_case_posterior": posterior,
                    "share_of_new_failure_modes_caught_if_the_belief_is_false": caught,
                 "change_of_known_risk_by_criterion": {" -> ".join(k): v for k, v in change.items()}},
                _watch((f"of the hours saved with phi = {phi:g}", saved[phi]), (f"of the new failure modes at {MODES[0]:g} A caught if the belief is false",
                    top["with carry-over"]),
                       (f"of those at {MODES[1]:g} A", caught[MODES[1]]["with carry-over"])),
                f"With phi = {phi:g} the new release needs {n:,.0f} h instead of {old:,.0f} h; with phi = 0.9 {need[0.90]:,.0f} h, more than without old evidence. "
                f"The rule keeps its posterior of {posterior:.2f} for the worst prior that fits the "
                "beliefs.",
                f"If the change brings a new failure mode of {MODES[0]:g} A and the belief was wrong, it is caught in {_pct(top['with carry-over'])} of the cases, "
                f"against {_pct(top['after a full reset (same belief)'])} after a full reset with the same belief "
                f"about each release and {_pct(top['after a zero-failure test'])} after a plain zero-failure test. In RX-1 'not worse' is false for {len(up)} of "
                f"{len(T.criteria())} criteria from R1.0 to R1.1, by {100 * min(up):.1f} to {100 * max(up):.1f} %: "
                "the caps help pedestrians and cost followers a little.",
                "For small changes with an argument for phi per criterion, made before the data, by somebody who did not make the change. The sources treat a "
                "change of use, not of software.",
                bound=_bound(posterior, 1, how="exact"), hours=max(n, 0.0), effort="plus the argument for phi", sees={"D9": "old evidence is named and discounted"},
                    silent={"D4": "a changed ODD breaks the assumption of the same use"},
                insight=f"The confidence in 'not worse' does the work: from phi = 0.95 to 0.999 the new hours fall from {need[0.95]:,.0f} to "
                    f"{max(need[0.999], 0):,.0f}.")


@route("update_carry_over.impact_analysis")
def impact_analysis(quick: bool) -> dict:
    """Repeat the evidence only where the change can act: traced from changed parameters, and as the work products trace it."""
    runs = {ls: v["runs"] for ls, v in strategy.plan("R1.1", 2)["scenarios"].items()}
    out = {f"{o} -> {n}": _side_effects(o, n) for o, n in (("R1.0", "R1.1"), ("R1.1", "R1.2"))}
    a = out["R1.0 -> R1.1"]
    kept = {k: 1 - sum(runs[ls] for ls in a[k]) / sum(runs.values()) for k in ("traced_by_changed_parameters", "traced_by_the_work_products")}
    more = _table("R1.1")["LS-05"]["lam"] / _table("R1.0")["LS-05"]["lam"] - 1
    found = {"changed parameters": len([ls for ls in a["side_effects"] if ls in a["traced_by_changed_parameters"]]),
        "work products": len(a["side_effects_in_the_work_products"])}
    total = len(a["side_effects"])
    return _row("Two ways to trace the change from R1.0 to R1.1: from the numbers of the speed policy that changed, and as the work products of Clause 8 do it, "
        "along the side effects of each measure. Against the scenarios whose true risk "
                "changed.", out | {"share_of_runs_kept": kept, "side_effects_found_by": found},
                _watch(("side effects found by the trace of the work products", found["work products"], total), ("side effects found by a trace of changed "
                    "parameters only", found["changed parameters"], total),
                       ("of the runs kept, trace of the work products", kept["traced_by_the_work_products"])),
                f"The risk also changed in {_and(a['side_effects'])}. The impact analysis of the work products names {found['work products']} of these "
                f"{total} scenarios and keeps {_pct(kept['traced_by_the_work_products'])} of the runs.",
                f"A trace of changed parameters only finds {found['changed parameters']} of {total}: the caps make RX-1 brake hard {100 * more:.0f} % more often, "
                f"which no changed number of these scenarios shows. Here the effect is small "
                f"({a['added_risk_in_A']:.4f} A). A hidden condition is outside every trace.",
                "For the simulation part of the evidence, along control actions and side effects, not along changed numbers; the rates of all hazardous behaviours "
                "are measured again in any case.",
                runs=sum(runs[ls] for ls in a["traced_by_the_work_products"]), effort="traceability from the change to scenarios",
                    sees={"D9": "evidence is kept only with a reason per scenario"},
                silent={"D3": "an effect outside the scenarios has no trace"}, insight="An effect that travels through driving behaviour shows up in no changed "
                    "parameter. Here the STPA row on the cap and the follower names it.",
                favours="The work products were written by the authors of this world, who knew that the caps change the rate of hard braking.")


# ---- field monitoring (13) -------------------------------------------------------------------------------------------------------

WEEK = FLEET_HOURS / 52


@lru_cache
def _monitoring(quick: bool) -> dict:
    """Weekly looks for five years at the count of reviewed unlisted conditions; limit = rate that uses the reserve of the pedestrian fatal criterion."""
    lam0, alpha, miss = 0.1 * _limit("AC-ped-fatal") / 1e-3, 0.05, 0.1
    weeks, year = 260, 52
    T_ = WEEK * np.arange(1, weeks + 1)
    gain, slope = np.log(2.0), lam0                               # Wald's test of lam0 against 2 lam0
    need = {k: np.array([sequential.alarm_count(t, lam0, alpha, k) for t in T_]) for k in ("fixed", "e_simple", "e_mixture")}
    need["sprt"] = np.ceil((np.log((1 - miss) / alpha) + slope * T_) / gain).astype(int)
    clear = (np.log(miss / (1 - alpha)) + slope * T_) / gain      # Wald accepts the limit and the test ends
    reps, rng = 4000 if quick else 40_000, np.random.default_rng(21)
    real = sum(v["rate"] for v in _hidden("R1.1", quick).values()) * 0.9 / lam0
    out = {"limit_per_hour": lam0, "expected_events_per_year_at_the_limit": lam0 * FLEET_HOURS, "hidden_conditions_of_R1.1_over_limit": real, "rates": {}}
    paths = {f"{r:g} x limit": np.full(weeks, r) for r in (0.5, 1.0, 1.5, 2.0, 5.0)}
    paths |= {"hidden conditions of R1.1": np.full(weeks, real), "2 years at half the limit, then 5 x": np.where(np.arange(weeks) < 2 * year, 0.5, 5.0)}
    for name, r in paths.items():
        k = np.cumsum(rng.poisson(r * lam0 * WEEK, (reps, weeks)), axis=1)
        start = 2 * year if "then" in name else 0
        row = {"fixed, one look after a year": {"alarm": float(np.mean(k[:, year - 1] >= need["fixed"][year - 1]))}}
        for method, label in (("fixed", "fixed, every week"), ("e_simple", "e-process, one alternative"), ("e_mixture", "e-process, mixture"), ("sprt", "SPRT")):
            hit = k >= need[method]
            if method == "sprt":
                ended = np.maximum.accumulate((k <= clear) & ~np.maximum.accumulate(hit, axis=1), axis=1)
                hit = hit & ~ended
                row["SPRT ended without alarm"] = {"alarm": float(np.mean(ended[:, -1]))}
            any_, first = hit.any(axis=1), np.where(hit.any(axis=1), hit.argmax(axis=1), weeks)
            late = first[any_ & (first >= start)] - start + 1
            row[label] = {"alarm": float(any_.mean()), "median_hours_to_alarm": float(np.median(late) * WEEK) if len(late) else None,
                "alarm_in_first_year": float(np.mean(first < year))}
        out["rates"][name] = row
    return out


def _cluster_alarms(quick: bool) -> dict:
    """False alarms at the limit when hazardous behaviours come in bursts inside a drive: Poisson e-process against betting per drive."""
    limit, drives, hours, reps, alpha = 1.2e-2, 2500, 8.0, 60 if quick else 400, 0.05
    out = {}
    looks = np.arange(100, drives + 1, 100)
    need = np.array([sequential.alarm_count(t * hours, limit, alpha, "e_mixture") for t in looks])
    for name, size in (("single events", 1.0), ("bursts of 5 on average", 5.0)):
        rng, hit = np.random.default_rng(22), {"Poisson e-process": 0, "betting per drive": 0}
        for _ in range(reps):
            first = rng.poisson(limit * hours / size, drives)
            counts = first if size == 1 else np.where(first > 0, first + rng.negative_binomial(np.maximum(first, 1), 1 / size), 0)
            hit["Poisson e-process"] += bool((np.cumsum(counts)[looks - 1] >= need).any())
            hit["betting per drive"] += bool(operation.betting(counts, np.full(drives, hours), limit).max() >= -np.log(alpha))
        out[name] = {k: v / reps for k, v in hit.items()}
    return out


@route("monitoring.fixed_poisson")
def fixed_poisson(quick: bool) -> dict:
    """One count at a planned time; and the misuse, the same test every week."""
    m = _monitoring(quick)
    at, worse = m["rates"]["1 x limit"], m["rates"]["2 x limit"]
    once, weekly = at["fixed, one look after a year"]["alarm"], at["fixed, every week"]
    return _row("Count of reviewed unlisted conditions of 100 vehicles against its limit: one look after a year. The misuse: every week for five years.", m,
                _watch(("false alarms at the one planned look", once), ("of the fleets at twice the limit found after a year",
                    worse["fixed, one look after a year"]["alarm"])),
                f"One look: false alarm in {_pct(once)}, a rate of twice the limit found in {_pct(worse['fixed, one look after a year']['alarm'])} after a year.",
                f"The misuse: repeated every week the same 5 % test raises a false alarm in {_pct(weekly['alarm_in_first_year'])} of the fleets in the first year "
                f"and in {_pct(weekly['alarm'])} within five.",
                "For one planned review, such as a yearly report.", bound=_bound(1 - once, 4000 if quick else 40_000), hours=FLEET_HOURS, effort="one fleet year",
                silent={"D12": "unreviewed events are not counted", "D8": "(shown) extra looks are a change of the plan"},
                    insight="How often one looks is part of the test.")


@route("monitoring.sprt")
def sprt_monitor(quick: bool) -> dict:
    """Wald's test of the limit against twice the limit."""
    m = _monitoring(quick)["rates"]
    at, twice, late = m["1 x limit"], m["2 x limit"], m["2 years at half the limit, then 5 x"]
    return _row("The same count with Wald's test, limit against twice the limit, looked at every week for five years.", {k: {j: v[j] for j in ("SPRT",
        "SPRT ended without alarm")} for k, v in m.items()},
                _watch(("false alarms in five years of weekly looks", at["SPRT"]["alarm"]), ("of the fleets at twice the limit found in the first year",
                    twice["SPRT"]["alarm_in_first_year"]), ("found in five years", twice["SPRT"]["alarm"])),
                f"False alarm in {_pct(at['SPRT']['alarm'])} in five years of weekly looks; twice the limit is found after "
                f"{twice['SPRT']['median_hours_to_alarm']:,.0f} h in the median.",
                f"The test ends when it accepts the limit. If the rate jumps to five times the limit after two good years, "
                f"{_pct(late['SPRT ended without alarm']['alarm'])} of the fleets have already ended it and stay silent.",
                "For a decision with an end, such as a trial phase; in operation only with a restart rule that is fixed before.",
                bound=_bound(1 - at["SPRT"]["alarm"], 4000 if quick else 40_000), hours=twice["SPRT"]["median_hours_to_alarm"],
                effort="median fleet hours until twice the limit is found", silent={"D12": "as the fixed test"},
                    insight="Fast and honest about looking, but it stops watching.")


@route("monitoring.e_process")
def e_process(quick: bool) -> dict:
    """Evidence value that is valid at any time."""
    m, c, label = _monitoring(quick), _cluster_alarms(quick), "e-process, mixture"
    r = m["rates"]
    at, twice, late, real = r["1 x limit"], r["2 x limit"], r["2 years at half the limit, then 5 x"], r["hidden conditions of R1.1"]
    burst = c["bursts of 5 on average"]
    return _row("The same count with a mixture e-process, looked at every week for five years; and HB-2 events in bursts, looked at every 800 h.",
        {"rates": {k: v[label] for k, v in r.items()}, "false_alarms_with_bursts": c},
                _watch(("false alarms in five years of weekly looks", at[label]["alarm"]), ("of the fleets at twice the limit found in the first year",
                    twice[label]["alarm_in_first_year"]), ("found in five years", twice[label]["alarm"])),
                f"False alarm in {_pct(at[label]['alarm'])} in five years of weekly looks. Twice the limit is found after "
                f"{twice[label]['median_hours_to_alarm']:,.0f} h in the median (SPRT {twice['SPRT']['median_hours_to_alarm']:,.0f} h); the hidden "
                f"conditions of R1.1, {m['hidden_conditions_of_R1.1_over_limit']:.0f} times the limit, after {real[label]['median_hours_to_alarm']:,.0f} h.",
                f"The Poisson form needs independent events: with bursts of five it raises false alarms in {_pct(burst['Poisson e-process'])} of the cases, "
                f"betting per drive in {_pct(burst['betting per drive'])}. After two good years a jump to five times the "
                f"limit takes {late[label]['median_hours_to_alarm']:,.0f} h, against {r['5 x limit'][label]['median_hours_to_alarm']:,.0f} h from a fresh start.",
                "As the standard for indicators on a dashboard, per drive if events cluster, with a second process that restarts at fixed dates.",
                bound=_bound(1 - at[label]["alarm"], 4000 if quick else 40_000), hours=twice[label]["median_hours_to_alarm"],
                effort="median fleet hours until twice the limit is found", silent={"D12": "unreviewed events are not counted",
                    "D10": "(shown) dependent events counted as independent"},
                insight=f"Freedom to look every week costs time: twice the limit takes {twice[label]['median_hours_to_alarm'] / FLEET_HOURS:.1f} fleet years in "
                    f"the median.", favours="RX-1 uses it, in the form per drive.")


# ---- release argument (12) -------------------------------------------------------------------------------------------------------

@route("release_argument.claims_defeaters")
def claims_defeaters(quick: bool) -> dict:
    """The argument of the work products, with the list of doubts and without it, and against what is really wrong in nature."""
    wp = trace.load_all()
    doubts = wp["cl12_argument"]["defeaters"]
    first = next(iter(doubts))
    tidy = json.loads(re.sub(r"DF-\d\d", first, json.dumps(wp, default=str)), object_pairs_hook=dict)
    tidy["cl12_argument"]["defeaters"] = {first: doubts[first]}
    bare = trace.coverage(copy.deepcopy(tidy))["M1"]
    whole = trace.coverage(copy.deepcopy(wp))["M1"]
    # what is wrong in the twin or missing in the list (nature.yaml), and the doubt that names it; judged by reading the texts
    named = {"heavier tail of the detection distance": "DF-01", "less grip on wet markings": "DF-12", "frequent unlisted conditions": "DF-03",
        "rare unlisted condition": "DF-03", "shorter detection distance": None,
             "detection depends on speed": None, "clustered exposure": None}
    require = {k: v for k, v in named.items() if v}
    assert all(v in doubts for v in require.values())
    planted = {}
    for d, change in (("D1", _without_criterion), ("D2", _double_row), ("D3", _missing_row)):
        w = trace.load_all()
        change(w)
        planted[d] = bool(trace.validate(w) or trace.orphans(trace.graph(w)))
    found = _drive(quick)["surprise"]["unlisted_encounters"]
    caught = sum(planted.values())
    return _row("The argument of RX-1 for R1.1: trace with and without its list of doubts; doubts against the real differences between nature and "
        "twin; three planted defects.",
                {"defeaters": len(doubts), "status": {s: sum(v["status"] == s for v in doubts.values()) for s in {v["status"] for v in doubts.values()}},
                    "real_weaknesses_named": named,
                 "trace_with_all_doubts": {k: whole[k] for k in ("links_total", "links_resolved", "orphans")},
                 "trace_with_one_doubt": {k: bare[k] for k in ("links_total", "links_resolved", "orphans")}, "planted_and_seen": planted,
                 "unlisted_encounters_reviewed_in_the_drive": found},
                _watch(("planted errors found by the trace", caught, len(planted)), ("real weaknesses named by a doubt", len(require), len(named))),
                f"The trace finds {caught} of {len(planted)} planted errors. {len(require)} of {len(named)} real weaknesses are named by a doubt; the others "
                f"({', '.join(k for k, v in named.items() if not v)}) are handled by the estimators, not by the argument. "
                f"R1.1 was stopped by the surprise test with {found} reviewed encounters. The part of the argument is that its doubt about unlisted conditions "
                f"(DF-03) asked for that test.",
                f"A tidy tree is no proof: with {len(doubts) - 1} of {len(doubts)} doubts deleted the trace still resolves {bare['links_resolved']} of "
                f"{bare['links_total']} links with {bare['orphans']} orphans.",
                "Always, as the frame that holds the numbers together; count open doubts, not finished boxes, and let somebody outside the team add them.",
                effort="all work products; an independent assessor is missing in the mock",
                sees={d: "(shown) the trace fails" for d, ok in planted.items() if ok} | {"D8": "hash of the plan in every evidence file",
                    "D9": "hash of the inputs in every evidence file"},
                silent={"D12": "a sentence 'surprises were tested' looks complete without a review", "D5": "a doubt that nobody raises is not checked"},
                insight="The structure finds missing links. What stops an unsafe release is a doubt with a test behind it.", favours="The doubts and this world "
                    "come from the same project; which doubt names which weakness was judged by reading.")


def _without_criterion(wp: dict) -> None:
    for ac in wp["cl06_hazards"]["acceptance_criteria"].values():
        ac["he"] = [h for h in ac["he"] if h != "HE-3.1"]


def _double_row(wp: dict) -> None:
    rows = wp["cl06_scenarios"]["encounter_rule"]["table"]
    rows.append(dict(rows[0], result="LS-02"))


def _missing_row(wp: dict) -> None:
    del wp["cl06_scenarios"]["encounter_rule"]["table"][0]


# ---- measures (8) ----------------------------------------------------------------------------------------------------------------

def _odd_and_novelty(release: str, quick: bool) -> dict:
    """{measure: {known, hidden}}: pedestrian risk in A if one measure is added to `release`, without listing any find."""
    out, base = {}, {ls: _table(release)[ls]["lam"] for ls in ("LS-01", "LS-02")}
    rest = _table(release)["LS-07"]["lam"] * _table(release)["LS-07"]["q_serious"]
    known_ = {ls: _table(release, False)[ls]["q_serious"] for ls in base}
    novelty, dry, dry_known = 0.0, 0.0, 0.0
    for ls, lam in base.items():
        p, conditions = T.block(release, ls), nature_params.load_world()["ls"][ls]["hidden"]
        cap_f, p_cap = p.cap_f.copy(), p.p_cap.copy()
        for i in p.hidden:                                        # the cap acts if the novelty monitor recognises the condition, independently of the detector
            cap_f[i], p_cap[i] = world.speed_policy("R1.2", ls)["novelty_cap"], conditions[i]["p_novelty"]
        novelty += lam * _q_serious(replace(p, cap_f=cap_f, p_cap=p_cap), quick)
        dry += lam * _q_serious(_forced(p, {1: 0}), quick)
        dry_known += lam * _q_serious(_forced(p.without_hidden(), {1: 0}), quick)
    a, known_total = _limit(), sum(lam * known_[ls] for ls, lam in base.items())
    out["novelty cap"] = {"known": (known_total + rest) / a, "hidden": (novelty - known_total) / a}
    out["dry roads only"] = {"known": (dry_known + rest) / a, "hidden": (dry - dry_known) / a}
    return out


@lru_cache
def _measures(quick: bool) -> dict:
    """Known and hidden pedestrian risk in A before and after each measure, from R1.0 and from R1.1."""
    def now(r: str) -> dict:
        return {"known": _risk(r, False) / _limit(), "hidden": (_risk(r) - _risk(r, False)) / _limit()}
    return {"R1.0": {"before": now("R1.0"), "fixed cap": now("R1.1"), **_odd_and_novelty("R1.0", quick)}, "R1.1": {"before": now("R1.1"), **_odd_and_novelty("R1.1",
        quick)}}


def _measure_row(name: str, problem: str, why, failure, use, insight, quick: bool, favours=None, **numbers) -> dict:
    """One measure from the same start. why, failure, insight: functions of (table, left) -> text."""
    m = _measures(quick)
    left = {k: m["R1.0"][name][k] / m["R1.0"]["before"][k] for k in ("known", "hidden")}
    return _row(problem + " True serious pedestrian risk in units of the limit A, known and hidden part, from the same start R1.0.", {"risk_in_A": m, **numbers},
        {"kind": "measure", "start": "R1.0", "left": left},
                why(m, left), failure(m, left), use, insight=insight(m, left), silent={"D5": "a measure tested in the twin looks better there"},
                effort="true risk before and after; the process would need a drive and a simulation per release", favours=favours)


def _two(v: dict) -> str:
    return f"{v['known']:.2f} A known and {v['hidden']:.2f} A hidden"


@route("clause8_measures.fixed_cap")
def fixed_cap(quick: bool) -> dict:
    """Lower speed at hidden and wet crossings (R1.0 to R1.1)."""
    side = {ac: _risk("R1.1", False, ac) / _risk("R1.0", False, ac) for ac in T.criteria()}
    left_over = [h["mult"][LINE] for h in nature_params.load_world()["ls"]["LS-02"]["hidden"].values()]
    return _measure_row("fixed cap", "Speed caps for occluded and wet crossings, as in R1.1.",
                        lambda m, k: f"The known part is divided by {1 / k['known']:.0f}, because a slower car needs less distance to stop. The hidden part is "
                            f"divided by {1 / k['hidden']:.1f} only, because the person is then often seen too late even for the lower speed. From "
                            f"{_two(m['R1.0']['before'])} to {_two(m['R1.0']['fixed cap'])}.",
                        lambda m, k: f"A cap helps as long as detection works. With a hidden condition RX-1 sees the person at {_pct(min(left_over))} to "
                            f"{_pct(max(left_over))} of the normal distance, too late even at the cap for wet roads, and in clear view on a dry road there is no "
                        f"cap: {_pct(m['R1.0']['fixed cap']['hidden'] / sum(m['R1.0']['fixed cap'].values()))} of the remaining risk is hidden. Risk of followers "
                        f"rises by {100 * (side['AC-two-serious'] - 1):.1f} % (two-wheelers).",
                        "First choice for a listed condition that the vehicle can recognise or that is in the map.",
                        lambda m, k: f"It takes away most of the known risk and leaves {_pct(k['hidden'])} of the hidden risk, for which it was not made. "
                            f"{_pct(k['known'])} of the known risk stay.", quick, **{"R1.1_over_R1.0_by_criterion": side})


@route("clause8_measures.novelty_cap")
def novelty_cap(quick: bool) -> dict:
    """Lower speed when the novelty monitor recognises something unlisted; no find is listed, so nothing else changes."""
    chance = {h["key"]: h["p_novelty"] for h in nature_params.load_world()["ls"]["LS-02"]["hidden"].values()}
    return _measure_row("novelty cap", "Only the cap triggered by the novelty monitor is added; no find is put on the list.",
                        lambda m, k: f"From {_two(m['R1.0']['before'])} to {_two(m['R1.0']['novelty cap'])}. Added to R1.1, which already has the fixed caps: from "
                            f"{_two(m['R1.1']['before'])} to {_two(m['R1.1']['novelty cap'])}.",
                        lambda m, k: f"The gain rests on the monitor seeing what the detector misses: this world lets it recognise the hidden conditions in "
                            f"{_pct(min(chance.values()))} to {_pct(max(chance.values()))} of the cases, independently of the "
                        f"detector. If both fail together (DF-05) nothing is gained and R1.1 stays at {sum(m['R1.1']['before'].values()):.2f} A. No result of the "
                        f"mock tests this, so the process takes no credit.",
                        "As an extra layer that is reported beside the verdict, not inside it.",
                        lambda m, k: f"It acts on conditions that nobody has found yet: it leaves {_pct(k['hidden'])} of the hidden risk "
                            f"of R1.0. In the official R1.2 it comes together with the listed finds, whose own cap does "
                        "more.", quick, "RX-1 uses it. The recognition rates are invented and independent of the detector.",
                        recognition_by_the_novelty_monitor=chance)


@route("clause8_measures.odd_restriction")
def odd_restriction(quick: bool) -> dict:
    """No driving on wet roads."""
    wet = float(T.block("R1.0", "LS-01").p_on[1])
    return _measure_row("dry roads only", "RX-1 drives on dry roads only (LS-07 unchanged); risk per hour of driving.",
                        lambda m, k: f"From {_two(m['R1.0']['before'])} to {_two(m['R1.0']['dry roads only'])}. Added to R1.1: from {_two(m['R1.1']['before'])} to "
                            f"{_two(m['R1.1']['dry roads only'])}.",
                        lambda m, k: f"It costs {_pct(wet)} of the time, and hidden pedestrians on dry roads remain. It also assumes that RX-1 always leaves the "
                            f"ODD in time when rain starts.",
                        "When the risk is concentrated in a condition that can be observed before the trip, and until a measure for it is verified.",
                        lambda m, k: f"A restriction can also remove conditions nobody knows: the dazzling wet road disappears with the rain, and "
                            f"{_pct(k['hidden'])} of the hidden risk stays.", quick,
                        "One of the hidden conditions of this world occurs on wet roads only.", share_of_time_lost=wet)


# ---- all routes ------------------------------------------------------------------------------------------------------------------

def catalogue() -> list[tuple[str, str]]:
    """[(step.route, executed_in or '')] of the knowledge base, in its order."""
    path = pathlib.Path(__file__).resolve().parents[3] / "knowledge" / "routes.yaml"
    return [(f"{step['id']}.{r['id']}", r["executed_in"] or "") for step in world.read_yaml(path) for r in step["routes"]]


def run_all(quick: bool = False, verbose: bool = False, only=None) -> list[dict]:
    """Every executed route, scored, in the order of the knowledge base; `only` = keys, or beginnings of keys, to restrict the run."""
    rows = []
    for key in [k for k, _ in catalogue() if k in ROUTES and (not only or k.startswith(tuple(only)))]:
        start = time.time()
        rows.append(_plain({"id": key, "step": key.split(".")[0]} | ROUTES[key](quick)))
        if verbose:
            print(f"{key:45s} {time.time() - start:6.1f} s  {rows[-1]['mark']['word']}", flush=True)
    return rows


def main_path() -> dict:
    """The way of RX-1 itself for comparison: outcomes of the official run, from evidence/<release>/verdict.json."""
    out = {}
    for r in RELEASES:
        path = OUT.parents[1] / r / "verdict.json"
        v = json.loads(path.read_text(encoding="utf-8"))["result"] if path.exists() else None
        out[r] = {"outcome": v["outcome"] if v else None, "failed_checks": v.get("failed_checks", v.get("reasons")) if v else None,
            "acceptable_in_truth": _acceptable(r), "acceptable_known_risk": _acceptable(r, False)}
    return _plain(out)


def summary(rows: list[dict]) -> dict:
    """Counts per step: routes, release rules by mark, bounds by whether they hold."""
    steps: dict = {}
    for r in rows:
        s = steps.setdefault(r["step"], dict.fromkeys(("executed", "release_rules", "release_unsafe", "release_no_use", "bound_valid", "bound_not_valid"), 0))
        s["executed"] += 1
        if r["kind"] == "release":
            s["release_rules"] += 1
            s["release_unsafe"] += r["mark"]["state"] == "no"
            s["release_no_use"] += r["mark"]["state"] == "none"
        if r["bound"]:
            s["bound_valid" if r["bound"]["valid"] else "bound_not_valid"] += 1
    return steps


def _content(rows: list[dict], cells: dict) -> dict:
    """The evidence file."""
    have = {r["id"]: r for r in rows}
    ordered = [have[k] for k, _ in catalogue() if k in have]             # new routes take their place in the catalogue
    return {"step": "routes", "note": "Audit of the fictional RX-1. Contains true risk values: not for process authors. Rates are 100 times larger than realistic.",
            "input_hashes": T.input_hashes(), "rules": RULES, "summary": summary(ordered), "routes": ordered, "documented_only": [k for k,
            _ in catalogue() if k not in have],
            "official_run": main_path(), "cells": dict(sorted(cells.items()))}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Alternative routes against the truth of RX-1")
    parser.add_argument("--quick", action="store_true", help="small samples; prints, writes nothing")
    parser.add_argument("--only", nargs="+", metavar="KEY", help="compute only these routes (beginnings of keys) and put them into the existing evidence file")
    args = parser.parse_args(argv)
    rows, old = run_all(args.quick, verbose=True, only=args.only), None
    if args.quick:
        return 0
    if args.only and OUT.exists():
        old = json.loads(OUT.read_text(encoding="utf-8"))
        world.require(old["input_hashes"] == T.input_hashes() and "rules" in old, "the evidence file belongs to another world or an older form: run all routes")
    content = _content([*old["routes"], *rows] if old else rows, (old["cells"] if old else {}) | CELLS)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(content, indent=1, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
