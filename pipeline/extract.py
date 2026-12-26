"""Turn the OpenSanctions "default" collection into five small tables.

    uv run python -m pipeline.extract path/to/entities.ftm.json

Names of people who are not on an EU asset-freeze list are dropped here, before anything reaches
the database. Their IDs go too, because some contain Russian tax numbers.
"""

import csv
import gzip
import json
import os
import re
import sys
from collections import defaultdict
from multiprocessing import Pool

from server.config import DATA, SNAPSHOT

COMPANIES = {"Company", "Organization", "PublicBody"}
KINDS = COMPANIES | {"LegalEntity", "Person"}
WANTED = KINDS | {"Ownership", "Sanction"}
SCHEMA = re.compile(rb'"schema": ?"(\w+)"')
TODAY = SNAPSHOT.isoformat()

# "LegalEntity" means "company or person, unknown". Only names that are clearly not a person are kept.
NOT_A_PERSON = re.compile(
    r"\b(ltd|limited|llc|llp|lp|inc|corp\w*|company|co|gmbh|ag|se|sa|s\.a|sarl|spa|bv|b\.v|nv|oy|ab|as|plc|pjsc|ojsc|jsc|sia|uab|srl|s\.r\.l|"
    r"fund|trust|bank|group|holdings?|partners\w*|ministry|government|agency|authority|council|state|city|municipal\w*|university|"
    r"foundation|association|capital|invest\w*|energy|power|industr\w*|international|management|assets?|shareholders?|"
    r"ооо|оао|зао|пао|ао|нао|тов|тзов|прат|пат|фонд|банк|корпорац\w*|общество|товариство|підприємство|предприятие|"
    r"міністерство|министерство|правительство|держав\w*|государств\w*|администрац\w*|рада|управл\w*|агентств\w*|компан\w*|асоціація|ассоциация)\b",
    re.IGNORECASE,
)
SOLE_TRADER = re.compile(r"^(ип|фоп|ip) |индивидуальный предприниматель|фізична особа", re.IGNORECASE)

# Some registers give a range in words instead of a number. Only the lower end is certain.
FLOORS = [
    (re.compile(r"(shares|ownership).*75% or more", re.I), 75.0),
    (re.compile(r"(shares|ownership).*(?<!not )more than 50%", re.I), 50.01),
    (re.compile(r"(shares|ownership).*(?<!not )more than 25%", re.I), 25.01),
]


def first(props, key):
    return (props.get(key) or [None])[0]


def percent(props):
    """Return (share, exact). A range such as "25-100%" gives its lower end and exact=False."""
    best = None
    for text in props.get("percentage", []):
        numbers = [float(n) for n in re.findall(r"\d+(?:\.\d+)?", text.replace(",", "."))]
        if numbers and 0 < numbers[0] <= 100:
            found = (numbers[0], len(numbers) == 1)
            best = max(best, found) if best else found
    if best:
        return best
    for text in props.get("role", []):
        for pattern, floor in FLOORS:
            if "voting" not in text.lower() and pattern.search(text):
                best = max(best or (0, False), (floor, False))
    return best or (None, False)


def is_current(props):
    start, end = first(props, "startDate"), first(props, "endDate")
    return (not start or start <= TODAY) and (not end or end > TODAY)


def regulation(props):
    found = re.search(r"CELEX:3(\d{4})R0*(\d+)", " ".join(props.get("sourceUrl", [])))
    if not found:
        return None
    year, number = found[1], int(found[2])
    return f"{year}/{number}" if int(year) >= 2015 else f"{number}/{year}"  # the EU changed the order in 2015


def listing(entity):
    """The EU's own consolidated file lags behind. The Official Journal data fills the gap."""
    props, sources = entity["properties"], entity["datasets"]
    if first(props, "endDate") and first(props, "endDate") <= TODAY:
        return None
    if "eu_fsf" in sources:
        kind, source = "freeze", "EU consolidated list"
    elif "eu_journal_sanctions" in sources:
        measure = first(props, "provisions") or ""
        kind, source = ("freeze" if measure == "Asset freeze" else "other"), "EU Official Journal"
        if kind == "freeze" and "suspended" in (first(props, "status") or "").lower():
            kind = "suspended"
    else:
        return None
    since = first(props, "listingDate") or first(props, "startDate")
    act = first(props, "reason") if "eu_fsf" in sources else None
    entry = first(props, "recordId") if source == "EU Official Journal" else None
    reason = " ".join(props.get("reason", [])) if entry else None
    url = next((u for u in props.get("sourceUrl", []) if "uri=" in u), None)
    return [kind, source, first(props, "provisions"), regulation(props), act, since, url, entry, reason]


def drop_unconfirmed(listings):
    """An asset freeze that is over a year old and still missing from the consolidated list was probably lifted.

    A suspended freeze (Opet, listed on 17 December 2026) doesn't apply, whatever the other list says.
    """
    suspended = {row[0] for row in listings if row[1] == "suspended"}
    for row in listings:
        if row[1] == "freeze" and row[0] in suspended:
            row[1] = "suspended"
    confirmed = {row[0] for row in listings if row[2] == "EU consolidated list"}
    year_ago = SNAPSHOT.replace(year=SNAPSHOT.year - 1).isoformat()
    for row in listings:
        if row[1] == "freeze" and row[0] not in confirmed and (row[6] or "") < year_ago:
            row[1] = "unconfirmed"


