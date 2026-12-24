"""ISO 21448 is cited as a whole: no place in the standard is named in any text, table, page or workbook of the repository (LEDGER R-20)."""
import re
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
TEXT = {".md", ".py", ".yaml", ".yml", ".json", ".html", ".js", ".css", ".tex", ".tsv", ".c", ".txt"}
SKIP = {".git", "__pycache__", "_build", "_check", "_full", ".pytest_cache"}
PLACE = re.compile(r"\b[Cc]lauses?[ ~]\d|\bCl\.[ ~]?\d|\bAnnex(?:es)?[ ~][A-D]\b|Formulas?[ ~]\([A-D]\.\d|\\cite\[[^\]]*\]\{iso21448\}"
                   r"|21448(?::2022)?(?:\(E\))?,?[ ~](?:pp?\.|\d+\.\d|[A-D]\.\d|Table|Fig|Note|Sec)")
OTHER = re.compile(r"26262")        # places in other documents may be named


def places(name: str, text: str) -> list[str]:
    text = re.sub(r"[A-Za-z0-9+/=]{100,}", "", text)       # fonts and pictures inside pages
    return [f"{name}: {m[0]}" for m in PLACE.finditer(text) if not OTHER.search(text[max(0, m.start() - 25):m.start()])]


def test_the_pattern_finds_what_it_should():
    bad = "Clause 9", "Cl. 6.5", "clauses 5 to 13", "Annex C.2", "Formula (C.7)", r"\cite[Sec.~2]{iso21448}", "ISO 21448:2022, 4.1", "ISO 21448 p. 3"     # invented
    assert all(places("x", b) for b in bad)
    good = "ISO 21448", "ISO 21448:2022, Road vehicles", "ISO 26262, Clause 6", "Annex II of the regulation", "AFGBV Annex 1", r"\cite{iso21448}"
    assert not any(places("x", g) for g in good)


def test_no_place_in_the_standard_is_named():
    if not (ROOT / "docs").is_dir():
        pytest.skip("only part of the repository is here")
    found = []
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file() or SKIP & set(p.relative_to(ROOT).parts) or p == Path(__file__).resolve():
            continue
        name = str(p.relative_to(ROOT))
        if p.suffix in TEXT:
            found += places(name, p.read_text(encoding="utf-8"))
        elif p.suffix in {".xlsx", ".zip"}:
            with zipfile.ZipFile(p) as z:
                for i in z.namelist():
                    if Path(i).suffix in TEXT | {".xml"}:
                        found += places(f"{name}/{i}", z.read(i).decode("utf-8"))
    assert not found, "\n".join(found[:40])
