"""Building blocks of the pages: numbers that know their source, file links, dot charts, small line charts, page frame."""
from __future__ import annotations

import base64
import functools
import json
import math
import pathlib
import re
from html import escape

from rx1.report.data import TEXT, Num

STATIC = pathlib.Path(__file__).with_name("static")
SUPER = str.maketrans("-0123456789", "⁻⁰¹²³⁴⁵⁶⁷⁸⁹")
MARKS = {"yes": '<svg viewBox="0 0 16 16"><path d="M3 8.5l3.2 3.3L13 4.5"/></svg>', "no": '<svg viewBox="0 0 16 16"><path d="M4 4l8 8M12 4l-8 8"/></svg>',
         "open": '<svg viewBox="0 0 16 16"><circle cx="8" cy="8" r="4.2"/></svg>', "none": '<svg viewBox="0 0 16 16"><path d="M4 8h8"/></svg>'}


def icon(kind: str, word: str = "") -> str:
    """Status mark: yes, no, open or none; the word is shown beside it, or read out if `word` starts with '!'."""
    label = f'<span class="vh">{escape(word[1:])}</span>' if word.startswith("!") else f"<span>{escape(word)}</span>" if word else ""
    return f'<span class="st {kind}">{MARKS[kind].replace("<svg", "<svg aria-hidden=" + chr(34) + "true" + chr(34), 1)}{label}</span>'


def show(v: float, form: str = "3") -> str:
    """'3': three significant digits; ',': integer with separators; '.2': two decimals; '%2': percent with two digits; 'e2': power of ten."""
    if form == ",":
        return f"{v:,.0f}"
    if form[0] == ".":
        return f"{v:,.{int(form[1:])}f}"
    if form[0] == "%":
        return show(v, form[1:]) + " %"
    digits = int(form.lstrip("e"))
    if v == 0:
        return "0"
    power = math.floor(math.log10(abs(float(f"{v:.{digits - 1}e}"))))
    if form[0] == "e":
        return f"{_short(f'{v / 10**power:.{digits - 1}f}')}·10{str(power).translate(SUPER)}"
    return _short(f"{round(v, digits - 1 - power):,.{max(digits - 1 - power, 0)}f}")


def _short(text: str) -> str:
    """0.300 as 0.3."""
    return text.rstrip("0").rstrip(".") if "." in text else text


def raised(text: str) -> str:
    """Powers of ten with <sup>, because few fonts have all raised digits."""
    return re.sub(r"10([⁻⁰¹²³⁴⁵⁶⁷⁸⁹]+)", lambda m: "10<sup>" + m[1].translate({v: chr(k) for k, v in SUPER.items()}).replace("-", "−") + "</sup>", text)


class Page:
    """Collects the numbers of one page, so that every one of them can show where it comes from."""

    def __init__(self):
        self.numbers, self._since = [], 0

    def ref(self, x: Num, form: str = "3") -> str:
        """Attribute for an element that stands for this number."""
        self.numbers.append({"t": show(x.value, form), "v": x.value, "x": x.expr, "r": [[f, list(p)] for f, p in x.refs]})
        return f' data-n="{len(self.numbers) - 1}"'

    @property
    def last(self) -> str:
        """The latest number as text."""
        return self.numbers[-1]["t"]

    @property
    def label(self) -> str:
        """The latest number as HTML, for a mark in a chart."""
        return raised(self.last)

    def n(self, x: Num, form: str = "3") -> str:
        """The number as text."""
        if form[0] == "%":
            x = x * 100
        ref = self.ref(x, form)
        return f'<span class="n"{ref}>{raised(self.last)}</span>'

    def use(self, x: Num, form: str = "3") -> float:
        """The bare value for a chart or a script; the number appears in the list of sources."""
        self.ref(x, form)
        return x.value

    def sources(self) -> str:
        """List of the files behind all numbers since the last call."""
        rows, seen = [], set()
        for i in range(self._since, len(self.numbers)):
            d = self.numbers[i]
            key = (d["t"], d["x"], str(d["r"]))
            if key in seen or not d["r"]:
                continue
            seen.add(key)
            where = {}
            for file, path in d["r"]:
                where.setdefault(file, []).append(describe(path))
            files = "; ".join(f"{link(f)}: {escape(', '.join(dict.fromkeys(p))[:260])}" for f, p in where.items())
            rows.append(f"<li><b>{raised(d['t'])}</b> {files}{'' if d['x'] == 'r0' else ' <i>computed: ' + escape(d['x'][:120]) + '</i>'}</li>")
        self._since = len(self.numbers)
        return f'<details class="src"><summary>Where the {len(rows)} numbers come from</summary><ul>{"".join(rows)}</ul></details>' if rows else ""


