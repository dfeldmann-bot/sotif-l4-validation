"""site/sotif-map.html: all routes per process step, their score against the truth, contradictions and sources."""
from __future__ import annotations

import re
from html import escape

from rx1.report import data as D
from rx1.report.html import Page, document, icon, link, prose, show
from rx1.report.tex import mathml

KB = "knowledge/"
R, S, C, E = KB + "routes.yaml", KB + "sources.yaml", KB + "contradictions.yaml", KB + "edges.tsv"
STATUS = {"read_full": "read in full", "read_partial": "read in part", "abstract": "abstract only", "secondary": "secondary source, original not read", "not_read": "not read"}
WEAK = ("secondary", "not_read")

# What the standard process of RX-1 uses in each step: routes, what it does if no single route fits, and the files that show it.
USED = {
    "hazards": (["hazop", "stpa"], "Both analyses on the same function, then a comparison of what each one misses.", [D.wp("cl06_hazards")]),
    "triggering_conditions": (["inductive", "deductive", "falsification", "causal_2x2"], "Lists, traces and a search lead to regions in the scenarios. Pairs of factors are tested for interaction.", [D.wp("cl07_triggers"), "mock-l4/rx1/process/known.py"]),
    "acceptance_criterion": (["qrn"], "One limit per harm class and road-user group. The values are invented.", [D.wp("cl06_hazards")]),
    "budget_split": (["equal_protection"], "Budgets in proportion to how often a situation occurs. Test cost is not allowed as an input.", [D.wp("cl09_strategy"), "mock-l4/rx1/process/strategy.py"]),
    "clause8_measures": (["fixed_cap", "novelty_cap"], "Caps for listed conditions from R1.1 on. The novelty cap comes with R1.2 and gets no credit in the verdict.", [D.wp("cl08_measures"), D.RELEASE_FILE]),
    "update_carry_over": (["full_reset"], "Every release has its own plan, drive and simulation.", [D.wp("cl13_operation")]),
    "validation_target": ([], "An upper bound for every logical scenario, added up per criterion. The error rate is shared between all bounds.", [D.wp("cl09_strategy"), "mock-l4/rx1/process/verdict.py"]),
    "known_risk_structure": (["sum_over_ls"], "One bound for the rate and one for the harm of every scenario, added per criterion, with an extra term for unlisted conditions.", [D.wp("cl09_strategy"), "mock-l4/rx1/process/verdict.py"]),
    "dependence": (["gaussian_copula"], "Correlations are estimated from ranks of the drive.", ["mock-l4/rx1/process/credibility.py"]),
    "simulator_credibility": ([], "Paired runs correct and test the simulator. The delta method covers the parameters, three tail models cover the form.", [D.wp("cl09_strategy"), "mock-l4/rx1/process/credibility.py"]),
    "small_probability": (["crude_mc"], "Random simulation from real use with an exact bound on the count.", ["mock-l4/rx1/process/known.py", "mock-l4/rx1/kernels.py"]),
    "coverage": ([], "Corners and centre of every triggering condition. Every listed factor needs 100 encounters in the drive.", [D.wp("cl10_tests"), D.wp("cl09_strategy")]),
    "unknowns": (["surprise_rate"], "Every encounter of the drive is compared with the simulator, and what does not fit is reviewed.", [D.wp("cl09_strategy"), "mock-l4/rx1/process/unknown.py"]),
    "release_argument": (["claims_defeaters"], "Claims with evidence and a list of open doubts.", [D.wp("cl12_argument"), "mock-l4/rx1/trace.py"]),
    "monitoring": (["e_process"], "Every single find is examined. Rates are watched with e-processes.", [D.wp("cl13_operation"), "mock-l4/rx1/process/operation.py"]),
}
OWN = "RX-1: own mix"


def clauses(step: dict) -> list[str]:
    """Main clause numbers of a step: '9, 10 (Annex C.1)' gives 9 and 10."""
    return list(dict.fromkeys(re.findall(r"(?<![\w.])(\d+)", re.sub(r"\(.*?\)", "", str(step["clause"])))))


