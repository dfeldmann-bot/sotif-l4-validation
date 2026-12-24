#!/usr/bin/env python3
"""Compare two evidence folders value by value: compare_evidence.py evidence _full

Exit 0: every file is equal, or numbers differ by at most 1e-5 of their value (another processor or compiler).
Exit 1: a count, an outcome, a text or a number differs by more. Hashes are compared apart: they change with every
input file, the build settings included."""
import json
import pathlib
import re
import sys

TOLERANCE = 1e-5
SHA = re.compile(r"[0-9a-f]{64}")


def flat(x, path=""):
    if isinstance(x, dict):
        for k, v in x.items():
            yield from flat(v, f"{path}/{k}")
    elif isinstance(x, list):
        for i, v in enumerate(x):
            yield from flat(v, f"{path}[{i}]")
    else:
        yield path, x


def compare(a: pathlib.Path, b: pathlib.Path) -> dict:
    out = {"values": 0, "small": [], "wrong": [], "hashes": 0}
    folders = sorted(p.name for p in a.glob("R*") if p.is_dir())
    if not folders:
        out["wrong"].append(f"no release in {a}")
    for release in folders:
        names = {p.name for p in (a / release).glob("*.json")} | {p.name for p in (b / release).glob("*.json")}
        for name in sorted(names):
            files = [d / release / name for d in (a, b)]
            if not all(f.exists() for f in files):
                out["wrong"].append(f"{release}/{name}: only in one folder")
                continue
            x, y = (dict(flat(json.loads(f.read_text(encoding="utf-8")))) for f in files)
            for key in sorted(x.keys() | y.keys()):
                u, v = x.get(key, "<missing>"), y.get(key, "<missing>")
                if all(isinstance(w, str) and SHA.fullmatch(w) for w in (u, v)):
                    out["hashes"] += u != v
                    continue
                out["values"] += 1
                if u == v and type(u) is type(v):
                    continue
                near = isinstance(u, float) and isinstance(v, float) and abs(u - v) <= TOLERANCE * abs(u)
                out["small" if near else "wrong"].append(f"{release}/{name}{key}: {u} | {v}")
    return out


def main(argv=None) -> int:
    a, b = map(pathlib.Path, (argv or sys.argv[1:])[:2])
    r = compare(a, b)
    print(f"{r['values']} values compared: {len(r['small'])} differ by at most {TOLERANCE:g}, {len(r['wrong'])} by more; {r['hashes']} hashes differ")
    print("\n".join((r["small"] + r["wrong"])[:40]))
    print("NOT the same result" if r["wrong"] else "same result" if r["small"] or r["hashes"] else "all evidence files identical")
    return 1 if r["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
