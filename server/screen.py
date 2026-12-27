"""Screens one company with plain code: who owns it, what counts, what the page draws. No AI."""

from dataclasses import dataclass, field
from functools import cached_property

import yaml

from server import names, search
from server.config import ROOT, SNAPSHOT
from server.ownership import Result, assess, counted_owners

CASES = yaml.safe_load((ROOT / "cases/cases.yaml").read_text())
CASE_OF = {c["id"]: c for c in CASES}
NOTES = yaml.safe_load((ROOT / "cases/notes.yaml").read_text())
ON_LINK = {(n["link"]["owner"], n["link"]["asset"]): {"text": n["link"]["text"], "source": n["title"]} for n in NOTES if "link" in n}
MAX_NODES = 12
MAX_ROW = 5


@dataclass
class Screening:
    id: str
    entities: dict
    links: list
    result: Result
    counted: dict  # every company above that counts as listed or owned, with its round
    lists: list = field(default_factory=list)  # the company's own listings

    def label(self, id_):
        return self.entities[id_]["label"]

    @property
    def name(self):
        return self.label(self.id)

    @cached_property
    def path(self):
        """Every owner whose stake carries through to the company. A listed owner with 10% of a grandparent isn't one."""
        found, fresh = {self.id}, {self.id}
        while fresh:
            fresh = {r["owner"] for r in self.links if r["asset"] in fresh and r["owner"] in self.counted} - found
            found |= fresh
        return found

    @property
    def deciding(self):
        return [i for i in self.path if self.entities[i]["frozen"]]

    @property
    def aside(self):
        """Listed owners further up whose stake does not carry through."""
        return [r for r in self.links if self.entities[r["owner"]]["frozen"] and r["owner"] not in self.path]

    @property
    def regulations(self):
        """The regulations under which the deciding owners are listed."""
        return list(dict.fromkeys(x["regulation"] for i in self.deciding for x in self.entities[i].get("listings", []) if x["kind"] == "freeze" and x["source"] == "EU Official Journal"))


async def screen(company):
    links, entities = await search.above(company)
    if company not in entities or entities[company]["kind"] != "company" and not entities[company]["frozen"]:
        return None
    # The register sometimes files the same company twice and names one as "owner" of the other.
    # And one Russian "owner" is not an owner at all but a presidential decree.
    links = [r for r in links if entities[r["owner"]]["label"].lower() != entities[r["asset"]]["label"].lower() and not entities[r["owner"]]["name"].startswith("УКАЗ ")]
    frozen = {i for i, e in entities.items() if e["frozen"]}
    plain = [(r["owner"], r["asset"], r["share"]) for r in links]
    reached = {company} | {r["owner"] for r in links}
    counted = {i: n for i, n in counted_owners(plain, frozen).items() if i in reached}
    return Screening(company, entities, links, assess(company, plain, frozen), counted, entities[company].get("listings", []))


def pct(share):
    return f"{float(share):.2f}".rstrip("0").rstrip(".") + "%"


# ---------- for the page ----------

async def graph(s):
    """The part of the network worth drawing: the path to listed owners first, then the largest owners, in tidy rows."""
    level, shown, row = {s.id: 0}, [], {0: 1}
    for r in sorted(s.links, key=lambda r: (r["owner"] not in s.path, r["step"], -(r["share"] or 0))):
        if r["asset"] not in level:
            continue
        if r["owner"] not in level:
            n = level[r["asset"]] + 1
            if row.get(n, 0) >= MAX_ROW or len(level) >= MAX_NODES or (n > 2 and r["owner"] not in s.path and (r["owner"], r["asset"]) not in ON_LINK):
                continue
            level[r["owner"]], row[n] = n, row.get(n, 0) + 1
        shown.append(r)
    # The faded surroundings: what else these owners hold.
    others = {r["owner"]: r for r in await search.rows(
        """SELECT l.owner, count(*) AS total, (array_agg(e.label ORDER BY l.share DESC NULLS LAST, e.label))[1:6] AS names
           FROM link l JOIN entity e ON e.id = l.asset WHERE l.owner = ANY(%s) AND NOT l.asset = ANY(%s) AND e.kind = 'company' GROUP BY l.owner""",
        ([i for i in level if i != s.id and not i.startswith("private-")], list(level)))}
    nodes = []
    for i, n in level.items():
        e = s.entities[i]
        nodes.append({"id": i, "level": n, "label": e["label"], "name": e["name"], "kind": e["kind"], "countries": e["countries"].split(",") if e["countries"] else [],
                      "listed": e["frozen"], "counts": i in s.path, "since": next((x["since"] for x in e.get("listings", []) if x["kind"] == "freeze"), None),
                      "others": others[i]["total"] if i in others else 0, "sample": others[i]["names"] if i in others else []})
    links = [{"owner": r["owner"], "asset": r["asset"], "share": pct(r["share"]) if r["share"] else None, "at_least": bool(r["share"]) and not r["exact"], "since": r["since"],
              "counts": r["owner"] in s.path and r["asset"] in s.path, "note": ON_LINK.get((r["owner"], r["asset"]))} for r in shown]
    return {"nodes": nodes, "links": links, "hidden": len({r["owner"] for r in s.links} - level.keys())}