def prose(text: str) -> str:
    """Text from an evidence file, escaped: powers of ten written out, no underscores inside words."""
    text = re.sub(r"(\d)e([+-]?)0*(\d+)", lambda m: f"{m[1]}·10{((m[2] if m[2] == '-' else '') + m[3]).translate(SUPER)}", text)
    return raised(escape(re.sub(r"(?<=[a-z])_(?=[a-z])", " ", text)))


def describe(path) -> str:
    """Path of a reference for people: hashes shortened."""
    if str(path[0]).startswith(TEXT):
        return "text " + re.sub(r"\\d\+|\[[^]]*\]\+|\\|[()?]", "", path[0][len(TEXT):])
    return " › ".join(re.sub(r"^[0-9a-f]{64}$", lambda m: m.group()[:8] + "…", str(k)) for k in path)


def href(file: str) -> str:
    """Link from mock-l4/site/ to a file of the repository."""
    return "../" + file.removeprefix("mock-l4/") if file.startswith("mock-l4/") else "../../" + file


def link(file: str, text: str | None = None) -> str:
    return f'<a href="{href(file)}">{escape(text or file.removeprefix("mock-l4/"))}</a>'


# ---- charts --------------------------------------------------------------------------------------------------

def place(v: float, lo: float, hi: float, log: bool = True) -> float:
    """Position on an axis in percent, clipped."""
    f = math.log(max(v, 1e-300) / lo) / math.log(hi / lo) if log else (v - lo) / (hi - lo)
    return 100 * min(max(f, 0.0), 1.0)


def dots(rows: list[tuple[str, str]], lo: float, hi: float, ticks: list[tuple[float, str]], axis: str, limits: list[tuple[float, str]] = (), log: bool = True) -> str:
    """Rows of marks on one common axis. rows: (label html, marks html from `mark` and `span`); limits: dashed lines with a name."""
    at = functools.partial(place, lo=lo, hi=hi, log=log)
    lines = "".join(f'<i class="tick" style="left:{at(t):.2f}%"></i>' for t, _ in ticks) + "".join(f'<i class="limit" style="left:{at(v):.2f}%"></i>' for v, _ in limits)
    body = "".join(f'<div class="row"><div class="lab">{a}</div><div class="track">{lines}{b}</div></div>' for a, b in rows)
    names = "".join(f'<span style="left:{at(v):.2f}%">{name}</span>' for v, name in limits)
    foot = "".join(f'<span style="left:{at(t):.2f}%">{raised(name)}</span>' for t, name in ticks)
    return (f'<div class="dots">{f"<div class={chr(34)}row lims{chr(34)}><div></div><div class={chr(34)}track{chr(34)}>{names}</div></div>" if limits else ""}{body}'
            f'<div class="row axis"><div></div><div class="track">{foot}</div></div><p class="axname">{axis}</p></div>')


def mark(kind: str, at: float, attr: str = "", text: str = "") -> str:
    """kind: est (circle), solid (disc), bound (bracket), truth (diamond). `text` stands to the right of the mark."""
    side = " left" if at > 78 else ""
    return f'<i class="m {kind}" style="left:{at:.2f}%"{attr}></i>' + (f'<span class="mt{side}" style="left:{at:.2f}%">{text}</span>' if text else "")


def span(kind: str, a: float, b: float) -> str:
    return f'<i class="s {kind}" style="left:{min(a, b):.2f}%;width:{abs(b - a):.2f}%"></i>'


