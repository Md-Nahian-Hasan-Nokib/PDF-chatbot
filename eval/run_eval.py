"""Ask every test question through the real API code and check the answers.

    python eval/run_eval.py                        all questions in eval/questions.json
    python eval/run_eval.py eval/holdout.json      another file
    python eval/run_eval.py --search-only          only check the search, needs no LLM

An answer passes when it contains the expected key facts (regular expressions in
"must"), none of the "must_not" ones, and cites the expected page or table/figure.
An "unknown" question passes when the sources list is empty. Key facts are a rough
check, so the full answers are written to eval/results/ and were read by hand too.
"""
import argparse
import json
import re
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8")

from fastapi.testclient import TestClient  # noqa: E402

from app import config, main  # noqa: E402


def check(question, reply):
    """Return a list of problems. An empty list means correct."""
    answer, sources = reply["answer"], reply["sources"]
    if question.get("unknown"):
        return ["answered a question that is not in the book"] if sources else []
    if not sources:
        return ["said I don't know"]
    problems = [f"missing: {p}" for p in question["must"] if not re.search(p, answer, re.I)]
    problems += [f"wrong statement: {p}" for p in question.get("must_not", []) if re.search(p, answer, re.I)]
    if question.get("label"):
        if question["label"] not in [s["label"] for s in sources]:
            problems.append(f"did not cite {question['label']}")
    elif question.get("page") and question["page"] not in [s["page"] for s in sources]:
        problems.append(f"did not cite page {question['page']}")
    return problems


def search_only(questions):
    index = main.state["index"]
    found, wanted = 0, 0
    for q in questions:
        if not q.get("page"):
            continue
        wanted += 1
        hits = index.search(q["question"])
        rank = next((i for i, c in enumerate(hits, 1) if (c.label == q["label"] if q.get("label") else c.page == q["page"])), None)
        found += rank is not None
        print(f"{q['id']:4} {'rank ' + str(rank) if rank else 'MISSED'}  {q['question'][:80]}")
    print(f"\nThe right source was in the top {config.TOP_K} for {found} of {wanted} questions")


def run(client, questions, name):
    rows, score = [], defaultdict(lambda: [0, 0])
    for q in questions:
        started = time.perf_counter()
        reply = client.post("/ask", json={"question": q["question"]})
        seconds = time.perf_counter() - started
        data = reply.json()
        problems = check(q, data) if reply.status_code == 200 else [f"HTTP {reply.status_code}: {data['detail']}"]
        score[q["type"]][0] += not problems
        score[q["type"]][1] += 1
        rows.append({**q, "reply": data, "problems": problems, "seconds": round(seconds, 1), "tokens": reply.headers.get("X-Tokens"), "model": reply.headers.get("X-Model")})
        print(f"{'ok  ' if not problems else 'FAIL'} {q['id']:4} {seconds:5.1f}s  {q['question'][:70]}  {'; '.join(problems)}")
    print()
    for kind, (right, total) in score.items():
        print(f"{kind:14} {right}/{total}")
    print(f"{'total':14} {sum(r for r, _ in score.values())}/{len(rows)}")
    out = config.ROOT / "eval" / "results" / f"{name}_{re.sub(r'[^a-z0-9.]+', '-', config.LLM_MODELS[0].lower())}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Full answers: {out.relative_to(config.ROOT)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ask the test questions and check the answers.")
    parser.add_argument("files", nargs="*", type=Path, default=[Path(__file__).parent / "questions.json"])
    parser.add_argument("--search-only", action="store_true", help="only check the search, needs no LLM")
    options = parser.parse_args()
    with TestClient(main.app) as client:
        for file in options.files:
            questions = json.loads(file.read_text(encoding="utf-8"))
            if options.search_only:
                search_only(questions)
            else:
                run(client, questions, file.stem)
