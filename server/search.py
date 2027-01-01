"""Everything read from the database: company names, owners, and the library."""

import asyncio
import json
import re

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from server import ai, config, local, names
from server.graph import OWNERS

pool = AsyncConnectionPool(config.APP_DSN, min_size=1, max_size=8, open=False, kwargs={"row_factory": dict_row, "autocommit": True})


async def rows(query, values=None):
    async with pool.connection() as db:
        return await (await db.execute(query, values)).fetchall()


# ---------- companies ----------

CANDIDATES = """
WITH hit AS (
    (SELECT entity, name, 1.0::real AS s FROM alias WHERE key = %(k)s LIMIT 200)
    UNION ALL
    (SELECT entity, name, 0.9::real FROM alias WHERE key LIKE %(p)s ORDER BY length(key) LIMIT 60)
    UNION ALL
    (SELECT entity, name, similarity(key, %(k)s) FROM alias WHERE key %% %(k)s ORDER BY key <-> %(k)s LIMIT 60)
)
SELECT h.entity AS id, h.name, e.label, e.countries, e.frozen, e.kind,
       EXISTS (SELECT 1 FROM link WHERE asset = e.id) AS has_owners,
       EXISTS (SELECT 1 FROM link l JOIN entity o ON o.id = l.owner WHERE l.asset = e.id AND o.frozen) AS listed_owner, COALESCE(c.facts ? 'wikidata', false) AS known
FROM hit h JOIN entity e ON e.id = h.entity LEFT JOIN company c ON c.entity = e.id
WHERE e.kind = 'company' OR e.frozen
"""


async def companies(query, limit=8):
    """Companies (and listed people) whose name matches, best first. "exact" means the same name apart from the legal form."""
    if len(names.key(query)) < 2:
        return []
    best = {}
    for spelling in names.spellings(query):
        k = names.key(spelling)
        for r in await rows(CANDIDATES, {"k": k, "p": re.sub(r"([%_\\])", r"\\\1", k) + "%"}):
            r["match"] = min(names.likeness(spelling, r["name"]), 1 if spelling == query else 0.99)
            old = best.get(r["id"])
            if not old or r["match"] > old["match"]:
                best[r["id"]] = r
    # equally good matches: with the full name a listed company first, so it isn't overlooked, then a well-known one,
    # then one with a listed owner, then the one whose main name is closest, then one with known owners
    order = sorted(best.values(), key=lambda r: (round(r["match"], 2), r["frozen"] and r["match"] > 0.95, r["known"], r["listed_owner"] and r["match"] > 0.95, round(names.likeness(query, r["label"]), 1), r["has_owners"], -len(r["label"])), reverse=True)
    top = order[0]["match"] if order else 0
    return [{**r, "match": round(r["match"], 3), "exact": r["match"] == 1} for r in order[:limit] if r["match"] > max(0.55, top - 0.35)]


async def meant(name, text, limit=5):
    """Companies for a name taken from a text. If the best one is an empty entry, the words around the name may belong to it: "the Livadiya resort"."""
    found = await companies(name, limit)
    if found and (found[0]["has_owners"] or found[0]["known"] or found[0]["frozen"]):
        return found
    for m in re.finditer(rf"(?:(\w+) )?{re.escape(name)}(?: (\w+))?", text, re.I):
        for longer in (f"{name} {m[2]}" if m[2] else "", f"{m[1]} {name}" if m[1] else ""):
            more = await companies(longer, limit) if longer else []
            if more and more[0]["match"] > 0.95 and (more[0]["has_owners"] or more[0]["known"] or more[0]["frozen"]):
                return more
    return found


async def above(company, steps=config.MAX_STEPS):
    """The links above a company, and everything known about the names in them."""
    links = await rows(OWNERS, {"id": company, "steps": steps})
    ids = {company} | {r[k] for r in links for k in ("owner", "asset")}
    entities = {r["id"]: r for r in await rows("SELECT id, name, label, kind, countries, frozen FROM entity WHERE id = ANY(%s)", (list(ids),))}
    for r in await rows("SELECT * FROM listing WHERE entity = ANY(%s) ORDER BY since", (list(ids),)):
        entities[r["entity"]].setdefault("listings", []).append(r)
    return links, entities


# ---------- library ----------

FIELDS = "p.id, p.document, p.place, p.body, d.title, d.short, d.kind, d.publisher, d.date, d.version, d.url, d.about"
KINDS = {"rules": ["law", "guidance", "ruling"], "facts": ["listing", "note"]}
_vectors = {}
WORDS_WEIGHT = 0.3  # meaning finds everyday questions better, words find names, numbers and legal terms

SIMPLE = "SELECT {fields} FROM passage p JOIN document d ON d.id = p.document WHERE {where} ORDER BY p.embedding <=> %(v)s::vector LIMIT 30"
# A passage is as close as its text or the closest of its everyday questions.
NEAREST = """
WITH close AS (
    SELECT id, min(far) AS far FROM (
        SELECT id, embedding <=> %(v)s::vector AS far FROM passage
        UNION ALL SELECT passage, embedding <=> %(v)s::vector FROM question) x GROUP BY id)
SELECT {fields} FROM close JOIN passage p ON p.id = close.id JOIN document d ON d.id = p.document WHERE {where} ORDER BY close.far LIMIT 30
"""
# BM25: a rare word counts more than a common one such as "company", and long passages get no bonus for their length.
KEYWORDS = """
WITH q AS (SELECT DISTINCT lexeme FROM unnest(to_tsvector('english', %(q)s) || to_tsvector('german', %(q)s))),
pool AS (SELECT p.id, p.words, length(p.words) AS size FROM passage p JOIN document d ON d.id = p.document WHERE {where}),
total AS (SELECT count(*) AS n, avg(size) AS size FROM pool),
hit AS (SELECT pool.id, pool.size, cardinality(u.positions) AS times, count(*) OVER (PARTITION BY u.lexeme) AS spread
        FROM pool, unnest(pool.words) u WHERE u.lexeme IN (SELECT lexeme FROM q)),
best AS (SELECT hit.id, sum(ln(1 + (total.n - spread + 0.5) / (spread + 0.5)) * times * 2.2 / (times + 1.2 * (0.25 + 0.75 * hit.size / total.size))) AS score
         FROM hit, total GROUP BY hit.id ORDER BY score DESC LIMIT 30)
SELECT {fields} FROM best JOIN passage p ON p.id = best.id JOIN document d ON d.id = p.document ORDER BY best.score DESC
"""


