"""Load, check and trace the work products of RX-1 (mock-l4/workproducts/*.yaml).

    load_all(path) -> {file stem: content}      duplicate keys are an error
    validate(wp)   -> list of problems          schema, ids, dead references, unlabelled numbers, forbidden terms, MECE rule,
                                                trigger regions, corner tests, budget shares
    graph(wp)      -> {"nodes", "edges"}        every link is stored once in the YAML and read here
    orphans(graph) -> [(id, missing neighbour)]
    coverage(wp)   -> {"M1": ..., "M2": ...}     SPEC section 2
    assign(rule, combination), mece(wp)         encounter type -> logical scenario
Command line: python3 -m rx1.trace [folder] [--no-evidence]; exit code 1 if anything is wrong. Without evidence files M1 is
not met; --no-evidence asks only whether the definitions are closed.
"""
from __future__ import annotations

import argparse
import itertools
import json
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

from .contracts import EVIDENCE_STEPS, ID_PATTERNS

WP_DIR = Path(__file__).resolve().parents[1] / "workproducts"
EVIDENCE_DIR = WP_DIR.parent / "evidence"
SOURCES = WP_DIR.parents[1] / "knowledge" / "sources.yaml"

# Ids that only the work products use; the shared ones are in contracts.ID_PATTERNS.
LOCAL_PATTERNS = {
    "WP": r"WP-\d\d", "ODD": r"ODD-\d\d", "EL": r"EL-\d\d", "MRM": r"MRM-[A-C]", "HZ": r"HZ-\d\d", "LOSS": r"LOSS-\d", "SH": r"SH-\d",
    "UCA": r"UCA-\d\d", "OS": r"OS-\d\d", "MU": r"MU-\d\d", "IQ": r"IQ-\d\d", "AS": r"AS-\d\d", "RC": r"RC-\d\d", "IF": r"IF-\d\d",
}
PATTERNS = {**ID_PATTERNS, **LOCAL_PATTERNS}
TOKEN = re.compile(r"(?<![\w-])(?:%s)(?![\w-]|\.\d)" % "|".join(f"(?P<{t}>{p})" for t, p in PATTERNS.items()))

LABEL = re.compile(r"(sourced:(?P<id>[a-z0-9_]+)|derived|ASSUMPTION|synthetic)( \(.+\))?")
REQ_FORM = re.compile(r"In [^,]+(?:, [^,]+)*?, when .+, RX-1 shall .+ with .+\.")
UNIT = r"(?:%|m/s²|m/s|km/h|mm/h|°C|per hour|per year|hours?|minutes?|seconds?|vehicles|runs|months?|years?|m|s|h|Hz)"
QUANTITY = re.compile(rf"(?<![\w.,/-])\d+(?:[.,]\d+)?(?:e-?\d+)?\s?{UNIT}(?![\w/])")
NUMBER_AS_TEXT = re.compile(r"[-+]?\d+(?:\.\d+)?[eE][-+]?\d+")
# Numbers under these keys are indices or references, not quantities.
STRUCTURAL = {"kernel", "parent", "version", "factor", "factors", "level", "seed"}

# Terms that must not occur in any work product. The audit can pass more words to validate().
FORBIDDEN = {
    "unfinished text": r"\b(TODO|TBD|FIXME|XXX|lorem)\b",
    "overclaim": r"\b(SOTIF is solved|SOTIF solved|risk-free|zero risk|100 % safe)\b",
    "company, contact": r"(\bGmbH\b|\bInc\.|\bLtd\b|[\w.]+@[\w-]+\.\w+)",
}
FORBIDDEN_RE = {k: re.compile(v, re.IGNORECASE if k != "unfinished text" else 0) for k, v in FORBIDDEN.items()}

