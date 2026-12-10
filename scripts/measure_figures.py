"""Read exact numbers off the plotted curves in the book.

The figures are vector drawings, so every curve is stored in the PDF as a list
of points. Two axis ticks are enough to convert those points back into data
values. The numbers printed here are the ones quoted in data/figures.json, so
nobody has to trust a vision model's eyesight for values such as "epoch 76".

Run:  python scripts/measure_figures.py
"""
import sys
from pathlib import Path

import pymupdf

PDF = Path(__file__).resolve().parent.parent / "Machine_Learning_Essentials.pdf"

BLUE, ORANGE, GREEN, RED = (0.17, 0.42, 0.69), (0.87, 0.42, 0.13), (0.18, 0.52, 0.35), (0.77, 0.19, 0.19)
PURPLE = (0.42, 0.27, 0.76)


def axis(p0, v0, p1, v1):
    """Return a function that converts a page coordinate into a data value."""
    return lambda p: v0 + (p - p0) * (v1 - v0) / (p1 - p0)


def curve(page, colour, x_axis, y_axis, box=None, min_width=40):
    """Data points of the longest line drawn in `colour` (optionally inside `box`)."""
    best = []
    for path in page.get_drawings():
        c = path.get("color")
        if path["type"] != "s" or not c or any(abs(a - b) > 0.02 for a, b in zip(c, colour)):
            continue
        if path["rect"].width < min_width or (box and not pymupdf.Rect(box).intersects(path["rect"])):
            continue
        points = []
        for item in path["items"]:
            for pt in item[1:]:
                if isinstance(pt, pymupdf.Point) and (not points or points[-1] != (pt.x, pt.y)):
                    points.append((pt.x, pt.y))
        if len(points) > len(best):
            best = points
    return [(x_axis(x), y_axis(y)) for x, y in best]


def at(points, x):
    """Linear interpolation of a curve at x."""
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x0 <= x <= x1 and x1 > x0:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return None


def show(name, points, xs):
    print(f"  {name}: " + ", ".join(f"x={x}: {at(points, x):.3f}" for x in xs if at(points, x) is not None))


def ticks(page, box):
    """Tick marks inside a box, used to find the axis calibration."""
    xs, ys = set(), set()
    for d in page.get_drawings():
        r = d["rect"]
        if d["type"] == "fs" and pymupdf.Rect(box).contains(r) and max(r.width, r.height) < 5:
            if r.width < 0.1 and r.height > 1:
                xs.add(round(r.x0, 2))
            elif r.height < 0.1 and r.width > 1:
                ys.add(round(r.y0, 2))
    return sorted(xs), sorted(ys)


def main():
    doc = pymupdf.open(PDF)

    print("Figure 2.2.1 (p.12) Gaussian peaks")
    p = doc[11]
    x, y = axis(96.7, -6, 242.7, 6), axis(282.1, 0, 183.2, 0.5)
    for n, c in (("mu=0 sd=1", BLUE), ("mu=0 sd=2", ORANGE), ("mu=2 sd=0.7", GREEN)):
        pts = curve(p, c, x, y, (89, 160, 251, 288))
        px, py = max(pts, key=lambda t: t[1])
        print(f"  {n}: peak {py:.3f} at x={px:.2f}")

    print("Figure 3.4.1 (p.18) bias-variance")
    p = doc[17]
    x, y = axis(165.3, 0, 358.5, 1), axis(186.3, 0, 62.1, 1.4)
    lo = min(curve(p, RED, x, y), key=lambda t: t[1])
    print(f"  lowest test error {lo[1]:.2f} at {lo[0]:.2f} of the axis; noise {y(179.2):.2f}; sweet spot line at {x(267.2):.2f}")
    for n, c in (("bias^2", BLUE), ("variance", ORANGE), ("test error", RED)):
        show(n, curve(p, c, x, y), (0.001, 0.527, 0.999))

    print("Figure 5.3.1 (p.27) ROC")
    p = doc[26]
    x, y = axis(192.3, 0, 343.9, 1), axis(195.5, 0, 65.4, 1)
    roc = (185, 58, 352, 203)
    show("logistic", curve(p, BLUE, x, y, roc), (0.1, 0.2, 0.4, 0.6))
    show("k-NN", curve(p, ORANGE, x, y, roc), (0.1, 0.2, 0.4, 0.6))

    print("Figure 5.5.1 (p.27) loss curves")
    box = (140, 455, 380, 600)
    xs, ys = ticks(p, box)
    x, y = axis(xs[0], 0, xs[-1], 100), axis(ys[-1], 0, ys[0], 1.2)
    train, val = curve(p, BLUE, x, y, box), curve(p, ORANGE, x, y, box)
    lo = min(val, key=lambda t: t[1])
    print(f"  validation minimum {lo[1]:.3f} at epoch {lo[0]:.0f}")
    for d in p.get_drawings():
        r = d["rect"]
        vertical = d["type"] == "s" and r.width < 0.1 and r.height > 80 and r.y0 > 455
        if vertical and d["dashes"] != "[] 0":
            print(f"  dashed early-stop line at epoch {x(r.x0):.1f}")
    show("train", train, (2, 20, 40, 60, 76, 99))
    show("validation", val, (2, 20, 40, 60, 76, 99))

    print("Figure 7.1.2 (p.34) impurity")
    p = doc[33]
    x, y = axis(176.6, 0, 345.8, 1), axis(312.5, 0, 207.4, 1)
    for n, c in (("entropy", BLUE), ("gini x2", ORANGE), ("misclassification", GREEN)):
        show(n, curve(p, c, x, y, (168, 202, 355, 318)), (0.1, 0.2, 0.5, 0.8))

    print("Figure 8.2.1 (p.39) activations")
    p = doc[38]
    x, y = axis(162.2, -4, 365.1, 4), axis(564.5, -1, 447.7, 3)
    box = (152, 438, 376, 580)
    for n, c in (("sigmoid", BLUE), ("tanh", ORANGE), ("relu", GREEN), ("leaky relu", PURPLE)):
        show(n, curve(p, c, x, y, box), (-3.99, -2, 0.01, 1, 2, 2.9))

    print("Figure 2.3.1 (p.13) gradient-descent paths")
    p = doc[12]
    y = axis(357.2, -3, 228.8, 3)
    for n, left, right in (("eta=0.1", 119.5, 248.0), ("eta=0.6", 285.4, 413.9)):
        pts = curve(p, ORANGE, axis(left, -3, right, 3), y, (left, 228, right, 358))
        print(f"  {n}: {len(pts) - 1} steps, first points {[(round(a, 2), round(b, 2)) for a, b in pts[:5]]}")

    print("Figure 9.3.1 (p.45) scree plot")
    p = doc[44]
    box = (270, 240, 435, 420)
    xs, ys = ticks(p, box)
    x, y = axis(xs[0], 0, xs[-1], 60), axis(ys[-1], 0, ys[0], 1)
    cum = curve(p, ORANGE, x, y, box)
    print("  cumulative:", ", ".join(f"{n}: {at(cum, n + 0.001) or 0:.3f}" for n in (1, 2, 3, 5, 10, 15, 20, 21, 30, 40)))
    bars = [y(d["rect"].y0) for d in p.get_drawings()
            if d["type"].startswith("f") and 1 < d["rect"].width < 4 and d["rect"].x0 > xs[0] - 3 and d["rect"].y1 > ys[-1] - 1
            and d.get("fill") and d["fill"][2] > 0.6 and d["fill"][0] < 0.6]
    print(f"  {len(bars)} individual bars, first five: {[round(b, 3) for b in bars[:5]]}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
