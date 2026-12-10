"""Step 2: group the extracted elements into chunks.

The book is written as short, titled paragraphs, so we cut where the author cut:

  * A table, a figure, a formula and a worked example are each one chunk and are never split.
  * Other paragraphs of the same section are packed together up to MAX_CHUNK_WORDS.
  * A chunk never crosses a section or a page, so its citation is always exact.

There is no overlap. Overlap repairs sentences that were cut in half, and we never cut one.
"""
import json
from dataclasses import asdict, dataclass

from app import config

WHOLE = {"table", "figure", "formula", "example"}  # always a chunk of their own
SOURCE_TYPE = {"table": "table", "figure": "figure", "formula": "formula"}  # everything else is "text"


@dataclass
class Chunk:
    id: int
    type: str  # text, table, figure or formula, as in the API answer
    section: str
    page: int
    label: str
    text: str
    bbox: tuple = ()

    def search_text(self):
        """What we embed. The section name gives context to short paragraphs."""
        return f"{self.section}\n{self.text}"

    def to_dict(self):
        return asdict(self)


def load_figure_descriptions():
    return json.loads(config.FIGURES_PATH.read_text(encoding="utf-8"))


def make_chunks(elements, max_words=None):
    max_words = max_words or config.MAX_CHUNK_WORDS
    descriptions = load_figure_descriptions()
    chunks, open_text = [], None

    def add(element, text):
        chunk = Chunk(
            id=len(chunks),
            type=SOURCE_TYPE.get(element.kind, "text"),
            section=element.section,
            page=element.page,
            label=element.label,
            text=text,
            bbox=element.bbox,
        )
        chunks.append(chunk)
        return chunk

    for element in elements:
        text = element.text
        if element.kind == "figure":
            text += f"\nWhat the figure shows: {descriptions[element.label]}"
        if element.kind == "exercise":
            text = "Exercise (the book gives no answer) " + text

        if element.kind in WHOLE:
            add(element, text)
            continue

        fits = (
            open_text is not None
            and (open_text.section, open_text.page) == (element.section, element.page)
            and len(open_text.text.split()) + len(text.split()) <= max_words
        )
        if fits:
            open_text.text += "\n" + text
        else:
            open_text = add(element, text)
    return chunks
