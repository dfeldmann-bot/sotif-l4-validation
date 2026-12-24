"""The learning record as a page: every entry is there, counts and chains follow from the file, filters and links work without a server."""
import collections
import html
import json
import re
import shutil
import subprocess

import pytest

from rx1.report import data, journal
from rx1.report.html import STATIC

KEYS = ("clause", "kind", "found", "step")


@pytest.fixture(scope="module")
def page():
    return journal.build()


@pytest.fixture(scope="module")
def record():
    return data.load(data.JOURNAL)


def cards(page):
    """{id: (attributes, html of the entry)}"""
    parts = re.split(r'(?=<details class="entry" )', page.split('<div id="list">')[1].split('<p id="none"')[0])[1:]
    return {re.search(r'id="(J-\d+)"', c)[1]: ({k: html.unescape(re.search(rf'data-{k}="([^"]*)"', c)[1]) for k in KEYS}, c) for c in parts}


def plain(text):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", text)))


def test_every_entry_is_complete(page, record):
    found = cards(page)
    assert list(found) == [e["id"] for e in record]
    for e in record:
        attributes, text = found[e["id"]]
        assert attributes["clause"].split("|") == [str(c) for c in e["clause"]] and attributes["kind"] == e["kind"] and attributes["found"] == e["found_by"]
        words = plain(text)
        for field in ("title", "question", "answer", "why", "cost_if_missed", "in_a_real_project"):
            assert plain(journal.prose(e[field])) in words, (e["id"], field)
        assert re.findall(r'<li><a href="#(J-\d+)">', text) == sorted(e["links"])
        assert text.count("<li>") == len(e["links"]) + len(e["sources"]) + len(e.get("numbers", []))


def test_counts_equal_the_file(page, record):
    total = lambda **want: sum(all(e[k] == v for k, v in want.items()) for e in record)
    title = plain(re.search(r"<figcaption>(Independent.*?)</figcaption>", page)[1])
    assert [int(n) for n in re.findall(r"\d+", title)] == [total(found_by="independent reader"), len(record), total(found_by="test"), total(kind="error"),
                                                          total(kind="error", found_by="independent reader"), total(kind="error", found_by="test")]
    for c in journal.CLAUSES:
        shown = re.search(rf'data-set="clause" data-value="{c}">.*?<span class="cc">(\d+)</span>', page)[1]
        assert int(shown) == sum(c in map(str, e["clause"]) for e in record)
    for f, n in collections.Counter(e["found_by"] for e in record).items():
        assert re.search(rf'data-set="found" data-value="{f}">.*?<b>(\d+)</b>', page)[1] == str(n)


def test_time_line_has_one_mark_per_entry(page, record):
    marks = re.findall(r'<a href="#(J-\d+)" title=', page)
    assert sorted(marks) == [e["id"] for e in record]
    kinds = {e["id"]: e["kind"] for e in record}
    shapes = {e["id"]: journal.FINDERS[e["found_by"]] for e in record}
    drawn = re.findall(r'<a href="#(J-\d+)" title="[^"]*"><svg class="g k-(\w+)"[^>]*><use href="#g-(\w+)"/>', page)
    assert len(drawn) == len(record) and all(kinds[i] == k and shapes[i] == s for i, k, s in drawn)


def test_every_value_has_a_name_and_a_shape(record):
    assert {str(c) for e in record for c in e["clause"]} <= set(journal.CLAUSES)
    assert {e["found_by"] for e in record} <= set(journal.FINDERS) and {e["kind"] for e in record} <= set(journal.KINDS)
    assert set(journal.FINDERS.values()) == set(journal.SHAPES)


def test_lessons_come_from_the_readme(page):
    lessons, text = journal.lessons(), data.load(data.RECORD)
    assert len(lessons) == len(re.findall(r"^\d+\. \*\*", text, re.M)) == page.count('<li class="lesson">') > 0
    for x in lessons:
        assert plain(x["rule"]) in plain(text).replace("**", "") and all(i in journal.by_id() for i in x["ids"])
    assert page.count('<div class="mini">') + page.count('</h3><p>') >= len(lessons)


def test_chains_follow_the_rule(page, record):
    all_, back = journal.by_id(), journal.chains()
    assert back and page.count('<article class="chain">') == len(back)
    for c in back:
        errors, steps = sum(all_[i]["kind"] == "error" for i in c["ids"]), {all_[i]["step"] for i in c["ids"]}
        assert 3 * errors >= 2 * len(c["ids"]) and len(steps) > 1 and c["ids"] == sorted(c["ids"])
        assert f"Came up {len(c['ids'])} times: {plain(journal.prose(c['title']))}" in plain(page)
    error_bar = next(c for c in back if "J-131" in c["ids"])
    assert set(error_bar["ids"]) == set(next(x for x in journal.lessons() if "J-131" in x["ids"])["ids"])


