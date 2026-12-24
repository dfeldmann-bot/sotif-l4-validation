"""Learning record (record/journal.yaml, record/README.md, record/archive): schema, sources, completeness, nothing private."""
import os
import pathlib
import re
import sys

import pytest
import yaml

ROOT = pathlib.Path(__file__).resolve().parents[2]
RECORD = ROOT / "mock-l4" / "record"
sys.path.insert(0, str(ROOT / "knowledge"))
from check_sources import FORBIDDEN  # noqa: E402

KINDS = {"question", "decision", "error", "surprise", "limit"}
FOUND_BY = {"author", "test", "independent reader", "overseer", "safety engineer", "metric", "official run", "nobody until later", "unknown"}
STEPS = {"course", "plan", "official run", "T1", "T2", "T3a", "T3b", "T4", "T5", "T6", "T7", "T7c", "T8a", "T8b", "T8c", "T8d", "T8e", "T8s",
         "T9", "T10", "T11", "T12", "T13", "T14", "source check"}
TEXT = {"title": None, "question": 1, "answer": 3, "why": 2, "cost_if_missed": 1, "in_a_real_project": 2}   # field: most sentences
REQUIRED = {"id", "when", "kind", "clause", "step", "found_by", "sources", "links", *TEXT}
COMMIT = re.compile(r"[0-9a-f]{7,40}")
# Findings that a review calls critical (or blocker) or major. Every one must be cited by at least one entry.
FINDINGS = {
    "plan-review": [f"F{i}" for i in range(1, 14)],
    "plan-review-2": [f"N{i}" for i in range(1, 9)],
    "T1-review": ["C1", "M1", "M2", "M3", "M4"],
    "T4-review": [f"F{i}" for i in range(1, 10)],
    "T6-review": [f"CR-{i:02d}" for i in range(1, 12)] + [f"MA-{i:02d}" for i in range(1, 33)],
    "T6-review-2": [f"N-{i:02d}" for i in range(1, 7)] + ["MA-01", "MA-09"],
    "T7-review": ["C1", "C2"] + [f"M{i}" for i in range(1, 8)],
    "routes-review": [f"C{i}" for i in range(1, 10)] + [f"M{i}" for i in range(1, 21)],
    "T8b-review": ["C1", "C2"] + [f"M{i}" for i in range(1, 9)],
    "T8c-review": ["C-1"] + [f"MA-{i}" for i in range(1, 10)],
}
PRIVATE = {  # patterns, so that this file does not contain what it looks for
    "folder of the build machine": r"/mnt/[a-z]+-data|/root/|/home/claude",
    "session or internal id": r"session_\w{8,}|(?<!/)\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b",
    "e-mail address": r"(?<!noreply)@[\w-]+\.(?:com|de|org|net)\b",
    "number of hazards": r"\b\d{2,}(?:[,.]\d{3})?\s+(?:HBs?|HEs?|hazardous (?:behaviours|events)|logical scenarios)\b",
}


@pytest.fixture(scope="module")
def journal():
    return load(RECORD / "journal.yaml")


def load(path):
    return yaml.load(path.read_text(encoding="utf-8"), getattr(yaml, "CSafeLoader", yaml.SafeLoader))


def split(source: str) -> tuple[str, list[str]]:
    """'path#A,B' -> path, [A, B]."""
    path, _, anchors = source.partition("#")
    return path, [a.strip() for a in anchors.split(",") if a.strip()]


def all_sources(journal):
    return [(e["id"], s) for e in journal for s in e["sources"] + [n["source"] for n in e.get("numbers", [])]]


def sentences(text: str) -> int:
    return len([p for p in re.split(r"(?<=[.!?])[\"”]?\s+(?=[A-Z0-9\"“])", text.strip()) if p])


def test_schema(journal):
    bad = []
    for e in journal:
        bad += [f"{e.get('id')}: fields {sorted(set(e) ^ REQUIRED - {'numbers'})}"] if set(e) - {"numbers"} != REQUIRED else []
        bad += [f"{e['id']}: {f} = {e[f]}" for f, ok in (("kind", KINDS), ("found_by", FOUND_BY), ("step", STEPS)) if e[f] not in ok]
        bad += [f"{e['id']}: clause {c}" for c in e["clause"] if c not in {*range(5, 14), "Annex C", "method", "workflow"}]
        bad += [] if e["clause"] and e["sources"] else [f"{e['id']}: no clause or no source"]
        bad += [] if re.fullmatch(r"unknown|\d{4}-\d\d-\d\d( \d\d:\d\d)?", e["when"]) else [f"{e['id']}: when {e['when']}"]
        bad += [f"{e['id']}: {f} is empty or too long" for f, most in TEXT.items() if not e[f].strip() or most and sentences(e[f]) > most]
        bad += [f"{e['id']}: title"] if len(e["title"].split()) > 9 or e["title"][-1] in ".?" else []
        bad += [f"{e['id']}: number {n}" for n in e.get("numbers", [])
                if set(n) != {"value", "unit", "source"} or not isinstance(n["value"], (int, float))]
    assert bad == []


