"""What the companies do: revenue, staff, industry and a short description.   uv run python -m pipeline.facts

Companies are matched to Wikidata by official number (LEI or Russian OGRN), never by name. Wikidata is CC0,
the introductions come from Wikipedia (CC BY-SA). pipeline/summaries.py shortens them and leaves people's names out.
Everything fetched is kept in data/facts.json.gz, so a second run only asks for what is missing.
"""

import asyncio
import csv
import gzip
import json
import sys
import time

import httpx
import yaml

from server.config import DATA, ROOT

FACTS = DATA / "facts.json.gz"
AGENT = {"User-Agent": "company-facts-demo/0.1"}
SPARQL = "https://query.wikidata.org/sparql"
AMOUNTS = {"P2139": "revenue", "P2295": "profit", "P2403": "assets", "P1128": "staff"}
THINGS = {"P452": "industry", "P1056": "products", "P159": "seat"}
PEOPLE = "P112 P169 P127 P3320 P488 P1037 P138 P3342 P1830".split()  # founder, chief executive, owner, board, chair, director ...
LABEL = 'OPTIONAL {{ ?{0} rdfs:label ?en FILTER(lang(?en) = "en") }} OPTIONAL {{ ?{0} rdfs:label ?mul FILTER(lang(?mul) = "mul") }} BIND(COALESCE(?en, ?mul) AS ?label)'
PARENT = {"parent": "?i p:P749 ?s . ?s a wikibase:BestRank ; ps:P749 ?t . FILTER NOT EXISTS { ?s pq:P582 ?ended } " + 'BIND("parent" AS ?k) ' + LABEL.format("t")}

# Everything about up to 400 companies in one query each, instead of thousands of small requests.
QUERIES = {
    "amounts": " UNION ".join(f"""{{ ?i p:{p} ?s . ?s a wikibase:BestRank ; psv:{p} [wikibase:quantityAmount ?a ; wikibase:quantityUnit ?u] ; pq:P585 ?d . BIND("{k}" AS ?k) }}
                                  UNION {{ ?i p:{p} ?s . ?s wikibase:rank wikibase:NormalRank ; psv:{p} [wikibase:quantityAmount ?a ; wikibase:quantityUnit ?u] ; pq:P585 ?d . BIND("{k}" AS ?k) }}""" for p, k in AMOUNTS.items())
               + " OPTIONAL { ?u wdt:P498 ?label }",
    "things": " UNION ".join(f'{{ ?i wdt:{p} ?t . BIND("{k}" AS ?k) }}' for p, k in THINGS.items()) + LABEL.format("t"),
    "basics": """OPTIONAL { ?i schema:description ?about FILTER(lang(?about) = "en") } OPTIONAL { ?i wdt:P571 ?founded }
                 OPTIONAL { ?en schema:about ?i ; schema:isPartOf <https://en.wikipedia.org/> ; schema:name ?en_title } OPTIONAL { ?de schema:about ?i ; schema:isPartOf <https://de.wikipedia.org/> ; schema:name ?de_title }""",
    "people": f"VALUES ?p {{ {' '.join('wdt:' + p for p in PEOPLE)} }} ?i ?p ?t . ?t wdt:P31 wd:Q5 . " + LABEL.format("t"),
}


def known_id(company):
    """The id of a well-known company: its own in the collection, or a new one."""
    return company.get("id") or f"wikidata-{company['q']}"


async def get(client, url, params, tries=6):
    """One request at a time, and as long a break as the service asks for."""
    for n in range(tries):
        wait = 2 + 3 * n
        try:
            r = await client.post(url, data={"format": "json", **params}, timeout=70)
            if r.status_code == 200:
                return r.json()
            wait = max(wait, float(r.headers.get("retry-after") or 0))
            print(f"   {r.status_code}, waiting {wait:.0f} s", flush=True)
        except (httpx.HTTPError, ValueError) as e:
            print(f"   {type(e).__name__}", flush=True)
        await asyncio.sleep(wait)
    raise RuntimeError(f"{url} doesn't answer")


async def rows(client, query):
    return [{k: v["value"].removeprefix("http://www.wikidata.org/entity/") for k, v in b.items()} for b in (await get(client, SPARQL, {"query": query}))["results"]["bindings"]]


def parts(items, size):
    items = sorted(items)
    return [items[i:i + size] for i in range(0, len(items), size)]


