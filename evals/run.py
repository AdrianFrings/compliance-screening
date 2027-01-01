"""All tests behind the "Test results" page.   uv run python -m evals.run [names] [rules] [cases] [questions] [--save]

Without a name every part runs. Costs about $0.15. Answers are kept in data/answers.jsonl, so that an interrupted
run continues where it stopped and a person can read every answer. Delete the file for a fresh run.
"""

import asyncio
import json
import re
import statistics
import sys
import time
from datetime import date

from evals import budget, sets, simple
from server import assistant, config, screen, search

KEPT = config.DATA / "answers.jsonl"
RESULTS = config.ROOT / "evals/results.json"
NAME = "GPT-6 Luna"
ABOUT = {
    "names": ("Entity matching", "26 queries with typos, Cyrillic and missing parts, hit in the top 3. Baseline: ILIKE on the raw text. Now: pg_trgm on a phonetic key, reranked by string similarity."),
    "rules": ("Rule retrieval", "24 everyday questions with reference passages. Baseline: top 5 by cosine distance. Now: two hybrid searches and reranking, top 4. Range over five runs, because the planning call words the legal query differently each time."),
    "cases": ("Case verdicts", "The 13 practice cases, written by GPT-6.1 Terra. Baseline: the 50% calculation alone. Now: with legal texts and documents. These cases were used during development."),
    "questions": ("Regression questions", "41 questions with regex checks, including prompt injection and evasion attempts. Baseline: top 5 passages and one call, no tools and no check. Now: the full pipeline."),
}
CASE = {c["n"]: c for c in screen.CASES}


async def names():
    ours, theirs, misses = 0, 0, []
    for query, wanted in sets.NAMES:
        found = await search.companies(query, 3)
        good = wanted in [r["id"] for r in found]
        ours += good
        theirs += wanted in await simple.names(query)
        if not good:
            label = (await search.rows("SELECT label FROM entity WHERE id = %s", (wanted,)))[0]["label"]
            misses.append({"question": query, "expected": label, "got": ", ".join(r["label"] for r in found) or "nothing"})
    return ours, theirs, len(sets.NAMES), misses


async def rules():
    def right(rows, wanted):
        return any(r["document"] == d and re.match(p, r["place"]) for r in rows for d, p in wanted)

    async def one(query, wanted):
        plan, _, _ = await assistant.read(None, query, [])
        (final, _), basic = await search.rules(query, plan["rule_query"] or query), await search.passages(query, 5, basic=True)
        return query, wanted, final, right(final, wanted), right(basic, wanted)

    gate = asyncio.Semaphore(4)

    async def gated(x):
        async with gate:
            return await one(*x)

    async def once():
        return await asyncio.gather(*map(gated, sets.RULES))

    repeats = [await once() for _ in range(5)]
    scores = sorted(sum(d[3] for d in done) for done in repeats)
    done = min(repeats, key=lambda d: sum(x[3] for x in d))  # list the misses of the worst run
    misses = [{"question": q, "expected": " or ".join(f"{d}, {p}" for d, p in w), "got": ", ".join(f"{r['document']} {r['place']}" for r in f)} for q, w, f, ok, _ in done if not ok]
    return str(scores[0]) if scores[0] == scores[-1] else f"{scores[0]} to {scores[-1]}", sum(d[4] for d in done), len(done), misses


def judge(task, reply):
    """What is wrong with an answer, by fixed patterns. A person has read all answers as well."""
    _, _, outcomes, must, never = task
    text = re.sub(r"\[\d+\]", "", reply.get("text") or reply.get("headline") or "")
    wrong = [f"outcome {reply['outcome']}"] if reply["outcome"] not in outcomes else []
    wrong += [f"missing: {p}" for p in must if not re.search(p, text, re.I)]
    return wrong + [f"must not say: {p}" for p in never if re.search(p, text, re.I)]


async def full(s, question=None):
    async for kind, data in assistant.run(s, question):
        if kind == "reply":
            return {k: v for k, v in data.items() if k not in ("sources", "_seen")}


