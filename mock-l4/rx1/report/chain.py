"""site/index.html: the claim of the process against the truth, then the way from Clause 5 to 13, scorecard and limits."""
from __future__ import annotations

import math
import re
from html import escape

import numpy as np

from rx1 import kernels_ref
from rx1.contracts import Injury
from rx1.report import data as D
from rx1.report.html import Page, curves, document, dots, figure, icon, link, mark, place, prose, show, span, table, two_sizes
from rx1.report.tex import mathml
from rx1.report.verdicts import OC, STATUS, audit, closed_picture, count_text, headline, no_yes, scorecard, size_text, value_text

NAME = {"R1.0": "first candidate", "R1.1": "slower at hidden places and on wet crossings", "R1.2": "slower for what the drive found"}
GROUP = {"pedestrian": "Pedestrian", "two_wheeler": "Two-wheeler", "occupant": "Occupant"}
LS = {"LS-01": "pedestrian in clear view", "LS-02": "hidden pedestrian", "LS-03": "cyclist, right turn", "LS-04": "left turn", "LS-05": "car behind", "LS-06": "rider behind",
      "LS-07": "false start at a crossing", "LS-08": "leaving the path", "LS-09": "queue end", "LS-10": "standing in the lane"}
FAMILY = {"normal": "Normal", "t": "Student-t", "gpd": "Pareto tail"}
HB, TC, MEASURES, STRATEGY, FIELD = (D.wp(f) for f in ("cl06_hazards", "cl07_triggers", "cl08_measures", "cl09_strategy", "cl13_operation"))
K1 = "mock-l4/rx1/kernels_ref.py"


# Numbers that stand in the text of a file: name -> (file, pattern; the first group is the number).
STATED = {
    "scale": ("mock-l4/rx1/contracts.py", r"SCALE = ([\d.]+)"),
    "hours": (D.SPEC, r"with ([\d,]+) h the fatal criteria"),
    "only because of contact": (D.LEDGER, r"Before, (\d+) % of the collisions"),
    "LS-02 before": (D.LEDGER, r"LS-02 0.8/h [(]were [\d.]+ and ([\d.]+)"),
    "LS-02 after": (D.LEDGER, r"LS-02 ([\d.]+)/h [(]were"),
    "critical findings": (D.LEDGER, r"(\d+) critical, \d+ major, \d+ minor findings"),
    "products not accepted": (D.LEDGER, r"(\d+) of \d+ work products not accepted"),
    "products": (D.LEDGER, r"\d+ of (\d+) work products not accepted"),
    "seeds found, from": (D.LEDGER, r"only (\d+) to \d+ % of the seeded"),
    "seeds found, to": (D.LEDGER, r"only \d+ to (\d+) % of the seeded"),
    "few cases": (D.LEDGER, r"Before, (\d+) encounters in one scenario"),
    "cases needed": (D.LEDGER, r"needs (\d+) encounters in the next drive"),
    "contacts removed": (TC, r"removed collisions in ([\d.]+) %"),
    "contacts created": (TC, r"created new ones in ([\d.]+) %"),
    "days to review": (FIELD, r"examined within (\d+) days"),
    "stop inside, from": (D.SPEC, r"rise by a factor between ([\d.]+) and"),
    "stop inside, to": (D.SPEC, r"rise by a factor between [\d.]+ and ([\d.]+)"),
    "blind, from": (D.SPEC, r"exceeds it, by a factor of (\d+) to"),
    "blind, to": (D.SPEC, r"exceeds it, by a factor of \d+ to (\d+)"),
    "total limit": (D.SPEC, r"\+ U_s <= ([\d.]+) \* A_s"),
    "reserve": (D.SPEC, r"U_s <= ([\d.]+) \* A_s \(2\)"),
    "factor": (D.SPEC, r"q_k,s\^U <= (\d+) \* b_k,s"),
    "share": (D.SPEC, r"b_k,s = ([\d.]+)·A_s"),
}


def stated(name: str) -> D.Num:
    return D.found(*STATED[name])


def ratio(release: str, ac: str, kind: str) -> D.Num:
    """Risk of one criterion in units of its limit A; kind: truth, estimate or bound."""
    return (D.true_risk(release, ac) if kind == "truth" else D.claim(release, ac)[kind]) / D.limit(ac)


def worst(release: str, kind: str = "truth") -> D.Num:
    """The largest ratio to the limit over the six criteria."""
    return max((ratio(release, ac, kind) for ac in D.criteria()), key=lambda x: x.value)


def last_driven() -> str | None:
    return max((r for r in D.RELEASES if D.status(r) == "driven"), default=None)


def first_driven() -> str | None:
    """The release that met the hidden conditions unprepared: its evidence tells more than that of the later ones."""
    return min((r for r in D.RELEASES if D.status(r) == "driven"), default=None)


def outcome(release: str) -> str:
    return D.entry(D.evidence(release, "verdict"), "result", "outcome") if D.status(release) != "open" else "open"


def judged(release: str) -> tuple[str, str]:
    """(kind of icon, words): the decision compared with the truth."""
    unsafe = worst(release).value > 1
    return {("reject", True): ("yes", "right"), ("accept", False): ("yes", "right"), ("accept", True): ("no", "wrong: unsafe release accepted"),
            ("reject", False): ("no", "wrong: safe release rejected"), ("conditional", True): ("yes", "right not to accept"),
            ("conditional", False): ("none", "safe, but not accepted")}.get((outcome(release), unsafe), ("open", "open"))


def hours() -> D.Num:
    return D.num(D.evidence("R1.1", "plan"), "result", "plan", "hours") if D.status("R1.1") != "open" else stated("hours")


# ---- first screen ------------------------------------------------------------------------------------------------

def answer(p: Page) -> str:
    """Two sentences: what RX-1 is, and whether the decisions are right."""
    done = [r for r in D.RELEASES if D.status(r) != "open"]
    if not done:
        return '<p class="answer">No release has been decided yet.</p>'
    kinds = {r: judged(r)[0] for r in done}
    wrong, held = [r for r, k in kinds.items() if k == "no"], [r for r, k in kinds.items() if k == "none"]
    if wrong:
        said = "Not every decision is right (" + "; ".join(f"{r}: {judged(r)[1]}" for r in wrong + held) + ")."
    elif held:
        said = f"Its safety process accepted no unsafe release, but not the safe {' and '.join(held)} either."
    else:
        said = "All decisions of its safety process are right."
    left = [r for r in D.RELEASES if r not in done]
    return f'<p class="answer">RX-1 is an invented robotaxi whose true risk is known, but not to its safety process. {said}{" Still being computed: " + ", ".join(left) + "." if left else ""}</p>'


def decisions(p: Page) -> str:
    rows = ""
    for r in D.RELEASES:
        kind, word = judged(r)
        said = {"reject": "rejected", "accept": "accepted", "conditional": "conditional", "open": "not computed yet"}[outcome(r)]
        driven = {"gate": "0 h driven", "driven": f"{p.n(hours(), ',')} h driven", "open": ""}[D.status(r)]
        if r == "R1.2" and outcome(r) == "conditional":
            said = '<a href="#why">conditional</a>'
        safe = "above the limit" if worst(r).value > 1 else "below the limit"
        rows += (f'<tr><th scope="row">{r}<small>{NAME[r]}</small></th><td>{said}<small>{driven}</small></td>'
                 f'<td><i class="m truth inl"></i> {p.n(worst(r))}<small>{safe}</small></td><td>{icon(kind, word)}</td></tr>')
    return ('<table class="dec"><thead><tr><th scope="col">Release</th><th scope="col">The process says</th><th scope="col">True risk ÷ limit</th><th scope="col">Decision</th></tr></thead>'
            f"<tbody>{rows}</tbody></table>")


