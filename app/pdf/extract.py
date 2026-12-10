"""Turn the PDF into a list of typed elements.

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
from dataclasses import dataclass
from pathlib import Path

import pymupdf

from app.pdf.formulas import EQUATION_NUMBER, formula_text
from app.pdf.tables import parse_table, table_to_text
from app.pdf.text import Joiner, block_text, first_span, is_bold

BODY_MIN_SIZE = 9.85  # body text is 9.9 to 10.1 pt, everything smaller is a float
HEADER_BOTTOM = 40
FOOTER_TOP = 680
CAPTION = re.compile(r"^(Figure|Table)\s+([\dA]\.\d\.\d)\.\s*(.*)", re.S)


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
    bbox: tuple = ()  # position of a table or figure on the page


def figure_box(page, caption_block, blocks):
    """The area between the caption and the nearest body text above it."""
    bottom = caption_block["bbox"][1]
    top = HEADER_BOTTOM
    for block in blocks:
        span = first_span(block)
        if span and block["bbox"][3] <= bottom and span["size"] >= BODY_MIN_SIZE and block["bbox"][3] > top:
            top = block["bbox"][3]
    return (40, top + 2, 470, caption_block["bbox"][3] + 4)


def find_floats(page, blocks, join):
    """The tables and figures of a page. Their section is filled in later."""
    floats = []
    for block in blocks:
        match, span = CAPTION.match(block_text(block)), first_span(block)
        if not match or not is_bold(span) or span["size"] > 9.5:
            continue
        kind, label, caption = match.group(1).lower(), f"{match.group(1)} {match.group(2)}", join(match.group(3))
        if kind == "table":
            rows, box = parse_table(page, block, join)
            text = table_to_text(label, caption, rows)
        else:
            box = figure_box(page, block, blocks)
            text = f"{label}. {caption}"
        floats.append(Element(kind, page.number + 1, "", text, label, caption, tuple(round(v, 1) for v in box)))
    return floats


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

    for page in doc:
        number = page.number + 1
        blocks = [b for b in page.get_text("dict", sort=False)["blocks"] if b.get("lines") and block_text(b)]
        blocks = [b for b in blocks if b["bbox"][3] > HEADER_BOTTOM and b["bbox"][1] < FOOTER_TOP]

        if number == 1:
            elements.append(Element("text", 1, "Title page", join(" ".join(block_text(b) for b in blocks))))
            continue
        if number in (3, 4):  # the table of contents is rebuilt from the PDF outline
            continue

        floats = find_floats(page, blocks, join)
        areas = [pymupdf.Rect(f.bbox) for f in floats]

        equation_lines = []
        box_kind = None
        for block in blocks:
            box = pymupdf.Rect(block["bbox"])
            centre = pymupdf.Point((box.x0 + box.x1) / 2, (box.y0 + box.y1) / 2)
            if any(area.contains(centre) for area in areas):
                continue
            span, raw = first_span(block), block_text(block)
            size, white = span["size"], span["color"] == 0xFFFFFF

            if size > 50:  # the huge chapter number is in the same block as the title
                chapter_number, _, title = raw.partition("\n")
                section = f"{chapter_number.strip()} {join(title)}".strip()
                continue
            if size > 20:
                title = join(raw)
                if title == "Preface":
                    section = title
                elif re.fullmatch(r"[\dA]", section):
                    section = f"{section} {title}"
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
            if white:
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
                previous = None
            unfinished = previous and not re.search(r"[.?!:”)]$", previous.text) and previous.kind not in ("table", "figure")
            in_box = box_kind and previous and previous.kind == box_kind
            if previous and not bold and (unfinished or in_box):
                previous.text = join(previous.text + "\n" + text)
                if box_kind == "example":
                    box_kind = None
                continue
            elements.append(Element(kind, number, section, text))

        elements += floats
        if floats:  # the running text goes last, so that a paragraph can continue on the next page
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
        title = re.sub(r"\s+", " ", title).strip()
        if level == 1:
            chapter += 1
            name = f"Chapter {chapter}" if chapter <= 9 else "Appendix A"
            lines.append(f"{name}: {title} (PDF page {page})")
        elif title != "Exercises":
            lines.append(f"  {by_title.get(title, title)} (PDF page {page})")
    return [Element("text", 3, "Contents", "Table of contents of the book, with 9 chapters and an appendix.\n" + "\n".join(lines))]
