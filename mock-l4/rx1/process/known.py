"""Clause 10: the tests of cl10_tests that the twin can show, and the risk structure of the known scenarios.

Every triggering condition is run at the points of its region (2^k corners and the centre, or a ridge). A point is one deterministic run
with every other variable at its median (this run is judged) and 10,000 runs with the remaining spread (P(HB), P(contact), P(harm), reported).
Tests that need hardware, a track or people are listed as 'not executed', never as passed (DF-22). SI units; rates per hour.
"""
from __future__ import annotations

import dataclasses
import itertools

import numpy as np
from scipy.special import ndtr
from scipy.stats import norm

from rx1 import kernels, world
from rx1.contracts import LINE, NFAC, NVAR, TIERS, Kernel, LSParams, VType
from rx1.process import credibility, strategy
from rx1.process.credibility import Estimates, physical

FOR_RECOMMENDATION = ("TEST-801", "TEST-802")      # not a critical check of the risk outcome (R-11)
NOT_DECIDED, NOT_EXECUTED = "not decided in the mock", "not executed in the mock"
REPEATS = 10_000
AGE_OLD = 70.0
CHILD = 2                    # factor index of `child` in LS-01, LS-02 and LS-07
HB_GAP, REQ_GAP = 2.0, 3.0   # s: HB-1; REQ-001 and the time-to-collision checks of TEST-801 and TEST-802
T_SYS_MAX = 0.5              # s, REQ-003 and REQ-009
STOP_GAP = 1.0               # m, REQ-005


# ---- motion of one encounter (SPEC 5, K1) --------------------------------------------------------------------------------------------

def crossing(p: LSParams, x: np.ndarray) -> dict:
    """Times and distances of K1: g1 margin of a full stop, tz front reaches the zone, tl RX-1 has left it, t_arr and t_out of the partner."""
    v0, s0, t_arr, v, W, y, t_sys, a, _, D = x.T
    tb = np.maximum(np.maximum(0.0, t_arr - y / v), np.maximum(0.0, (s0 - D) / v0)) + t_sys
    te, late = s0 / v0, tb >= s0 / v0
    vz = np.where(late, v0, np.sqrt(np.maximum(v0**2 - 2 * a * (s0 - v0 * tb), 0.0)))
    tz = np.where(late, te, tb + (v0 - vz) / a)
    tl = tz if p.L_e == 0 else tz + (W + p.L_e) / np.maximum(vz, 1.0)
    return dict(g1=s0 - v0 * tb - v0**2 / (2 * a), tz=tz, tl=tl, t_arr=t_arr, t_out=t_arr + (W + p.L_p) / v, vz=vz)


def in_path(m: dict, gap: float) -> np.ndarray:
    """RX-1 is in the path at any time from `gap` seconds before the partner arrives until he has left it (HB-1 for gap = 2)."""
    return (m["g1"] <= 0) & (m["t_arr"] - gap < m["tl"]) & (m["tz"] <= m["t_out"])


def passes_first(m: dict, gap: float) -> np.ndarray:
    """RX-1 goes first and the partner arrives less than `gap` seconds after RX-1 has left the zone."""
    return (m["g1"] <= 0) & (m["tl"] <= m["t_arr"]) & (m["t_arr"] - m["tl"] < gap)


# ---- points of a triggering condition --------------------------------------------------------------------------------------------------

def _forced(p: LSParams, factors: dict, ls_def: dict) -> np.ndarray:
    """The factors of a region with what they imply: a parent that must be there, and one of two exclusive factors."""
    F = np.zeros(NFAC, bool)
    for f, on in factors.items():
        F[f] = bool(on)
        if on and p.parent[f] >= 0 and p.p_off[f] == 0:
            F[p.parent[f]] = True
    names = {v["name"]: k for k, v in ls_def["factors"].items()}
    if "exactly_one_of" in ls_def:
        a, b = (names[n] for n in ls_def["exactly_one_of"])
        F[a] = not F[b]
    return F


def _final(p: LSParams, y: np.ndarray, F: np.ndarray, C: np.ndarray) -> np.ndarray:
    """Clip, caps and speed effect on values that already contain the multipliers."""
    return world.final_x(p, y / np.exp(F @ np.log(p.mult)), F, C)


