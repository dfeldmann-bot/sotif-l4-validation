"""The three pages: they build, need nothing from outside, link to files that exist, and show the numbers of the files."""
import html
import json
import os
import pathlib
import random
import re
import shutil
import subprocess
import sys

import numpy as np
import pytest

from rx1 import kernels_ref
from rx1.report import build, chain, data, verdicts
from rx1.report.html import SUPER
from rx1.report.tex import mathml
from rx1.stats.bounds import poisson_factor

ROOT = pathlib.Path(__file__).resolve().parents[2]
STATIC = ROOT / "mock-l4" / "rx1" / "report" / "static"
sys.path.insert(0, str(ROOT / "knowledge"))
from check_sources import FORBIDDEN  # noqa: E402

NAMES = list(build.PAGES)
WITHDRAWN = ("0.06 %", "0.000624", "none of them is right", "driving more", "can hurt", "make the verdict worse",
             "process is safe, but", "cannot say yes", "same protection per encounter")                          # statements that the reviews corrected (R-17, R-18)


@pytest.fixture(scope="module")
def pages(tmp_path_factory):
    """{file name: text}, freshly built."""
    return {f.name: f.read_text(encoding="utf-8") for f in build.build(tmp_path_factory.mktemp("site"))}


def numbers(text):
    return json.loads(re.search(r'<script type="application/json" id="numbers">(.*?)</script>', text, re.S).group(1))


