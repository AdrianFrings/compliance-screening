"""Run the 13 prepared cases with the live AI.   uv run python -m evals.cases [case numbers] [--save]

--save stores the findings in cases/findings.json. The page shows them for the prepared cases, so visitors don't wait or pay.
"""

import asyncio
import json
import sys

from server import assistant, screen, search
from server.config import ROOT, SNAPSHOT, STRONG_MODEL


async def one(case, gate):
    async with gate:
        s = await screen.screen(case["id"])
        steps = []
        async for kind, data in assistant.run(s):
            if kind == "step" and data["done"]:
                steps.append(data)
            elif kind == "reply":
                return case, s, steps, data


async def main():
    wanted = [int(a) for a in sys.argv[1:] if a.isdigit()]
    await search.pool.open(wait=True)
    gate = asyncio.Semaphore(5)
    done = await asyncio.gather(*(one(c, gate) for c in screen.CASES if not wanted or c["n"] in wanted))
    await search.pool.close()
    right, saved = 0, {}
    for case, s, steps, r in done:
        ok = r.get("verdict") == case["answer"]
        right += ok
        print(f"\n{'ok   ' if ok else 'WRONG'} {case['n']}. {case['name']}: {r.get('verdict', r['outcome'])} ({s.result.status}), {r['seconds']} s, ${r['cost_usd']:.4f}")
        for line in [r.get("headline", r.get("text")), *(f"- {p}" for p in r.get("points", [])), r.get("next_step") and f"> {r['next_step']}"]:
            if line:
                print("  ", line)
        print("   sources:", "; ".join(f"[{x['n']}] {x['title']}, {x['place']}" for x in r["sources"]))
        for p in [p for x in steps if x["kind"] == "check" for p in x["data"]["problems"]]:
            print("   rejected:", p)
        if ok:
            saved[case["id"]] = {"reply": {k: v for k, v in r.items() if k != "_seen"}, "steps": steps}
    print(f"\n{right} of {len(done)} right, ${sum(r['cost_usd'] for *_, r in done):.3f}")
    if "--save" in sys.argv and right == len(screen.CASES):
        (ROOT / "cases/findings.json").write_text(json.dumps({"date": SNAPSHOT.isoformat(), "model": STRONG_MODEL, "findings": saved}, ensure_ascii=False, indent=1))
        print("saved")


if __name__ == "__main__":
    asyncio.run(main())