def points(p: LSParams, region: dict) -> list[tuple[dict, float | None]]:
    """[(values of the region variables, offset on the ridge or None)]."""
    v = region.get("variables", {})
    corners = [dict(zip(v, c)) for c in itertools.product(*v.values())]
    ridge = region.get("ridge")
    if ridge:
        return [(c, float(o)) for c in corners for o in np.linspace(*ridge["offset"], ridge["steps"])]
    return [(c, None) for c in corners] + [({i: (a + b) / 2 for i, (a, b) in v.items()}, None)]


def run_point(p: LSParams, ls_def: dict, region: dict, values: dict, offset, U, R) -> tuple[np.ndarray, np.ndarray]:
    """Final variables of the median run (row 0) and of the repeats. Caps: recognised in the median run, with p_cap in the repeats."""
    forced = _forced(p, region.get("factors", {}), ls_def)
    F, set_ = np.zeros((len(U), NFAC), bool), np.zeros(NFAC, bool)
    for f in region.get("factors", {}):
        set_[f] = True
    set_ |= forced
    if "exactly_one_of" in ls_def and any(f in region.get("factors", {}) for f in (3, 4)):
        set_[[3, 4]] = True
    for f in range(NFAC):
        q = np.where(F[:, p.parent[f]], p.p_on[f], p.p_off[f]) if p.parent[f] >= 0 else p.p_on[f]
        F[:, f] = forced[f] if set_[f] else R[:, f] < q
    F[0] = forced
    C = F & (R[:, NFAC:] < p.p_cap)
    C[0] = F[0] & (p.cap_f < p.hi[0])
    y = physical(p, U, F)
    for i, v in values.items():
        y[:, i] = v
    if offset is not None:
        y[:, 2] = np.maximum(y[:, 1] / _final(p, y, F, C)[:, 0] + offset, p.lo[2])
    return _final(p, y, F, C), F


def corner_test(tc: str, d: dict, e: Estimates, scenario: dict, seed: int, release: str, number: int | None = None) -> dict:
    """TEST-4nn: all points of one triggering condition. `number` picks the random stream of a condition that is not in cl07 yet."""
    p, ls_def, out = e.block(), world.load_ls()[e.ls], []
    rng = np.random.default_rng([seed, int(tc[3:]) if number is None else number])
    U, R = rng.standard_normal((REPEATS + 1, NVAR)), rng.random((REPEATS + 1, 2 * NFAC))
    U[0] = 0.0
    encounter = scenario["mode"] == "encounter"
    for values, offset in points(p, d["region"]):
        x, F = run_point(p, ls_def, d["region"], values, offset, U, R)
        o = kernels.eval_x(p, x)
        entry = {"values": {str(k): float(v) for k, v in values.items()}, "margin_m": float(o["g"][0]), "contact": bool(o["coll"][0]), "hb": bool(o["hb"][0]),
                 "p_hb": float(o["hb"][1:].mean()), "p_contact": float(o["coll"][1:].mean()), **{f"p_{t}": float(o[f"p_{t}"][1:].mean()) for t in TIERS}}
        if offset is not None:
            entry["offset_s"] = offset
        if encounter:
            entry["requirement"], entry["holds"] = _requirement(tc, p, x[:1], F[0], release)
            entry["contact_avoidable"] = bool(o["coll"][0]) and _avoidable(p, x[:1])
            if p.kernel == Kernel.CROSSING:
                entry["gap_below_3_s"] = bool(passes_first(crossing(p, x[:1]), REQ_GAP)[0])
        out.append(entry)
    r = {"ls": e.ls, "name": d["name"], "points": out}
    v = d["region"].get("variables", {})
    if encounter and "ridge" not in d["region"]:         # edge case: the worst corner moved out to the limits of the scenario; not judged
        worst = min(out[:-1], key=lambda q: q["margin_m"])["values"]
        far = {i: float(p.lo[i] if worst[str(i)] == a else p.hi[i]) for i, (a, _) in v.items()}
        o = kernels.eval_x(p, run_point(p, ls_def, d["region"], far, None, U[:1], R[:1])[0])
        r["edge_case"] = {"values": {str(i): x for i, x in far.items()}, "margin_m": float(o["g"][0]), "contact": bool(o["coll"][0])}
    return r


# requirement that a corner test looks at (cl10_tests, pass); None = contact rule only
REQUIREMENT = {"TC-01": "REQ-001", "TC-03": "REQ-001", "TC-04": "REQ-009", "TC-05": "REQ-002", "TC-06": "REQ-002", "TC-07": "REQ-003",
               "TC-08": "REQ-005", "TC-09": "REQ-005"}