def shown(text):
    """The value of a printed number: '7.4', '1,000', '8 %', '1.6·10⁻⁶'."""
    back = {v: chr(k) for k, v in SUPER.items()}
    text = re.sub(r"·10([⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "e" + "".join(back[ord(c)] for c in m.group(1)), text.replace(",", "").removesuffix(" %"))
    digits = re.sub(r"e.*", "", text)
    step = 10.0 ** -(len(digits.split(".")[1]) if "." in digits else 0) * 10.0 ** (int(text.split("e")[1]) if "e" in text else 0)
    zeros = len(digits) - len(digits.rstrip("0")) if "." not in digits else 0          # 1,870,000 stands for a rounded number
    return float(text), step * 10.0**zeros


def check_numbers(text, sample=None):
    items = [d for d in numbers(text) if d["r"]]
    for d in items if sample is None else random.Random(1).sample(items, min(sample, len(items))):
        value = data.evaluate(d["x"], [data.resolve(f, p) for f, p in d["r"]])
        printed, step = shown(d["t"])
        assert value == pytest.approx(d["v"], rel=1e-9), d
        assert abs(printed - value) <= 0.51 * step, d


@pytest.mark.parametrize("name", NAMES)
def test_one_file_without_requests(pages, name):
    text = pages[name]
    assert len(text.encode()) < 1.5e6
    outside = [m for m in re.findall(r"<(?!a\b)[a-z]+\b[^>]*?\b(?:src|href|data|poster|action)=[\"']([^\"']+)", text) if not m.startswith(("data:", "#"))]
    assert outside == []
    assert not re.search(r"@import|url\((?!data:)|\bfetch\(|XMLHttpRequest|sendBeacon|WebSocket|import\(", text)


@pytest.mark.parametrize("name", NAMES)
def test_links_resolve(pages, name):
    text = pages[name]
    ids = re.findall(r'\bid="([^"]+)"', text)
    assert len(ids) == len(set(ids)), "an id is used twice"
    broken = []
    for link in map(html.unescape, re.findall(r'<a [^>]*?href="([^"]+)"', text)):
        if re.match(r"https?://", link):
            continue
        target, _, anchor = link.partition("#")
        if target and target not in NAMES and not (ROOT / "mock-l4" / "site" / target).resolve().exists():
            broken.append(link)
        if not target and anchor not in ids:
            broken.append(link)
        if target in NAMES and anchor and f'id="{anchor}"' not in pages[target]:
            broken.append(link)
    assert broken == []


@pytest.mark.parametrize("name", NAMES)
def test_numbers_equal_the_files(pages, name):
    text = pages[name]
    check_numbers(text)
    stored = numbers(text)
    printed = re.findall(r'<span class="n" data-n="(\d+)">([^<]*)</span>', text)
    assert len(printed) > 20 and all(stored[int(i)]["t"] == t for i, t in printed)


@pytest.mark.parametrize("name", NAMES)
def test_stored_page_is_up_to_date(name):
    """Twenty numbers of the page in site/, compared with the files as they are now."""
    page = ROOT / "mock-l4" / "site" / name
    if not page.exists():
        pytest.skip("not generated")
    check_numbers(page.read_text(encoding="utf-8"), sample=20)


@pytest.mark.parametrize("name", NAMES)
def test_no_forbidden_name(pages, name):
    extra = os.environ.get("KB_FORBIDDEN_FILE")
    terms = [t.lower() for t in FORBIDDEN] + ([t.strip().lower() for t in pathlib.Path(extra).read_text(encoding="utf-8").splitlines() if t.strip()] if extra else [])
    assert [k for k, t in enumerate(terms) if t in pages[name].lower()] == []


def test_map_holds_every_route_source_status_and_contradiction(pages):
    text = pages["sotif-map.html"]
    for step in data.load("knowledge/routes.yaml"):
        assert f'id="{step["id"]}"' in text
        assert all(f'id="r-{step["id"]}.{r["id"]}"' in text for r in step["routes"])
    executed = len(re.findall(r'class="route"[^>]*data-run="1"', text))
    rows = [data.entry(data.ROUTES, "routes", i) for i in data.route_results().values()]
    assert executed == len(rows) == sum(s["executed"] for s in data.entry(data.ROUTES, "summary").values())
    assert all(html.escape(r["mark"]["word"]) in text for r in rows) and all(html.escape(rule) in text for rule in data.entry(data.ROUTES, "rules").values())
    assert not re.search(r"<span>(right|wrong)( answer)?</span>", text)
    assert len(re.findall(r'<article class="contra"', text)) == len(data.load("knowledge/contradictions.yaml"))
    unread = [s for s in data.load("knowledge/sources.yaml") if s["status"] in ("secondary", "not_read")]
    listed = text.split('class="srcs all"')[1]
    assert len(re.findall(r'class="read weak"', listed.split("</ul>")[0])) == len(unread)


def files_replaced(monkeypatch, content):
    """Let data.load see other files: {file: content}; None = the file does not exist."""
    load = data.load

    def patched(file):
        if file in content:
            if content[file] is None:
                raise data.Missing(file)
            return content[file]
        return load(file)
    monkeypatch.setattr(data, "load", patched)


def test_no_metric_is_met_without_scorecard(monkeypatch):
    files_replaced(monkeypatch, {data.SCORECARD: None})
    rows = chain.scorecard()
    assert {f"M{i}" for i in range(1, 15) if i != 5} <= {m["id"] for m in rows} and {m["status"] for m in rows} == {"not measured"}
    text = chain.build()
    assert 'class="metric met"' not in text and text.count('class="metric not"') == len(rows)


def test_scorecard_shows_missed_metrics_first_with_reason(monkeypatch):
    files_replaced(monkeypatch, {data.SCORECARD: {"metrics": [
        {"id": "M1", "sentence": "Every link resolves.", "threshold": "100 %", "value": 1.0, "status": "met", "evidence": "evidence/audit/routes.json"},
        {"id": "M6", "sentence": "Safe systems are accepted.", "threshold": "80 %", "value": 0.125, "status": "missed", "evidence": ["evidence/audit/routes.json"], "reason": "Too few rows."}]}})
    score = chain.build().split('<section id="score">')[1]
    assert score.index('id="score-M6"') < score.index('id="score-M2"') < score.index('id="score-M1"')
    assert "Too few rows." in score and "0.125" in score and "1 missed, 13 not measured, 1 met" in score


def test_unknown_status_is_an_error(monkeypatch):
    files_replaced(monkeypatch, {data.SCORECARD: {"metrics": [{"id": "M1", "status": "almost"}]}})
    with pytest.raises(ValueError):
        chain.scorecard()


def test_first_screen_says_whether_it_is_closed(pages):
    """Headline, the four closures, their metrics and states come from the scorecard."""
    top = pages["index.html"].split('<table class="dec">')[0]
    closure, rows = data.load(data.SCORECARD)["closure"], {m["id"]: m for m in chain.scorecard()}
    assert f"<h1>RX-1 is {'' if closure['closed'] else 'not '}closed</h1>" in top
    cells = re.findall(r'<div class="part (\w+)"><h3>(S\d) (.*?) <span.*?</h3><p>(.*?)</p><ul class="chips">(.*?)</ul></div>', top, re.S)
    assert [(state, i, name) for state, i, name, _, _ in cells] == [(x["state"], x["id"], x["name"]) for x in closure["parts"]]
    for (_, _, _, why, chips), part in zip(cells, closure["parts"]):
        assert why and re.findall(r'href="#score-(M\d+[ab]?)".*?class="vh">(.*?)</span>', chips) == [(i, rows[i]["status"]) for i in part["metrics"]]


@pytest.mark.parametrize("state, broken", [("holds", 0), ("fails", 4), ("open", 4)])
def test_ring_is_closed_only_if_all_parts_hold(monkeypatch, state, broken):
    file = data.load(data.SCORECARD)
    parts = [x | {"state": state} for x in file["closure"]["parts"]]
    files_replaced(monkeypatch, {data.SCORECARD: file | {"closure": {"closed": not broken, "parts": parts}}})
    text = chain.build()
    assert ("<h1>RX-1 is closed</h1>" in text) == (not broken)
    assert text.split('<svg class="ring"')[1].split("</svg>")[0].count("<path") == 4 + broken


def test_first_screen_names_the_doubts_beside_the_verdict(pages):
    """Three bounds on fatal harm to pedestrians: in the verdict, with blind detection (AS-02), with recognition failing together with detection (DF-05)."""
    part = pages["index.html"].split('id="why">')[1].split("</aside>")[0]
    c = data.load(data.evidence("R1.2", "verdict"))["result"]["criteria"]["AC-ped-fatal"]
    want = [c["total_upper"], c["total_upper"] - c["U"] + c["U_blind_detection"], c["total_upper_if_recognition_fails_with_detection"]]
    shown_ = [numbers(pages["index.html"])[int(i)]["v"] for i in re.findall(r'class="m bound"[^>]*data-n="(\d+)"', part)]
    assert shown_ == pytest.approx([x / c["limit"] for x in want])
    listed = [c[k] / c["limit"] for k in ("U", "U_blind_detection")]
    assert re.search(rf"its part for unlisted conditions alone from {listed[0]:.2f} to {listed[1]:.2f} A", re.sub(r"<[^>]+>", "", part))
    assert "TEST-101" in part and "No check failed" in part and "the same equations" in part and "No human assessor" in part


def test_page_says_what_rejects_a_release(pages):
    """R1.1: the best estimates and the tail models, each alone. The same words stand at the claim and in Clause 12, and the table shows what blocks R1.2."""
    text = pages["index.html"]
    result = {r: data.load(data.evidence(r, "verdict"))["result"] for r in ("R1.1", "R1.2")}
    high = sum(c["total_point"] / c["limit"] > 0.9 for c in result["R1.1"]["criteria"].values())
    words = f"<b>Two things reject R1.1, and each alone is enough:</b> the best estimate is above 0.9 A in {high} of 6 criteria, and no tail model fits in LS-01 and LS-02."
    assert high == 6 and result["R1.1"]["failed_checks"] == ["At least one tail family fits"] and text.count(words) == 2
    broken = sum(data.true_risk("R1.1", ac).value > c["limit"] for ac, c in data.criteria().items())
    assert f"In truth only {broken} of 6 criteria are broken, both for pedestrians." in text.split('id="claim-R1.1"')[1].split('id="claim-R1.2"')[0]
    table = text.split('id="c12"')[1].split("</table>")[0]
    assert table.index("alone rejects a release") < table.index("Best estimate") < table.index("At least one tail family fits") < table.index("alone blocks a yes") < table.index("TEST-101")


def test_every_alarm_says_what_it_is(pages):
    """Each row of Clause 13 names the kind of its alarm in words, not only by its mark."""
    alarms = data.load(data.evidence("R1.1", "operation"))["result"]["alarms_on_the_drive"]
    rows = re.findall(r"<b>(SPI-\d+), (single find|rate):</b>", pages["index.html"].split('id="c13"')[1].split("</section>")[0])
    assert rows == [(a["spi"], "single find" if a["kind"] == "single find" else "rate") for a in alarms]


def test_protection_differs_between_the_groups(pages):
    """Allowed serious harm per situation: 0.8 A over the encounters per hour of the group."""
    share, per = data.found(*chain.STATED["share"]).value, {}
    for ac, c in data.criteria().items():
        if c["tier"] == "serious":
            per[c["harm_group"]] = share * c["limit"] / sum(d["e_k"]["value"] for d in data.scenarios().values() if d["harm_group"] == c["harm_group"])
    part = pages["index.html"].split('id="c65"')[1].split("</section>")[0]
    for g in ("two_wheeler", "pedestrian"):
        assert re.search(rf">{per[g] / per['occupant']:.0f}</span> times", part)


def test_false_release_outside_the_claim_stands_beside_the_false_release(pages):
    """M5b is always the next metric after M5a, with the state that the scorecard file gives."""
    text, state = pages["index.html"], {m["id"]: m["status"] for m in data.load(data.SCORECARD)["metrics"]}
    order = re.findall(r'<article class="metric (\w+)" id="score-(M\d+[ab]?)"', text)
    assert order[order.index((state["M5a"], "M5a")) + 1] == (state["M5b"], "M5b")
    asked = re.findall(r'<p><i class="m truth inl"></i>.*?<a href="#score-(M\d+[ab]?)">', text)
    assert all(asked[i + 1] == "M5b" for i, m in enumerate(asked) if m == "M5a") and "M5a" in asked


def test_picture_of_the_missing_yes(pages):
    """Every point of the operating characteristic and every other world is in the picture, and R1.2 stands at zero."""
    part = pages["index.html"].split('<section id="yes">')[1].split("</section>")[0]
    m6 = data.load(verdicts.OC)["M6"]
    worlds = sum(len(g["by_world"]) for g in m6["random_worlds"]["groups"].values())
    assert part.count('class="world"') == 2 * worlds and part.count('class="gem"') == 2 * len(data.RELEASES)
    full = m6["beside"]["R1.2 of RX-1 as it is, full programmes"]
    assert f">R1.2: {full['accept']['count']} yes in {full['programmes']}</text>" in part
    assert ("No unsafe system got a yes" in part) == (verdicts.wrong_yes() == 0)


@pytest.mark.parametrize("name", ["index.html", "sotif-map.html"])
def test_no_withdrawn_statement(pages, name):
    text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"<(script|style).*?</\1>", " ", pages[name], flags=re.S))).split()).lower()
    assert [w for w in WITHDRAWN if re.search(r"(?<![\d.])" + re.escape(w.lower()), text)] == []


