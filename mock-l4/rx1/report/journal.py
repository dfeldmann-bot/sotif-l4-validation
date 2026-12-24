"""site/journal.html: the learning record (record/journal.yaml) as lessons, clauses, mistakes that came back, time line, entries and questions."""
from __future__ import annotations

import collections
import itertools
import re
from html import escape

from rx1.report import data as D
from rx1.report.html import Page, document, link, mark, place, prose, show, span
from rx1.report.verdicts import OC, asked, cover_asked

J, README = D.JOURNAL, D.RECORD
KINDS = ("error", "surprise", "limit", "decision", "question")
CLAUSES = {"5": "Design", "6": "Hazards, criteria", "7": "Triggers", "8": "Measures", "9": "Strategy", "10": "Known scenarios", "11": "Unknown scenarios", "12": "Release", "13": "Field",
           "Annex C": "Simulator, numbers", "method": "Statistics", "workflow": "How we worked"}
FINDERS = {"independent reader": "disc", "author": "square", "overseer": "triangle", "safety engineer": "diamond", "official run": "star", "test": "cross", "metric": "plus", "nobody until later": "ring", "unknown": "dash"}
SHAPES = {"disc": '<circle cx="6" cy="6" r="4.8"/>', "square": '<rect x="1.6" y="1.6" width="8.8" height="8.8"/>', "triangle": '<path d="M6 1L11.2 10.6H.8z"/>', "diamond": '<path d="M6 .3L11.7 6L6 11.7L.3 6z"/>',
          "star": '<path d="M6 .2L7.6 4.2L11.9 4.5L8.6 7.2L9.7 11.4L6 9.1L2.3 11.4L3.4 7.2L.1 4.5L4.4 4.2z"/>', "cross": '<path d="M2 .4L6 4.4L10 .4L11.6 2L7.6 6L11.6 10L10 11.6L6 7.6L2 11.6L.4 10L4.4 6L.4 2z"/>',
          "plus": '<path d="M4.6 .5H7.4V4.6H11.5V7.4H7.4V11.5H4.6V7.4H.5V4.6H4.6z"/>', "ring": '<path fill-rule="evenodd" d="M6 .8A5.2 5.2 0 1 0 6 11.2A5.2 5.2 0 1 0 6 .8zM6 3.4A2.6 2.6 0 1 1 6 8.6A2.6 2.6 0 1 1 6 3.4z"/>', "dash": '<rect x=".8" y="4.4" width="10.4" height="3.2"/>'}
COMMIT = re.compile(r"[0-9a-f]{7,40}")


def entries() -> list[dict]:
    return D.load(J)


def by_id() -> dict[str, dict]:
    return {e["id"]: e for e in entries()}


def count(**wanted) -> D.Num:
    """Number of entries with these values."""
    return D.num(J, D.COUNT + (" " + "; ".join(f"{k}={v}" for k, v in wanted.items()) if wanted else ""))


def value(entry: str, unit: str) -> D.Num:
    """The number of an entry whose unit contains these words."""
    i = next(i for i, e in enumerate(entries()) if e["id"] == entry)
    k = next(k for k, n in enumerate(entries()[i]["numbers"]) if unit in n["unit"])
    return D.num(J, i, "numbers", k, "value")


def shape(e: dict) -> str:
    """Mark of an entry: colour by kind, shape by who found it."""
    return glyph(FINDERS.get(e["found_by"], "dash"), e["kind"])


def glyph(name: str, kind: str = "") -> str:
    return f'<svg class="g{" k-" + kind if kind else ""}"><use href="#g-{name}"/></svg>'


def steps() -> dict[str, str]:
    """{step id: name up to the first comma}, from the table of steps in the README of the record; a step without a row has its name here."""
    names = {"T13": "This record", "T8b": "Audit", "T8c": "Audit"}
    for cell in re.findall(r"^\| ([^|]+?) \|", D.load(README), re.M):
        ids = re.match(r"((?:T\d+[a-z]?(?:, )?)+) (.+)", cell)
        for i in ids[1].split(", ") if ids else [cell.split(" (")[0].lower()]:
            names[i] = (ids[2].split(", ")[0] if ids else cell.split(" (")[0]).capitalize()
    return {e["step"]: names.get(e["step"], e["step"]) for e in entries()}


# ---- lessons -----------------------------------------------------------------------------------------------------

def lessons() -> list[dict]:
    """[{n, rule, text, ids}] from the README of the record."""
    found = re.findall(r"^(\d+)\. \*\*(.+?)\*\* (.+?):? ((?:J-\d+(?:, )?)+)\.$", D.load(README), re.M)
    return [{"n": n, "rule": rule, "text": text.rstrip(":") + ("" if text.rstrip(":").endswith(".") else "."), "ids": ids.split(", ")} for n, rule, text, ids in found]