# (file, section, id type, required fields). A nested section is written with a dot.
STIPULATED = "absent in this world (stipulated)"
SCHEMA = (
    ("cl05_specification", "odd", "ODD", ("attribute", "limit", "monitor", "at_exit", "label")),
    ("cl05_specification", "architecture", "EL", ("name", "task", "known_limitation")),
    ("cl05_specification", "minimal_risk_manoeuvres", "MRM", ("name", "use", "end_state")),
    ("cl06_hazards", "hazardous_behaviours", "HB", ("name", "definition", "threshold", "status")),
    ("cl06_hazards", "hazop", "HZ", ("behaviour", "guideword", "deviation", "hb")),
    ("cl06_hazards", "stpa.losses", "LOSS", ("text",)),
    ("cl06_hazards", "stpa.system_hazards", "SH", ("text", "losses")),
    ("cl06_hazards", "stpa.unsafe_control_actions", "UCA", ("controller", "action", "type", "context", "hazard", "hb", "cause")),
    ("cl06_hazards", "situations", "OS", ("text",)),
    ("cl06_hazards", "hazardous_events", "HE", ("hb", "situation", "harm_group", "severity", "controllability", "status")),
    ("cl06_hazards", "misuse", "MU", ("actor", "kind", "text", "cause", "effect", "handled_by")),
    ("cl06_hazards", "acceptance_criteria", "AC", ("harm_group", "tier", "limit", "unit", "he", "rationale", "label")),
    ("cl06_scenarios", "scenarios", "LS", ("name", "he", "hb", "kernel", "injury", "harm_group", "mode", "L_e", "speed_policy", "encounter",
                                           "e_k", "lam_plan", "variables", "factors")),
    ("cl07_triggers", "functional_insufficiencies", "FI", ("name", "kind", "element")),
    ("cl07_triggers", "triggering_conditions", "TC", ("name", "ls", "hb", "fi", "route", "how_found", "region", "label")),
    ("cl07_triggers", "interactions", "IQ", ("ls", "factors", "question")),
    ("cl08_measures", "measures", "MOD", ("name", "release", "kind", "tc", "mechanism", "residual_risk", "side_effects", "test")),
    ("cl08_requirements", "requirements", "REQ", ("text", "hb", "release", "test")),
    ("cl09_strategy", "validation_targets", "VT", ("ac", "rule", "ev")),
    ("cl09_strategy", "evidence", "EV", ("step", "clause", "produces", "claims")),
    ("cl10_tests", "tests", "TEST", ("name", "kind", "method", "pass", "ev")),
    ("cl12_argument", "claims", "CLAIM", ("text", "argument")),
    ("cl12_argument", "assumptions", "AS", ("text", "claims", "if_wrong")),
    ("cl12_argument", "defeaters", "DEF", ("text", "claims", "status", "owner", "answer")),
    ("cl12_argument", "open_items", "OPEN", ("text", "counts_for", "owner", "release_condition", "state", "claims")),
    ("cl12_argument", "readiness", "RC", ("question", "clause", "ev")),
    ("cl12_argument", "review_records", "WP", ("author_check", "first_assessment", "changed", "independent_review")),
    ("cl13_operation", "indicators", "SPI", ("name", "kind", "metric", "threshold", "claims", "action", "owner")),
    ("clause_checklist", "objectives", "CL", ("objective", "kind", "pages", "text")),
    ("clause_checklist", "work_products", "WP", ("name", "clause", "files", "ev")),
    ("interfaces", "interfaces", "IF", ("document", "hands_over", "expects", "knowledge", "clauses")),
)
ALLOWED = {
    ("HB", "status"): {"active", "interface"}, ("HE", "status"): {"active", STIPULATED, "outside the claim"},
    ("LS", "mode"): {"encounter", "hb_event"}, ("TC", "route"): {"inductive", "deductive", "search", "misuse", "field"},
    ("FI", "kind"): {"specification", "performance"}, ("REQ", "release"): {"R1.0", "R1.1", "R1.2"}, ("MOD", "release"): {"R1.1", "R1.2"},
    ("DEF", "status"): {"decided by evidence", "not decided in the mock", "accepted limit", "open"}, ("OPEN", "state"): {"open", "closed"}, ("OPEN", "counts_for"): {"risk outcome", "release recommendation"},
    ("SPI", "kind"): {"leading", "lagging"}, ("CL", "kind"): {"objective", "expectation"},
    ("TEST", "kind"): {"sensing", "planning", "actuation", "integrated", "odd_exit", "misuse", "mrc", "regulation", "regression"},
}