def test_page_without_any_evidence_claims_nothing(monkeypatch):
    files_replaced(monkeypatch, {data.evidence(r, s): None for r in data.RELEASES for s in ("plan", "exposure", "credibility", "known", "random", "surprise", "verdict", "operation")})
    text = chain.build()
    assert "No release has been decided yet." in text and "rejected</" not in text and "accepted</" not in text


def test_true_risk_is_that_of_the_audit():
    truth = pytest.importorskip("rx1.audit.truth")
    for release in data.RELEASES:
        risk = truth.risk(release)
        assert {ac: data.true_risk(release, ac).value for ac in risk} == pytest.approx(risk, rel=1e-12)


def test_formulas():
    assert "<mfrac>" in mathml(r"\frac{1}{N}") and "<munderover>" in mathml(r"\sum_{i=1}^n x_i")
    with pytest.raises(ValueError):
        mathml(r"\unknown x")


def node(script, stdin):
    if not shutil.which("node"):
        pytest.skip("no node")
    done = subprocess.run(["node", "-e", (STATIC / "k1.js").read_text(encoding="utf-8") + script], input=json.dumps(stdin), capture_output=True, text=True, check=True)
    return json.loads(done.stdout)


READ = 'const d = JSON.parse(require("fs").readFileSync(0, "utf8"));'


