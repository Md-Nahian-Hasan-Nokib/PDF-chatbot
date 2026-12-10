"""Small helpers that turn PyMuPDF spans, lines and blocks into clean text."""
import re

NUMBER_WORDS = {"one", "two", "three", "four", "five", "six", "seven", "eight", "nine"}
SUPERSCRIPT = {"2": "²", "3": "³"}


def span_text(span):
    """Text of one span. Raised digits become real superscripts (m2 -> m²).

    PyMuPDF sets the superscript flag (bit 0) on anything above the baseline,
    which includes the top half of a fraction. A real superscript is also small.
    """
    text = span["text"]
    if span["flags"] & 1 and span["size"] < 8.5 and text.strip():
        raised = text.strip()
        return SUPERSCRIPT.get(raised, f"^({raised})")
    return text


def line_text(line):
    return "".join(span_text(s) for s in line["spans"])


def block_text(block):
    return "\n".join(line_text(line) for line in block["lines"]).strip()


def first_span(block):
    for line in block["lines"]:
        for span in line["spans"]:
            if span["text"].strip():
                return span
    return None


def is_bold(span):
    return "Bold" in span["font"]


class Joiner:
    """Joins broken lines and repairs words that were hyphenated at a line end.

    "rep-/resentations" must become "representations", but "long-/term" must
    stay "long-term". The book's own vocabulary decides which one is right.
    """

    def __init__(self, doc):
        text = "\n".join(page.get_text() for page in doc)
        unbroken = re.sub(r"\S+-\n\S+", " ", text)
        self.words = {w.lower() for w in re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", unbroken)}

    def _fix(self, match):
        left, right = match.group(1), match.group(2)
        joined, hyphenated = (left + right).lower(), f"{left}-{right}".lower()
        if joined in self.words:
            return left + right
        if hyphenated in self.words or (left.lower() in self.words and right.lower() in self.words):
            return f"{left}-{right}"
        if right.lower() in NUMBER_WORDS:
            return f"{left}-{right}"
        return left + right

    def join(self, text):
        text = re.sub(r"([^\W\d_]+)-\s*\n\s*([^\W\d_]+)", self._fix, text)
        text = re.sub(r"([—–])\s*\n\s*", r"\1", text)
        text = re.sub(r"\s+", " ", text)
        text = re.sub(r"(?<![\d.])(\d{1,3}) (\d{3})(?!\d)", r"\1,\2", text)  # 10 000 -> 10,000
        return text.strip()
