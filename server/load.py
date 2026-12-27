"""Load the tables, the legal texts and the case notes into Postgres.   uv run python -m server.load"""

import asyncio
import csv
import gzip
import hashlib
import json
import re
import sys
from collections import defaultdict
from multiprocessing import Pool
from urllib.parse import quote

import psycopg
import yaml
from psycopg import sql

from server import ai
from server.config import APP_DB_PASSWORD, DATA, OWNER_DSN, ROOT
from server.names import display, key

VECTORS = DATA / "vectors.jsonl.gz"  # embeddings already paid for, by hash of the text
QUESTIONS = ROOT / "library/questions.json"
WORDS = 230  # per passage


def table(name):
    csv.field_size_limit(10**7)
    with gzip.open(DATA / f"{name}.csv.gz", "rt", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def labelled(job):
    name, others = job
    return display(name, others)


def load_companies(db):
    entities, aliases = table("entity"), table("alias")
    links = [{**r, "share": r["share"] or None, "since": r["since"] or None} for r in table("link")]
    for extra in yaml.safe_load((ROOT / "cases/extra.yaml").read_text()):
        entities.append({"id": extra["id"], "name": extra["name"], "kind": "company", "countries": extra["country"], "frozen": "False"})
        aliases.append({"entity": extra["id"], "name": extra["name"]})
        links += [{"owner": o["owner"], "asset": extra["id"], "share": o["share"], "exact": "True", "since": o["since"], "sources": o["source"]} for o in extra["owners"]]
    fixed = yaml.safe_load((ROOT / "cases/names.yaml").read_text())
    for c in yaml.safe_load((ROOT / "cases/wellknown.yaml").read_text()):
        id_ = c.get("id") or f"wikidata-{c['q']}"
        if "id" not in c:
            entities.append({"id": id_, "name": c["name"], "kind": "company", "countries": c["country"], "frozen": "False"})
        fixed[id_] = c["name"]
        aliases += [{"entity": id_, "name": name} for name in c.get("also", [])]
    aliases += [{"entity": id_, "name": name} for id_, name in fixed.items()]
    others = defaultdict(list)
    for a in aliases:
        others[a["entity"]].append(a["name"])
    with Pool() as pool:
        labels = pool.map(labelled, [(e["name"], others[e["id"]]) for e in entities], 2000)
        keys = pool.map(key, [a["name"] for a in aliases], 5000)
    copy(db, "entity (id, name, label, kind, countries, frozen)",
         ([e["id"], e["name"], fixed.get(e["id"], label), e["kind"], e["countries"] or None, e["frozen"]] for e, label in zip(entities, labels, strict=True)))
    copy(db, "alias (entity, name, key)", ([a["entity"], a["name"], k] for a, k in zip(aliases, keys, strict=True)))
    copy(db, "link (owner, asset, share, exact, since, sources)", ([r[c] for c in ("owner", "asset", "share", "exact", "since", "sources")] for r in links))
    columns = ["entity", "kind", "source", "measure", "regulation", "act", "since", "url", "entry", "reason"]
    copy(db, f"listing ({', '.join(columns)})", ([r[c] or None for c in columns] for r in table("listing")))


def sensible(entry, kind):
    """A figure, or None if it can't be right for a company: some entries lack the word "million"."""
    if not entry or entry[0] == 0 or kind == "staff" and entry[0] != int(entry[0]) or kind in ("revenue", "assets") and entry[0] < 10_000:
        return None
    return [entry[0], {"203": "CZK"}.get(entry[1], entry[1]), entry[2]]


def load_facts(db):
    """Company facts. A text that names a person linked to the company is dropped."""
    known = json.loads(gzip.open(DATA / "facts.json.gz", "rt").read())
    summaries = json.loads(gzip.open(DATA / "summaries.json.gz", "rt").read())
    by_hand = {c.get("id") or f"wikidata-{c['q']}": c for c in yaml.safe_load((ROOT / "cases/wellknown.yaml").read_text()) if "q" in c}
    companies = {r["id"]: [r["registered"] or None, r["closed"] or None, {}] for r in table("company")}
    for id_, q in known["match"].items():
        hand, item = by_hand.get(id_, {}), known["items"].get(q, {})
        item = {k: v for k, v in item.items() if k not in hand.get("without", [])} | ({"seat": hand["seat"]} if "seat" in hand else {})
        out = {"wikidata": q} | {k: item.get(k) for k in ("founded", "industry", "products", "seat", "parent")} | {k: sensible(item.get(k), k) for k in ("revenue", "profit", "assets", "staff")}
        if not any(p.lower() in item.get("about", "").lower() for p in item.get("people", [])):
            out["about"] = item.get("about")
        if "page" in item and (text := summaries.get(":".join(item["page"]))):
            out |= {"summary": text, "page": f"https://{item['page'][0]}.wikipedia.org/wiki/{quote(item['page'][1].replace(' ', '_'))}"}
        companies.setdefault(id_, [None, None, {}])[2] = {k: v for k, v in out.items() if v}
    there = {r[0] for r in db.execute("SELECT id FROM entity WHERE kind = 'company'")}
    copy(db, "company (entity, registered, closed, facts)", ([id_, *row[:2], json.dumps(row[2])] for id_, row in companies.items() if id_ in there and (row[2] or row[0] or row[1])))


def copy(db, target, rows):
    with db.cursor().copy(f"COPY {target} FROM STDIN") as out:
        for row in rows:
            out.write_row(row)


def split(body, size=WORDS):
    """Cut a long text at line ends into passages of roughly equal size."""
    parts, now = [], []
    lines = [s for line in body.split("\n") if line.strip() for s in ([line] if len(line.split()) <= size else re.split(r"(?<=[.;]) (?=[A-Z(a-z])", line))]
    for line in lines:
        if now and sum(len(x.split()) for x in now) + len(line.split()) > size:
            parts.append("\n".join(now))
            now = []
        now.append(line)
    return parts + ["\n".join(now)] if now else parts


def library():
    """(document, [(place, text)]) for every legal text."""
    for path in sorted((ROOT / "library").glob("*.md")):
        _, head, body = path.read_text(encoding="utf-8").split("---\n", 2)
        doc = {k: str(v) for k, v in yaml.safe_load(head).items()} | {"id": path.stem, "about": []}
        parts = [p.split("\n", 1) for p in body.split("\n## ") if p.strip()]
        yield doc, [(place.removeprefix("## ").strip().replace(" | ", ", "), text) for place, text in ((p[0].strip(), p[1]) for p in parts) for text in split(text)]


def notes():
    for n in yaml.safe_load((ROOT / "cases/notes.yaml").read_text()):
        yield {"id": n["id"], "title": n["title"], "short": n["title"], "kind": "note", "publisher": n["publisher"], "date": str(n["date"]), "url": n.get("url"), "about": n["about"]}, [(n["publisher"], n["text"].strip())]


def listings(db):
    """The EU's reasons for every company it froze, and for listed people who own a company."""
    rows = db.execute("""SELECT DISTINCT ON (l.entity) l.entity, e.label, l.regulation, l.entry, l.since, l.url, l.reason, l.kind
                         FROM listing l JOIN entity e ON e.id = l.entity
                         WHERE l.reason IS NOT NULL AND l.kind IN ('freeze', 'suspended') ORDER BY l.entity, l.since""").fetchall()
    for id_, label, regulation, entry, since, url, reason, kind in rows:
        doc = {"id": f"listing-{id_}", "title": f"EU listing of {label}", "short": f"Listing of {label}", "kind": "listing", "publisher": f"Regulation {regulation}, Annex, entry {entry}",
               "date": since, "url": url, "version": "The freeze is suspended." if kind == "suspended" else None, "about": [id_]}
        head = f"{label}. Listed since {since} in Regulation {regulation}, entry {entry}." + (" The asset freeze is suspended." if kind == "suspended" else "")
        yield doc, [("Reasons", f"{head}\n{part}") for part in split(reason)]


def mark(document, place, text):
    return hashlib.sha256(f"{document}|{place}|{text}".encode()).hexdigest()[:16]


def vectors(texts):
    """Embeddings for all texts. Only new texts are sent to the model."""
    stored = {}
    if VECTORS.exists():
        with gzip.open(VECTORS, "rt") as f:
            stored = {r["h"]: r["v"] for r in map(json.loads, f)}
    hashed = {hashlib.sha256(t.encode()).hexdigest()[:24]: t for t in texts}
    new = [h for h in hashed if h not in stored]
    print(f"embeddings: {len(hashed):,} needed, {len(new):,} new", flush=True)

    async def fetch():
        gate = asyncio.Semaphore(6)

        async def batch(part):
            async with gate:
                return part, await ai.embed([f"passage: {hashed[h]}" for h in part])

        for done in asyncio.as_completed([batch(new[i:i + 48]) for i in range(0, len(new), 48)]):
            part, found = await done
            stored.update({h: [round(x, 5) for x in v] for h, v in zip(part, found, strict=True)})

    try:
        if new:
            asyncio.run(fetch())
    finally:
        with gzip.open(VECTORS, "wt", compresslevel=4) as f:
            f.writelines(json.dumps({"h": h, "v": v}) + "\n" for h, v in stored.items())
    return [stored[hashlib.sha256(t.encode()).hexdigest()[:24]] for t in texts]


def load_library(db):
    documents = [*library(), *notes(), *listings(db)]
    rows = [(doc["id"], place, text) for doc, parts in documents for place, text in parts]
    title = {doc["id"]: doc["title"] for doc, _ in documents}
    everyday = json.loads(QUESTIONS.read_text()) if QUESTIONS.exists() else {}
    asked = [(n, q) for n, row in enumerate(rows, 1) for q in everyday.get(mark(*row), [])]
    found = vectors([f"{title[d]}, {place}\n{text}" for d, place, text in rows] + [q for _, q in asked])
    columns = ["id", "title", "short", "kind", "publisher", "date", "version", "url", "about"]
    copy(db, f"document ({', '.join(columns)})", ([doc.get(c) for c in columns] for doc, _ in documents))
    copy(db, "passage (id, document, place, body, embedding)", ([n, *row, str(v)] for n, (row, v) in enumerate(zip(rows, found[:len(rows)], strict=True), 1)))
    copy(db, "question (passage, text, embedding)", ([n, q, str(v)] for (n, q), v in zip(asked, found[len(rows):], strict=True)))


def app_role(db):
    """The web server may read everything and only write its spending limits."""
    if not db.execute("SELECT 1 FROM pg_roles WHERE rolname = 'screening_app'").fetchone():
        db.execute("CREATE ROLE screening_app LOGIN")
    db.execute(sql.SQL("ALTER ROLE screening_app PASSWORD {}").format(APP_DB_PASSWORD))
    db.execute("GRANT SELECT ON entity, alias, link, company, listing, document, passage, question TO screening_app")
    db.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON spending, daily_salt TO screening_app")


def main():
    with psycopg.connect(OWNER_DSN) as db:
        db.execute((ROOT / "server/schema.sql").read_text())
        load_companies(db)
        db.execute("CREATE INDEX ON alias (entity); CREATE INDEX ON alias (key); CREATE INDEX ON alias USING gin (key gin_trgm_ops)")
        db.execute("CREATE INDEX ON link (asset); CREATE INDEX ON link (owner); CREATE INDEX ON listing (entity)")
        load_facts(db)
        load_library(db)
        db.execute("CREATE INDEX ON passage USING gin (words); CREATE INDEX ON passage (document); CREATE INDEX ON document USING gin (about)")
        app_role(db)
        counts = {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in ("entity", "alias", "link", "company", "listing", "document", "passage", "question")}
    with psycopg.connect(OWNER_DSN, autocommit=True) as db:
        db.execute("ANALYZE")
    print(counts)


if __name__ == "__main__":
    sys.exit(main())
