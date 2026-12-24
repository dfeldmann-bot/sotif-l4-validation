"""Numbers for the pages, each with the place it comes from.

A Num is a value plus references (file, path) and an expression over them ('r0 / r1'), so that a reader, and a test, can
repeat it. Files are given relative to the repository root. Nothing here changes or invents a value.
"""
from __future__ import annotations

import functools
import json
import math
import pathlib
import re
from dataclasses import dataclass

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
RELEASES = ("R1.0", "R1.1", "R1.2")
TEXT = "match: "                        # path of a reference into a text file: the pattern, its first group is the number
COUNT = "(number of entries)"            # last key of a path; "(number of entries) kind=error; step=T4": only those with these values


class Missing(LookupError):
    """The file or the entry does not exist (yet)."""


@functools.lru_cache(maxsize=None)
def load(file: str):
    """Content of a JSON or YAML file as Python objects, of any other file as text."""
    path = ROOT / file
    if not path.exists():
        raise Missing(file)
    text = path.read_text(encoding="utf-8")
    if path.suffix == ".json":
        return json.loads(text)
    return yaml.load(text, getattr(yaml, "CSafeLoader", yaml.SafeLoader)) if path.suffix == ".yaml" else text


@functools.lru_cache(maxsize=None)
def raw(file: str) -> str:
    """The text of a file, for references by pattern; line breaks count as spaces."""
    if not (ROOT / file).exists():
        raise Missing(file)
    return " ".join((ROOT / file).read_text(encoding="utf-8").split())


def entry(file: str, *path):
    """The object at `path` in a file; Missing if there is none."""
    x = load(file)
    for key in path:
        try:
            x = x[key]
        except (KeyError, IndexError, TypeError):
            raise Missing(f"{file}: {' > '.join(map(str, path))}") from None
    return x


def resolve(file: str, path: list) -> float:
    """The number behind one reference."""
    if len(path) == 1 and str(path[0]).startswith(TEXT):
        found = re.search(path[0][len(TEXT):], raw(file))
        if not found:
            raise Missing(f"{file}: {path[0]}")
        return float(found.group(1).replace(",", ""))
    if str(path[-1]).startswith(COUNT):
        items, rule = entry(file, *path[:-1]), path[-1][len(COUNT):].strip()
        items = list(items.values()) if isinstance(items, dict) else items
        wanted = [part.split("=") for part in rule.split("; ")] if rule else []
        return float(sum(all(str(x[key]) == want for key, want in wanted) for x in items))
    return float(entry(file, *path))


@dataclass(frozen=True)
class Num:
    """value = expr evaluated with r0, r1, .. = the numbers behind refs."""
    value: float
    refs: tuple = ()                    # ((file, (key, key, ..)), ..)
    expr: str = "r0"

    def _with(self, other, op: str) -> "Num":
        if not isinstance(other, Num):
            other = Num(float(other), (), repr(other))
        shift = {f"r{i}": f"r{i + len(self.refs)}" for i in range(len(other.refs))}
        right = re.sub(r"r\d+", lambda m: shift[m.group()], other.expr)
        value = {"+": self.value + other.value, "-": self.value - other.value, "*": self.value * other.value,
                 "/": self.value / other.value if other.value else math.nan}[op]
        left = f"({self.expr})" if op in "*/" and re.search(r" [+-] ", self.expr) else self.expr
        right = f"({right})" if (op in "*/-" and re.search(r" [+-] ", right)) or (op == "/" and re.search(r" [*/] ", right)) else right
        return Num(value, self.refs + other.refs, f"{left} {op} {right}")

    def __add__(self, o): return self._with(o, "+")
    def __sub__(self, o): return self._with(o, "-")
    def __mul__(self, o): return self._with(o, "*")
    def __truediv__(self, o): return self._with(o, "/")


def num(file: str, *path) -> Num:
    """The number at `path` of a JSON or YAML file."""
    return Num(resolve(file, list(path)), ((file, path),))


def found(file: str, pattern: str) -> Num:
    """The number in the first group of `pattern` in a text file."""
    path = (TEXT + pattern,)
    return Num(resolve(file, list(path)), ((file, path),))


