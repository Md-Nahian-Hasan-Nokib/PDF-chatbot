# Machine Learning Essentials chatbot

A FastAPI chatbot that answers questions about one book, *Machine Learning Essentials* (48 pages). It reads the text, tables, figures and formulas, does calculations in Python, shows where each answer comes from, and says "I don't know" when the book has no answer.

**Test result:** 42 of 42 on the main questions and 20 of 21 on a holdout set. Details and mistakes are in [TEST_REPORT.md](TEST_REPORT.md).

## How to run it

You need Python 3.10 or newer and one LLM key. Gemini and Groq have free plans.

```bash
python -m venv .venv
.venv\Scripts\activate            # Linux or Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env            # Linux or Mac: cp .env.example .env
# open .env and paste your key after LLM_API_KEY=
uvicorn app.main:app --port 8000
```

`.env.example` is set up for Gemini. For Groq, OpenAI or Ollama, change `LLM_PROVIDER` and `LLM_MODEL`. I tested only Gemini.

The first start downloads a small embedding model (about 70 MB) and builds the search index. Later starts reuse it.

- Web page: http://localhost:8000
- API documentation: http://localhost:8000/docs

```bash
curl -X POST http://localhost:8000/ask -H "Content-Type: application/json" \
     -d '{"question": "Which algorithms are slow to scale to big data?"}'
```

With Docker: `docker build -t pdfbot .` and then `docker run --env-file .env -p 8000:8000 pdfbot`.

| Command | What it does |
|---|---|
| `pytest` | 29 fast tests, no LLM key needed |
| `python -m app.search "your question"` | shows which chunks a question finds |
| `python eval/run_eval.py` | asks all test questions and checks the answers |
| `python eval/run_eval.py --search-only` | checks only the search, no LLM key needed |
| `python scripts/measure_figures.py` | reads exact values from the plotted curves |

## What I used

| Part | Tool |
|---|---|
| PDF reading | PyMuPDF and my own rules for this book's layout |
| Figure descriptions | Claude Opus 5.5, saved in `data/figures.json` |
| Embeddings | `BAAI/bge-small-en-v1.5`, runs locally on the CPU |
| Vector store | FAISS, joined with a BM25 word search |
| LLM | Gemini `gemini-3.5-flash-lite`, free plan, with two backup models |

## Main choices

**Tables.** The book's tables have no vertical lines. I find the columns from the empty space between them, and the rows from the order in which the PDF writes its cells. Each table is stored twice in one chunk: as a grid, and as one line per row where every value keeps its column name (`Algorithm = k-nearest neighbours; ... Scales to big data = slow`). The LLM cannot mix up columns in that form.

**Figures.** The figures are vector drawings, so there is no image to extract. Each page was rendered and Claude wrote a description of each figure. Values on curves were not estimated by eye: `scripts/measure_figures.py` reads the points of the curve from the PDF and converts them with the axis ticks. That is how the description knows that the early stop is at epoch 76. The decision tree is written as four full rules, because its plain text is only a list of loose words. The descriptions are committed, so no vision model is needed to run the tool.

**Formulas.** Normal text extraction loses the fraction bar. I find the bar in the drawing and rebuild the formula, for example `sigmoid(z) = 1 / (1 + e^(−z))`.

**Chunks.** A table, figure, formula or worked example is always one whole chunk. Other paragraphs of the same section and page are packed together up to 180 words. A chunk never crosses a page, so the page in the answer is exact. I tried limits from 1 to 400 words, and the right page was found for 35 of 35 test questions every time. The limit matters little here because the book already consists of short paragraphs. I kept 180 because it keeps related definitions together and stays below the 512 token limit of the embedding model.

**Search.** Embeddings find the same meaning in other words. BM25 finds exact terms and numbers. The two rankings are merged with reciprocal rank fusion, and the best 8 chunks go to the LLM.

**Maths.** The LLM only writes the expression. `app/calculator.py` calculates it with a small parser that allows nothing but arithmetic. A second LLM call writes the answer with the exact result, and the working is added below it.

**"I don't know".** The prompt allows only the excerpts, but a prompt is not a guarantee. So Python checks two things:
1. Every source needs a quote, and the quote must really be in that excerpt.
2. Every number in the answer must come from the excerpts, the question or the calculator.

If a check fails, the LLM gets one chance to correct the answer. If it fails again, the tool says "I don't know".

## Errors

| Case | Reply |
|---|---|
| Empty, missing or very long question | 422 |
| LLM not reachable or limit reached, after retries | 502 |
| No key or model set, or the PDF cannot be read | 503 |

The reply is always `{"detail": "what went wrong"}`.

## What does not work well yet

- The extraction rules fit this book's layout. Another PDF would need new rules and new figure descriptions.
- The figure descriptions are fixed text. A question about a detail that is not in the description gets "I don't know", even if a person could see the answer.
- The number check is not complete. It accepts whole numbers up to 10 without proof, and it accepts a value that is 100 or 1000 times a known one, because of percentages and thousands of dollars.
- The quote check proves that the source exists. It does not prove that the conclusion drawn from it is right.
- Free Gemini models are often overloaded. The tool then tries the next model in `LLM_MODEL`, so some answers take 10 to 30 seconds.
- The LLM does not reply the same way every time. One or two of 63 questions can change between runs.
- Questions about what the book does *not* contain ("which chapter covers X in depth?") may get "I don't know".
- Each question is answered alone. There is no chat history.
- A calculation needs two LLM calls, so it is slower.

## Extras

A web page that shows the table or figure next to the answer, a Dockerfile, and speed and token tracking (in the log and in the `X-Seconds` and `X-Tokens` headers).
