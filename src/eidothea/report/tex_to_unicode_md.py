"""Turn the TeX in a markdown file into plain Unicode text, for viewers with no math support.

    python scripts/tools/tex_to_unicode_md.py SRC.md [SRC2.md ...] --out DIR

Inline $...$ becomes Unicode text (Greek letters, super- and subscripts, fractions as (a)/(b), sqrt as √(...)).
Display $$...$$ becomes an indented fenced code block, so it stays monospaced and aligned with its list item.
The files with TeX stay the place to edit; this writes the readable copies into DIR under the same names.
Only the commands used in data/novel_methods are handled; an unknown command is kept as written
and listed at the end so it can be added.
"""

import argparse
import re
import textwrap
from pathlib import Path

GREEK = {
    "alpha": "α",
    "beta": "β",
    "gamma": "γ",
    "delta": "δ",
    "epsilon": "ϵ",
    "varepsilon": "ε",
    "zeta": "ζ",
    "eta": "η",
    "theta": "θ",
    "kappa": "κ",
    "lambda": "λ",
    "mu": "μ",
    "nu": "ν",
    "xi": "ξ",
    "pi": "π",
    "rho": "ρ",
    "sigma": "σ",
    "tau": "τ",
    "phi": "ϕ",
    "varphi": "φ",
    "psi": "ψ",
    "omega": "ω",
    "Gamma": "Γ",
    "Delta": "Δ",
    "Lambda": "Λ",
    "Sigma": "Σ",
    "Omega": "Ω",
    "ell": "ℓ",
    "partial": "∂",
    "nabla": "∇",
    "infty": "∞",
}
SYM = {
    "in": " ∈ ",
    "to": " → ",
    "times": "×",
    "cdot": "·",
    "ge": " ≥ ",
    "le": " ≤ ",
    "gt": " > ",
    "lt": " < ",
    "gg": " ≫ ",
    "ll": " ≪ ",
    "approx": " ≈ ",
    "sim": " ∼ ",
    "equiv": " ≡ ",
    "neq": " ≠ ",
    "ne": " ≠ ",
    "Rightarrow": " ⇒ ",
    "mapsto": " ↦ ",
    "triangleq": " ≜ ",
    "propto": " ∝ ",
    "succ": " ≻ ",
    "succeq": " ⪰ ",
    "subset": " ⊂ ",
    "pm": "±",
    "perp": "⊥",
    "parallel": "∥",
    "top": "ᵀ",
    "dagger": "†",
    "downarrow": "↓",
    "dots": "…",
    "ldots": "…",
    "blacksquare": "■",
    "ast": "∗",
    "mid": " ∣ ",
    "lbrace": "{",
    "rbrace": "}",
    "|": "‖",
    "lVert": "‖",
    "rVert": "‖",
    "Vert": "‖",
    "lvert": "∣",
    "rvert": "∣",
    "vert": "∣",
    "langle": "⟨",
    "rangle": "⟩",
    "lceil": "⌈",
    "rceil": "⌉",
    "sum": "∑",
    "prod": "∏",
    "thinspace": " ",
    "negthinspace": "",
    "quad": "  ",
    "qquad": "    ",
    "mkern": None,
    "big": "",
    "Big": "",
    "left": "",
    "right": "",
    "rm": "",
}
FUNC = {"max", "min", "arg", "log", "ln", "cos", "tanh", "exp"}
SUP = dict(zip("0123456789+-=()ni", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ", strict=True)) | {
    "T": "ᵀ",
    "*": "*",
    "∗": "*",
}
SUB = dict(zip("0123456789+-=()aeoxhklmnpst", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₒₓₕₖₗₘₙₚₛₜ", strict=True)) | {
    "i": "ᵢ",
    "j": "ⱼ",
    "r": "ᵣ",
    "u": "ᵤ",
    "v": "ᵥ",
}
BB = {"E": "𝔼", "R": "ℝ", "N": "ℕ", "P": "ℙ", "Z": "ℤ", "I": "𝕀"}
CAL = {
    "N": "𝒩",
    "D": "𝒟",
    "I": "ℐ",
    "L": "ℒ",
    "A": "𝒜",
    "B": "ℬ",
    "F": "ℱ",
    "H": "ℋ",
    "M": "ℳ",
    "O": "𝒪",
    "T": "𝒯",
    "S": "𝒮",
    "U": "𝒰",
    "P": "𝒫",
    "Q": "𝒬",
    "R": "ℛ",
    "C": "𝒞",
    "E": "ℰ",
    "G": "𝒢",
    "K": "𝒦",
    "V": "𝒱",
    "X": "𝒳",
    "Y": "𝒴",
    "Z": "𝒵",
}
ACCENT = {"hat": "̂", "bar": "̄", "tilde": "̃", "widetilde": "̃", "dot": "̇", "ddot": "̈"}
UNKNOWN: set[str] = set()


class P:
    def __init__(self, s):
        self.s, self.i = s, 0

    def more(self):
        return self.i < len(self.s)

    def peek(self):
        return self.s[self.i] if self.more() else ""

    def group(self):
        """Next argument: a {...} group or one token, returned as raw TeX."""
        while self.peek() == " ":
            self.i += 1
        if self.peek() == "{":
            depth, j = 0, self.i
            while True:
                depth += (self.s[j] == "{") - (self.s[j] == "}")
                j += 1
                if depth == 0:
                    break
            raw = self.s[self.i + 1 : j - 1]
            self.i = j
            return raw
        if self.peek() == "\\":
            m = re.match(r"\\[a-zA-Z]+|\\.", self.s[self.i :])
            assert m
            self.i += len(m.group(0))
            return m.group(0)
        c = self.peek()
        self.i += 1
        return c


def atomic(t: str) -> bool:
    return bool(re.fullmatch(r"[\w.ᵀ′]+|\S", t)) and len(t) <= 2 or bool(re.fullmatch(r"[\w.]+", t))


def paren(t: str) -> str:
    return t if atomic(t) else f"({t})"


def script(t: str, table: dict, mark: str) -> str:
    t = t.strip()
    if t and all(c in table for c in t):
        return "".join(table[c] for c in t)
    return mark + (t if atomic(t) else f"({t})")


def conv(s: str) -> str:
    p, out = P(s), []
    while p.more():
        c = p.s[p.i]
        if c == "\\":
            m = re.match(r"\\([a-zA-Z]+|.)", p.s[p.i :])
            assert m
            name = m.group(1)
            p.i += len(m.group(0))
            if name in ("frac", "tfrac"):
                a, b = conv(p.group()), conv(p.group())
                out.append(f"({paren(a)}/{paren(b)})")
            elif name == "sqrt":
                out.append(f"√({conv(p.group())})")
            elif name in ("mathrm", "text", "textbf", "mathbf", "mathit", "boldsymbol"):
                out.append(conv(p.group()))
            elif name == "mathbb":
                a = conv(p.group())
                out.append("".join(BB.get(ch, ch) for ch in a))
            elif name == "mathcal":
                a = conv(p.group())
                out.append("".join(CAL.get(ch, ch) for ch in a))
            elif name in ACCENT:
                a = conv(p.group())
                out.append((a[0] + ACCENT[name] + a[1:]) if a else "")
            elif name in ("underbrace", "overbrace"):
                out.append(conv(p.group()))
            elif name == "mkern":
                mu = re.match(r"\s*-?[\d.]+mu", p.s[p.i :])
                assert mu
                p.i += len(mu.group(0))
                out.append("  ")
            elif name in GREEK:
                out.append(GREEK[name])
            elif SYM.get(name) is not None:
                out.append(str(SYM[name]))
            elif name in FUNC:
                out.append(
                    name + " " if name in ("arg", "log", "ln", "cos", "exp", "tanh") else name
                )
            elif name in (" ", ",", ";", ":", "!"):
                out.append(" " if name != "!" else "")
            elif name == "%":
                out.append("%")
            elif name == "_":
                out.append("_")
            elif name == "\\":
                out.append(" ")
            else:
                UNKNOWN.add(name)
                out.append("\\" + name)
        elif c in "^_":
            p.i += 1
            arg = conv(p.group())
            out.append(script(arg, SUP, "^") if c == "^" else script(arg, SUB, "_"))
        elif c == "{":
            out.append(conv(p.group()))
        elif c == "'":
            p.i += 1
            out.append("′")
        elif c == "~":
            p.i += 1
            out.append(" ")
        elif c == "|":
            p.i += 1
            out.append("∣")
        elif c == "<":
            p.i += 1
            out.append(" < ")
        else:
            p.i += 1
            out.append(c)
    return "".join(out)


def clean(t: str) -> str:
    unwrap = t.lstrip().startswith(("\\frac", "\\tfrac"))
    t = conv(t)
    t = re.sub(r"[ \t]{2,}", lambda m: m.group(0) if len(m.group(0)) >= 4 else " ", t)
    t = re.sub(r"\s+([,.;:)\]])", r"\1", t)
    t = re.sub(r"([(\[])\s+", r"\1", t)
    t = t.strip()
    while unwrap and t.startswith("(") and t.endswith(")") and balanced(t[1:-1]):
        t = t[1:-1].strip()
    return t


def balanced(t: str) -> bool:
    depth = 0
    for ch in t:
        depth += (ch == "(") - (ch == ")")
        if depth < 0:
            return False
    return depth == 0


PRE = re.compile(r"^(\s*(?:>\s?)*)")
INLINE = re.compile(r"(?<![\\$])\$(?!\$)([^$\n]+?)(?<!\\)\$(?!\$)")
CODE = re.compile(r"(`+)(.+?)\1")


def convert(lines: list[str]) -> list[str]:
    out, fence, i = [], False, 0
    while i < len(lines):
        line = lines[i]
        if line.lstrip().startswith("```"):
            fence = not fence
            out.append(line)
            i += 1
            continue
        if fence:
            out.append(line)
            i += 1
            continue
        pre_m = PRE.match(line)
        assert pre_m
        pre = pre_m.group(1)
        if line[len(pre) :].strip() == "$$":
            body, i = [], i + 1
            while lines[i][len(pre) :].strip() != "$$":
                body.append(lines[i][len(pre) :])
                i += 1
            i += 1
            wrapped = textwrap.wrap(
                clean(" ".join(body)), 64, subsequent_indent="    ", break_long_words=False
            ) or [""]
            out += [f"{pre}```"] + [f"{pre}{w}" for w in wrapped] + [f"{pre}```"]
            continue
        parts, buf, ticks = CODE.split(line), [], ""
        for j, seg in enumerate(parts):
            if j % 3 == 0:
                buf.append(INLINE.sub(lambda m: clean(m.group(1)), seg))
            elif j % 3 == 1:
                ticks = seg
            else:
                buf.append(ticks + seg + ticks)
        out.append("".join(buf))
        i += 1
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    for s in a.src:
        text = "\n".join(convert(Path(s).read_text().split("\n"))).replace("](../../", "](../")
        (Path(a.out) / Path(s).name).write_text(text)
    print(f"{len(a.src)} files written to {a.out}")
    if UNKNOWN:
        print("unhandled commands:", ", ".join(sorted(UNKNOWN)))


if __name__ == "__main__":
    main()
