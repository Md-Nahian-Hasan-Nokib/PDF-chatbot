"""Step 1: turn the PDF into a list of typed elements.

The book was typeset with LaTeX, so its layout is very regular. Fonts, sizes
and colours tell us what each piece of text is:

    14.3 pt bold blue     section heading        "7.1 Decision Trees"
    24.8 pt bold blue     chapter title
    ~10 pt                body text
    <= 9.1 pt             captions, tables and labels drawn inside figures
    white 9 pt bold       title bar of a "Worked Example" or "Chapter Summary" box

We read that structure directly. There is no OCR and no layout model.
"""
import re
from dataclasses import asdict, dataclass
from pathlib import Path

import pymupdf

BODY_MIN_SIZE = 9.85  # body text is 9.9 to 10.1 pt, everything smaller is a float
HEADER_BOTTOM = 40  # running header sits above this y coordinate
FOOTER_TOP = 680  # page number sits below this one
CAPTION = re.compile(r"^(Figure|Table)\s+([\dA]\.\d\.\d)\.\s*(.*)", re.S)
EQUATION_NUMBER = re.compile(r"\((\d\.\d\.\d)\)")
NUMBER_WORDS = {"one", "two", "three", "four", "five", "six", "seven", "eight", "nine"}
SUPERSCRIPT = {"2": "²", "3": "³"}


class PdfError(Exception):
    """The PDF is missing, damaged, encrypted or has no text."""


@dataclass
class Element:
    kind: str  # text, definition, example, key_idea, summary, exercise, formula, table, figure
    page: int  # PDF page, counted from 1
    section: str  # "7.1 Decision Trees"
    text: str
    label: str = ""  # "Table 3.5.1" / "Figure 7.1.1"
    caption: str = ""
    bbox: tuple = ()  # where the table or figure sits on the page, used for the picture

    def to_dict(self):
        return asdict(self)