ONE = D.Num(1.0)                                    # a unit: the average, the limit


def bars(p: Page, rows: list[tuple[str, D.Num, str, str]], top: float, limit: D.Num | None = None, form: str = "3") -> str:
    """Small bar chart; rows: (label, number, text after the number, tone: bad, ref or team); limit: dashed line."""
    line = f'<i class="limit" style="left:{100 * limit.value / top:.1f}%"></i>' if limit else ""
    body = "".join(f'<div class="b"><span>{name}</span><div class="bt"><i class="bf {tone}" style="width:{min(100 * x.value / top, 100):.1f}%"></i>{line}</div><span>{p.n(x, form)}{after}</span></div>' for name, x, after, tone in rows)
    return f'<div class="mini">{body}</div>'


def squares(p: Page, rows: list[tuple[str, str, str, str]]) -> str:
    """Found or accepted cases out of a few, as boxes: (name, entry, words of the unit, tone). The unit starts with the total, as in "of 3 found"."""
    body = ""
    for name, entry, unit, tone in rows:
        x = value(entry, unit)
        of = int(re.match(r"of (\d+) ", next(n["unit"] for n in by_id()[entry]["numbers"] if unit in n["unit"]))[1])
        boxes = '<i class="on"></i>' * int(x.value) + "<i></i>" * (of - int(x.value))
        body += f'<div class="b"><span>{name}</span><div class="bx {tone}">{boxes}</div><span>{p.n(x)} of {of}</span></div>'
    return f'<div class="mini">{body}</div>'


def error_bar(p: Page) -> str:
    """The claimed value with its error, and the truth, in units of the claimed value."""
    off, error = value("J-131", "claimed and true"), value("J-131", "error claimed")
    lo, hi, e = 0, 4, error.value / 100
    at = lambda v: place(v, lo, hi, log=False)
    return (f'<div class="mini"><div class="track">{span("", at(1 - e), at(1 + e))}{mark("est", at(1))}{mark("truth", at(off.value))}</div>'
            f'<p class="cap"><i class="m est inl"></i> claimed, error {p.n(error)} % <i class="m truth inl"></i> true, {p.n(off)} times as much</p></div>')


# Entry of a lesson -> its picture. A lesson without one shows the first number of its entries.
def yes(p: Page) -> str:
    """Yes that the safe release got, beside what was asked for."""
    full = (OC, "M6", "beside", "R1.2 of RX-1 as it is, full programmes", "accept", "share")
    return bars(p, [("yes for a safe release, asked for", asked(), " %", "ref"), ("yes for the safe R1.2", D.num(*full) * 100, " %", "bad")], 100)


PICTURES = {
    "J-234": yes,
    "J-226": lambda p: bars(p, [("cover asked for", cover_asked(), " %", "ref"), ("three tail models alone", D.num(OC, "M13", "covered_without_parameter_factor") * 100, " %", "bad"),
                                ("with the error of the parameters", D.num(OC, "M13", "covered") * 100, " %", "team")], 100),
    "J-019": lambda p: bars(p, [("runs needed", value("J-019", "runs needed"), "", "bad"), ("runs allowed", value("J-019", "budget allowed"), "", "ref")], value("J-019", "runs needed").value, form="e2"),
    "J-138": lambda p: squares(p, [("missing values that passed", "J-138", "missing values", "bad")]),
    "J-131": error_bar,
    "J-151": lambda p: bars(p, [("harm from unlisted conditions, R1.1", value("J-151", "hidden conditions"), " %", "bad")], 100),
    "J-069": lambda p: bars(p, [("collisions flagged only by contact", value("J-069", "flagged only"), " %", "bad")], 100),
    "J-153": lambda p: bars(p, [("exposure share from which a scenario limit stops acting", value("J-153", "exposure share"), " %", "bad")], 100),
    "J-169": lambda p: bars(p, [("average person", ONE, "", "ref"), ("children", value("J-169", "children"), " times", "bad")], value("J-169", "children").value),
    "J-135": lambda p: bars(p, [("risk of the version that passed", value("J-135", "known risk of R1.0"), " times the limit", "bad")], 5, ONE),
    "J-130": lambda p: bars(p, [("R1.2 as claimed", value("J-167", "criterion claimed"), " A", "team"), ("without the assumption", value("J-130", "full dependence"), " A", "bad")], 4, D.found(D.SPEC, r"\+ U_s <= ([\d.]+) \* A_s")),
    "J-066": lambda p: squares(p, [("planted errors found by tests", "J-066", "by the tests", "bad"), ("by the second reader", "J-066", "by the reader", "team")]),
}