async def match(client):
    """Wikidata id by company id."""
    csv.field_size_limit(10**7)
    with gzip.open(DATA / "company.csv.gz", "rt", newline="") as f:
        table = list(csv.DictReader(f))
    lei = {x: r["id"] for r in table for x in r["lei"].split(",") if x}
    ogrn = {x: r["id"] for r in table for x in r["ogrn"].split(",") if x}
    found = {}
    queries = [f"SELECT ?i ?v WHERE {{ VALUES ?v {{ {' '.join(json.dumps(x) for x in part)} }} ?i wdt:P1278 ?v }}" for part in parts(lei, 1500)]
    for q in [*queries, "SELECT ?i ?v WHERE { ?i wdt:P7011 ?v }"]:
        for r in await rows(client, q):
            if company := lei.get(r["v"]) or ogrn.get(r["v"]):
                found.setdefault(company, set()).add(r["i"])
    return {company: items.pop() for company, items in found.items() if len(items) == 1}  # two candidates: leave it


def collect(items, kind, found):
    for r in found:
        x = items.setdefault(r["i"], {})
        if kind == "amounts":
            old, year = x.get(r["k"]), r["d"][:4]
            if (r.get("label") or r["k"] == "staff") and (not old or year > old[2]):  # the latest year counts, amounts without a year don't
                x[r["k"]] = [float(r["a"]), r.get("label"), year]
        elif kind in ("things", "parent") and r.get("label"):
            if r["label"] not in x.setdefault(r["k"], []):
                x[r["k"]].append(r["label"])
        elif kind == "people" and r.get("label"):
            if r["label"] not in x.setdefault("people", []):
                x["people"].append(r["label"])
        elif kind == "basics":
            if r.get("about"):
                x["about"] = r["about"]
            if r.get("founded", "")[:4].isdigit():
                x["founded"] = min(r["founded"][:4], x.get("founded", "9999"))
            if title := r.get("en_title") or r.get("de_title"):
                x["page"] = ["en" if r.get("en_title") else "de", title]


def save(kept):
    with gzip.open(FACTS, "wt") as f:
        json.dump(kept, f, ensure_ascii=False)


async def main():
    kept = json.loads(gzip.open(FACTS, "rt").read()) if FACTS.exists() else {"match": {}, "items": {}, "done": [], "intro": {}}
    end = time.monotonic() + int(sys.argv[1]) if len(sys.argv) > 1 else float("inf")
    async with httpx.AsyncClient(headers=AGENT) as client:
        try:
            if not kept["match"]:
                kept["match"] = await match(client)
            by_hand = yaml.safe_load((ROOT / "cases/wikidata.yaml").read_text())
            famous = {known_id(c): c["q"] for c in yaml.safe_load((ROOT / "cases/wellknown.yaml").read_text()) if "q" in c}
            work = list(enumerate(parts({q for id_, q in kept["match"].items() if id_ not in by_hand and id_ not in famous}, 400), 1)) + [(f" by hand {' '.join(sorted(by_hand.values()))}", sorted(by_hand.values()))]
            work.append((f" well known {' '.join(sorted(famous.values()))}", sorted(famous.values())))
            kept["match"] |= by_hand | famous
            print(f"{len(kept['match']):,} companies found in Wikidata", flush=True)
            for n, part in work:
                for kind, body in (QUERIES | PARENT if "well known" in str(n) else QUERIES).items():
                    if f"{kind}{n}" not in kept["done"]:
                        collect(kept["items"], kind, await rows(client, f"SELECT * WHERE {{ VALUES ?i {{ {' '.join('wd:' + q for q in part)} }} {body} }}"))
                        kept["done"].append(f"{kind}{n}")
                save(kept)
                print(f"part {n} done", flush=True)
            for lang in ("en", "de"):
                titles = {i["page"][1] for i in kept["items"].values() if i.get("page", [""])[0] == lang} - {k[3:] for k in kept["intro"] if k.startswith(lang)}
                for n, part in enumerate(parts(titles, 20)):
                    if n % 10 == 9:
                        save(kept)
                    if time.monotonic() > end:
                        return print("time is up, run again")
                    got = await get(client, f"https://{lang}.wikipedia.org/w/api.php", {"action": "query", "prop": "extracts", "exintro": 1, "explaintext": 1, "exlimit": 20, "redirects": 1, "titles": "|".join(part)})
                    back = {r["to"]: r["from"] for r in got["query"].get("redirects", [])}
                    for p in got["query"]["pages"].values():
                        kept["intro"][f"{lang}:{back.get(p['title'], p['title'])}"] = p.get("extract", "")[:1800]
            print(f"{len(kept['intro']):,} introductions", flush=True)
        finally:
            save(kept)


if __name__ == "__main__":
    asyncio.run(main())
