"""What is known about a company apart from its owners: business, size, and what it holds itself."""

from datetime import date

from server import names, search
from server.config import SNAPSHOT

WIKIDATA = "https://www.wikidata.org/wiki/"


def short(amount):
    """807186000000 -> 807.2 billion"""
    for size, word in ((1e12, "trillion"), (1e9, "billion"), (1e6, "million")):
        if abs(amount) >= size:
            return f"{amount / size:.1f}".removesuffix(".0") + f" {word}"
    return f"{amount:,.0f}"


def day(iso):
    """2004-05-17 -> 17 May 2004. Some registers only know the year or month."""
    try:
        d = date.fromisoformat(iso)
        return f"{d.day} {d:%B %Y}"
    except ValueError:
        return iso


def money(entry):
    amount, currency, _ = entry
    return f"{short(amount)} {currency}"


async def profiles(ids):
    return {r["entity"]: r for r in await search.rows("SELECT * FROM company WHERE entity = ANY(%s)", (list(ids),))}


async def holdings(id_, limit=12):
    """The companies this one owns shares in. Never for people who aren't listed: their business is nobody's business."""
    if id_.startswith("private-"):
        return [], 0
    found = await search.rows(
        """SELECT e.id, e.label, e.countries, e.frozen, l.share, l.exact, c.facts->>'about' AS about, c.facts->'industry' AS industry, count(*) OVER () AS total
           FROM link l JOIN entity e ON e.id = l.asset LEFT JOIN company c ON c.entity = e.id
           WHERE l.owner = %s AND e.kind = 'company' ORDER BY (c.facts->'wikidata') IS NULL, l.share DESC NULLS LAST, e.label LIMIT %s""", (id_, limit))
    return found, found[0]["total"] if found else 0


def facts(row):
    """(name, text, year) for everything known, in the order people ask for it."""
    f = row["facts"]
    out = []
    if f.get("industry"):
        out.append(("Industry", ", ".join(f["industry"][:4]), None))
    if f.get("products"):
        out.append(("Products", ", ".join(f["products"][:5]), None))
    if f.get("revenue"):
        out.append(("Revenue", money(f["revenue"]), f["revenue"][2]))
    if f.get("profit"):
        out.append(("Profit" if f["profit"][0] >= 0 else "Loss", money([abs(f["profit"][0]), *f["profit"][1:]]), f["profit"][2]))
    if f.get("assets"):
        out.append(("Total assets", money(f["assets"]), f["assets"][2]))
    if f.get("staff"):
        out.append(("Employees", f"{f['staff'][0]:,.0f}", f["staff"][2]))
    if f.get("seat"):
        out.append(("Head office", ", ".join(f["seat"]), None))
    if f.get("parent"):
        out.append(("Parent company", ", ".join(f["parent"][:2]), None))
    if f.get("founded"):
        out.append(("Founded", f["founded"], None))
    elif row["registered"]:
        out.append(("Registered", day(row["registered"]), None))
    if row["closed"] and row["closed"] <= SNAPSHOT.isoformat():
        out.append(("Closed, according to a register", day(row["closed"]), None))
    return out


def add_sources(sources, id_, label, row, held, total):
    """Give the AI everything known about one company. Returns the numbered text."""
    day = f"OpenSanctions collection of {SNAPSHOT.day} {SNAPSHOT:%B %Y}"
    parts = []
    f = row["facts"] if row else {}
    if f.get("summary"):
        parts.append(sources.add(f"w:{id_}", f"{label} on Wikipedia", "", f["summary"], "web", f["page"], "Wikipedia, shortened by the AI, without names of people"))
    if row and (lines := [f"{name}{f' in {year}' if year else ''}: {text}." for name, text, year in facts(row)]):
        about = [f"{label}: {f['about']}."] if f.get("about") else []
        wiki = bool(f.get("wikidata"))
        parts.append(sources.add(f"p:{id_}", f"Company facts for {label}", "", "\n".join(about + lines), "web" if wiki else "data", WIKIDATA + f["wikidata"] if wiki else None, "Wikidata" if wiki else day))
    if held:
        lines = [f"{h['label']} ({names.countries(h['countries'])}{', on the EU asset-freeze list' if h['frozen'] else ''}{', ' + h['about'] if h['about'] else ''}{', industry: ' + ', '.join(h['industry'][:3]) if h['industry'] else ''}): "
                 + (f"{'at least ' if not h['exact'] else ''}{float(h['share']):g}%" if h["share"] else "share not recorded") for h in held]
        more = f"\nThese are {len(held)} of the {total}." if total > len(held) else ""
        parts.append(sources.add(f"h:{id_}", f"Companies {label} holds shares in", "", f"The data records {total} companies in which {label} holds shares directly.\n" + "\n".join(lines) + more, "data", None, day))
    return "\n\n".join(parts) or f"No business facts about {label} are recorded."


async def tell(sources, ids_labels):
    known = await profiles([i for i, _ in ids_labels])
    return "\n\n".join([add_sources(sources, i, label, known.get(i), *await holdings(i)) for i, label in ids_labels])


async def card(id_):
    """The same for the page."""
    row, (held, total) = (await profiles([id_])).get(id_), await holdings(id_, 8)
    f = row["facts"] if row else {}
    return {"about": f.get("about"), "summary": f.get("summary"), "page": f.get("page"), "wikidata": f.get("wikidata") and WIKIDATA + f["wikidata"],
            "facts": [{"name": n, "text": t, "year": y} for n, t, y in facts(row)] if row else [],
            "holds": [{"id": h["id"], "label": h["label"], "share": f"{float(h['share']):g}%" if h["share"] else None} for h in held], "holds_total": total}
