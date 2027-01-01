"""The obvious first version of each part, to compare with."""

import json
import re

from server import ai, assistant, screen, search

PROMPT = "Answer the question with the help of the context. If the context doesn't contain the answer, use the outcome not_found. If you must not answer, use refuse."


async def names(query, limit=3):
    """The text as it was typed, anywhere in the name."""
    found = await search.rows("""SELECT DISTINCT ON (length(name), entity) entity FROM alias WHERE name ILIKE %s ORDER BY length(name), entity LIMIT 20""",
                              ("%" + re.sub(r"([%_\\])", r"\\\1", query) + "%",))
    return list(dict.fromkeys(r["entity"] for r in found))[:limit]


async def answer(s, question):
    """The owners and the five passages closest in meaning, one call, no tools and no check."""
    found = await search.passages(question, 5, "all", basic=True)
    context = "\n\n".join([*([screen.owners_text(s)] if s else []), *(f"{r['title']}, {r['place']}: {r['body']}" for r in found)])
    message, cost = await ai.chat([{"role": "system", "content": PROMPT}, {"role": "user", "content": f"Company: {s.name if s else 'none given'}\n\nContext:\n{context}\n\nQuestion: {question}"}], [assistant.GIVE_ANSWER])
    calls = message.get("tool_calls") or []
    args = json.loads(calls[0]["function"]["arguments"]) if calls else {"outcome": "answer", "text": message.get("content") or ""}
    return {**args, "cost_usd": cost}


VERDICT = {"listed": "blocked", "owned": "blocked", "below": "look_closer", "unknown": "look_closer"}


def verdict(s):
    """The calculation alone, without documents."""
    return VERDICT.get(s.result.status, "no_match")