# functions that the twin does not contain: a contact at such a point is not judged, and its harm stays in q without credit
NOT_IN_THE_TWIN = {"TC-17": "REQ-013, speed adapted to the visible lane"}          # R-11
LOWEST_CAP = 20 / 3.6        # m/s, lower end of the design range of MOD-01


def _requirement(tc: str, p: LSParams, x: np.ndarray, F: np.ndarray, release: str) -> tuple[str | None, bool | None]:
    """(requirement, holds) of the median run; holds is None if the requirement does not apply to this release."""
    req = REQUIREMENT.get(tc)
    if req == "REQ-002":
        caps = p.cap_f[[3, 4]][F[[3, 4]]]
        return req, None if release == world.RELEASES[0] else bool(x[0, 0] <= caps.min() + 1e-9 < p.hi[0])
    if req in ("REQ-003", "REQ-009"):                    # the twin brakes with everything it has until it stands; only the delay is open
        return req, bool(x[0, 6] <= T_SYS_MAX)
    if req in ("REQ-001", "REQ-005"):
        m = crossing(p, x)
        return req, bool(not in_path(m, REQ_GAP)[0] if req == "REQ-001" else m["g1"][0] >= STOP_GAP)
    return None, None


def _avoidable(p: LSParams, x: np.ndarray) -> bool:
    """Would any choice of speed and braking within the specification have avoided the contact? Speeds from 20 km/h (lowest cap of the design
    range) to the one driven, 40, 60, 80 or 100 % of the deceleration, system time 0.5 s or less. K1 is not monotone, so all are tried."""
    v, a = np.meshgrid(np.linspace(min(LOWEST_CAP, x[0, 0]), x[0, 0], 25), x[0, 7] * np.array([0.4, 0.6, 0.8, 1.0]))
    y = np.repeat(x, v.size, axis=0)
    y[:, 0], y[:, 7], y[:, 6] = v.ravel(), a.ravel(), np.minimum(y[:, 6], T_SYS_MAX)
    return not bool(kernels.eval_x(p, y)["coll"].all())


def judge(tc: str, r: dict) -> tuple[str, str]:
    """(result, reason) of a corner test from its median runs."""
    broken = [q for q in r["points"] if q.get("holds") is False]
    contact = [q for q in r["points"] if q.get("contact_avoidable")]
    if broken:
        return "failed", f"{broken[0]['requirement']} broken at {len(broken)} points"
    if contact and tc in NOT_IN_THE_TWIN:
        return NOT_DECIDED, f"contact at {len(contact)} points; the twin does not contain {NOT_IN_THE_TWIN[tc]}"
    if contact:
        return "failed", f"avoidable contact at {len(contact)} points"
    return "passed", "harm after the event is reported" if "holds" not in r["points"][0] else "requirement and contact rule hold at every point"


# ---- structure of the known risk ---------------------------------------------------------------------------------------------------------

def in_region(region: dict, x: np.ndarray, F: np.ndarray) -> np.ndarray:
    """Rows inside the region of a triggering condition."""
    ok = np.ones(len(x), bool)
    for f, on in region.get("factors", {}).items():
        ok &= F[:, f] == bool(on)
    for i, (a, b) in region.get("variables", {}).items():
        ok &= (x[:, i] >= a) & (x[:, i] <= b)
    if "ridge" in region:
        a, b = region["ridge"]["offset"]
        d = x[:, 2] - x[:, 1] / x[:, 0]
        ok &= (d >= a) & (d <= b)
    return ok


def contributions(est, pools, integrals, exposure: dict, plan: dict, conditions: dict) -> dict:
    """Point estimate of the harm inside each region and with each factor, per criterion of the scenario, in units of A."""
    out = {}
    for ls, e in est.items():
        r, integral, lam, group = pools[ls], integrals[ls][e.best], exposure["scenarios"][ls]["rate"], plan["scenarios"][ls]["group"]
        for tier in TIERS:
            unit = lam / next(c["limit"] for c in plan["criteria"].values() if (c["group"], c["tier"]) == (group, tier))
            h = integral.row[f"p_{tier}"] * unit
            for tc, d in conditions.items():
                if d["ls"] == ls:
                    out.setdefault(tc, {"ls": ls})[tier] = float(h[in_region(d["region"], r.x, r.F)].sum())
            at = ((r.x[:, :LINE] <= r.p.lo[:LINE]) | (r.x[:, :LINE] >= r.p.hi[:LINE])) & (r.p.vtype[:LINE] != VType.CONST)
            out.setdefault(f"{ls} runs at a limit of a variable", {"ls": ls})[tier] = float(h[at.any(axis=1)].sum())
            for f in np.flatnonzero(e.block().p_on + e.block().p_off):
                out.setdefault(f"{ls} factor {e.block().factor_names[f]}", {"ls": ls})[tier] = float(h[r.F[:, f]].sum())
    return out


