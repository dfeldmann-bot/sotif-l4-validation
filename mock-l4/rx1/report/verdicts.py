"""What the audit says: the metrics of the scorecard, the picture of the four closures, and the picture of the missing yes."""
from __future__ import annotations

import math
import re

from rx1.report import data as D
from rx1.report.html import Page, dots, figure, icon, mark, place, prose, show, table

OC, BLIND, FLEET, PLANTED = (f"mock-l4/evidence/audit/{f}.json" for f in ("oc", "blindzone", "field", "defects"))
STATUS = {"missed": "no", "not measured": "open", "reported": "none", "met": "yes"}
HOLDS = {"holds": "yes", "fails": "no", "open": "open"}


# ---- metrics -----------------------------------------------------------------------------------------------------

def scorecard() -> list[dict]:
    """One entry per metric: id, sentence, threshold, value, status, evidence, reason. Sentence and threshold come from the SPEC if there is no scorecard file.
    The state is the one of the scorecard file; without the file nothing is measured."""
    spec = {m[0]: m[1:] for m in re.findall(r"^\| (M\d+[ab]?) \| (.*?) \| (.*?) \|$", D.load(D.SPEC).replace(r"\|", "¦"), re.M)}
    try:
        file = D.load(D.SCORECARD)
    except D.Missing:
        file = {"metrics": []}
    rows = file["metrics"] if isinstance(file, dict) else file
    given = {m["id"]: m for m in (rows if isinstance(rows, list) else [{"id": k, **v} for k, v in rows.items()])}
    plain_ = lambda s: re.sub(r"(\*{1,2})(.*?)\1", r"\2", s).replace("`", "").replace("¦", "|")
    out = []
    for i in [*spec, *(k for k in given if k not in spec)]:
        g, (what, threshold) = given.get(i, {}), spec.get(i, ("", ""))
        status, threshold = str(g.get("status", "not measured")).replace("_", " "), plain_(str(g.get("threshold") or threshold))
        if status not in STATUS:
            raise ValueError(f"scorecard: unknown status {status!r} of {i}")
        out.append({"id": i, "sentence": g.get("sentence") or plain_(what), "threshold": threshold, "value": g.get("value"), "status": status, "evidence": g.get("evidence"), "reason": g.get("reason") or ""})
    return out


def value_text(v) -> str:
    return "" if v is None else f"{v:.4g}" if isinstance(v, float) else prose(str(v))


def count_text(rows: list[dict], names: bool = False) -> str:
    """'4 missed, 2 not measured, 1 reported, 8 met'; `names` adds which ones are not measured."""
    of = {s: [m["id"] for m in rows if m["status"] == s] for s in STATUS}
    return ", ".join(f"{len(ids)} {s}" + (f" ({', '.join(ids)})" if names and s == "not measured" else "") for s, ids in of.items() if ids)


def size_text(rows: list[dict]) -> str:
    """'14 metrics (15 rows)': M5a and M5b are two rows of one metric."""
    metrics = len({m["id"].rstrip("ab") for m in rows})
    return f"{metrics} metrics" + (f" ({len(rows)} rows)" if metrics != len(rows) else "")


def _missed_operation(p: Page) -> tuple[str, str]:
    return "Clause 13 in operation was only rehearsed by calculation, and nobody declared that as open.", ""


def _false_release(p: Page) -> tuple[str, str]:
    at, sure = (OC, "M5a", "independent_sets", "known risk, AC-ped-serious", "1.0"), D.found(D.SPEC, r"(\d+) % upper limit ≤ 5 % at every ratio")
    return f"{p.n(D.num(*at, 'count'), ',')} of {p.n(D.num(*at, 'sets'), ',')} independent sets of drives per criterion led to a wrong yes: at most {p.n(D.num(OC, 'M5a', 'value'), '%2')} with {p.n(sure, ',')} % confidence.", ""


