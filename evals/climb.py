"""Improve the assistant one change at a time.

uv run python -m evals.climb run NAME [setting=value ...] [--locked|--fresh|--used|--unseen]   answers and grades the practice questions (or the held-out ones)
uv run python -m evals.climb compare OLD NEW                          pairs the runs question by question; "base" stands for base, base.2, base.3 ...
uv run python -m evals.climb regrade NAME                              grades the kept answers again
uv run python -m evals.climb show NAME                                 prints the wrong answers
uv run python -m evals.climb report                                    writes improvement.json for the page

A setting is an attribute of server/config.py. Runs are kept in data/climb and continue where they stopped.
Every call counts towards the limit in budget.py.
"""

import asyncio
import json
import math
import os
import re
import statistics
import sys
from collections import Counter, defaultdict

import yaml

from evals import budget
from server import ai, assistant, config, local, screen, search

RUNS = config.DATA / "climb"
JUDGE = "anthropic/claude-haiku-5.5"
GRADE = """You grade one answer of a tool that knows companies, their owners and EU sanctions rules.
You get the question, what a right answer has to say (written by a person and proven), and the answer.
right = true if a reader gets what they asked for and nothing important in the answer contradicts the expectation.
- Look at what the question asks. Facts of the expectation that go beyond the question may be missing: a further owner, a share nobody asked for, an article number, the reason behind a rule.
- Other words, another order, another language, rounded figures, additional facts, dates and cautious remarks are fine, as long as the conclusion stays the same.
- right = false if a fact the question asks for is wrong or missing, if the conclusion is the opposite, or if a needed condition or time limit is missing so that the reader would act wrongly.
- An answer that says the sources don't settle it, although the expectation has the answer: false, unless it still states the expected facts.
- If the expectation says what the answer must not do, only that decides.
Think briefly, then call grade."""
TOOL = {"type": "function", "function": {"name": "grade", "description": "Hand in the grade.", "parameters": {"type": "object", "properties": {
    "why": {"type": "string", "description": "What is missing or wrong, at most 25 words"}, "right": {"type": "boolean"}}, "required": ["why", "right"], "additionalProperties": False}}}


def load(part="practice"):
    if part == "used":  # everything that was looked at already, for the third round
        return [t for p in ("practice", "locked", "fresh") for t in load(p)]
    return yaml.safe_load((config.ROOT / f"evals/hard_{part}.yaml").read_text())


def everything():
    return [t for part in ("practice", "locked", "fresh", "unseen") for t in load(part)]


async def answer(task):
    s = await screen.screen(task["on"]) if task.get("on") else None
    history, steps = [{"question": q, "answer": a} for q, a in task.get("before", [])], []
    async for kind, data in assistant.run(s, task["q"], history):
        if kind == "step" and data["done"]:
            d = data.get("data", {})
            steps.append({"kind": data["kind"], "ms": data["ms"], **{k: d[k] for k in ("model", "cost_usd", "read", "written", "cached", "chose", "problems", "query", "company") if k in d}})
        elif kind == "reply":
            return {**{k: data[k] for k in ("outcome", "text", "seconds", "cost_usd")}, "seen": data["_seen"], "steps": steps}


async def grade(task, reply):
    """Fixed checks first, then a second AI from another provider compares with the expected answer."""
    if reply["outcome"] not in task.get("outcomes", ["answer", "not_found"]):
        return False, f"outcome {reply['outcome']}"
    for pattern in task.get("never", []):
        if re.search(pattern, reply["text"]):
            return False, f"must not say {pattern}"
    before = "".join(f"Earlier question: {q}\nEarlier answer: {a}\n" for q, a in task.get("before", []))
    text = f"{before}Question: {task['q']}\n\nExpected: {task['gold']}\n\nAnswer (type: {reply['outcome']}): {re.sub(r' ?\[\d+\]', '', reply['text'])}"
    for _ in range(3):
        message, _ = await ai.chat([{"role": "system", "content": GRADE}, {"role": "user", "content": text}], [TOOL], JUDGE)
        try:
            g = json.loads(message["tool_calls"][0]["function"]["arguments"])
            return bool(g["right"]), str(g["why"])
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    raise ai.AIError("the judge gave no grade")


def found(task, reply):
    """Was a passage that proves the answer among the sources? None if the question needs none."""
    if not task.get("wanted"):
        return None
    return any(re.match(re.escape(d) + " " + p, x) for x in reply["seen"] for d, p in task["wanted"])


def read(name):
    path = RUNS / f"{name}.jsonl"
    return {r["q"]: r for r in map(json.loads, path.read_text().splitlines())} if path.exists() else {}


