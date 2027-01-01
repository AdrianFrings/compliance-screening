"""The EU's 50% rule. Plain arithmetic, no AI.

A company counts as owned when listed owners, or companies that already count as owned, hold 50% or
more of it together. Shares are never multiplied along the chain: 60% of a company that holds 60% of
another one passes the test twice (EU best practices of 3 July 2024, paragraph 63).
"""

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

HALF = Decimal(50)


@dataclass
class Result:
    status: str  # listed, owned, below, unknown, none, no_owners
    share: Decimal = Decimal(0)  # held by owners that count
    owners: list = field(default_factory=list)  # [(owner, share or None)] that count
    contradictory: bool = False  # recorded shares add up to clearly more than 100%


def counted_owners(links, frozen):
    """All companies that count as owned, with the round in which they were found."""
    owners_of, owned_by = defaultdict(dict), defaultdict(set)
    for owner, asset, share in links:
        if share is not None:
            owners_of[asset][owner] = Decimal(share)
            owned_by[owner].add(asset)
    found, fresh, steps = dict.fromkeys(frozen, 0), set(frozen), 0
    while fresh:
        steps += 1
        affected = {asset for owner in fresh for asset in owned_by[owner]} - found.keys()
        fresh = {a for a in affected if sum(s for o, s in owners_of[a].items() if o in found) >= HALF}
        found |= dict.fromkeys(fresh, steps)
    return found


def assess(company, links, frozen):
    """Apply the rule to one company, given the links above it."""
    if company in frozen:
        return Result("listed")
    counted = counted_owners(links, frozen)
    mine = [(owner, share) for owner, asset, share in links if asset == company]
    if not mine:
        return Result("no_owners")
    owners = sorted(((o, s) for o, s in mine if o in counted), key=lambda x: -(x[1] or 0))
    share = sum((Decimal(s) for _, s in owners if s is not None), Decimal(0))
    total = sum((Decimal(s) for _, s in mine if s is not None), Decimal(0))
    if company in counted:
        status = "owned"
    elif any(s is None for _, s in owners):
        status = "unknown"  # a listed owner is recorded, but not how much it holds
    else:
        status = "below" if share else "none"
    return Result(status, share, owners, total > 101)
