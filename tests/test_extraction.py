"""Reading the PDF."""
import pytest

from app.pdf.extract import PdfError, extract


def test_every_table_and_figure_is_found(elements):
    tables = [e for e in elements if e.kind == "table"]
    figures = [e for e in elements if e.kind == "figure"]
    assert len(tables) == 15 and len(figures) == 18
    assert all(e.caption and e.section and e.page for e in tables + figures)


def test_table_rows_stay_together(elements):
    guide = next(e for e in elements if e.label == "Table A.1.1")
    assert guide.page == 47
    assert "| k-nearest neighbours | medium | yes | slow | small, low-dimensional data |" in guide.text
    assert "Scales to big data = slow" in guide.text


def test_fractions_keep_their_bar(elements):
    formulas = " ".join(e.text for e in elements if e.kind == "formula")
    assert "(P(evidence | hypothesis) × P(hypothesis)) / P(evidence)" in formulas
    assert "sigmoid(z) = 1 / (1 + e^(−z))" in formulas


def test_paragraph_continues_on_next_page(elements):
    forest = next(e for e in elements if "Definition 7.2.1" in e.text)
    assert "the ensemble more accurate" in forest.text


def test_unreadable_pdf(tmp_path):
    broken = tmp_path / "broken.pdf"
    broken.write_bytes(b"this is not a pdf")
    with pytest.raises(PdfError):
        extract(broken)
    with pytest.raises(PdfError):
        extract(tmp_path / "missing.pdf")