def picture(p: Page, ids: list[str]) -> str:
    drawn = next((PICTURES[i] for i in ids if i in PICTURES), None)
    if drawn:
        return drawn(p)
    first = next(((i, n) for i in ids for n in by_id()[i].get("numbers", [])), None)
    return f'<p class="cap">{p.n(value(first[0], first[1]["unit"]))} {prose(first[1]["unit"])}</p>' if first else ""


def behind(ids: list[str]) -> str:
    """The entries behind something, as links."""
    return "".join(f'<li><a href="#{i}">{shape(by_id()[i])}<span>{prose(by_id()[i]["title"])}</span></a></li>' for i in ids)


def lesson(p: Page, x: dict) -> str:
    return (f'<li class="lesson"><h3>{prose(x["rule"])}</h3><p>{prose(x["text"])}</p>{picture(p, x["ids"])}'
            f'<details><summary>{len(x["ids"])} entries behind it</summary><ul class="behind">{behind(x["ids"])}</ul></details></li>')


# ---- mistakes that came back ---------------------------------------------------------------------------------------

def chains() -> list[dict]:
    """[{title, ids}], longest first. Candidates are the lessons, and groups of entries in which every entry belongs to three that all link to one another
    (groups that share two entries are one). A group is a chain if at least two thirds are errors and they come from more than one step. A group that
    shares two entries with a lesson belongs to the lesson."""
    all_, near = by_id(), collections.defaultdict(set)
    for e in all_.values():
        for other in e["links"]:
            near[e["id"]].add(other)
            near[other].add(e["id"])
    groups = [{a, b, c} for a in all_ for b in near[a] for c in near[a] & near[b] if a < b < c]
    while True:
        pair = next(((a, b) for a, b in itertools.combinations(groups, 2) if len(a & b) >= 2), None)
        if not pair:
            break
        groups = [g for g in groups if g is not pair[0] and g is not pair[1]] + [pair[0] | pair[1]]
    came_back = lambda ids: 3 * sum(all_[i]["kind"] == "error" for i in ids) >= 2 * len(ids) and len({all_[i]["step"] for i in ids}) > 1
    out = [{"title": x["rule"].rstrip("."), "ids": sorted(x["ids"])} for x in lessons() if came_back(x["ids"])]
    for g in groups:
        if came_back(g) and not any(len(g & set(c["ids"])) >= 2 for c in out):
            ids = sorted(g)
            out.append({"title": next(all_[i]["title"] for i in ids if all_[i]["kind"] == "error"), "ids": ids})
    return sorted(out, key=lambda c: (-len(c["ids"]), c["ids"][0]))


def chain(c: dict, names: dict) -> str:
    all_ = by_id()
    nodes = "".join(f'<li><a href="#{i}">{shape(all_[i])}<b>{escape(names[all_[i]["step"]])}</b><span>{prose(all_[i]["title"])}</span></a></li>' for i in c["ids"])
    return f'<article class="chain"><h3>Came up {len(c["ids"])} times: {prose(c["title"])}</h3><ol>{nodes}</ol></article>'


# ---- time line -----------------------------------------------------------------------------------------------------

def timeline(p: Page, names: dict) -> str:
    """Steps in the order of their first entry; one lane for each finder; a mark for every entry, sorted by kind."""
    columns = list(dict.fromkeys(names[e["step"]] for e in entries()))
    totals = collections.Counter(e["found_by"] for e in entries())
    lanes = [f for f, _ in totals.most_common()]
    heads = "".join(f'<a class="lane" href="#entries" data-set="found" data-value="{f}">{glyph(FINDERS.get(f, "dash"))}<span>{escape(f)}</span><b>{totals[f]}</b></a>' for f in lanes)
    cols = ""
    for c in columns:
        here = [e for e in entries() if names[e["step"]] == c]
        cells = "".join('<div class="cell">' + "".join(f'<a href="#{e["id"]}" title="{escape(e["id"] + " " + e["title"])}">{shape(e)}<span class="vh">{escape(e["title"])}</span></a>'
                                                       for e in sorted((e for e in here if e["found_by"] == f), key=lambda e: (KINDS.index(e["kind"]), e["id"]))) + "</div>" for f in lanes)
        cols += f'<div class="col"><div class="cn">{escape(c)}<small>{here[0]["when"][8:10].lstrip("0")}.{here[0]["when"][5:7]}.</small></div>{cells}</div>'
    errors, by_reader, by_test = count(kind="error"), count(kind="error", found_by="independent reader"), count(kind="error", found_by="test")
    return (f'<figure><figcaption>Independent readers found {p.n(count(found_by="independent reader"), ",")} of {p.n(count(), ",")} entries, tests {p.n(count(found_by="test"), ",")}. '
            f'Of the {p.n(errors, ",")} errors, readers found {p.n(by_reader, ",")} and tests {p.n(by_test, ",")}.</figcaption>{kinds_key()}'
            f'<div class="tl" style="--lanes:{len(lanes)};--cols:{len(columns)}"><div class="col heads"><div class="cn"></div>{heads}</div>{cols}</div>'
            '<p class="note">Steps from left to right in the order of their first entry (on a narrow screen from top to bottom), with its day. Tap a mark to open the entry, a name to list everything that was found that way.</p></figure>')