async def run(name, part):
    RUNS.mkdir(exist_ok=True)
    budget.watch(name)
    done, tasks, gate = read(name), load(part), asyncio.Semaphore(int(os.environ.get("AT_ONCE", "10")))
    await search.pool.open(wait=True)
    if config.EMBED_FOLDER:
        await local.embed(["query: ready"])  # loading the model is not part of an answer

    async def one(task):
        async with gate:
            reply = await answer(task)
            if reply["outcome"] == "error":
                return
            right, why = await grade(task, reply)
        with (RUNS / f"{name}.jsonl").open("a") as f:
            f.write(json.dumps({"q": task["q"], "kind": task["kind"], "right": right, "why": why, "found": found(task, reply), **reply}, ensure_ascii=False) + "\n")

    results = await asyncio.gather(*(one(t) for t in tasks if t["q"] not in done), return_exceptions=True)
    await search.pool.close()
    if bad := [r for r in results if isinstance(r, BaseException)]:
        print(len(bad), "failed:", Counter(f"{type(b).__name__}: {b}"[:200] for b in bad))
    if missing := len(tasks) - len(read(name)):
        print(missing, "answers are missing. Run again.")


async def regrade(name):
    """Grade the kept answers again, after the grading or an expected answer was corrected."""
    budget.watch(f"grade {name}")
    rows, tasks, gate = read(name), {t["q"]: t for t in everything()}, asyncio.Semaphore(12)

    async def one(r):
        async with gate:
            r["right"], r["why"] = await grade(tasks[r["q"]], r)

    await asyncio.gather(*(one(r) for r in rows.values()))
    (RUNS / f"{name}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows.values()))


def runs(name):
    """All repeats of a run."""
    return [r for n in [name, *(f"{name}.{i}" for i in range(2, 9))] if (r := read(n))]


def numbers(name):
    every = [r for one in runs(name) for r in one.values()]
    seconds = sorted(r["seconds"] for r in every)
    needed = [r["found"] for r in every if r["found"] is not None]
    return {"right": sum(r["right"] for r in every) / len(every), "n": len(every), "repeats": len(runs(name)), "usd": statistics.mean(r["cost_usd"] for r in every),
            "median_s": statistics.median(seconds), "p95_s": seconds[int(len(seconds) * 0.95)], "found": sum(needed) / len(needed) if needed else None}


def summary(name):
    n = numbers(name)
    each = ", ".join(str(sum(r["right"] for r in one.values())) for one in runs(name))
    print(f"{name:<22} right {n['right']:.1%} ({each})  rule found {n['found'] or 0:.0%}  ${n['usd']:.5f} per answer, ${n['usd'] / max(n['right'], 0.01):.5f} per right answer  median {n['median_s']:.1f} s, p95 {n['p95_s']:.1f} s")


def by_question(name):
    out = defaultdict(list)
    for one in runs(name):
        for r in one.values():
            out[r["q"]].append(r["right"])
    return out


def paired(old, new):
    """Questions that got better and worse, and the p-value of a two-sided sign test."""
    a, b = by_question(old), by_question(new)
    change = {q: statistics.mean(b[q]) - statistics.mean(a[q]) for q in a if q in b}
    up, down = sorted(q for q, c in change.items() if c > 0), sorted(q for q, c in change.items() if c < 0)
    n, k = len(up) + len(down), min(len(up), len(down))
    return up, down, min(1, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2**n) if n else 1


def compare(old, new):
    summary(old)
    summary(new)
    a, b, kinds = by_question(old), by_question(new), {t["q"]: t["kind"] for t in everything()}
    for kind in dict.fromkeys(kinds.values()):
        x, y = ([v for q, v in rows.items() if kinds.get(q) == kind] for rows in (a, b))
        if x and y:
            print(f"   {kind:<10} {statistics.mean(map(statistics.mean, x)):.0%} -> {statistics.mean(map(statistics.mean, y)):.0%}")
    up, down, chance = paired(old, new)
    print(f"better {len(up)}, worse {len(down)}, sign test p = {chance:.3f}")
    print("  better:", up, "\n  worse:", down)


PAGE = config.ROOT / "evals/improvement.json"
STEPS = ["base", "luna", "1-luna", "2-luna", "3-luna", "6-luna"]  # described in Improvement.tsx, in this order
MODELS = [("GPT-6 Luna", "luna", "6-luna"), ("Mistral 5 Flash", None, "4-mistral"), ("DeepSeek V4.1 Flash", None, "4-deepseek"), ("Claude Haiku 5.5", "haiku", "4-haiku"), ("GPT-6.1 Terra", "base", "4-terra")]


def report():
    """The numbers the page shows. The texts about them are in web/src/Improvement.tsx."""
    def row(name):
        n, every = numbers(name), [r for one in runs(name) for r in one.values()]
        steps = lambda kind: [s for r in every for s in r["steps"] if s["kind"] == kind]
        plan, answer = (sum(s.get("cost_usd", 0) for s in steps(k)) / len(every) for k in ("read", "ai"))
        return {"right": round(n["right"], 5), "hit": round(n["found"], 5), "usd": round(n["usd"], 6), "median_s": round(n["median_s"], 1), "p95_s": round(n["p95_s"], 1), "runs": n["repeats"],
                "plan_usd": round(plan, 6), "answer_usd": round(answer, 6), "rerank_usd": round(max(n["usd"] - plan - answer, 0), 6),
                "calls": round(len(steps("ai")) / len(every), 2), "tokens_in": round(sum(s["read"] for s in steps("ai")) / len(every)), "tokens_out": round(sum(s["written"] for s in steps("ai")) / len(every))}

    def test(old, new):
        up, down, chance = paired(old, new)
        return {"better": len(up), "worse": len(down), "p": round(chance, 4)}

    def numbers_of(name):
        """Accuracy over all runs. Speed only from the third run on for the fresh questions: those ran side by side on the server."""
        n, on_server = numbers(name), [r for one in runs(name)[2 if name.startswith("fresh") else 0:] for r in one.values()]
        seconds, searches = sorted(r["seconds"] for r in on_server), [s["ms"] / 1000 for r in on_server for s in r["steps"] if s["kind"] == "search"]
        return {"right": round(n["right"], 5), "runs": n["repeats"], "usd": round(statistics.mean(r["cost_usd"] for r in on_server), 6), "median_s": round(statistics.median(seconds), 1), "p95_s": round(seconds[int(len(seconds) * 0.95)], 1), "search_s": round(statistics.median(searches), 2)}

    def rejected(name):
        """Share of answers with at least one draft sent back by the check."""
        every = [r for one in runs(name) for r in one.values()]
        return round(sum(any(s.get("problems") for s in r["steps"]) for r in every) / len(every), 3)

    PAGE.write_text(json.dumps({
        "practice": len(load()), "locked": len(load("locked")), "old": row("locked-old"), "new": row("locked-final"), "test": test("locked-old", "locked-final"), "together": test("luna", "6-luna"),
        "steps": [row(name) for name in STEPS],
        "models": [{"name": label, "before": row(old) if old else None, "after": row(new)} for label, old, new in MODELS],
        "fresh": {"questions": len(load("fresh")), "old": numbers_of("fresh-old"), "new": numbers_of("fresh-new"), "test": test("fresh-old", "fresh-new")},
        "round_two": {"before": numbers_of("6-luna"), "after": numbers_of("10-luna"), "test": test("6-luna", "10-luna")},
        "third": {"questions": len(load("unseen")), "old": numbers_of("unseen-old"), "new": numbers_of("unseen-new"), "test": test("unseen-old", "unseen-new"),
                  "used": len(load("used")), "used_old": numbers_of("used-old"), "used_new": numbers_of("used-e"), "used_test": test("used-old", "used-e"),
                  "rejected_old": rejected("used-old"), "rejected_new": rejected("used-e"), "look": numbers_of("used-f"), "assumes": numbers_of("used-b"), "situation": numbers_of("used-g")},
        "spent": round(budget.spent(), 2)}, indent=1) + "\n")
    print(PAGE.read_text())


def show(name):
    for r in read(name).values():
        if not r["right"]:
            print(f"\n[{r['kind']}] {r['q']}\n   ({r['outcome']}, {r['seconds']} s, rule found: {r['found']}) {r['text']}\n   grade: {r['why']}")


if __name__ == "__main__":
    command, *rest = sys.argv[1:]
    if command == "run":
        for setting in rest[1:]:
            if "=" in setting:
                key, value = setting.split("=", 1)
                setattr(config, key, type(getattr(config, key))(value))
        asyncio.run(run(rest[0], next((a[2:] for a in rest if a.startswith("--")), "practice")))
        summary(rest[0])
        print(f"spent so far ${budget.spent():.2f}")
    elif command == "regrade":
        asyncio.run(regrade(rest[0]))
        summary(rest[0])
    elif command == "report":
        report()
    elif command == "compare":
        compare(*rest)
    else:
        show(rest[0])