def ordered() -> list[tuple[int, dict]]:
    """(position in routes.yaml, step) in the order of the first clause."""
    return sorted(enumerate(D.load(R)), key=lambda x: float(re.match(r"[\d.]+", str(x[1]["clause"])).group()))


def source_url(identifier: str) -> str:
    if identifier.startswith("arXiv:"):
        return "https://arxiv.org/abs/" + identifier[6:]
    return identifier if identifier.startswith("http") else "https://doi.org/" + identifier


def source_line(sid: str) -> str:
    s = next(x for x in D.load(S) if x["id"] == sid)
    weak = " weak" if s["status"] in WEAK else ""
    note = f' <span class="by">{escape(s["note"])}</span>' if s["note"] and weak else ""
    return (f'<li><a href="{escape(source_url(s["identifier"]))}">{escape(s["title"])}</a> <span class="by">{escape(str(s["authors"]))}{", " + str(s["year"]) if s["year"] else ""}</span> '
            f'<span class="read{weak}">{STATUS[s["status"]]}</span>{note}</li>')


def mark_icon(result: dict | None, words: bool = True) -> str:
    """The mark that rx1/audit/routes.py computed from the stored numbers."""
    if result is None:
        return icon("open", "documented only" if words else "!documented only")
    m = result["mark"]
    return icon(m["state"], m["word"] if words else "!" + m["word"])


def bound_word(result: dict | None) -> str:
    """'' without a bound, else 'valid' or 'fails'."""
    return "" if not result or not result["bound"] else "valid" if result["bound"]["valid"] else "fails"


def bound_sign(result: dict | None, words: bool = False) -> str:
    word = bound_word(result)
    if not word:
        return ""
    many = result["bound"].get("by_problem")
    text = "bound holds" if word == "valid" else "bound does not hold"
    if many and word == "fails":
        text += f" on {sum(not kept(result['bound'], v) for v in many.values())} of {len(many)} problems"
    return f'<span class="bd {word}"><i aria-hidden="true">≤</i>{f"<span>{text}</span>" if words else f"<span class={chr(34)}vh{chr(34)}>{text}</span>"}</span>'


def kept(b: dict, v: dict) -> bool:
    """Coverage of one problem at least nominal less three standard errors, the rule of rx1/audit/routes.py."""
    return v["coverage"] >= b["nominal"] - 3 * (b["nominal"] * (1 - b["nominal"]) / v["reps"]) ** 0.5


def effort(p: Page, base: tuple, e: dict) -> str:
    parts = []
    if e["simulated_encounters"]:
        parts.append(f"{p.n(D.num(*base, 'simulated_encounters'), ',' if e['simulated_encounters'] < 1e6 else 'e2')} simulated encounters")
    if e["road_hours"]:
        parts.append(f"{p.n(D.num(*base, 'road_hours'), ',')} h on the road ({p.n(D.num(*base, 'road_hours_at_real_scale'), 'e2')} h at real scale)")
    return ", ".join(parts + ([prose(e["note"])] if e["note"] else [])) or "none recorded"


def coverage(p: Page, base: tuple, b: dict) -> str:
    """Promised and kept confidence of a bound as a bar; with several problems the worst one, and the list below."""
    how = "worked out exactly" if b["how"] == "exact" else f"in {p.n(D.num(*base, 'reps'), ',')} repetitions"
    rows = "".join(f"<li>{escape(k)}: {show(100 * v['coverage'])} %{'' if kept(b, v) else ', does not hold'}</li>" for k, v in (b["by_problem"] or {}).items())
    return (f'<div class="cov"><p>{bound_sign({"bound": b}, True)}. It promises {p.n(D.num(*base, "nominal"), "%2")} and holds in {p.n(D.num(*base, "coverage"), "%3")}{" on the hardest problem" if rows else ""}, {how}.</p>'
            f'<div class="covbar" role="img" aria-label="holds in {show(100 * b["coverage"])} percent, promised {show(100 * b["nominal"])} percent"><i style="width:{100 * b["coverage"]:.1f}%"></i><b style="left:{100 * b["nominal"]:.1f}%"></b></div>'
            + (f"<details><summary>Coverage per problem</summary><ul>{rows}</ul></details>" if rows else "") + "</div>")