def named_groups(est, pools, integrals, exposure: dict) -> dict:
    """P(harm) per encounter of children, people over 70 and riders, relative to the average (cl07 named_groups)."""
    out, average = {}, {}
    for ls in ("LS-01", "LS-02", "LS-07"):
        e, r = est[ls], pools[ls]
        p, integral = e.block(), integrals[ls][e.best]
        old = float(ndtr(-np.log(AGE_OLD / p.p1[8]) / p.p2[8]))
        for name, mask, share in (("children", r.F[:, CHILD], p.p_on[CHILD]), ("people over 70", r.x[:, 8] > AGE_OLD, old)):
            out[f"{name}, {ls}"] = {t: float(integral.row[f"p_{t}"][mask].sum() / share / integral.q[f"p_{t}"]) for t in TIERS}
    people = [ls for ls, s in exposure["scenarios"].items() if ls in ("LS-01", "LS-02", "LS-03", "LS-06", "LS-07")]
    for t in TIERS:
        q = {ls: integrals[ls][est[ls].best].q[f"p_{t}"] for ls in people}
        lam = {ls: exposure["scenarios"][ls]["rate"] for ls in people}
        average[t] = sum(lam[ls] * q[ls] for ls in people) / sum(lam.values())
        for ls in ("LS-03", "LS-06"):
            out.setdefault(f"riders, {ls}", {})[t] = q[ls] / average[t]
    return out


def interactions(est, seed: int, n: int = 10_000_000) -> dict:
    """2 x 2 contrasts of cl07_triggers: both factors set by intervention, everything else as in the twin; n encounters per cell.

    p = P(HB) in encounter scenarios, P(collision) in HB-event scenarios. own_condition: additive contrast above zero with its 95 % bound."""
    out = {}
    for iq, d in world.read_yaml(world.WORKPRODUCTS / "cl07_triggers.yaml")["interactions"].items():
        p, ls_def, cell = est[d["ls"]].block(), world.load_ls()[d["ls"]], {}
        for k, (a, b) in enumerate(itertools.product((1, 0), repeat=2)):
            on, off = p.p_on.copy(), p.p_off.copy()
            for f, v in zip(d["factors"], (a, b)):
                on[f] = off[f] = v
                if "exactly_one_of" in ls_def and f == 4:
                    on[3] = off[3] = 1 - v
            r = kernels.run_mc(dataclasses.replace(p, p_on=on, p_off=off), n, seed + 100 * int(iq[3:]) + k)
            cell[a, b] = (r.n_hb if ls_def["mode"] == "encounter" else r.n_coll) / n
        additive = cell[1, 1] - cell[1, 0] - cell[0, 1] + cell[0, 0]
        low = additive - 1.645 * np.sqrt(sum(v * (1 - v) for v in cell.values()) / n)
        out[iq] = {"ls": d["ls"], "factors": d["factors"], "p11": cell[1, 1], "p10": cell[1, 0], "p01": cell[0, 1], "p00": cell[0, 0], "additive": additive, "lower_95": float(low),
                   "ratio": cell[1, 1] * cell[0, 0] / (cell[1, 0] * cell[0, 1]) if cell[1, 0] * cell[0, 1] > 0 else None, "own_condition": bool(low > 0)}
    return out


# ---- element, regulation and regression tests ------------------------------------------------------------------------------------------------

