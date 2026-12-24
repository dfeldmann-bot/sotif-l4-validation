"""Small full-text search over the knowledge files, the documents and mock-l4.

python3 knowledge/kb.py ask "question"    top 5 passages with file and line or anchor
python3 knowledge/kb.py build             rebuild the index (SQLite FTS5, in the temp directory)
"""
import hashlib
import re
import sqlite3
import sys
import tempfile
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB = Path(tempfile.gettempdir()) / f"rx1-kb-{hashlib.sha1(str(ROOT).encode()).hexdigest()[:10]}.db"
STOP = set("a an and are as at be by can do does for from how i in is it its of on or our should that the "
           "their there this to was we what when where which who why with much many".split())


def files():
    """Files to index, sorted."""
    found = [p for pat in ("knowledge/*.yaml", "knowledge/*.tsv", "knowledge/*.md", "docs/*.md", "docs/*.html")
             for p in ROOT.glob(pat)]
    found += [p for ext in ("md", "yaml") for p in ROOT.glob(f"mock-l4/**/*.{ext}")
              if not any(part.startswith(".") for part in p.relative_to(ROOT).parts)]
    return sorted(set(found))


class Text(HTMLParser):
    """Collect visible HTML text as (line number, anchor, text) blocks."""
    BLOCK = {"p", "li", "tr", "h1", "h2", "h3", "h4", "div", "section", "figcaption", "pre"}

    def __init__(self):
        super().__init__()
        self.blocks, self.buf, self.skip, self.anchor, self.line = [], [], 0, "", 1

    def flush(self):
        text = " ".join("".join(self.buf).split())
        if text:
            self.blocks.append((self.line, self.anchor, text))
        self.buf = []

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "svg"):
            self.skip += 1
        if tag in self.BLOCK:
            self.flush()
            self.anchor = dict(attrs).get("id") or self.anchor

    def handle_endtag(self, tag):
        if tag in ("script", "style", "svg"):
            self.skip -= 1
        if tag in self.BLOCK:
            self.flush()

    def handle_data(self, data):
        if not self.skip:
            if not self.buf:
                self.line = self.getpos()[0]
            self.buf.append(data)


def passages(path):
    """Split one file into (location, text) passages of about 80 words or one record."""
    raw = path.read_text(encoding="utf-8", errors="replace")
    if path.suffix == ".html":
        parser = Text()
        parser.feed(raw)
        parser.flush()
        blocks = [(n, f"line {n}" + (f" #{a}" if a else ""), t) for n, a, t in parser.blocks]
    else:
        blocks, start, buf = [], 1, []
        for n, line in enumerate(raw.splitlines() + [""], 1):
            new = not line.strip() or re.match(r"(#{1,6} |\s*- \{?id:|\| )", line) or path.suffix == ".tsv"
            if new and buf:
                blocks.append((start, f"line {start}", " ".join(buf)))
                buf = []
            if line.strip():
                if not buf:
                    start = n
                buf.append(line.strip())
    out, size = [], 0
    for _, where, text in blocks:
        # HTML blocks are often tiny (table rows, list items): join them up to about 80 words.
        if path.suffix == ".html" and out and size + len(text.split()) <= 80:
            out[-1] = (out[-1][0], out[-1][1] + " " + text)
            size += len(text.split())
        else:
            out.append((where, text))
            size = len(text.split())
    return out


def build():
    """Write the index afresh. Returns the number of passages."""
    DB.unlink(missing_ok=True)
    con = sqlite3.connect(DB)
    con.execute("CREATE VIRTUAL TABLE p USING fts5(file UNINDEXED, loc UNINDEXED, name, body, tokenize='porter')")
    for path in files():
        rel = path.relative_to(ROOT).as_posix()
        name = re.sub(r"[^a-z0-9]+", " ", path.stem.lower())
        con.executemany("INSERT INTO p VALUES (?,?,?,?)", [(rel, w, name, t) for w, t in passages(path)])
    con.commit()
    count = con.execute("SELECT count(*) FROM p").fetchone()[0]
    con.close()
    return count


def ask(question, k=5):
    """Top k passages as (file, location, text); rebuilds the index if a file is newer."""
    if not DB.exists() or any(p.stat().st_mtime > DB.stat().st_mtime for p in files() + [Path(__file__)]):
        build()
    words = [w for w in re.findall(r"\w+", question.lower()) if w not in STOP]
    if not words:
        return []
    con = sqlite3.connect(DB)
    query = " OR ".join(f'"{w}"' for w in words)
    rows = con.execute("SELECT file, loc, body FROM p WHERE p MATCH ? ORDER BY bm25(p, 0, 0, 2.0, 1.0) LIMIT ?",
                       (query, k)).fetchall()
    con.close()
    return rows


def main(argv):
    if argv[:1] == ["build"]:
        print(f"{build()} passages in {DB}")
    elif argv[:1] == ["ask"] and len(argv) > 1:
        for file, loc, body in ask(" ".join(argv[1:])):
            print(f"{file}: {loc}\n    {body[:300]}")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
