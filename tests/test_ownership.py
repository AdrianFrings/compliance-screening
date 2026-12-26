from decimal import Decimal as D

import pytest

from server.ownership import assess, counted_owners


def status(company, *links, frozen=("L", "M")):
    return assess(company, [(o, a, None if s is None else D(str(s))) for o, a, s in links], set(frozen)).status


def test_listed_company_itself():
    assert status("L") == "listed"


@pytest.mark.parametrize(("share", "expected"), [(100, "owned"), (50, "owned"), (49.9999, "below"), (25, "below")])
def test_half_is_enough(share, expected):
    assert status("C", ("L", "C", share)) == expected


def test_two_listed_owners_are_added_up():
    assert status("C", ("L", "C", 30), ("M", "C", 25)) == "owned"  # the example in the EU best practices
    assert status("C", ("L", "C", 25), ("M", "C", 24.99)) == "below"


def test_unlisted_owners_dont_count():
    assert status("C", ("L", "C", 30), ("X", "C", 70)) == "below"
    assert status("C", ("X", "C", 100)) == "none"


def test_shares_are_not_multiplied_along_the_chain():
    # 60% x 60% x 60% is only 21.6%, but each step passes the test
    assert status("C", ("L", "A", 60), ("A", "B", 60), ("B", "C", 60)) == "owned"


def test_chain_breaks_below_half():
    assert status("C", ("L", "A", 49), ("A", "C", 100)) == "none"


def test_stakes_through_different_companies_are_added_up():
    links = [("L", "A", 100), ("M", "B", 80), ("A", "C", 20), ("B", "C", 30)]
    assert status("C", *links) == "owned"
    result = assess("C", [(o, a, D(s)) for o, a, s in links], {"L", "M"})
    assert result.share == 50 and [o for o, _ in result.owners] == ["B", "A"]


def test_circles_end():
    assert status("C", ("C", "D", 60), ("D", "C", 60)) == "none"
    assert status("C", ("C", "D", 60), ("D", "C", 40), ("L", "C", 10)) == "below"
    # D belongs to C, so its 40% count only once C counts by itself
    assert status("C", ("C", "D", 60), ("D", "C", 40), ("L", "C", 50)) == "owned"


def test_missing_information_is_not_an_all_clear():
    assert status("C") == "no_owners"
    assert status("C", ("L", "C", None)) == "unknown"
    assert status("C", ("L", "C", None), ("M", "C", 50)) == "owned"


def test_contradictory_shares_are_flagged():
    links = [("X", "C", D(100)), ("L", "C", D(40))]
    assert assess("C", links, {"L"}).contradictory
    assert not assess("C", links[:1], {"L"}).contradictory


def test_steps_are_counted():
    assert counted_owners([("L", "A", D(60)), ("A", "B", D(60))], {"L"}) == {"L": 0, "A": 1, "B": 2}
