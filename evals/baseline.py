"""Plain RAG on the 60 unseen questions, graded like the full system.   uv run python -m evals.baseline FIRST LAST

"names" instead of the numbers looks up the companies first and keeps them: that reads the whole name table, so do it on a
database nobody else is using. Writes one file per repeat to data/climb (unseen-simple, unseen-simple.2, ...), about $0.03 each. Then:
uv run python -m evals.climb compare unseen-simple unseen-new
"""

import asyncio
import json
import sys
import time

from evals import budget, climb, simple
from server import config, local, screen, search

NAMES = config.DATA / "unseen-simple-names.json"


async def names():
    await search.pool.open(wait=True)
    NAMES.write_text(json.dumps({t["q"]: await simple.companies(t["q"]) for t in climb.load("unseen") if not t.get("on")}, ensure_ascii=False))
    await search.pool.close()


async def main(first, last):
    budget.watch("unseen-simple")
    budget.RESERVE_USD = 0.003  # more than the dearest call here
    climb.RUNS.mkdir(exist_ok=True)
    await search.pool.open(wait=True)
    if config.EMBED_FOLDER:
        await local.embed(["query: ready"])
    gate, tasks = asyncio.Semaphore(6), climb.load("unseen")
    ids = json.loads(NAMES.read_text())

    async def one(name, task):
        async with gate:
            began = time.monotonic()
            company = task.get(True)  # YAML reads the key "on" as true
            s = await screen.screen(company) if company else None
            reply = await simple.reply(s, task["q"], task.get("before", []), ids.get(task["q"]))
            reply |= {"seconds": round(time.monotonic() - began, 1), "steps": []}
            right, why = await climb.grade(task, reply)
        with (climb.RUNS / f"{name}.jsonl").open("a") as f:
            f.write(json.dumps({"q": task["q"], "kind": task["kind"], "right": right, "why": why, "found": climb.found(task, reply), **reply}, ensure_ascii=False) + "\n")

    names = ["unseen-simple" + (f".{n}" if n > 1 else "") for n in range(first, last + 1)]
    done = await asyncio.gather(*(one(name, t) for name in names for t in tasks if t["q"] not in climb.read(name)), return_exceptions=True)
    await search.pool.close()
    print("failed:", [f"{type(e).__name__}: {e}"[:200] for e in done if e])
    for name in names:
        climb.summary(name)
    print(f"spent so far ${budget.spent():.3f}")


if __name__ == "__main__":
    asyncio.run(names() if sys.argv[1] == "names" else main(*map(int, sys.argv[1:3])))