def why_conditional(p: Page) -> str:
    """The open condition behind the verdict of R1.2, and the two doubts that stand beside it (AS-02 with ruling R-15, DF-05)."""
    file = D.evidence("R1.2", "verdict")
    if D.status("R1.2") != "driven" or outcome("R1.2") != "conditional":
        return ""
    result, crit = D.entry(file, "result"), (file, "result", "criteria")
    if len(result["conditions"]) == 1 and result["conditions"][0].startswith("TEST-101") and not result["failed_checks"]:
        few, share, most = (D.found(file, rx) for rx in (r"fewer than (\d+) rows", r"rows carry (\d+)% of q", r"of q in LS-01, limit (\d+)%"))
        cause = (f"One condition is open (TEST-101): {p.n(share, ',')} % of the harm in LS-01 rests on combinations that were met fewer than {p.n(few, ',')} times, and {p.n(most, ',')} % are allowed. No check failed.")
    else:
        cause = prose("; ".join([*result["conditions"], *result["failed_checks"]]))
    total_ = lambda ac, extra: (D.num(*crit, ac, "total_upper") - D.num(*crit, ac, "U") + D.num(*crit, ac, extra)) / D.num(*crit, ac, "limit")
    both = lambda ac: D.num(*crit, ac, "total_upper_if_recognition_fails_with_detection") / D.num(*crit, ac, "limit")
    ac, other = "AC-ped-fatal", "AC-ped-serious"
    values = [("whole bound in the verdict", D.num(*crit, ac, "total_upper") / D.num(*crit, ac, "limit")), ('if a hidden condition blinds detection <span class="nb">(AS-02)</span>', total_(ac, "U_blind_detection")),
              ('if recognition fails together with detection <span class="nb">(DF-05)</span>', both(ac))]
    top, hi = stated("total limit"), max(4, math.ceil(max(x.value for _, x in values)))
    p.use(top)
    chart = dots([(name, mark("bound", place(x.value, 0, hi, False), p.ref(x), p.label + " A")) for name, x in values], 0, hi, [(t, str(t)) for t in range(hi + 1)],
                 "fatal harm to pedestrians, whole bound in units of A", [(top.value, f"at most {show(top.value)}")], log=False)
    broke = any(a["spi"] == "SPI-13" for a in D.entry(D.evidence("R1.1", "operation"), "result", "alarms_on_the_drive"))
    part = [D.num(*crit, ac, k) / D.num(*crit, ac, "limit") for k in ("U", "U_blind_detection")]
    note = f'With AS-02 the whole bound rises from {p.n(values[0][1])} to {p.n(values[1][1])} A, its part for unlisted conditions alone from {p.n(part[0], ".2")} to {p.n(part[1], ".2")} A. For serious harm the last value is {p.n(both(other))} A.{" AS-02 broke once, in the drive of R1.1" if broke else ""} ({RULING}, R-15).'
    return f'<div class="reason" id="why"><p><b>Why R1.2 is only conditional.</b> {cause}</p>{figure("Two doubts stand beside the verdict. They did not cause it", chart, note)}</div>'


def scale_notice(p: Page) -> str:
    """What the reader has to know before he believes anything: three short facts."""
    s = stated("scale")
    real = hours() * s / 1e6
    facts = [("Invented, and " + p.n(s, ",") + " times too frequent", f"The {p.n(hours(), ',')} h of driving stand for {p.n(real, ',')} million h in reality. Nobody drives that before a release."),
             ("The world mirrors the simulator", "Both use the same equations. Only parameters and hidden conditions differ. So right verdicts show that the statistics are consistent, not that the approach finds what a real team did not think of."),
             ("No human assessor", "Authors, reviewers and auditors were AI agents.")]
    return '<aside class="scale">' + "".join(f"<div><h3>{a}</h3><p>{b}</p></div>" for a, b in facts) + "</aside>"


INKS = ('<ul class="key"><li><i class="m est"></i> best estimate of the team</li><li><i class="m bound"></i> upper bound of the team</li>'
        '<li><i class="m truth"></i> truth, seen only by the audit</li><li><i class="limit"></i> limit</li></ul>')
AXIS = [(0.01, "0.01"), (0.1, "0.1"), (1, "1"), (10, "10")]


def above(release: str) -> list[str]:
    """Criteria whose best estimate lies above the largest total that the rule allows."""
    return [ac for ac in D.criteria() if ratio(release, ac, "estimate").value > stated("total limit").value]


def rejected_by(p: Page, release: str) -> str:
    """Everything that rejects a driven release; each of it is enough alone (SPEC, outcome `reject`)."""
    failed, high = D.entry(D.evidence(release, "verdict"), "result", "failed_checks"), above(release)
    why = [f"the best estimate is above {show(stated('total limit').value)} A in {len(high)} of {len(D.criteria())} criteria"] * bool(high)
    why += ["no tail model fits in " + " and ".join(unfit(release)) if c == "At least one tail family fits" else f"the check “{escape(c)}” failed" for c in failed]
    many = {1: "One thing rejects", 2: "Two things reject"}.get(len(why), f"{len(why)} things reject")
    return f"<b>{many} {release}{', and each alone is enough' if len(why) > 1 else ''}:</b> {', and '.join(why)}."


def claims(p: Page) -> str:
    """Claim against truth, one panel per release."""
    lo, hi, tabs, panels = 0.01, 40, "", ""
    start = last_driven() or "R1.0"
    for r in D.RELEASES:
        rows, cells = [], []
        kind = D.status(r)
        for ac, c in D.criteria().items():
            what = f'{GROUP[c["harm_group"]]}, {c["tier"]}'
            have = D.claim(r, ac)
            t = ratio(r, ac, "truth")
            at = {k: place(ratio(r, ac, k).value, lo, hi) for k in have}
            marks = (span("", at["estimate"], at["bound"]) if "bound" in at else "") + "".join(
                mark({"estimate": "est", "bound": "bound"}[k], at[k], p.ref(ratio(r, ac, k)) + f' data-what="{ {"estimate": "best estimate", "bound": "upper bound"}[k]}, in units of A"') for k in have)
            rows.append((what, marks + mark("truth", place(t.value, lo, hi), p.ref(t) + ' data-what="truth, in units of A"')))
            cells.append([what, *(p.n(ratio(r, ac, k)) if k in have else "none" for k in ("estimate", "bound")), p.n(t), p.n(D.limit(ac), "e2")])
        if kind == "driven":
            title = f"{r}: the bounds of the team reach {p.n(worst(r, 'bound'))} times the limit, the truth {p.n(worst(r))} times"
            low = [ac for ac in D.criteria() if ratio(r, ac, "truth").value < 1 < ratio(r, ac, "bound").value]
            note = ("The bounds lie above the truth in all six criteria, as they should. " if all(ratio(r, ac, "bound").value >= ratio(r, ac, "truth").value for ac in D.criteria()) else "In at least one criterion the bound lies below the truth. ")
            met = {D.scenarios()[f["ls"]]["harm_group"] for f in D.entry(D.evidence(r, "surprise"), "result", "findings")}
            if outcome(r) == "reject":
                note = f"{rejected_by(p, r)} {note}"
            if low:
                broken = [c["harm_group"] for ac, c in D.criteria().items() if ratio(r, ac, "truth").value > 1]
                note += f"In truth only {len(broken)} of {len(D.criteria())} criteria are broken" + (", both for pedestrians. " if broken == ["pedestrian"] * 2 else ". ")
                note += "The other values are high, because the unlisted conditions were met by pedestrians only, but their one rate counts for every group." if met == {"pedestrian"} else ""
        elif kind == "gate":
            title = f"{r}: the first estimate is already {p.n(worst(r, 'estimate'))} times the limit, so nobody drives. The truth is {p.n(worst(r))} times"
            note = "There is no upper bound: the release stopped at the gate, on the numbers of the pilot alone. The estimate is too low, because the simulator sees too far and knows nothing of the hidden conditions."
        else:
            title, note = f"{r}: the claim is not computed yet. The true risk is {p.n(worst(r))} times the limit at most", "The truth is known to the audit from the start."
        chart = dots(rows, lo, hi, AXIS, "risk in units of the limit A, log scale", [(1, "limit A")])
        panels += f'<div id="claim-{r}" class="panel">{figure(title, INKS + chart, note)}{table(["Criterion", "Estimate", "Upper bound", "Truth", "Limit A, 1/h"], cells)}</div>'
        tabs += f'<button type="button" data-to="claim-{r}" aria-pressed="{str(r == start).lower()}">{r}</button>'
    return f'<div class="switch" data-switch="release" role="group" aria-label="Release">{tabs}</div>{panels}'


def safe_without_yes(p: Page) -> str:
    """The section on the power of the process, if the audit has measured it and the releases are decided."""
    if any(D.status(r) == "open" for r in D.RELEASES) or all(m["status"] == "not measured" for m in scorecard()):
        return ""
    tried = D.num(OC, "M6", "beside", "R1.2 of RX-1 as it is, full programmes", "programmes"), D.num(OC, "M6", "beside", "R1.2 of RX-1 as it is, full programmes", "accept", "count")
    words = {"R1.2": f": {tried[1].value:.0f} yes in {tried[0].value:.0f}"}
    return no_yes(p, {r: (worst(r), words.get(r, "")) for r in D.RELEASES}, stated("total limit"))