# Links: (file, section, field, "in" if the named id comes before this one in the chain, "out" if it comes after).
LINKS = (
    ("cl06_hazards", "hazop", "leads_to", "out"), ("cl06_hazards", "stpa.unsafe_control_actions", "leads_to", "out"),
    ("cl06_hazards", "hazardous_events", "hb", "in"), ("cl06_hazards", "acceptance_criteria", "he", "in"),
    ("cl06_scenarios", "scenarios", "he", "in"),
    ("cl07_triggers", "triggering_conditions", "ls", "in"), ("cl07_triggers", "triggering_conditions", "fi", "in"),
    ("cl08_measures", "measures", "tc", "in"), ("cl08_measures", "measures", "test", "out"),
    ("cl08_requirements", "requirements", "hb", "in"), ("cl08_requirements", "requirements", "he", "in"),
    ("cl08_requirements", "requirements", "tc", "in"), ("cl08_requirements", "requirements", "mod", "in"),
    ("cl08_requirements", "requirements", "test", "out"),
    ("cl09_strategy", "validation_targets", "ac", "in"), ("cl09_strategy", "validation_targets", "ls", "in"),
    ("cl09_strategy", "validation_targets", "ev", "out"), ("cl09_strategy", "validation_targets", "test", "out"),
    ("cl09_strategy", "evidence", "claims", "out"),
    ("cl10_tests", "tests", "tc", "in"), ("cl10_tests", "tests", "ev", "out"),
    ("cl12_argument", "claims", "supports", "out"), ("cl12_argument", "claims", "wp", "in"), ("cl12_argument", "defeaters", "claims", "out"),
    ("cl12_argument", "assumptions", "claims", "out"), ("cl12_argument", "open_items", "claims", "out"),
    ("cl13_operation", "indicators", "claims", "out"),
    ("clause_checklist", "objectives", "wp", "out"), ("clause_checklist", "objectives", "ev", "out"),
    ("clause_checklist", "objectives", "open", "out"), ("clause_checklist", "work_products", "ev", "out"),
)
GROUP_OF = {"pedestrian": "ped", "two_wheeler": "two", "occupant": "occ"}
# Neighbours that every node of a type must have: (direction, any of these types).
TREATED_IN = ("TC", "HE", "IF", "DEF", "REQ")
NEEDS = {
    "HZ": [("out", TREATED_IN)], "UCA": [("out", TREATED_IN)],
    "HB": [("out", ("HE",))], "HE": [("in", ("HB",)), ("out", ("AC",)), ("out", ("LS",))],
    "AC": [("in", ("HE",)), ("out", ("LS",)), ("out", ("VT",))],
    "LS": [("in", ("HE",)), ("in", ("AC",)), ("out", ("TC",)), ("out", ("VT",))],
    "FI": [("out", ("TC",))], "TC": [("in", ("LS",)), ("in", ("FI",)), ("out", ("TEST",)), ("out", ("REQ",))],
    "MOD": [("in", ("TC",)), ("out", ("REQ",)), ("out", ("TEST",))], "REQ": [("in", ("HB",)), ("out", ("TEST",))],
    "VT": [("in", ("AC",)), ("out", ("EV",))], "TEST": [("in", ("TC", "REQ", "MOD", "VT")), ("out", ("EV",))],
    "EV": [("in", ("TEST", "VT")), ("out", ("CLAIM",))], "CLAIM": [("in", ("EV", "CLAIM", "WP"))],
    "DEF": [("out", ("CLAIM",))], "SPI": [("out", ("CLAIM",))], "CL": [("out", ("WP", "EV", "OPEN"))],
}
TOP_CLAIM = "C-1"
VERDICT_CLAIMS = ("C-1.5", "C-1.6")     # known and unknown risk: they carry conditions (1) and (2) of the verdict


class _Loader(yaml.SafeLoader):
    """SafeLoader that refuses duplicate keys (YAML would silently keep the last one)."""


def _mapping(loader, node):
    seen = set()
    for key, _ in node.value:
        k = loader.construct_object(key)
        if k in seen:
            raise yaml.YAMLError(f"duplicate key {k!r}{key.start_mark}")
        seen.add(k)
    loader.flatten_mapping(node)
    return {loader.construct_object(k, deep=True): loader.construct_object(v, deep=True) for k, v in node.value}


_Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _mapping)


def load_all(path: str | Path = WP_DIR) -> dict[str, dict]:
    """All work products of a folder: {file name without .yaml: content}."""
    return {f.stem: yaml.load(f.read_text(encoding="utf-8"), Loader=_Loader) for f in sorted(Path(path).glob("*.yaml"))}


def _section(wp: dict, file: str, section: str) -> dict:
    node = wp.get(file) or {}
    for part in section.split("."):
        node = node.get(part) or {}
    return node