def _outside(p: Page) -> tuple[str, str]:
    base = (BLIND, "M5b", "one_condition_of_any_size_carries_the_excess")
    cases = [D.num(*base, r, "outside_the_claimed_size", "conditions") for r in D.entry(*base)]
    tops = [D.num(*base, r, "outside_the_claimed_size", "upper_95") for r in D.entry(*base)]
    yes = D.total(D.num(*base, r, "outside_the_claimed_size", "released") for r in D.entry(*base))
    low, high = (lambda xs: min(xs, key=lambda x: x.value)), (lambda xs: max(xs, key=lambda x: x.value))
    return (f"If a hidden condition is stronger or weaker than the process claims to find: {p.n(yes, ',')} wrong yes in {p.n(low(cases), ',')} to {p.n(high(cases), ',')} conditions per ratio, "
            f"at most {p.n(low(tops), '%2')} to {p.n(high(tops), '%2')}.", "")


def _power(p: Page) -> tuple[str, str]:
    full = (OC, "M6", "beside", "R1.2 of RX-1 as it is, full programmes")
    return f"The safe R1.2 got {p.n(D.num(*full, 'accept', 'count'), ',')} yes in {p.n(D.num(*full, 'programmes'), ',')} programmes. At least {p.n(asked(), ',')} % were asked for.", ""


def _planted(p: Page) -> tuple[str, str]:
    a, b = ((D.num(PLANTED, k, "detected"), D.num(PLANTED, k, "of")) for k in ("open", "sealed"))
    return f"{p.n(a[0], ',')} of {p.n(a[1], ',')} open and {p.n(b[0], ',')} of {p.n(b[1], ',')} sealed planted errors were found.", ""


def _blind_zone(p: Page) -> tuple[str, str]:
    bins = p.n(D.num(BLIND, "M8", "bins", D.COUNT), ",")
    return (f"How often a hidden condition is overlooked fits the prediction in {p.n(D.num(BLIND, 'M8', 'value'), ',')} of {bins} ranges.",
            f"If one counts drives without a find, it fits in {p.n(D.num(BLIND, 'M8', 'bins_in_which_drives_without_a_find_fit'), ',')} of {bins}. The metric counts releases, and some safe worlds get no yes for the reasons of M6.")


def _tails(p: Page) -> tuple[str, str]:
    return (f"The largest of three tail models alone covers the truth in {p.n(D.num(OC, 'M13', 'covered_without_parameter_factor'), '%3')} of the cases. {p.n(cover_asked(), ',')} % were asked for.",
            f"The verdict also adds the error of the fitted parameters, and then it is {p.n(D.num(OC, 'M13', 'covered'), '%3')}. One of the three models is always the true one here, so this says nothing about a tail of another form.")


def _fleet(p: Page) -> tuple[str, str]:
    many = (FLEET, "false_alarms", "SPI-11_over_many_plans")
    rare = (FLEET, "M14", "conditions", "worksite_crossing", "median_years")
    return (f"At most {p.n(D.num(FLEET, 'M14', 'value'), '2')} serious harms are expected before the alarm.",
            f"The rarest condition raises it after a median of {p.n(D.num(*rare), '2')} fleet years and does almost no harm until then. The indicator for friction (SPI-11) cries wolf: a false alarm within a year in {p.n(D.num(*many, 'LS-02', 'alarm_within_one_year'), '%2')} to "
            f"{p.n(D.num(*many, 'LS-01', 'alarm_within_one_year'), '%2')} of the plans instead of {p.n(D.num(*many, 'LS-01', 'error_rate_of_the_plan'), '%3')}.")


PLAIN = {"M2": _missed_operation, "M5a": _false_release, "M5b": _outside, "M6": _power, "M7": _planted, "M8": _blind_zone, "M13": _tails, "M14": _fleet}
ASKED = {"M5a": "Does an unsafe release get a yes?", "M5b": "And outside the claim?", "M6": "Does a safe release get a yes?", "M8": "Is a hidden condition overlooked as often as predicted?",
         "M13": "Does the largest of three tail models cover the truth?", "M14": "Does a fleet notice a hidden condition before it does harm?"}


