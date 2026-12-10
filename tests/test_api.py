"""Input checks, errors and pictures of the API."""
import httpx
import pytest
from fastapi.testclient import TestClient

from app import config, main
from app.chat import answer, llm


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
    monkeypatch.setattr(main, "state", {"index": None, "problem": None})
    monkeypatch.setattr(config, "PDF_PATH", config.ROOT / "missing.pdf")
    with TestClient(main.app) as broken:
        reply = broken.post("/ask", json={"question": "What is bias?"})
        assert reply.status_code == 503 and "PDF not found" in reply.json()["detail"]


def test_picture_of_a_figure(client):
    reply = client.get("/picture", params={"page": 33, "label": "Figure 7.1.1"})
    assert reply.status_code == 200 and reply.content.startswith(b"\x89PNG")
    assert client.get("/picture", params={"page": 99}).status_code == 404
