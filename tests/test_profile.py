"""Company facts: figures that can't be right, and how the rest is written."""

import pytest

from pipeline.summaries import wrong
from server.load import sensible
from server.profile import day, money, short
from server.verify import strange_names


@pytest.mark.parametrize("entry, kind, good", [
    ([16.258, "CNY", "2020"], "revenue", False),
    ([0.0, "EUR", "2023"], "revenue", False),
    ([2.909, None, "2025"], "staff", False),
    ([62000.0, None, "2023"], "staff", True),
    ([-2282243000.0, "203", "2018"], "profit", True),
    (None, "revenue", False),
])
def test_figures_that_cannot_be_right_are_left_out(entry, kind, good):
    assert bool(sensible(entry, kind)) == good


def test_koruna_has_its_code():
    assert sensible([599299000.0, "203", "2018"], "revenue") == [599299000.0, "CZK", "2018"]


def test_writing():
    assert short(807186000000) == "807.2 billion" and short(12000000) == "12 million" and short(690) == "690"
    assert money([333605938000000.0, "KRW", "2025"]) == "333.6 trillion KRW"
    assert day("1993-07-16") == "16 July 1993" and day("1993") == "1993"


@pytest.mark.parametrize("text, bad", [
    ("Acme makes rockets in Berlin and had 500 staff in 2020.", False),
    ("Acme makes rockets and had 700 staff.", True),
    ("Acme makes rockets and was founded by Erika Muster.", True),
    ("The company makes rockets in Paris.", True),
])
def test_shortened_texts_are_checked(text, bad):
    intro = "Acme is a German maker of rockets in Berlin, founded by Erika Muster. In 2020 it had 500 staff."
    assert bool(wrong(text, intro, ["Erika Muster"])) == bad


@pytest.mark.parametrize("text, odd", [
    ("UniCredit ist eine Bank mit Sitz in Mailand und bietet Kredite für Unternehmen an.", []),
    ("UniCredit ist eine Bank, und das Institut wird von Erika Muster geleitet.", ["Erika Muster"]),
    ("UniCredit is a bank. [1] Under the rules it is run by Erika.", ["Erika"]),
])
def test_unknown_names_in_two_languages(text, odd):
    assert strange_names(text, "UniCredit is an Italian bank in Milan. rules") == odd