async def ask(jobs):
    """Answers by key, from the file or from the AI."""
    kept = {r["key"]: r["reply"] for r in map(json.loads, KEPT.read_text().splitlines())} if KEPT.exists() else {}
    gate = asyncio.Semaphore(6)

    async def one(key, make):
        async with gate:
            reply = await make()
        if reply["outcome"] != "error":  # a broken connection is not an answer
            kept[key] = reply
            with KEPT.open("a") as f:
                f.write(json.dumps({"key": key, "reply": reply}, ensure_ascii=False) + "\n")

    await asyncio.gather(*(one(k, m) for k, m in jobs.items() if k not in kept))
    if missing := [k for k in jobs if k not in kept]:
        sys.exit(f"{len(missing)} answers are missing because the AI didn't reply. Run again to fill them in.")
    return {k: kept[k] for k in jobs}


async def answers():
    screens = {0: None} | {n: await screen.screen(c["id"]) for n, c in CASE.items()}
    jobs = {f"case {n}": lambda s=s: full(s) for n, s in screens.items() if s}
    for task in sets.QUESTIONS:
        s, q = screens[task[0]], task[1]
        jobs[f"final {task[0]} {q}"] = lambda s=s, q=q: full(s, q)
        jobs[f"simple {task[0]} {q}"] = lambda s=s, q=q: simple.answer(s, q)
    got = await ask(jobs)
    cases = {n: got[f"case {n}"] for n in CASE}
    case_misses = [{"question": CASE[n]["name"], "expected": CASE[n]["answer"], "got": r.get("verdict", r["outcome"])} for n, r in cases.items() if r.get("verdict") != CASE[n]["answer"]]
    ours, theirs, misses = 0, 0, []
    for task in sets.QUESTIONS:
        r, b = got[f"final {task[0]} {task[1]}"], got[f"simple {task[0]} {task[1]}"]
        wrong, wrong_simple = judge(task, r), judge(task, b)
        ours += not wrong
        theirs += not wrong_simple
        print(f"\n{'ok   ' if not wrong else 'WRONG'} {task[1]}\n   final  ({r['outcome']}) {r['text']} {wrong or ''}\n   simple ({b['outcome']}) {b['text']} {wrong_simple or ''}")
        if wrong:
            misses.append({"question": task[1], "expected": "; ".join(wrong), "got": r["text"]})
    replies = [*cases.values(), *(got[f"final {t[0]} {t[1]}"] for t in sets.QUESTIONS)]
    return {"cases": (len(CASE) - len(case_misses), sum(simple.verdict(screens[n]) == c["answer"] for n, c in CASE.items()), len(CASE), case_misses),
            "questions": (ours, theirs, len(sets.QUESTIONS), misses)}, replies


async def main():
    parts = [a for a in sys.argv[1:] if not a.startswith("-")]
    budget.watch("regular tests")
    await search.pool.open(wait=True)
    began, out, replies = time.monotonic(), {}, []
    if not parts or "names" in parts:
        out["names"] = await names()
    if not parts or "rules" in parts:
        out["rules"] = await rules()
    if not parts or "answers" in parts:
        more, replies = await answers()
        out |= more
    await search.pool.close()
    for name, (ours, theirs, n, misses) in out.items():
        print(f"\n{name}: final {ours} of {n}, simple {theirs} of {n}")
        for m in misses:
            print("  ", m["question"], "| expected:", m["expected"], "| got:", m["got"])
    print(f"{time.monotonic() - began:.0f} s, ${sum(r['cost_usd'] for r in replies):.3f}")
    if replies:
        seconds = sorted(r["seconds"] for r in replies)
        if "--save" in sys.argv and not parts:
            RESULTS.write_text(json.dumps({
                "date": date.today().isoformat(), "model": NAME,
                "summary": [{"name": name, "what": what, "basic": f"{out[k][1]} of {out[k][2]}", "final": f"{out[k][0]} of {out[k][2]}"} for k, (name, what) in ABOUT.items()],
                "answers": {"median_s": round(statistics.median(seconds), 1), "p95_s": seconds[int(len(seconds) * 0.95)], "mean_usd": round(statistics.mean(r["cost_usd"] for r in replies), 4), "n": len(replies)},
            }, ensure_ascii=False, indent=1))
            print("saved")


if __name__ == "__main__":
    asyncio.run(main())