def detection_per_combination(logs, est, pools, integrals, plan: dict, level: float = 1e-3) -> dict:
    """TEST-101 (R-12): every combination of factors with 30 or more rows has its own median of ln x9; it is compared with the product of the
    multipliers that the twin uses. Combinations with fewer rows, none included, are named with the share of q (serious) that they carry;
    more than 10 % together in one scenario is a named condition of the verdict. Rows: the random sample, for a combination that is thin
    there the first 100 encounters of the drive with this combination (`combos`, R-13)."""
    out, bad, rule, over = {}, [], plan["thin_combinations"], []
    names = [ls for ls, d in world.load_ls().items() if d["mode"] == "encounter"]
    for ls in names:
        e, X, F, r, log = est[ls], logs[ls].sample, logs[ls].sample_f, pools[ls], logs[ls]
        p, power = e.block(), 1 << np.arange(NFAC)
        counts = np.bincount(F @ power, minlength=1 << NFAC)
        stored, thin_rows = counts[log.combos_f @ power] < rule["rows"], counts[F @ power] < rule["rows"]
        X, F = np.vstack([X[~thin_rows], log.combos[stored]]), np.vstack([F[~thin_rows], log.combos_f[stored]])
        z = (np.log(X[:, LINE] / p.p1[LINE]) - F @ np.log(p.mult[:, LINE]) - p.beta * np.log(X[:, 0] / 10.0)) / p.p2[LINE]
        z = np.where(X[:, LINE] < p.hi[LINE] * np.exp(-0.3 * np.abs(np.log(X[:, 0] / 10.0))), z, np.inf)      # clipped values lie above the median
        code, own, worst = F @ power, {}, {}
        for c, n in zip(*np.unique(code, return_counts=True)):
            if n >= rule["rows"]:
                own[int(c)] = int(n)
                worst[int(c)] = float(np.median(z[code == c])) / (1.2533 / np.sqrt(n))
        limit = float(norm.isf(level / len(names) / max(len(worst), 1) / 2))
        label = lambda c: " + ".join(p.factor_names[f] for f in range(NFAC) if c >> f & 1) or "none"
        bad += [f"{ls}: {label(c)}" for c, v in worst.items() if abs(v) > limit]
        harm, rows_of = integrals[ls][e.best].row["p_serious"], r.F @ power
        thin = {label(int(c)): {"rows": int((code == c).sum()), "share_of_q": float(harm[rows_of == c].sum() / harm.sum())} for c in np.unique(rows_of) if int(c) not in own}
        for c in np.unique(code):                        # met, but without harm in the twin
            if int(c) not in own:
                thin.setdefault(label(int(c)), {"rows": int((code == c).sum()), "share_of_q": 0.0})
        share = sum(v["share_of_q"] for v in thin.values())
        over += [f"TEST-101: combinations of factors with fewer than {rule['rows']} rows carry {share:.0%} of q in {ls}, limit {rule['share_of_q']:.0%}"] if share > rule["share_of_q"] else []
        out[ls] = {"with_own_estimate": len(own), "largest_z": float(max(map(abs, worst.values()))), "limit_z": limit, "fewer_rows": dict(sorted(thin.items(), key=lambda v: -v[1]["share_of_q"])),
                   "share_of_fewer_rows": share}
    return {"result": "failed" if bad else "passed", "observed": out, "deviating": bad, "conditions": over}


def new_conditions(est, contrasts: dict, conditions: dict, plan: dict) -> dict:
    """Corner tests for what is not in cl07 yet: pairs of factors whose contrast is above zero (interaction_rule) and conditions found by an
    earlier drive (cl08, template). The region has the factors set and the variables of the first condition of the scenario that shares a
    factor with it (else of the first one); the contact rule applies."""
    todo = {iq: (d["ls"], d["factors"]) for iq, d in contrasts.items() if d["own_condition"]}
    todo |= {f"finding {f['key']}, {ls}": (ls, [f["index"]]) for f in plan["conditions"]["findings"] for ls in f["ls"]}
    out = {}
    for k, (name, (ls, factors)) in enumerate(todo.items()):
        own = {tc: d for tc, d in conditions.items() if d["ls"] == ls and "ridge" not in d["region"]}
        same = [tc for tc, d in own.items() if set(d["region"]["factors"]) == set(factors)]
        if same:
            out[name] = {"ls": ls, "result": "covered", "reason": f"region of {same[0]}, TEST-4{same[0][3:]}"}
            continue
        like = next((tc for tc, d in own.items() if set(d["region"]["factors"]) & set(factors)), next(iter(own)))
        region = {"factors": dict.fromkeys(factors, 1), "variables": own[like]["region"]["variables"]}
        r = corner_test(like, {"region": region, "name": name}, est[ls], plan["scenarios"][ls], plan["seeds"]["corners"], plan["release"], 1_000 + k)
        result, reason = judge(like, r)
        out[name] = {**r, "result": result, "reason": reason, "region": region, "variables_from": like}
    return out