# ---- entries -------------------------------------------------------------------------------------------------------

def source(s: str) -> str:
    """Link to a file of the repository with the words to look for; a commit has no page here and stands as text."""
    path, _, words = s.partition("#")
    tail = f' <span class="soft">look for: {escape(words)}</span>' if words else ""
    if COMMIT.fullmatch(path):
        return f'commit <code>{path}</code>{tail}'
    if not (D.ROOT / path).exists():
        return f'{escape(path.removeprefix("mock-l4/"))} <span class="soft">not here yet</span>'
    return link(path) + tail


def number(n: dict) -> str:
    v = n["value"]
    return f'<li><b>{prose(show(v, "3" if v == 0 or 1e-3 <= abs(v) < 1e6 else "e2"))}</b> {prose(n["unit"])}</li>'


def clause_words(e: dict) -> str:
    c = [str(x) for x in e["clause"]]
    numbers, others = [x for x in c if x.isdigit()], [CLAUSES[x] if x in ("method", "workflow") else x for x in c if not x.isdigit()]
    return ", ".join((["Clause" + ("s" if len(numbers) > 1 else "") + " " + ", ".join(numbers)] if numbers else []) + others)


def card(e: dict, names: dict) -> str:
    all_ = by_id()
    linked = "".join(f'<li><a href="#{i}">{shape(all_[i])}<span><span class="soft">{"before" if i < e["id"] else "after"}:</span> {prose(all_[i]["title"])}</span></a></li>' for i in sorted(e["links"]))
    figures = "".join(map(number, e.get("numbers", [])))
    verb = {"question": "raised", "decision": "taken"}.get(e["kind"], "found")
    by = {"nobody until later": f"{verb} by nobody until later", "unknown": "origin not recorded", "safety engineer": f"{verb} by the safety engineer", "independent reader": f"{verb} by an independent reader",
          "test": f"{verb} by a test", "metric": f"{verb} by a metric"}.get(e["found_by"], f"{verb} by the {e['found_by']}")
    return (f'<details class="entry" id="{e["id"]}" data-clause="{escape("|".join(map(str, e["clause"])))}" data-kind="{e["kind"]}" data-found="{escape(e["found_by"])}" data-step="{escape(names[e["step"]])}">'
            f'<summary><span class="qq">{prose(e["question"])}</span><span class="sit">{clause_words(e)}. Step: {escape(names[e["step"]]).lower()}.</span><span class="et">{shape(e)}<span>{prose(e["title"])}</span></span>'
            f'<span class="adv"><small>In a real project</small>{prose(e["in_a_real_project"])}</span></summary>'
            f'<div class="eb"><div><p class="an">{prose(e["answer"])}</p><p>{prose(e["why"])}</p><p><b>If nobody had seen it:</b> {prose(e["cost_if_missed"])}</p></div>'
            f'<div class="side">{f"<ul class={chr(34)}nums{chr(34)}>{figures}</ul>" if figures else ""}<p class="meta"><a href="#{e["id"]}">{e["id"]}</a>, {escape(e["when"])}. {e["kind"].capitalize()}, {escape(by)}. {clause_words(e)}. Step: {escape(names[e["step"]]).lower()}.</p>'
            f'<h4>Linked entries</h4><ul class="behind">{linked}</ul><details class="so"><summary>{len(e["sources"])} sources</summary><ul>{"".join(f"<li>{source(s)}</li>" for s in e["sources"])}</ul></details></div></div></details>')


def kinds_key() -> str:
    return '<ul class="key">' + "".join(f'<li>{glyph("disc", k)} {k} {sum(e["kind"] == k for e in entries())}</li>' for k in KINDS) + "</ul>"