async def embed(queries):
    """Vectors of search queries: on this machine if the model is there, otherwise from OpenRouter."""
    texts = [f"query: {q}" for q in queries]
    return map(str, await (local.embed(texts) if config.EMBED_FOLDER else ai.embed(texts)))


async def passages(query, limit=6, kinds="rules", about=None, basic=False, trace=None):
    """Passages found by meaning and by keywords, merged by rank.

    about limits listings and notes to the given companies, so that nothing about a stranger slips in.
    basic=True is the comparison system for the tests: meaning only.
    """
    vector = _vectors.get(query)
    if not vector:
        try:
            [vector] = await embed([query])
            if len(_vectors) < 500:
                _vectors[query] = vector
        except ai.AIError:
            vector = None  # keyword search still works
    where, values = "d.kind = ANY(%(kinds)s)", {"kinds": KINDS.get(kinds) or [*KINDS["rules"], *KINDS["facts"]], "v": vector, "about": about}
    if about is not None:
        where += " AND d.about && %(about)s"
    near = [] if not vector else await rows((SIMPLE if basic else NEAREST).format(fields=FIELDS, where=where), values)
    if basic:
        return near[:limit]
    same = await rows(KEYWORDS.format(fields=FIELDS, where=where), {**values, "q": query})
    score, found = {}, {}
    for ranked, weight in ((near, 1), (same, WORDS_WEIGHT)):
        for rank, r in enumerate(ranked):
            found[r["id"]] = r
            score[r["id"]] = score.get(r["id"], 0) + weight / (20 + rank)
    for i, r in found.items():
        # the law decides, guidance and rulings explain it, and a ruling's background isn't the court's view
        score[i] *= 0.6 if r["place"].endswith("background") else 1.15 if r["kind"] in ("law", "note") else 1
    out = [found[i] for i in sorted(score, key=score.get, reverse=True)]
    if trace is not None:
        place = lambda ranked, r: next((n for n, x in enumerate(ranked, 1) if x["id"] == r["id"]), None)
        trace.update(query=query, meaning=bool(vector), candidates=len(found), hits=[
            {"key": r["id"], "title": r["title"], "heading": r["place"], "by_meaning": place(near, r), "by_words": place(same, r)} for r in out[:limit]])
    return out[:limit]


PICK = {"type": "function", "function": {
    "name": "pick", "description": "Name the passages that answer the question, best first.",
    "parameters": {"type": "object", "properties": {"best": {"type": "array", "items": {"type": "integer"}}}, "required": ["best"], "additionalProperties": False}}}
PICKING = "Pick up to 4 passages that answer the question, best first. Prefer the passage that states the exact rule for the situation asked about. Call pick."


async def rules(question, query, limit=4, trace=None):
    """Two searches, one with the reader's words and one with legal words. Then a small AI reads the best passages of both and picks."""
    traces = [{}, {}]
    if missing := [q for q in dict.fromkeys((question, query)) if q not in _vectors]:
        try:
            _vectors.update(zip(missing, await embed(missing), strict=True))
        except ai.AIError:
            pass
    lists = await asyncio.gather(*(passages(q, 20, "rules", trace=t) for q, t in zip((question, query), traces, strict=True)))
    score, found = {}, {}
    for ranked in lists:
        for rank, r in enumerate(ranked):
            found[r["id"]] = r
            score[r["id"]] = score.get(r["id"], 0) + 1 / (20 + rank)
    top = [found[i] for i in sorted(score, key=score.get, reverse=True)][:config.CANDIDATES]
    text = "\n\n".join(f"{n}. {r['title']}, {r['place']}: {r['body'][:900]}" for n, r in enumerate(top, 1))
    cost, best = 0.0, []
    try:
        message, cost = await ai.chat([{"role": "system", "content": PICKING}, {"role": "user", "content": f"Question: {question}\nIn legal words: {query}\n\n{text}"}], [PICK], config.FAST_MODEL)
        best = [top[i - 1] for i in dict.fromkeys(json.loads(message["tool_calls"][0]["function"]["arguments"])["best"]) if 0 < i <= len(top)]
    except (ai.AIError, KeyError, IndexError, TypeError, ValueError):
        pass  # the order of the two searches still works
    out = (best or top)[:limit]
    if trace is not None:
        near = {h["key"]: h for t in reversed(traces) for h in t.get("hits", [])}
        trace.update(query=query, meaning=traces[0].get("meaning", False), candidates=len({h["key"] for t in traces for h in t.get("hits", [])}), picked_from=len(top) if best else 0, cost_usd=cost, hits=[near[r["id"]] for r in out])
    return out, cost


async def exact(document, place):
    """One known paragraph, such as Article 1 of the asset-freeze regulation."""
    return await rows(f"SELECT {FIELDS} FROM passage p JOIN document d ON d.id = p.document WHERE p.document = %s AND p.place LIKE %s ORDER BY p.id", (document, place))
