"""Rebuild the displayed equations of the book."""
import re

from app.pdf.text import span_text

EQUATION_NUMBER = re.compile(r"\((\d\.\d\.\d)\)")


def in_brackets(text):
    """Add brackets when the text is a sum or a product."""
    return f"({text})" if re.search(r"[+−×]", text) else text


def formula_text(page, box):
    """Rebuild a displayed equation as one line, e.g. sigmoid(z) = 1 / (1 + e^(−z)).

    Plain extraction loses the fraction bar, which changes the meaning. We look
    for the bar (a short horizontal stroke) and put whatever is above it and
    below it into "(top) / (bottom)".
    """
    spans = []
    for block in page.get_text("dict", clip=box)["blocks"]:
        for line in block.get("lines", []):
            spans += [s for s in line["spans"] if s["text"].strip()]
    bars = [
        d["rect"]
        for d in page.get_drawings()
        if d["type"] == "s" and d["rect"].height < 0.5 and 15 < d["rect"].width < 300 and box.contains(d["rect"])
    ]

    def flatten(items):
        return "".join(span_text(s) for s in sorted(items, key=lambda s: s["bbox"][0])).strip()

    pieces = []
    for bar in bars:
        over_bar = [s for s in spans if bar.x0 - 2 <= (s["bbox"][0] + s["bbox"][2]) / 2 <= bar.x1 + 2]
        top = [s for s in over_bar if s["origin"][1] < bar.y0]
        bottom = [s for s in over_bar if s["origin"][1] >= bar.y0 and s["text"].strip() != "."]
        spans = [s for s in spans if s not in over_bar]
        pieces.append((bar.x0, f" {in_brackets(flatten(top))} / {in_brackets(flatten(bottom))} "))
    pieces += [(s["bbox"][0], span_text(s)) for s in spans]
    text = "".join(t for _, t in sorted(pieces, key=lambda p: p[0]))
    text = text.replace(")^(", "")
    text = re.sub(r"\s*([=×+−|])\s*", r" \1 ", text)
    text = text.replace("^( − ", "^(−")
    text = EQUATION_NUMBER.sub("", text)
    return re.sub(r"\s+", " ", text).strip(" .")
