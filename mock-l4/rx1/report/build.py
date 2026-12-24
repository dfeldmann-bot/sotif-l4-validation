"""Generate the pages from the evidence, the work products and the knowledge base: python3 -m rx1.report.build [--out folder]."""
from __future__ import annotations

import argparse
import pathlib

from rx1.report import chain, journal, routemap
from rx1.report.data import ROOT

PAGES = {"index.html": chain.build, "sotif-map.html": routemap.build, "journal.html": journal.build}


def build(out: pathlib.Path) -> list[pathlib.Path]:
    """Write every page into `out`."""
    out.mkdir(parents=True, exist_ok=True)
    files = []
    for name, make in PAGES.items():
        files.append(out / name)
        files[-1].write_text(make(), encoding="utf-8")
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=pathlib.Path, default=ROOT / "mock-l4" / "site")
    for file in build(parser.parse_args().out):
        print(f"{file} {file.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
