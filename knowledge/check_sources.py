"""Consistency check of the knowledge files. Exit 1 on any problem.

python3 knowledge/check_sources.py [folder]
Set KB_FORBIDDEN_FILE to a local file (one term per line) to also block private names; the names
themselves are never stored in this public repository.
"""
import collections
import csv
import os
import re
import sys
from pathlib import Path

import yaml

TYPES = {"paper", "preprint", "standard", "regulation", "report", "data", "web"}
STATUS = ("read_full", "read_partial", "abstract", "secondary", "not_read")
IDENT = re.compile(r"(10\.\d{4,9}/\S+|arXiv:\d{4}\.\d{4,5}|https?://[^\s/]+\.[^\s/]+\S*)$")
FORBIDDEN = ["J32" + "37", "Causal" + "TC"]  # split so that this file does not contain them
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[a-z]{2,}", re.I)


def check(folder):
    """Return (problems, counts by status) for the knowledge files in `folder`."""
    folder = Path(folder)
    load = lambda name: yaml.safe_load((folder / name).read_text(encoding="utf-8"))
    sources, steps = load("sources.yaml"), load("routes.yaml")
    bad, used, step_ids = [], set(), set()
    known = collections.Counter(s["id"] for s in sources)
    bad += [f"duplicate source id {i}" for i, n in known.items() if n > 1]
    for s in sources:
        if set(s) != {"id", "title", "authors", "year", "type", "identifier", "status", "note"}:
            bad.append(f"{s['id']}: wrong fields {sorted(s)}")
        if s.get("type") not in TYPES or s.get("status") not in STATUS:
            bad.append(f"{s['id']}: unknown type or status")
        if not IDENT.match(str(s.get("identifier", ""))):
            bad.append(f"{s['id']}: malformed identifier {s.get('identifier')!r}")

    def refer(owner, ids):
        if not ids:
            bad.append(f"{owner}: no source")
        for i in ids or []:
            used.add(i)
            if i not in known:
                bad.append(f"{owner}: missing source id {i}")

    for step in steps:
        step_ids.add(step["id"])
        if len(step["routes"]) < 3:
            bad.append(f"step {step['id']}: fewer than 3 routes")
        for r in step["routes"]:
            owner = f"route {step['id']}/{r['id']}"
            refer(owner, r.get("sources"))
            if len(r["idea"].split()) > 25:
                bad.append(f"{owner}: idea longer than 25 words")
            if "executed_in" not in r:
                bad.append(f"{owner}: executed_in missing")
    for name in ("contradictions.yaml", "corrections.yaml"):
        for item in load(name):
            refer(f"{name} {item['id']}", item.get("sources"))
    with open(folder / "edges.tsv", encoding="utf-8", newline="") as fh:
        rows = list(csv.reader(fh, delimiter="\t"))
    for n, row in enumerate(rows[1:], 2):
        if len(row) != 5 or not all(row):
            bad.append(f"edges.tsv line {n}: need 5 filled columns")
            continue
        refer(f"edges.tsv line {n}", [row[4]])
        bad += [f"edges.tsv line {n}: unknown step {x}" for x in row[:2]
                if x.startswith("step:") and x[5:] not in step_ids]
    bad += [f"source never referenced: {i}" for i in sorted(set(known) - used)]

    terms = list(FORBIDDEN)
    extra = os.environ.get("KB_FORBIDDEN_FILE")
    if extra:
        terms += [t.strip() for t in Path(extra).read_text(encoding="utf-8").splitlines() if t.strip()]
    for path in sorted(folder.rglob("*")):
        if path.suffix not in (".yaml", ".tsv", ".md", ".py") or "__pycache__" in path.parts:
            continue
        text = path.read_text(encoding="utf-8")
        bad += [f"{path.name}: forbidden term number {k}" for k, t in enumerate(terms)
                if t.lower() in text.lower()]
        if EMAIL.search(text):
            bad.append(f"{path.name}: e-mail address")
    counts = collections.Counter(s["status"] for s in sources)
    return bad, {k: counts[k] for k in STATUS}


if __name__ == "__main__":
    problems, counts = check(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent)
    for line in problems:
        print(line)
    print("sources by status:", ", ".join(f"{k} {v}" for k, v in counts.items()),
          f"(total {sum(counts.values())})")
    sys.exit(1 if problems else 0)
