"""The obvious first version of each part, to compare with."""

import json
import re

from server import ai, assistant, profile, screen, search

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


NO_NAMES = {"EU", "LLC", "The", "And", "Is", "Did", "Was"}  # also recorded as names of companies


async def companies(question, limit=3):
    """Companies whose recorded name stands in the question exactly as typed, the longest names first."""
    found = await search.rows("""SELECT a.name, a.entity FROM alias a JOIN entity e ON e.id = a.entity LEFT JOIN company c ON c.entity = e.id
        WHERE length(a.name) > 2 AND strpos(lower(%(q)s), lower(a.name)) > 0
        ORDER BY length(a.name) DESC, c.facts ? 'wikidata' DESC NULLS LAST, EXISTS (SELECT 1 FROM link WHERE asset = e.id) DESC, e.id""", {"q": question})
    left, out = question, []
    for r in found:
        name = re.compile(rf"(?<!\w){re.escape(r['name'])}(?!\w)", re.I)
        there = name.search(left)
        if len(out) < limit and there and re.search(r"[A-ZÄÖÜ]", there[0]) and there[0] not in NO_NAMES and r["entity"] not in out:
            out.append(r["entity"])
            left = name.sub("|", left)  # a name inside a longer one doesn't count again
    return out


async def reply(s, question, history=(), ids=None):
    """Plain RAG for any question: exact names, all data on these companies, the five closest passages, one call, no check."""
    known = [s] if s else [x for i in (await companies(question) if ids is None else ids) if (x := await screen.screen(i))]
    sources, parts = assistant.Sources(), []
    for x in known:
        parts += [screen.owners_text(x), screen.listing_text(x), await profile.tell(sources, [(x.id, x.name)])]
    found = await search.passages(question, 5, "all", basic=True)
    context = "\n\n".join([*parts, *(f"{r['title']}, {r['place']}: {r['body']}" for r in found)])
    messages = [{"role": "system", "content": PROMPT}]
    for q, a in history:
        messages += [{"role": "user", "content": q}, {"role": "assistant", "content": re.sub(r"\[\d+\]", "", a)}]
    messages.append({"role": "user", "content": f"Company: {', '.join(x.name for x in known) or 'none found'}\n\nContext:\n{context}\n\nQuestion: {question}"})
    message, cost = await ai.chat(messages, [assistant.GIVE_ANSWER])
    calls = message.get("tool_calls") or []
    args = json.loads(calls[0]["function"]["arguments"]) if calls else {"outcome": "answer", "text": message.get("content") or ""}
    return {"outcome": args["outcome"], "text": args["text"], "cost_usd": cost, "seen": [f"{r['document']} {r['place']}" for r in found], "companies": [x.name for x in known]}


VERDICT = {"listed": "blocked", "owned": "blocked", "below": "look_closer", "unknown": "look_closer"}


def verdict(s):
    """The calculation alone, without documents."""
    return VERDICT.get(s.result.status, "no_match")
