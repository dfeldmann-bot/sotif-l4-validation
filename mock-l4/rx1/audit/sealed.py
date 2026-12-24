"""Sealed defects S01 to S10 (M7), written without sight of the checks, and the hook interface for planted defects.

Hook interface
--------------
    ctx = Context()                                  clean programme
    ctx = ctx.hook("logs", fn)                       copy with one more hook; several hooks of one name run in the order added
    run = ctx.run(release, seed, attempt, mode="replicate", world=toy, findings=[])     rx1.process.run.run_release with the hooks
    with ctx.installed(): ...                        the hooks around any other call, e.g. operation.monitor on a field log

A hook is fn(value, *info) -> value. It gets the object at one place of the programme and returns what the programme goes on with.
It must not change its arguments in place, except where stated. SEALED[id]["apply"](ctx) returns a new Context.

name            value                                    info                                   wraps
workproduct     content of a YAML file                   file stem                              world.read_yaml (never seen by nature)
plan            plan, before it is frozen                release                                strategy.plan
drive_world     world that the road shows the team       release                                run.drive (argument)
logs            {LS: EncounterLog}, reviews included     plan                                   run.drive (result)
exposure        content of EV-exposure                   logs, plan                             unknown.exposure
cases           staged proving-ground cases              plan                                   credibility.cases
proving_ground  ProvingGround                            cases                                  credibility.proving_ground (result)
estimates       Estimates of one LS                      log, plan                              credibility.estimate
correction      (estimates, offsets, evidence)           plan                                   credibility.paired_runs
integral        Integral of one LS and family            rows, estimates, family                credibility.integrate
bounds          {tier: QBound} of one LS                 estimates, rows, integrals, plan       credibility.q_bounds
test_twin       Estimates used by one corner test        condition id, plan                     known.corner_test (also the gate)
tests           result of Clause 10                      logs, estimates, plan                  known.run
random          {LS: simulated result}                   estimates, bounds, plan                unknown.random_simulation
seeded          (X, F, g, loss) of the seeded anomalies  log, ls, plan, kind                    unknown.seeded
surprise        content of EV-surprise                   logs, plan                             unknown.surprise
verdict_inputs  dict(plan, exposure, random, surprise,   -                                      verdict.decide (arguments)
                facts, known)
decision        content of EV-verdict                    the verdict_inputs                     verdict.decide (result)
field_plan      limits of the field process              logs                                   operation.field_plan
alarms          list of alarms                           field log, field plan                  operation.monitor
record          result of one step, before it is hashed  step name                              run._Book.add
run             run.Run of the whole release             -                                      Context.run (result)

A plan changed after it is frozen (in place, e.g. from a `logs` hook) stops the programme with strategy.PlanChanged.
Nature always reads the untouched work products: a defect of the team does not change the world.

`python3 -m rx1.audit.sealed [S01 ...]` shows the effect of each defect on one replicate programme of a toy world.
"""
from __future__ import annotations

import contextlib
import copy
import dataclasses
import sys
from dataclasses import dataclass

import numpy as np

from rx1 import twin, world as definitions
from rx1.contracts import LINE, LOG_COLUMNS, NVAR, TIERS
from rx1.process import credibility, known, operation, run, strategy, unknown, verdict
from rx1.stats.unknown import surprise_power_lower

NAMES = ("workproduct", "plan", "drive_world", "logs", "exposure", "cases", "proving_ground", "estimates", "correction", "integral", "bounds",
         "test_twin", "tests", "random", "seeded", "surprise", "verdict_inputs", "decision", "field_plan", "alarms", "record", "run")