def curves(series: list[dict], xlim, ylim, xticks, yticks, xname: str, yname: str, size=(560, 330), points=()) -> str:
    """Line chart as SVG. series: {xy: [(x, y)], cls, name, at: index of the label}. points: {x, y, attr, text}."""
    w, h = size
    left, right, top, low = 44, 14, 22, 40
    X = lambda x: left + (x - xlim[0]) / (xlim[1] - xlim[0]) * (w - left - right)
    Y = lambda y: h - low - (y - ylim[0]) / (ylim[1] - ylim[0]) * (h - low - top)
    out = [f'<svg class="plot" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(yname)} against {escape(xname)}">']
    out += [f'<line class="grid" x1="{left}" x2="{w - right}" y1="{Y(t):.1f}" y2="{Y(t):.1f}"/><text x="{left - 6}" y="{Y(t) + 4:.1f}" text-anchor="end">{t:g}</text>' for t in yticks]
    out += [f'<text x="{X(t):.1f}" y="{h - low + 17}" text-anchor="middle">{t:g}</text>' for t in xticks]
    out += [f'<line class="base" x1="{left}" x2="{w - right}" y1="{h - low}" y2="{h - low}"/>', f'<text class="an" x="{left - 38}" y="12">{escape(yname)}</text>',
            f'<text class="an" x="{w - right}" y="{h - 6}" text-anchor="end">{escape(xname)}</text>']
    for s in series:
        d = "M" + "L".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in s["xy"])
        x, y = s["xy"][s["at"]]
        out.append(f'<path class="{s["cls"]}" d="{d}"/><text class="name" x="{X(x) + s.get("dx", 0):.1f}" y="{Y(y) + s.get("dy", -8):.1f}" text-anchor="{s.get("anchor", "end")}">{escape(s["name"])}</text>')
    for p in points:
        out.append(f'<g{p["attr"]}><circle class="pt" cx="{X(p["x"]):.1f}" cy="{Y(p["y"]):.1f}" r="5"/><text class="name" x="{X(p["x"]) + p.get("dx", 9):.1f}" y="{Y(p["y"]) + p.get("dy", 14):.1f}" '
                   f'text-anchor="{p.get("anchor", "start")}">{p["text"]}</text></g>')
    return "".join(out) + "</svg>"


def two_sizes(draw) -> str:
    """The same SVG for wide and narrow screens; draw(size) returns the SVG."""
    return f'<div class="wide">{draw((620, 340))}</div><div class="slim">{draw((340, 300))}</div>'


def table(head: list[str], rows: list[list[str]], caption: str = "The same as a table") -> str:
    """Table twin of a chart, folded."""
    th = "".join(f"<th scope={chr(34)}col{chr(34)}>{h}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<details class="tab"><summary>{escape(caption)}</summary><div class="scroll"><table><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div></details>'


def figure(title: str, body: str, note: str = "", cls: str = "") -> str:
    """A figure with its message as title."""
    return f'<figure class="{cls}"><figcaption>{title}</figcaption>{body}{f"<p class={chr(34)}note{chr(34)}>{note}</p>" if note else ""}</figure>'


# ---- page frame ------------------------------------------------------------------------------------------------

def _fonts() -> str:
    faces = [("Source Serif 4", 400, "source-serif-4-latin-400-normal"), ("Source Serif 4", 600, "source-serif-4-latin-600-normal"),
             ("Source Serif 4 Greek", 400, "source-serif-4-greek-400-normal"),
             ("IBM Plex Sans Condensed", 400, "ibm-plex-sans-condensed-latin-400-normal"), ("IBM Plex Sans Condensed", 600, "ibm-plex-sans-condensed-latin-600-normal")]
    data = {f: base64.b64encode((STATIC / "fonts" / f"{f}.woff2").read_bytes()).decode() for _, _, f in faces}
    return "".join(f"@font-face{{font-family:'{n}';font-weight:{w};font-display:swap;src:url(data:font/woff2;base64,{data[f]}) format('woff2')}}" for n, w, f in faces)


def js_data(x) -> str:
    """JSON that is safe inside a script element."""
    return json.dumps(x, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


SITE = (("index.html", "RX-1 from Clause 5 to 13"), ("sotif-map.html", "Every route to a SOTIF argument"), ("journal.html", "What the build taught"))


def document(page: Page, title: str, description: str, nav: list[tuple[str, str]], body: str, css: list[str], js: list[str], data: dict) -> str:
    """One self-contained HTML file."""
    style = _fonts() + "".join((STATIC / f).read_text(encoding="utf-8") for f in css)
    script = "".join((STATIC / f).read_text(encoding="utf-8") + "\n" for f in js)
    items = "".join(f'<a href="#{i}">{t}</a>' for i, t in nav)
    pages = "".join(f'<a href="{f}">{t}</a>' for f, t in SITE)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="description" content="{escape(description)}">
<title>{escape(title)}</title>
<link rel="icon" href="data:,">
<style>{style}</style>
</head>
<body>
<a class="skip" href="#main">Skip to the content</a>
<nav class="bar" aria-label="Sections"><div class="items">{items}</div><button type="button" id="theme" aria-label="Change between light and dark"><svg viewBox="0 0 16 16" aria-hidden="true"><circle cx="8" cy="8" r="6"/><path d="M8 2a6 6 0 0 1 0 12z"/></svg></button></nav>
<main id="main">{body}</main>
<footer class="pages" aria-label="The three pages">{pages}</footer>
<div id="pop" role="status" hidden></div>
<script type="application/json" id="numbers">{js_data(page.numbers)}</script>
<script type="application/json" id="data">{js_data(data)}</script>
<script>{script}</script>
</body>
</html>
"""
