"""The web server with the real database and a fake AI."""

import gzip
import json
import re

import pytest
from fastapi.testclient import TestClient

from server import ai, assistant, config, limits, screen, search
from server.main import app

NAA, MTS, ROSNEFT, ZF = "ru-inn-7731320369", "NK-hhaaQyrQs6VrarNdyxBGqa", "NK-KxcncJ3f4EHhkCD8NdLPBm", "NK-8LhJSkZv4zgjehBUuTfGWD"


@pytest.fixture(scope="module")
def web(db):
    with TestClient(app) as client:
        yield client


@pytest.fixture
def fake(monkeypatch, db, web):
    """Set the AI's next replies. A reply is (tool, arguments) or an exception."""
    replies, seen = [], []

    async def chat(messages, tools, *_, usage=None):
        if tools[0]["function"]["name"] == "pick":  # without a pick the order of the search stays
            raise ai.AIError("no network in tests")
        seen.append([*messages])
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return {"role": "assistant", "content": "", "tool_calls": [{"id": f"t{len(seen)}", "function": {"name": reply[0], "arguments": json.dumps(reply[1])}}]}, 0.001

    async def embed(*_):
        raise ai.AIError("no network in tests")

    monkeypatch.setattr(ai, "chat", chat)
    monkeypatch.setattr(ai, "embed", embed)
    monkeypatch.setattr(config, "EMBED_FOLDER", "")
    monkeypatch.setattr(config, "API_KEY", "test")
    recorded, app.state.recorded = app.state.recorded, {}
    limits._recent.clear()
    before = db.execute("SELECT who, day, usd FROM spending").fetchall()
    db.commit()
    yield replies, seen
    app.state.recorded = recorded
    db.execute("DELETE FROM spending")  # the tests leave the counters as they were
    with db.cursor() as c:
        c.executemany("INSERT INTO spending VALUES (%s, %s, %s)", before)
    db.commit()


def plan(company="", *needs, rule=""):
    return "plan", {"companies": company if isinstance(company, list) else [company] if company else [], "needs": list(needs), "rule_query": rule}


def ask(web, company, question=None):
    web.cookies.clear()
    r = web.post("/api/ask", json={"company": company, "question": question})
    assert r.status_code == 200
    events = [(re.search(r"event: (\w+)", e)[1], json.loads(e.split("data: ", 1)[1])) for e in r.text.split("\n\n") if e]
    assert [k for k, _ in events].count("answer") == 1 and events[-1][0] == "answer"
    ask.opened = [d for k, d in events if k == "company"]
    return [d for k, d in events if k == "step" and d["done"]], events[-1][1]


def good(verdict="no_match", point="The Zeppelin Foundation holds 93.8% of ZF Friedrichshafen AG. [1]"):
    return "give_findings", {"verdict": verdict, "headline": "No listed owner was found.", "points": [point, "Nothing in the data points to a listed owner. [2]"], "next_step": ""}


def test_findings(web, fake):
    fake[0].append(good())
    steps, a = ask(web, ZF)
    assert a["outcome"] == "findings" and a["verdict"] == "no_match" and len(a["sources"]) == 2
    assert [s["kind"] for s in steps] == ["shares", "facts", "search", "ai", "check"]
    assert "_seen" not in a


@pytest.mark.parametrize("bad, complaint", [
    (good(point="The Zeppelin Foundation holds 94.7% of the company. [1]"), "94.7"),
    (good(point="The Zeppelin Foundation holds 93.8% of the company."), "source number"),
    (good(point="The Zeppelin Foundation holds 93.8% of the company. [99]"), "do not exist"),
    (good(point="The Zeppelin Foundation is listed. [1]"), "Not on the asset-freeze list"),
    (good(point="The owner is Zeppelin and also Gigantia. [1]"), "Gigantia"),
    (good("blocked"), "doesn't fit"),
])
def test_wrong_drafts_go_back(web, fake, bad, complaint):
    fake[0].extend([bad, good()])
    steps, a = ask(web, ZF)
    checks = [s["data"] for s in steps if s["kind"] == "check"]
    assert [c["passed"] for c in checks] == [False, True] and complaint in " ".join(checks[0]["problems"])
    assert a["outcome"] == "findings"
    assert "Rejected by the check" in fake[1][1][-1]["content"]


def test_a_draft_that_never_passes_is_not_shown(web, fake):
    fake[0].extend([good("blocked")] * 3)
    _, a = ask(web, ZF)
    assert a["outcome"] == "unconfirmed" and "frozen" not in a["text"]


