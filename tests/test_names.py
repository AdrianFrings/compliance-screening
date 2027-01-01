import pytest

from server.names import countries, display, key, likeness, plain, spellings


@pytest.mark.parametrize("name", ["АО «АЛЬФА-БАНК»", "Alfa-Bank JSC", "ALFA BANK", 'Акционерное общество "Альфа-Банк"', "Joint Stock Company Alfa-Bank"])
def test_spellings_of_one_bank(name):
    assert plain(name) == "alfa bank"


def test_sounds():
    assert key("Alpha Bank") == key("Alfa Bank")
    assert key("Yuzhuralzoloto") == key("Южуралзолото")
    assert key("Malofeyev") == key("Малофеев")


def test_similar_is_not_the_same():
    assert likeness("Alpha Bank", "Alpha Bank S.A.") == 1 > likeness("Alpha Bank", "Alfa-Bank")


def test_a_name_made_of_legal_forms_survives():
    assert plain("AG SE") and plain("The Company Limited")


@pytest.mark.parametrize(("caption", "names", "shown"), [
    ('ОБЩЕСТВО С ОГРАНИЧЕННОЙ ОТВЕТСТВЕННОСТЬЮ "ПЕГАС"', [], "Pegas LLC"),
    ("GAZPROM MEDIA HOLDING", [], "Gazprom Media Holding"),
    ("ООО «Ромашка»", ["Romashka Ltd"], "Romashka Ltd"),
    ("Uniper SE", [], "Uniper SE"),
    ("Joint Stock Company Channel One Russia", [], "Channel One Russia JSC"),
])
def test_display(caption, names, shown):
    assert display(caption, names) == shown



def test_false_listing():
    from server.verify import false_listing

    assert false_listing("Remondis is listed. [1]", ["Remondis"]) == ["Remondis"]
    assert false_listing("VTB, which is on the list, holds 20%. None of the owners of ZF AG is listed.", ["ZF AG"]) == []


def test_countries_are_written_out():
    assert countries("ae,ru") == "United Arab Emirates and Russia"
    assert countries("ru") == "Russia" and countries("") == countries(None) == "country unknown"


def test_countries_in_company_names():
    assert "rosneft deutschland" in spellings("Rosneft Germany") and "vtb bank germany" in spellings("VTB Bank Deutschland AG")
    assert spellings("Germany Trade") == ["Germany Trade"]  # only behind a name