def owners_step(s):
    ids = {r["owner"] for r in s.links}
    return {"links": len(s.links), "owners": len(ids), "levels": max((r["step"] for r in s.links), default=0), "listed": [s.label(i) for i in ids if s.entities[i]["frozen"]]}


def shares_step(s):
    r = s.result
    return {"status": r.status, "share": pct(r.share), "limit": "50%", "text": explain(s)[len([i for i in s.path if i != s.id and not s.entities[i]["frozen"]])],
            "parts": [{"name": s.label(o), "share": pct(x) if x else None, "listed": s.entities[o]["frozen"]} for o, x in r.owners]}


# ---------- for the AI ----------

def explain(s):
    """The calculation in words."""
    r, out = s.result, []
    for id_, step in sorted(s.counted.items(), key=lambda x: x[1]):
        if step and id_ != s.id and id_ in s.path:
            holders = [f"{s.label(x['owner'])} {pct(x['share'])}" for x in s.links if x["asset"] == id_ and x["owner"] in s.counted and x["share"]]
            out.append(f"{s.label(id_)} counts as owned by listed owners ({' + '.join(holders)}).")
    mine = " + ".join(f"{s.label(o)} {pct(x) if x else 'share unknown'}" for o, x in r.owners)
    out.append({
        "listed": f"{s.name} itself is on the EU asset-freeze list.",
        "owned": f"{mine} = {pct(r.share)}. That reaches 50%, so {s.name} counts as owned by listed owners.",
        "below": f"{mine} = {pct(r.share)}. That is below 50%, so {s.name} does not count as owned. Control still has to be checked.",
        "unknown": f"Listed owners are recorded ({mine}), but the data gives no percentage. The rule can't be applied with the data alone.",
        "none": f"None of the recorded owners of {s.name} is listed or counts as owned by listed owners.",
        "no_owners": f"The data has no owners for {s.name}. That is not an all-clear.",
    }[r.status])
    out += [f"{s.label(x['owner'])} is listed and holds {pct(x['share'])} of {s.label(x['asset'])}. That stake is too small to carry through to {s.name}." for x in s.aside if x["share"]][:3]
    if r.contradictory:
        out.append("The recorded shares add up to more than 100%, so at least one entry is outdated or wrong.")
    return out


def standing(e):
    """What the AI is told about an owner: country, and whether, since when and under which regulation it is listed."""
    rules = dict.fromkeys(f"Regulation {x['regulation']} since {x['since']}" for x in e.get("listings", []) if x["kind"] == "freeze" and x["regulation"])
    listed = "on the EU asset-freeze list" + (f" under {' and '.join(rules)}" if rules else "") if e["frozen"] else "not on the EU asset-freeze list"
    return f"{names.countries(e['countries'])}, {listed}" if e["countries"] and e["kind"] == "company" and e["countries"].count(",") < 2 else listed


def owners_text(s, limit=40):
    lines, told = [], set()
    for r in s.links[:limit]:
        o, a = s.entities[r["owner"]], s.entities[r["asset"]]
        share = f"{'at least ' if not r['exact'] else ''}{pct(r['share'])}" if r["share"] else "a share that isn't recorded"
        mark = "" if o["id"] in told else f" ({standing(o)})"
        told.add(o["id"])
        lines.append(f"{o['label']}{mark} holds {share} of {a['label']}" + (f", since {r['since']}" if r["since"] else "") + ".")
    if not lines:
        lines = ["No owners are recorded."]
    if len(s.links) > limit:
        lines.append(f"{len(s.links) - limit} more links are not shown.")
    return "\n".join(lines)


def listing_text(s):
    e = s.entities[s.id]
    if not e.get("listings"):
        return f"{s.name} is not on the EU asset-freeze list and not in the EU's other restriction lists in the data of {SNAPSHOT}."
    kinds = {"freeze": "asset freeze", "suspended": "asset freeze, suspended at the moment", "unconfirmed": "old asset freeze that no longer appears on the EU's list"}
    seen = dict.fromkeys(f"{kinds.get(x['kind'], x['measure'])}, Regulation {x['regulation']}, since {x['since']}" for x in e["listings"] if x["regulation"])
    return f"{s.name} appears in the EU's lists: " + "; ".join(seen) + "."


def allowed(s):
    """The conclusions the assistant may draw. The code decides this, not the AI."""
    noted = any(s.id in n["about"] for n in NOTES)
    if s.entities[s.id].get("listings") and any(x["kind"] == "suspended" for x in s.lists):
        return ["look_closer"]
    return {
        "listed": ["blocked"],
        "owned": ["blocked", "look_closer"],
        "below": ["look_closer", "blocked"] if noted else ["look_closer"],
        "unknown": ["look_closer", "blocked"] if noted else ["look_closer"],
        "none": ["no_match", "look_closer"],
        "no_owners": ["look_closer"],
    }[s.result.status]
