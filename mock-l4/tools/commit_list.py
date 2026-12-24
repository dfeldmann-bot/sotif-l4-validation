#!/usr/bin/env python3
"""Write record/commits.tsv: date and subject of every commit that the learning record cites, so that the record stands without the history."""
import pathlib
import re
import subprocess

RECORD = pathlib.Path(__file__).resolve().parents[1] / "record"
CITED = re.compile(r'^\s+- "?([0-9a-f]{7,40})(?:#[^"]*)?"?\s*$', re.M)


def main() -> None:
    out = RECORD / "commits.tsv"
    old = dict(line.split("\t", 1) for line in out.read_text(encoding="utf-8").splitlines()[1:]) if out.exists() else {}
    rows = {}
    for c in sorted(set(CITED.findall((RECORD / "journal.yaml").read_text(encoding="utf-8")))):
        got = subprocess.run(["git", "-C", str(RECORD), "show", "-s", "--date=format:%Y-%m-%d %H:%M", "--format=%ad\t%s", c], capture_output=True, text=True)
        rows[c] = old.get(c) or got.stdout.strip()
        if not rows[c]:
            raise SystemExit(f"{c}: neither in the history nor in {out.name}")
    out.write_text("commit\tdate\tsubject\n" + "".join(f"{c}\t{r}\n" for c, r in rows.items()), encoding="utf-8")
    print(len(rows), "commits in", out.name)


if __name__ == "__main__":
    main()