def _as_list(x) -> list:
    return [] if x is None else list(x) if isinstance(x, (list, tuple)) else [x]


def _strings(node):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _strings(k)
            yield from _strings(v)
    elif isinstance(node, list):
        for v in node:
            yield from _strings(v)
    elif isinstance(node, str):
        yield node


def ids(wp: dict) -> dict[str, str]:
    """Every defined id with its type."""
    return {k: t for file, section, t, _ in SCHEMA for k in _section(wp, file, section) if isinstance(k, str)}


def _references(wp: dict):
    """Every id that is mentioned anywhere, as (file, id)."""
    for file, content in wp.items():
        for s in _strings(content):
            for m in TOKEN.finditer(s):
                yield file, m.group(0)


# ---- validate -------------------------------------------------------------------------------------------------

def _check_schema(wp: dict) -> list[str]:
    out = []
    for file, section, kind, fields in SCHEMA:
        entries = _section(wp, file, section)
        if not entries:
            out.append(f"{file}: section '{section}' is missing or empty")
            continue
        for k, v in entries.items():
            if not re.fullmatch(PATTERNS[kind], str(k)):
                out.append(f"{file}: {k} does not match the {kind} pattern")
            if not isinstance(v, dict):
                out.append(f"{file}: {k} is not a mapping")
                continue
            out += [f"{file}: {k} has no field '{f}'" for f in fields if f not in v or v[f] in ("", None)]
            for (t, f), allowed in ALLOWED.items():
                if t == kind and f in v and v[f] not in allowed:
                    out.append(f"{file}: {k}.{f} = {v[f]!r} is not one of {sorted(allowed)}")
    for file, content in wp.items():
        if not {"title", "clause", "owner", "version", "date"} <= set(content.get("meta", {})):
            out.append(f"{file}: meta needs title, clause, owner, version, date")
        out += [f"{path} is empty (a comma in a text without quotes splits it)" for path in _empty(content, file)]
    return out


def _empty(node, path: str):
    """Keys without a value. `parent: null` is meaningful, everything else is a mistake."""
    if isinstance(node, dict):
        for k, v in node.items():
            if v is None and k != "parent":
                yield f"{path}.{k}"
            yield from _empty(v, f"{path}.{k}")
    elif isinstance(node, list):
        for v in node:
            yield from _empty(v, path)


def _check_labels(where: str, node, labelled: bool, out: list[str]) -> None:
    """Every number, as a value or with a unit in a text, needs a `label` in its own mapping or in one around it."""
    if isinstance(node, dict):
        if "label" in node:
            labelled = True
            for lab in (node["label"].values() if isinstance(node["label"], dict) else [node["label"]]):
                if not (isinstance(lab, str) and LABEL.fullmatch(lab)):
                    out.append(f"{where}: bad label {lab!r}")
        for k, v in node.items():
            if k != "label":
                _check_labels(f"{where}.{k}", v, labelled or (k in STRUCTURAL and not isinstance(v, dict)), out)
    elif isinstance(node, list):
        for v in node:
            _check_labels(where, v, labelled, out)
    elif isinstance(node, (int, float)) and not isinstance(node, bool):
        if not labelled:
            out.append(f"{where}: number {node} has no label")
    elif isinstance(node, str):
        if NUMBER_AS_TEXT.fullmatch(node):
            out.append(f"{where}: {node} is text, not a number (YAML needs a decimal point: 1.0e-2)")
        m = QUANTITY.search(node)
        if m and not labelled:
            out.append(f"{where}: '{m.group(0)}' has no label")


def _check_regions(wp: dict) -> list[str]:
    """Trigger regions lie inside their scenario; every trigger has one corner test with the right number of points."""
    out, tests = [], _section(wp, "cl10_tests", "tests").values()
    for k, t in _section(wp, "cl07_triggers", "triggering_conditions").items():
        region = t.get("region") or {}
        box, ridge = region.get("variables") or {}, region.get("ridge")
        ranges = (_section(wp, "cl06_scenarios", "scenarios").get(t.get("ls")) or {}).get("variables") or {}
        for i, (lo, hi) in box.items():
            v = ranges.get(i) or {}
            if not (v.get("used") and v["lo"] <= lo < hi <= v["hi"]):
                out.append(f"{k}: region of variable {i} is not inside {t.get('ls')}")
        corner = [x.get("points") for x in tests if x.get("kind") == "integrated" and _as_list(x.get("tc")) == [k]]
        expected = 2 ** len(box) * ridge["steps"] if ridge else 2 ** len(box) + 1
        if corner != [expected]:
            out.append(f"{k} needs one corner test of its own with {expected} points, found {corner}")
    return out