def test_ids_order_and_links(journal):
    ids = [e["id"] for e in journal]
    assert ids == [f"J-{i:03d}" for i in range(1, len(ids) + 1)]
    when = [e["when"] for e in journal if e["when"] != "unknown"]
    assert when == sorted(when), "entries stand in the order of time"
    assert [(e["id"], k) for e in journal for k in e["links"] if k not in ids or k == e["id"]] == []


def test_paths_and_anchors_exist(journal):
    texts, bad = {}, []
    for who, s in all_sources(journal):
        path, anchors = split(s)
        if COMMIT.fullmatch(path):
            continue
        if not (ROOT / path).is_file():
            bad.append(f"{who}: {path}")
            continue
        if anchors and path not in texts:
            texts[path] = (ROOT / path).read_text(encoding="utf-8")
        bad += [f"{who}: '{a}' is not in {path}" for a in anchors if not re.search(rf"(?<![A-Za-z0-9-]){re.escape(a)}(?![A-Za-z0-9])", texts[path])]
    assert bad == []


def test_commits_exist(journal):
    """Every cited commit stands in record/commits.tsv with date and subject (tools/commit_list.py), so the record can be read without the history."""
    lines = (ROOT / "mock-l4/record/commits.tsv").read_text(encoding="utf-8").splitlines()
    known = {line.split("\t")[0]: line.split("\t")[1:] for line in lines[1:]}
    commits = {split(s)[0] for _, s in all_sources(journal) if COMMIT.fullmatch(split(s)[0])}
    assert lines[0] == "commit\tdate\tsubject" and set(known) == commits
    assert all(len(v) == 2 and re.fullmatch(r"2026-\d\d-\d\d \d\d:\d\d", v[0]) and v[1] for v in known.values())


def test_every_finding_ruling_and_correction_is_in_the_record(journal):
    cited = {}
    for _, s in all_sources(journal):
        path, anchors = split(s)
        cited.setdefault(path, set()).update(anchors)
    wanted = {f"mock-l4/record/archive/reviews/{name}.md": ids for name, ids in FINDINGS.items()}
    wanted["mock-l4/LEDGER.md"] = re.findall(r"^- \*\*(R-\d\d)", (ROOT / "mock-l4/LEDGER.md").read_text(encoding="utf-8"), re.M)
    for name in ("corrections", "contradictions"):
        wanted[f"knowledge/{name}.yaml"] = [c["id"] for c in load(ROOT / f"knowledge/{name}.yaml")]
    assert all(wanted.values())
    assert [f"{path}: {i}" for path, ids in wanted.items() for i in ids if i not in cited.get(path, ())] == []


def test_readme_is_short_and_its_ids_exist(journal):
    text = (RECORD / "README.md").read_text(encoding="utf-8")
    assert len(text.splitlines()) <= 60
    assert set(re.findall(r"J-\d{3}", text)) <= {e["id"] for e in journal}
    links = [(RECORD / p).resolve() for p in re.findall(r"\]\(([^)#]+)", text) if "://" not in p]
    assert [p for p in links if not p.exists()] == []


def test_archive_is_marked_as_historical():
    files = list((RECORD / "archive").rglob("*"))
    assert [p.name for p in files if p.is_file() and p.suffix != ".md"] == []
    first = "Historical record. Later corrections: see journal and ledger."
    assert [p.name for p in files if p.is_file() and p.read_text(encoding="utf-8").split("\n")[0] != first] == []


def test_nothing_private():
    """Names come from the file in KB_FORBIDDEN_FILE (one per line), so that they do not stand in the repository."""
    extra = os.environ.get("KB_FORBIDDEN_FILE")
    names = pathlib.Path(extra).read_text(encoding="utf-8").splitlines() if extra else []
    patterns = PRIVATE | {f"term {k}": re.escape(t.strip()) for k, t in enumerate([*FORBIDDEN, *names]) if t.strip()}
    files = [p for p in RECORD.rglob("*") if p.is_file()]
    assert files
    texts = {p.relative_to(RECORD): p.read_text(encoding="utf-8") for p in files}
    assert [f"{p}: {what}" for p, text in texts.items() for what, pattern in patterns.items()
            if re.search(pattern, text, 0 if what in PRIVATE else re.I)] == []
