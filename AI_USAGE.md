# How I used AI

> Draft. The facts about what the AI did are from the work session. The parts marked TODO must be written by me.

## Tools and what they did

- **Claude Code (Claude Opus 5.5)** planned the solution and wrote the code, the figure descriptions, the test questions and the first version of these documents, including the test report. It also ran the tests and read the answers.
- **Google Gemini** (`gemini-3.5-flash-lite`, with `gemini-flash-lite-latest` as backup) writes the answers when the chatbot runs.

## Who wrote what

Mostly written by AI: all files in `app/`, `tests/`, `eval/`, `scripts/` and `data/figures.json`.

Written, changed or checked by me: TODO. For example, what I compared with the PDF, what I changed, and which parts I rewrote.

## One AI idea I did not accept, and why

TODO

## One mistake the AI made, and how it was found

The first version of the formula extraction broke Bayes' theorem. PyMuPDF marks everything above the base line as "superscript". The top half of a fraction is above the base line too, so every word of it became an exponent: `(^(P)^(()^(evidence)...) / P(evidence)`. All the code ran without an error. It was found by printing all extracted formulas and tables and reading them before building the search. The AI found this one while it checked its own output. The fix was to treat text as a superscript only if it is also small. There is now a test for it.

The same check found that in Table A.1.1 the word "to" of "Scales to big data" had moved into the next column.
