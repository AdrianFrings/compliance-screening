import random

import psycopg
import pytest
import yaml

from server.config import ROOT
from server.graph import frozen, owners
from server.ownership import assess, counted_owners

CASES = yaml.safe_load((ROOT / "cases/cases.yaml").read_text())


def look_up(db, company):
    links = [r[:3] for r in owners(db, company)]
    return assess(company, links, frozen(db, {company, *(x for link in links for x in link[:2])}))


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_prepared_cases(db, case):
    result = look_up(db, case["id"])
    assert result.status == case["data"]
    if "share" in case:
        assert float(result.share) == case["share"]


def test_one_company_gives_the_same_answer_as_the_full_calculation(db, world):
    """The page looks at one company and six steps. The full calculation sees everything."""
    links, listed = world
    full = {a for a, step in counted_owners(links, listed).items() if step}
    others = sorted({asset for _, asset, _ in links} - full - listed)
    for company in [*sorted(full), *random.Random(1).sample(others, 1500)]:
        assert (look_up(db, company).status == "owned") == (company in full), company


def test_nobody_unlisted_has_a_name(db):
    assert db.execute(
        "SELECT count(*) FROM entity WHERE kind <> 'company' AND NOT frozen AND name NOT IN ('Private person', 'Name withheld')"
    ).fetchone() == (0,)
    assert db.execute("SELECT count(*) FROM alias JOIN entity ON id = entity WHERE kind <> 'company' AND NOT frozen").fetchone() == (0,)
    assert db.execute("SELECT count(*) FROM entity WHERE kind <> 'company' AND NOT frozen AND id NOT LIKE 'private-%'").fetchone() == (0,)


def test_database_refuses_an_unlisted_name(db):
    with pytest.raises(psycopg.errors.CheckViolation), db.transaction():
        db.execute("INSERT INTO entity VALUES ('x', 'Ivan Example', 'Ivan Example', 'person', '', false)")