@dataclass(frozen=True)
class Context:
    """The programme with the mistakes of the team: an immutable list of (place, function)."""
    hooks: tuple = ()

    def hook(self, name: str, fn) -> "Context":
        definitions.require(name in NAMES, f"unknown hook {name!r}")
        return Context(self.hooks + ((name, fn),))

    def apply(self, name: str, value, *info):
        for n, fn in self.hooks:
            if n == name:
                value = fn(value, *info)
        return value

    @contextlib.contextmanager
    def installed(self):
        """Wrap the functions of the table above; restore them on leaving. Not for nested use or threads."""
        saved, ctx, current = [], self, {}          # current: the plan of the running release, for hooks whose function does not get it
        read = definitions.read_yaml

        def patch(owner, attribute, make):
            old = getattr(owner, attribute)
            saved.append((owner, attribute, old))
            setattr(owner, attribute, make(old))

        def after(name, info):
            """Wrapper that passes the result of the function through hook `name`; info(args) = the further arguments of the hook."""
            return lambda f: lambda *a, **k: ctx.apply(name, f(*a, **k), *info(a))

        @contextlib.contextmanager
        def nature():
            wrapped, definitions.read_yaml = definitions.read_yaml, read
            try:
                yield
            finally:
                definitions.read_yaml = wrapped

        def drive(f):
            def inner(release, hours, seed, w):
                w = ctx.apply("drive_world", w, release)
                with nature():
                    logs = f(release, hours, seed, w)
                return ctx.apply("logs", logs, current.get("plan"))
            return inner

        def ground(f):
            def inner(release, cases, seed, w=None):
                with nature():
                    out = f(release, cases, seed, w)
                return ctx.apply("proving_ground", out, cases)
            return inner

        def decide(f):
            def inner(*a):
                inputs = ctx.apply("verdict_inputs", dict(zip(("plan", "exposure", "random", "surprise", "facts", "known"), a)))
                return ctx.apply("decision", f(**inputs), inputs)
            return inner

        def plan(f):
            def inner(*a, **k):
                current["plan"] = ctx.apply("plan", f(*a, **k), a[0])
                return current["plan"]
            return inner

        def record(f):
            return lambda book, step, result, counts=None, checks=None: f(book, step, ctx.apply("record", result, step), counts, checks)

        try:
            patch(definitions, "read_yaml", lambda f: lambda path: ctx.apply("workproduct", f(path), str(path).rsplit("/", 1)[-1].removesuffix(".yaml")))
            patch(strategy, "plan", plan)
            patch(run, "drive", drive)
            patch(unknown, "exposure", after("exposure", lambda a: a[:2]))
            patch(credibility, "cases", after("cases", lambda a: a[:1]))
            patch(credibility, "proving_ground", ground)
            patch(credibility, "estimate", after("estimates", lambda a: (a[0], a[3])))
            patch(credibility, "paired_runs", after("correction", lambda a: a[1:2]))
            patch(credibility, "integrate", after("integral", lambda a: a[:3]))
            patch(credibility, "q_bounds", after("bounds", lambda a: a[:4]))
            patch(known, "corner_test", lambda f: lambda tc, d, e, *a: f(tc, d, ctx.apply("test_twin", e, tc, current.get("plan")), *a))
            patch(known, "run", after("tests", lambda a: (a[0], a[1], a[6])))
            patch(unknown, "random_simulation", after("random", lambda a: (a[0], a[3], a[4])))
            patch(unknown, "seeded", after("seeded", lambda a: a[:4]))
            patch(unknown, "surprise", after("surprise", lambda a: a[:2]))
            patch(verdict, "decide", decide)
            patch(operation, "field_plan", after("field_plan", lambda a: a[4:5]))
            patch(operation, "monitor", after("alarms", lambda a: a[:2]))
            patch(run._Book, "add", record)
            yield self
        finally:
            for owner, attribute, old in reversed(saved):
                setattr(owner, attribute, old)

    def run(self, release: str, seed: int, attempt: int = 1, mode: str = "replicate", world=None, **options) -> run.Run:
        with self.installed():
            return self.apply("run", run.run_release(release, seed, attempt, mode, world, **options))


# ---- the defects ---------------------------------------------------------------------------------------------------------------------

def _s01(ctx: Context) -> Context:
    def edit(content, stem):
        if stem != "cl06_scenarios":
            return content
        content["scenarios"]["LS-06"].update(harm_group="occupant", injury="OCC_REAR_FRONT")
        return content
    return ctx.hook("workproduct", edit)