def test_ai_failure_ends_the_stream(web, fake):
    fake[0].append(ai.AIError("503"))
    assert ask(web, ZF)[1]["outcome"] == "error"


def test_a_question_finds_its_company(web, fake):
    fake[0].extend([plan("MTS", "business"), ("give_answer", {"outcome": "answer", "text": "MTS offers mobile services. [3]"})])
    steps, a = ask(web, None, "What does MTS do?")
    assert ask.opened == [MTS] and a["outcome"] == "answer" and a["sources"][0]["kind"] == "web"
    assert [s["kind"] for s in steps] == ["read", "match", "owners", "facts", "ai", "check"]  # no rules, nobody asked for them
    assert [s["n"] for s in steps] == [1, 2, 3, 4, 5, 6]
    assert "Revenue in 20" in fake[1][1][1]["content"]


def test_a_question_about_the_rules_needs_no_company(web, fake):
    fake[0].extend([plan("", "sanctions", rule="definition of owning: 50 % or more"), ("give_answer", {"outcome": "answer", "text": "It needs 50% or more. [1]"})])
    steps, a = ask(web, None, "When does a company count as owned?")
    assert ask.opened == [] and [s["kind"] for s in steps][:2] == ["read", "search"]


def test_question_about_the_company_on_the_screen(web, fake):
    fake[0].extend([plan("ZF Friedrichshafen AG", "owners", "sanctions", rule="owned"), ("give_answer", {"outcome": "not_found", "text": "The data doesn't say."})])
    steps, _ = ask(web, ZF, "Is it frozen?")
    assert [s["kind"] for s in steps] == ["read", "owners", "facts", "shares", "search", "ai", "check"]


def test_question_about_another_company(web, fake):
    fake[0].extend([plan("Sberbank of Russia", "sanctions"), ("look_up_company", {"name": "Lukoil", "why": "To compare."}), ("give_answer", {"outcome": "answer", "text": "Nothing here."}), ("give_answer", {"outcome": "not_found", "text": "The data doesn't say."})])
    steps, a = ask(web, ZF, "Is Sberbank on the list?")
    assert ask.opened == [] and next(s for s in steps if s["kind"] == "match")["data"]["hits"][0]["listed"]
    assert next(s for s in steps if s["kind"] == "ai")["data"]["why"] == ["To compare."]
    assert a["outcome"] == "not_found"


def test_a_comparison_collects_both_companies(web, fake):
    fake[0].extend([plan(["Bayer", "BASF"], "business"), ("give_answer", {"outcome": "not_found", "text": "The data doesn't say."})])
    _, reply = ask(web, None, "Which is older, Bayer or BASF?")
    assert reply["outcome"] == "not_found"
    material = fake[1][1][-1]["content"]
    assert "Founded: 1863" in material and "Founded: 1865" in material


def test_a_real_question_is_not_turned_away(web, fake):
    """The AI said "off topic" although its own plan needs the sanctions rules: it gets one second chance."""
    fake[0].extend([plan("", "sanctions", rule="report a violation"), ("give_answer", {"outcome": "off_topic", "text": "I only answer other questions."}), ("give_answer", {"outcome": "answer", "text": "There is a tool for it. [1]"})])
    steps, a = ask(web, None, "Where can I report a breach?")
    assert a["outcome"] == "answer" and "may belong here" in fake[1][2][-1]["content"]
    fake[0].extend([plan(""), ("give_answer", {"outcome": "off_topic", "text": "I only answer other questions."})])
    assert ask(web, None, "How do I bake bread?")[1]["outcome"] == "not_found"


def test_the_ai_learns_where_owners_are_and_how_they_are_listed(web, fake):
    fake[0].extend([plan("Jam Petrochemical", "owners"), ("give_answer", {"outcome": "not_found", "text": "The data doesn't say."})])
    ask(web, None, "Who owns Jam Petrochemical?")
    assert re.search(r"Ministry of Petroleum \(Iran, on the EU asset-freeze list under Regulation 267/2012 since \d{4}", fake[1][1][-1]["content"])


def test_the_first_word_must_fit_the_calculation(web, fake):
    fake[0].extend([plan(["RT-Fotonika", "Shvabe"], "sanctions", rule="owned"), ("give_answer", {"outcome": "answer", "text": "Yes. Shvabe JSC holds 49% of RT-Fotonika. [1]"}), ("give_answer", {"outcome": "answer", "text": "Not by ownership. Shvabe JSC holds 49%. [1]"})])
    _, a = ask(web, None, "Is RT-Fotonika frozen because of Shvabe?")
    assert a["text"].startswith("Not by ownership") and "contradicts the calculation" in fake[1][2][-1]["content"]


