"""Draw the Eidothea logo as SVG: a magnifying glass over the sea, with a citation network in the lens.

    python scripts/make_logo.py                    # docs/assets/logo.svg and logo-dark.svg (the lens)
    python scripts/make_logo.py --variant emblem   # the other drafts: emblem, monogram

Edit the colours or shapes here and run it again; the SVGs are generated, never hand-edited.
"""

import argparse
import math
import pathlib

INK, SEA1, SEA2, CORAL = "#0f5e73", "#2bb3a3", "#14808a", "#f2795a"
INK_DARK = "#7fd6e0"

def wave(y, amp, phase=0.0, x0=20, x1=236, steps=48):
    pts = [(x0 + (x1 - x0) * i / steps,
            y + amp * math.sin(2 * math.pi * (i / steps) * 1.6 + phase)) for i in range(steps + 1)]
    return "M" + " L".join(f"{x:.1f} {y:.1f}" for x, y in pts) + f" L{x1} 240 L{x0} 240 Z"

def network(nodes, edges, ink, r=9, w=5):
    lines = "".join(f'<line x1="{nodes[a][0]}" y1="{nodes[a][1]}" x2="{nodes[b][0]}" y2="{nodes[b][1]}"/>' for a, b in edges)
    dots = "".join(f'<circle cx="{x}" cy="{y}" r="{r}"/>' for x, y in nodes)
    return (f'<g stroke="{ink}" stroke-width="{w}" stroke-linecap="round">{lines}</g>'
            f'<g fill="{CORAL}">{dots}</g>')

def lens(ink):
    """A: magnifying glass; the sea fills its lower half, a citation network floats above."""
    net = network([(84, 98), (114, 74), (142, 100), (112, 120)], [(0, 1), (1, 2), (0, 3), (3, 2), (1, 3)], ink, r=8)
    return f'''<clipPath id="c"><circle cx="112" cy="112" r="63"/></clipPath>
<circle cx="112" cy="112" r="72" fill="none" stroke="{ink}" stroke-width="17"/>
<g clip-path="url(#c)"><path d="{wave(142, 7, 0.4)}" fill="{SEA1}"/><path d="{wave(160, 6, 2.2)}" fill="{SEA2}"/>{net}</g>
<line x1="166" y1="166" x2="222" y2="222" stroke="{ink}" stroke-width="22" stroke-linecap="round"/>'''

def emblem(ink):
    """B: round emblem; three waves rise into a constellation (the shifting sea, pinned down)."""
    net = network([(78, 92), (128, 62), (178, 92), (128, 112)], [(0, 1), (1, 2), (0, 3), (3, 2), (1, 3)], ink, r=10, w=6)
    return f'''<clipPath id="c"><circle cx="128" cy="128" r="108"/></clipPath>
<circle cx="128" cy="128" r="116" fill="none" stroke="{ink}" stroke-width="14"/>
<g clip-path="url(#c)"><path d="{wave(150, 9, 0.0)}" fill="{SEA1}"/><path d="{wave(172, 8, 1.7)}" fill="{SEA2}"/>
<path d="{wave(196, 7, 3.1)}" fill="{ink}"/>{net}</g>'''

def monogram(ink):
    """C: an E whose three bars are waves; the top bar ends in a node."""
    bars = []
    for i, y in enumerate((70, 128, 186)):
        d = f"M64 {y} " + " ".join(f"Q {64 + 30 * k + 15} {y - 12 if k % 2 == 0 else y + 12} {64 + 30 * (k + 1)} {y}"
                                    for k in range(4 if i != 1 else 3))
        bars.append(f'<path d="{d}" fill="none" stroke="{SEA1 if i == 1 else ink}" stroke-width="18" stroke-linecap="round"/>')
    return (f'<line x1="64" y1="70" x2="64" y2="186" stroke="{ink}" stroke-width="18" stroke-linecap="round"/>'
            + "".join(bars) + f'<circle cx="190" cy="70" r="13" fill="{CORAL}"/>')

def svg(body, size=256, uid="c"):
    body = body.replace('id="c"', f'id="{uid}"').replace("url(#c)", f"url(#{uid})")
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 256 256" width="{size}" height="{size}"><title>Eidothea</title>{body}</svg>\n'


VARIANTS = {"lens": lens, "emblem": emblem, "monogram": monogram}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--variant", choices=sorted(VARIANTS), default="lens")
    ap.add_argument("--out", default=str(pathlib.Path(__file__).resolve().parent.parent / "docs" / "assets"))
    args = ap.parse_args()
    out = pathlib.Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    fn = VARIANTS[args.variant]
    suffix = "" if args.variant == "lens" else f"-{args.variant}"
    (out / f"logo{suffix}.svg").write_text(svg(fn(INK), uid=f"{args.variant}-light"))
    (out / f"logo{suffix}-dark.svg").write_text(svg(fn(INK_DARK), uid=f"{args.variant}-dark"))
    print(f"wrote {out / f'logo{suffix}.svg'} and {out / f'logo{suffix}-dark.svg'}")


if __name__ == "__main__":
    main()
