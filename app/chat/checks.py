"""Checks that the LLM cannot talk its way around: quotes and numbers must be real."""
import logging
import re

log = logging.getLogger("pdfbot")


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
        # The quote may be right even when the excerpt number is wrong.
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