# ---- the steps ---------------------------------------------------------------------------------------------------

def step(p: Page, sid: str, clause: str, title: str, text: str, equation: str, fact: str, fig: str, wrong: str, caught: str, files: list[str], audit: str = "") -> str:
    """One step: what is done, one equation, the number of RX-1, one picture, what went wrong and what caught it."""
    math_ = f'<div class="formula">{mathml(equation, True)}</div>' if equation else ""
    return (f'<section class="step" id="{sid}"><header><p class="cl">Clause {clause}</p><h2>{title}</h2></header><div class="two"><div class="say">{text}{math_}<p class="fact">{fact}</p></div>'
            f'<div class="pic">{fig}</div></div><div class="err"><div><h3>What went wrong</h3>{wrong}</div><div><h3>What caught it</h3>{caught}</div></div>{audit}'
            f'<div class="foot"><p>Files: {", ".join(link(f, "/".join(f.split("/")[-2:]) if "/evidence/" in f else f.split("/")[-1]) for f in files)}</p>{p.sources()}</div></section>')


RULING = link(D.LEDGER, "ledger")


def clause5(p: Page) -> str:
    base = (D.wp("cl05_specification"), "performance_targets")
    tsys, dry, wet = p.use(D.num(*base, "system_time", "value")), p.use(D.num(*base, "planning_deceleration", "dry")), p.use(D.num(*base, "planning_deceleration", "wet"))
    need = lambda v, a: v / 3.6 * tsys + (v / 3.6) ** 2 / (2 * a)
    v = np.linspace(10, 50, 41)
    kmh, wet50, dry50 = (D.num(*base, "needed_detection_distance", 0, k) for k in ("speed_kmh", "wet_m", "dry_m"))
    points = [{"x": kmh.value, "y": q.value, "attr": p.ref(q) + ' data-what="metres"', "text": f"{q.value:g} m", "dx": 0, "dy": dy, "anchor": "middle"} for q, dy in ((wet50, -12), (dry50, 22))]
    draw = lambda size: curves([{"xy": [(x, need(x, wet)) for x in v], "cls": "a", "name": "wet road", "at": 24, "dx": -8, "dy": -10}, {"xy": [(x, need(x, dry)) for x in v], "cls": "b", "name": "dry road", "at": 27, "dx": 10, "dy": 22, "anchor": "start"}],
                               (10, 52), (0, 40), (10, 20, 30, 40, 50), (0, 10, 20, 30, 40), "speed, km/h", "needed distance, m", size, points)
    text = "<p>The specification says what RX-1 does, where it may drive, and how far it must see. The distance follows from speed, reaction time and grip.</p>"
    return step(p, "c5", "5", "RX-1 must see far enough to stop", text, r"D = v \, t_{sys} + \frac{v^2}{2a}",
                f"RX-1 at {p.n(kmh, ',')} km/h on a wet road needs {p.n(wet50)} m, on a dry road {p.n(dry50)} m.",
                figure("On a wet road the needed distance grows faster with speed", two_sizes(draw)),
                "<p>The specification itself had a gap. R1.0 chose its speed by the part of the lane that it could see. It did not ask who might stand hidden beside the lane.</p>",
                f"<p>The STPA of Clause 6 (unsafe control action UCA-02). The gap became two triggering conditions, TC-05 and TC-06, and later the gate of Clause 9 stopped R1.0 for it.</p>",
                [D.wp("cl05_specification"), D.wp("cl08_requirements")])


SITUATION = {"HE-1.1": "at a zebra crossing", "HE-1.2": "cyclist, right turn", "HE-1.3": "left turn", "HE-2.1": "car behind", "HE-2.2": "rider behind", "HE-3.1": "standing at a crossing", "HE-4.1": "oncoming traffic",
             "HE-5.1": "queue end", "HE-7.1": "traffic from behind"}


def clause6(p: Page) -> str:
    behaviours, events = D.entry(HB, "hazardous_behaviours"), D.entry(HB, "hazardous_events")
    by_event = {he: [ls for ls, d in D.scenarios().items() if d["he"] == he] for he in events}
    active, outside = D.num(HB, "hazardous_events", D.COUNT + " status=active"), D.num(HB, "hazardous_events", D.COUNT)
    risk = {}
    for he, e in events.items():
        if e["status"] == "active":
            ac = next(a for a, c in D.criteria().items() if c["harm_group"] == e["harm_group"] and c["tier"] == "serious")
            risk[he] = D.total(D.true_rate("R1.0", ls) * D.true_q("R1.0", ls, "serious") for ls in by_event[he]) / D.limit(ac)
    body = ""
    for hb, b in behaviours.items():
        cells = ""
        for g in GROUP:
            here = [he for he in risk if events[he]["hb"] == hb and events[he]["harm_group"] == g]
            cells += "<td>" + "".join(f'<span class="{"hot" if risk[he].value > 1 else ""}">{SITUATION[he]}<br><i class="m truth inl"></i> {p.n(risk[he], "2")}</span>' for he in here) + "</td>"
        if b["status"] != "active":
            cells = '<td colspan="3" class="soft">handed to functional safety (ISO 26262), with a reserve in each budget</td>'
        body += f'<tr><th scope="row">{escape(b["name"])}</th>{cells}</tr>'
    grid = f'<table class="grid"><thead><tr><td></td>{"".join(f"<th scope={chr(34)}col{chr(34)}>{g}</th>" for g in GROUP.values())}</tr></thead><tbody>{body}</tbody></table>'
    res = D.route_results()
    missed = {k: (D.num(D.ROUTES, "routes", res[f"hazards.{k}"], "numbers", "topics_missed", D.COUNT), D.num(D.ROUTES, "routes", res[f"hazards.{k}"], "numbers", "topics")) for k in ("hazop", "stpa")}
    top = max(risk, key=lambda h: risk[h].value)
    text = ("<p>A hazardous behaviour is something the vehicle does. It says nothing about the situation. Only behaviour and situation together make a hazardous event, and only an event has severity and a limit.</p>"
            "<p>HAZOP and STPA were both done, because each one misses something.</p>")
    return step(p, "c6", "6", f"{p.n(D.num(HB, 'hazardous_behaviours', D.COUNT), ',')} behaviours lead to {p.n(active, ',')} hazardous events", text, r"\text{event} = \text{behaviour} \times \text{situation}",
                f"Our HAZOP, by one author, missed {p.n(missed['hazop'][0], ',')} of the {p.n(missed['hazop'][1], ',')} topics that both found together, our STPA {p.n(missed['stpa'][0], ',')}. Another {p.n(outside - active, ',')} events are recorded and lie outside the claim.",
                figure(f"Almost all true risk of R1.0 sits in one event: a pedestrian {SITUATION[top]}", grid, f"Diamonds: true risk of serious harm in units of the limit of the column. “Does not yield” means here: in the path at any time from {p.n(D.num(HB, 'hazardous_behaviours', 'HB-1', 'threshold', 't'), ',')} s before the other arrives. "
                       f"The {link('docs/14-robotaxi-crosswalk-example.html', 'robotaxi example')} of the course adds a speed. Both are examples, not the definition."),
                f"<p>The first definition of “does not yield” contained the words “or contact”. In a left turn {p.n(stated('only because of contact'), ',')} % of the collisions were then hazardous only because they ended in contact. A behaviour must not contain its own outcome.</p>",
                f"<p>A separate reviewer who simulated every encounter model in small time steps ({RULING}, R-06). The process had no result yet.</p>", [HB, D.wp("cl06_scenarios")])


def budget_data(p: Page) -> dict:
    """Input of the budget widget: per group the scenarios with exposure, bound of the last driven release, limit A."""
    release = last_driven()
    out = {"release": release, "groups": {}}
    out |= {"share": p.use(stated("share")), "factor": p.use(stated("factor"))}
    for ac, c in D.criteria().items():
        if c["tier"] != "serious":
            continue
        out["groups"][c["harm_group"]] = {"A": p.use(D.limit(ac), "e2"), "ls": [
            {"id": ls, "name": LS[ls], "e": p.use(D.num(D.wp("cl06_scenarios"), "scenarios", ls, "e_k", "value")),
             "bound": p.use(D.num(D.evidence(release, "verdict"), "result", "criteria", ac, "per_ls_upper", ls), "e2") if release else None} for ls in D.members(ac)]}
    return out