# --------------------------------------------------------------------------
# small text helpers
# --------------------------------------------------------------------------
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
        unbroken = re.sub(r"\S+-\n\S+", " ", text)  # ignore the broken words themselves
        self.words = {w.lower() for w in re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", unbroken)}

    def _fix(self, match):
        left, right = match.group(1), match.group(2)
        joined, hyphenated = (left + right).lower(), f"{left}-{right}".lower()
        if joined in self.words:
            return left + right
        if hyphenated in self.words or (left.lower() in self.words and right.lower() in self.words):
            return f"{left}-{right}"
        if right.lower() in NUMBER_WORDS:  # "seventy-five"
            return f"{left}-{right}"
        return left + right

    def join(self, text):
        text = re.sub(r"([^\W\d_]+)-\s*\n\s*([^\W\d_]+)", self._fix, text)
        text = re.sub(r"([—–])\s*\n\s*", r"\1", text)  # no space after a dash at a line end
        text = re.sub(r"\s+", " ", text)
        text = re.sub(r"(?<![\d.])(\d{1,3}) (\d{3})(?!\d)", r"\1,\2", text)  # 10 000 -> 10,000
        return text.strip()


# --------------------------------------------------------------------------
# formulas
# --------------------------------------------------------------------------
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
        wrap = lambda t: f"({t})" if re.search(r"[+−×]", t) else t
        pieces.append((bar.x0, f" {wrap(flatten(top))} / {wrap(flatten(bottom))} "))
    pieces += [(s["bbox"][0], span_text(s)) for s in spans]
    text = "".join(t for _, t in sorted(pieces, key=lambda p: p[0]))
    text = text.replace(")^(", "")  # neighbouring superscripts are one exponent
    text = re.sub(r"\s*([=×+−|])\s*", r" \1 ", text)
    text = text.replace("^( − ", "^(−")
    text = EQUATION_NUMBER.sub("", text)
    return re.sub(r"\s+", " ", text).strip(" .")


# --------------------------------------------------------------------------
# tables
# --------------------------------------------------------------------------
def parse_table(page, caption_block, join):
    """Return (rows, bbox). rows[0] is the header.

    The tables have horizontal rules but no vertical lines, so generic table
    finders guess the columns badly. Two facts make them easy to read:
      * columns are separated by a vertical strip of white space that no row crosses;
      * LaTeX writes cells one after another, row by row. A wrapped cell keeps
        writing in the same column. So a new row starts exactly when the writing
        position jumps back to the first column.
    """
    top = caption_block["bbox"][3]
    rules = sorted(
        (
            d["rect"]
            for d in page.get_drawings()
            if d["type"] == "s" and d["rect"].height < 0.5 and d["rect"].width > 150 and d["rect"].y0 > top
        ),
        key=lambda r: r.y0,
    )
    if len(rules) >= 3 and rules[2].y0 - rules[0].y0 < 300:
        head_top, middle, bottom = rules[0].y0, rules[1].y0, rules[2].y0
    else:  # the confusion matrix has a single rule under its header
        head_top, middle, bottom = top, rules[0].y0, rules[0].y0 + 32

    box = pymupdf.Rect(40, head_top, 470, bottom + 1)
    lines = [  # sort=False keeps the order in which LaTeX wrote the cells
        line
        for block in page.get_text("dict", clip=box, sort=False)["blocks"]
        for line in block.get("lines", [])
        if line_text(line).strip()
    ]
    upright = [line for line in lines if line["dir"][0] > 0.9]
    side_title = "".join(line_text(line) for line in lines if line["dir"][0] <= 0.9).strip()  # rotated "Actual"

    # Columns: merge the x range of every line, the gaps left over are the separators.
    body_lines = [line for line in upright if line["bbox"][1] > middle - 2]
    columns = []
    for x0, x1 in sorted((line["bbox"][0], line["bbox"][2]) for line in body_lines):
        if columns and x0 < columns[-1][1] + 3:
            columns[-1][1] = max(columns[-1][1], x1)
        else:
            columns.append([x0, x1])

    def column_of(line):
        centre = (line["bbox"][0] + line["bbox"][2]) / 2
        return min(range(len(columns)), key=lambda i: max(columns[i][0] - centre, centre - columns[i][1], 0))

    header, top_title = [""] * len(columns), ""
    head_lines = [line for line in upright if line not in body_lines]
    head_columns = [column_of(line) for line in head_lines]
    for i in range(len(head_lines) - 2, -1, -1):
        # Justified text can push a word ("Scales   to") towards the next column. Cells are
        # written left to right, so a word can never lie to the right of the one after it.
        head_columns[i] = min(head_columns[i], head_columns[i + 1])
    for line, col in zip(head_lines, head_columns):
        if is_bold(line["spans"][0]):  # a title that spans all columns: "Predicted"
            top_title = line_text(line).strip() + " "
        else:
            header[col] += "\n" + line_text(line)
    header = [top_title + name if name else name for name in header]

    rows, previous = [], None
    for line in body_lines:
        col = column_of(line)
        if previous is None or (col == 0 and previous != 0):
            rows.append([""] * len(columns))
        rows[-1][col] += "\n" + line_text(line)
        previous = col

    if side_title:
        for row in rows:
            row[0] = f"{side_title} {row[0]}"
    rows = [[join(cell) for cell in row] for row in [header] + rows]
    return rows, (40, caption_block["bbox"][1] - 4, 470, bottom + 6)


def table_to_text(label, caption, rows):
    """Markdown grid for people, plus one sentence per row for search and the LLM.

    In the sentence every value carries its column name, so "slow" can never be
    separated from "Scales to big data".
    """
    header, body = rows[0], rows[1:]
    grid = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    grid += ["| " + " | ".join(row) + " |" for row in body]
    sentences = []
    for row in body:
        first = f"{header[0]} = {row[0]}; " if header[0] else f"{row[0]}: "
        sentences.append("- " + first + "; ".join(f"{name} = {value}" for name, value in zip(header[1:], row[1:])))
    return f"{label}. {caption}\n" + "\n".join(grid) + "\nRow by row:\n" + "\n".join(sentences)


# --------------------------------------------------------------------------
# figures
# --------------------------------------------------------------------------
def figure_box(page, caption_block, blocks):
    """The area between the caption and the nearest body text above it."""
    bottom = caption_block["bbox"][1]
    top = HEADER_BOTTOM
    for block in blocks:
        span = first_span(block)
        if span and block["bbox"][3] <= bottom and span["size"] >= BODY_MIN_SIZE and block["bbox"][3] > top:
            top = block["bbox"][3]
    return (40, top + 2, 470, caption_block["bbox"][3] + 4)


# --------------------------------------------------------------------------
# main entry point
# --------------------------------------------------------------------------
def open_pdf(path):
    path = Path(path)
    if not path.exists():
        raise PdfError(f"PDF not found: {path.name}")
    try:
        doc = pymupdf.open(path)
        if doc.needs_pass:
            raise PdfError(f"{path.name} is password protected")
        if not doc.is_pdf or not any(page.get_text().strip() for page in doc):
            raise PdfError(f"{path.name} contains no readable text")
    except PdfError:
        raise
    except Exception as error:
        raise PdfError(f"Cannot read {path.name}: {error}") from error
    return doc


def extract(pdf_path):
    """Read the whole book and return its elements in reading order."""
    doc = open_pdf(pdf_path)
    join = Joiner(doc).join
    elements, sections = [], {}
    section = "Front matter"
    chapter = ""

    for page in doc:
        number = page.number + 1
        blocks = [b for b in page.get_text("dict", sort=False)["blocks"] if b.get("lines") and block_text(b)]
        blocks = [b for b in blocks if b["bbox"][3] > HEADER_BOTTOM and b["bbox"][1] < FOOTER_TOP]

        if number == 1:
            elements.append(Element("text", 1, "Title page", join(" ".join(block_text(b) for b in blocks))))
            continue
        if number in (3, 4):  # table of contents: rebuilt below from the PDF outline
            continue

        # Pass 1: tables and figures. Their areas are removed from the normal text flow.
        floats = []
        for block in blocks:
            match = CAPTION.match(block_text(block))
            if not match or not is_bold(first_span(block)) or first_span(block)["size"] > 9.5:
                continue
            kind, label = match.group(1).lower(), f"{match.group(1)} {match.group(2)}"
            caption = join(match.group(3))
            if kind == "table":
                rows, box = parse_table(page, block, join)
                text = table_to_text(label, caption, rows)
            else:
                box = figure_box(page, block, blocks)
                text = f"{label}. {caption}"
            floats.append(Element(kind, number, "", text, label, caption, tuple(round(v, 1) for v in box)))
        areas = [pymupdf.Rect(f.bbox) for f in floats]

        # Pass 2: the running text.
        equation_lines = []  # bounding boxes of blocks that belong to a displayed equation
        box_kind = None
        for block in blocks:
            box = pymupdf.Rect(block["bbox"])
            centre = pymupdf.Point((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2)
            if any(area.contains(centre) for area in areas):
                continue
            span, raw = first_span(block), block_text(block)
            size, white = span["size"], span["color"] == 0xFFFFFF

            if size > 50:  # the huge chapter number is in the same block as the title
                chapter_number = raw.split("\n")[0].strip()
                chapter = join(raw.split("\n", 1)[1]) if "\n" in raw else ""
                section = f"{chapter_number} {chapter}".strip()
                continue
            if size > 20:  # chapter title in its own block, or "Preface"
                title = join(raw)
                if title == "Preface":
                    section = title
                elif re.fullmatch(r"[\dA]", section):
                    chapter, section = title, f"{section} {title}"
                continue
            if 14 < size < 15:
                title = join(raw)
                if re.match(r"^[\dA]\.\d", title):
                    title = re.sub(r"^([\dA]\.\d)\s*", r"\1 ", title)
                    sections[title[:3]] = title
                    section = title
                else:
                    section = f"Chapter {section[0]} {title}"  # "Chapter 7 Exercises"
                box_kind = None
                continue

            # Displayed equations: collect the blocks, then rebuild the formula.
            previous = elements[-1] if elements else None
            opens_equation = previous and previous.page == number and previous.text.endswith(":") and not is_bold(span)
            if equation_lines or EQUATION_NUMBER.search(raw) or (opens_equation and "=" in raw and not white):
                equation_lines.append(box)
                if EQUATION_NUMBER.search(raw):
                    area = pymupdf.Rect(equation_lines[0])
                    for extra in equation_lines[1:]:
                        area |= extra
                    formula = formula_text(page, area + (-2, -2, 2, 2))
                    previous.text += f" {formula} (Equation {EQUATION_NUMBER.search(raw).group(1)})."
                    previous.kind = "formula"
                    equation_lines = []
                continue

            text = join(raw)
            if white:  # title bar of a box
                box_kind = "example" if text.startswith("Worked Example") else "summary"
                elements.append(Element(box_kind, number, section, text + "."))
                continue

            bold = is_bold(span)
            if text.startswith("Definition ") and bold:
                kind, box_kind = "definition", None
            elif bold and span["color"] not in (0x1A4267, 0x000000):
                kind, box_kind = "key_idea", None
            elif bold and re.match(r"^\d\.\d ", text):
                kind, box_kind = "exercise", None
            elif bold:
                kind, box_kind = "text", None
            else:
                kind = box_kind or "text"

            if previous and previous.section != section:
                previous = None  # never glue two sections together
            unfinished = previous and not re.search(r"[.?!:”)]$", previous.text) and previous.kind not in ("table", "figure")
            in_box = box_kind and previous and previous.kind == box_kind
            if previous and not bold and (unfinished or in_box):
                previous.text = join(previous.text + "\n" + text)  # same paragraph or same box
                if box_kind == "example":
                    box_kind = None  # example boxes hold exactly one paragraph
                continue
            elements.append(Element(kind, number, section, text))

        elements += floats
        if floats and elements:  # keep the running text last, so a paragraph can continue on the next page
            running = [e for e in elements if e.page == number and e.kind not in ("table", "figure")]
            others = [e for e in elements if e.page != number or e.kind in ("table", "figure")]
            elements = others + running if running else elements

    # A float belongs to the section in its number: Figure 5.3.1 is section 5.3,
    # even when LaTeX moved it onto a page where section 5.5 starts.
    for element in elements:
        if element.kind in ("table", "figure"):
            element.section = sections[element.label.split()[1][:3]]

    elements += contents_elements(doc, sections)
    return elements


def contents_elements(doc, sections):
    """One small element that answers "which chapters does the book have?"."""
    lines, chapter = [], 0
    by_title = {re.sub(r"^\S+\s", "", title): title for title in sections.values()}
    for level, title, page in doc.get_toc():
        title = join_spaces(title)
        if level == 1:
            chapter += 1
            name = f"Chapter {chapter}" if chapter <= 9 else "Appendix A"
            lines.append(f"{name}: {title} (PDF page {page})")
        elif title != "Exercises":
            lines.append(f"  {by_title.get(title, title)} (PDF page {page})")
    return [Element("text", 3, "Contents", "Table of contents of the book, with 9 chapters and an appendix.\n" + "\n".join(lines))]


def join_spaces(text):
    return re.sub(r"\s+", " ", text).strip()
