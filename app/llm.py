"""A small client for any LLM that offers the OpenAI-style chat API."""
import json
import logging
import re
import time

import httpx

from app import config

log = logging.getLogger("pdfbot")
RETRY_STATUS = {429, 500, 502, 503, 504}


class LLMError(Exception):
    """The LLM could not be reached or gave an unusable reply."""


class LLMNotConfigured(LLMError):
    """No model or no key in the environment."""


class Usage:
    """Counts calls, tokens and seconds for one question."""

    def __init__(self):
        self.calls = self.input_tokens = self.output_tokens = 0
        self.seconds = 0.0


def check_configuration():
    if not config.LLM_BASE_URL:
        raise LLMNotConfigured(f"Unknown LLM_PROVIDER '{config.LLM_PROVIDER}'. Use one of {', '.join(config.PROVIDERS)}.")
    if not config.LLM_MODEL:
        raise LLMNotConfigured("LLM_MODEL is not set. Copy .env.example to .env and fill it in.")
    if not config.LLM_API_KEY and config.LLM_PROVIDER != "ollama":
        raise LLMNotConfigured("LLM_API_KEY is not set. Copy .env.example to .env and fill it in.")


def ask_json(messages, usage, attempts=4):
    """Send the messages and return the reply as a dict."""
    check_configuration()
    body = {
        "model": config.LLM_MODEL,
        "messages": messages,
        "temperature": 0,
        "response_format": {"type": "json_object"},
    }
    headers = {"Authorization": f"Bearer {config.LLM_API_KEY or 'none'}"}
    problem = "no reply"

    for attempt in range(attempts):
        started = time.perf_counter()
        wait = 2.0 * (attempt + 1)
        try:
            reply = httpx.post(
                f"{config.LLM_BASE_URL}/chat/completions", json=body, headers=headers, timeout=config.LLM_TIMEOUT_SECONDS
            )
            usage.seconds += time.perf_counter() - started
            if reply.status_code == 200:
                data = reply.json()
                tokens = data.get("usage") or {}
                usage.calls += 1
                usage.input_tokens += tokens.get("prompt_tokens") or 0
                usage.output_tokens += tokens.get("completion_tokens") or 0
                return parse_json(data["choices"][0]["message"]["content"])
            problem = f"HTTP {reply.status_code}"
            log.warning("LLM replied %s: %s", problem, reply.text[:300])
            if reply.status_code not in RETRY_STATUS:
                raise LLMError(f"The LLM refused the request ({problem}). Check the key and the model name.")
            wait = wait_time(reply, wait)
        except httpx.HTTPError as error:
            problem = type(error).__name__
            log.warning("LLM call failed: %s", problem)
        except (ValueError, KeyError, IndexError, TypeError) as error:
            problem = "reply was not valid JSON"
            log.warning("LLM %s: %s", problem, error)
        if attempt < attempts - 1:
            time.sleep(wait)
    raise LLMError(f"The LLM did not answer ({problem}). Please try again.")


def wait_time(reply, default):
    """Free plans say how long to wait when the limit is reached. Never wait over 30 s."""
    match = re.search(r"(?:retry in|try again in)\s*([\d.]+)\s*s", reply.text, re.I)
    seconds = reply.headers.get("retry-after") or (match and match.group(1)) or default
    try:
        return min(float(seconds) + 0.5, 30.0)
    except ValueError:
        return default


def parse_json(content):
    """Parse a JSON object, also when the model wrapped it in ``` or added words around it."""
    start, end = content.find("{"), content.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object found")
    result = json.loads(content[start : end + 1], strict=False)
    if not isinstance(result, dict):
        raise ValueError("JSON is not an object")
    return result
