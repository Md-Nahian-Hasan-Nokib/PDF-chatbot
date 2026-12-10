"""Steps 4 and 5: from a question to a checked answer.

    question -> search -> LLM drafts an answer with quotes -> Python checks the quotes
             -> Python does the arithmetic -> LLM writes the final answer -> sources

The LLM is never trusted on two points. Every source it uses must come with a
quote that really is in that excerpt, and every number in the answer must come
from the excerpts, from the question or from our calculator.
"""
import json
import logging
import re

from app.calculator import CalculationError, pretty, run_steps
from app.llm import Usage, ask_json

log = logging.getLogger("pdfbot")

NOT_IN_BOOK = "I don't know. The book does not contain the answer to this question."

RULES = """You answer questions about one textbook, "Machine Learning Essentials". You see numbered excerpts of the book and a question.

Rules:
1. Use ONLY the excerpts. Never use your own knowledge, not even for well-known facts. If the excerpts do not state the answer, or do not give the rule, table, figure or formula needed to work it out, set "in_book" to false. A book that only mentions a topic does not answer every question about it.
2. A question that gives new values for a rule, formula, table, figure, model or worked example of the book IS answerable: apply it to the new values, even though the book does not print that result. Follow decision trees branch by branch.
3. If the question assumes something that the book contradicts, set "in_book" to true, start with "No" and say what the book really says: name the method for which the claim IS true, if there is one, and give the values that show it.
4. If only one part of the question is in the book, answer that part and say clearly that the book does not cover the rest.
5. NEVER do arithmetic yourself. Put every calculation in "calculations" as plain Python expressions with + - * / ** ( ) exp sqrt log log2. A later step can use the name of an earlier step. Percentages: multiply by 100 in a step. Use the exact rule rather than a rounded number when the excerpts give both. If the book already states the result for exactly this case, no calculation is needed.
6. Some excerpts are exercises for the reader. If the question is one of them, solve it with the rules and numbers of the other excerpts. Never refuse because it is an exercise, and never quote an exercise as evidence.
7. In "evidence", give every excerpt that the answer depends on, with a short quote (4 to 25 words) copied exactly, character by character. For a table quote one line of "Row by row"; for a figure quote the caption or the description. Leave out excerpts you did not need.
8. Write a direct, complete answer in plain English: first the answer, then the reason in one to three sentences. List all items if the question asks for several, and give the values from the book that support the answer. Do not add reasons that the book does not give. Plain text only: no LaTeX, no Markdown. Do not mention excerpt numbers.

Reply with one JSON object:
{"in_book": true or false,
 "evidence": [{"excerpt": 3, "quote": "exact words from excerpt 3"}],
 "calculations": [{"name": "price", "expression": "40 + 2.1*70 - 1.5*5"}],
 "answer": "the answer; if there are calculations, explain the method only, the results are filled in later"}"""

FINISH = """Python has done your calculations. These results are exact:
{results}

Now write the final answer. Use these results and do not calculate anything else. Say which formula or model of the book you used, show the numbers put into it, and give the result with its unit (the house-price model is in thousands of dollars). Round sensibly. Plain text only: no LaTeX, no Markdown. Reply with one JSON object: {{"answer": "..."}}"""


def answer_question(question, index):
    """Return (answer, chunks used as sources, usage)."""
    usage = Usage()
    chunks = index.search(question)
    messages = [
        {"role": "system", "content": RULES},
        {"role": "user", "content": f"{format_excerpts(chunks)}\n\nQuestion: {question}"},
    ]

    for attempt in range(2):
        draft = ask_json(messages, usage)
        # The model sometimes misspells the field ("in_bool"). A missing field is not a "no":
        # the checks below still decide whether the answer can be trusted.
        if "in_book" in draft and not is_true(draft["in_book"]):
            return NOT_IN_BOOK, [], usage

        used, problems = check_evidence(draft.get("evidence"), chunks, allow_exercises=attempt > 0)
        results = []
        try:
            results = run_steps(draft.get("calculations") or [])
        except (CalculationError, AttributeError, TypeError) as error:
            problems.append(f"{error}. Use only plain arithmetic.")

        text = str(draft.get("answer") or "").strip()
        if not problems and results:
            shown = "\n".join(f"{r['name']} = {r['expression']} = {pretty(r['value'])}" for r in results)
            request = [*messages, reply_message(draft), {"role": "user", "content": FINISH.format(results=shown)}]
            text = str(ask_json(request, usage).get("answer") or "").strip()
        if not text:
            problems.append("The answer is empty.")

        unknown = unsupported_numbers(text, [question, *(c.text for c in chunks)], results)
        if unknown:
            problems.append(
                f"These numbers are not in the excerpts: {', '.join(unknown)}. If you worked them out, put the arithmetic "
                'in "calculations". If not, remove them.'
            )
        if not problems:
            break
        log.info("Draft %d rejected: %s", attempt + 1, " | ".join(problems))
        messages += [reply_message(draft), {"role": "user", "content": "Correct your JSON reply. " + " ".join(problems)}]
    else:
        # Two tries and the answer still cannot be traced to the book: better no answer than an invented one.
        return NOT_IN_BOOK, [], usage

    if results:
        text += "\n\nWorking (calculated in Python):\n" + show_working(results)
    return text, used, usage


