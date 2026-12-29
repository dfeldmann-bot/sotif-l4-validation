#!/usr/bin/env python3
"""Case study with a Bayesian network (docs/15-bayesian-network-case-study.ipynb): repeat, cross-check, write the page.

  python3 tools/bn_case_study.py check   run a copy of the notebook and compare all printed numbers (about 6 to 10 minutes)
  python3 tools/bn_case_study.py rx1     send the same encounters through this study and through the kernels of RX-1 (about 5 minutes)
  python3 tools/bn_case_study.py page    write docs/15-bayesian-network-case-study.html from the notebook

Used: Python 3.13, numpy 2.5.3, scipy 1.18.1, matplotlib 3.11.2, nbformat 5.11.1, nbconvert 7.18.0, ipykernel 7.4.0.
Other processors or versions can change the last digits. "check" then shows the largest relative difference.
"""
import contextlib
import io
import re
import subprocess
import sys
import tempfile
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOTEBOOK = ROOT / "docs" / "15-bayesian-network-case-study.ipynb"
PAGE = NOTEBOOK.with_suffix(".html")
NUMBER = re.compile(r"-?\d[\d,]*\.?\d*(?:e[+-]?\d+)?")

CSS = """<style>.jp-OutputArea-output pre{white-space:pre!important;word-break:normal!important;overflow-wrap:normal!important;overflow-x:auto}
body{max-width:980px;margin:0 auto!important;padding:0 16px;background:#fff;color:#22211f}.jp-InputPrompt,.jp-OutputPrompt{display:none!important}pre{overflow-x:auto}img{max-width:100%;height:auto}
.jp-MarkdownCell table{display:block;overflow-x:auto}.codebtn{font:14px/1.4 system-ui,sans-serif;min-height:44px;padding:8px 14px;border:1px solid #b9b8b2;border-radius:8px;background:#fff;color:#22211f;cursor:pointer;margin:6px 0}.codebtn:focus-visible{outline:3px solid #2a78d6}
blockquote{border-left:4px solid #2a78d6!important;background:#f3f6fb;padding:6px 16px!important;margin:12px 0!important;color:#22211f!important}</style>"""
SCRIPT = """<script>{const btns=[],set=(c,b,o)=>{c.style.display=o?'':'none';b.textContent=o?'Hide code':'Show code';b.setAttribute('aria-expanded',o)};
document.querySelectorAll('.jp-CodeCell .jp-Cell-inputWrapper').forEach(c=>{const b=document.createElement('button');b.className='codebtn';b.onclick=()=>set(c,b,c.style.display==='none');c.before(b);set(c,b,false);btns.push([c,b])});
const a=document.createElement('button');a.className='codebtn';a.textContent='Show all code';let on=false;a.onclick=()=>{on=!on;btns.forEach(([c,b])=>set(c,b,on));a.textContent=on?'Hide all code':'Show all code'};document.body.prepend(a)}</script>"""


def read(path):
    import nbformat
    return nbformat.read(path, 4)


def printed(cell):
    return "".join(o.text for o in cell.get("outputs", []) if o.output_type == "stream")


def check():
    """Runs a copy. The notebook itself does not change."""
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, "-m", "nbconvert", "--to", "notebook", "--execute", "--ExecutePreprocessor.timeout=2400",
                        "--output-dir", tmp, "--output", "again.ipynb", str(NOTEBOOK)], check=True, capture_output=True)
        old, new = read(NOTEBOOK), read(Path(tmp) / "again.ipynb")
    count, worst, where = 0, 0.0, ""
    for a, b in zip(old.cells, new.cells, strict=True):
        x, y = ([float(n.replace(",", "")) for n in NUMBER.findall(printed(c)) if n.strip(",")] for c in (a, b))
        if len(x) != len(y):
            sys.exit(f"cell {a.id}: {len(x)} numbers before, {len(y)} now")
        for p, q in zip(x, y):
            count += 1
            d = abs(p - q) / max(abs(p), abs(q), 1e-300)
            if d > worst:
                worst, where = d, f"cell {a.id}: {p} -> {q}"
    print(f"{count} printed numbers compared: " + ("all identical" if worst == 0 else f"largest relative difference {worst:.1%} ({where})"))
    return worst <= .05