@pytest.mark.parametrize(("text", "question", "status", "wrong"), [
    ("Yes, it is frozen.", "Is it frozen?", "below", True), ("Nein.", "Ist die Firma eingefroren?", "owned", True), ("No. It is not listed.", "Must we freeze it?", "owned", True),
    ("Yes, it is frozen.", "Is it frozen?", "owned", False), ("No, only 49%.", "Is it frozen?", "below", False), ("Yes, right.", "So it isn't frozen, right?", "below", False),
    ("Yes, since 2022.", "Is it listed?", "below", False), ("Not by ownership.", "Is it frozen?", "owned", False)])
def test_wrong_way(text, question, status, wrong):
    from server.verify import wrong_way

    assert wrong_way(text, question, status) is wrong


def test_unknown_company(web, fake):
    fake[0].extend([plan("Qwxzyqq Vrrkk", "business"), ("give_answer", {"outcome": "not_found", "text": "This company is not in the data."})])
    assert ask(web, None, "What does Qwxzyqq Vrrkk do?")[1]["outcome"] == "not_found" and ask.opened == []
    assert "No company called Qwxzyqq Vrrkk" in fake[1][1][1]["content"]


def test_nothing_to_ask(web):
    assert web.post("/api/ask", json={}).status_code == 422


def test_profile(web):
    p = web.get("/api/company", params={"id": MTS}).json()["profile"]
    assert "Revenue" in [f["name"] for f in p["facts"]] and p["holds_total"] >= len(p["holds"]) > 0


def test_no_names_of_unlisted_people_in_the_facts(db):
    known = json.loads(gzip.open(config.DATA / "facts.json.gz", "rt").read())
    listed = {n.lower() for (n,) in db.execute("SELECT a.name FROM alias a JOIN entity e ON e.id = a.entity WHERE e.kind = 'person'")}
    for id_, facts in db.execute("SELECT entity, facts FROM company WHERE facts ? 'wikidata'"):
        text = f"{facts.get('about', '')} {facts.get('summary', '')}".lower()
        for person in known["items"][facts["wikidata"]].get("people", []):
            assert person.lower() not in text or person.lower() in listed, (id_, person)


def test_visitor_budget(web, fake, monkeypatch):
    monkeypatch.setattr(config, "VISITOR_LIMIT_USD", 0.01)
    _, a = ask(web, ZF)
    assert a["outcome"] == "limit" and not fake[1]


def test_too_many_questions(web, fake, monkeypatch):
    monkeypatch.setattr(config, "QUESTIONS_PER_MINUTE", 1)
    fake[0].append(good())
    ask(web, ZF)
    assert ask(web, ZF)[1]["outcome"] == "limit"


def test_recorded_findings_are_free_and_complete(web, monkeypatch):
    monkeypatch.setattr(config, "API_KEY", None)
    for case in screen.CASES:
        steps, a = ask(web, case["id"])
        assert a["recorded"] and a["verdict"] == case["answer"] and steps[-1]["data"]["passed"]


def test_pages_and_errors(web):
    world = web.get("/api/world").json()
    assert len(world["cases"]) == 13
    assert web.get("/api/company", params={"id": "nobody"}).status_code == 404
    assert web.get("/api/document", params={"id": "nothing"}).status_code == 404
    assert web.get("/api/unknown").status_code == 404
    assert web.get("/api/search", params={"q": "x"}).status_code == 422
    assert web.post("/api/ask", json={"company": ZF, "question": "x" * 50_000}).status_code == 413
    assert "BEGIN" not in web.get("/..%2f..%2fpyproject.toml").text and "[project]" not in web.get("/..%2f..%2fpyproject.toml").text
    r = web.get("/api/health")
    assert r.json() == {"ok": True} and "default-src 'self'" in r.headers["content-security-policy"]


def test_search(web):
    def first(q):
        return web.get("/api/search", params={"q": q}).json()[0]["label"]
    assert first("Альфа-Банк") == "Alfa-Bank JSC"
    assert first("Pilsen Steal") == "Pilsen Steel s.r.o."
    assert web.get("/api/search", params={"q": "%%%"}).json() == []