def time_to_collision(est, scenarios, tests: dict, seed: int, n: int) -> dict:
    """TEST-801 and TEST-802: gap when RX-1 goes first. Pass or fail at the corner points (median runs). They count for the recommendation
    only; there every share above zero of encounters below 3 s is a named condition with its size (R-11)."""
    share = {}
    for ls in scenarios:
        p = est[ls].block()
        m = crossing(p, kernels.eval_u(p, *kernels.sample(p, n, seed + int(ls[3:])))["x"])
        first, short = float(((m["g1"] <= 0) & (m["tl"] <= m["t_arr"])).mean()), float(passes_first(m, REQ_GAP).mean())
        share[ls] = {"goes_first": first, "below_3_s": short, "of_those_in_which_it_goes_first": short / first if first else 0.0, "hb": float(in_path(m, HB_GAP).mean())}
    broken = [tc for tc, t in tests.items() if t["ls"] in scenarios for q in t["points"] if q.get("gap_below_3_s")]
    return {"result": "failed" if broken else "passed", "judged_on": "median runs at the corner points", "broken_at": broken, "encounters": n, "shares": share,
            "counts_for": "release recommendation"}


def as_release(e: Estimates, release: str, listed: list[int]) -> Estimates:
    """The same estimates under the speed policy of another release, without the conditions that only this one lists."""
    numbers = world.merge(e.numbers, {})
    for i in listed:
        numbers["factors"].pop(i, None)
    tails = {k: dataclasses.replace(t, theta=np.array([v for n, v in zip(t.names, t.theta) if n[0] != "mult" or n[1] not in listed]),
                                    names=tuple(n for n in t.names if n[0] != "mult" or n[1] not in listed)) for k, t in e.tails.items()}
    return dataclasses.replace(e, release=release, numbers=numbers, tails=tails)


def regression(est, integrals, corner: dict, conditions: dict, plan: dict, exposure: dict) -> dict:
    """TEST-901 and the factor of C-1.4: this release against R1.0 (harm of LS-01 and LS-02 together) and against the release before
    (every triggering condition), with the same numbers and random numbers; only the speed policy differs."""
    release, first = plan["release"], world.RELEASES[0]
    listed = {ls: [f["index"] for f in plan["conditions"]["findings"] if ls in f["ls"]] for ls in est}
    if release == first:
        return {"result": "passed", "observed": "first release, nothing to compare with"}
    before, new, old = world.RELEASES[world.RELEASES.index(release) - 1], {}, {}
    empty = {**plan, "release": first, "conditions": {**plan["conditions"], "findings": []}}
    with strategy.listing(first, []):
        for ls in ("LS-01", "LS-02"):
            e = as_release(est[ls], first, listed[ls])
            lam = exposure["scenarios"][ls]["rate"]
            old[ls] = {t: lam * credibility.integrate(credibility.rows(empty, ls), e, e.best).q[f"p_{t}"] for t in TIERS}
            new[ls] = {t: lam * integrals[ls][est[ls].best].q[f"p_{t}"] for t in TIERS}
    ratio = sum(v["serious"] for v in old.values()) / max(sum(v["serious"] for v in new.values()), 1e-300)
    worse = []
    with strategy.listing(before, []):
        for tc, d in conditions.items():
            e = as_release(est[d["ls"]], before, listed[d["ls"]])
            q = corner_test(tc, d, e, plan["scenarios"][d["ls"]], plan["seeds"]["corners"], before)["points"]
            a, b = (np.mean([v["p_serious"] for v in w]) for w in (q, corner[tc]["points"]))
            if b - a > 3 * np.sqrt((a + b) / (REPEATS * len(q))):
                worse.append(tc)
    text = str(world.read_yaml(world.WORKPRODUCTS / "cl08_measures.yaml")["feedback"])
    unexplained = [tc for tc in worse if tc not in text]
    return {"result": "passed" if ratio >= 5 and not unexplained else "failed", "harm_of_first_release": old, "harm_now": new, "factor_serious": ratio, "compared_with": before,
            "worse": worse, "worse_and_not_named_in_feedback": unexplained, "cap_removes_more_than_it_creates": old["LS-02"]["serious"] > new["LS-02"]["serious"]}


