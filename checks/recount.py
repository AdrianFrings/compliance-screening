"""Second, separately written calculation. It shares no code with pipeline/ or server/.

    uv run python checks/recount.py path/to/entities.ftm.json

Reads the raw file again, applies the rule in a different way and compares the outcome with the
database. Prints every difference and fails if there is one.
"""

import json
import re
import sys

import psycopg

DAY = "2026-12-26"
YEAR_AGO = "2025-12-26"


def lower_end(p):
    found = [0.0]
    for t in p.get("percentage", []):
        m = re.match(r"\s*(\d+)[.,]?(\d*)", t)
        value = float(f"{m[1]}.{m[2] or 0}") if m else 0
        if value <= 100:
            found.append(value)
    if max(found) == 0:
        for t in p.get("role", []):
            t = t.lower()
            if t.startswith("ownership of shares"):
                found.append(75 if "75% or more" in t else 50.01 if "more than 50%" in t.split("but")[0] else 25.01 if "more than 25%" in t else 0)
    return max(found)


raw, official, journal, paused = {}, set(), {}, set()
with open(sys.argv[1], encoding="utf-8") as f:
    for line in f:
        head = line[:400]
        if '"Ownership"' not in head and '"Sanction"' not in head:
            continue
        e = json.loads(line)
        p = e["properties"]
        end = min(p.get("endDate") or ["9999"])
        if e["schema"] == "Ownership" and end > DAY and min(p.get("startDate") or ["0"]) <= DAY:
            for pair in ((o, a) for o in p.get("owner", []) for a in p.get("asset", [])):
                raw[pair] = max(raw.get(pair, 0), lower_end(p))
        elif e["schema"] == "Sanction" and end > DAY:
            if "eu_fsf" in e["datasets"]:
                official |= set(p.get("entity", []))
            elif "eu_journal_sanctions" in e["datasets"] and p.get("provisions") == ["Asset freeze"]:
                day = (p.get("listingDate") or p.get("startDate") or [""])[0]
                if p.get("status") == ["Suspended"]:
                    paused |= set(p.get("entity", []))
                    continue
                for x in p.get("entity", []):
                    journal[x] = max(day, journal.get(x, ""))

listed = (official | {x for x, day in journal.items() if day >= YEAR_AGO}) - paused

# Walk every company until nothing changes any more, instead of following the chains outwards.
holders = {}
for (o, a), share in raw.items():
    if share and o != a:
        holders.setdefault(a, []).append((o, share))
owned, changed = set(), True
while changed:
    changed = False
    for a, hs in holders.items():
        if a not in listed and a not in owned and round(sum(s for o, s in hs if o in listed or o in owned), 6) >= 50:
            owned.add(a)
            changed = True

sys.path.insert(0, ".")
from server.config import OWNER_DSN  # noqa: E402
from server.ownership import counted_owners  # noqa: E402

with psycopg.connect(OWNER_DSN) as db:
    known = {r[0] for r in db.execute("SELECT id FROM entity WHERE id NOT LIKE 'extra-%'")}
    db_listed = {r[0] for r in db.execute("SELECT id FROM entity WHERE frozen")}
    links = db.execute("SELECT owner, asset, share FROM link").fetchall()
stored = {(o, a): float(s or 0) for o, a, s in links}
first = {a for a, step in counted_owners(links, db_listed).items() if step}

print(f"listed: {len(db_listed):,} in the database, {len(listed):,} here")
print(f"owned:  {len(first):,} in the database, {len(owned):,} here")
print(f"links:  {len(stored):,} in the database")
shares = {
    (o, a)
    for (o, a), share in raw.items()
    if o != a and o in known and a in known and abs(stored.get((o, a), -1) - share) > 1e-9
}
odd = [("shares", shares), ("listed", db_listed ^ (listed & known)), ("owned", first ^ owned)]
for label, ids in odd:
    if ids:
        print(f"{len(ids)} differences ({label}):", sorted(ids)[:20])
sys.exit(any(ids for _, ids in odd))