def clause_grid() -> str:
    out = ""
    for c, name in CLAUSES.items():
        here = [e for e in entries() if c in map(str, e["clause"])]
        parts = "".join(f'<i class="k-{k}" style="flex:{n}"></i>' for k in KINDS if (n := sum(e["kind"] == k for e in here)))
        out += f'<a class="cb" id="clause-{c.replace(" ", "-")}" href="#clause-{c.replace(" ", "-")}" data-set="clause" data-value="{c}"><b>{f"Clause {c}" if c.isdigit() else c if c.startswith("Annex") else name}</b><span>{name if c.isdigit() or c.startswith("Annex") else "all clauses"}</span><span class="cc">{len(here)}</span><span class="sb">{parts}</span></a>'
    return f'{kinds_key()}<div class="cbs">{out}</div>'


def filters(names: dict) -> str:
    choose = lambda key, label, options: f'<label>{label} <select id="f-{key}"><option value="">all</option>{"".join(f"<option value={chr(34)}{escape(v)}{chr(34)}>{escape(t)}</option>" for v, t in options)}</select></label>'
    found = [f for f, _ in collections.Counter(e["found_by"] for e in entries()).most_common()]
    return ('<form class="filters" role="search" onsubmit="return false"><label class="find">Search <input type="search" id="f-q" placeholder="for example: tail, exposure, J-131" autocomplete="off"></label>'
            + choose("clause", "Clause", [(c, c if c.isdigit() or c.startswith("Annex") else n) for c, n in CLAUSES.items()]) + choose("kind", "Kind", [(k, k) for k in KINDS])
            + choose("found", "Found by", [(f, f) for f in found]) + choose("step", "Step", [(s, s) for s in dict.fromkeys(names.values())])
            + '<div class="fr"><p id="hits" role="status"></p><button type="button" id="f-clear" hidden>Clear filters</button><button type="button" id="test" aria-pressed="false">Test yourself</button></div></form>')


def terms() -> str:
    """The glossary of the README."""
    text = re.search(r"\*\*Terms\.\*\* (.+)", D.load(README))
    return f'<details class="terms"><summary>Words used here</summary><p>{prose(text[1])}</p></details>' if text else ""


def build() -> str:
    p, names = Page(), steps()
    symbols = "".join(f'<symbol id="g-{k}" viewBox="0 0 12 12">{v}</symbol>' for k, v in SHAPES.items())
    scale = D.found("mock-l4/rx1/contracts.py", r"SCALE = ([\d.]+)")
    back = chains()
    short = [c for c in back if len(c["ids"]) <= 3]
    fold = f'<details class="more"><summary>{len(short)} shorter ones</summary>{"".join(chain(c, names) for c in short)}</details>' if short else ""
    body = f"""<svg width="0" height="0" class="vh" aria-hidden="true">{symbols}</svg>
<header class="head"><h1>What the build of RX-1 taught</h1>
<p class="lead">{p.n(count(), ",")} entries: every question, decision, error and surprise of the work, wrong turns included. RX-1 is invented, its rates are {p.n(scale, ",")} times larger than realistic, and all reviewers were AI agents.</p></header>
<section id="lessons"><h2>{len(lessons())} things to do differently in a real project</h2><ol class="lessons">{"".join(lesson(p, x) for x in lessons())}</ol></section>
<section id="clauses"><h2>Work on a clause</h2>{clause_grid()}</section>
<section id="mistakes"><h2>Mistakes that came back</h2><p class="soft">Colour: kind of entry. Shape: who found it, as in the time line below.</p>{"".join(chain(c, names) for c in back if len(c["ids"]) > 3)}{fold}<details class="how"><summary>How a chain is found</summary><p>From the links between the entries: a lesson, or a group in which every entry belongs to three that all link to one another. At least two thirds must be errors, from more than one step.</p></details></section>
<section id="time"><h2>The build, and who saw what</h2>{timeline(p, names)}</section>
<section id="entries"><h2>All entries</h2>{filters(names)}{terms()}<div id="list">{"".join(card(e, names) for e in entries())}</div>
<p id="none" hidden>No entry fits. Change or clear the filters.</p><p id="again" hidden><button type="button" id="next">Next question</button></p>
<p class="soft">The record: {link(J, "journal.yaml")}, {link(README, "README.md")}, {link("mock-l4/record/archive", "archive")}.</p>{p.sources()}</section>"""
    nav = [("lessons", "Lessons"), ("clauses", "Clauses"), ("mistakes", "Mistakes"), ("time", "Time line"), ("entries", "Entries")]
    return document(p, "What the build of RX-1 taught", "Questions, answers and mistakes from the build of a mock SOTIF programme", nav, body, ["base.css", "journal.css"], ["common.js", "journal.js"], {})
