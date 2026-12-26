"""Everyday questions for every legal passage, written once by the AI (doc2query).   uv run python -m pipeline.questions

People ask "can a listed company sue me?", the law says "no claims in connection with any contract". The search compares
a question with these as well. They are never shown and never given to the AI as a source.
Only new passages are sent. Costs about $0.10 for the whole library.
"""

import asyncio
import json
import sys

from server import ai
from server.load import QUESTIONS, library, mark

PROMPT = """For each numbered passage from an EU sanctions regulation, guidance or court ruling, write three different questions that the passage answers.
Write them the way somebody without legal training would ask: a bank clerk, a shop owner, an employee of the company. Use everyday words instead of the legal terms in the passage, and no article numbers.
At most 16 words each. If a passage is only procedure, ask what a curious person would ask about it.
Reply with JSON only: {"1": ["...", "...", "..."], "2": [...]}"""


async def main():
    kept = json.loads(QUESTIONS.read_text()) if QUESTIONS.exists() else {}
    todo = {mark(doc["id"], place, text): f"{doc['title']}, {place}\n{text}" for doc, parts in library() for place, text in parts}
    new, cost, gate = [m for m in todo if m not in kept], 0.0, asyncio.Semaphore(8)
    print(f"{len(todo)} passages, {len(new)} new", flush=True)

    async def batch(marks):
        nonlocal cost
        async with gate:
            message, price = await ai.chat([{"role": "system", "content": PROMPT}, {"role": "user", "content": "\n\n".join(f"{n}. {todo[m]}" for n, m in enumerate(marks, 1))}], [])
        cost += price
        text = message["content"]
        found = json.loads(text[text.index("{"):text.rindex("}") + 1])
        kept.update({m: [str(q) for q in found[str(n)]][:3] for n, m in enumerate(marks, 1) if found.get(str(n))})

    done = await asyncio.gather(*(batch(new[i:i + 10]) for i in range(0, len(new), 10)), return_exceptions=True)
    failed = [e for e in done if e]
    QUESTIONS.write_text(json.dumps({m: kept[m] for m in todo if m in kept}, ensure_ascii=False, indent=0))
    print(f"{sum(m in kept for m in todo)} done, ${cost:.3f}" + (f", {len(failed)} batches failed ({type(failed[0]).__name__}), run again" if failed else ""))
    return bool(failed)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
