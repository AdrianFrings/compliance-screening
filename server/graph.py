"""Read one company's owners from Postgres."""

from server.config import MAX_STEPS

OWNERS = """
WITH RECURSIVE up AS (
    SELECT %(id)s::text AS id, 0 AS step
  UNION
    SELECT l.owner, up.step + 1
    FROM up JOIN link l ON l.asset = up.id JOIN entity e ON e.id = up.id
    WHERE up.step < %(steps)s AND NOT e.frozen      -- no need to look behind a listed owner
)
SELECT l.owner, l.asset, l.share, l.exact, l.since, l.sources, min(up.step) + 1 AS step
FROM up JOIN link l ON l.asset = up.id JOIN entity e ON e.id = up.id
WHERE up.step < %(steps)s AND NOT e.frozen
GROUP BY l.owner, l.asset
ORDER BY step, l.asset, l.share DESC NULLS LAST
"""


def owners(db, company, steps=MAX_STEPS):
    """Every link above a company: (owner, asset, share, exact, since, sources, step)."""
    return db.execute(OWNERS, {"id": company, "steps": steps}).fetchall()


def frozen(db, ids):
    return {r[0] for r in db.execute("SELECT id FROM entity WHERE frozen AND id = ANY(%s)", (list(ids),))}