def clause65(p: Page, data: dict) -> str:
    data["budget"] = budget_data(p)
    a = {c["harm_group"]: D.limit(ac) for ac, c in D.criteria().items() if c["tier"] == "serious"}
    per = {g: a[g] * stated("share") / D.total(D.num(D.wp("cl06_scenarios"), "scenarios", ls, "e_k", "value") for ls, d in D.scenarios().items() if d["harm_group"] == g) for g in GROUP}
    least, most = min(per, key=lambda g: per[g].value), max(per, key=lambda g: per[g].value)
    options = "".join(f'<button type="button" data-group="{g}" aria-pressed="{str(g == "pedestrian").lower()}">{n}</button>' for g, n in GROUP.items())
    widget = (f'<div class="switch" id="b-groups" role="group" aria-label="Road users">{options}</div><div id="b-rows"></div><p class="note" id="b-out" role="status"></p><button type="button" id="b-reset">Back to the values of RX-1</button>')
    text = ("<p>There are six criteria: serious and fatal harm, each for pedestrians, two-wheelers and occupants. Each limit is shared between the scenarios of its group, in proportion to how often people get into the situation. "
            f"So inside each group everybody gets the same protection per situation. The groups differ, because the limits are set per hour: {GROUP[most].lower()}s are allowed {p.n(per[most] / per[least], '2')} times the harm per situation of {GROUP[least].lower()}s, "
            f"{GROUP['pedestrian'].lower()}s {p.n(per['pedestrian'] / per[least], '2')} times. What a test costs never enters the rule.</p>")
    return step(p, "c65", "6.5 and 9", "Inside each group, everybody gets the same protection", text, rf"b_k = {show(stated('share').value)} \, A \, \frac{{e_k}}{{\sum_j e_j}}",
                f"Pedestrians, serious harm: A = {p.n(a['pedestrian'], 'e2')} per hour. A tenth is kept for unlisted conditions, a tenth for electronic faults.",
                figure("Try it: a more frequent situation gets more, and all the others get less", widget),
                f"<p>The encounter rates of two scenarios were changed after a first estimate of what is reachable: hidden pedestrians from {p.n(stated('LS-02 before'))} to {p.n(stated('LS-02 after'))} per hour. The rule stayed the same, its input did not.</p>",
                f"<p>Nothing caught it. It was declared: the ruling is on record ({RULING}, R-05), it was made before any result, and from the plan on every budget is hashed.</p>", [HB, D.wp("cl06_scenarios"), STRATEGY])


def clause7(p: Page) -> str:
    base = (D.evidence("R1.1", "known"), "result", "interactions", "IQ-03")
    try:
        c = {k: D.num(*base, k) for k in ("p00", "p10", "p01", "p11", "ratio")}
    except D.Missing:
        return waiting("c7", "7", "Two harmless conditions can be dangerous together")
    lo, hi = 1e-7, 1e-3
    rows = [(name, mark("solid", place(c[k].value, lo, hi), p.ref(c[k], "e2"), p.label)) for k, name in (("p00", "neither"), ("p10", "night"), ("p01", "low-contrast clothing"), ("p11", "both"))]
    chart = dots(rows, lo, hi, [(1e-7, "10⁻⁷"), (1e-6, "10⁻⁶"), (1e-5, "10⁻⁵"), (1e-4, "10⁻⁴"), (1e-3, "10⁻³")], "probability that RX-1 does not yield, per encounter, log scale")
    hidden = D.num(D.ROUTES, "routes", D.route_results()["hazards.hazop"], "numbers", "share_of_true_pedestrian_harm_from_hidden_conditions", "R1.1")
    n_hidden = D.num(D.ROUTES, "routes", D.route_results()["hazards.hazop"], "numbers", "hidden_conditions")
    finds = D.entry(D.evidence("R1.1", "surprise"), "result", "findings")
    text = ("<p>A triggering condition is a region inside a scenario, for example night together with clothing that is as bright as the background. To find dangerous pairs, both factors are switched on and off in the simulation while everything else stays the same.</p>")
    return step(p, "c7", "7", "Two harmless conditions can be dangerous together", text, r"\Delta = p_{11} - p_{10} - p_{01} + p_{00}",
                f"Night and low-contrast clothing together are {p.n(c['ratio'], '2')} times worse than the product of their single effects.",
                figure("Clear view: night alone and low-contrast clothing alone do little, both together do a lot", chart),
                f"<p>The lists were not complete. The world of RX-1 has {p.n(n_hidden, ',')} hidden conditions. Our list of sensor limits named none of them. HAZOP and STPA found the behaviour, but its cause is not their subject. In R1.1 the hidden conditions cause {p.n(hidden, '%2')} of the serious harm to pedestrians.</p>",
                f'<p>No analysis caught it. The drive of R1.1 found {len({f["key"] for f in finds})} of them: see <a href="#c11">Clause 11</a>.</p>', [TC, D.evidence("R1.1", "known"), D.ROUTES])


def presets(fixed: dict, v: float, cap: float, s0: float) -> list[dict]:
    """Two encounters from a grid, computed with the reference kernel. The first: the cap avoids the contact that is hardest without it. The second:
    RX-1 would have passed a second or more before the person, and under the cap there is a contact, here for the widest range of speeds."""
    y, t = (g.ravel() for g in np.meshgrid(np.arange(0.5, 10.1, 0.5), np.arange(0.5, 12.01, 0.1), indexing="ij"))

    def run(speed):
        X = np.column_stack([np.broadcast_to(k, len(y)) for k in (speed, s0, t, fixed["v_act"], fixed["W"], y, fixed["t_sys"], fixed["a"], fixed["age"], fixed["D"])]).astype(float)
        g, v_imp, _ = kernels_ref._k1_crossing(type("P", (), {"L_e": 0.0, "L_p": 0.0}), X)
        return g <= 0, np.sqrt(np.maximum(v_imp**2 - fixed["v_act"] ** 2, 0))

    (free, hardness), (capped, _) = run(v), run(cap)
    band = sum(run(k / 3.6)[0].astype(int) for k in range(7, math.floor(v * 3.6)))
    first, second = free & ~capped, ~free & capped & (t > s0 / v + 1.0)
    return [{"t_arr": round(float(t[i]), 1), "y_open": float(y[i])} for i in (int(np.argmax(np.where(first, hardness, -1))), int(np.argmax(np.where(second, band, -1))))]


def clause8(p: Page, data: dict) -> str:
    prior = lambda i: D.num(D.PRIOR, "ls", "LS-02", "vars", i, "p1")
    fixed = {name: p.use(prior(i)) for i, name in ((3, "v_act"), (4, "W"), (6, "t_sys"), (7, "a"), (8, "age"), (9, "D"))}
    caps = {k: D.num(D.RELEASE_FILE, "R1.1", "LS-02", "cap_f", i) for k, i in (("hidden", 3), ("wet", 1))}
    box = D.scenarios()["LS-02"]["variables"]
    v0, cap = round(prior(0).value * 3.6), round(caps["hidden"].value * 3.6)
    s0 = prior(1).value
    good, bad = presets(fixed, v0 / 3.6, cap / 3.6, s0)
    curve = kernels_ref.VRU_CURVES[Injury.PED]
    data["crossing"] = {"fixed": fixed, "start": {"v0": v0, "s0": s0, "cap": cap, "D": round(fixed["D"]), **bad}, "good": good, "bad": bad, "curve": curve,
                        "range": {"v0": [math.ceil(box[0]["lo"] * 3.6), math.floor(box[0]["hi"] * 3.6), 1], "s0": [15, box[1]["hi"], 1], "t_arr": [0, 12, 0.1], "y_open": [0.5, box[5]["hi"], 0.5],
                                  "D": [2, box[9]["hi"], 1], "cap": [math.ceil(box[0]["lo"] * 3.6), math.floor(box[0]["hi"] * 3.6), 1]}}
    names = (("v0", "Speed of RX-1", "km/h"), ("cap", "Cap at hidden places", "km/h"), ("s0", "Distance to the crossing", "m"), ("t_arr", "Person enters after", "s"),
             ("y_open", "Person visible for the last", "m"), ("D", "RX-1 detects people within", "m"))
    sliders = "".join(f'<label for="x-{k}"><span>{n}</span><output id="o-{k}" for="x-{k}"></output><input type="range" id="x-{k}" data-unit="{u}"></label>' for k, n, u in names)
    widget = (f'<div class="switch"><button type="button" id="x-good">The cap avoids a contact</button><button type="button" id="x-bad">The cap creates a contact</button></div>'
              f'<div id="x-time"></div><ul class="key"><li><i class="ln cap"></i> with the cap</li><li><i class="ln free"></i> without</li><li><i class="ln person"></i> person in the path of RX-1</li></ul>'
              f'<p id="x-out" class="out" role="status"></p><div class="sliders">{sliders}</div><div id="x-speed"></div>')
    known = {r: D.true_risk(r, "AC-ped-serious", False) / D.limit("AC-ped-serious") for r in ("R1.0", "R1.1")}
    text = (f"<p>R1.1 drives at {p.n(caps['hidden'] * 3.6, '2')} km/h where people may be hidden and at {p.n(caps['wet'] * 3.6, '2')} km/h before wet crossings. But a slower vehicle also arrives at another moment. It can meet a person whom it would have passed.</p>")
    return step(p, "c8", "8", "A lower speed avoids contacts and creates others", text, r"\text{contact if} \quad t_{enter} \le t_{RX} \le t_{leave}",
                f"The caps lower the true risk from known conditions from {p.n(known['R1.0'])} to {p.n(known['R1.1'], '2')} times the limit (serious harm, pedestrians).",
                figure("Try it: a curve that hits the red bar is a contact", widget),
                f"<p>The caps have side effects. In a uniform search a cap removed contacts in {p.n(stated('contacts removed'))} % of the cases and created new ones in {p.n(stated('contacts created'))} %.</p>",
                "<p>The search over the crossing equations. It became triggering condition TC-07, and the risk with caps is always computed with the new contacts included (TEST-407, TEST-901).</p>",
                [MEASURES, TC, K1, D.RELEASE_FILE])


