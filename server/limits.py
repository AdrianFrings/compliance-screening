"""Spending limits per visitor, per address and per day. Stores amounts only, never questions."""

import hashlib
import hmac
import ipaddress
import secrets
import time
from collections import defaultdict, deque

from server import config, search

FOREVER = "2026-01-01"  # visitors have one total, not one per day
_recent = defaultdict(deque)


def too_fast(who):
    now, times = time.monotonic(), _recent[who]
    while times and now - times[0] > 60:
        times.popleft()
    if len(_recent) > 5000:
        for k in [k for k, v in _recent.items() if not v or now - v[-1] > 60]:
            del _recent[k]
    if len(times) >= config.QUESTIONS_PER_MINUTE:
        return True
    times.append(now)
    return False


def network(address):
    """One home connection has a whole /64 of IPv6 addresses, so these count as one."""
    try:
        ip = ipaddress.ip_address(address)
    except ValueError:
        return address
    return str(ipaddress.ip_network((ip, 64), strict=False)) if ip.version == 6 else address


async def address_key(address):
    """A hash that changes every day. Yesterday's salt is deleted, so old hashes can't be traced back."""
    address = network(address)
    async with search.pool.connection() as db:
        await db.execute("DELETE FROM daily_salt WHERE day < current_date")
        await db.execute("DELETE FROM spending WHERE day < current_date - 1 AND who LIKE 'a:%'")
        await db.execute("INSERT INTO daily_salt VALUES (current_date, %s) ON CONFLICT DO NOTHING", (secrets.token_hex(32),))
        salt = (await (await db.execute("SELECT salt FROM daily_salt WHERE day = current_date")).fetchone())["salt"]
    return "a:" + hmac.new(salt.encode(), address.encode(), hashlib.sha256).hexdigest()[:32]


def _accounts(visitor, address):
    return [(f"v:{visitor}", True, config.VISITOR_LIMIT_USD), (address, False, config.ADDRESS_LIMIT_USD), ("all", False, config.DAILY_LIMIT_USD)]


async def reserve(visitor, address):
    """Hold back RESERVE_USD in every account, or return which limit is reached."""
    async with search.pool.connection() as db, db.transaction():
        for who, total, limit in _accounts(visitor, address):
            day = FOREVER if total else None
            row = await (await db.execute(
                """INSERT INTO spending VALUES (%(who)s, COALESCE(%(day)s::date, current_date), %(r)s)
                   ON CONFLICT (who, day) DO UPDATE SET usd = spending.usd + %(r)s RETURNING usd""",
                {"who": who, "day": day, "r": config.RESERVE_USD})).fetchone()
            if row["usd"] > limit + 1e-9:
                raise Reached("day" if who == "all" else "visitor")


class Reached(Exception):
    pass


async def settle(visitor, address, cost):
    """Replace the held amount by the real cost."""
    async with search.pool.connection() as db, db.transaction():
        for who, total, _ in _accounts(visitor, address):
            await db.execute("UPDATE spending SET usd = GREATEST(0, usd + %s) WHERE who = %s AND day = COALESCE(%s::date, current_date)",
                             (cost - config.RESERVE_USD, who, FOREVER if total else None))


async def day_is_used_up():
    async with search.pool.connection() as db:
        row = await (await db.execute("SELECT usd FROM spending WHERE who = 'all' AND day = current_date")).fetchone()
    return bool(row) and row["usd"] + config.RESERVE_USD > config.DAILY_LIMIT_USD
