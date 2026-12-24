"""A small subset of LaTeX formulas as MathML, enough for knowledge/routes.yaml and the chain page. Unknown commands raise."""
from __future__ import annotations

import re
from html import escape

GREEK = {"alpha": "α", "beta": "β", "delta": "δ", "epsilon": "ε", "theta": "θ", "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π",
         "sigma": "σ", "tau": "τ", "phi": "φ", "chi": "χ", "Lambda": "Λ", "Delta": "Δ", "Phi": "Φ"}
OPERATORS = {"le": "≤", "ge": "≥", "sim": "∼", "propto": "∝", "Rightarrow": "⇒", "ldots": "…", "cdot": "·", "times": "×"}
BIG = {"sum": "∑", "prod": "∏"}
WORDS = ("ln", "Pr", "exp", "max", "min")
SPACES = {",": "0.17em", ";": "0.28em", "quad": "1em"}
ACCENTS = {"hat": ("mover", "^"), "bar": ("mover", "¯"), "overline": ("mover", "¯"), "underline": ("munder", "_")}
TOKEN = re.compile(r"\\[a-zA-Z]+|\\.|[0-9]+(?:\.[0-9]+)?|[A-Za-z]{3,}|[A-Za-z]|\s+|.")


class _Reader:
    def __init__(self, tex: str):
        self.tokens = [t for t in TOKEN.findall(tex) if not t.isspace()]
        self.raw, self.i = tex, 0

    def peek(self):
        return self.tokens[self.i] if self.i < len(self.tokens) else None

    def next(self):
        self.i += 1
        return self.tokens[self.i - 1]

    def group(self) -> str:
        """The argument that follows: {...} or one atom."""
        if self.peek() == "{":
            self.next()
            out = self.row("}")
            self.next()
            return out
        return self.atom()

    def words(self) -> str:
        """The plain text of {...}, with its spaces."""
        nth = sum(t in (r"\text", r"\mathrm") for t in self.tokens[:self.i])
        text = re.findall(r"\\(?:text|mathrm)\{([^}]*)\}", self.raw)[nth - 1]
        while self.next() != "}":
            pass
        return text

    def atom(self) -> str:
        t = self.next()
        if t == "{":
            self.i -= 1
            return self.group()
        if t[0] == "\\":
            name = t[1:]
            if name in GREEK:
                return f"<mi>{GREEK[name]}</mi>"
            if name in OPERATORS:
                return f"<mo>{OPERATORS[name]}</mo>"
            if name in BIG:
                return f'<mo movablelimits="false">{BIG[name]}</mo>'
            if name in WORDS:
                return f'<mi mathvariant="normal">{name}</mi>'
            if name in SPACES:
                return f'<mspace width="{SPACES[name]}"/>'
            if name in ("text", "mathrm"):
                return f"<mtext>{escape(self.words()).replace(' ', chr(160))}</mtext>"
            if name == "frac":
                return f"<mfrac>{self.group()}{self.group()}</mfrac>"
            if name == "sqrt":
                return f"<msqrt>{self.group()}</msqrt>"
            if name in ACCENTS:
                tag, mark = ACCENTS[name]
                return f'<{tag} accent{"" if tag == "mover" else "under"}="true">{self.group()}<mo stretchy="true">{mark}</mo></{tag}>'
            raise ValueError(f"unknown LaTeX command {t} in {self.raw!r}")
        if t[0].isdigit():
            return f"<mn>{t}</mn>"
        if t.isalpha():
            return f"<mi>{t}</mi>" if len(t) == 1 else f"<mtext>{t}</mtext>"
        return f'<mo{" stretchy=" + chr(34) + "false" + chr(34) if t in "()[]|/" else ""}>{escape({"-": "−"}.get(t, t))}</mo>'

    def row(self, end=None) -> str:
        out = []
        while self.peek() != end:
            if self.peek() is None:
                raise ValueError(f"unbalanced braces in {self.raw!r}")
            base, low, high = self.atom(), None, None
            while self.peek() in ("_", "^"):
                if self.next() == "_":
                    low = self.group()
                else:
                    high = self.group()
            kind = ("munder", "mover", "munderover") if any(s in base for s in BIG.values()) else ("msub", "msup", "msubsup")
            if low and high:
                base = f"<{kind[2]}>{base}{low}{high}</{kind[2]}>"
            elif low or high:
                tag = kind[0] if low else kind[1]
                base = f"<{tag}>{base}{low or high}</{tag}>"
            out.append(base)
        return "<mrow>" + "".join(out) + "</mrow>"


def mathml(tex: str, block: bool = False) -> str:
    """One formula as a <math> element."""
    return f'<math{" display=" + chr(34) + "block" + chr(34) if block else ""}>{_Reader(tex).row()}</math>'
