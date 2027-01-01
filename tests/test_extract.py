from pipeline.extract import drop_unconfirmed, hide_people, is_current, merge_links, percent


def test_percentages():
    assert percent({"percentage": ["27,5 %"]}) == (27.5, True)
    assert percent({"percentage": ["25-100%"]}) == (25, False)
    assert percent({"percentage": ["0"]}) == (None, False)
    assert percent({"percentage": ["333"]}) == (None, False)
    assert percent({"role": ["Ownership of shares – 75% or more"]}) == (75, False)
    assert percent({"role": ["Ownership of shares - More than 25% but not more than 50%"]}) == (25.01, False)
    assert percent({"role": ["Ownership of voting rights - 75% or more"]}) == (None, False)


def test_old_links_are_left_out():
    assert is_current({})
    assert is_current({"startDate": ["2020-01-01"], "endDate": ["2030-01-01"]})
    assert not is_current({"endDate": ["2025-10-29"]})
    assert not is_current({"startDate": ["2027-01-01"]})


def test_unlisted_people_lose_name_and_id():
    nodes = [
        (*n, ["1990-01-01", "", "", ""]) for n in [
        ("ru-inn-123456789012", "Person", "Ivan Example", ["Ivan Example"], "ru"),
        ("ua-1", "LegalEntity", "Приклад Іван Іванович", [], ""),
        ("ua-2", "LegalEntity", 'ТОВ "ПРИКЛАД"', [], "ua"),
        ("ip-1", "Company", "ИП Пример Иван", [], "ru"),
        ("Q1", "Person", "Listed Person", ["L. Person"], "ru"),
        ("unused", "Person", "Nobody", [], ""),
    ]]
    public, entities, aliases, companies = hide_people(nodes, {"Q1"}, {n[0] for n in nodes} - {"unused"})
    shown = str(entities) + str(aliases) + str(companies)
    for secret in ("Ivan", "123456789012", "Іван", "Пример", "Nobody", "ua-1", "ip-1"):
        assert secret not in shown
    assert 'ТОВ "ПРИКЛАД"' in shown and "Listed Person" in shown and "L. Person" in shown
    assert "unused" not in public


def test_same_link_from_two_sources_counts_once():
    links = [["a", "b", 31.06, True, "2005", "x"], ["a", "b", 31.06, True, "2000", "y"], ["a", "b", None, False, None, "z"]]
    assert merge_links(links, {"a": "a", "b": "b"}) == [["a", "b", 31.06, True, "2005", "x,y,z"]]


def test_old_freeze_missing_from_the_official_list_is_not_used():
    row = lambda id_, source, since: [id_, "freeze", source, "", "", "", since, ""]
    rows = [
        row("old", "EU Official Journal", "2023-06-23"),
        row("new", "EU Official Journal", "2026-12-17"),
        row("both", "EU Official Journal", "2022-02-23"),
        row("both", "EU consolidated list", "2022-02-23"),
    ]
    drop_unconfirmed(rows)
    assert [r[1] for r in rows] == ["unconfirmed", "freeze", "freeze", "freeze"]