def read_part(job):
    path, start, end = job
    nodes, links, listings = [], [], []
    with open(path, "rb") as f:
        f.seek(start)
        if start:
            f.readline()
        while f.tell() <= end and (line := f.readline()):
            schema = SCHEMA.search(line)
            if not schema or schema[1].decode() not in WANTED:
                continue
            entity = json.loads(line)
            props, schema = entity["properties"], entity["schema"]
            if schema == "Ownership":
                if is_current(props):
                    share, exact = percent(props)
                    for owner in props.get("owner", []):
                        for asset in props.get("asset", []):
                            if owner != asset:
                                links.append([owner, asset, share, exact, first(props, "startDate"), ",".join(sorted(entity["datasets"]))])
            elif schema == "Sanction":
                if row := listing(entity):
                    listings += [[target, *row] for target in props.get("entity", [])]
            else:
                names = sorted({*props.get("name", []), *props.get("alias", []), *props.get("weakAlias", [])})
                countries = sorted({*props.get("jurisdiction", []), *props.get("country", []), *props.get("mainCountry", [])})
                facts = [min(props.get("incorporationDate") or [""]), max(props.get("dissolutionDate") or [""]), ",".join(props.get("leiCode", [])), ",".join(props.get("ogrnCode", []))]
                nodes.append((entity["id"], schema, entity["caption"], names, ",".join(countries), facts))
    return nodes, links, listings


def hide_people(nodes, frozen, used):
    """Give every entity its public id, name and kind. Unlisted people lose all three."""
    public, entities, aliases, companies, hidden = {}, [], [], [], 0
    for id_, schema, caption, names, countries, facts in nodes:
        on_list = id_ in frozen
        person = schema == "Person" or bool(SOLE_TRADER.search(caption))
        unclear = schema == "LegalEntity" and not NOT_A_PERSON.search(caption)
        if (person or unclear) and not on_list:
            if id_ not in used:
                continue
            hidden += 1
            public[id_] = f"private-{hidden}"
            label = ("Private person", "person") if person else ("Name withheld", "unknown")
            entities.append([public[id_], *label, "", False])
            continue
        if id_ not in used and not on_list and schema not in COMPANIES:
            continue
        public[id_] = id_
        entities.append([id_, caption, "person" if schema == "Person" else "company", countries, on_list])
        aliases += [[id_, name] for name in {caption, *names}]
        if schema != "Person" and any(facts):
            companies.append([id_, *facts])
    return public, entities, aliases, companies


def merge_links(links, public):
    """One link per owner and company: the largest current share, exact numbers before ranges."""
    best, sources, since = {}, defaultdict(set), {}
    for owner, asset, share, exact, start, source in links:
        if owner not in public or asset not in public:
            continue
        key = (public[owner], public[asset])
        rank = (share is not None, exact, share or 0)
        if key not in best or rank > best[key]:
            best[key], since[key] = rank, start
        sources[key] |= set(source.split(","))
    return [
        [*key, share if known else None, exact, since[key], ",".join(sorted(sources[key]))]
        for key, (known, exact, share) in best.items()
    ]


def write(name, header, rows):
    with gzip.open(DATA / f"{name}.csv.gz", "wt", newline="", encoding="utf-8", compresslevel=5) as f:
        out = csv.writer(f)
        out.writerow(header)
        out.writerows(rows)
    print(f"{name}: {len(rows):,}")


def main(path):
    size, workers = os.path.getsize(path), min(8, os.cpu_count() or 1)
    step = size // (workers * 4) + 1
    nodes, links, listings = [], [], []
    with Pool(workers) as pool:
        for part in pool.imap_unordered(read_part, [(path, s, s + step - 1) for s in range(0, size, step)]):
            for target, rows in zip((nodes, links, listings), part, strict=True):
                target += rows
    drop_unconfirmed(listings)
    frozen = {row[0] for row in listings if row[1] == "freeze"}
    used = {id_ for link in links for id_ in link[:2]}
    public, entities, aliases, facts = hide_people(sorted(nodes), frozen, used)
    companies = {e[0] for e in entities if e[2] == "company"}
    public_reason = lambda id_: id_ in companies or id_ in used  # people who own nothing here don't need their story told
    DATA.mkdir(exist_ok=True)
    write("entity", ["id", "name", "kind", "countries", "frozen"], entities)
    write("alias", ["entity", "name"], sorted(aliases))
    write("company", ["id", "registered", "closed", "lei", "ogrn"], facts)
    write("link", ["owner", "asset", "share", "exact", "since", "sources"], sorted(merge_links(links, public), key=lambda r: r[:2]))
    write(
        "listing",
        ["entity", "kind", "source", "measure", "regulation", "act", "since", "url", "entry", "reason"],
        sorted({(*r[:9], r[9] if public_reason(r[0]) else None) for r in listings if public.get(r[0]) == r[0]}, key=str),
    )


if __name__ == "__main__":
    main(sys.argv[1])
