"""The web API. Start it with:  uvicorn app.main:app --port 8000"""
import logging
import time
from contextlib import asynccontextmanager
from functools import lru_cache

import pymupdf
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field, field_validator

from app import config
from app.chat.answer import answer_question
from app.chat.llm import LLMError, LLMNotConfigured, check_configuration
from app.chat.search import load_index
from app.pdf.extract import PdfError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("pdfbot")

state = {"index": None, "problem": None}


@asynccontextmanager
async def lifespan(_app):
    try:
        state["index"], state["problem"] = load_index(), None
        log.info("Ready with %d chunks", len(state["index"].chunks))
    except PdfError as error:  # keep running, so that the API can explain what is wrong
        state["index"], state["problem"] = None, str(error)
        log.error("The book could not be loaded: %s", error)
    yield


app = FastAPI(title="Machine Learning Essentials chatbot", lifespan=lifespan)


class Question(BaseModel):
    question: str = Field(max_length=config.MAX_QUESTION_LENGTH)

    @field_validator("question")
    @classmethod
    def not_empty(cls, value):
        value = " ".join(value.split())
        if not any(c.isalnum() for c in value):
            raise ValueError("question must not be empty")
        return value


class Source(BaseModel):
    section: str
    page: int
    type: str
    label: str


class Answer(BaseModel):
    answer: str
    sources: list[Source]


@app.exception_handler(RequestValidationError)
async def invalid_input(_request: Request, error: RequestValidationError):
    problems = [e["msg"].removeprefix("Value error, ") for e in error.errors()]
    hint = 'Send JSON like {"question": "What is overfitting?"}.'
    return JSONResponse(status_code=422, content={"detail": f"{'; '.join(problems)}. {hint}"})


def book():
    if state["index"] is None:
        raise HTTPException(503, f"The book is not available: {state['problem'] or 'still loading'}")
    return state["index"]


@app.post("/ask", response_model=Answer)
def ask(body: Question, response: Response):
    index, started = book(), time.perf_counter()
    try:
        answer, chunks, usage = answer_question(body.question, index)
    except LLMNotConfigured as error:
        raise HTTPException(503, str(error)) from error
    except LLMError as error:
        raise HTTPException(502, str(error)) from error

    # Speed and token counts go in headers and in the log, so the JSON keeps the agreed format.
    seconds = time.perf_counter() - started
    response.headers["X-Seconds"] = f"{seconds:.2f}"
    response.headers["X-Model"] = ",".join(dict.fromkeys(usage.models))
    response.headers["X-Tokens"] = f"{usage.input_tokens}+{usage.output_tokens}"
    log.info(
        "%.2fs (LLM %.2fs, %d calls, %d+%d tokens) %s",
        seconds, usage.seconds, usage.calls, usage.input_tokens, usage.output_tokens, body.question[:80],
    )
    sources, seen = [], set()
    for chunk in chunks:
        key = (chunk.section, chunk.page, chunk.type, chunk.label)
        if key not in seen:
            seen.add(key)
            sources.append(Source(section=chunk.section, page=chunk.page, type=chunk.type, label=chunk.label))
    return Answer(answer=answer, sources=sources)


@app.get("/health")
def health():
    problem = state["problem"]
    try:
        check_configuration()
    except LLMError as error:
        problem = problem or str(error)
    chunks = len(state["index"].chunks) if state["index"] else 0
    return {"status": "error" if problem else "ok", "problem": problem, "chunks": chunks, "models": config.LLM_MODELS}


@lru_cache(maxsize=64)
def render(page, box):
    with pymupdf.open(config.PDF_PATH) as doc:
        return doc[page - 1].get_pixmap(dpi=160, clip=box or None).tobytes("png")


@app.get("/picture")
def picture(page: int, label: str = ""):
    """The table or figure as it looks in the book, or the whole page without a label."""
    if not 1 <= page <= 48:
        raise HTTPException(404, "The book has pages 1 to 48")
    box = None
    if label:
        box = next((tuple(c.bbox) for c in book().chunks if c.label == label and c.page == page), None)
        if box is None:
            raise HTTPException(404, f"{label} is not on page {page}")
    return Response(render(page, box), media_type="image/png")


@app.get("/", include_in_schema=False)
def web_page():
    return FileResponse(config.ROOT / "app" / "static" / "index.html")