def card(p: Page, step: dict, r: dict, result: dict | None, at: int | None, used: bool) -> str:
    key = f'{step["id"]}.{r["id"]}'
    marks = mark_icon(result) + bound_sign(result, True) + ('<span class="usedby">used by RX-1</span>' if used else "")
    left = (f'<div class="formula">{mathml(r["formula"], True)}</div>' if r["formula"] else "") + f'<h4>It assumes</h4><p>{escape(r["needs"])}</p><h4>It breaks when</h4><p>{escape(r["breaks_when"])}</p>'
    if result:
        base = (D.ROUTES, "routes", at)
        more = "".join(f"<li>{escape(m)}</li>" for m in result["mark"]["more"])
        silent = "".join(f"<li>{escape(k)}: {prose(v)}</li>" for k, v in result["harmed_silently"].items())
        right = (f'<h4>Test on RX-1</h4><p>{prose(result["problem"])}</p><h4>Result: {mark_icon(result)}</h4>{f"<ul>{more}</ul>" if more else ""}<p>{prose(result["why"])}</p>'
                 + (coverage(p, (*base, "bound"), result["bound"]) if result["bound"] else "")
                 + (f'<h4>What helps it in this comparison</h4><p>{prose(result["favours"])}</p>' if result["favours"] else "")
                 + f'<h4>Failure that we could show</h4><p>{prose(result["failure_case"])}</p><h4>Use it</h4><p>{prose(result["use_when"])}</p><h4>What it taught us</h4><p>{prose(result["insight"])}</p>'
                 + f'<h4>Effort</h4><p>{effort(p, (*base, "effort"), result["effort"])}</p>'
                 + (f'<details><summary>Planted errors that mislead it without a sign</summary><ul>{silent}</ul></details>' if silent else ""))
    else:
        right = "<h4>Not run on RX-1</h4><p>This route is documented from its sources only. It has no score.</p>"
    files = [link("mock-l4/rx1/audit/routes.py", "code of the test"), link(D.ROUTES, "result file")] if result else []
    files += [link(f, f.split("/")[-1]) for f in USED[step["id"]][2]] if used else []
    return (f'<details class="route" id="r-{key}" data-key="{key}" data-clause="{" ".join(clauses(step))}" data-run="{int(result is not None)}" data-bound="{bound_word(result)}" data-used="{int(used)}">'
            f'<summary><span class="rn">{escape(r["name"])}</span><span class="ri">{escape(r["idea"])}</span><span class="rm">{marks}</span></summary>'
            f'<div class="body"><div>{left}<h4>Sources</h4><ul class="srcs">{"".join(map(source_line, r["sources"]))}</ul>{"<h4>Files</h4><p>" + ", ".join(files) + "</p>" if files else ""}</div><div>{right}</div></div></details>')


def connected(step: dict) -> str:
    """Documents linked to the clauses of a step, from edges.tsv."""
    rows = [line.split("\t") for line in D.load(E).strip().splitlines()[1:]]
    wanted, out = {f"ISO 21448 cl.{c}" for c in clauses(step)}, []
    for a, b, relation, why, sid in rows:
        if a in wanted or b in wanted or f'step:{step["id"]}' in (a, b):
            other = b if a in wanted or a == f'step:{step["id"]}' else a
            weak = next(x["status"] for x in D.load(S) if x["id"] == sid) in WEAK
            out.append(f'<li><b>{escape(other.replace("step:", "step "))}</b> ({escape(relation.replace("_", " "))}): {escape(why)}{" <span class=" + chr(34) + "read weak" + chr(34) + ">original not read</span>" if weak else ""}</li>')
    return f'<details class="conn"><summary>{len(out)} links to other documents for {"Clause" if len(clauses(step)) == 1 else "Clauses"} {" and ".join(clauses(step))}</summary><ul>{"".join(out)}</ul></details>' if out else ""