def total(nums) -> Num:
    """Sum of several numbers."""
    return functools.reduce(lambda a, b: a + b, nums)


def evaluate(expr: str, values: list[float]) -> float:
    """Repeat the arithmetic of a Num; only numbers, r0.., + - * / and brackets are allowed."""
    if not re.fullmatch(r"(r\d+|[0-9.e]+|[-+*/() ])+", expr):
        raise ValueError(expr)
    return eval(expr, {"__builtins__": {}}, {f"r{i}": v for i, v in enumerate(values)})


# ---- the files of RX-1 -------------------------------------------------------------------------------------

def evidence(release: str, step: str) -> str:
    return f"mock-l4/evidence/{release}/{step}.json"


def wp(name: str) -> str:
    return f"mock-l4/workproducts/{name}.yaml"


SPEC, LEDGER = "mock-l4/SPEC.md", "mock-l4/LEDGER.md"
ROUTES = "mock-l4/evidence/audit/routes.json"
SCORECARD = "mock-l4/evidence/audit/scorecard.json"
JOURNAL, RECORD = "mock-l4/record/journal.yaml", "mock-l4/record/README.md"
TRUTH = "mock-l4/rx1/audit/world/truth.json"
NATURE = "mock-l4/rx1/audit/world/nature.yaml"
PRIOR = "mock-l4/rx1/params/twin_prior.yaml"
RELEASE_FILE = "mock-l4/rx1/params/releases.yaml"


def status(release: str) -> str:
    """'open' (no evidence), 'gate' (stopped before the drive) or 'driven'."""
    try:
        r = entry(evidence(release, "verdict"), "result")
    except Missing:
        return "open"
    return "driven" if "criteria" in r else "gate"


def criteria() -> dict:
    """{AC id: harm_group, tier, limit ..} from the hazard work product."""
    return entry(wp("cl06_hazards"), "acceptance_criteria")


def scenarios() -> dict:
    return entry(wp("cl06_scenarios"), "scenarios")


def limit(ac: str) -> Num:
    """A in 1/h."""
    return num(wp("cl06_hazards"), "acceptance_criteria", ac, "limit")


def members(ac: str) -> list[str]:
    """Scenarios of the harm group of a criterion."""
    group = criteria()[ac]["harm_group"]
    return [ls for ls, d in scenarios().items() if d["harm_group"] == group]


def true_rate(release: str, ls: str) -> Num:
    """Encounters or events per hour in the true world."""
    for file in (NATURE, PRIOR):
        path = ("ls", ls, "set", "lam") if file == NATURE else ("ls", ls, "lam")
        try:
            lam = entry(file, *path)
        except Missing:
            continue
        return num(file, *path, release) if isinstance(lam, dict) else num(file, *path)
    raise Missing(f"rate of {ls}")


def true_q(release: str, ls: str, tier: str, hidden: bool = True) -> Num:
    """Harm probability per encounter or event in the true world."""
    key = entry(TRUTH, "index", f"{release} {'with' if hidden else 'without'} hidden", ls)
    return num(TRUTH, "cells", key, f"q_{tier}")


def true_risk(release: str, ac: str, hidden: bool = True) -> Num:
    """True risk of one criterion, 1/h."""
    tier = criteria()[ac]["tier"]
    return total(true_rate(release, ls) * true_q(release, ls, tier, hidden) for ls in members(ac))


def claim(release: str, ac: str) -> dict:
    """{estimate, bound} in 1/h as far as the process has them."""
    kind = status(release)
    if kind == "driven":
        path = (evidence(release, "verdict"), "result", "criteria", ac)
        return {"estimate": num(*path, "total_point"), "bound": num(*path, "total_upper")}
    if kind == "gate":
        path, tier = (evidence(release, "plan"), "result", "gate", "risk_per_hour"), criteria()[ac]["tier"]
        return {"estimate": total(num(*path, ls, tier) for ls in members(ac))}
    return {}


def route_results() -> dict:
    """{route key: its position in the audit file}."""
    return {r["id"]: i for i, r in enumerate(entry(ROUTES, "routes"))}