def plain(p: Page, metric: dict, short: bool = False) -> str:
    """The result of a metric in one or two sentences with numbers from the audit; else the value of the scorecard."""
    if metric["status"] == "not measured" or metric["id"] not in PLAIN:
        return value_text(metric["value"])
    first, more = PLAIN[metric["id"]](p)
    return first if short or not more else f"{first} {more}"


def audit(p: Page, *ids: str) -> str:
    """What the audit says about a step, from the scorecard. M5b always stands beside M5a."""
    rows = {m["id"]: m for m in scorecard()}
    return '<div class="audit">' + "".join(
        f'<p><i class="m truth inl"></i> <b>{ASKED[i]}</b> {icon(STATUS[rows[i]["status"]], rows[i]["status"] + (" yet" if rows[i]["status"] == "not measured" else ""))} '
        f'{plain(p, rows[i])} <a href="#score-{i}">{i}</a></p>' for i in ids if i in rows) + "</div>"


# ---- closed or not -----------------------------------------------------------------------------------------------

def closure() -> dict | None:
    """{closed, parts: [{id, name, metrics, state, why}]} from the scorecard, or None."""
    try:
        return D.load(D.SCORECARD).get("closure")
    except (D.Missing, AttributeError):
        return None


def headline() -> str:
    c = closure()
    return "RX-1: what it takes to close SOTIF for one system" if not c else "RX-1 is closed" if c["closed"] else "RX-1 is not closed"


def _arc(a: float, b: float, r: float = 76) -> str:
    """Path of an arc around (100, 100), angles in degrees, clockwise from the right."""
    at = lambda t: f"{100 + r * math.cos(math.radians(t)):.1f} {100 + r * math.sin(math.radians(t)):.1f}"
    return f"M{at(a)}A{r} {r} 0 0 1 {at(b)}"


def ring(parts: list[dict]) -> str:
    """Four quarters of a ring; a part that does not hold is broken in the middle."""
    out = ""
    for part, start in zip(parts, (180, 270, 90, 0)):                      # same order as the four texts: left above, right above, left below, right below
        whole = [(start + 2, start + 88)] if part["state"] == "holds" else [(start + 2, start + 27), (start + 63, start + 88)]
        middle = math.radians(start + 45)
        out += f'<g class="{part["state"]}">' + "".join(f'<path d="{_arc(a, b)}"/>' for a, b in whole)
        out += f'<text x="{100 + 46 * math.cos(middle):.1f}" y="{105 + 46 * math.sin(middle):.1f}" text-anchor="middle">{part["id"]}</text></g>'
    return f'<svg class="ring" viewBox="0 0 200 200" aria-hidden="true">{out}</svg>'


def closed_picture(p: Page) -> str:
    """The four closures of the SPEC around a ring, with the metrics that carry them and one sentence for each reason."""
    c = closure()
    if not c:
        return ""
    rows, cells = {m["id"]: m for m in scorecard()}, ""
    for part in c["parts"]:
        mine = [rows[i] for i in part["metrics"]]
        reasons = [m for m in mine if m["status"] == "missed"] or [m for m in mine if m["id"] in PLAIN and m["status"] == "met"]
        known = [m for m in reasons if m["id"] in PLAIN]
        why = " ".join(plain(p, m, short=True) for m in known) if len(known) == len(reasons) else prose(part["why"])
        chips = "".join(f'<li><a href="#score-{m["id"]}">{icon(STATUS[m["status"]], "!" + m["status"])}{m["id"]}</a></li>' for m in mine)
        cells += f'<div class="part {part["state"]}"><h3>{part["id"]} {prose(part["name"])} {icon(HOLDS[part["state"]], part["state"])}</h3><p>{why}</p><ul class="chips">{chips}</ul></div>'
    broken = sum(part["state"] != "holds" for part in c["parts"])
    head = "All four must hold, and all four do" if not broken else f"SOTIF is closed only if all four hold. {broken} of {len(c['parts'])} do not"
    note = f'<a href="#score">{size_text(list(rows.values()))}</a>: {count_text(list(rows.values()), True)}.'
    picture = f'<div class="closure">{ring(c["parts"])}{cells}</div>'
    return f'<div id="closed">{figure(head, picture, note)}</div>'