def section(p: Page, i: int, step: dict, results: dict) -> tuple[str, str]:
    """(row of the map, section with the cards) of one step."""
    used, how, files = USED[step["id"]]
    chips, cards = [], []
    for r in step["routes"]:
        key = f'{step["id"]}.{r["id"]}'
        at = results.get(key)
        result = D.entry(D.ROUTES, "routes", at) if at is not None else None
        cls = "used" if r["id"] in used else "run" if result else "doc"
        chips.append(f'<a class="chip {cls}" href="#r-{key}" data-key="{key}">{mark_icon(result, False)}<span>{escape(r["name"])}</span>{bound_sign(result)}</a>')
        cards.append(card(p, step, r, result, at, r["id"] in used))
    chips.sort(key=lambda c: 'class="chip used"' not in c)               # the way of RX-1 comes first, so that the line runs straight down
    if not used:
        chips.insert(0, f'<a class="chip used own" href="#{step["id"]}">{OWN}</a>')
    row = (f'<li class="stop" data-clause="{" ".join(clauses(step))}"><a class="sn" href="#{step["id"]}"><b>{escape(str(step["clause"]))}</b> {escape(step["name"])}</a><div class="lanes">{"".join(chips)}</div></li>')
    names = [r["name"] for r in step["routes"] if r["id"] in used]
    sec = (f'<section class="step" id="{step["id"]}" data-clause="{" ".join(clauses(step))}"><header><h2>{escape(step["name"])}</h2><p class="cl">Clause {escape(str(step["clause"]))}</p></header>'
           f'<p class="q">{escape(step["question"])}</p><p class="use"><b>{"RX-1 uses " + escape(", ".join(names)) + "." if names else "RX-1 uses its own mix."}</b> {escape(how)} {", ".join(link(f, f.split("/")[-1]) for f in files)}</p>'
           f'{"".join(cards)}{connected(step)}</section>')
    return row, sec


def contradiction(c: dict) -> str:
    return (f'<article class="contra" id="{c["id"]}"><h3>{escape(c["topic"])}</h3><div class="sides"><div><p>{escape(c["side_a"])}</p></div><div><p>{escape(c["side_b"])}</p></div></div>'
            f'<p class="dec"><b>RX-1:</b> {escape(c["how_rx1_treats_it"])}</p><p class="prac"><b>In practice:</b> {escape(c["consequence_for_practice"])}</p>'
            f'<details><summary>{len(c["sources"])} source{"s" if len(c["sources"]) > 1 else ""}</summary><ul class="srcs">{"".join(map(source_line, c["sources"]))}</ul></details></article>')