def clause9(p: Page) -> str:
    lo, hi, rows, cells, seen, factor, same = 0.003, 40, [], [], [], stated("factor").value, True
    for ls in D.scenarios():
        marks, line = "", [f"{ls} {LS[ls]}"]
        for r, kind in zip(D.RELEASES, ("est", "solid", "square")):
            try:
                base = (D.evidence(r, "plan"), "result")
                x = max((D.num(*base, "gate", "risk_per_hour", ls, t) / D.num(*base, "plan", "scenarios", ls, "b", t) for t in ("serious", "fatal")), key=lambda n: n.value)
            except D.Missing:
                continue
            seen.append(r)
            marks += mark(kind, place(x.value, lo, hi), p.ref(x) + f' data-what="{r}, in units of b"', p.label if x.value > factor else "")
            line.append(p.n(x))
        rows.append((f"<b>{ls}</b> {LS[ls]}", marks))
        cells.append(line)
        same = same and (ls in ("LS-01", "LS-02") or len({re.sub("<.*?>", "", c) for c in line[1:]}) == 1)
    if not seen:
        return waiting("c9", "9", "The plan is frozen, then comes a gate")
    seen = list(dict.fromkeys(seen))
    key = '<ul class="key">' + "".join(f'<li><i class="m {k}"></i> {r}</li>' for r, k in zip(D.RELEASES, ("est", "solid", "square")) if r in seen) + '<li><i class="limit"></i> limit of one scenario</li></ul>'
    chart = dots(rows, lo, hi, [(0.01, "0.01"), (0.1, "0.1"), (1, "1"), (10, "10")], "estimated risk in units of the budget b, log scale", [(factor, f"{show(factor)} b")])
    plan = (D.evidence(seen[-1], "plan"), "result", "plan")
    over = {r: sorted({x[:5] for x in D.entry(D.evidence(r, "plan"), "result", "gate", "scenarios_over_the_limit")}) for r in seen}
    stopped, through = [f"{r} fails in {' and '.join(f'{ls} ({LS[ls]})' for ls in v)}" for r, v in over.items() if v], [r for r, v in over.items() if not v]
    verdict = ", ".join(stopped + ([f"{' and '.join(through)} pass{'es' if len(through) == 1 else ''}"] if through else []))
    text = ("<p>Simulation counts rare harm. The proving ground checks the physics. The road shows how often things happen, and what nobody has listed. No method can replace another.</p>"
            "<p>The plan is hashed before the drive. If the estimate of one scenario is above its limit, the drive does not start.</p>")
    return step(p, "c9", "9", "The plan is frozen, and R1.0 fails before its first kilometre", text, rf"\hat\lambda_k \, \hat q_k \le {show(factor)} \, b_k",
                f"The plan: {p.n(hours(), ',')} h of driving, {p.n(D.num(*plan, 'random', 'runs'), 'e2')} simulated encounters, {p.n(D.num(*plan, 'proving_ground', 'runs'), ',')} paired runs on the proving ground.",
                figure(f"At the gate: {verdict}", key + chart + table(["Scenario", *seen], cells), "Of serious and fatal harm the worse one is shown." + (" From LS-03 on the releases have the same estimate, because the caps act in LS-01 and LS-02 only." if same else "")),
                f"<p>The first plan had three statistical errors. One example: a tail model could be dropped after a test whose own error rate nobody had counted. {p.n(stated('products not accepted'), ',')} of {p.n(stated('products'), ',')} work products were sent back, with {p.n(stated('critical findings'), ',')} critical findings.</p>",
                f"<p>An independent assessment by a second AI agent, before any result ({RULING}, R-07).</p>", [STRATEGY, D.wp("cl10_tests"), D.evidence("R1.0", "plan"), "mock-l4/rx1/process/strategy.py"])


def unfit(release: str) -> list[str]:
    """Scenarios in which every tail model is rejected."""
    level = D.entry(D.evidence(release, "plan"), "result", "plan", "tail", "gof_level")
    fits = D.entry(D.evidence(release, "credibility"), "result", "scenarios")
    return [ls for ls, d in fits.items() if all(f["p_value"] < level for f in d["families"].values())]


def credibility(p: Page) -> str:
    release, latest = first_driven(), last_driven()
    title = "At the zebra crossings no tail model fits"
    if not release:
        return waiting("c9b", "9, Annex C.1", title)
    base = (D.evidence(release, "credibility"), "result", "scenarios")
    level = p.use(D.num(D.evidence(release, "plan"), "result", "plan", "tail", "gof_level"))
    rows, none = "", unfit(release)
    for ls in D.scenarios():
        fits = {f: D.num(*base, ls, "families", f, "p_value") for f in FAMILY}
        ok = {f: x.value >= level for f, x in fits.items()}
        rows += f'<tr class="{"" if any(ok.values()) else "bad"}"><th scope="row"><b>{ls}</b> {LS[ls]}</th>' + "".join(f'<td><span{p.ref(fits[f], "2")} data-what="p-value">{icon("yes" if ok[f] else "no", "fits" if ok[f] else "rejected")}</span></td>' for f in FAMILY) + "</tr>"
    grid = f'<table class="fit"><thead><tr><td></td>{"".join(f"<th scope={chr(34)}col{chr(34)}>{n}</th>" for n in FAMILY.values())}</tr></thead><tbody>{rows}</tbody></table>'
    if none:
        a, b = (D.num(*base, none[0], "families", "t", "bins_expected_observed", 0, i) for i in (1, 0))
        fact = f"{none[0]}, Student-t model: beyond its last limit {p.n(b, ',')} encounters were expected and {p.n(a, ',')} came."
        wrong = f"<p>The conditions that nobody listed lie exactly in this tail. In {' and '.join(none)} all three models are rejected. The simulator cannot say how often a very late detection happens there.</p>"
        caught = f"<p>The critical check “At least one tail family fits”. It failed for {release}, and one failed critical check is enough to reject.{' The best estimates alone would have rejected it as well.' if above(release) else ''}</p>"
        head = f"{release}: in {' and '.join(none)} the far tail fits none of the three models"
    else:
        fact, head = f"In {release} every scenario has a tail model that fits.", f"{release}: every scenario has a tail model that fits"
        wrong, caught = "<p>In the release before, the conditions that nobody had listed lay in this tail, and no model could fit.</p>", "<p>The critical check “At least one tail family fits”.</p>"
        title = "Is the simulator right where it matters?"
    after = "" if latest == release else f"In {latest}, " + ("every scenario has a model that fits." if not unfit(latest) else f"no model fits in {' and '.join(unfit(latest))}.")
    text = ("<p>The same cases are run on the proving ground and in the simulator (called twin in the files). One half of the pairs corrects the simulator, the other half tests it. Grip, latency and margin agree.</p>"
            "<p>How often RX-1 sees somebody very late cannot be tested on a track. So three models of the tail are fitted to the drive. All of them stay, and the worst one counts.</p>")
    return step(p, "c9b", "9, Annex C.1", title, text, r"q^U = \max_f \; ( q_f^U \cdot F_f )", fact, figure(head, grid, "Tail of the detection distance, or of the variable that decides in the scenario. " + after),
                wrong, caught, [D.evidence(release, "credibility"), "mock-l4/rx1/process/credibility.py"], audit(p, "M13"))