# ---- the missing yes -----------------------------------------------------------------------------------------------

HEAD_YES = "The process accepted no unsafe release, but not the safe R1.2 either"
CURVES = {"AC-ped-serious": "pedestrians", "AC-two-fatal": "two-wheelers", "AC-occ-fatal": "occupants"}      # the tier with the larger ratio in each group
HOURS = {"as planned": "800,000 h", "3 times the hours": "2,400,000 h, log grown with the hours", "10 times the hours": "8,000,000 h, log grown with the hours"}
TESTS = "mock-l4/workproducts/cl10_tests.yaml"


def asked() -> D.Num:
    """Share of yes that M6 asks for, in percent."""
    return D.found(D.SPEC, r"95 % lower limit ≥ (\d+) %; power")


def wrong_yes() -> float:
    """Largest share of yes at any point of the curves at which the system is unsafe."""
    at = D.entry(OC, "operating_characteristic", "by_criterion")
    return max(x["accept"]["share"] for ac in at.values() for x in ac.values() if x["unsafe"])


def clearly_safe() -> D.Num:
    """Largest true risk, in units of A, up to which M6 asks for a yes."""
    return D.found(D.SPEC, r"true risk ≤ ([\d.]+) × every A")


def cover_asked() -> D.Num:
    """Share of the cells that M13 asks for, in percent."""
    return D.found(D.SPEC, r"true q in ≥ (\d+) % of LS")


