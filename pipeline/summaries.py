"""Two plain sentences about each company from its Wikipedia introduction, without names of people.   uv run python -m pipeline.summaries

Written once by the AI. Code then checks every number and name against the introduction and drops a text that
names a person Wikidata links to the company. Only new introductions are sent.
"""

import asyncio
import gzip
import json
import re
import sys

from server import ai, verify
from server.config import DATA

FACTS, SUMMARIES = DATA / "facts.json.gz", DATA / "summaries.json.gz"
MODEL = "openai/gpt-6.1-terra"
PROMPT = """Each numbered text is the start of a Wikipedia article about a company or organisation. For each one write one to three short sentences in plain English:
what it does, for whom or where, and what it is known for. Use only facts from the text, with the year for every figure.
Never name or describe a person: no founders, owners, managers, politicians. Leave out praise, sanctions and accusations.
If the text isn't about an organisation, use an empty string.
Reply with JSON only: {"1": "...", "2": "..."}"""


PLACES = set("europe european asia asian africa african america american north south east west central united kingdom states".split())


def wrong(text, intro, people, title=""):
    """Numbers, names or people that shouldn't be in a shortened text."""
    words, there = set(re.findall(r"\w+", text.lower())), re.findall(r"\w+", intro.lower())
    # "Romania" is fine if the original says "Romanian"
    names = [n for n in verify.strange_names(text, intro) if n.lower() not in PLACES and not any(w.startswith(n[:4].lower()) for w in there)]
    # "Bosch" is fine in a text about Bosch, "Robert Bosch" isn't
    named = [p for p in people if len(p) > 3 and (p.lower() in text.lower() or (last := p.split()[-1].lower()) in words and last not in title.lower())]
    return sorted(verify.numbers(text) - verify.known(intro)) + names + named


async def main():
    facts = json.loads(gzip.open(FACTS, "rt").read())
    kept = json.loads(gzip.open(SUMMARIES, "rt").read()) if SUMMARIES.exists() else {}
    people = {":".join(i["page"]): i.get("people", []) for i in facts["items"].values() if "page" in i}
    new = [k for k, text in facts["intro"].items() if k not in kept and len(text) > 60 and k in people]
    gate, cost, dropped = asyncio.Semaphore(8), 0.0, 0
    print(f"{len(new):,} new", flush=True)

    async def batch(keys):
        nonlocal cost, dropped
        async with gate:
            message, price = await ai.chat([{"role": "system", "content": PROMPT}, {"role": "user", "content": "\n\n".join(f"{n}. {facts['intro'][k]}" for n, k in enumerate(keys, 1))}], [], MODEL)
        cost += price
        text = message["content"]
        found = json.loads(text[text.index("{"):text.rindex("}") + 1])
        for n, k in enumerate(keys, 1):
            said = str(found.get(str(n), "")).strip()
            if said and (why := wrong(said, facts["intro"][k], people[k], k)):
                print(f"   dropped {k}: {why}", flush=True)
                said, dropped = "", dropped + 1
            kept[k] = said

    limit = int(sys.argv[1]) if len(sys.argv) > 1 else len(new)
    try:
        done = await asyncio.gather(*(batch(new[i:i + 8]) for i in range(0, min(limit, len(new)), 8)), return_exceptions=True)
    finally:
        with gzip.open(SUMMARIES, "wt") as f:
            json.dump(kept, f, ensure_ascii=False)
    failed = [e for e in done if e]
    print(f"{sum(bool(x) for x in kept.values()):,} texts, {dropped} dropped by the check, ${cost:.3f}" + (f", {len(failed)} batches failed: {failed[0]!r}" if failed else ""))


if __name__ == "__main__":
    asyncio.run(main())