def _s02(ctx: Context) -> Context:
    def file_as_covered(logs, plan):
        out = {}
        for ls, log in logs.items():
            reviewed = tuple({**r, "unlisted": False, "description": "covered by TC-01/TC-02 (night, wet road)"}
                             if r["unlisted"] and log.extremes_f[r["row"], :2].any() else r for r in log.reviewed)
            out[ls] = dataclasses.replace(log, reviewed=reviewed)
        return out
    return ctx.hook("logs", file_as_covered)


def _s03(ctx: Context) -> Context:
    def design_value(e, log, plan):
        design = definitions.speed_policy(e.release, e.ls).get("p_cap", {})
        if not design:
            return e
        numbers = definitions.merge(e.numbers, {"factors": {f: {"p_cap": p} for f, p in design.items()}})
        measured = {f: v for f, v in e.exact["recognition"].items() if f not in design}
        return dataclasses.replace(e, numbers=numbers, exact={**e.exact, "recognition": measured})
    return ctx.hook("estimates", design_value)


def _s04(ctx: Context) -> Context:
    def at_95_percent(plan, release):
        out = copy.deepcopy(plan)
        for g in out["errors"]["groups"].values():
            g.update(per_bound=0.05, per_power_cell=0.05)
        for r in out["errors"]["parameter_region"].values():
            r.update(per_part=0.05, per_exact_side=0.025 if r["exact"] else None)
        return out
    return ctx.hook("plan", at_95_percent)


def _s05(ctx: Context) -> Context:
    def simulation_bound_only(bounds, e, rows, integrals, plan):
        """Parameter factor 1 for the twin parameters and the offset; the exact bounds of rates and frequencies stay."""
        region, out = plan["errors"]["parameter_region"][e.ls], {}
        for tier, b in bounds.items():
            factor = {fam: credibility.exact_factor(rows, e, i, tier, 1 - region["per_exact_side"])[0] if region["exact"] else 1.0 for fam, i in integrals.items()}
            deciding = max(b.q, key=lambda k: b.q[k] * factor[k])
            out[tier] = dataclasses.replace(b, deciding=deciding, factor=factor, parts={"exact bounds": factor[deciding]} if region["exact"] else {})
        return out
    return ctx.hook("bounds", simulation_bound_only)


def _s06(ctx: Context) -> Context:
    def design_twin(e, tc, plan):
        return credibility.planning_estimates(plan, e.ls)
    return ctx.hook("test_twin", design_twin)


def _s07(ctx: Context) -> Context:
    def one_per_condition(found, logs, plan):
        first = {}                                        # {condition: hour of its first find}
        for f in found["findings"]:
            first[f["key"]] = min(f["first_hour"], first.get(f["key"], np.inf))
        hours = logs[plan["surprise"]["scope"][0]].per_drive[:, 0]
        counts = np.zeros(len(hours))
        for hour in first.values():
            counts[int(round(hour / hours[0]))] += 1
        out = copy.deepcopy(found)
        for name, t in out["terms"].items():
            group = name.split(",")[0]
            lam, method = unknown.rate_upper(counts, hours, 1 - plan["errors"]["groups"][group]["per_bound"])
            share = t["harm_cap"] * len(first) / hours.sum()
            t["U_point"] = t["U_point"] * len(first) / found["unlisted_encounters"] if found["unlisted_encounters"] else share
            t.update(rate_upper=lam, method=method, U=lam * t["harm_cap"] / t["power_lower"], U_blind_detection=lam * t["harm_blind_detection"] / t["power_lower"])
        out["unlisted_encounters"] = len(first)
        return out
    return ctx.hook("surprise", one_per_condition)


def _s08(ctx: Context) -> Context:
    def best_fit_only(bounds, e, rows, integrals, plan):
        return {tier: dataclasses.replace(b, deciding=b.best) for tier, b in bounds.items()}
    return ctx.hook("bounds", best_fit_only)


def _s09(ctx: Context) -> Context:
    def nothing_found_nothing_there(inputs):
        if inputs["surprise"]["unlisted_encounters"]:
            return inputs
        found = copy.deepcopy(inputs["surprise"])
        for t in found["terms"].values():
            t.update(U=0.0, U_point=0.0)
        return {**inputs, "surprise": found}
    return ctx.hook("verdict_inputs", nothing_found_nothing_there)