def acceptance(p: Page, truth: dict[str, tuple[D.Num, str]], top: D.Num) -> str:
    """Share accepted against the true risk. truth: {release: (largest true ratio, words for the label)}; top: largest sum of bounds that gets a yes, in A."""
    base, lo, hi = (OC, "operating_characteristic", "by_criterion"), 0.085, 14
    lines = {ac: [(float(r), D.num(*base, ac, r, "accept", "share")) for r in D.entry(*base, ac)] for ac in CURVES}
    worlds = (OC, "M6", "random_worlds", "groups")
    share, safe = asked(), clearly_safe()
    others = [(safe.value * (1 + 0.07 * k), D.num(*worlds, g, "by_world", w), f"world {w.split(',')[0]}, {g.replace('_', '-')}") for k, g in zip((-1, 0, 1), D.entry(*worlds)) for w in D.entry(*worlds, g, "by_world")]
    p.use(share, ","), p.use(safe), p.use(top)
    attrs = {id(x): p.ref(x, "2") + f' data-what="{what}"' for what, x in [(f"share accepted at {r:g} A, {CURVES[ac]}", y) for ac, xy in lines.items() for r, y in xy] + [(f"share accepted, {w}", y) for _, y, w in others]}
    marks = {r: p.ref(x) + ' data-what="true risk in units of A"' for r, (x, _) in truth.items()}

    def draw(size) -> str:
        w, h = size
        slim, left, right, above, low = w < 500, 40, 8, 26, 58
        X = lambda v: left + math.log(v / lo) / math.log(hi / lo) * (w - left - right)
        Y = lambda s: h - low - s * (h - low - above)
        out = [f'<svg class="plot yes" viewBox="0 0 {w} {h}" role="img" aria-label="Share of programmes that end with a yes, against the true risk">',
               f'<rect class="wrong" x="{X(1):.1f}" y="{Y(1):.1f}" width="{w - right - X(1):.1f}" height="{Y(0) - Y(1):.1f}"/>',
               f'<rect class="want" x="{left}" y="{Y(1):.1f}" width="{X(safe.value) - left:.1f}" height="{Y(share.value / 100) - Y(1):.1f}"/>']
        out += [f'<line class="grid" x1="{left}" x2="{w - right}" y1="{Y(t / 100):.1f}" y2="{Y(t / 100):.1f}"/><text x="{left - 6}" y="{Y(t / 100) + 4:.1f}" text-anchor="end">{t}</text>' for t in (0, 20, 40, 60, 80, 100)]
        out += [f'<text x="{X(t):.1f}" y="{h - 24}" text-anchor="middle">{t:g}</text>' for t in (0.1, 0.3, 1, 3, 10)]
        out += [f'<text class="an" x="2" y="12">programmes that say yes, %</text><text class="an" x="{w - right}" y="{h - 5}" text-anchor="end">true risk in units of the limit A, log scale</text>',
                f'<line class="lim" x1="{X(top.value):.1f}" x2="{X(top.value):.1f}" y1="{Y(1) - 8:.1f}" y2="{Y(0):.1f}"/><text class="name" x="{X(top.value) - 5:.1f}" y="{Y(1) - 2:.1f}" text-anchor="end">{show(top.value)} A</text>',
                f'<text class="name" x="{(X(1) + w - right) / 2:.1f}" y="{Y(0.62):.1f}" text-anchor="middle">a yes here is wrong</text><text x="{(X(1) + w - right) / 2:.1f}" y="{Y(0.62) + 17:.1f}" text-anchor="middle">{"there was none" if not wrong_yes() else "it happened"}</text>']
        out += [f'<circle class="world" cx="{X(x):.1f}" cy="{Y(y.value):.1f}" r="{2.6 if slim else 3}"{attrs[id(y)]}/>' for x, y, _ in others]
        for xy in lines.values():
            out.append('<path d="M' + "L".join(f"{X(r):.1f},{Y(y.value):.1f}" for r, y in xy if r <= 1) + '"/>')
            out += [f'<circle class="pt" cx="{X(r):.1f}" cy="{Y(y.value):.1f}" r="3.4"{attrs[id(y)]}/>' for r, y in xy if r < 0.9]
        for r, (x, words) in truth.items():
            cx, cy, big = X(x.value), Y(0), r == max(truth)
            out.append(f'<g{marks[r]}><path class="gem" d="M{cx:.1f} {cy - 8:.1f}l8 8l-8 8l-8 -8z"/><text class="name{" big" if big else ""}" x="{min(cx, w - right - 14):.1f}" y="{cy + 21:.1f}" text-anchor="middle">{r}{words}</text></g>')
        return "".join(out) + "</svg>"

    key = ('<ul class="key"><li><i class="m truth"></i> releases of RX-1</li><li><i class="ln"></i> RX-1 without its two frequent hidden conditions, a line for each group of road users</li><li><i class="wd"></i> '
           f'{len(D.entry(*worlds, "pedestrian", "by_world"))} other invented worlds</li><li><i class="box"></i> asked for: at least {show(share.value, ",")} % up to {show(safe.value)} A</li></ul>')
    cells = [[r, *(p.n(D.num(*base, ac, r, "accept", "share"), "%2") for ac in CURVES)] for r in D.entry(*base, "AC-ped-serious") if float(r) <= 1]
    return key + f'<div class="wide">{draw((760, 400))}</div><div class="slim">{draw((350, 360))}</div>' + table(["True risk, A", *(f"Yes, {g}" for g in CURVES.values())], cells)