def _check_budget_shares(wp: dict) -> list[str]:
    """The written shares equal e_k / sum of e_j within the harm group, and 3 x 0.8 x share (SPEC 4)."""
    written, out = _section(wp, "cl06_scenarios", "budget_shares"), []
    ls = _section(wp, "cl06_scenarios", "scenarios")
    if not all(isinstance(v["e_k"]["value"], (int, float)) for v in ls.values()):
        return ["budget shares: e_k is not a number"]
    for k, v in ls.items():
        share = v["e_k"]["value"] / sum(x["e_k"]["value"] for x in ls.values() if x["harm_group"] == v["harm_group"])
        w = written.get(k) or {"share": -1, "most": -1}
        if abs(w["share"] - share) > 1e-3 or abs(w["most"] - 2.4 * share) > 1e-3:
            out.append(f"budget share of {k} should be {share:.4f} and {2.4 * share:.4f}")
    return out


def validate(wp: dict, sources: set[str] | None = None, words: tuple[str, ...] = ()) -> list[str]:
    """Problems as readable lines; an empty list means that the work products are formally in order.

    words: patterns of further terms that must not occur (the audit passes its own list)."""
    out = _check_schema(wp)
    known = ids(wp)
    terms = {**FORBIDDEN_RE, **({"word list of the caller": re.compile(rf"\b({'|'.join(words)})\b", re.IGNORECASE)} if words else {})}
    count = Counter(k for file, section, t, _ in SCHEMA if t != "WP" for k in _section(wp, file, section))
    out += [f"{k} is defined {n} times" for k, n in count.items() if n > 1]
    dead = {(file, ref) for file, ref in _references(wp) if ref not in known}
    dead |= {("link", x) for pair in _links(wp) for x in pair if x not in known and x not in {r for _, r in dead}}
    out += [f"{where}: {ref} does not exist" for where, ref in sorted(dead)]
    for file, content in wp.items():
        for section, node in content.items():
            if section != "meta":
                _check_labels(f"{file}.{section}", node, False, out)
        for path, text in _paths(content, file):
            out += [f"{path}: forbidden term '{m.group(0)}' ({name})" for name, rx in terms.items() if (m := rx.search(text))]
    for k, r in _section(wp, "cl08_requirements", "requirements").items():
        if not REQ_FORM.fullmatch(str(r.get("text", ""))):
            out.append(f"{k} is not in the form 'In <condition>, when <trigger>, RX-1 shall <behaviour> with <limit>.'")
    out += _check_regions(wp) + _check_budget_shares(wp)
    gaps, overlaps = mece(wp)
    out += [f"encounter rule: no row for {c}" for c in gaps[:5]] + [f"encounter rule: {n} rows for {c}" for c, n in overlaps[:5]]
    sources = known_sources() if sources is None else sources
    if sources is not None:
        out += [f"source '{s}' is not in knowledge/sources.yaml" for s in sorted(used_sources(wp) - sources)]
    return out


def _paths(node, path: str):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _paths(v, f"{path}.{k}")
    elif isinstance(node, list):
        for v in node:
            yield from _paths(v, path)
    elif isinstance(node, str):
        yield path, node


def used_sources(wp: dict) -> set[str]:
    """Source ids named in labels ('sourced:<id>') and in `sources` lists."""
    found = {m.group(1) for c in wp.values() for s in _strings(c) for m in re.finditer(r"sourced:([a-z0-9_]+)", s)}
    for c in wp.values():
        stack = [c]
        while stack:
            n = stack.pop()
            if isinstance(n, dict):
                found |= set(_as_list(n.get("sources")))
                stack += n.values()
            elif isinstance(n, list):
                stack += n
    return found


def known_sources() -> set[str] | None:
    """Ids in the knowledge base, or None if it is not part of this tree."""
    return {s["id"] for s in yaml.safe_load(SOURCES.read_text(encoding="utf-8"))} if SOURCES.exists() else None


# ---- encounter rule ---------------------------------------------------------------------------------------------

