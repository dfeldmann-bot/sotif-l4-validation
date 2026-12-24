"""Repository hygiene: relative links resolve, no very large files, no forbidden names."""
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path
from urllib.parse import unquote

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from check_sources import FORBIDDEN  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
FILES = [ROOT / name for name in subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True,
                                                text=True, check=True).stdout.split("\0") if name]
LINK = re.compile(r'(?:href|src)="([^"]*)"|\]\(([^)\s]+)\)')


def test_relative_links_resolve():
    broken = []
    for path in FILES:
        rel = path.relative_to(ROOT)
        if path.suffix not in (".html", ".md") or rel.parts[0] == "mock-l4" or not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        # Scripts build links from variables, and code blocks only show them.
        text = re.sub(r"<script\b[^>]*>.*?</script>|```.*?```|`[^`\n]*`", " ", text, flags=re.S)
        for match in LINK.finditer(text):
            link = match.group(1) or match.group(2) or ""
            target = unquote(link.split("#")[0].split("?")[0])
            if not target or re.match(r"[a-z][a-z0-9+.-]*:|//", link, re.I) or "\\" in target:
                continue
            if not (path.parent / target).exists():
                broken.append(f"{rel}: {link}")
    assert broken == []


def test_no_file_above_20_mb():
    assert [str(p) for p in FILES if p.exists() and p.stat().st_size > 20e6] == []


def _text(path):
    """File content as text; office files are unpacked."""
    if path.suffix in (".xlsx", ".zip"):
        with zipfile.ZipFile(path) as archive:
            return "\n".join(archive.read(n).decode("utf-8", errors="ignore") for n in archive.namelist())
    return path.read_bytes().decode("utf-8", errors="ignore")


def test_no_forbidden_name():
    """Terms come from the file named in KB_FORBIDDEN_FILE, one per line (see check_sources.py)."""
    extra = os.environ.get("KB_FORBIDDEN_FILE")
    if not extra:
        pytest.skip("KB_FORBIDDEN_FILE is not set")
    terms = [t.lower() for t in FORBIDDEN]
    terms += [t.strip().lower() for t in Path(extra).read_text(encoding="utf-8").splitlines() if t.strip()]
    found = [f"{p.relative_to(ROOT)}: forbidden term number {k}" for p in FILES if p.exists()
             for text in [_text(p).lower()] for k, t in enumerate(terms) if t in text]
    assert found == []