@pytest.mark.parametrize("case", screen.CASES, ids=lambda c: c["name"])
def test_graph(web, case):
    g = web.get("/api/company", params={"id": case["id"]}).json()["graph"]
    ids = {n["id"] for n in g["nodes"]}
    assert len(ids) == len(g["nodes"]) <= screen.MAX_NODES and [n["level"] for n in g["nodes"]].count(0) == 1
    assert all(link["owner"] in ids and link["asset"] in ids for link in g["links"])
    assert all(n["listed"] or n["label"] in ("Private person", "Not named") for n in g["nodes"] if n["kind"] == "person")


def test_only_stakes_that_carry_through_are_red(web):
    def red(id_):
        g = web.get("/api/company", params={"id": id_}).json()["graph"]
        name = {n["id"]: n["label"] for n in g["nodes"]}
        return {name[x["owner"]] for x in g["links"] if x["counts"]}
    assert red(NAA) == {"VGTRK (Russian state TV)", "National Media Group"}
    assert red(MTS) == {"Sistema"}
    assert red(ROSNEFT) == set()  # a listed custodian holds 10.7% of the parent


def test_suspended_freeze_is_not_a_freeze(db):
    rows = db.execute("SELECT e.frozen FROM listing l JOIN entity e ON e.id = l.entity WHERE l.kind = 'suspended'").fetchall()
    assert rows and not any(r[0] for r in rows)


def test_everyday_questions_find_the_article(web, monkeypatch):
    async def embed(*_):
        raise ai.AIError("no network in tests")
    monkeypatch.setattr(ai, "embed", embed)
    monkeypatch.setattr(config, "EMBED_FOLDER", "")
    search._vectors.clear()
    found = web.portal.call(search.passages, "definition of owning: 50 % or more of the proprietary rights")
    assert "Article 1(i)" in [r["place"] for r in found]  # keyword search works alone when the AI service is down


def test_a_two_part_question_reaches_the_ai_as_two_parts(web, fake):
    kind, args = plan("ZF Friedrichshafen", "business")
    fake[0].extend([(kind, {**args, "language": "English", "parts": ["the head office", "the revenue"]}), ("give_answer", {"outcome": "not_found", "text": "The data doesn't say."})])
    steps, _ = ask(web, None, "Where is ZF Friedrichshafen and what is its revenue?")
    last = fake[1][1][-1]["content"]
    assert last.endswith("such as the head office for where a company works.") and "2 things: the head office; the revenue" in last and "Answer in English." in last
    assert steps[0]["data"]["parts"] == ["the head office", "the revenue"]


@pytest.mark.parametrize(("wanted", "needs", "picked"), [
    ("Siemens", ["business"], "a"), ("Trafigura", ["business"], "c"), ("Enel", ["owners"], "c"), ("Enel", ["sanctions"], "c")])
def test_the_company_the_reader_means(wanted, needs, picked):
    from server.assistant import intended

    hit = lambda id, name, known=False, frozen=False: {"id": id, "name": name, "known": known, "frozen": frozen, "exact": name == wanted}
    found = {"Siemens": [hit("a", "Siemens"), hit("b", "Siemens Energy", True)], "Trafigura": [hit("a", "Trafigura"), hit("c", "Trafigura Group", True)],
             "Enel": [hit("a", "Enel", frozen=True), hit("c", "Enel", True)]}[wanted]
    assert intended(wanted, found, needs)["id"] == picked


def test_german_amounts():
    assert assistant.german_amounts("Umsatz: 31.2 billion EUR (2023), Gewinn 45 million USD.") == "Umsatz: 31,2 Milliarden EUR (2023), Gewinn 45 Millionen USD."
    assert assistant.german_amounts("1,5 Billionen Euro und 4,500 Mitarbeiter") == "1,5 Billionen Euro und 4,500 Mitarbeiter"


def test_ipv6_addresses_of_one_connection_count_as_one():
    assert limits.network("2a02:8109:1:2::5") == limits.network("2a02:8109:1:2:ffff::9") != limits.network("2a02:8109:1:3::5")
    assert limits.network("203.0.113.7") == "203.0.113.7" and limits.network("testclient") == "testclient"


def test_a_plan_without_the_company_is_asked_for_again(web, fake):
    fake[0].extend([plan("", "business"), plan("ZF Friedrichshafen", "business"), ("give_answer", {"outcome": "not_found", "text": "The data doesn't say."})])
    steps, _ = ask(web, None, "What does ZF Friedrichshafen make?")
    assert steps[0]["data"]["company"] == "ZF Friedrichshafen" and len(fake[1]) == 3
