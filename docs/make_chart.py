"""Draws docs/speedup-{light,dark}.svg, the README's nx-flint speedup chart, from the measured table."""
import os

ROWS = [  # algorithm, facebook speedup, astro-ph speedup (packages/nx-flint/README.md table, `make bench-nx`)
    ("closeness_centrality", 39, 42),
    ("betweenness_centrality", 34, 37),
    ("betweenness (weighted)", 30, 33),
    ("clustering", 52, 27),
    ("transitivity", 49, 27),
    ("square_clustering", 12, 14),
    ("triangles", 10, 6),
    ("core_number", 6, 6),
]
THEMES = {
    "light": dict(bg="#fcfcfb", ink="#0b0b0b", ink2="#52514e", muted="#898781", grid="#e1e0d9",
                  axis="#c3c2b7", s1="#2a78d6", s2="#eb6834"),
    "dark": dict(bg="#1a1a19", ink="#f0efec", ink2="#c3c2b7", muted="#898781", grid="#2c2c2a",
                 axis="#383835", s1="#3987e5", s2="#d95926"),
}
W, LEFT, RIGHT, TOP, BAR, GAP, GROUP = 760, 190, 60, 78, 12, 2, 40
MAX = 60


def bar(x0, y, w, color):
    # Square at the baseline, 4px rounded at the data end.
    r = min(4, w / 2)
    return (f'<path d="M{x0},{y} h{w - r} a{r},{r} 0 0 1 {r},{r} v{BAR - 2 * r} a{r},{r} 0 0 1 {-r},{r} '
            f'h{-(w - r)} z" fill="{color}"/>')


def svg(t):
    plot = W - LEFT - RIGHT
    h = TOP + len(ROWS) * GROUP + 40
    sx = lambda v: LEFT + v / MAX * plot
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}" '
           f'font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Helvetica, Arial, sans-serif">',
           f'<rect width="{W}" height="{h}" rx="8" fill="{t["bg"]}"/>',
           f'<text x="24" y="32" font-size="16" font-weight="600" fill="{t["ink"]}">nx-flint speedup over NetworkX</text>',
           f'<text x="24" y="52" font-size="12" fill="{t["ink2"]}">Same results, bit for bit. Times include graph conversion. Apple M-series.</text>']
    lx = W - RIGHT - 280
    for i, (name, c) in enumerate([("facebook (4k nodes)", t["s1"]), ("astro-ph (19k nodes)", t["s2"])]):
        x = lx + i * 150
        out.append(f'<rect x="{x}" y="24" width="10" height="10" rx="2" fill="{c}"/>'
                   f'<text x="{x + 15}" y="33" font-size="12" fill="{t["ink2"]}">{name}</text>')
    for v in range(0, MAX + 1, 10):
        x = sx(v)
        out.append(f'<line x1="{x}" y1="{TOP - 8}" x2="{x}" y2="{TOP + len(ROWS) * GROUP - 8}" '
                   f'stroke="{t["grid"] if v else t["axis"]}" stroke-width="1"/>')
        out.append(f'<text x="{x}" y="{TOP + len(ROWS) * GROUP + 8}" font-size="11" text-anchor="middle" '
                   f'fill="{t["muted"]}">{v}x</text>')
    for i, (name, fb, astro) in enumerate(ROWS):
        y = TOP + i * GROUP
        out.append(f'<text x="{LEFT - 12}" y="{y + BAR + 5}" font-size="12.5" text-anchor="end" '
                   f'fill="{t["ink"]}" font-family="ui-monospace, SFMono-Regular, Menlo, monospace">{name}</text>')
        for j, (v, c) in enumerate([(fb, t["s1"]), (astro, t["s2"])]):
            yy = y + j * (BAR + GAP)
            out.append(bar(LEFT, yy, sx(v) - LEFT, c))
            out.append(f'<text x="{sx(v) + 6}" y="{yy + BAR - 2}" font-size="11" fill="{t["ink2"]}">{v}x</text>')
    out.append("</svg>")
    return "\n".join(out)


here = os.path.dirname(os.path.abspath(__file__))
for mode, t in THEMES.items():
    with open(os.path.join(here, f"speedup-{mode}.svg"), "w") as f:
        f.write(svg(t))