def build() -> str:
    p, results = Page(), D.route_results()
    steps = ordered()
    parts = [section(p, i, s, results) for i, s in steps]
    n_steps, n_routes = D.num(R, D.COUNT), D.total(D.num(R, i, "routes", D.COUNT) for i, _ in steps)
    tally = {k: D.total(D.num(D.ROUTES, "summary", s["id"], k) for _, s in steps) for k in ("executed", "release_rules", "release_unsafe", "release_no_use", "bound_valid", "bound_not_valid")}
    rules = D.entry(D.ROUTES, "rules")
    counts = {k: D.num(S, f"{D.COUNT} status={k}") for k in STATUS}
    clause_list = sorted({c for _, s in steps for c in clauses(s)}, key=int)
    scale, hours = D.found("mock-l4/rx1/contracts.py", r"SCALE = ([\d.]+)"), D.found(D.SPEC, r"with ([\d,]+) h the fatal criteria")
    filters = (f'<form class="filters" role="search" onsubmit="return false"><label class="find">Search <input type="search" id="q" placeholder="for example: subset, prior, copula" autocomplete="off"></label>'
               f'<label>Clause <select id="clause"><option value="">all</option>{"".join(f"<option>{c}</option>" for c in clause_list)}</select></label>'
               '<label class="ck"><input type="checkbox" id="run"> run on RX-1</label><label class="ck"><input type="checkbox" id="valid"> bound holds</label><label class="ck"><input type="checkbox" id="used"> used by RX-1</label>'
               '<p id="hits" role="status"></p><button type="button" id="clear" hidden>Clear filters</button></form>')
    body = f"""
<header class="head"><h1>Every route to a SOTIF argument</h1>
<p class="lead">{p.n(n_steps, ",")} steps, {p.n(n_routes, ",")} routes. {p.n(tally["executed"], ",")} of them were run on RX-1, a fictional robotaxi whose true risk is known. The marks are computed from the stored numbers by one rule per kind of route. Release rules: {p.n(tally["release_rules"], ",")}, of which unsafe here: {p.n(tally["release_unsafe"], ",")}, safe but of no use here: {p.n(tally["release_no_use"], ",")}. Confidence bounds: {p.n(tally["bound_valid"] + tally["bound_not_valid"], ",")}, of which not kept on every test problem: {p.n(tally["bound_not_valid"], ",")}. The other routes have no right or wrong.</p>
<p class="scale"><b>RX-1 is invented.</b> Its rates are {p.n(scale, ",")} times larger than realistic. {p.n(hours, ",")} h of driving here are {p.n(hours * scale, "e2")} h at real scale. The scores say how a method behaves in this world, and nothing about a real vehicle. The whole safety case of RX-1 is on <a href="index.html">the other page</a>.</p></header>
<section id="map" aria-labelledby="maph"><h2 id="maph">The line is the way RX-1 took</h2>
<ul class="key"><li>{icon("yes", "safe release rule")}</li><li>{icon("no", "unsafe here")}</li><li>{icon("none", "no right or wrong, or of no use here")}</li><li>{icon("open", "documented, not run")}</li><li>{bound_sign({"bound": {"valid": True}}, True)}</li><li>{bound_sign({"bound": {"valid": False}}, True)}</li></ul>
{filters}
<div class="net"><svg id="line" aria-hidden="true"></svg><ol>{"".join(a for a, _ in parts)}</ol></div>
<details class="how"><summary>How the score works</summary><ul>{"".join(f"<li>{escape(v)}</li>" for v in rules.values())}</ul><p>Every method is scored in its correct use. A misuse is shown as the failure case and called a misuse. All statements hold for this world and these choices; where the way of RX-1 itself gains from them, the card says so. The hazard analyses were read, not carried out a second time. The human drivers behind the criteria and the budgets are invented, and so are the limits of RX-1.</p></details></section>
<div id="steps">{"".join(b for _, b in parts)}</div>
<p id="nothing" hidden>No route fits these filters.</p>
<section id="contradictions"><h2>{p.n(D.num(C, D.COUNT), ",")} places where the sources disagree</h2><p class="q">Left and right: the two positions. Below: what RX-1 does.</p>{"".join(map(contradiction, D.load(C)))}</section>
<section id="sources"><h2>What was read, and how closely</h2><p>{p.n(D.num(S, D.COUNT), ",")} sources: {", ".join(f"{p.n(counts[k], ',')} {STATUS[k]}" for k in STATUS)}. Do not rely on a detail that rests on a source marked <span class="read weak">not read</span> or <span class="read weak">secondary source</span>.</p>
<details><summary>All sources</summary><ul class="srcs all">{"".join(source_line(s["id"]) for s in D.load(S))}</ul></details><p>Knowledge base: {link(R, "routes.yaml")}, {link(C, "contradictions.yaml")}, {link(S, "sources.yaml")}, {link(E, "edges.tsv")}, {link(KB + "corrections.yaml", "corrections.yaml")}.</p>
{p.sources()}</section>"""
    nav = [("map", "Map")] + [(s["id"], NAV[s["id"]]) for _, s in steps] + [("contradictions", "Contradictions"), ("sources", "Sources")]
    return document(p, "Every route to a SOTIF argument", "All routes for each step of ISO 21448, scored on a fictional robotaxi with known risk", nav, body, ["base.css", "map.css"], ["common.js", "map.js"], {})


NAV = {"hazards": "Hazards", "acceptance_criterion": "Criterion", "budget_split": "Budget", "triggering_conditions": "Triggers", "clause8_measures": "Measures", "update_carry_over": "Change",
       "validation_target": "Target", "dependence": "Dependence", "simulator_credibility": "Simulator", "small_probability": "Rare events", "known_risk_structure": "Structure", "coverage": "Coverage", "unknowns": "Unknowns",
       "release_argument": "Release", "monitoring": "Field"}
