"""Shared fixtures. No test needs an LLM key: the LLM is replaced by canned replies."""
import pytest
from fastapi.testclient import TestClient

from app import config, main
from app.chat import answer
from app.pdf.extract import extract


@pytest.fixture(scope="session")
def elements():
    return extract(config.PDF_PATH)


@pytest.fixture(scope="session")
def client():
    with TestClient(main.app) as test_client:
        yield test_client


@pytest.fixture
def fake_llm(monkeypatch):
    """Make the LLM return the given replies one after the other."""

    def replace(*replies):
        queue = list(replies)
        monkeypatch.setattr(answer, "ask_json", lambda messages, usage: queue.pop(0))

    return replace