def rx1():
    """Same random encounters: crash speeds and injury probabilities of this study against mock-l4/rx1."""
    import matplotlib
    matplotlib.use("Agg")
    import numpy as np
    sys.path.insert(0, str(ROOT / "mock-l4"))
    from rx1.contracts import Injury, Kernel
    from rx1.kernels_ref import eval_x, injury_probability
    g = {}
    with contextlib.redirect_stdout(io.StringIO()):                       # definitions of the notebook up to example D
        for c in read(NOTEBOOK).cells:
            if c.cell_type == "code":
                exec(c.source, g)
                matplotlib.pyplot.close("all")
                if "def unintended_braking" in c.source:
                    break
    spec = lambda kernel, injury: types.SimpleNamespace(kernel=kernel, injury=injury, hb_event=False, L_e=0., L_p=0.)
    results = []

    z = g["zB"]                                                           # example B: cut-in, obstacle kernel
    dv, gap = g["recorded"](z)
    dv, t = np.maximum(dv, 0), np.median(np.array([.60, .55, .50]) * np.exp(.35 * z[:, 2:5]), axis=1) + g["T_REACT"]
    x = np.zeros((len(z), 10))
    x[:, 0], x[:, 1], x[:, 2], x[:, 3], x[:, 5], x[:, 6], x[:, 7], x[:, 8], x[:, 9] = 10 + dv, gap, 10, 1e3, 99, t, g["A"], 45, 1e3
    r = eval_x(spec(Kernel.OBSTACLE, Injury.OCC_REAR_FRONT), x)
    own = g["crash_after_braking"](dv, gap - dv * t, g["A"])
    results.append(("cut-in, crash speed", np.abs(own - r["v_imp"]).max(), 1e-6, "m/s"))
    results.append(("cut-in, injury probability", np.abs(g["injury"](own, float(g["M_HOST"])) - r["p_serious"]).max(), 1e-6, ""))

    z, w = g["zD"], g["wD"]                                               # example D: unintended braking, rear-end kernel
    x = np.zeros((len(z), 10))
    x[:, 0] = np.clip(11 + 3 * z[:, 0], 2, g["V_MAX"])
    x[:, 1], x[:, 2], x[:, 3], x[:, 5] = 1.6 * np.exp(-.5 * z[:, 1]), g["A"], .8 * np.exp(.5 * z[:, 2]), 99
    x[:, 6], x[:, 8], x[:, 9] = g["FOLLOW_A"], 45, g["REACT"] * np.exp(.30 * z[:, 3])
    v = eval_x(spec(Kernel.REAR_END, Injury.OCC_REAR_FRONT), x)["v_imp"]
    m, h = 1500 * np.exp(.18 * z[:, 4]), g["M_HOST"]
    a, b = g["curve"](v * h / (h + m), "host"), g["curve"](v * m / (h + m), "target")
    results.append(("unintended braking, mean injury probability", abs((w * g["unintended_braking"](z)).mean() / (w * (a + b - a * b)).mean() - 1), .02, "relative"))

    v = np.linspace(2, 13.9, 60)                                          # example C: injury curve for pedestrians
    ref = np.mean([injury_probability(Injury.PED, v, a)[0] for a in g["AGES"]], axis=0)
    results.append(("pedestrian, injury probability", np.abs(g["pedestrian_injury"](v) - ref).max(), 1e-6, ""))
    for name, d, limit, unit in results:
        print(f"{name:45s} largest difference {d:.1e} {unit:8s} limit {limit:.0e}   {'ok' if d <= limit else 'NOT OK'}")
    return all(d <= limit for _, d, limit, _ in results)


def page():
    from nbconvert import HTMLExporter
    html, _ = HTMLExporter().from_notebook_node(read(NOTEBOOK))
    html = re.sub(r"<title>.*?</title>", "<title>15 · Residual risk with a Bayesian network</title>", html, count=1)
    html = html.replace("mathjax/2.7.7/latest.js?config", "mathjax/2.7.7/MathJax.js?config").replace("</head>", CSS + "</head>", 1)
    k = html.rindex("</body>")
    PAGE.write_text(html[:k] + SCRIPT + html[k:], encoding="utf-8")
    print(f"{PAGE.relative_to(ROOT)}: {PAGE.stat().st_size / 1e6:.1f} MB")
    return True


if __name__ == "__main__":
    commands = {"check": check, "rx1": rx1, "page": page}
    if len(sys.argv) != 2 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    sys.exit(0 if commands[sys.argv[1]]() else 1)