def test_source_links(record):
    assert journal.source("7219049") == "commit <code>7219049</code>"
    assert 'href="../LEDGER.md"' in journal.source("mock-l4/LEDGER.md#R-07,R-08") and "look for: R-07,R-08" in journal.source("mock-l4/LEDGER.md#R-07,R-08")
    assert "href" not in journal.source("mock-l4/no-such-file.md")


def test_size(page):
    assert len(page.encode()) < 1e6


# A very small document for journal.js: enough to run search, filters, links and the question mode in node.
DOM = """
const d = JSON.parse(require("fs").readFileSync(0, "utf8"));
const make = (over = {}) => Object.assign({ value: "", textContent: "", hidden: false, open: false, dataset: {}, on: {}, set: {},
  classList: { toggle() {} }, setAttribute(k, v) { this.set[k] = v; }, removeAttribute(k) { delete this.set[k]; }, focus() {}, scrollIntoView() {},
  addEventListener(k, f) { this.on[k] = f; }, matches: () => false }, over);
const ids = {};
for (const i of ["f-q", "f-clause", "f-kind", "f-found", "f-step", "hits", "f-clear", "test", "list", "next", "entries", "none", "again"]) ids[i] = make();
const cards = d.cards.map(c => make({ id: c.id, textContent: c.text, dataset: c.data, matches: s => s === ".entry" }));
cards.forEach(c => { ids[c.id] = c; });
const chooser = make({ dataset: { set: "clause", value: "11" } }); ids["clause-11"] = chooser;
const page = {};
globalThis.document = { querySelector: s => ids[s.slice(1)], querySelectorAll: s => s === ".entry" ? cards : [chooser], getElementById: i => ids[i] || null, addEventListener(k, f) { page[k] = f; } };
globalThis.location = { hash: d.hash }; globalThis.addEventListener = (k, f) => { page[k] = f; };
const seen = () => cards.filter(c => !c.hidden).map(c => c.id);
"""


def run(page, script, hash_=""):
    if not shutil.which("node"):
        pytest.skip("no node")
    stdin = {"hash": hash_, "cards": [{"id": i, "data": a, "text": plain(t)} for i, (a, t) in cards(page).items()]}
    done = subprocess.run(["node", "-e", DOM + (STATIC / "journal.js").read_text(encoding="utf-8") + script], input=json.dumps(stdin), capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


def test_filters(page, record):
    script = """
    const put = (k, v) => { ids["f-" + k].value = v; ids["f-" + k].on.input(); };
    const out = { all: seen() };
    put("clause", "11"); out.clause = seen(); put("kind", "error"); out.both = seen(); out.hits = ids.hits.textContent;
    ids["f-clear"].on.click(); out.cleared = seen();
    put("found", "test"); out.test = seen(); ids["f-clear"].on.click(); put("q", "J-131"); out.q = seen(); put("q", "xyzzy"); out.none = [seen(), ids.none.hidden];
    console.log(JSON.stringify(out));"""
    out, everything = run(page, script), [e["id"] for e in record]
    assert out["all"] == out["cleared"] == everything
    assert out["clause"] == [e["id"] for e in record if 11 in e["clause"]]
    assert out["both"] == [e["id"] for e in record if 11 in e["clause"] and e["kind"] == "error"] and out["hits"] == f"{len(out['both'])} of {len(record)} entries"
    assert out["test"] == [e["id"] for e in record if e["found_by"] == "test"]
    assert "J-131" in out["q"] and out["none"] == [[], False]


def test_a_link_opens_its_entry_and_a_clause_filters(page, record):
    out = run(page, 'console.log(JSON.stringify([ids["J-123"].open, ids["J-122"].open]));', "#J-123")
    assert out == [True, False]
    assert run(page, "console.log(JSON.stringify(seen()));", "#clause-11") == [e["id"] for e in record if 11 in e["clause"]]


def test_questions_come_one_by_one_without_repetition(page, record):
    script = """
    ids["f-found"].value = "test"; ids["f-found"].on.input(); ids.test.on.click();
    const out = [seen()]; for (let i = 1; i < d.cards.filter(c => c.data.found === "test").length; i++) { ids.next.on.click(); out.push(seen()); }
    ids.test.on.click(); console.log(JSON.stringify([out, seen()]));"""
    asked, after = run(page, script)
    wanted = [e["id"] for e in record if e["found_by"] == "test"]
    assert all(len(a) == 1 for a in asked) and sorted(a[0] for a in asked) == wanted == after