# ---- the step ----------------------------------------------------------------------------------------------------------------------------------

def run(logs, est, pools, integrals, exposure: dict, paired: dict, plan: dict, full: bool) -> dict:
    """Results of all tests by id, contributions, named groups and (full runs) interactions."""
    conditions = world.read_yaml(world.WORKPRODUCTS / "cl07_triggers.yaml")["triggering_conditions"]
    tests = {t: {"result": NOT_EXECUTED} for t in plan["tests"]["not_executed"]}
    corner = {tc: corner_test(tc, d, est[d["ls"]], plan["scenarios"][d["ls"]], plan["seeds"]["corners"], plan["release"]) for tc, d in conditions.items()}
    share = contributions(est, pools, integrals, exposure, plan, conditions)
    for tc, r in corner.items():
        result, reason = judge(tc, r)
        tests[f"TEST-4{tc[3:]}"] = {"result": result, "reason": reason, "tc": tc, "harm_in_A": {t: share[tc][t] for t in TIERS}, **r}
    back = regression(est, integrals, corner, conditions, plan, exposure)
    b = plan["scenarios"]["LS-01"]["b"]
    a = {c["tier"]: c["limit"] for c in plan["criteria"].values() if c["group"] == "pedestrian"}
    ridge = {t: share["TC-22"][t] * a[t] / b[t] for t in TIERS}
    if max(ridge.values()) > 0.1:
        tests["TEST-422"] |= {"result": "failed", "reason": "the ridge contributes more than a tenth of the budget of LS-01"}
    tests["TEST-422"]["share_of_budget"] = ridge
    if back.get("cap_removes_more_than_it_creates") is False:
        tests["TEST-407"] |= {"result": "failed", "reason": "the cap creates more harm than it removes"}
    tests["TEST-101"] = detection_per_combination(logs, est, pools, integrals, plan)
    late, wet = paired["latency_real"], paired["test"]["zebra crossing, wet"]["deceleration_percent"]
    upper = late["mean"] + 1.645 * late["sd"] / np.sqrt(late["runs"])
    tests["TEST-301"] = {"result": "passed" if upper <= T_SYS_MAX else "failed", "observed": {"mean_latency_s": late["mean"], "upper_95": upper, "sd": late["sd"]},
                         "criterion": "mean system time at most 0.5 s"}
    tests["TEST-302"] = {"result": "passed" if wet["passed"] and all(paired["wet_deceleration_in_the_twin"][ls]["applied"] for ls in ("LS-01", "LS-02")) else "failed",
                         "observed": {**wet, "twin": paired["wet_deceleration_in_the_twin"]}, "criterion": "the twin uses the value measured on wet markings", "not_executed": "friction on 50 crossings of the city"}
    seed = plan["seeds"]["corners"]
    tests["TEST-801"], tests["TEST-802"] = (time_to_collision(est, m, corner, seed, 1_000_000 if full else 100_000) for m in (("LS-01", "LS-02"), ("LS-03", "LS-04")))
    few = [tc for tc, r in corner.items() if len(r["points"]) < 3]
    tests["TEST-804"] = {"result": "failed" if few else "passed", "observed": {tc: len(r["points"]) for tc, r in corner.items()}}
    tests["TEST-805"] = {"result": "passed" if paired["passed"] else "failed", "observed": "EV-credibility, paired runs"}
    over = [f"{ls} {t}" for ls in est for t in TIERS if exposure["scenarios"][ls]["rate"] * integrals[ls][est[ls].best].q[f"p_{t}"] > plan["scenarios"][ls]["limit"][t]]
    tests["TEST-901"] = {**back, "scenarios_over_condition_2": over, "result": "failed" if over else back["result"]}
    groups = named_groups(est, pools, integrals, exposure)
    out = {"tests": dict(sorted(tests.items())), "contributions_in_A": share, "groups": groups, "groups_above_3_times": [k for k, v in groups.items() if max(v.values()) > 3],
           "read_with_care": "TEST-401 to TEST-422 are judged on median runs, in which partner and RX-1 rarely meet; R1.0 passes nearly all of them. C-1.3 rests on condition (2), not on them"}
    contrasts = interactions(est, seed) if full else {}
    return out | {"interactions": contrasts, "new_conditions": new_conditions(est, contrasts, conditions, plan)}