def assign(rule: dict, combination: dict) -> list[str]:
    """Results of all rows that match. A clean rule returns exactly one: a logical scenario or 'absent'."""
    return [row["result"] for row in rule["table"]
            if all(combination[a] in _as_list(row[a]) for a in rule["attributes"] if row.get(a, "any") != "any")]


def mece(wp: dict) -> tuple[list[dict], list[tuple[dict, int]]]:
    """(combinations without a row, combinations with more than one row) of the encounter rule."""
    rule = wp["cl06_scenarios"]["encounter_rule"]
    gaps, overlaps = [], []
    for values in itertools.product(*rule["attributes"].values()):
        c = dict(zip(rule["attributes"], values))
        n = len(assign(rule, c))
        if n == 0:
            gaps.append(c)
        elif n > 1:
            overlaps.append((c, n))
    return gaps, overlaps


# ---- graph --------------------------------------------------------------------------------------------------------

def graph(wp: dict) -> dict:
    """nodes: {id: {"type", "status"}}; edges: set of (from, to) in the direction hazard -> evidence -> claim.

    AC -> LS is derived: a criterion covers the scenarios of its harm group. Links to unknown ids are left out here;
    validate() reports them and coverage() counts them."""
    nodes = {}
    for file, section, t, _ in SCHEMA:
        for k, v in _section(wp, file, section).items():
            nodes.setdefault(k, {"type": t, "status": v.get("status", v.get("state", "")) if isinstance(v, dict) else ""})
    edges = {(s, d) for s, d in _links(wp) if s in nodes and d in nodes}
    return {"nodes": nodes, "edges": edges}


def _links(wp: dict):
    for file, section, field, direction in LINKS:
        for k, v in _section(wp, file, section).items():
            for other in _as_list(v.get(field)):
                yield (other, k) if direction == "in" else (k, other)
    for ls, v in _section(wp, "cl06_scenarios", "scenarios").items():
        for tier in ("serious", "fatal"):
            yield f"AC-{GROUP_OF.get(v.get('harm_group'), '?')}-{tier}", ls


def orphans(g: dict) -> list[tuple[str, str]]:
    """Nodes that lack a neighbour they need, as (id, 'missing link'). Interfaces, events
    outside the claim and deviations without a hazard are exempt."""
    into, out_of = {}, {}
    for s, d in g["edges"]:
        out_of.setdefault(s, set()).add(g["nodes"][d]["type"])
        into.setdefault(d, set()).add(g["nodes"][s]["type"])
    found = []
    for k, n in g["nodes"].items():
        if n["status"] in ("interface", STIPULATED, "outside the claim", "no hazard"):
            continue
        for direction, types in NEEDS.get(n["type"], []):
            have = (into if direction == "in" else out_of).get(k, set())
            if not have & set(types):
                found.append((k, f"no link {'from' if direction == 'in' else 'to'} {' or '.join(types)}"))
        if n["type"] == "CLAIM" and k != TOP_CLAIM and "CLAIM" not in out_of.get(k, set()):
            found.append((k, "supports no other CLAIM"))
    return sorted(found)


# ---- metrics M1 and M2 ----------------------------------------------------------------------------------------------

def evidence_problems(evidence_dir: str | Path) -> dict[str, list[str]]:
    """{evidence step: problems}. Every release folder needs a file <release>/<step>.json for every step.
    The folder `audit` holds the comparison with the truth. It is not a release and not part of the argument.

    A file is valid if it is a JSON object whose `release` and `step` equal folder and file name and whose
    `input_hashes` and `result` are not empty."""
    releases = sorted(d for d in Path(evidence_dir).glob("*") if d.is_dir() and d.name != "audit")
    out = {s: [] if releases else ["no release folder"] for s in EVIDENCE_STEPS}
    for d in releases:
        for s in EVIDENCE_STEPS:
            f = d / f"{s}.json"
            try:
                e = json.loads(f.read_text(encoding="utf-8")) if f.exists() else None
            except ValueError:
                e = {}
            if e is None:
                out[s].append(f"{d.name}: no file")
            elif not isinstance(e, dict) or not (e.get("input_hashes") and e.get("result")):
                out[s].append(f"{d.name}: no input_hashes or no result")
            elif (e.get("release"), e.get("step")) != (d.name, s):
                out[s].append(f"{d.name}: file belongs to {e.get('release')}/{e.get('step')}")
    return {s: p for s, p in out.items() if p}