def show_working(results):
    """One line per step. A plain value such as "flagged = 300" is shown only if a later step uses it."""
    lines = []
    for step in results:
        if re.fullmatch(r"\s*-?[\d.]+\s*", step["expression"]):
            if any(re.search(rf"\b{step['name']}\b", other["expression"], re.I) for other in results if other is not step):
                lines.append(f"{step['name']} = {pretty(step['value'])}")
        else:
            lines.append(f"{step['name']} = {step['expression']} = {pretty(step['value'])}")
    return "\n".join(lines)


def format_excerpts(chunks):
    parts = []
    for number, chunk in enumerate(chunks, start=1):
        where = f"section {chunk.section}, PDF page {chunk.page}" + (f", {chunk.label}" if chunk.label else "")
        parts.append(f"[Excerpt {number}: {chunk.type}, {where}]\n{chunk.text}")
    return "Excerpts from the book:\n\n" + "\n\n".join(parts)


def reply_message(draft):
    return {"role": "assistant", "content": json.dumps(draft, ensure_ascii=False)}


def is_true(value):
    return value is True or str(value).lower() == "true"


# --------------------------------------------------------------------------
# checks done in Python
# --------------------------------------------------------------------------
def words(text):
    return re.findall(r"[a-z]+|\d+(?:\.\d+)?", text.lower().replace(",", "").replace("ï", "i"))


def quote_is_in(quote, text):
    """True if at least 85% of the quote appears in the text as runs of three words.

    An exact match would fail on harmless changes such as a different dash.
    """
    quoted, source = words(quote), words(text)
    if len(quoted) < 3:
        return False
    runs = {tuple(source[i : i + 3]) for i in range(len(source) - 2)}
    wanted = [tuple(quoted[i : i + 3]) for i in range(len(quoted) - 2)]
    return sum(run in runs for run in wanted) >= 0.85 * len(wanted)


def check_evidence(evidence, chunks, allow_exercises=False):
    """Keep the excerpts whose quote is real. Returns (chunks, list of problems)."""
    used = []
    for item in evidence if isinstance(evidence, list) else []:
        if not isinstance(item, dict):
            continue
        quote = str(item.get("quote", ""))
        number = int(item["excerpt"]) if str(item.get("excerpt", "")).isdigit() else 0
        named = [chunks[number - 1]] if 1 <= number <= len(chunks) else []
        # A correct quote with a wrong excerpt number is still correct, so look everywhere.
        for chunk in named + chunks:
            if quote_is_in(quote, chunk.text):
                if chunk not in used:
                    used.append(chunk)
                break
        else:
            log.info("Quote not found in the excerpts: %s", quote)
    # An exercise only asks, so it proves nothing. It is accepted alone on the second try,
    # because someone may ask what an exercise says.
    real = [c for c in used if not c.section.endswith("Exercises")]
    if used and not real and not allow_exercises:
        return [], ["You only quoted an exercise. Quote the excerpts that contain the rule or the numbers you used."]
    used = real or used
    if not used:
        return [], ["No quote in \"evidence\" was found in the excerpts. Copy the words exactly, or set in_book to false."]
    return used, []


def number_strings(text):
    """Numbers as written. Section, figure and table numbers such as 7.1.1 are skipped."""
    text = re.sub(r"\b[\dA]\.\d\.\d\b", " ", text)
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    return set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?", text))


def numbers_in(text):
    return {float(n) for n in number_strings(text)}


def unsupported_numbers(answer, sources, results):
    """Numbers in the answer that come neither from the sources nor from the calculator."""
    allowed = set().union(*(numbers_in(s) for s in sources))
    allowed |= {abs(r["value"]) for r in results} | set().union(*(numbers_in(r["expression"]) for r in results), set())
    # The same value may be written as 0.67 or 67%, or as 179.5 (thousand) or $179,500.
    allowed |= {n * 100 for n in allowed} | {n / 100 for n in allowed} | {n * 1000 for n in allowed}

    def known(written):
        number = float(written)
        if number <= 10 and number == int(number):  # "two branches", "step 3"
            return True
        # A correct rounding is fine: 31.6667 may be written as 31.67, 31.7 or 32, but not as 31.
        decimals = len(written.partition(".")[2])
        return any(abs(number - a) <= 0.5 * 10**-decimals + 1e-9 for a in allowed)

    return sorted((n for n in number_strings(answer) if not known(n)), key=float)