def clause10(p: Page) -> str:
    release = last_driven()
    title = "Most of the margin pays for the unknown shape of the tail"
    if not release:
        return waiting("c10", "10", title)
    ls, tier, ac = "LS-01", "serious", "AC-ped-serious"
    base = (D.evidence(release, "random"), "result", "scenarios", ls)
    t, rate, exp = (*base, "tiers", tier), D.num(D.evidence(release, "exposure"), "result", "scenarios", ls, "rate"), D.evidence(release, "exposure")
    family = D.entry(*t, "deciding_family")
    chain = [("best estimate", rate * D.num(*t, "q")), (f"heaviest tail ({FAMILY[family]})", rate * D.num(*base, "rows_against_simulation", f"{family}, {tier}", "simulation")),
             ("+ error of counting", rate * D.num(*t, "bound_of_simulation")), ("+ error of the parameters", rate * D.num(*t, "q_upper")),
             ("+ error of the rate", D.num(exp, "result", "scenarios", ls, "rate_upper") * D.num(*t, "q_upper"))]
    if chain[1][1].value < chain[0][1].value:
        chain.pop(1)
    truth, top = D.true_rate(release, ls) * D.true_q(release, ls, tier, False), D.num(D.evidence(release, "verdict"), "result", "criteria", ac, "ls_limit", ls)
    lo, hi = 3e-8, 5e-6
    at = [place(x.value, lo, hi) for _, x in chain]
    rows = [("truth, known conditions", mark("truth", place(truth.value, lo, hi), p.ref(truth, "e2"), p.label))]
    for i, (name, x) in enumerate(chain):
        step_ = f"× {x.value / chain[i - 1][1].value:.2g}" if i else ""
        body = (span("", at[i - 1], at[i]) if i else "") + mark("bound" if i == len(chain) - 1 else "est" if not i else "solid", at[i], p.ref(x, "e2"))
        rows.append((name, body + f'<span class="mt" style="left:{at[i]:.2f}%">{step_ or p.label}</span>'))
    chart = dots(rows, lo, hi, [(1e-7, "10⁻⁷"), (1e-6, "10⁻⁶")], "serious harm per hour, log scale", [(top.value, "limit of LS-01")])
    p.use(top, "e2")
    text = ("<p>The corners of every triggering condition are tested first. Then encounters are drawn at random, as they occur in use, and harm is counted. This is the residual risk of the listed conditions; the unlisted ones follow in Clause 11. The bound on this count is exact. Two factors cover what the count cannot know: wrong parameters and a wrong form of the tail.</p>")
    share = math.log(chain[1][1].value / chain[0][1].value) / math.log(chain[-1][1].value / chain[0][1].value)
    return step(p, "c10", "10", title if share > 0.5 else "From the estimate to the bound", text, r"\lambda^U q^U = \lambda^U \, B(k, n) \, F",
                f"{p.n(D.num(*t, 'count'), ',')} counted harms in {p.n(D.num(*t, 'runs'), 'e2')} simulated encounters of {ls}.",
                figure(f"{release}, {LS[ls]}: from the best estimate to the bound that counts", chart, f"The dashed line is the limit for this scenario, {show(stated('factor').value)} b."),
                "<p>Simulations with different seeds shared the same blocks of random numbers. Their results looked independent and were not. The tests of the author did not see it, and neither did a check that was kept secret from the author.</p>",
                f"<p>The separate review of the kernel ({RULING}, R-06). A test for independent seeds now exists.</p>", [D.wp("cl10_tests"), D.evidence(release, "random"), D.evidence(release, "known"), "mock-l4/rx1/kernels.c"])


def unknown_data(p: Page, release: str) -> dict:
    """Input of the widget on unlisted conditions."""
    plan, out = (D.evidence(release, "plan"), "result", "plan"), {}
    for ac, c in D.criteria().items():
        g, tier = c["harm_group"], c["tier"]
        term = (D.evidence(release, "surprise"), "result", "terms", f"{g}, {tier}")
        out[ac] = {"name": f"{GROUP[g]}, {tier}", "A": p.use(D.limit(ac), "e2"), "h": p.use(D.num(*term, "harm_cap"), "e2"), "power": p.use(D.num(*term, "power_lower")), "alpha": p.use(D.num(*plan, "errors", "groups", g, "per_bound"), "2")}
    return {"criteria": out, "hours": hours().value, "reserve": p.use(D.num(*plan, "reserve", "unlisted")), "scale": stated("scale").value}


