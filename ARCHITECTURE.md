# Architecture

## From PDF to chunks (once, at the first start)

```
Machine_Learning_Essentials.pdf
        |
        v
app/pdf/extract.py    fonts, colours and lines tell what each piece is
        |             text | definition | worked example | formula | table | figure
        |             each with its section, page, label and caption
        v
app/pdf/chunker.py    tables, figures, formulas and worked examples stay whole
        |             other paragraphs are packed up to 180 words
        |  <--------- data/figures.json   saved description of each figure
        v
app/chat/search.py    embeddings -> FAISS        words -> BM25
                      155 chunks, saved in index/
```

The index is rebuilt automatically when the PDF, the figure descriptions or the extraction code change.

## From question to answer

```
POST /ask {"question": ...}
        |
        v
app/main.py           checks the input
        |
        v
app/chat/search.py    FAISS ranking + BM25 ranking -> merged -> best 8 chunks
        |
        v
app/chat/answer.py    LLM call 1 returns JSON:
        |               in_book, evidence (quotes), calculations, answer
        |
        +-- in_book is false ------------------------> "I don't know", sources: []
        |
        +-- Python checks the quotes
        |
        +-- calculations? -> app/chat/calculator.py -> LLM call 2 writes the final answer
        |
        +-- Python checks the numbers
        |     a check failed: one retry, then -------> "I don't know", sources: []
        v
{"answer": ..., "sources": [{"section", "page", "type", "label"}]}
```

The sources are the chunks whose quotes passed the check, not all chunks that were found.

## Files

```
app/
  main.py              API and web page
  config.py            settings from .env
  pdf/                 from PDF to chunks
    extract.py         finds headings, paragraphs, boxes, tables and figures
    text.py            joins lines, repairs hyphens
    formulas.py        rebuilds fractions
    tables.py          finds rows and columns
    chunker.py         groups everything into chunks
  chat/                from question to answer
    search.py          index and hybrid search
    llm.py             LLM client with retries and backup models
    calculator.py      safe arithmetic
    checks.py          are the quotes and numbers real?
    answer.py          the prompt and the whole process
  static/index.html    web page
data/figures.json      saved figure descriptions
eval/                  test questions, the script that checks them, saved answers
scripts/               reads exact values from the plotted curves
tests/                 automated tests, no LLM key needed
```

## Example: "House-price model: 70 m², 5 years old. Price?"

1. Search finds the worked example on page 16 (rank 2, after the housing table on page 6).
2. The LLM quotes "an intercept of 40, a weight of 2.1 on area" and writes `40 + 2.1*70 - 1.5*5`.
3. Python finds the quote on page 16 and calculates 179.5.
4. The LLM writes the answer, $179,500. Python adds the working and the source.
