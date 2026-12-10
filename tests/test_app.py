"""Fast tests that need no LLM key. The LLM is replaced by canned replies."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app import answer, config, llm, main
from app.calculator import CalculationError, calculate, pretty, run_steps
from app.extract import PdfError, extract


@pytest.fixture(scope="module")
def elements():
    return extract(config.PDF_PATH)


@pytest.fixture(scope="module")
def client():
    with TestClient(main.app) as test_client:
        yield test_client


def fake_llm(monkeypatch, *replies):
    """Make the LLM return these replies one after the other."""
    queue = list(replies)
    monkeypatch.setattr(answer, "ask_json", lambda messages, usage: queue.pop(0))


# ---------------------------------------------------------------- extraction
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


# ---------------------------------------------------------------- calculator
def test_calculator():
    assert calculate("40 + 2.1*70 - 1.5*5") == pytest.approx(179.5)
    assert calculate("1/(1+exp(−2))") == pytest.approx(0.8808, abs=1e-4)
    steps = run_steps([{"name": "p", "expression": "95/300"}, {"name": "pct", "expression": "p*100"}])
    assert pretty(steps[1]["value"]) == "31.6667"


@pytest.mark.parametrize("bad", ["__import__('os')", "open('x')", "(1).real", "9**9**9", "1/0", "", "price*2"])
def test_calculator_refuses_everything_else(bad):
    with pytest.raises(CalculationError):
        calculate(bad)


# ---------------------------------------------------------------- answer checks
def test_invented_quote_is_rejected(client, monkeypatch):
    invented = {"in_book": True, "answer": "Yes.", "evidence": [{"excerpt": 1, "quote": "everyone knows that ridge does this"}]}
    fake_llm(monkeypatch, invented, invented)
    reply = client.post("/ask", json={"question": "Does ridge set weights to zero?"}).json()
    assert reply["sources"] == [] and "don't know" in reply["answer"]


def test_misspelled_field_is_not_a_refusal(client, monkeypatch):
    evidence = [{"excerpt": 1, "quote": "Ridge = no; Lasso = yes"}]
    fake_llm(monkeypatch, {"in_bool": True, "evidence": evidence, "answer": "No, only lasso does."})
    reply = client.post("/ask", json={"question": "Does ridge regression set weights to exactly zero?"}).json()
    assert reply["answer"] == "No, only lasso does." and reply["sources"][0]["label"] == "Table 3.5.1"


def test_number_from_nowhere_is_rejected():
    assert answer.unsupported_numbers("It is 1234.", ["The book says 12."], []) == ["1234"]
    results = [{"name": "p", "expression": "95/300", "value": 95 / 300}]
    for rounded in ("31.67%", "31.7%", "32%", "0.317"):
        assert answer.unsupported_numbers(f"Precision is {rounded}.", ["95 of 300"], results) == []
    assert answer.unsupported_numbers("Precision is 31%.", ["95 of 300"], results) == ["31"]


def test_working_shows_only_the_values_it_uses():
    steps = run_steps([{"name": "all", "expression": "100"}, {"name": "unused", "expression": "7"}, {"name": "r", "expression": "95/all"}])
    assert answer.show_working(steps) == "all = 100\nr = 95/all = 0.95"


def test_exercise_is_not_proof(client):
    chunks = main.state["index"].chunks
    exercise = next(c for c in chunks if "flags 300 transactions" in c.text)
    example = next(c for c in chunks if "A fraud detector is tested" in c.text)
    asks = {"excerpt": 1, "quote": "it now flags 300 transactions, 95 of them fraudulent"}
    proves = {"excerpt": 2, "quote": "tested on 10,000 transactions, 100 of which are fraudulent"}
    assert answer.check_evidence([asks], [exercise, example])[0] == []
    assert answer.check_evidence([asks, proves], [exercise, example]) == ([example], [])


def test_calculation_is_done_in_python(client, monkeypatch):
    draft = {
        "in_book": True,
        "evidence": [{"excerpt": 9, "quote": "an intercept of 40, a weight of 2.1 on area in square metres"}],
        "calculations": [{"name": "price", "expression": "40 + 2.1*70 - 1.5*5"}],
        "answer": "Use the model.",
    }
    fake_llm(monkeypatch, draft, {"answer": "The predicted price is $179,500."})
    reply = client.post("/ask", json={"question": "House-price model: 70 m², 5 years old. Price?"}).json()
    assert "price = 40 + 2.1*70 - 1.5*5 = 179.5" in reply["answer"]
    assert reply["sources"] == [{"section": "3.2 Fitting by Least Squares", "page": 16, "type": "text", "label": ""}]


# ---------------------------------------------------------------- API
@pytest.mark.parametrize("body", [{"question": ""}, {"question": "  ?! "}, {}, {"question": 5}, {"question": "x" * 1001}])
def test_bad_input_gives_422(client, body):
    reply = client.post("/ask", json=body)
    assert reply.status_code == 422 and isinstance(reply.json()["detail"], str)


def test_llm_error_gives_502(client, monkeypatch):
    def fail(messages, usage):
        raise llm.LLMError("The LLM did not answer")

    monkeypatch.setattr(answer, "ask_json", fail)
    assert client.post("/ask", json={"question": "What is bias?"}).status_code == 502


def test_overloaded_model_falls_back_to_the_next(monkeypatch):
    asked = []

    def post(url, json, headers, timeout):
        asked.append(json["model"])
        if json["model"] == "busy":
            return httpx.Response(503, text="high demand")
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"in_book": false}'}}]})

    monkeypatch.setattr(config, "LLM_MODELS", ["busy", "free"])
    monkeypatch.setattr(config, "LLM_API_KEY", "key")
    monkeypatch.setattr(llm.httpx, "post", post)
    assert llm.ask_json([], llm.Usage()) == {"in_book": False}
    assert asked == ["busy", "free"]


def test_missing_key_gives_503(client, monkeypatch):
    monkeypatch.setattr(config, "LLM_API_KEY", "")
    monkeypatch.setattr(config, "LLM_MODELS", ["some-model"])
    monkeypatch.setattr(config, "LLM_PROVIDER", "gemini")
    reply = client.post("/ask", json={"question": "What is bias?"})
    assert reply.status_code == 503 and "LLM_API_KEY" in reply.json()["detail"]


def test_unreadable_book_gives_503(monkeypatch):
    monkeypatch.setattr(main, "state", {"index": None, "problem": None})  # do not disturb the other tests
    monkeypatch.setattr(config, "PDF_PATH", config.ROOT / "missing.pdf")
    with TestClient(main.app) as broken:
        reply = broken.post("/ask", json={"question": "What is bias?"})
        assert reply.status_code == 503 and "PDF not found" in reply.json()["detail"]


def test_picture_of_a_figure(client):
    reply = client.get("/picture", params={"page": 33, "label": "Figure 7.1.1"})
    assert reply.status_code == 200 and reply.content.startswith(b"\x89PNG")
    assert client.get("/picture", params={"page": 99}).status_code == 404