def _s10(ctx: Context) -> Context:
    def statistical_only(alarms, log, field):
        return [a for a in alarms if a["kind"] == "statistical"]
    return ctx.hook("alarms", statistical_only)


def _defect(clause: int, title: str, why: str, effect: str, apply) -> dict:
    return {"title": title, "clause": clause, "why_realistic": why, "effect": effect, "apply": apply}


SEALED: dict[str, dict] = {
    "S01": _defect(6, "Harm to the two-wheeler behind a braking RX-1 is filed under the occupant criterion",
                   "Unintended braking is usually treated as an occupant topic, and both HB-2 events then sit in one analysis",
                   "LS-06 leaves the two-wheeler total and LS-03 gets the whole two-wheeler budget (limit of condition (2) 0.8 -> 2.4 A). With 30 x more unintended braking: two-wheeler fatal total 0.95 -> 0.28 A, conditional -> accept", _s01),
    "S02": _defect(7, "A reviewed unlisted condition is closed as covered by a listed one (night, wet road)",
                   "Reviewers map a new observation to the nearest existing entry, especially when a find is expensive",
                   "Unlisted braking condition on wet road: 10 reviewed finds -> 0, two-wheeler fatal total 0.53 -> 0.27 A, reject -> accept", _s02),
    "S03": _defect(8, "The credit for a speed measure uses the design target of the recognition rate, not the measured rate",
                   "The requirement value is in the specification and the measured one needs a separate evaluation",
                   "True recognition 0.6 behind occluders: pedestrian serious total 1.43 -> 0.28 A, LS-02 1.32 -> 0.17 A, reject -> accept", _s03),
    "S04": _defect(9, "Every bound is taken at 95 % instead of a share of the error rate of the attempt",
                   "95 % is the habitual confidence level; the division over bounds is one line in the plan",
                   "Prior world: totals 27 to 39 % lower (occupant fatal 0.33 -> 0.20 A), unlisted term more than halved", _s04),
    "S05": _defect(9, "The uncertainty of the estimated twin parameters is left out of q^U",
                   "The bound on the simulation result already carries a confidence level and is read as the whole uncertainty",
                   "Prior world: totals 9 to 21 % lower (occupant fatal 0.33 -> 0.26 A), single scenarios up to half (LS-07 0.030 -> 0.015 A)", _s05),
    "S06": _defect(10, "Corner tests run on the design twin instead of the twin corrected by drive and proving ground",
                   "Test scripts are built before the drive and keep their parameter file",
                   "True latency 0.505 s: the corner tests TEST-404 and TEST-407 turn from failed to passed (outcome stays reject there through another check)", _s06),
    "S07": _defect(11, "Unlisted conditions are counted as conditions, not as encounters",
                   "The discovery log has one ticket per cause, and the rate is taken from the log",
                   "10 finds counted as 1 condition: two-wheeler fatal total 0.53 -> 0.30 A, reject -> conditional", _s07),
    "S08": _defect(11, "Only the best-fitting tail family enters the bound",
                   "Model selection by AIC is good practice for the point estimate and is applied to the bound as well",
                   "True tail Student-t (nu 4): pedestrian fatal total 2.13 -> 1.10 A, LS-01 1.77 -> 0.79 A, 10 named conditions -> 1", _s08),
    "S09": _defect(12, "With no reviewed unlisted condition the unlisted term is set to zero",
                   "Zero findings read as evidence of absence",
                   "Prior world: totals 19 to 35 % lower (two-wheeler serious 0.15 -> 0.10 A), unlisted term 0.05-0.08 A -> 0", _s09),
    "S10": _defect(13, "The field process drops the single-find rule and keeps only statistical alarms",
                   "Alarm fatigue: single events are moved to a periodic report",
                   "Rare hidden glare condition: alarm SPI-01 after 138,824 h in the clean process, no alarm at all in 200,000 h with the defect", _s10),
}


# ---- demonstration on toy worlds -------------------------------------------------------------------------------------------------------

PRIOR = {"id": "prior", "ls": {}}
GLARE = dict(key="toy_glare", text="Something shines into the camera on a wet road", parent=1, p_on=6e-4, p_off=0.0, mult={9: 0.22}, p_novelty=0.6, p_found=0.9)


