"""Everything read from the database: company names, owners, and the library."""

import re

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from server import ai, config, names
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
       EXISTS (SELECT 1 FROM link WHERE asset = e.id) AS has_owners
FROM hit h JOIN entity e ON e.id = h.entity
WHERE e.kind = 'company' OR e.frozen
"""


async def companies(query, limit=8):
    """Companies (and listed people) whose name matches, best first. "exact" means the same name apart from the legal form."""
    k = names.key(query)
    if len(k) < 2:
        return []
    found = await rows(CANDIDATES, {"k": k, "p": re.sub(r"([%_\\])", r"\\\1", k) + "%"})
    best = {}
    for r in found:
        r["match"] = names.likeness(query, r["name"])
        old = best.get(r["id"])
        if not old or r["match"] > old["match"]:
            best[r["id"]] = r
    order = sorted(best.values(), key=lambda r: (round(r["match"], 2), r["has_owners"] or r["frozen"], -len(r["label"])), reverse=True)
    top = order[0]["match"] if order else 0
    return [{**r, "match": round(r["match"], 3), "exact": r["match"] == 1} for r in order[:limit] if r["match"] > max(0.55, top - 0.35)]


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


async def passages(query, limit=6, kinds="rules", about=None, basic=False, trace=None):
    """Passages found by meaning and by keywords, merged by rank.

    about limits listings and notes to the given companies, so that nothing about a stranger slips in.
    basic=True is the comparison system for the tests: meaning only.
    """
    vector = _vectors.get(query)
    if not vector:
        try:
            vector = str((await ai.embed([f"query: {query}"]))[0])
            if len(_vectors) < 500:
                _vectors[query] = vector
        except ai.AIError:
            vector = None  # keyword search still works
    where, values = "d.kind = ANY(%(kinds)s)", {"kinds": KINDS.get(kinds) or [*KINDS["rules"], *KINDS["facts"]], "v": vector, "about": about}
    if about is not None:
        where += " AND d.about && %(about)s"
    values["w"] = " OR ".join(dict.fromkeys(re.findall(r"\w{2,}", query.lower())))
    near = [] if not vector else await rows(
        f"SELECT {FIELDS} FROM passage p JOIN document d ON d.id = p.document WHERE {where} ORDER BY p.embedding <=> %(v)s::vector LIMIT 30", values)
    if basic:
        return near[:limit]
    same = await rows(
        f"""SELECT {FIELDS} FROM passage p JOIN document d ON d.id = p.document,
            (SELECT websearch_to_tsquery('english', %(w)s) || websearch_to_tsquery('german', %(w)s) AS q) x
            WHERE {where} AND p.words @@ x.q ORDER BY ts_rank_cd(p.words, x.q, 1) DESC LIMIT 30""", values)
    score, found = {}, {}
    for ranked in (near, same):
        for rank, r in enumerate(ranked):
            found[r["id"]] = r
            score[r["id"]] = score.get(r["id"], 0) + 1 / (20 + rank)
    for i, r in found.items():
        # the law decides, guidance and rulings explain it, and a ruling's background isn't the court's view
        score[i] *= 0.6 if r["place"].endswith("background") else 1.15 if r["kind"] in ("law", "note") else 1
    out = [found[i] for i in sorted(score, key=score.get, reverse=True)]
    if trace is not None:
        place = lambda ranked, r: next((n for n, x in enumerate(ranked, 1) if x["id"] == r["id"]), None)
        trace.update(query=query, meaning=bool(vector), candidates=len(found), hits=[
            {"title": r["title"], "heading": r["place"], "by_meaning": place(near, r), "by_words": place(same, r)} for r in out[:limit]])
    return out[:limit]


async def exact(document, place):
    """One known paragraph, such as Article 1 of the asset-freeze regulation."""
    return await rows(f"SELECT {FIELDS} FROM passage p JOIN document d ON d.id = p.document WHERE p.document = %s AND p.place LIKE %s ORDER BY p.id", (document, place))
