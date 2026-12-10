"""The calculator and the checks on LLM answers."""
import pytest

from app import main
from app.chat.answer import show_working
from app.chat.calculator import CalculationError, calculate, pretty, run_steps
from app.chat.checks import check_evidence, unsupported_numbers


def test_calculator():
    assert calculate("40 + 2.1*70 - 1.5*5") == pytest.approx(179.5)
    assert calculate("1/(1+exp(−2))") == pytest.approx(0.8808, abs=1e-4)
    steps = run_steps([{"name": "p", "expression": "95/300"}, {"name": "pct", "expression": "p*100"}])
    assert pretty(steps[1]["value"]) == "31.6667"


@pytest.mark.parametrize("bad", ["__import__('os')", "open('x')", "(1).real", "9**9**9", "1/0", "", "price*2"])
def test_calculator_refuses_everything_else(bad):
    with pytest.raises(CalculationError):
        calculate(bad)


def test_invented_quote_is_rejected(client, fake_llm):
    invented = {"in_book": True, "answer": "Yes.", "evidence": [{"excerpt": 1, "quote": "everyone knows that ridge does this"}]}
    fake_llm(invented, invented)
    reply = client.post("/ask", json={"question": "Does ridge set weights to zero?"}).json()
    assert reply["sources"] == [] and "don't know" in reply["answer"]


def test_misspelled_field_is_not_a_refusal(client, fake_llm):
    evidence = [{"excerpt": 1, "quote": "Ridge = no; Lasso = yes"}]
    fake_llm({"in_bool": True, "evidence": evidence, "answer": "No, only lasso does."})
    reply = client.post("/ask", json={"question": "Does ridge regression set weights to exactly zero?"}).json()
    assert reply["answer"] == "No, only lasso does." and reply["sources"][0]["label"] == "Table 3.5.1"


def test_number_from_nowhere_is_rejected():
    assert unsupported_numbers("It is 1234.", ["The book says 12."], []) == ["1234"]
    results = [{"name": "p", "expression": "95/300", "value": 95 / 300}]
    for rounded in ("31.67%", "31.7%", "32%", "0.317"):
        assert unsupported_numbers(f"Precision is {rounded}.", ["95 of 300"], results) == []
    assert unsupported_numbers("Precision is 31%.", ["95 of 300"], results) == ["31"]


def test_working_shows_only_the_values_it_uses():
    steps = run_steps([{"name": "all", "expression": "100"}, {"name": "unused", "expression": "7"}, {"name": "r", "expression": "95/all"}])
    assert show_working(steps) == "all = 100\nr = 95/all = 0.95"


def test_exercise_is_not_proof(client):
    chunks = main.state["index"].chunks
    exercise = next(c for c in chunks if "flags 300 transactions" in c.text)
    example = next(c for c in chunks if "A fraud detector is tested" in c.text)
    asks = {"excerpt": 1, "quote": "it now flags 300 transactions, 95 of them fraudulent"}
    proves = {"excerpt": 2, "quote": "tested on 10,000 transactions, 100 of which are fraudulent"}
    assert check_evidence([asks], [exercise, example])[0] == []
    assert check_evidence([asks, proves], [exercise, example]) == ([example], [])


def test_calculation_is_done_in_python(client, fake_llm):
    draft = {
        "in_book": True,
        "evidence": [{"excerpt": 9, "quote": "an intercept of 40, a weight of 2.1 on area in square metres"}],
        "calculations": [{"name": "price", "expression": "40 + 2.1*70 - 1.5*5"}],
        "answer": "Use the model.",
    }
    fake_llm(draft, {"answer": "The predicted price is $179,500."})
    reply = client.post("/ask", json={"question": "House-price model: 70 m², 5 years old. Price?"}).json()
    assert "price = 40 + 2.1*70 - 1.5*5 = 179.5" in reply["answer"]
    assert reply["sources"] == [{"section": "3.2 Fitting by Least Squares", "page": 16, "type": "text", "label": ""}]