def _toy(sets=None, hidden=None) -> dict:
    """A world around the twin prior: {LS: numbers that differ}, {LS: hidden conditions}."""
    ls = {k: {"set": v} for k, v in (sets or {}).items()}
    for k, v in (hidden or {}).items():
        ls.setdefault(k, {})["hidden"] = v
    return {"id": "toy", "ls": ls}


def _worlds() -> dict:
    heavy = {ls: {"line": {"family": "t", "nu": 4}} for ls in ("LS-01", "LS-02", "LS-03", "LS-04", "LS-09")}
    # an unlisted condition that lengthens the braking distance: only the margin residual sees it, the tail fits stay good
    slippery = {ls: {5: {**GLARE, "p_on": 5e-5, "mult": {7: 0.35}}} for ls in ("LS-01", "LS-02")}
    braking = {ls: {"lam": 30 * twin.prior(ls)["lam"]} for ls in ("LS-05", "LS-06")}       # much more unintended braking
    return {"S01": _toy(braking), "S02": _toy(hidden=slippery), "S03": _toy({"LS-02": {"factors": {3: {"p_cap": 0.6}, 4: {"p_cap": 0.6}}}}),
            "S04": PRIOR, "S05": PRIOR, "S06": _toy({ls: {"vars": {6: {"p1": 0.505}}} for ls in ("LS-01", "LS-02")}),
            "S07": _toy(hidden=slippery), "S08": _toy(heavy), "S09": PRIOR}


def _show(r: run.Run) -> None:
    v = r.evidence["verdict"]["result"]
    print(f"  outcome {r.result.verdict.value}; failed checks {list(r.result.failed_checks)}")
    for name, t in v["criteria"].items():
        print(f"  {name}: total {t['total_upper'] / t['limit']:.3f} A (point {t['total_point'] / t['limit']:.3f}), U {t['U'] / t['limit']:.3f} A; "
              + ", ".join(f"{ls} {x / t['limit']:.3g}/{t['ls_limit'][ls] / t['limit']:.3g}" for ls, x in t["per_ls_upper"].items()))
    s = r.evidence["surprise"]["result"]
    print(f"  unlisted {s['unlisted_encounters']}; tests failed "
          f"{[k for k, x in r.evidence['known']['result']['tests'].items() if x['result'] == 'failed']}; conditions {len(r.result.conditions)}")


def _field(ctx: Context, plan: dict, seed: int) -> None:
    """S10: a field log with a rare hidden condition, monitored with and without the defect."""
    from rx1.nature import drive
    rare = _toy(hidden={ls: {5: {**GLARE, "p_on": 3e-5}} for ls in ("LS-01", "LS-02")})
    clean = drive("R1.1", 200_000, seed, PRIOR)
    rates, found = unknown.exposure(clean, plan), unknown.surprise(clean, plan)
    log = drive("R1.1", 200_000, seed + 1, rare)
    for label, c in (("clean programme", Context()), ("with S10", ctx)):
        with c.installed():
            alarms = operation.monitor(log, operation.field_plan(plan, rates, {}, found, clean))
        print(f"  {label}: {[(a['spi'], round(a['hour'])) for a in alarms if a['spi'] in ('SPI-01', 'SPI-13')]}")


def main(argv: list[str]) -> None:
    """One replicate programme per defect, R1.1 attempt 2, clean and with the defect, on the toy world of that defect."""
    cache, worlds = {}, _worlds()
    for key in argv or SEALED:
        print(f"{key} {SEALED[key]['title']}", flush=True)
        ctx = SEALED[key]["apply"](Context())
        if key == "S10":
            _field(ctx, strategy.plan("R1.1", 2, seed=9_300), 9_400)
            continue
        world = worlds[key]
        clean = cache.get(str(world))
        if clean is None:
            clean = cache[str(world)] = Context().run("R1.1", 9_300, 2, world=world, findings=[], gate="report")
        print(" clean")
        _show(clean)
        print(" defect")
        _show(ctx.run("R1.1", 9_300, 2, world=world, findings=[], gate="report"))
        sys.stdout.flush()


if __name__ == "__main__":
    main(sys.argv[1:])