def clause11(p: Page, data: dict) -> str:
    release = last_driven()
    title = "One condition that nobody listed is enough to stop a release"
    if not release:
        return waiting("c11", "11", title)
    data["unknown"] = unknown_data(p, release)
    met = first_driven()
    sur = (D.evidence(met, "surprise"), "result")
    finds, first = D.entry(*sur, "findings"), min(range(len(D.entry(*sur, "findings"))), key=lambda i: D.entry(*sur, "findings", i, "first_hour"))
    kinds, unlisted = list(dict.fromkeys(f["key"] for f in finds)), D.num(*sur, "unlisted_encounters")
    options = "".join(f'<option value="{ac}"{" selected" if ac == "AC-ped-fatal" else ""}>{c["name"]}</option>' for ac, c in data["unknown"]["criteria"].items())
    widget = (f'<div class="switch"><button type="button" data-k="0">No find</button><button type="button" data-k="1">One find</button><button type="button" data-k="{unlisted.value:.0f}">As in {met}</button></div>'
              f'<div id="u-plot"></div><p id="u-out" class="out" role="status"></p><div class="sliders"><label for="u-T"><span>Hours driven</span><output id="u-oT"></output><input type="range" id="u-T"></label>'
              '<label for="u-k"><span>Encounters with an unlisted condition</span><output id="u-ok"></output><input type="range" id="u-k"></label>'
              '<label for="u-p"><span>Share of them that the test finds</span><output id="u-op"></output><input type="range" id="u-p"></label>'
              f'<label for="u-ac"><span>Criterion</span><select id="u-ac">{options}</select></label></div>')
    words = [f["description"].split("[")[0].split(";")[0].strip() for k in kinds for f in finds if f["key"] == k][:: max(len(finds) // max(len(kinds), 1), 1)]
    text = ("<p>Every encounter of the drive is compared with the simulator as it was before the drive. What does not fit is reviewed by somebody who does not know the simulated result. The rate of unlisted conditions gets an upper bound. It is divided by the share that the test can find, and multiplied by the harm that is assumed per encounter.</p>"
            "<p><b>Of the unknown scenarios of Clause 11, RX-1 tests one kind only:</b> unlisted conditions in known scenario types. New scenario types are excluded by stipulation (AS-05).</p>")
    return step(p, "c11", "11", title, text, r"U = \frac{ \lambda^U_{new} \, \bar h }{ \underline\pi }",
                f"{met}: {p.n(unlisted, ',')} encounters with {len(kinds)} unlisted conditions, the first after {p.n(D.num(*sur, 'findings', first, 'first_hour'), ',')} h. {' '.join(escape(w) + '.' for w in words)}",
                figure("Try it: without a find the reserve holds, with one it does not", widget, "Exact Poisson bound. The evidence uses the larger one of this and a bound for clustered finds."),
                f"<p>The first version of the comparison looked at the margin in metres. It found only {p.n(stated('seeds found, from'), ',')} to {p.n(stated('seeds found, to'), ',')} % of the planted cases with a longer braking distance.</p>",
                f"<p>Planted anomalies. {p.n(D.num(*sur, 'power', 'LS-01, longer braking distance', 'seeds'), ',')} of each kind are hidden in a copy of the log, and the share that is found is the power π ({RULING}, R-10).</p>",
                [STRATEGY, sur[0], "mock-l4/rx1/process/unknown.py"], audit(p, "M8"))


def clause12(p: Page) -> str:
    checks = D.entry(D.wp("cl12_argument"), "outcomes", "risk_outcome", "critical_checks")
    short = lambda c: re.split(r"[;,(]", c)[0].strip()
    total_, reserve, factor = (stated(k).value for k in ("total limit", "reserve", "factor"))
    head = "".join(f'<th scope="col">{r}</th>' for r in D.RELEASES)

    def cell(r: str, f) -> str:
        return f"<td>{icon('open', '!not computed yet') if D.status(r) == 'open' else icon('none', '!not reached') if D.status(r) == 'gate' else f(r)}</td>"

    def worst_of(r, value, bound) -> str:
        crit = (D.evidence(r, "verdict"), "result", "criteria")
        xs = [(D.num(*crit, ac, value) / D.num(*crit, ac, "limit")) for ac in D.criteria()]
        x = max(xs, key=lambda n: n.value)
        return icon("yes" if x.value <= bound else "no", "!holds" if x.value <= bound else "!violated") + f" {p.n(x)} A"

    def per_scenario(r) -> str:
        crit = (D.evidence(r, "verdict"), "result", "criteria")
        x, ls = max(((D.num(*crit, ac, "per_ls_upper", ls) / D.num(*crit, ac, "ls_limit", ls) * stated("factor"), ls) for ac in D.criteria() for ls in D.members(ac)), key=lambda v: v[0].value)
        return icon("yes" if x.value <= factor else "no", "!holds" if x.value <= factor else "!violated") + f" {p.n(x)} b <small>{ls}</small>"

    def check(name):
        def f(r):
            ok = D.entry(D.evidence(r, "verdict"), "result", "critical_checks", name, "passed")
            return icon("yes" if ok else "no", "!passed" if ok else "!failed")
        return f

    def estimate(r) -> str:
        if D.status(r) == "open":
            return f"<td>{icon('open', '!not computed yet')}</td>"
        x = worst(r, "estimate")
        return f"<td>{icon('yes' if x.value <= total_ else 'no', '!holds' if x.value <= total_ else '!violated')} {p.n(x)} A</td>"

    def conditions(r) -> str:
        named = [c.split(":")[0] for c in D.entry(D.evidence(r, "verdict"), "result", "conditions")]
        return icon("no" if named else "yes", "!open" if named else "!none") + f" {', '.join(named)}"

    line = lambda name, cells: f'<tr><th scope="row">{name}</th>{cells}</tr>'
    sub = lambda name: f'<tr class="sub"><th colspan="{len(D.RELEASES) + 1}" scope="colgroup">{name}</th></tr>'
    row = lambda name, f: line(name, "".join(cell(r, f) for r in D.RELEASES))
    body = (sub("Each of these alone rejects a release if it fails") + line(f"Best estimate of the total risk, at most {show(total_)} A", "".join(estimate(r) for r in D.RELEASES)) + "".join(row(escape(short(c)), check(c)) for c in checks)
            + sub("Each of these alone blocks a yes if it fails") + row(f"Total risk with all bounds, at most {show(total_)} A", lambda r: worst_of(r, "total_upper", total_))
            + row(f"Unlisted conditions, at most {show(reserve)} A", lambda r: worst_of(r, "U", reserve)) + row(f"Every scenario, at most {show(factor)} b", per_scenario) + row("No open condition", conditions))
    said = "".join(f"<td><b>{ {'reject': 'rejected', 'accept': 'accepted', 'conditional': 'conditional', 'open': 'open'}[outcome(r)]}</b></td>" for r in D.RELEASES)
    grid = f'<table class="fit"><thead><tr><td></td>{head}</tr></thead><tbody>{body}<tr class="sum"><th scope="row">Outcome</th>{said}</tr></tbody></table>'
    driven = [r for r in D.RELEASES if D.status(r) == "driven"]
    extra = f" For {driven[-1]} the recommendation names {p.n(D.num(D.evidence(driven[-1], 'verdict'), 'result', 'recommendation', 'conditions', D.COUNT), ',')} conditions." if driven else ""
    text = ("<p>The outcome follows from the numbers. Reject, if an estimate is above a limit or a critical check fails. Accept, if all bounds stay below their limits. Everything in between is conditional, and every condition has a name.</p>")
    return step(p, "c12", "12", "Three limits and seven checks decide" if len(checks) == 7 else "Limits and checks decide", text, rf"\sum_k \lambda_k^U q_k^U + U \le {show(total_)} \, A", "The outcome is compared with the truth. The release recommendation can be worse than the outcome and never better than conditional, "
                "because tests with people and hardware and a human assessor are missing." + extra,
                figure("What each release passed and failed, worst of the six criteria", grid, "A dash means: not reached, the release was stopped at the gate." + "".join(f" {rejected_by(p, r)}" for r in driven if outcome(r) == "reject")),
                f"<p>In a first version, a condition found {p.n(stated('few cases'), ',')} times in one scenario and never in the other still led to “accept”. Too few cases to measure it, and the rule did not ask.</p>",
                f"<p>An independent review of the process code, before the official run ({RULING}, R-12). A found condition now needs {p.n(stated('cases needed'), ',')} encounters before the next release can be accepted.</p>",
                [D.wp("cl12_argument"), "mock-l4/rx1/process/verdict.py", *(D.evidence(r, "verdict") for r in D.RELEASES if D.status(r) != "open")], '<p class="more"><a href="#yes">Is the rule right about unsafe and safe releases?</a></p>')


def clause13(p: Page) -> str:
    title = "In the field every single find counts"
    r = first_driven()
    if not r:
        return waiting("c13", "13", title)
    base, spi = (D.evidence(r, "operation"), "result"), D.entry(FIELD, "indicators")
    alarms = D.entry(*base, "alarms_on_the_drive")
    lo, hi, rows = 300, 1e6, []
    for i, a in enumerate(alarms):
        x = D.num(*base, "alarms_on_the_drive", i, "hour")
        kind = "single find" if a["kind"] == "single find" else "rate" if a["spi"] in ("SPI-01", "SPI-06") else "statistical alarm"
        rows.append((f'<b>{a["spi"]}, {kind}:</b> {"encounters in " if a["spi"] == "SPI-06" else ""}{prose(a["what"].removeprefix("rate "))}', mark("est" if a["kind"] == "single find" else "solid", place(x.value, lo, hi), p.ref(x, ",") + ' data-what="hour"', p.label + " h")))
    chart = dots(rows, lo, hi, [(1e3, "1,000"), (1e4, "10,000"), (1e5, "100,000"), (1e6, "10⁶")], "hours on the road, log scale") if rows else "<p>No alarm.</p>"
    key = '<ul class="key"><li><i class="m est"></i> single find: one encounter is enough</li><li><i class="m solid"></i> rate: many encounters, counted over time</li></ul>'
    names = ", ".join(f"{k} {spi[k]['name'].lower()}" for k in sorted({a["spi"] for a in alarms}))
    note = f"{names}. {false_alarms(p, r, alarms)}"
    rehearsal = (*base, "tests", "TEST-902", "observed")
    text = ("<p>The field process exists before the release and is rehearsed on the log of the drive. Indicators are looked at every day. A normal test would raise a false alarm sooner or later. An e-process does so with probability α at most, however often somebody looks.</p>")
    return step(p, "c13", "13", title, text, r"E_T \ge 1/\alpha \; \Rightarrow \; \text{alarm}",
                f"In the rehearsal it took {p.n(D.num(*rehearsal, 'alarm_to_decision_min'), '2')} minutes from the alarm to the decision, {p.n(D.num(*rehearsal, 'allowed_min'), ',')} are allowed.",
                figure(f"What the field process would have reported during the drive of {r}", key + chart, note),
                "<p>Statistics alone is too slow. If unlisted conditions came twice as often as the reserve allows, a fleet would drive for more than a year before the alarm.</p>",
                f"<p>The assessment of the plan. Therefore every single find is examined within {p.n(stated('days to review'), ',')} days and leads to a restriction at once (SPI-01).</p>", [FIELD, D.evidence(r, "operation"), "mock-l4/rx1/process/operation.py"], audit(p, "M14"))


def false_alarms(p: Page, release: str, alarms: list[dict]) -> str:
    """Alarms on an encounter rate whose value over the whole drive and in truth lies below the limit."""
    out = []
    for a in alarms:
        if a["spi"] != "SPI-06":
            continue
        top, seen, true = D.num(D.evidence(release, "operation"), "result", "field_plan", "indicators", "SPI-06", "limit", a["what"]), D.num(D.evidence(release, "exposure"), "result", "scenarios", a["what"], "rate"), D.true_rate(release, a["what"])
        if max(seen.value, true.value) < top.value:
            out.append(f"The alarm on the rate of {a['what']} is false: over the whole drive the rate is {p.n(seen, '4')} per hour, in truth {p.n(true)}, and the limit is {p.n(top, '4')}.")
    return " ".join(out)


def waiting(sid: str, clause: str, title: str) -> str:
    return f'<section class="step" id="{sid}"><header><p class="cl">Clause {clause}</p><h2>{title}</h2></header><p>The evidence for this step is not computed yet.</p></section>'


# ---- scorecard ---------------------------------------------------------------------------------------------------

def score_section(p: Page) -> str:
    rows = scorecard()
    order = sorted((m for m in rows if m["id"] != "M5b"), key=lambda m: list(STATUS).index(m["status"]))
    beside = next((i + 1 for i, m in enumerate(order) if m["id"] == "M5a"), 0)
    order[beside:beside] = [m for m in rows if m["id"] == "M5b"]                       # M5b stands beside M5a, whatever its state
    head = "nothing is measured yet" if all(m["status"] == "not measured" for m in rows) else count_text(rows)
    body = ""
    for m in order:
        files = [m["evidence"]] if isinstance(m["evidence"], str) else m["evidence"] or []
        shown = ", ".join(link("mock-l4/" + f.removeprefix("mock-l4/"), f.split("/")[-1]) for f in files)
        why = f'<details class="why"><summary>Reasons and remarks</summary><p>{prose(m["reason"])}</p></details>' if m["reason"] else ""
        value = f'<p>{value_text(m["value"])}</p>' if m["value"] is not None else ""
        body += (f'<article class="metric {m["status"].split()[0]}" id="score-{m["id"]}"><h3>{m["id"]}</h3><div><p>{prose(m["sentence"])}</p>{why}</div>'
                 f'<div class="val">{icon(STATUS[m["status"]], m["status"])}{value}<p class="thr">Threshold: {prose(m["threshold"])}</p>{"<p>" + shown + "</p>" if shown else ""}</div></article>')
    readings = D.load(D.SCORECARD).get("readings") if any(m["value"] is not None for m in rows) else None
    fold = f"<details><summary>Were the rules fixed before the results?</summary><p>{prose(readings)}</p></details>" if readings else ""
    return (f'<section id="score"><h2>Scorecard: {head}</h2><p>{size_text(rows)}. The thresholds were fixed before the first result ({link(D.SPEC, "SPEC, section 2")}). “Met” refers to one metric in this invented world, and never means that SOTIF is solved. Missed metrics come first.</p>{fold}{body}</section>')


# ---- limits and use ----------------------------------------------------------------------------------------------

def limits(p: Page) -> str:
    at = (OC, "constructed_by_the_reviewer", "conditions")
    least = D.entry(D.evidence("R1.1", "operation"), "result", "field_plan", "indicators", "SPI-13", "limit", "share of the expected detection distance") if D.status("R1.1") == "driven" else 0.15
    edge = max((D.num(*at, i, "harm_over_cap") for i, c in enumerate(D.entry(*at)) if list(c["mult"].values()) == [least]), key=lambda x: x.value)
    groups = [("The world is simpler than yours", [
        "RX-1 is no vehicle, and a true verdict here is no evidence about any real one. It can only show whether the method works in this kind of world.",
        "An encounter is a formula with one partner. Nobody reacts to RX-1, and several people in conflict are several encounters.",
        "Perception is a distribution of distances. There is no image, no network and no learning.",
        "The drive has no safety driver, and the log contains every road user. A real log misses the people whom nobody saw.",
        f"In a left turn RX-1 never stops inside the oncoming lane. If it did, collisions there would rise by a factor of {p.n(stated('stop inside, from'))} to {p.n(stated('stop inside, to'))}."]),
        ("Not counted", [
            "A cyclist who hits the side of a turning vehicle. This is the most common crash in a right turn.",
            "Passengers who are hurt by hard braking alone.",
            "Events that the town of Musterstadt excludes, such as pedestrians outside zebra crossings.",
            "Unlisted conditions that make only the harm worse, after the behaviour has happened."]),
        ("Assumed, not shown", [
            f"The harm per encounter with an unlisted condition has a cap. At the edge of the claimed size the worst case is already {p.n(edge)} times the cap, and a condition that blinds detection breaks it by a factor of {p.n(stated('blind, from'), ',')} to {p.n(stated('blind, to'), ',')}. The bound on the unknown is only as good as this cap.",
            "RX-1 recognises a hidden place or a wet road independently of how far it sees. In reality both can fail together. <a href="#why">What that does to R1.2</a>.",
            "The world of RX-1 uses the same equations as its simulator, and one of the three tail models is always the true one.",
            "Limits, exposures and the hazard lists are invented. The injury curves are published, their use for some impacts is our assumption.",
            "Author, reviewers and auditors are the same kind of AI model. They can share a blind spot."])]
    cols = "".join(f'<div><h3>{t}</h3><ul>{"".join(f"<li>{x}</li>" for x in items)}</ul></div>' for t, items in groups)
    return f'<section id="limits"><h2>What this does not show</h2><div class="three">{cols}</div>{p.sources()}<p>The full list: {link(D.SPEC, "SPEC, section 9")}, and the defeaters in {link(D.wp("cl12_argument"), "cl12_argument.yaml")}.</p></section>'


def use() -> str:
    f = lambda *names: ", ".join(link(n if "/" in n else D.wp(n), n.split("/")[-1] if "/" in n else n + ".yaml") for n in names)
    steps = [("Write down behaviours, situations and limits.", "Keep the behaviour free of situation and outcome. Give every event a limit and every scenario a rule that says which encounter belongs to it.", f("cl06_hazards", "cl06_scenarios", "clause_checklist")),
             ("Freeze the list and the plan before the first hour.", "Conditions, estimators, error shares, exclusions, seeds. What is not on the list counts as unlisted, also afterwards.", f("cl09_strategy", "mock-l4/rx1/process/strategy.py")),
             ("Put in your own simulator, and measure how wrong it is.", "Replace the encounter models. Use paired runs for the physics and more than one model for the tail.", f("mock-l4/rx1/kernels.py", "mock-l4/rx1/twin.py", "mock-l4/rx1/process/credibility.py")),
             ("Bound the known and the unknown separately.", "Random simulation for what is listed, a reviewed comparison with the road for what is not. Plant anomalies to measure what the review finds.", f("mock-l4/rx1/stats/bounds.py", "mock-l4/rx1/process/known.py", "mock-l4/rx1/process/unknown.py")),
             ("Let the rule decide, then keep watching.", "Before you trust your process, let it run in a world whose truth you know, as here.", f("cl12_argument", "cl13_operation", "mock-l4/rx1/process/verdict.py", "mock-l4/rx1/audit/truth.py"))]
    items = "".join(f"<li><h3>{a}</h3><p>{b}</p><p class={chr(34)}files{chr(34)}>{c}</p></li>" for a, b, c in steps)
    return (f'<section id="use"><h2>Use it on your own system</h2><ol class="use">{items}</ol><p>For every step there are other methods. <a href="sotif-map.html">The map</a> shows what they assume, when they fail, and how they scored on RX-1. '
            f'<a href="journal.html">The learning record</a> holds the questions and mistakes of this build. {link("mock-l4/REPRODUCE.md")} tells how to repeat it exactly and what a real project needs.</p></section>')


# ---- page --------------------------------------------------------------------------------------------------------

def build() -> str:
    p, data = Page(), {}
    first = (f'<header class="head"><h1>{headline()}</h1>{answer(p)}{closed_picture(p)}{decisions(p)}{why_conditional(p)}{scale_notice(p)}{p.sources()}</header>{safe_without_yes(p)}'
             f'<section id="claim"><h2>What the team claimed, and what is true</h2>{claims(p)}{p.sources()}</section>')
    intro = ('<section id="walk"><h2>The way from Clause 5 to Clause 13</h2><p class="lead">Each step has one picture, one equation, one number of RX-1, and one mistake that was really made. '
             "Green marks show what the team knew. Orange diamonds show the truth, which only the audit saw. Tap a number to see its file.</p></section>")
    steps = [clause5(p), clause6(p), clause65(p, data), clause7(p), clause8(p, data), clause9(p), credibility(p), clause10(p), clause11(p, data), clause12(p), clause13(p)]
    body = first + intro + "".join(steps) + score_section(p) + limits(p) + use()
    nav = [("closed", "Closed?"), ("yes", "No yes"), ("claim", "Claim"), ("c5", "5 Design"), ("c6", "6 Hazards"), ("c65", "Budgets"), ("c7", "7 Triggers"), ("c8", "8 Measures"), ("c9", "9 Strategy"), ("c9b", "Simulator"), ("c10", "10 Known"), ("c11", "11 Unknown"),
           ("c12", "12 Release"), ("c13", "13 Field"), ("score", "Score"), ("limits", "Limits"), ("use", "Use it")]
    return document(p, "RX-1: what it takes to close SOTIF for one system", "A complete mock SOTIF programme for a fictional robotaxi, compared with the known truth", nav, body, ["base.css", "chain.css"], ["common.js", "k1.js", "chain.js"], data)
