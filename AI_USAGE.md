# How I used AI

I used AI for most of this project. This note says what it did and what I did.

## Tools

- **Claude Code (Claude Opus 5.5)** planned the solution, wrote the code, described the figures, wrote the test questions and drafted all the documents. It also ran the tests and looked for the reasons behind wrong answers.
- **Google Gemini** (`gemini-3.5-flash-lite`, with `gemini-flash-lite-latest` as backup) is the LLM inside the chatbot. It writes the answers when the tool runs.

## Who did what

**Mostly written by AI:** everything in `app/`, `tests/`, `eval/`, `scripts/` and `data/figures.json`, and the text of the README, ARCHITECTURE, TEST_REPORT and this note. I did not write code by hand.

**Done by me:**

- I compared all 18 figure descriptions in `data/figures.json` with the figures in the PDF. I found no mistakes.
- I read the code in `app/`, so that I can explain how extraction, chunks, search and the checks work.
- I started the chatbot and asked it questions myself.
- I read the test questions and answers and compared some of them with the book.
- I chose Gemini, set up the key and the GitHub repository, and pushed the work.
- I gave the facts about my own part in this note.

## One AI idea I did not accept, and why

Claude offered to run a local model with Ollama, so that no API key would be needed. I chose Gemini instead. With a local model, everyone who tests this tool would first have to install Ollama and download a model of about 5 GB. With Gemini they only need a free key.

## One mistake the AI made, and how it was found

The first version of the extraction broke Bayes' theorem. The PDF library marks all raised text as "superscript". The top half of a fraction is raised too, so every word in it became an exponent: `(^(P)^(()^(evidence)...) / P(evidence)`.

The program gave no error. The mistake was found by printing every extracted formula and table and reading them before the search was built. Claude did this check and found it, not me. Now text counts as a superscript only if it is also small, and a test makes sure that the formula stays correct.