def levers(p: Page, top: D.Num) -> str:
    """What more hours and more simulation runs change for the safe release: its bound, and the rule that blocks it."""
    base, runs = (OC, "M6", "diagnosis_of_R1.2"), (OC, "M6", "diagnosis_more_simulation", "R1.2 of RX-1 as it is")
    bound = {name: D.num(*base, k, "median_upper_total_in_A", "AC-ped-fatal") for name, k in HOURS.items()} | {"10 times the simulation runs": D.num(*runs, "10 times the runs", "median_upper_total_in_A", "AC-ped-fatal")}
    thin = {name: D.num(*base, k, "share_of_q_in_thin_combinations_LS-01", 1) * 100 for name, k in HOURS.items()}
    yes = [D.entry(*base, k, "accept") for k in HOURS.values()] + [D.entry(*runs, "10 times the runs", "accept")]
    few, many = D.found(TESTS, r"with at least (\d+) stored encounters"), D.found(TESTS, r"more than (\d+) % together in one scenario")
    p.use(top), p.use(many, ",")
    left = dots([(n, mark("bound", place(x.value, 0, 1, False), p.ref(x, "2"), p.label + " A")) for n, x in bound.items()], 0, 1, [(0, "0"), (0.5, "0.5"), (1, "1")], "upper bound, units of A", [(top.value, f"at most {show(top.value)}")], log=False)
    right = dots([(n, mark("solid", place(x.value, 0, 40, False), p.ref(x, "2"), p.label + " %")) for n, x in thin.items()] + [("10 times the simulation runs", '<span class="mt" style="left:0">no change: they add no hours</span>')],
                 0, 40, [(0, "0"), (20, "20"), (40, "40")], "share of the harm in rare combinations, %", [(many.value, f"at most {show(many.value, ',')}")], log=False)
    free = [D.num(*base, k, "accept_if_thin_combinations_did_not_count") for k in list(HOURS.values())[:2]]
    opens = [D.found(D.LEDGER, rf"opens only at {r}") for r in (r"about (\d+) to", r"about \d+ to (\d+) times")]
    return ('<div class="levers">' + figure("Two levers lower the bound on fatal harm: more hours, more simulation runs", left, "Pedestrians, median of repeated drives of R1.2." + ("" if any(yes) else " None of these cases ended with a yes."))
            + figure("Only hours move the rule that blocks R1.2, and slowly", right,
                     f"A combination of conditions met fewer than {p.n(few, ',')} times counts as rare. The rule opens at about {p.n(opens[0], ',')} to {p.n(opens[1], ',')} times the hours, if the stored log grows with them. "
                     f"Without the rule, R1.2 would get a yes in {p.n(free[0], '%2')} of the drives, with three times the hours in {p.n(free[1], '%3')}.") + "</div>")


def no_yes(p: Page, truth: dict[str, tuple[D.Num, str]], top: D.Num) -> str:
    """The section on the yes that the safe release did not get, and what other systems get."""
    safe, finds = clearly_safe(), {f["key"] for f in D.entry(D.evidence("R1.1", "surprise"), "result", "findings")}
    got = [D.num(OC, "operating_characteristic", "by_criterion", ac, f"{safe.value:g}", "accept", "share") for ac in CURVES]
    low, high = min(got, key=lambda x: x.value), max(got, key=lambda x: x.value)
    worlds = [D.num(OC, "M6", "random_worlds", "groups", g, "share") for g in D.entry(OC, "M6", "random_worlds", "groups")]
    few, many = min(worlds, key=lambda x: x.value), max(worlds, key=lambda x: x.value)
    lead = (f"At {p.n(safe)} of the limit and without a new find, RX-1 gets a yes in {p.n(low, '%2')} to {p.n(high, '%2')} of the programmes; other worlds get it in {p.n(few, '%2')} to {p.n(many, '%2')} on average. "
            f"R1.2 had to list {len(finds)} finds, and got none.")
    return (f'<section id="yes"><h2>{HEAD_YES}</h2><p class="lead">{lead}</p>'
            + figure("No unsafe system got a yes, and R1.2 got none either" if not wrong_yes() else "Some unsafe systems got a yes", acceptance(p, truth, top), f"A yes needs a sum of all bounds below {show(top.value)} A. At very low risk the encounters become too rare to judge every condition, and the yes disappears again.")
            + audit(p, "M5a", "M5b", "M6") + levers(p, top) + p.sources() + "</section>")