def coverage(wp: dict, evidence_dir: str | Path | None = None) -> dict:
    """Numbers for M1 (trace closure) and M2 (clause objectives).

    M1 "pass" needs valid evidence of every release in `evidence_dir`. "definitions" says whether everything except the
    evidence is closed; that is all that can be known before the programme has run."""
    known, links = ids(wp), list(_links(wp))
    resolved = [s in known and d in known for s, d in links]
    lost = orphans(graph(wp))
    missing = {} if evidence_dir is None else evidence_problems(evidence_dir)
    missing_ev = {f"EV-{s}" for s in missing}
    open_now = {k: v for k, v in _section(wp, "cl12_argument", "open_items").items() if v.get("state") != "closed"}

    products = _section(wp, "clause_checklist", "work_products")
    real = [k for k, v in products.items() if all(wp.get(f) for f in _as_list(v["files"])) and not missing_ev & set(_as_list(v["ev"]))]
    verdict = {k for k, v in open_now.items() if any(c.startswith(VERDICT_CLAIMS) for c in _as_list(v.get("claims")))}
    m1 = {
        "links_total": len(links), "links_resolved": sum(resolved), "orphans": len(lost),
        "work_products": len(products), "real_share": len(real) / max(len(products), 1),
        "open_items": len(open_now), "open_without_owner": sorted(k for k, v in open_now.items() if not v.get("owner")),
        "open_not_a_condition": sorted(k for k, v in open_now.items() if v.get("release_condition") is not True),
        "open_supporting_verdict": sorted(verdict),
        "open_defeaters": sorted(k for k, v in _section(wp, "cl12_argument", "defeaters").items() if v.get("status") == "open"),
        "evidence_checked": evidence_dir is not None, "evidence_problems": missing,
    }
    m1["definitions"] = bool(all(resolved) and links and not lost and not m1["open_defeaters"]
                             and not (m1["open_without_owner"] or m1["open_not_a_condition"] or verdict))
    m1["pass"] = m1["definitions"] and m1["evidence_checked"] and not missing and m1["real_share"] >= 0.9

    rows = {k: v for k, v in _section(wp, "clause_checklist", "objectives").items() if v.get("kind") == "objective"}
    has = {k: [w for w in _as_list(v.get("wp")) if w in real] + [e for e in _as_list(v.get("ev")) if e in known and e not in missing_ev]
           for k, v in rows.items()}
    is_open = {k for k, v in rows.items() if set(_as_list(v.get("open"))) & set(open_now)}
    n_real = sum(bool(has[k]) and k not in is_open for k in rows)
    nothing = sorted(k for k in rows if not has[k] and k not in is_open)
    m2 = {"objectives": len(rows), "real": n_real, "real_share": n_real / max(len(rows), 1), "open": sorted(is_open), "without_anything": nothing}
    m2["pass"] = bool(rows and m2["real_share"] >= 0.9 and not nothing)
    return {"M1": m1, "M2": m2}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="rx1.trace", description="Check and trace the RX-1 work products.")
    ap.add_argument("folder", nargs="?", default=WP_DIR)
    ap.add_argument("--no-evidence", action="store_true", help="check the definitions only")
    args = ap.parse_args(argv)
    wp = load_all(args.folder)
    problems = validate(wp)
    g = graph(wp)
    lost = orphans(g)
    cov = coverage(wp, None if args.no_evidence or not EVIDENCE_DIR.is_dir() else EVIDENCE_DIR)
    m1_ok = cov["M1"]["definitions" if args.no_evidence else "pass"]
    if known_sources() is None:
        print(f"warning: {SOURCES} not found, source ids are not checked")
    types = Counter(n["type"] for n in g["nodes"].values())
    print(f"{'type':<8}{'items':>6}")
    for t, n in types.items():
        print(f"{t:<8}{n:>6}")
    print(f"links   {len(g['edges']):>6}\n")
    for m in ("M1", "M2"):
        print(f"{m}: {'pass' if cov[m]['pass'] else 'MISSED'}")
        for k, v in cov[m].items():
            if k != "pass":
                print(f"  {k:<24}{v:.3f}" if isinstance(v, float) else f"  {k:<24}{v}")
    for p in problems:
        print("problem:", p)
    for k, why in lost:
        print(f"orphan: {k}: {why}")
    return int(bool(problems or lost or not m1_ok or not cov["M2"]["pass"]))


if __name__ == "__main__":
    sys.exit(main())