def test_js_crossing_equals_python():
    """1,000 cases: 250 for each crossing scenario, uniform in its ranges."""
    names = ["v0", "s0", "t_arr", "v_act", "W", "y_open", "t_sys", "a", "age", "D"]
    rng, cases, want = np.random.default_rng(7), [], []
    for ls in ("LS-01", "LS-02", "LS-03", "LS-04"):
        d = data.scenarios()[ls]
        lo, hi = (np.array([d["variables"][i][k] for i in range(10)], float) for k in ("lo", "hi"))
        X = lo + (hi - lo) * rng.random((250, 10))
        L_e, L_p = d.get("L_e", 0.0), d.get("L_p", 0.0)
        g, v, hb = kernels_ref._k1_crossing(type("P", (), {"L_e": L_e, "L_p": L_p}), X)
        ps, pf = kernels_ref.injury_probability(kernels_ref.Injury.PED, v, X[:, 8])
        cases += [dict(zip(names, x)) | {"L_e": L_e, "L_p": L_p} for x in X.tolist()]
        want += list(zip(g, v, hb, g <= 0, ps, pf))
    curve = kernels_ref.VRU_CURVES[kernels_ref.Injury.PED]
    got = node(READ + "console.log(JSON.stringify(d.cases.map(x => { const r = RX1.crossing(x, x.L_e, x.L_p); return [r.g, r.v_imp, r.hb, r.coll, ...RX1.injury(r.v_imp, x.age, d.curve)]; })))",
               {"cases": cases, "curve": curve})
    want = np.array(want, float)
    assert 20 < want[:, 3].sum() < 980 and 20 < want[:, 2].sum() < 980
    np.testing.assert_allclose(np.array(got, float), want, rtol=1e-9, atol=1e-9)


def test_js_poisson_bound_equals_python():
    cases = [(k, a) for k in (0, 1, 2, 7, 30, 671) for a in (0.05, 0.0025, 0.00059)]
    got = node(READ + "console.log(JSON.stringify(d.map(c => RX1.poissonUpper(c[0], c[1]))))", cases)
    np.testing.assert_allclose(got, [poisson_factor(k, 1 - a) for k, a in cases], rtol=1e-9)
